"""Spotify Desktop's bundled Windows CLI. Never send model output to the player."""
from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess
import time
import unicodedata

from controllers import app_launcher


@dataclass(frozen=True)
class Request:
    action: str
    title: str = ""
    artist: str = ""


@dataclass(frozen=True)
class Track:
    uri: str
    title: str
    artists: str

    @property
    def label(self):
        return f"{self.title} by {self.artists}" if self.artists else self.title


def parse(prompt):
    text = " ".join(prompt.split()).strip(" .!?")
    text = re.sub(r"^(?:(?:hey |hi )?sayona[, ]+)?(?:(?:can|could|would) you )?(?:please )?",
                  "", text, flags=re.I)
    text = re.sub(r"[, ]+please$", "", text, flags=re.I)
    text = re.sub(r"^(?:open|launch|start) spotify(?:,? and|,? then|,)? +", "", text, flags=re.I)
    if re.fullmatch(r"(?:pause|resume)(?: (?:the )?(?:music|song|track|spotify))?(?: on spotify)?", text, re.I):
        return Request(text.split()[0].lower())
    if re.fullmatch(r"(?:skip|next|previous) (?:song|track)(?: on spotify)?", text, re.I):
        return Request("previous" if text.lower().startswith("previous") else "next")
    match = re.fullmatch(r"play(?: (.+))?", text, re.I)
    if not match:
        return None
    song = re.sub(r" (?:on|in|using) spotify$", "", match[1] or "", flags=re.I).strip()
    if song.lower() in ("", "a song", "a song for me", "some music", "music", "something", "spotify",
                        "a track", "any song", "some songs", "a random song", "on spotify"):
        return Request("play")
    if re.search(r"\b(?:on|in|using) (?:youtube(?: music)?|apple music|soundcloud)$", song, re.I):
        return None
    song = re.sub(r"^(?:(?:the|a) (?:song|track)|song|track)[ ,:]+", "", song, flags=re.I)
    song = re.sub(r"^called +", "", song, flags=re.I)
    # Quoting a title keeps a literal 'by' inside it, e.g. "Stand by Me".
    quoted = re.fullmatch(r'["“](.+?)["”](?: by (.+))?', song, re.I)
    if quoted:
        title, artist = quoted[1], quoted[2] or ""
    else:
        parts = re.split(r"\s+by\s+", song, flags=re.I)
        title, artist = (" by ".join(parts[:-1]), parts[-1]) if len(parts) > 1 else (song, "")
    title = title.strip(' ,“”"')
    artist = artist.strip(' ,“”"')
    if not title or title.startswith("-") or len(song) > 240:
        return Request("invalid")
    return Request("search", title, artist)


def normalize(text):
    return "".join(c for c in unicodedata.normalize("NFKC", text.casefold())
                   if c.isalnum() or unicodedata.category(c).startswith("M"))


def artist_names(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return ", ".join(filter(None, map(artist_names, value)))
    if isinstance(value, dict):
        return artist_names(value.get("name") or value.get("items") or value.get("profile"))
    return ""


def objects(value):
    if isinstance(value, dict):
        yield {str(k).lower().replace("_", ""): v for k, v in value.items()}
        value = value.values()
    elif not isinstance(value, list):
        return
    for child in value:
        yield from objects(child)


def tracks(payload):
    for obj in objects(payload):
        uri = obj.get("uri") or obj.get("trackuri") or obj.get("spotifyuri")
        if not isinstance(uri, str) or not re.fullmatch(r"spotify:track:[a-zA-Z0-9]{22}", uri):
            continue
        name = obj.get("name") or obj.get("title") or obj.get("trackname") or obj.get("track")
        if isinstance(name, str) and name:
            artists = (obj.get("artists") or obj.get("artist") or obj.get("artistname") or
                       obj.get("artistnames") or obj.get("subtitle"))
            yield Track(uri, name, artist_names(artists))


def choose(request, payload):
    """Prefer the original title and preserve Spotify order for equally good hits."""
    title, artist = normalize(request.title), normalize(request.artist)
    if not title:
        return None
    choices = []
    for track in tracks(payload):
        actual, performers = normalize(track.title), normalize(track.artists)
        # A bare request for "Stand By Me" must also work without quotes.
        if artist and actual == title + "by" + artist:
            choices.append((2, track))
            continue
        if artist and artist != performers and artist not in [
                normalize(a) for a in re.split(r", | & | feat\.? ", track.artists, flags=re.I)]:
            continue
        base = normalize(re.split(r"\s+[-–(]", track.title, maxsplit=1)[0])
        if actual == title:
            choices.append((0, track))
        elif base == title:
            choices.append((1, track))
        elif not artist and performers and (actual + performers == title or performers + actual == title):
            choices.append((1, track))
    return min(choices, key=lambda pair: pair[0])[1] if choices else None


class SpotifyError(Exception):
    pass


def cli_path():
    target = app_launcher.installed_target("Spotify")
    if target and target != "spotify:":
        path = Path(target).with_name("spotify_cli.exe")
        if path.is_file():
            return path
    return None


def command(cli, *args):
    result = subprocess.run(
        [str(cli), *args, "--format", "json"], capture_output=True, timeout=8,
        encoding="utf-8-sig", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode:
        raise SpotifyError((result.stderr or result.stdout).strip().lower())
    output = result.stdout.strip()
    if not output:
        return {}
    try:
        payload = json.loads(output)
    except ValueError:
        if args[0] == "search":
            raise SpotifyError("unexpected response")
        return {}
    if isinstance(payload, dict) and payload.get("error"):
        raise SpotifyError(str(payload["error"]).lower())
    return payload


def ensure_ready(cli):
    try:
        state = command(cli, "status")
    except SpotifyError as exc:
        if "not running" not in str(exc):
            raise
        command(cli, "open")
        deadline = time.monotonic() + 16
        for _ in range(15):
            if time.monotonic() > deadline:
                raise SpotifyError("not running")
            time.sleep(.8)
            try:
                state = command(cli, "status")
                break
            except SpotifyError as retry:
                if "not running" not in str(retry):
                    raise
        else:
            raise SpotifyError("not running")
    if any(obj.get("loggedin") is False or obj.get("isloggedin") is False for obj in objects(state)):
        raise SpotifyError("not logged in")


def confirms(payload, track):
    found = playing = False
    # Only inspect metadata for the current song, never a queue or recommendations.
    if isinstance(payload, dict):
        payload = {k: v for k, v in payload.items() if k.casefold() not in ("queue", "next", "previous")}
    for obj in objects(payload):
        if track.uri in (obj.get("uri"), obj.get("trackuri"), obj.get("spotifyuri")):
            found = True
        if obj.get("ispaused") is True or obj.get("paused") is True or obj.get("isplaying") is False:
            return False
        if obj.get("isplaying") is True or obj.get("playing") is True or (
                obj.get("paused") is False or obj.get("ispaused") is False or
                str(obj.get("state") or obj.get("playbackstate")).lower() == "playing"):
            playing = True
    return found and playing


def execute(request):
    if request.action == "invalid":
        return 'Try “Play I Want It That Way by Backstreet Boys”.'
    cli = cli_path()
    if not cli:
        return "I couldn't find Spotify's desktop player controls. Install or update Spotify Desktop for Windows."
    try:
        ensure_ready(cli)
        if request.action != "search":
            messages = {
                "play": "Asked Spotify to play your current queue.",
                "resume": "Asked Spotify to resume.", "pause": "Asked Spotify to pause.",
                "next": "Asked Spotify for the next track.", "previous": "Asked Spotify for the previous track.",
            }
            if request.action not in messages:
                return "Unsupported music command."
            command(cli, request.action)
            return messages[request.action]
        query = " ".join(filter(None, (request.title, request.artist)))
        results = command(cli, "search", query, "--type", "track", "--limit", "10")
        track = choose(request, results)
        if not track and request.artist:
            results = command(cli, "search", f"{request.title} by {request.artist}", "--type", "track", "--limit", "10")
            track = choose(request, results)
        if not track:
            if results and not list(tracks(results)):
                return "Spotify returned no readable tracks. Check the title or update Spotify Desktop."
            return f'I couldn’t find a matching song for “{query}”. Try the exact title and artist.'
        command(cli, "play", track.uri)
        for delay in (.4, .8, 1.2):
            time.sleep(delay)
            try:
                current = command(cli, "now-playing")
            except (OSError, subprocess.TimeoutExpired, SpotifyError):
                break
            if confirms(current, track):
                return f"Now playing {track.label} on Spotify."
        return f"I asked Spotify to play {track.label}, but couldn’t confirm playback."
    except SpotifyError as exc:
        reason = str(exc)
        if "not running" in reason:
            return "Spotify didn't finish opening. Open Spotify Desktop, sign in and try again."
        if any(word in reason for word in ("login", "logged", "sign in", "auth")):
            return "Please sign in to Spotify Desktop, then try again."
        if "premium" in reason:
            return "Spotify says this playback request requires Premium."
        if "device" in reason:
            return "Choose this PC in Spotify’s device menu and try again."
        if "unexpected response" in reason:
            return "I couldn't read Spotify's search results. Check for a Spotify Desktop update."
        return "Spotify couldn’t complete that request. Check your connection and Spotify Desktop."
    except (OSError, subprocess.TimeoutExpired):
        return "Spotify Desktop didn’t respond. Open it and try again."

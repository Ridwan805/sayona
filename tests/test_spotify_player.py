"""Exercise local Spotify commands without playing music on the test machine."""
import subprocess
import unittest
from unittest.mock import call, patch

from controllers import spotify_player as player

URI = "spotify:track:" + "a" * 22
COVER = "spotify:track:" + "b" * 22
SONG = player.Request("search", "I Want It That Way", "Backstreet Boys")
RESULTS = {"tracks": {"items": [
    {"name": SONG.title, "uri": COVER, "artists": [{"name": "Another Band"}]},
    {"name": SONG.title, "uri": URI, "artists": [{"name": SONG.artist}]},
]}}


class Parsing(unittest.TestCase):
    def test_natural_language(self):
        for prompt in ("Play I Want It That Way by Backstreet Boys",
                       "Sayona, play the song, I Want It That Way by Backstreet Boys on Spotify.",
                       "Open Spotify and play I Want It That Way by Backstreet Boys",
                       'Could you please play "I Want It That Way" by Backstreet Boys?'):
            self.assertEqual(player.parse(prompt), SONG)
        self.assertEqual(player.parse("Play a song"), player.Request("play"))
        self.assertEqual(player.parse('Play "Stand By Me"').title, "Stand By Me")
        self.assertEqual(player.parse("Pause music").action, "pause")
        self.assertEqual(player.parse("Play --help").action, "invalid")
        for text in ["What is playing?", "Open Spotify", "Is Spotify running?",
                     "Don't play that", "Play a song on YouTube", "How to play cricket?"]:
            self.assertIsNone(player.parse(text))

    def test_match_variants(self):
        flat = [{"track_uri": URI, "title": SONG.title, "artist_name": SONG.artist}]
        self.assertEqual(player.choose(SONG, flat).uri, URI)
        self.assertEqual(player.choose(player.parse("Play I want it that way Backstreet Boys"), flat).uri, URI)
        self.assertIsNone(player.choose(SONG, [{"uri": "spotify:album:" + "a"*22, "title": SONG.title}]))
        self.assertIsNone(player.choose(SONG, [RESULTS["tracks"]["items"][0]]))
        self.assertIsNone(player.choose(SONG, [{"uri": URI + " --device elsewhere", "name": SONG.title}]))

    @patch("controllers.spotify_player.subprocess.run")
    def test_search_text_passed_as_one_argument(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, '{"tracks":[]}', "")
        title = "One & Two | Three"
        player.command("spotify_cli.exe", "search", title, "--type", "track")
        self.assertEqual(run.call_args.args[0], ["spotify_cli.exe", "search", title, "--type", "track", "--format", "json"])
        self.assertFalse(run.call_args.kwargs.get("shell", False))


@patch("controllers.spotify_player.time.sleep", return_value=None)
@patch("controllers.spotify_player.cli_path", return_value="cli")
@patch("controllers.spotify_player.command")
class Playback(unittest.TestCase):
    def test_start_search_play_verify(self, command, path, sleep):
        command.side_effect = [player.SpotifyError("not running"), {}, {"logged_in": True}, RESULTS, {},
                               {"track": {"uri": URI}, "is_playing": True}]
        self.assertIn("Now playing", player.execute(SONG))
        self.assertEqual(command.call_args_list, [
            call("cli", "status"), call("cli", "open"), call("cli", "status"),
            call("cli", "search", "I Want It That Way Backstreet Boys", "--type", "track", "--limit", "10"),
            call("cli", "play", URI), call("cli", "now-playing")])

    def test_does_not_claim_unconfirmed_playback(self, command, path, sleep):
        command.side_effect = [{}, RESULTS, {}, {"uri": COVER, "playing": True},
                               {"uri": URI, "paused": True}, {}]
        self.assertIn("confirm playback", player.execute(SONG))

    def test_queue_and_controls(self, command, path, sleep):
        command.return_value = {}
        for prompt, action in (("Play a song", "play"), ("Pause Spotify", "pause"),
                               ("Resume music", "resume"), ("Next song", "next")):
            player.execute(player.parse(prompt))
            command.assert_called_with("cli", action)

    def test_no_match_and_sign_in(self, command, path, sleep):
        command.side_effect = [{}, [], []]
        self.assertIn("matching song", player.execute(SONG))
        self.assertNotIn("play", [c.args[1] for c in command.call_args_list])
        command.side_effect = [{"loggedIn": False}]
        self.assertIn("sign in", player.execute(SONG))
        command.side_effect = subprocess.TimeoutExpired("cli", 1)
        self.assertIn("respond", player.execute(SONG))
        path.return_value = None
        self.assertIn("Install or update", player.execute(SONG))

"""Route sports questions to public feeds without sending the chat to a search engine."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
import json
from pathlib import Path
from urllib.request import urlopen
import re
import unicodedata

from core.paths import data_file
from sports.scoreboards import BoardRows, FEEDS, SPORTS, fetch_board, follows, sport_of, unique_finals, team_key


def normalize(text):
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.findall(r"\w+", text.replace("’", "'").replace("'s", "s")))


# Match the longest name first so "Premier League" does not absorb the IPL.
NAMES = {normalize(name): name for name in [*SPORTS, *FEEDS.values()]}
NAMES.update({
    "laliga": "La Liga", "spanish league": "La Liga", "epl": "Premier League",
    "english premier league": "Premier League", "ucl": "UEFA Champions League",
    "champions league": "UEFA Champions League", "uefa champions league": "UEFA Champions League",
    "fa": "FA Cup", "english fa cup": "FA Cup", "europa league": "UEFA Europa League", "soccer": "Football",
    "international friendly": "International Friendlies", "international football friendlies": "International Friendlies",
    "international friendlies": "International Friendlies", "indian premier league": "IPL",
    "american football": "NFL", "f1": "Formula 1", "formula one": "Formula 1",
    "hockey": "Ice hockey", "atp": "ATP Tour", "wta": "WTA Tour",
    "all sports": "All sports", "sports": "All sports", "t20 world cup": "ICC Men's T20 World Cup",
    "t20": "Cricket", "t20i": "Cricket", "odi": "Cricket", "test cricket": "Cricket",
})
NEWS_ONLY = ("badminton", "kabaddi", "volleyball", "beach volleyball", "boxing", "chess",
             "table tennis", "snooker", "swimming", "cycling", "athletics", "wrestling",
             "handball", "field hockey", "squash", "darts", "esports", "motogp", "nascar",
             "gymnastics", "archery", "weightlifting", "surfing", "rowing", "skiing",
             "skating", "water polo", "polo", "futsal", "judo", "taekwondo", "netball")
NAMES.update({name: name.title() for name in NEWS_ONLY})
TEAMS = {
    "real madrid": "Football", "barcelona": "Football", "arsenal": "Football",
    "manchester united": "Football", "manchester city": "Football", "chelsea": "Football",
    "liverpool": "Football", "psg": "Football", "bayern munich": "Football",
    "bangladesh": "Cricket", "india": "Cricket", "pakistan": "Cricket", "sri lanka": "Cricket",
    "australia": "Cricket", "england": "Cricket", "new zealand": "Cricket", "south africa": "Cricket",
    "espanyol": "Football", "osasuna": "Football", "celta vigo": "Football",
    "lakers": "NBA", "warriors": "NBA", "bulls": "NBA", "cowboys": "NFL",
}
ALIASES = {"man utd": "manchester united", "man city": "manchester city", "barca": "barcelona",
           "barça": "barcelona", "bd": "bangladesh", "bangladesh national team": "bangladesh"}
INTENT = re.compile(r"\b(fixtures?|results?|scores?|matches|match|games?|live|schedule|playing|plays?|kickoff|"
                    r"tonight|today|tomorrow|yesterday|upcoming|next|news|headlines?|updates?|won|winner|vs)\b")
FILLER = set("""want need like kindly across provide a an all and any are at about can could currently do did days day everything fetch find
for from get give happening has have hey how i if in is it its just latest list look me my now of on
please playing play plays retrieve retrive right sayona see show starts start tell the there this time times
to today todays tomorrow tomorrows tonight tonights yesterday yesterdays up us was were what whats when
which who whos will with would you your vs versus fixtures fixture results result scores score matches match
games game live schedule schedules scheduled kickoff upcoming next news headlines headline updates update won
winner last previous recent date dates team teams sports football soccer cricket tournament tournaments league scoreboard right now ongoing
kick off kickoff start scheduled against versus happening held take place at timing timings leagues sport check out been so far between going played current give final finals""".split())


@dataclass(frozen=True)
class Query:
    name: str
    mode: str
    start: date
    end: date
    terms: tuple = ()
    zone: timezone | None = None

    @property
    def label(self):
        return " · ".join(filter(None, [self.name, " ".join(self.terms).title()]))

    def feeds(self):
        feeds = [f for f, category in FEEDS.items()
                 if self.name == "All sports" or category == sport_of(self.name)]
        if self.name in ("NBA", "WNBA", "PGA Tour", "LPGA Tour"):
            feeds = [f for f in feeds if f.endswith("/" + self.name.lower().split()[0])]
        return feeds

    def news_topic(self):
        # Search by sports topic, never by the whole conversation.
        if self.name == "All sports":
            return "sports"
        team = next((t for t in TEAMS if t in " ".join(self.terms)), "")
        return f"{team} {self.name}".strip()

    def relevant(self, row):
        if self.name != "All sports" and not follows(row[1], {self.name}):
            return False
        words = normalize(row[1] + " " + row[2]).split()
        if "twenty20" in words or "t20i" in words or self.name == "IPL":
            words.append("t20")
        if "t20i" in self.terms and "t20" in words and follows(row[1], {"International Cricket"}):
            words.append("t20i")
        return all(term in words for term in self.terms)


BDT = timezone(timedelta(hours=6), "BDT")
ZONE_PATTERN = r"\b(?:bdt|bdst|bangladesh (?:standard )?time|dhaka time|bd time|gmt|utc)\b"


def requested_zone(prompt):
    match = re.search(ZONE_PATTERN, normalize(prompt))
    if not match:
        return None
    return timezone.utc if match[0] in ("gmt", "utc") else BDT


def time_followup(prompt):
    text = normalize(prompt)
    zone = requested_zone(prompt)
    if zone and re.fullmatch(
            r"(?:(?:and|convert|it|that|this|to|in|please|what|is|time|kickoff|the|match|show|me|tell|can|you|give|when|at) )*"
            + ZONE_PATTERN + r"(?: please)?", text):
        return zone
    return None


def kickoff_lines(rows, zone):
    if not rows:
        return "I don't have a verified kickoff to convert. Ask for the two teams or competition.", []
    lines = []
    for row in rows:
        kickoff, competition, title, status, _, link, _ = row
        if status.startswith("Final ·") or "TBD" in status:
            stamp = "Kickoff time unavailable"
        else:
            stamp = kickoff.astimezone(zone).strftime("%a %d %b %Y, %I:%M %p %Z")
        lines.append((f"{title}\n{competition} · {stamp}", link, row))
    return "Kickoff times for the previous matches", lines


@lru_cache(maxsize=1)
def league_teams():
    """Resolve known clubs from the same local roster used for team badges."""
    try:
        logos = json.loads(data_file("team-logos.json").read_text(encoding="utf8"))["Football"]
        fixtures = data_file("sports-fixtures.jsonl").read_text(encoding="utf-8-sig").splitlines()
        clubs = {}
        for line in fixtures:
            _, league, home, away, _ = json.loads(line)
            if league in ("Premier League", "La Liga"):
                for team in (home, away):
                    image = logos.get(team_key(team), "")
                    match = re.fullmatch(r"soccer/500/(\d+)\.png", image)
                    if match:
                        clubs[normalize(team)] = (league, match[1])
        return clubs
    except (OSError, KeyError, ValueError):
        return {}


def league_pair(query):
    if query.mode != "upcoming" or query.name not in ("Football", "La Liga", "Premier League"):
        return None
    clubs = league_teams()
    for i in range(1, len(query.terms)):
        first = clubs.get(" ".join(query.terms[:i]))
        second = clubs.get(" ".join(query.terms[i:]))
        if first and second and first[0] == second[0] and query.name in ("Football", first[0]):
            return first
    return None


def league_schedule(league, team_id):
    slug = {"Premier League": "eng.1", "La Liga": "esp.1"}[league]
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/teams/{team_id}/schedule?fixture=true"
    with urlopen(url, timeout=10) as response:
        events = json.load(response)["events"]
    rows = []
    for event in events:
        try:
            contest = event["competitions"][0]
            if contest["status"]["type"]["state"] != "pre" or contest.get("timeValid") is False:
                continue
            sides = {t["homeAway"]: t["team"]["displayName"] for t in contest["competitors"]}
            title = f"{sides['home']} vs {sides['away']}"
            kickoff = datetime.fromisoformat(event["date"]).astimezone()
            link = next((x["href"] for x in event.get("links", []) if x.get("href", "").startswith("https://")), "")
            rows.append((kickoff, league, title, "Scheduled · subject to change", "", link, "pre"))
        except (KeyError, IndexError, ValueError, TypeError, AttributeError):
            continue
    return rows


def parse_query(prompt, today):
    text = re.sub(ZONE_PATTERN, " ", normalize(prompt)).strip()
    if re.search(r"\b(weather|remind|reminder|open|launch|install|close|explain|rules|history of|how to)\b", text):
        return None
    for alias, name in ALIASES.items():
        text = re.sub(rf"\b{alias}\b", name, text)
    date_match = re.search(r"\b(\d{4})[-/](\d{1,2})[-/](\d{1,2})\b", prompt)
    if date_match:
        text = text.replace(normalize(date_match[0]), " ")
    name = None
    for key in sorted(NAMES, key=len, reverse=True):
        if re.search(rf"\b{key}\b", text) and key != "sports":
            name = NAMES[key]
            rest = re.sub(rf"\b{key}\b", " ", text)
            break
    else:
        rest = text
    clubs = [team for team in league_teams() if re.search(rf"\b{re.escape(team)}\b", text)]
    has_intent = INTENT.search(text) or re.search(r"\b(kick off|kickoff|versus|scheduled|start time)\b", text)
    if len(clubs) >= 2 or (clubs and re.search(r"\b(time|when|start|kick off|against)\b", text)):
        name = name or "Football"
        has_intent = True
    elif clubs and has_intent:
        name = name or "Football"
    # Explicit "sports news for ..." is also available for niche sports.
    custom = re.fullmatch(r"(?:show me |get |give me )?sports news (?:for|about|on) ([a-z]+(?: [a-z]+){0,3})", text)
    if not name and custom:
        return Query(custom[1].title(), "news", today, today)
    if not name and has_intent and not re.search(r"\b(visa|stock|market|election|politics|price|time in)\b", text):
        name = next((sport for team, sport in TEAMS.items() if re.search(rf"\b{team}\b", text)), None)
    if not name and re.search(r"\b(sports|fixtures?|matches|live scores?|scoreboard|match score|games today|vs)\b", text):
        name = "All sports"
    if not name or (not has_intent and rest.strip() and not date_match
                    and not re.match(r"^(show|retrieve|retrive|fetch|get|give|list|check)\b", text)):
        return None
    if re.search(r"\b(news|headlines?)\b", text):
        mode = "news"
    elif re.search(r"\blive\b", text):
        mode = "live"
    elif re.search(r"\b(results?|won|winner|previous|last|finished|final scores?)\b", text):
        mode = "results"
    elif (re.search(r"\b(upcoming|next|when|fixtures?|schedule|scheduled|kickoff|kick off|start time)\b", text)
          or (clubs and ("time" in text.split() or len(clubs) >= 2) and not re.search(r"\b(scores?|played)\b", text))):
        mode = "upcoming"
    else:
        mode = "today"
    start = end = today
    if date_match:
        try:
            start = end = datetime(*map(int, date_match.groups())).date()
        except ValueError:
            return Query(name, "invalid", today, today)
    elif re.search(r"\byesterdays?\b", text):
        start = end = today - timedelta(days=1)
    elif re.search(r"\btomorrows?\b", text):
        start = end = today + timedelta(days=1)
    elif re.search(r"\btonights?\b", text):
        mode = "tonight"
        end += timedelta(days=1)
    elif name != "All sports" and not re.search(r"\btodays?\b", text):
        if mode == "upcoming":
            end += timedelta(days=6)
        elif mode == "results":
            start -= timedelta(days=6)
    # Fixtures for a named day include completed games too.
    if mode == "upcoming" and start == end:
        mode = "today"
    terms = tuple(w for w in rest.split() if w not in FILLER)
    if name == "Cricket":
        for fmt in ("t20i", "odi", "t20", "test"):
            if fmt in text.split() and fmt not in terms:
                terms += (fmt,)
    return Query(name, mode, start, end, terms, requested_zone(prompt))


def retrieve(query, checked):
    """Fetch missing scoreboard days, including the previous US day for Dhaka."""
    days = (query.end - query.start).days + 2
    keys = [(feed, query.start + timedelta(days=i-1))
            for i in range(days) for feed in query.feeds()]
    keys = [key for key in keys if key not in checked]
    pair = league_pair(query)
    if not keys and not pair:
        return [], 0
    rows, failures = BoardRows(), 0
    with ThreadPoolExecutor(max_workers=6) as pool:
        jobs = [pool.submit(fetch_board, *key) for key in keys]
        if pair:
            jobs.append(pool.submit(league_schedule, *pair))
        for job in as_completed(jobs):
            try:
                rows.extend(job.result())
            except Exception:
                failures += 1
    return rows, failures


def match_lines(query, fresh, saved, failures, now):
    """Use exact local dates and prefer fresh states over stored fixtures."""
    games = {}
    current_saved = [row for row in saved if row[6] != "pre" or row[0] >= now]
    for row in unique_finals([*current_saved, *fresh]):
        kickoff, competition, title, status, score, link, state = row
        if not query.relevant(row):
            continue
        teams = tuple(sorted(normalize(t) for t in re.split(r"\s+(?:vs\.?|at)\s+", title, flags=re.I)))
        key = (competition, kickoff, teams)
        if key not in games or state != "pre" or games[key][6] == "pre":
            games[key] = row
    visible, overnight, later = [], [], []
    for row in games.values():
        kickoff, competition, title, status, score, link, state = row
        day = kickoff.date()
        if query.mode == "live":
            if state != "in":
                continue
        elif query.mode == "tonight":
            if not (kickoff.date() == query.start and kickoff.hour >= 18 or
                    kickoff.date() == query.end and kickoff.hour < 6):
                continue
        elif not query.start <= day <= query.end:
            if state == "in" and query.start == now.date() and query.mode == "today":
                pass
            elif query.mode == "upcoming" and day > query.end and state == "pre":
                later.append(row)
                continue
            elif (query.start == query.end == now.date() and query.mode == "today" and
                  day == query.end + timedelta(days=1) and kickoff.hour < 6 and state == "pre"):
                overnight.append(row)
                continue
            else:
                continue
        if query.mode == "upcoming" and (state != "pre" or kickoff < now):
            continue
        if query.mode == "results" and state != "post":
            continue
        visible.append(row)
    visible.sort(key=lambda r: (r[6] != "in", r[0]), reverse=query.mode == "results")
    lines = []
    if not visible and later:
        first = min(row[0].date() for row in later)
        lines.append(("Next available fixtures beyond this week", ""))
        visible = sorted(row for row in later if row[0].date() == first)
    if not visible:
        lines.append(("No matching games in the available data." if failures else
                      "No matching games reported for this request.", ""))
    for i, row in enumerate(visible + sorted(overnight)):
        kickoff, competition, title, status, score, link, state = row
        if i == len(visible):
            lines.append(("After midnight · next local day", ""))
        if status.startswith("Final ·"):
            stamp = kickoff.strftime("%a %d %b %Y")
        elif "TBD" in status:
            stamp = kickoff.strftime("%a %d %b %Y · time pending")
        else:
            stamp = kickoff.astimezone(query.zone).strftime("%a %d %b %Y, %I:%M %p") if query.zone else kickoff.strftime("%a %d %b %Y, %I:%M %p")
        if state == "pre" and kickoff < now:
            status = "Awaiting update"
        detail = " · ".join(filter(None, (competition, status, score)))
        lines.append((f"{stamp}   {title}\n{detail}", link, row))
    source = "ESPN and saved games"
    if failures:
        source = "Some feeds unavailable · saved games included"
    if query.zone:
        now = now.astimezone(query.zone)
    zone = "BDT" if now.utcoffset() == timedelta(hours=6) else now.strftime("UTC%z")
    return f"{query.label} · {source} · {now:%d %b %Y, %I:%M %p} {zone}", lines


def news_lines(query, articles, saved, errors):
    lines, seen = [], set()
    for title, link, source, published in articles or saved:
        words = normalize(title)
        if not articles and query.name != "All sports" and normalize(query.news_topic()) not in words:
            continue
        if words in seen or "prediction market" in words or "betting odds" in words:
            continue
        if not all(term in words.split() for term in query.terms):
            continue
        seen.add(words)
        lines.append((f"{title}\n{source} · {published}", link))
        if len(lines) == 10:
            break
    source = "Google News" if articles else "saved news"
    heading = f"{query.label} · {source}"
    if not query.feeds() and query.mode != "news":
        heading += " · No direct scoreboard for this sport. Here are related headlines."
    if not lines:
        heading += " · News unavailable." if errors else " · No matching headlines found."
    return heading, lines

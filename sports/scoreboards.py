"""Daily ESPN scoreboards. The header endpoint includes concurrent leagues and tours."""
from datetime import datetime, timedelta
import json
import re
import unicodedata
from urllib.parse import urlencode
from urllib.request import Request, urlopen

# Each entry is a single scoreboard, not necessarily a single competition.
FEEDS = {
    "cricket": "Cricket", "soccer": "Football", "football/nfl": "NFL",
    "basketball/nba": "Basketball", "basketball/wnba": "Basketball",
    "tennis": "Tennis", "hockey": "Ice hockey", "baseball": "Baseball",
    "rugby": "Rugby", "racing/f1": "Motorsport", "mma/ufc": "MMA",
    "golf/pga": "Golf", "golf/lpga": "Golf",
}

FOOTBALL = {
    "eng.1": "Premier League", "esp.1": "La Liga", "eng.fa": "FA Cup",
    "uefa.champions": "UEFA Champions League", "uefa.europa": "UEFA Europa League",
    "uefa.europa.conf": "UEFA Conference League", "eng.league_cup": "EFL Cup",
    "eng.2": "EFL Championship", "eng.3": "League One", "eng.4": "League Two",
    "eng.5": "National League", "eng.fa_qual": "FA Cup qualifying",
    "eng.w.fa": "Women's FA Cup", "eng.w.1": "Women's Super League",
    "esp.copa_del_rey": "Copa del Rey", "esp.2": "La Liga 2",
    "ger.1": "Bundesliga", "ita.1": "Serie A", "fra.1": "Ligue 1",
    "usa.1": "MLS", "ksa.1": "Saudi Pro League", "club.friendly": "Club Friendlies",
    "fifa.friendly": "International Friendlies", "fifa.friendly.w": "Women's International Friendlies",
    "fifa.world": "FIFA World Cup", "fifa.wwc": "FIFA Women's World Cup",
    "fifa.olympics": "Men's Olympic Football", "fifa.w.olympics": "Women's Olympic Football",
    "uefa.nations": "UEFA Nations League", "uefa.euro": "UEFA Euro",
    "conmebol.america": "Copa América", "afc.asian.cup": "AFC Asian Cup",
    "afc.saff.championship": "SAFF Championship", "caf.nations": "Africa Cup of Nations",
    "uefa.wchampions": "UEFA Women's Champions League",
}
INTERNATIONAL = "International Cricket"
DOMESTIC = "Domestic Cricket"
CRICKET_SERIES = {"8048": "IPL", "8604": "ICC Men's T20 World Cup"}
LEAGUES = {
    "nfl": "NFL", "nba": "NBA", "wnba": "WNBA", "atp": "ATP Tour", "wta": "WTA Tour",
    "nhl": "NHL", "mlb": "MLB", "f1": "Formula 1", "ufc": "UFC",
    "pga": "PGA Tour", "lpga": "LPGA Tour",
}
SPORTS = {
    "Cricket": "Cricket", INTERNATIONAL: "Cricket", DOMESTIC: "Cricket",
    "Football": "Football", "International Friendlies": "Football", "NFL": "NFL",
    **dict.fromkeys(FOOTBALL.values(), "Football"), "World Cup Qualifiers": "Football",
    **dict.fromkeys(CRICKET_SERIES.values(), "Cricket"),
    "ATP Tour": "Tennis", "WTA Tour": "Tennis", "NBA": "Basketball", "WNBA": "Basketball",
    "NHL": "Ice hockey", "MLB": "Baseball", "Formula 1": "Motorsport", "UFC": "MMA",
    "PGA Tour": "Golf", "LPGA Tour": "Golf", "Rugby": "Rugby",
}


def sport_of(name):
    group = name.partition(" · ")[0]
    return SPORTS.get(group, group)


def follows(name, selected):
    return name in selected or sport_of(name) in selected or name.partition(" · ")[0] in selected or (
        name == "IPL" and DOMESTIC in selected or name == CRICKET_SERIES["8604"] and INTERNATIONAL in selected
    )


def competition(feed, league, event, teams):
    slug = league.get("slug") or str(league.get("id", ""))
    label = league.get("name") or slug
    if feed == "cricket":
        if slug in CRICKET_SERIES:
            return CRICKET_SERIES[slug]
        code = (event.get("class") or {}).get("internationalClassId")
        international = (code not in (None, 0, "0", "") or
                         (len(teams) == 2 and all(t.get("isNational") for t in teams)) or
                         "tour of" in label.lower() or "Asia Cup" in label or label.startswith("ICC "))
        return f"{INTERNATIONAL if international else DOMESTIC} · {label}"
    if feed == "soccer":
        if slug.startswith(("fifa.worldq", "fifa.wworldq")):
            return "World Cup Qualifiers"
        return FOOTBALL.get(slug, f"Football · {label}")
    return LEAGUES.get(slug, f"{FEEDS[feed]} · {label}")


def team_score(team):
    value = team.get("score")
    if isinstance(value, dict):
        value = value.get("displayValue", value.get("value"))
    if value is None or value == "":
        return ""
    return f"{team.get('abbreviation') or team.get('displayName') or ''} {value}".strip()


def parse_event(feed, league, event):
    kickoff = datetime.fromisoformat(event["date"]).astimezone()
    teams = [team for team in event.get("competitors", []) if isinstance(team, dict)]
    teams.sort(key=lambda t: t.get("homeAway") == "away")
    name = competition(feed, league, event, teams)
    full = event.get("fullStatus") or {}
    state = event.get("status") or full.get("type", {}).get("state")
    if state not in ("in", "pre", "post"):
        return None
    detail = event.get("summary") or full.get("type", {}).get("shortDetail") or ""
    title = event.get("name", "")
    players = [t.get("displayName") or t.get("name") for t in teams]
    if len(players) == 2 and all(players):
        matchup = " vs ".join(players)
        title = f"{matchup} · {title}" if feed in ("tennis", "mma/ufc") else matchup
    if not title:
        return None
    score = "   |   ".join(filter(None, map(team_score, teams[:3])))
    if feed == "cricket":
        fmt = (event.get("class") or {}).get("generalClassCard") or event.get("eventType")
        if fmt:
            title += f" · {fmt}"
        summary = full.get("summary") or ""
        if state == "post":
            detail = summary or detail
        elif state == "in" and summary and not summary.startswith("Starts at") and not (
                score and "toss" in summary.lower()):
            detail = summary if detail == "Live" else f"{detail} · {summary}"
    elif feed == "racing/f1":
        title += " · " + (event.get("competitionType") or {}).get("abbreviation", "Race")
        score = "   |   ".join(f"{t['place']}. {t['displayName']}" for t in teams[:3] if t.get("place"))
    elif feed == "mma/ufc":
        winner = next((t["displayName"] for t in teams if t.get("winner")), "")
        score = " · ".join(filter(None, (winner, (full.get("result") or {}).get("displayName"))))
    if state == "pre":
        score = ""
        detail = detail if detail in ("Time TBD", "Postponed", "Delayed") else "Scheduled"
    elif state == "in":
        detail = "LIVE" if detail.lower() in ("", "live") else f"LIVE · {detail}"
    elif not detail:
        detail = "Final"
    link = event.get("link") or next((x["href"] for x in event.get("links", []) if x.get("href")), "")
    if not all(isinstance(field, str) for field in (title, detail, link)):
        return None
    return kickoff, name, title, detail, score, link if link.startswith("https://") else "", state


def team_key(name):
    text = unicodedata.normalize("NFKD", name.casefold().replace("ø", "o"))
    return "".join(c for c in text if not unicodedata.combining(c))


class BoardRows(list):
    """Keep badge metadata separate from the seven saved game fields."""
    def __init__(self):
        super().__init__()
        self.logos = {}

    def extend(self, rows):
        self.logos.update(getattr(rows, "logos", {}))
        super().extend(rows)


def parse_board(feed, data):
    sport = next((s for s in data["sports"] if isinstance(s, dict)
                  and s.get("slug") == feed.split("/")[0]), None)
    if sport is None:
        raise ValueError("Unexpected scoreboard")
    rows = BoardRows()
    for league in sport.get("leagues") or []:
        if not isinstance(league, dict):
            continue
        for event in league.get("events") or []:
            try:
                row = parse_event(feed, league, event)
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
                continue
            if row:
                rows.append(row)
                for team in event.get("competitors") or []:
                    if not isinstance(team, dict):
                        continue
                    name, url = team.get("displayName"), team.get("logo")
                    if isinstance(name, str) and isinstance(url, str) and url.startswith("https://a.espncdn.com/i/teamlogos/"):
                        rows.logos[FEEDS[feed], team_key(name)] = url
    return rows


def fetch_board(feed, day):
    sport, _, league = feed.partition("/")
    params = {"sport": sport}
    if league:
        params["league"] = league
    params["dates"] = day.strftime("%Y%m%d")
    if sport == "soccer":
        params["limit"] = 500
    url = "https://site.web.api.espn.com/apis/personalized/v2/scoreboard/header?" + urlencode(params)
    request = Request(url, headers={"User-Agent": "Sayona/1.0", "Accept": "application/json"})
    with urlopen(request, timeout=12) as response:
        return parse_board(feed, json.load(response))


def unique_finals(rows):
    """Date-only European archives may be one day behind local kickoff."""
    def pairing(row):
        title = unicodedata.normalize("NFKD", row[2].casefold())
        title = "".join(c for c in title if not unicodedata.combining(c))
        return row[1], tuple(sorted(re.split(r"\s+(?:vs\.?|at)\s+", title)))

    timed = set()
    for row in rows:
        if sport_of(row[1]) == "Football" and not row[3].startswith("Final "):
            timed.add((pairing(row), row[0].date()))
    for row in rows:
        if sport_of(row[1]) == "Football" and row[3].startswith("Final "):
            match = pairing(row)
            if any((match, row[0].date() + timedelta(days=d)) in timed for d in (-1, 0, 1)):
                continue
        yield row

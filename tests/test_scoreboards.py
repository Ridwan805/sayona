"""Run with python -m unittest test_scoreboards. No network or personal settings needed."""
from datetime import date, datetime, timedelta
import io
import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from sports.scoreboards import DOMESTIC, INTERNATIONAL, fetch_board, follows, parse_board, sport_of, unique_finals


def event(**changes):
    return {
        "date": "2026-12-14T03:15:00Z", "status": "in", "summary": "Live",
        "name": "Nepal v Canada", "class": {"internationalClassId": "2", "generalClassCard": "ODI"},
        "competitors": [{"displayName": "Nepal", "abbreviation": "NEP", "score": ""},
                        {"displayName": "Canada", "abbreviation": "CAN", "score": "23/1 (3.3/50 ov)"}],
        "link": "https://www.espn.in/cricket/series/21320/game/1561116",
        **changes,
    }


def board(sport, slug, name, *events):
    return {"sports": [{"slug": sport, "leagues": [{"slug": slug, "name": name, "events": events}]}]}


class Scoreboards(unittest.TestCase):
    def test_live_cricket_and_broken_neighbors(self):
        data = board("cricket", "21320", "ICC Qualifier", None, {}, event(date="bad"), event())
        row, = parse_board("cricket", data)
        self.assertEqual(row[2:5], ("Nepal vs Canada · ODI", "LIVE", "CAN 23/1 (3.3/50 ov)"))
        self.assertEqual(row[6], "in")
        self.assertTrue(follows(row[1], {"Cricket"}))
        self.assertTrue(follows(row[1], {INTERNATIONAL}))
        self.assertFalse(follows(row[1], {DOMESTIC, "IPL"}))

    def test_domestic_and_legacy_selections(self):
        data = board("cricket", "8890", "Vijay Hazare Trophy", event(**{"class": {"internationalClassId": "0"}}))
        row, = parse_board("cricket", data)
        self.assertTrue(follows(row[1], {DOMESTIC}))
        self.assertTrue(follows("IPL", {DOMESTIC}))
        self.assertTrue(follows("ICC Men's T20 World Cup", {INTERNATIONAL}))
        self.assertFalse(follows(row[1], {INTERNATIONAL}))

    def test_competitions_and_home_away_scores(self):
        teams = [{"displayName": "Visitors", "homeAway": "away", "score": 0},
                 {"displayName": "Hosts", "homeAway": "home", "score": {"displayValue": "2"}}]
        game = event(status="post", summary="FT", competitors=teams, name="2026 season")
        for slug, expected in [("eng.fa", "FA Cup"), ("eng.1", "Premier League"),
                               ("uefa.champions", "UEFA Champions League"), ("esp.1", "La Liga"),
                               ("fifa.friendly", "International Friendlies"), ("unknown", "Football · Local Cup")]:
            row, = parse_board("soccer", board("soccer", slug, "Local Cup", game))
            self.assertEqual(sport_of(row[1]), "Football")
            self.assertEqual(row[1:5], (expected, "Hosts vs Visitors", "FT", "Hosts 2   |   Visitors 0"))
        row, = parse_board("football/nfl", board("football", "nfl", "NFL", game))
        self.assertEqual(sport_of(row[1]), "NFL")
        self.assertFalse(follows(row[1], {"Football"}))

    def test_schedule_and_final(self):
        data = board("cricket", "21320", "ICC Qualifier", event(status="pre", link="file:///example"),
                     event(status="post", fullStatus={"summary": "Canada won by 1 run"}))
        pre, post = parse_board("cricket", data)
        self.assertEqual(pre[3:], ("Scheduled", "", "", "pre"))
        self.assertEqual(post[3], "Canada won by 1 run")
        self.assertEqual(post[6], "post")

    def test_local_midnight_does_not_duplicate_archive(self):
        day = date(2026, 12, 13)
        archive = (day, "La Liga", "Real Madrid vs Osasuna", "Final · La Liga")
        kickoff = (day + timedelta(days=1), "La Liga", "Osasuna at Real Madrid", "FT")
        earlier = (day - timedelta(days=7), *archive[1:])
        rows = [(datetime.combine(d, datetime.min.time()), *rest) for d, *rest in [archive, kickoff, earlier]]
        self.assertEqual(list(unique_finals(rows)), rows[1:])

    def test_single_day_requests(self):
        for feed, slug in [("cricket", "21320"), ("soccer", "eng.fa"), ("football/nfl", "nfl")]:
            data = board(feed.split("/")[0], slug, "League", event())
            with patch("sports.scoreboards.urlopen", return_value=io.BytesIO(json.dumps(data).encode())) as request:
                self.assertEqual(len(fetch_board(feed, date(2026, 12, 14))), 1)
                params = parse_qs(urlparse(request.call_args.args[0].full_url).query)
                self.assertEqual(params["dates"], ["20261214"])
                if feed == "football/nfl":
                    self.assertEqual(params["league"], ["nfl"])
                if feed == "soccer":
                    self.assertEqual(params["limit"], ["500"])

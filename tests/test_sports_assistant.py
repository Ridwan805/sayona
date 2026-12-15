from datetime import datetime, timedelta
import unittest
from unittest.mock import patch

from sports.scoreboards import parse_board, sport_of, team_key
from sports.sports_assistant import BDT, kickoff_lines, league_pair, match_lines, news_lines, parse_query, retrieve, time_followup
from sports.team_badges import bundled_logos
from test_scoreboards import board, event


class SportsChat(unittest.TestCase):
    now = datetime.fromisoformat("2026-12-14T22:00:00+06:00")
    today = now.date()

    def test_screenshot_request(self):
        query = parse_query("fixtures of la liga today", self.today)
        self.assertEqual(query.feeds(), ["soccer"])
        self.assertEqual(query.terms, ())
        game = (self.now, "La Liga", "Team A vs Team B", "FT", "A 1 | B 0", "", "post")
        upcoming = (self.now + timedelta(hours=4), "La Liga", "Team C vs Team D", "Scheduled", "", "", "pre")
        unrelated = (self.now, "La Liga 2", *game[2:])
        _, lines = match_lines(query, [game, upcoming, unrelated], [game], 0, self.now)
        self.assertEqual(len(lines), 3)
        self.assertIn("Team A", lines[0][0])
        self.assertIn("After midnight", lines[1][0])
        self.assertIn("Team C", lines[2][0])

    def test_dates_filters_and_aliases(self):
        for text, competition, offset in [
            ("UCL results yesterday", "UEFA Champions League", -1),
            ("EPL fixtures tomorrow", "Premier League", 1),
            ("live international cricket scores", "International Cricket", 0),
            ("what NFL games are on today?", "NFL", 0),
            ("FA Cup fixtures 2026-12-15", "FA Cup", 1),
            ("tennis scores today", "Tennis", 0),
        ]:
            q = parse_query(text, self.today)
            self.assertEqual((q.name, q.start, q.terms), (competition, self.today + timedelta(days=offset), ()))
        self.assertEqual(parse_query("Bangladesh cricket results today", self.today).terms, ("bangladesh",))
        self.assertIsNone(parse_query("Is Chrome running?", self.today))
        self.assertIsNone(parse_query("How is the weather today?", self.today))

    @patch("sports.sports_assistant.fetch_board")
    def test_failures_saved_results_and_no_false_live(self, fetch):
        fetch.side_effect = OSError("offline")
        q = parse_query("La Liga results today", self.today)
        rows, failures = retrieve(q, set())
        self.assertEqual(failures, 2)
        final = (self.now, "La Liga", "Home vs Away", "FT", "3-0", "", "post")
        heading, lines = match_lines(q, rows, [final], failures, self.now)
        self.assertIn("unavailable", heading)
        self.assertIn("3-0", lines[0][0])
        q = parse_query("Live La Liga", self.today)
        self.assertNotIn("3-0", match_lines(q, [], [final], 2, self.now)[1][0][0])

    def test_only_requested_league(self):
        q = parse_query("NBA fixtures today", self.today)
        self.assertEqual(q.feeds(), ["basketball/nba"])
        q = parse_query("sports news for pickleball", self.today)
        self.assertEqual(q.news_topic(), "Pickleball")
        q = parse_query("badminton live scores", self.today)
        heading, lines = news_lines(q, [("Badminton", "https://example.com", "Test", "")], [], [])
        self.assertIn("No direct scoreboard", heading)
        self.assertEqual(len(lines), 1)

    def test_dynamic_cricket_badges(self):
        sample = event()
        expected = "https://a.espncdn.com/i/teamlogos/cricket/500/33.png"
        sample["competitors"][0]["logo"] = expected
        rows = parse_board("cricket", board("cricket", "21320", "Qualifier", sample))
        self.assertEqual(rows.logos["Cricket", "nepal"], expected)
        with patch("sports.sports_assistant.fetch_board", return_value=rows):
            q = parse_query("live cricket", self.today)
            merged, _ = retrieve(q, set())
            self.assertEqual(merged.logos, rows.logos)

    def test_bundled_badges(self):
        import sayona
        logos = bundled_logos()
        games = sayona.bundled_sports_fixtures() + sayona.bundled_football_results()
        self.assertTrue(games)
        for _, competition, title, *_ in games:
            for name in title.split(" vs "):
                self.assertIn((sport_of(competition), team_key(name)), logos)

    def test_kickoff_followup_and_midnight(self):
        self.assertEqual(time_followup("in BDT?"), BDT)
        self.assertEqual(time_followup("in Bangladesh time please"), BDT)
        self.assertIsNone(time_followup("When is Liverpool vs Man City in BDT?"))
        kickoff = datetime.fromisoformat("2026-12-31T20:00:00+00:00")
        match = (kickoff, "Premier League", "A vs B", "Scheduled", "", "", "pre")
        _, lines = kickoff_lines([match], BDT)
        self.assertIn("01 Jan 2027, 02:00 AM BDT", lines[0][0])
        self.assertIn("verified kickoff", kickoff_lines([], BDT)[0])

    def test_today_is_not_next_meeting(self):
        fixture = (datetime.fromisoformat("2027-05-08T14:00:00+00:00"), "Premier League",
                   "Manchester City vs Liverpool", "Scheduled", "", "", "pre")
        today = parse_query("When is Liverpool vs Man City today?", self.today)
        self.assertIsNone(league_pair(today))
        _, lines = match_lines(today, [], [fixture], 0, self.now)
        self.assertIn("No matching games", lines[0][0])
        upcoming = parse_query("What time is the match between Liverpool and Manchester City in BDT?", self.today)
        self.assertEqual(league_pair(upcoming), ("Premier League", "364"))
        _, lines = match_lines(upcoming, [fixture], [], 0, self.now)
        self.assertIn("08 May 2027, 08:00 PM", lines[-1][0])

    def test_clock_uses_system_date_without_model(self):
        import sayona
        with patch.object(sayona, "ollama_reply") as model, patch.object(sayona, "datetime") as clock:
            clock.now.return_value = self.now
            answer = sayona.Sayona.local_answer("What year is it?", [], "")
            self.assertIn("14 December 2026", answer)
            model.assert_not_called()

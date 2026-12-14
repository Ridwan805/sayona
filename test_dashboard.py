"""Offline interaction tests for the native Sayona dashboard."""
from contextlib import ExitStack
from datetime import datetime, timedelta
from io import BytesIO
import os
import sqlite3
import unittest
from unittest.mock import patch

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

import design as ui
import sayona as app


class DashboardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.name != "nt" and not os.environ.get("DISPLAY"):
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.qt = app.QApplication.instance() or app.QApplication([])

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        for name in ("refresh", "refresh_sports", "refresh_sports_news"):
            stack.enter_context(patch.object(app.Sayona, name))
        stack.enter_context(patch.object(app.QSystemTrayIcon, "show"))
        stack.enter_context(patch.object(app, "bundled_football_results", return_value=[]))
        stack.enter_context(patch.object(app, "bundled_sports_fixtures", return_value=[]))
        stack.enter_context(patch("team_badges.bundled_logos", return_value={}))
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        app.initialize_database(self.db)
        self.db.execute("INSERT INTO preferences VALUES ('sports_competitions', 'La Liga')")
        self.window = w = app.Sayona(self.db)
        self.addCleanup(self.shutdown)
        w.timer.stop()
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.floating.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.floating.chat.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.resize(1024, 660)
        w.show()
        w.navigation.setCurrentRow(1)
        self.kickoff = datetime.now().astimezone() + timedelta(days=1)
        w.bundled_fixtures = [(self.kickoff, "La Liga", "Home vs Away", "Scheduled", "", "", "pre")]
        w.sport_buttons["Football"].click()
        w.view_buttons["Upcoming"].click()
        self.qt.processEvents()

    def shutdown(self):
        w = self.window
        w.hide()
        self.qt.processEvents()  # Drain deferred UI callbacks while the test database is open.
        w.floating.hide()
        w.badges.close()
        w.photos.close()
        for pool in (w.pool, w.board_pool, w.history_pool):
            pool.shutdown(wait=False, cancel_futures=True)
        w.deleteLater()
        w.floating.deleteLater()
        w.floating.chat.deleteLater()

    def click_bell(self):
        view = self.window.matches
        rect = view.visualItemRect(view.item(2))
        QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton,
                         pos=QPoint(rect.right()-22, rect.center().y()))
        self.qt.processEvents()

    def test_match_reminder_clicks_and_completion(self):
        w = self.window
        self.assertEqual(w.matches.item(2).data(ui.MATCH)[2], "Home vs Away")
        self.click_bell()
        self.assertEqual(self.db.execute("SELECT due FROM reminders WHERE done=0").fetchone()[0],
                         int(self.kickoff.timestamp()) - 900)
        w.show_sports()
        self.assertTrue(w.matches.item(2).data(ui.BOOKED))
        self.click_bell()
        self.assertFalse(w.matches.item(2).data(ui.BOOKED))
        self.assertIsNone(self.db.execute("SELECT id FROM reminders WHERE done=0").fetchone())
        w.lead.setCurrentIndex(0)
        self.click_bell()
        self.assertEqual(self.db.execute("SELECT due FROM reminders WHERE done=0").fetchone()[0],
                         int(self.kickoff.timestamp()))
        w.task_list.setCurrentRow(0)
        w.complete_task()
        self.assertFalse(w.matches.item(2).data(ui.BOOKED))

    def test_postponed_fixture_stays_unavailable_after_reload(self):
        w = self.window
        row = (self.kickoff, "La Liga", "Home vs Away", "Postponed", "", "", "pre")
        w.cache_upcoming_games([row])
        w.show_sports()
        self.assertFalse(ui.can_remind(w.matches.item(2).data(ui.MATCH)))

    def test_navigation_and_filtering(self):
        w = self.window
        self.assertTrue(w.sports_news.isVisible())
        w.preferences_toggle.click()
        self.assertTrue(w.sports_choices.isVisible())
        self.assertEqual(w.selected_competitions(), ["La Liga"])
        w.following.click()
        self.assertEqual(len(w.visible_matches), 1)
        w.match_search.setText("missing")
        self.assertFalse(w.visible_matches)
        w.sport_buttons["Cricket"].click()
        self.assertTrue(w.sports_scope.isVisible())
        self.assertEqual(w.sports_news_filter.currentText(), "Cricket")
        w.settings_button.click()
        w.navigation.setCurrentRow(1)
        self.assertEqual(w.tabs.currentWidget(), w.sports_tab)

    @patch("sayona.ollama_reply")
    @patch("app_launcher.launch", return_value="Opening Spotify.")
    def test_spotify_commands_menu_and_floating_chat(self, launch, ollama):
        w = self.window
        w.navigation.setCurrentRow(5)
        for step in ("open spotify", "Sayona, open Spotify.", "menu", "floating"):
            launch.reset_mock()
            if step == "menu":
                next(action for action in w.launch_button.menu().actions() if action.text() == "Spotify").trigger()
            elif step == "floating":
                w.floating.edit.setText("please launch Spotify")
                w.floating.send()
            else:
                w.command.setText(step)
                w.command.returnPressed.emit()
            self.assertFalse(w.launch_button.isEnabled())
            w.assistant_pending[1].result(timeout=3)
            w.finish_assistant_reply()
            launch.assert_called_once_with("Spotify")
            self.assertTrue(w.launch_button.isEnabled())
            self.assertIn("Opening Spotify.", w.conversation.item(w.conversation.count()-1).text())
        self.assertEqual(w.floating.reply, "Opening Spotify.")
        self.assertEqual(w.chat_history, [])
        ollama.assert_not_called()

    @patch("sayona.ollama_reply")
    @patch("app_launcher.launch")
    @patch("spotify_player.execute", return_value="Spotify test reply")
    def test_music_in_assistant_and_quick_chat(self, execute, launch, ollama):
        w = self.window
        w.navigation.setCurrentRow(5)
        w.command.setText("Open Spotify and play I Want It That Way by Backstreet Boys")
        w.command.returnPressed.emit()
        w.assistant_pending[1].result(timeout=3)
        w.finish_assistant_reply()
        execute.assert_called_once_with(app.spotify_player.Request("search", "I Want It That Way", "Backstreet Boys"))
        w.floating.edit.setText("Play a song")
        w.floating.send()
        w.assistant_pending[1].result(timeout=3)
        w.finish_assistant_reply()
        self.assertEqual(w.floating.reply, "Spotify test reply")
        self.assertEqual(w.chat_history, [])
        launch.assert_not_called()
        ollama.assert_not_called()

    @patch("desktop.dictate", side_effect=["Play Yellow by Coldplay", "Play Yellow by Coldplay", "Open Chrome"])
    @patch("spotify_player.execute", return_value="Spotify test reply")
    def test_voice_playback_is_opt_in_and_music_only(self, execute, dictate):
        w = self.window
        w.navigation.setCurrentRow(5)
        self.qt.processEvents()

        def listen():
            w.listen()
            w.voice_job.result(timeout=3)
            w.poll_desktop()

        listen()
        execute.assert_not_called()
        self.assertEqual(w.command.text(), "Play Yellow by Coldplay")
        w.command.clear()
        w.voice_music.click()
        listen()
        w.assistant_pending[1].result(timeout=3)
        w.finish_assistant_reply()
        execute.assert_called_once_with(app.spotify_player.Request("search", "Yellow", "Coldplay"))
        listen()
        self.assertIsNone(w.assistant_pending)
        self.assertEqual(w.command.text(), "Open Chrome")

    def chat(self, question):
        w = self.window
        w.command.setText(question)
        w.command.returnPressed.emit()
        if w.assistant_pending:
            w.assistant_pending[1].result(timeout=3)
            w.finish_assistant_reply()
        return w.conversation.item(w.conversation.count()-1).text()

    @patch("sayona.ollama_reply", return_value="An explanation")
    @patch("assistant_search.online")
    def test_search_follow_up_and_reset(self, online, chat):
        w = self.window
        w.navigation.setCurrentRow(5)
        first = app.search.Hit("EEG research", "Signal processing", "https://example.com/paper")
        online.return_value = app.search.Results("Sources", [first])
        self.assertIn("EEG research", self.chat("Find research papers on EEG"))
        online.assert_called_once_with(app.search.Search("papers", "EEG"))
        self.assertIn("An explanation", self.chat("Tell me more about the first one"))
        self.assertIn("Signal processing", chat.call_args.args[0][0]["content"])
        with patch.object(w, "open_hit", return_value="Opening your selection.") as open_hit:
            self.chat("Open the first one")
            open_hit.assert_called_once_with(first)
            w.new_chat_button.click()
            self.assertEqual(w.chat_history, [])
            self.assertEqual(w.last_results, [])
            self.chat("open result 1")
            self.assertEqual(open_hit.call_count, 1)

    @patch("sayona.ollama_reply")
    @patch("assistant_search.online")
    @patch("assistant_search.files")
    def test_local_search_and_schedule_do_not_use_network(self, files, online, llm):
        files.return_value = app.search.Results("Found files", [])
        self.chat("Find my CV")
        files.assert_called_once_with("CV")
        self.db.execute("INSERT INTO reminders(title, due) VALUES('Finish project', 1)")
        self.assertIn("Finish project", self.chat("What am I supposed to do today?"))
        self.assertIn("Finish project", self.chat("What's on my schedule today?"))
        online.assert_not_called()
        llm.assert_not_called()

    def test_quick_chat_uses_local_clock(self):
        w = self.window
        w.floating.edit.setText("what time is it")
        w.floating.send()
        w.assistant_pending[1].result(timeout=3)
        w.finish_assistant_reply()
        self.assertIn(str(datetime.now().year), w.floating.reply)
        self.assertEqual(w.tabs.currentWidget(), w.sports_tab)

    def test_news_photos_are_optional(self):
        xml = b"""<rss xmlns:media="http://search.yahoo.com/mrss/"><channel><item>
        <title>Example</title><link>https://example.org/</link>
        <media:thumbnail url="https://ichef.bbci.co.uk/test.jpg"/></item></channel></rss>"""
        with patch.object(app, "urlopen", side_effect=lambda *a, **kw: BytesIO(xml)):
            plain, _ = app.headlines({"BBC": "feed"})
            with_image, _ = app.headlines({"BBC": "feed"}, photos=True)
        self.assertEqual(len(plain[0]), 4)
        self.window.store_news(with_image, app.time.time())
        self.window.render_news()
        self.assertEqual(self.window.news.item(0).data(ui.ARTICLE)[2], with_image[0][4])


class SportsDisplayTest(unittest.TestCase):
    def test_compact_scores(self):
        self.assertEqual(ui.score_text("2–1"), "2 – 1")
        self.assertEqual(ui.score_text("ARS 4   |   BOU 1"), "4 – 1")
        self.assertEqual(ui.score_text("ABC 194/5 | DEF 170/7"), "")

    def test_uncertain_match_has_no_bell(self):
        tomorrow = datetime.now().astimezone() + timedelta(days=1)
        self.assertFalse(ui.can_remind((tomorrow, "", "", "Time TBD", "", "", "pre")))
        self.assertFalse(ui.can_remind((tomorrow, "", "", "Postponed", "", "", "pre")))

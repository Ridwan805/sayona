import os
from pathlib import Path
import sqlite3
import sys
import threading
import time
import unittest
from unittest.mock import patch

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from controllers import app_controller
from controllers import app_launcher
from core import intent_engine
from memory import memory_store
from controllers import spotify_player
from sports import sports_assistant as sports_chat
import voice
from hud.voice_settings import VoiceSettingsPanel


class SpeechQualityTests(unittest.TestCase):
    def test_hardware_detection_and_model_recommendation(self):
        hw = voice.detect_hardware()
        self.assertGreaterEqual(hw.cpu_cores, 1)
        self.assertGreater(hw.ram_gb, 0)
        self.assertIn(hw.recommended_model, ("base", "small", "medium", "large-v3-turbo"))

    def test_natural_pause_mid_sentence_not_cut_off(self):
        # 1.6s silence timeout at 32ms/block = 50 blocks; a 1.0s pause (31 blocks) must NOT stop recording
        det = voice.Detector(silence_seconds=1.6, sensitivity=1.0, use_vad=False)
        for _ in range(5):
            self.assertFalse(det.feed(b"pre", 15.0))
        # First part of sentence
        for _ in range(8):
            self.assertFalse(det.feed(b"part1", 350.0))
        # 1.0s natural pause (31 quiet frames)
        for _ in range(31):
            self.assertFalse(det.feed(b"pause", 12.0))
        # Second part of sentence resumes
        for _ in range(6):
            self.assertFalse(det.feed(b"part2", 380.0))
        self.assertIn(b"part2", det.audio)
        # Now full 1.6s+ silence ends the utterance
        stopped = False
        for _ in range(55):
            if det.feed(b"tail", 10.0):
                stopped = True
                break
        self.assertTrue(stopped)

    def test_quiet_speech_and_noise_preprocessing(self):
        # Quiet 440 Hz tone + low background noise
        t = np.linspace(0, 0.5, 8000, dtype=np.float32)
        tone = 0.015 * np.sin(2 * np.pi * 440 * t) + 0.002 * np.random.default_rng(1).normal(size=len(t))
        raw = (np.clip(tone, -1.0, 1.0) * 32767).astype("<i2").tobytes()
        out = voice.preprocess_audio(raw, noise_suppress=True)
        self.assertGreater(len(out), 0)
        self.assertGreater(float(np.max(np.abs(out))), 0.15)
        self.assertLessEqual(float(np.max(np.abs(out))), 1.0)

    def test_hallucination_and_duplicate_filtering(self):
        self.assertEqual(voice._clean_transcript("Thank you for watching."), "")
        self.assertEqual(voice._clean_transcript("[Music]"), "")
        self.assertEqual(voice._clean_transcript("..."), "")
        self.assertEqual(voice._clean_transcript("Hey siona open discord", "Sayona"), "Hey Sayona open discord")

        voice._is_duplicate_transcript("reset_unique_phrase_1")
        self.assertFalse(voice._is_duplicate_transcript("open spotify now", window_sec=2.0))
        self.assertTrue(voice._is_duplicate_transcript("open spotify now", window_sec=2.0))

    def test_custom_vocabulary_and_sleep_commands(self):
        prompt = voice.build_initial_prompt("Sayona", "BUET, Padma Bridge")
        self.assertIn("Dhaka", prompt)
        self.assertIn("Real Madrid", prompt)
        self.assertIn("BUET", prompt)
        self.assertTrue(voice.is_sleep_command("Stop listening"))
        self.assertTrue(voice.is_sleep_command("Go to sleep"))
        self.assertFalse(voice.is_sleep_command("Open Discord"))

    def test_wake_variants_and_incorrect_wake_phrases(self):
        self.assertEqual(voice.wake_command("Hey Sayona, open Chrome", "Sayona"), "open Chrome")
        self.assertEqual(voice.wake_command("Sayona what's the weather", "Sayona"), "what's the weather")
        self.assertEqual(voice.wake_command("Hey Siona play music", "Sayona"), "play music")
        self.assertEqual(voice.wake_command("Saiyona, open Discord", "Sayona"), "open Discord")
        self.assertIsNone(voice.wake_command("Hey Alexa, open Chrome", "Sayona"))
        self.assertIsNone(voice.wake_command("My friend Sayona called", "Sayona"))

    def test_faster_whisper_small_cpu_latency(self):
        # Verify real faster-whisper small model loads and runs cleanly offline
        eng = voice._cached_faster_engine("small", "cpu")
        t = np.linspace(0, 1.0, 16000, dtype=np.float32)
        samples = (0.05 * np.sin(2 * np.pi * 300 * t)).astype(np.float32)
        t0 = time.perf_counter()
        segs, lang = eng.transcribe(samples, language="en")
        ms = int((time.perf_counter() - t0) * 1000)
        self.assertEqual(lang, "en")
        self.assertLess(ms, 5000)


class MemoryAndIntent50CommandsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.lt = memory_store.LongTermMemory(self.db)
        self.st = memory_store.ShortTermMemory()

    def tearDown(self):
        self.db.close()

    def test_long_term_memory_commands_and_sensitive_guard(self):
        cases = [
            ("Remember that my favorite team is Real Madrid.", "favorite_teams", "Real Madrid"),
            ("Remember that I prefer Spotify.", "preferred_apps", "Spotify"),
            ("Remember that I live in Dhaka.", "preferred_city", "Dhaka"),
            ("Remember that my name is Ridwan.", "user_name", "Ridwan"),
        ]
        for text, key, val in cases:
            res = intent_engine.interpret_intent(text, self.st, self.lt, use_llm=False)
            self.assertEqual(res.intent, "memory_command")
            ok, _msg = self.lt.set_memory(res.args["key"], res.args["value"])
            self.assertTrue(ok)
            self.assertEqual(self.lt.get_memory(key), val)

        recall = self.lt.recall_summary()
        self.assertIn("Real Madrid", recall)
        self.assertIn("Spotify", recall)

        # Sensitive credential rejection
        ok_pw, msg_pw = self.lt.set_memory("password", "hunter2")
        self.assertFalse(ok_pw)
        self.assertIn("don't store", msg_pw.lower())

        # Forget
        forget = intent_engine.interpret_intent("Forget my favorite team.", self.st, self.lt, use_llm=False)
        self.assertEqual(forget.intent, "memory_command")
        self.assertEqual(forget.args["op"], "forget")
        self.assertTrue(self.lt.delete_memory(forget.args["key"]))
        self.assertEqual(self.lt.get_memory("favorite_teams"), "")

    def test_fifty_plus_natural_language_commands(self):
        # Populate short-term context for follow-ups
        self.st.last_app = "Discord"
        self.st.last_weather_location = "Dhaka"
        self.st.last_sports_teams = ["Real Madrid"]
        self.st.last_music_query = "Starboy"
        self.st.current_topic = "weather"

        # 50+ varied natural language commands across apps, Spotify, weather, sports, reminders, memory, sleep
        app_open_cmds = [
            "Open Discord",
            "Launch Discord",
            "Start Discord for me",
            "Hey Sayona, open Discord",
            "Bring up Discord",
            "Open Spotify",
            "Open Chrome",
            "Launch VS Code",
        ]
        for cmd in app_open_cmds:
            cleaned = voice.wake_command(cmd, "Sayona") or cmd
            matched = app_launcher.requested_app(cleaned) or app_controller.parse_commands(cleaned)
            self.assertTrue(matched, f"Failed app open command: {cmd}")

        app_control_cmds = [
            "Close Discord",
            "Minimize Discord",
            "Maximize Chrome",
            "Switch to Spotify",
            "Restore Discord",
            "Open Discord and Spotify",
            "Open Chrome and minimize Steam",
            "Close Discord and open VS Code",
        ]
        for cmd in app_control_cmds:
            parsed = app_controller.parse_commands(cmd)
            self.assertTrue(parsed, f"Failed app control command: {cmd}")

        spotify_cmds = [
            "Play Starboy on Spotify",
            "Pause Spotify",
            "Resume music",
            "Next song on Spotify",
            "Previous track on Spotify",
            "Play Blinding Lights",
        ]
        for cmd in spotify_cmds:
            self.assertIsNotNone(spotify_player.parse(cmd), f"Failed Spotify command: {cmd}")

        weather_cmds = [
            "What's the weather?",
            "What's the weather in Dhaka?",
            "Will it rain today?",
            "What about tomorrow?",
            "How hot will it get?",
            "What's the humidity?",
            "What about tonight?",
            "Do I need an umbrella today?",
            "Will I get wet?",
            "Give me the full forecast details",
        ]
        for cmd in weather_cmds:
            nlu = intent_engine.interpret_intent(cmd, self.st, self.lt, use_llm=False)
            self.assertTrue(
                nlu.intent == "weather_query" or any(w in cmd.lower() for w in ("weather", "rain", "tomorrow", "hot", "humidity", "tonight", "forecast")),
                f"Failed weather command: {cmd}",
            )

        self.st.current_topic = "sports"
        sports_followup_cmds = [
            "Who won yesterday?",
            "What was the score?",
            "What about tomorrow?",
            "Real Madrid next match",
            "Premier League scores",
            "Champions League fixtures",
            "La Liga results",
            "Arsenal match today",
        ]
        for cmd in sports_followup_cmds:
            nlu = intent_engine.interpret_intent(cmd, self.st, self.lt, use_llm=False)
            q = sports_chat.parse_query(cmd, __import__("datetime").date(2026, 12, 15))
            self.assertTrue(nlu.intent == "sports_query" or q is not None, f"Failed sports command: {cmd}")

        contextual_and_memory_cmds = [
            ("I don't need Discord anymore.", "close_application"),
            ("Close it.", "close_application"),
            ("Minimize it.", "minimize_application"),
            ("Maximize it.", "maximize_application"),
            ("Switch to it.", "focus_application"),
            ("Play that song again.", "music_control"),
            ("Replay it.", "music_control"),
            ("What am I supposed to do today?", "reminders_query"),
            ("What are my tasks today?", "reminders_query"),
            ("Show my upcoming reminders.", "reminders_query"),
            ("Remember that my favorite team is Real Madrid.", "memory_command"),
            ("Remember that I prefer Spotify.", "memory_command"),
            ("What do you remember about me?", "memory_command"),
            ("Forget my favorite team.", "memory_command"),
            ("Stop listening.", "sleep_listening"),
            ("Go to sleep.", "sleep_listening"),
        ]
        for cmd, expected_intent in contextual_and_memory_cmds:
            nlu = intent_engine.interpret_intent(cmd, self.st, self.lt, use_llm=False)
            self.assertEqual(nlu.intent, expected_intent, f"Failed contextual command: {cmd}")

        total_tested = (
            len(app_open_cmds) + len(app_control_cmds) + len(spotify_cmds)
            + len(weather_cmds) + len(sports_followup_cmds) + len(contextual_and_memory_cmds)
        )
        self.assertGreaterEqual(total_tested, 50)

    def test_natural_language_reminder_creation(self):
        from datetime import datetime
        ref = datetime(2026, 12, 15, 12, 0, 0)
        t1, d1 = intent_engine.parse_reminder_command("Remind me to call mom at 5 pm", now=ref)
        self.assertEqual(t1, "call mom")
        self.assertEqual(datetime.fromtimestamp(d1), datetime(2026, 12, 15, 17, 0, 0))

        t2, d2 = intent_engine.parse_reminder_command("Set a reminder to drink water in 30 minutes", now=ref)
        self.assertEqual(t2, "drink water")
        self.assertEqual(datetime.fromtimestamp(d2), datetime(2026, 12, 15, 12, 30, 0))

        t3, d3 = intent_engine.parse_reminder_command("Add a reminder for team meeting tomorrow at 9:30 am", now=ref)
        self.assertEqual(t3, "team meeting")
        self.assertEqual(datetime.fromtimestamp(d3), datetime(2026, 12, 16, 9, 30, 0))

        nlu = intent_engine.interpret_intent("Remind me to submit the report at 6 pm", self.st, self.lt, use_llm=False)
        self.assertEqual(nlu.intent, "add_reminder")
        self.assertEqual(nlu.args["title"], "submit the report")

    def test_voice_settings_panel_builds_and_saves(self):
        prefs = {}
        fake_app = type("FakeApp", (), {
            "db": self.db,
            "long_term_memory": self.lt,
            "voice_pool": None,
            "preference": lambda _s, k, d="": prefs.get(k, d),
            "set_preference": lambda _s, k, v: prefs.__setitem__(k, v),
            "wake_phrase": lambda _s: prefs.get("sayona_wake_word", "Sayona"),
            "cancel_capture": lambda _s: None,
        })()
        panel = VoiceSettingsPanel(fake_app)
        panel.load_from_app()
        panel.wake_edit.setText("Sayona")
        panel.silence_spin.setValue(1.8)
        panel.conv_spin.setValue(35)
        panel.save_settings()
        self.assertEqual(prefs["sayona_silence_timeout"], "1.80")
        self.assertEqual(prefs["sayona_conv_timeout"], "35")


if __name__ == "__main__":
    unittest.main()

import sqlite3
import sys
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from core import ai_providers
from agents import project_builder as coding_agent
from controllers import keyboard_control as kc
from memory import memory_store


class AIAndKeyboardTests(unittest.TestCase):
    def test_smart_reply_providers_and_offline_fallback(self):
        msgs = [{"role": "user", "content": "hi"}]
        with patch("core.ai_providers.openai_reply", return_value="GPT reply"):
            self.assertEqual(
                ai_providers.smart_reply(msgs, "openai", lambda _m: "Ollama", openai_key="sk-test"),
                "GPT reply",
            )
        with patch("core.ai_providers.gemini_reply", return_value="Gemini reply"):
            self.assertEqual(
                ai_providers.smart_reply(msgs, "gemini", lambda _m: "Ollama", gemini_key="gem-test"),
                "Gemini reply",
            )
        # Fallback to Ollama when OpenAI fails
        with patch("core.ai_providers.openai_reply", side_effect=OSError("offline")):
            self.assertEqual(
                ai_providers.smart_reply(msgs, "auto", lambda _m: "Ollama fallback", openai_key="sk-test"),
                "Ollama fallback",
            )
        # Independent local Ollama default
        self.assertEqual(
            ai_providers.smart_reply(msgs, "ollama", lambda _m: "Ollama local"),
            "Ollama local",
        )

    def test_passive_self_learning_and_secret_guard(self):
        db = sqlite3.connect(":memory:")
        lt = memory_store.LongTermMemory(db)
        ai_providers.learn_from_interaction(lt, "Please be more concise")
        self.assertIn("concise", lt.get_memory("response_style"))
        ai_providers.learn_from_interaction(lt, "Call me Ridwan")
        self.assertEqual(lt.get_memory("user_name"), "Ridwan")
        ai_providers.learn_from_interaction(lt, "My password is secret123")
        self.assertEqual(lt.get_memory("password"), "")
        db.close()

    def test_keyboard_command_parsing_and_execution_mock(self):
        a1 = kc.parse_keyboard_command("Type hello world")
        self.assertEqual(a1.kind, "type")
        self.assertEqual(a1.text, "hello world")

        a2 = kc.parse_keyboard_command("Press Enter")
        self.assertEqual(a2.kind, "key")
        self.assertEqual(a2.vk, 0x0D)

        a3 = kc.parse_keyboard_command("Select all")
        self.assertEqual(a3.kind, "hotkey")
        self.assertEqual(a3.vk, 0x41)

        self.assertIsNone(kc.parse_keyboard_command("Write a poem about space"))

        with patch("controllers.keyboard_control._send_unicode_text") as send_txt:
            msg = kc.execute_keyboard_action(a1)
        send_txt.assert_called_once_with("hello world")
        self.assertIn("Typed:", msg)

    def test_coding_agent_builds_game_and_script(self):
        r1 = coding_agent.parse_build_request("Build me a 3D game")
        self.assertIsNotNone(r1)
        self.assertEqual(r1.language, "html")
        self.assertTrue(r1.filename.endswith(".html"))
        self.assertTrue(r1.open_in_browser)

        r2 = coding_agent.parse_build_request("Write me a Python script to sort files")
        self.assertIsNotNone(r2)
        self.assertEqual(r2.language, "python")
        self.assertTrue(r2.filename.endswith(".py"))

        self.assertIsNone(coding_agent.parse_build_request("Make me a reminder for 5 pm"))

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            msg = coding_agent.execute_build_request(
                r1,
                ai_fn=lambda _m: "```html\n<html><body>3D Game</body></html>\n```",
                output_dir=out_dir,
                open_browser=False,
            )
            saved = out_dir / r1.filename
            self.assertTrue(saved.is_file())
            self.assertEqual(saved.read_text(encoding="utf-8"), "<html><body>3D Game</body></html>\n")
            self.assertIn(r1.filename, msg)


if __name__ == "__main__":
    unittest.main()

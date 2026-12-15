import os
import unittest
from unittest.mock import patch

os.environ.setdefault("APPDATA", os.path.expanduser("~"))
import sayona


class AppLookup(unittest.TestCase):
    def test_local_questions(self):
        for question in ("What apps are running?", "Which applications are currently open on my PC?",
                         "Show open apps", "List my programs", "What's running on my PC right now?"):
            self.assertEqual(sayona.app_query(question), {}, question)
        self.assertEqual(sayona.app_query("Is Chrome open?"), {"chrome": "chrome.exe"})
        self.assertEqual(sayona.app_query("Is Discord running?"), {"discord": "Discord.exe"})

    def test_other_questions_do_not_trigger_lookup(self):
        for question in ("How can I give apps access?", "What are open source apps?",
                         "What is Windows running on?", "Close Chrome", "What's the weather?"):
            self.assertIsNone(sayona.app_query(question), question)

    @patch("sayona.subprocess.run")
    def test_snapshot(self, run):
        run.return_value.stdout = "chrome\nchrome\nCode\nNotepad\n"
        answer = sayona.open_apps_answer()
        self.assertEqual(answer.count("Google Chrome"), 1)
        self.assertIn("VS Code", answer)
        self.assertIn("Notepad", answer)
        script = run.call_args.args[0][-1]
        self.assertIn("MainWindowHandle", script)
        self.assertNotIn("MainWindowTitle", script)
        run.return_value.stdout = ""
        self.assertIn("no apps", sayona.open_apps_answer())
        run.side_effect = PermissionError()
        self.assertIn("Task Manager", sayona.open_apps_answer())

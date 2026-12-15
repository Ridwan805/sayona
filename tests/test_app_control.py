"""Tests for universal Windows application discovery, matching, multi-commands, and safe closing."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from controllers import app_controller as ctrl
from controllers import app_registry as reg


def _sample_apps():
    return [
        reg.AppEntry("Discord", r"C:\Apps\Discord.exe", "path", "Start Menu", ["discord"], "Discord.exe"),
        reg.AppEntry("Spotify", r"C:\Apps\Spotify.exe", "path", "Start Menu", ["spotify"], "Spotify.exe"),
        reg.AppEntry("Google Chrome", r"C:\Apps\chrome.exe", "path", "Start Menu", ["google", "chrome"], "chrome.exe"),
        reg.AppEntry("Visual Studio Code", r"C:\Apps\Code.exe", "path", "Start Menu", ["visual", "studio", "code"], "Code.exe"),
        reg.AppEntry("Microsoft Excel", r"C:\Apps\EXCEL.EXE", "path", "Start Menu", ["microsoft", "excel"], "EXCEL.EXE"),
        reg.AppEntry("Microsoft PowerPoint", r"C:\Apps\POWERPNT.EXE", "path", "Start Menu", ["microsoft", "powerpoint"], "POWERPNT.EXE"),
        reg.AppEntry("Google Antigravity", r"C:\Apps\Antigravity.exe", "path", "Start Menu", ["google", "antigravity"], "Antigravity.exe"),
        reg.AppEntry("Calculator", "shell:AppsFolder\\calc", "appid", "Store", ["calculator"]),
        reg.AppEntry("Steam", r"C:\Apps\steam.exe", "path", "Start Menu", ["steam"], "steam.exe"),
    ]


class UniversalAppControlTests(unittest.TestCase):
    def test_discovery_db_roundtrip_and_custom_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            app_dir = Path(tmp) / "MyTool"
            app_dir.mkdir()
            exe = app_dir / "MyTool.exe"
            exe.write_bytes(b"")
            apps = reg.discover_apps(extra_folders=[tmp])
            self.assertTrue(any(a.name == "MyTool" and a.source == "Custom" for a in apps))

            db = sqlite3.connect(":memory:")
            db.execute("CREATE TABLE app_index (name TEXT PRIMARY KEY, launch TEXT NOT NULL, kind TEXT NOT NULL, source TEXT NOT NULL, ids TEXT NOT NULL, process_hint TEXT NOT NULL)")
            reg.save_index_to_db(db, _sample_apps())
            loaded = reg.load_index_from_db(db)
            self.assertEqual(len(loaded), len(_sample_apps()))

    def test_aliases_fuzzy_ambiguity_and_low_confidence(self):
        apps = _sample_apps()
        self.assertEqual(reg.match_apps("vs code", apps).app.name, "Visual Studio Code")
        self.assertEqual(reg.match_apps("ppt", apps).app.name, "Microsoft PowerPoint")
        self.assertEqual(reg.match_apps("antigravity", apps).app.name, "Google Antigravity")
        self.assertEqual(reg.match_apps("mychat", apps, {"mychat": "Discord"}).app.name, "Discord")
        self.assertEqual(reg.match_apps("dischord", apps).app.name, "Discord")

        ambig_apps = [
            reg.AppEntry("Note Pad", "a", "path", "Start Menu", ["note", "pad"]),
            reg.AppEntry("Note App", "b", "path", "Start Menu", ["note", "app"]),
        ]
        res = reg.match_apps("note", ambig_apps)
        self.assertEqual(res.status, "ambiguous")
        self.assertEqual(len(res.candidates), 2)

        low = reg.match_apps("discor", [reg.AppEntry("Discord", "a", "path", "Start Menu", [])])
        self.assertIn(low.status, ("low", "match"))

    def test_natural_language_and_multi_commands(self):
        self.assertEqual(ctrl.parse_commands("Open Discord."), [ctrl.AppAction("open", "Discord")])
        self.assertEqual(ctrl.parse_commands("Can you please start Discord for me?"), [ctrl.AppAction("open", "Discord")])
        self.assertEqual(ctrl.parse_commands("Bring up Discord"), [ctrl.AppAction("open", "Discord")])
        self.assertEqual(ctrl.parse_commands("Minimize Discord"), [ctrl.AppAction("minimize", "Discord")])
        self.assertEqual(ctrl.parse_commands("Switch to Discord"), [ctrl.AppAction("focus", "Discord")])
        self.assertEqual(ctrl.parse_commands("Close this tab"), [ctrl.AppAction("browser_tab")])

        chained = ctrl.parse_commands("Open Chrome and minimize Steam")
        self.assertEqual(chained, [ctrl.AppAction("open", "Chrome"), ctrl.AppAction("minimize", "Steam")])

        three = ctrl.parse_commands("Open Excel, Chrome and Calculator")
        self.assertEqual(three, [
            ctrl.AppAction("open", "Excel"),
            ctrl.AppAction("open", "Chrome"),
            ctrl.AppAction("open", "Calculator"),
        ])

        exc = ctrl.parse_commands("Close everything except Chrome and Spotify")
        self.assertEqual(exc, [ctrl.AppAction("close_except", except_targets=["Chrome", "Spotify"])])

    def test_protected_unsaved_and_bulk_confirm(self):
        status, msg = reg.close_application("explorer.exe")
        self.assertEqual(status, "protected")
        status_self, _ = reg.close_application("Sayona")
        self.assertEqual(status_self, "protected")

        apps = _sample_apps()
        running = [
            reg.RunningApp("Microsoft Excel", "EXCEL", 101, "", True),
            reg.RunningApp("Discord", "Discord", 102, "", True),
            reg.RunningApp("Google Chrome", "chrome", 103, "", True),
        ]
        # Bulk close_except requires confirmation
        bulk = ctrl.execute_actions(ctrl.parse_commands("Close everything except Chrome"), apps, running)
        self.assertIsNotNone(bulk["pending"])
        self.assertEqual(bulk["pending"]["kind"], "bulk_close")

        # Unsaved document protection
        with patch("controllers.app_registry.close_application", return_value=("unsaved", "Microsoft Excel is waiting for you to save your document.")):
            res = ctrl.execute_actions([ctrl.AppAction("close", "Excel")], apps, running)
        self.assertIn("save your document", res["reply"])
        self.assertEqual(res["pending"]["kind"], "force_close")

        # Browser tab refusal
        tab_res = ctrl.execute_actions(ctrl.parse_commands("Close this tab"), apps, running)
        self.assertIn("not an individual browser tab", tab_res["reply"])

    def test_ollama_structured_action_validation(self):
        fake_reply = '[{"action":"open","target":"Discord"},{"action":"rm -rf /","target":"bad"}]'
        parsed = ctrl.interpret_with_ollama("Could you get Discord ready?", ["Discord"], lambda _m: fake_reply)
        self.assertEqual(parsed, [ctrl.AppAction("open", "Discord")])

    def test_natural_close_commands_and_asr_typos(self):
        close_phrases = [
            ("Close Discord.", "Discord"),
            ("Close Google Chrome.", "Google Chrome"),
            ("Shut down Spotify.", "Spotify"),
            ("Exit Steam.", "Steam"),
            ("Close VS Code.", "VS Code"),
            ("Close Antigravity.", "Antigravity"),
            ("Can you close Chrome for me?", "Chrome"),
            ("Close Notepad", "Notepad"),
            ("Close Calculator", "Calculator"),
        ]
        for phrase, expected_target in close_phrases:
            parsed = ctrl.parse_commands(phrase)
            self.assertIsNotNone(parsed, f"Failed to parse: {phrase}")
            self.assertEqual(parsed[0].action, "close")
            self.assertEqual(parsed[0].target, expected_target)

        apps = _sample_apps() + [reg.AppEntry("Notepad", r"C:\Windows\notepad.exe", "path", "System", ["notepad"], "notepad.exe")]
        self.assertEqual(reg.match_apps("this cord", apps).app.name, "Discord")
        self.assertEqual(reg.match_apps("crome", apps).app.name, "Google Chrome")
        self.assertEqual(reg.match_apps("vs coat", apps).app.name, "Visual Studio Code")
        self.assertEqual(reg.match_apps("note pad", apps).app.name, "Notepad")
        self.assertEqual(reg.match_apps("anti gravity", apps).app.name, "Google Antigravity")
        self.assertIn("Code", reg.resolve_process_stems("Visual Studio Code"))
        self.assertIn("chrome", reg.resolve_process_stems("Google Chrome"))
        self.assertIn("CalculatorApp", reg.resolve_process_stems("Calculator"))

    def test_close_verification_states_and_just_opened_context(self):
        from core import intent_engine
        from memory import memory_store

        st = memory_store.ShortTermMemory(last_app="Discord")
        nlu = intent_engine.interpret_intent("Close the application I just opened.", st, use_llm=False)
        self.assertEqual(nlu.intent, "close_application")
        self.assertEqual(nlu.args["app"], "Discord")

        apps = _sample_apps()
        running = [
            reg.RunningApp("Discord", "Discord", 101, "", True),
            reg.RunningApp("Spotify", "Spotify", 102, "", True),
            reg.RunningApp("chrome", "chrome", 103, "", True),
            reg.RunningApp("Code", "Code", 104, "", True),
            reg.RunningApp("steam", "steam", 105, "", True),
            reg.RunningApp("Antigravity", "Antigravity", 106, "", True),
        ]

        with patch("controllers.app_registry.close_application", return_value=("closed", "Discord has been closed.")):
            res = ctrl.execute_actions(ctrl.parse_commands("Close Discord."), apps, running)
        self.assertEqual(res["reply"], "Discord has been closed.")
        self.assertEqual(res["verification"], "closed")
        self.assertEqual(res["matched"], "Discord")

        with patch("controllers.app_registry.close_application", return_value=("tray", "Discord is still running in the system tray.")):
            res_tray = ctrl.execute_actions(ctrl.parse_commands("Close Discord."), apps, running)
        self.assertEqual(res_tray["reply"], "Discord is still running in the system tray.")
        self.assertEqual(res_tray["verification"], "tray")
        self.assertEqual(res_tray["pending"]["kind"], "force_close")

        with patch("controllers.app_registry.close_application", return_value=("unsaved", "Google Chrome is waiting for your confirmation.")):
            res_unsaved = ctrl.execute_actions(ctrl.parse_commands("Can you close Chrome for me?"), apps, running)
        self.assertEqual(res_unsaved["reply"], "Google Chrome is waiting for your confirmation.")
        self.assertEqual(res_unsaved["verification"], "unsaved")

        with patch("controllers.app_registry.close_application", return_value=("not_running", "Spotify isn't currently running.")):
            res_nr = ctrl.execute_actions(ctrl.parse_commands("Shut down Spotify."), apps, running)
        self.assertEqual(res_nr["reply"], "Spotify isn't currently running.")
        self.assertEqual(res_nr["verification"], "not_running")

        # VS Code running process name "Code" must match "Close VS Code."
        with patch("controllers.app_registry.close_application", return_value=("closed", "Visual Studio Code has been closed.")):
            res_code = ctrl.execute_actions(ctrl.parse_commands("Close VS Code."), apps, running)
        self.assertEqual(res_code["matched"], "Visual Studio Code")
        self.assertEqual(res_code["reply"], "Visual Studio Code has been closed.")

    def test_ordinary_phrases_do_not_trigger_window_action(self):
        from core import intent_engine
        for phrase in (
            "Configuring your system",
            "Show configuring your system",
            "Start configuring your system",
            "Open a conversation about Python",
            "Show me the latest news",
            "Run a quick check on my system",
        ):
            self.assertIsNone(ctrl.parse_commands(phrase), f"Should not parse as app control: {phrase}")
        bad_llm = intent_engine._validate_llm_json({"intent": "focus_application", "args": {"app": "Configuring your system"}})
        self.assertEqual(bad_llm.intent, "chat")

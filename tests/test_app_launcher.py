import unittest
from unittest.mock import patch

from controllers import app_launcher as launcher


class LaunchTests(unittest.TestCase):
    def test_direct_commands(self):
        for command, expected in [
            ("open spotify", "Spotify"), ("Sayona, open Spotify.", "Spotify"),
            ("Hey Sayona, could you please open the Spotify app for me?", "Spotify"),
            ("Hey Sayona, open Discord.", "Discord"), ("Launch Discord.", "Discord"),
            ("Start Discord.", "Discord"), ("Bring up Discord.", "Discord"),
            ("launch CHROME", "Google Chrome"), ("start file explorer", "File Explorer"),
            ("open visual studio code", "VS Code"),
        ]:
            self.assertEqual(launcher.requested_app(command), expected, command)
        for name in launcher.TARGETS:
            self.assertEqual(launcher.requested_app("Open " + name), name)

    def test_status_and_extra_instructions_never_launch(self):
        for command in ("Is Spotify open?", "Show open apps", "How to open Spotify?",
                        "Do not open Spotify", "open Spotify and play music",
                        "open Spotify & calc", "open chrome.exe --help", "open https://example.com",
                        "open spotify:track:123", "launch unknown", "Open Spotify, then Calculator"):
            self.assertIsNone(launcher.requested_app(command), command)

    @patch("controllers.app_launcher.os.startfile", create=True)
    @patch("controllers.app_launcher.installed_target")
    @patch("controllers.app_launcher.os.name", "nt")
    def test_windows_handoff(self, lookup, start):
        lookup.return_value = "spotify:"
        self.assertEqual(launcher.launch("Spotify"), "Opening Spotify.")
        start.assert_called_once_with("spotify:")
        start.reset_mock()
        lookup.return_value = None
        self.assertIn("couldn't find", launcher.launch("Spotify"))
        launcher.launch("bad name")
        start.assert_not_called()
        lookup.return_value = "spotify:"
        start.side_effect = PermissionError()
        self.assertIn("couldn't open", launcher.launch("Spotify"))

    @patch("controllers.app_launcher.verify_opened", return_value=True)
    @patch("controllers.app_launcher.is_process_running", return_value=False)
    @patch("controllers.app_launcher.os.startfile", create=True)
    @patch("controllers.app_launcher.installed_target")
    @patch("controllers.app_launcher.os.name", "nt")
    def test_discord_launch_focus_and_missing(self, lookup, start, running, verified):
        lookup.return_value = r"C:\Users\pc\AppData\Local\Discord\app-1.0.9165\Discord.exe"
        self.assertEqual(launcher.launch("Discord"), "Opening Discord.")
        start.assert_called_once_with(lookup.return_value)
        verified.assert_called_once_with("Discord.exe")

        running.return_value = True
        with patch("controllers.app_launcher.focus_app_window", return_value=True) as focus:
            self.assertEqual(launcher.launch("Discord"), "Opening Discord.")
            focus.assert_called_once_with("Discord")

        running.return_value = False
        lookup.return_value = None
        self.assertIn("couldn't find", launcher.launch("Discord"))

import unittest
from unittest.mock import patch

import app_launcher as launcher


class LaunchTests(unittest.TestCase):
    def test_direct_commands(self):
        for command, expected in [
            ("open spotify", "Spotify"), ("Sayona, open Spotify.", "Spotify"),
            ("Hey Sayona, could you please open the Spotify app for me?", "Spotify"),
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

    @patch("app_launcher.os.startfile", create=True)
    @patch("app_launcher.installed_target")
    @patch("app_launcher.os.name", "nt")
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

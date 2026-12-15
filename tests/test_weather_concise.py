import os
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sayona
from hud.voice_visualizer import StatusConsole


SAMPLE_WEATHER = {
    "city": "Dhaka",
    "country": "Bangladesh",
    "label": "Dhaka, Bangladesh",
    "temp_c": 20,
    "temp_raw": 20.4,
    "feels_like_c": 21,
    "humidity": 68,
    "condition": "mostly clear",
    "time": "2026-12-15T10:00",
    "min_c": 15,
    "max_c": 26,
    "rain_chance": 10,
    "tomorrow_condition": "cloudy",
    "tomorrow_min_c": 16,
    "tomorrow_max_c": 25,
    "tomorrow_rain_chance": 45,
    "tomorrow_date": "2026-12-16",
    "tonight_temp_c": 17,
    "tonight_condition": "mostly clear",
    "tonight_rain_chance": 5,
    "fetched_at": time.time(),
    "source": "Open-Meteo",
}


class ConciseWeatherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_general_weather_is_concise_and_rounded(self):
        with patch.object(sayona, "fetch_weather_data", return_value=dict(SAMPLE_WEATHER)):
            res = sayona.weather_response("What's the weather in Dhaka?")
        self.assertIsInstance(res, dict)
        self.assertEqual(res["spoken"], "It's 20 degrees and mostly clear in Dhaka.")
        self.assertNotIn("Open-Meteo", res["spoken"])
        self.assertNotIn("Bangladesh", res["spoken"])
        self.assertNotIn("20.4", res["spoken"])
        self.assertEqual(res["hud_text"], "20°C\nMostly Clear\nDhaka")
        self.assertIn("Source: Open-Meteo", res["details"])

    def test_contextual_followups_reuse_last_weather(self):
        cached = dict(SAMPLE_WEATHER, fetched_at=time.time())
        with patch.object(sayona, "fetch_weather_data", side_effect=AssertionError("should not refetch")):
            rain = sayona.weather_response("Will it rain?", last_weather=cached)
            tomorrow = sayona.weather_response("What about tomorrow?", last_weather=cached)
            hot = sayona.weather_response("How hot will it get?", last_weather=cached)
            humidity = sayona.weather_response("What's the humidity?", last_weather=cached)
            tonight = sayona.weather_response("What about tonight?", last_weather=cached)
            detailed = sayona.weather_response("Give me the full forecast details", last_weather=cached)

        self.assertEqual(rain["spoken"], "Unlikely—there's only a 10% chance of rain in Dhaka today.")
        self.assertEqual(
            tomorrow["spoken"],
            "Tomorrow in Dhaka will be cloudy, between 16 and 25 degrees with a 45% chance of rain.",
        )
        self.assertEqual(hot["spoken"], "Today's high in Dhaka is 26 degrees, with a low of 15.")
        self.assertEqual(humidity["spoken"], "The humidity in Dhaka is 68%.")
        self.assertEqual(tonight["spoken"], "Tonight in Dhaka will be around 17 degrees and mostly clear.")
        self.assertIn("feeling like 21", detailed["spoken"])
        self.assertIn("Humidity is 68%.", detailed["spoken"])

    def test_status_console_expandable_details(self):
        console = StatusConsole(lambda: None)
        console.reveal_reply("20°C\nMostly Clear\nDhaka", details="Dhaka, Bangladesh · Source: Open-Meteo")
        self.assertFalse(console.details_btn.isHidden())
        self.assertTrue(console.details_label.isHidden())
        console.details_btn.click()
        self.assertFalse(console.details_label.isHidden())
        self.assertIn("Source: Open-Meteo", console.details_label.text())

        console.reveal_reply("Done.")
        self.assertTrue(console.details_btn.isHidden())
        self.assertTrue(console.details_label.isHidden())


if __name__ == "__main__":
    unittest.main()

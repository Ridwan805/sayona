from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from controllers import browser_control as bc


class BrowserControlTests(unittest.TestCase):
    def test_thirty_plus_natural_browser_commands(self):
        cases = [
            ("Okay, go to the Chrome and find me the current RAM prices.", "web_search", "chrome", "google", "current RAM prices"),
            ("In my Chrome search for the current RAM price.", "web_search", "chrome", "google", "current RAM price"),
            ("Open Chrome and search for RAM prices.", "web_search", "chrome", "google", "RAM prices"),
            ("Go to Chrome and find me the latest news.", "web_search", "chrome", "google", "latest news"),
            ("Search Google for RTX 5070 prices.", "web_search", "chrome", "google", "RTX 5070 prices"),
            ("Find me some gaming monitors.", "web_search", "chrome", "google", "gaming monitors"),
            ("Open YouTube and search for Python tutorials.", "web_search", "chrome", "youtube", "Python tutorials"),
            ("Search GitHub for personal AI assistants.", "web_search", "chrome", "github", "personal AI assistants"),
            ("Open Facebook.", "open_url", "chrome", "facebook", ""),
            ("Open my Gmail.", "open_url", "chrome", "gmail", ""),
            ("Search for today's football matches.", "web_search", "chrome", "google", "today's football matches"),
            ("Look up the current dollar rate.", "web_search", "chrome", "google", "current dollar rate"),
            ("Search YouTube for lo-fi beats", "web_search", "chrome", "youtube", "lo-fi beats"),
            ("Search Wikipedia for Bangladesh", "web_search", "chrome", "wikipedia", "Bangladesh"),
            ("Search for mechanical keyboards on Star Tech", "web_search", "chrome", "startech", "mechanical keyboards"),
            ("Find SSD prices on Ryans", "web_search", "chrome", "ryans", "SSD prices"),
            ("Search Daraz for wireless mouse", "web_search", "chrome", "daraz", "wireless mouse"),
            ("Search Amazon for USB-C hub", "web_search", "chrome", "amazon", "USB-C hub"),
            ("Open Edge and search for Windows 11 shortcuts", "web_search", "edge", "google", "Windows 11 shortcuts"),
            ("Use Firefox and search for Rust tutorials", "web_search", "firefox", "google", "Rust tutorials"),
            ("In Brave search for privacy tools", "web_search", "brave", "google", "privacy tools"),
            ("Open Opera and search for dark themes", "web_search", "opera", "google", "dark themes"),
            ("Google Python dataclasses", "web_search", "chrome", "google", "Python dataclasses"),
            ("Go to YouTube", "open_url", "chrome", "youtube", ""),
            ("Open GitHub", "open_url", "chrome", "github", ""),
            ("Visit Star Tech", "open_url", "chrome", "startech", ""),
            ("Open Ryans", "open_url", "chrome", "ryans", ""),
            ("Find out and tell me about RTX 5070 specs", "find_and_tell", "chrome", "google", "RTX 5070 specs"),
            ("Look up and tell me Bangladesh GDP 2025", "find_and_tell", "chrome", "google", "Bangladesh GDP 2025"),
            ("Can you please search for best 1440p monitor in Chrome", "web_search", "chrome", "google", "best 1440p monitor"),
        ]
        self.assertGreaterEqual(len(cases), 30)
        for prompt, exp_act, exp_browser, exp_plat, exp_q in cases:
            act = bc.parse_browser_command(prompt, preferred_browser="chrome")
            self.assertIsNotNone(act, f"Failed to parse: {prompt}")
            self.assertEqual(act.action, exp_act, prompt)
            self.assertEqual(act.browser, exp_browser, prompt)
            self.assertEqual(act.platform, exp_plat, prompt)
            if exp_q:
                self.assertEqual(act.query, exp_q, prompt)
            if act.action == "web_search":
                self.assertTrue(act.url.startswith("https://"), prompt)

    def test_contextual_followups(self):
        ctx = {"query": "RAM prices", "platform": "google", "browser": "chrome"}

        f1 = bc.parse_browser_command("Only DDR5.", last_context=ctx)
        self.assertEqual(f1.query, "DDR5 RAM prices")
        ctx["query"] = f1.query

        f2 = bc.parse_browser_command("Show me 32GB ones.", last_context=ctx)
        self.assertEqual(f2.query, "32GB DDR5 RAM prices")
        ctx["query"] = f2.query

        f3 = bc.parse_browser_command("Search on Star Tech.", last_context=ctx)
        self.assertEqual(f3.platform, "startech")
        self.assertEqual(f3.query, "32GB DDR5 RAM prices")
        self.assertIn("startech.com.bd", f3.url)

        f4 = bc.parse_browser_command("What about Ryans?", last_context=ctx)
        self.assertEqual(f4.platform, "ryans")
        self.assertEqual(f4.query, "32GB DDR5 RAM prices")
        self.assertIn("ryans.com", f4.url)

    def test_private_file_search_not_hijacked(self):
        self.assertIsNone(bc.parse_browser_command("Find my CV"))
        self.assertIsNone(bc.parse_browser_command("Search my files for budget.xlsx"))
        self.assertIsNone(bc.parse_browser_command("Open Chrome"))

    def test_chrome_launch_and_new_tab_execution(self):
        act = bc.parse_browser_command("Okay, go to the Chrome and find me the current RAM prices.")
        with patch("controllers.browser_control.find_browser_exe", return_value=r"C:\Program Files\Google\Chrome\Application\chrome.exe"), \
             patch("controllers.app_launcher.is_process_running", return_value=True), \
             patch("subprocess.Popen") as popen:
            reply = bc.execute_browser_action(act)
        popen.assert_called_once()
        args = popen.call_args[0][0]
        self.assertIn("--new-tab", args)
        self.assertIn("https://www.google.com/search?q=current+RAM+prices", args[-1])
        self.assertIn("Searching Google for current RAM prices in Google Chrome.", reply)

    def test_ollama_browser_json_validation(self):
        fake_json = '{"message":{"content":"{\\"action\\":\\"web_search\\",\\"browser\\":\\"chrome\\",\\"platform\\":\\"google\\",\\"query\\":\\"current RAM prices in Bangladesh\\"}"}}'
        class _Resp:
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def read(self): return fake_json.encode()
        with patch("controllers.browser_control.urlopen", return_value=_Resp()):
            act = bc.interpret_browser_with_ollama("Okay go to Chrome uh find RAM prices in Bangladesh")
        self.assertIsNotNone(act)
        self.assertEqual(act.url, "https://www.google.com/search?q=current+RAM+prices+in+Bangladesh")

    def test_price_queries_and_tts_speech_cleanup(self):
        from voice import tts
        from tools import assistant_search as search

        p1 = bc.parse_browser_command("RAM prices")
        self.assertIsNotNone(p1)
        self.assertEqual(p1.action, "web_search")
        self.assertEqual(p1.query, "RAM prices")

        p2 = bc.parse_browser_command("What are the current RAM prices?")
        self.assertIsNotNone(p2)
        self.assertEqual(p2.action, "web_search")

        p3 = bc.parse_browser_command("How much is DDR5 RAM in Bangladesh?")
        self.assertIsNotNone(p3)
        self.assertEqual(p3.action, "web_search")

        self.assertEqual(tts.clean_for_speech("DDR5 RAM costs 7,000 - 7,500 BDT"), "DDR five ram costs 7,000 to 7,500 taka")
        self.assertEqual(tts.clean_for_speech("15°C–22°C"), "15 to 22 degrees Celsius")
        self.assertNotIn("dash", tts.clean_for_speech("7000-7500"))

        fake_hit = search.Hit("Test Headline", "BBC World · Mon", "https://www.bbc.com/news/1")
        with patch("tools.assistant_search.fetch", return_value=b"<rss/>"), \
             patch("tools.assistant_search.rss_results", return_value=iter([fake_hit])):
            news_res = search.online(search.Search("news", "Dhaka"))
        self.assertIn("BBC World", news_res.message)
        self.assertNotIn("Bing", news_res.message)

        with patch("tools.assistant_search.fetch", return_value=b"<rss/>"), \
             patch("tools.assistant_search.rss_results", return_value=iter([fake_hit])):
            web_res = search.online(search.Search("web", "RAM prices"))
        self.assertIn("bbc.com", web_res.message)
        self.assertNotIn("Bing", web_res.message)

    def test_click_link_commands(self):
        from tools import assistant_search as search

        ctx = {"query": "RAM prices in Bangladesh", "platform": "google", "browser": "chrome"}
        c1 = bc.parse_click_command("Click the first link", last_context=ctx)
        self.assertIsNotNone(c1)
        self.assertEqual(c1.action, "click_link")
        self.assertEqual(c1.query, "1")

        c2 = bc.parse_click_command("Click the Star Tech link", last_context=ctx)
        self.assertIsNotNone(c2)
        self.assertEqual(c2.query, "Star Tech")

        c3 = bc.parse_click_command("Click TechLand BD", last_context=ctx)
        self.assertIsNotNone(c3)
        self.assertEqual(c3.query, "TechLand BD")

        # UIA direct click path
        with patch("controllers.browser_control._uia_click_browser_link", return_value="Desktop RAM Price in Bangladesh"):
            res = bc.click_browser_link(c1, last_context=ctx)
        self.assertEqual(res, "Opening Desktop RAM Price in Bangladesh.")

        # Search-hit fallback when UIA unavailable
        hits = [
            search.Hit("Desktop RAM Price in Bangladesh", "Star Tech", "https://www.startech.com.bd/component/ram"),
            search.Hit("Desktop Ram price in Bangladesh 2026", "Ryans", "https://www.ryans.com/ram"),
        ]
        with patch("controllers.browser_control._uia_click_browser_link", return_value=None), \
             patch("controllers.browser_control.execute_browser_action", return_value="Opening Desktop Ram price in Bangladesh 2026 in Google Chrome.") as ex:
            res2 = bc.click_browser_link(bc.parse_click_command("Click the second link", last_context=ctx), last_hits=hits, last_context=ctx)
        self.assertEqual(ex.call_args[0][0].url, "https://www.ryans.com/ram")
        self.assertIn("Opening", res2)


if __name__ == "__main__":
    unittest.main()

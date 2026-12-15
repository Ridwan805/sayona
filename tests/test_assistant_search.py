"""Offline fixtures for search routing, providers and local-only filename lookup."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from tools import assistant_search as search


class SearchTest(unittest.TestCase):
    def test_lookup_phrases(self):
        for prompt, kind, query in (
            ("Hey Sayona, can you find me a Python tutorial?", "web", "a Python tutorial"),
            ("Find news about Dhaka", "news", "Dhaka"),
            ("Look up linear regression", "web", "linear regression"),
            ("Find research papers on motor imagery", "papers", "motor imagery"),
            ("Find my report.xlsx", "files", "report.xlsx"),
            ("Where is my CV?", "files", "CV"),
            ("Find the file named Assignment", "files", "Assignment"),
            ("Search my computer for Week 5", "files", "Week 5"),
        ):
            self.assertEqual(search.parse(prompt), search.Search(kind, query), prompt)
        for prompt in ("What are you doing?", "Open Spotify", "Who won the match?", "Explain the first result"):
            self.assertIsNone(search.parse(prompt))

    def test_private_terms_are_not_sent_to_search(self):
        for prompt in ("Find my thesis", "Find a document called Salary", "Find CV.pdf",
                       "Find my password", "Find the folder named Personal", "Find an API key",
                       r"Search the web for C:\Users\Example\file.txt", "Search online for name@example.com"):
            self.assertIn(search.parse(prompt).kind, ("files", "private"), prompt)
        with patch("tools.assistant_search.fetch") as fetch:
            search.online(search.Search("private", ""))
            fetch.assert_not_called()

    def test_numbered_follow_ups(self):
        for prompt, index in (("open the first one", 1), ("Open result 2", 2),
                              ("visit link #3", 3), ("open the last paper", 4)):
            self.assertEqual(search.result_number(prompt, 4), index)
        self.assertIsNone(search.result_number("How do I open the first one?", 5))

    def test_filename_search_uses_names_and_file_types(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "Notes").mkdir()
            (root / "Notes" / "old_CV.pdf").touch()
            (root / "CV_2026.pdf").touch()
            os.utime(root / "Notes" / "old_CV.pdf", (1, 1))
            (root / "CV.docx").touch()
            (root / "unknown.pdf").write_text("CV")
            (root / ".hidden_CV.pdf").touch()
            with patch.object(Path, "read_text", side_effect=AssertionError("file contents accessed")):
                hits = search.files("CV pdf", [root]).hits
                self.assertEqual([h.title for h in hits], ["CV_2026.pdf", "old_CV.pdf"])
                self.assertTrue(all(not h.link for h in hits))
                self.assertEqual(search.files("Notes folder", [root]).hits[0].path, root / "Notes")
                self.assertFalse(search.files("unknown request", [root]).hits)

    @patch("tools.assistant_search.fetch")
    def test_web_search_only_sends_query_and_returns_safe_unique_links(self, fetch):
        fetch.return_value = b"""<rss><channel>
            <item><title>Ignored</title><link>file:///example</link></item>
            <item><title>A</title><link>https://example.org/a</link><description>Test</description></item>
            <item><title>B</title><link>https://example.org/a</link></item>
        </channel></rss>"""
        results = search.online(search.Search("web", "python & data"))
        self.assertEqual([h.title for h in results.hits], ["A"])
        params = parse_qs(urlsplit(fetch.call_args.args[0]).query)
        self.assertEqual(params, {"q": ["python & data"], "format": ["rss"]})

    @patch("tools.assistant_search.fetch")
    def test_fallback_and_offline(self, fetch):
        wiki = {"query": {"search": [{"title": "B", "pageid": 12, "snippet": "<b>topic</b>"}]}}
        fetch.side_effect = [OSError("offline"), json.dumps(wiki).encode()]
        request = search.Search("web", "topic")
        results = search.online(request)
        self.assertIn("Wikipedia", results.message)
        self.assertEqual(results.hits[0].detail, "topic")
        fetch.side_effect = OSError("offline")
        self.assertIn("unavailable", search.online(request).message)

    @patch("tools.assistant_search.fetch")
    def test_paper_results(self, fetch):
        fetch.return_value = json.dumps({"message": {"items": [
            {"title": ["Example paper"], "DOI": "10.1/example", "published": {"date-parts": [[2025]]}}
        ]}}).encode()
        hit = search.online(search.Search("papers", "EEG")).hits[0]
        self.assertEqual(hit.link, "https://doi.org/10.1/example")
        self.assertIn("2025", hit.detail)

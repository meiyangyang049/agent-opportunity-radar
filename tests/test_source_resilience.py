from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import requests
from openai import RateLimitError

from src.collectors.all_sources import collect_all
from src.scoring.kimi import _error_label


class SourceResilienceTests(unittest.TestCase):
    def test_news_failure_does_not_discard_healthy_feeds(self) -> None:
        healthy = "https://example.org/news.xml"
        limited = "https://example.net/limited.xml"
        feed = SimpleNamespace(
            bozo=False,
            feed={"title": "Test News"},
            entries=[{"title": "Agent product launch", "link": "https://example.org/launch"}],
        )
        for urls in ([healthy, limited], [limited, healthy]):
            with self.subTest(urls=urls):
                config = {
                    "sources": {
                        "producthunt": {"enabled": False},
                        "news": {"feeds": urls},
                    }
                }

                def read_feed(url: str):
                    if url == limited:
                        raise requests.HTTPError("429 Too Many Requests")
                    return feed

                with patch("src.collectors.github.collect", return_value=[]), patch(
                    "src.collectors.hackernews.collect", return_value=[]
                ), patch("src.collectors.rss._read_feed", side_effect=read_feed):
                    candidates, warnings = collect_all(config)

                self.assertEqual([item.name for item in candidates], ["Agent product launch"])
                self.assertEqual(len(warnings), 1)
                self.assertIn(limited, warnings[0])
                self.assertIn("429", warnings[0])

    def test_kimi_only_surfaces_known_error_codes(self) -> None:
        response = Mock(status_code=429, headers={})
        known = RateLimitError(
            "not displayed",
            response=response,
            body={"error": {"type": "exceeded_current_quota_error", "message": "private"}},
        )
        unknown = RateLimitError(
            "not displayed", response=response, body={"type": "private provider text"}
        )
        self.assertEqual(_error_label(known), "RateLimitError (exceeded_current_quota_error)")
        self.assertEqual(_error_label(unknown), "RateLimitError")

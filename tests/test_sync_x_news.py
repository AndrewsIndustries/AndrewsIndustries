import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

import sync_X_news as sync


RSS = b"""<rss><channel><item><title>World &amp; News</title>
<link>https://example.com/story</link><pubDate>Sat, 12 Dec 2026 02:00:00 GMT</pubDate>
</item></channel></rss>"""
ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry>
<title>Earthquake</title><link href="https://example.com/quake"/>
<updated>2026-12-12T02:00:00Z</updated></entry></feed>"""


class FeedTests(unittest.TestCase):
    def test_rss_and_atom_entries(self):
        rss = sync.parse_feed(RSS, "NEWS")
        atom = sync.parse_feed(ATOM, "USGS")
        self.assertEqual(rss[0]["headline"], "World & News")
        self.assertEqual(rss[0]["timestamp_z"], "2026-12-12T02:00:00Z")
        self.assertEqual(atom[0]["link"], "https://example.com/quake")
        self.assertEqual(atom[0]["timestamp_z"], "2026-12-12T02:00:00Z")

    def test_error_page_and_invalid_items_are_rejected(self):
        for content in (b"<html><body>Error</body></html>",
                        b"<rss><channel><item><title>Bad</title></item></channel></rss>"):
            with self.subTest(content=content), self.assertRaises(ValueError):
                sync.parse_feed(content, "NEWS")

    def test_failed_sources_keep_cached_items(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "feed.json"
            cached = {"source": "FAILED", "headline": "Old", "link": "https://example.com/old"}
            path.write_text(json.dumps([cached]), encoding="utf-8")
            feeds = {"NEWS": "https://example.com/news", "FAILED": "https://example.com/failed"}

            class Response:
                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    pass

                def read(self):
                    return RSS

            def open_feed(request, timeout):
                if request.full_url.endswith("/failed"):
                    raise URLError("unavailable")
                return Response()

            with patch.object(sync, "OUTPUT_FILE", str(path)), patch.object(sync, "FEEDS", feeds), \
                    patch.object(sync, "urlopen", side_effect=open_feed):
                sync.sync_x_news()
            items = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual([item["source"] for item in items], ["NEWS", "FAILED"])
            self.assertEqual(items[1], cached)

    def test_total_failure_does_not_replace_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "feed.json"
            original = '[{"source":"NEWS","headline":"Previous"}]'
            path.write_text(original, encoding="utf-8")
            with patch.object(sync, "OUTPUT_FILE", str(path)), \
                    patch.object(sync, "FEEDS", {"NEWS": "https://example.com"}), \
                    patch.object(sync, "urlopen", side_effect=URLError("unavailable")):
                with self.assertRaises(RuntimeError):
                    sync.sync_x_news()
            self.assertEqual(path.read_text(encoding="utf-8"), original)


if __name__ == "__main__":
    unittest.main()

"""Unit & HTTP tests for verified live_feed.json loading and import-live endpoint."""

import json
import tempfile
import threading
import unittest
import urllib.request
from http.server import HTTPServer
from pathlib import Path

from app.api import TenderOSService
from app.live_sync import load_live_feed, normalize_imported_feed, save_live_feed
from app.server import build_handler


class TestLiveSync(unittest.TestCase):
    def test_verified_live_feed_loads_cleanly(self):
        feed = load_live_feed()
        self.assertGreaterEqual(len(feed["live_tenders"]), 8)
        self.assertGreaterEqual(len(feed["new_gem_results"]), 3)
        self.assertGreaterEqual(len(feed["new_actual_bidders"]), 6)
        bid_nos = {t["bidNo"] for t in feed["live_tenders"]}
        self.assertIn("GEM/2026/B/8393669", bid_nos)
        self.assertIn("GEM/2026/B/8422201", bid_nos)
        self.assertIn("GEM/2026/B/8274030", bid_nos)
        self.assertIn("GEM/2026/B/8415834", bid_nos)

    def test_normalize_deduplicates_and_saves(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "feed.json"
            saved = save_live_feed({
                "live_tenders": [
                    {"bidNo": "GEM/2026/B/9990001", "title": "Desktops Lot 1", "buyer": "MoD", "qty": 20},
                    {"bidNo": "GEM/2026/B/9990001", "title": "Duplicate Lot", "buyer": "MoD", "qty": 20},
                ]
            }, out)
            self.assertEqual(len(saved["live_tenders"]), 1)
            self.assertTrue(out.exists())

    def test_live_feed_http_endpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = TenderOSService(Path(tmp) / "live_http.db")
            server = HTTPServer(("127.0.0.1", 0), build_handler(svc))
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/live-feed", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    feed = json.loads(resp.read().decode("utf-8"))
                    self.assertGreaterEqual(len(feed["live_tenders"]), 8)
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()

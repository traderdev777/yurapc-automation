"""Unit & HTTP integration tests for Rival Watch / competitor move tracking."""

import json
import tempfile
import threading
import unittest
import urllib.request
from http.server import HTTPServer
from pathlib import Path

from app.api import TenderOSService
from app.server import build_handler


class TestRivalTracking(unittest.TestCase):
    def test_rival_radar_and_move_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = TenderOSService(Path(tmp) / "rivals.db")
            radar = svc.get_rivals()
            self.assertEqual(radar["tracked_count"], 5)
            self.assertGreaterEqual(radar["high_threat_count"], 3)
            self.assertGreaterEqual(len(radar["moves"]), 5)

            logged = svc.log_rival_move(
                rival_name="Acer India",
                move_type="Pricing Move",
                severity="High",
                summary="Cut desktop bid quote by 3% on Gujarat municipal tender.",
                tender_bid_no="GEM/2026/B/6822091",
            )
            self.assertEqual(logged["rival_name"], "Acer India")

            updated = svc.get_rivals()
            self.assertEqual(updated["moves"][0]["summary"], "Cut desktop bid quote by 3% on Gujarat municipal tender.")

    def test_rival_endpoints_over_http(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = TenderOSService(Path(tmp) / "rivals_http.db")
            server = HTTPServer(("127.0.0.1", 0), build_handler(svc))
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/rivals/moves",
                    data=json.dumps({
                        "rival_name": "HP India",
                        "move_type": "Award Win",
                        "severity": "High",
                        "summary": "Won PSU AIO regional batch.",
                        "tender_bid_no": "GEM/2026/B/6842910",
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    body = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(body["rival_name"], "HP India")

                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/rivals", timeout=5) as resp:
                    radar = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(radar["moves"][0]["rival_name"], "HP India")

                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/rivals/daily-report?days=7", timeout=5) as resp:
                    daily = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(daily["rivals_count"], 5)
                    self.assertEqual(daily["days_count"], 7)
                    self.assertEqual(daily["total_rows"], 35)

                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/rivals/daily-report?days=7&rival=Acer", timeout=5) as resp:
                    acer_daily = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(acer_daily["rivals_count"], 1)
                    self.assertEqual(acer_daily["total_rows"], 7)
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()

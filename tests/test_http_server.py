"""End-to-end HTTP integration tests against the live stdlib TenderOS REST server."""

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import HTTPServer
from pathlib import Path

from app.api import TenderOSService
from app.server import build_handler


class TestHTTPServerIntegration(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.svc = TenderOSService(Path(self._tmp.name) / "http_test.db")
        self.server = HTTPServer(("127.0.0.1", 0), build_handler(self.svc))
        self.port = self.server.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self._tmp.cleanup()

    def _req(self, method: str, path: str, body=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        req = urllib.request.Request(f"{self.base}{path}", data=data, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_full_rest_lifecycle(self):
        code, health = self._req("GET", "/api/health")
        self.assertEqual(code, 200)
        self.assertEqual(health["status"], "ok")

        code, prof = self._req("GET", "/api/profile")
        self.assertEqual(code, 200)
        self.assertIn("YURATECH GLOBAL", prof["name"])
        self.assertEqual(prof["cin"], "U72100MH2019PTC331014")

        code, scan = self._req("POST", "/api/tenders/scan", {"simulated_certs": ["iso27001"]})
        self.assertEqual(code, 200)
        self.assertEqual(scan["total_matched"], 12)

        code, opt = self._req("POST", "/api/tenders/tnd-02/optimal-price", {})
        self.assertEqual(code, 200)
        self.assertGreater(opt["optimal_unit_price"], 0)

        code, rfp = self._req(
            "POST",
            "/api/rfp/parse",
            {"raw_text": "Supply of 1,500 IPS Monitors 23.8\" Bid No: GEM/2026/B/9001122 Value Rs 2.1 Cr BIS RoHS"},
        )
        self.assertEqual(code, 200)
        self.assertEqual(rfp["tender"]["category"], "Monitors")

        code, certs = self._req("GET", "/api/certificates/recommendations")
        self.assertEqual(code, 200)
        self.assertTrue(any(c["cert_id"] == "iso27001" and not c["is_held"] for c in certs))

        code, dq = self._req("GET", "/api/portfolio/dq-health")
        self.assertEqual(code, 200)
        self.assertEqual(dq["total_tenders"], 12)
        self.assertGreaterEqual(dq["safe_count"], 4)
        self.assertGreaterEqual(dq["blocked_count"], 4)

        code, intel = self._req("GET", "/api/analytics/market")
        self.assertEqual(code, 200)
        self.assertGreater(intel["overall_win_rate_pct"], 0)

        # Anti-DQ gate MUST reject non-compliant tnd-03 (missing EPR, Monitor SKU on AIO bid, suicidal price) with 422
        with self.assertRaises(urllib.error.HTTPError) as blocked_ctx:
            self._req(
                "POST",
                "/api/tenders/tnd-03/submit",
                {"unit_price_excl_gst": 12100, "offered_model": "YURAPC Monitor YM100 IPS"},
            )
        self.assertEqual(blocked_ctx.exception.code, 422)

        # Pre-submit check & submit on compliant tnd-04 (YM100 IPS Monitor)
        code, audit = self._req(
            "POST",
            "/api/tenders/tnd-04/pre-submit-check",
            {"unit_price_excl_gst": 12100, "offered_model": "YURAPC Monitor YM100 IPS", "emd_mode": "MSME Exemption"},
        )
        self.assertEqual(code, 200)
        self.assertTrue(audit["can_submit"])
        self.assertEqual(audit["total_checks"], 12)

        code, receipt = self._req(
            "POST",
            "/api/tenders/tnd-04/submit",
            {"unit_price_excl_gst": 12100, "offered_model": "YURAPC Monitor YM100 IPS", "emd_mode": "MSME Exemption"},
        )
        self.assertEqual(code, 200)
        self.assertTrue(receipt["ack_ref"].startswith("ACK-"))
        self.assertTrue(receipt["audit_token"].startswith("AUD-"))

        code, subs = self._req("GET", "/api/submissions")
        self.assertEqual(code, 200)
        self.assertEqual(len(subs), 1)

    def test_ssrf_rejected_over_http(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._req("POST", "/api/profile/analyze-website", {"url": "http://169.254.169.254/latest/meta-data/"})
        self.assertEqual(ctx.exception.code, 400)


if __name__ == "__main__":
    unittest.main()

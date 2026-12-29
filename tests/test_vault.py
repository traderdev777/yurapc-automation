"""Unit and HTTP tests for Certificate & Document Expiry Vault (Anti-DQ expiry guard)."""

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date, timedelta
from http.server import HTTPServer
from pathlib import Path

from app.api import PreSubmissionBlockedError, TenderOSService
from app.server import build_handler


class TestCertVault(unittest.TestCase):
    def test_expired_cert_blocks_submission_and_expiring_warns(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = TenderOSService(Path(tmp) / "vault.db")
            past_date = (date.today() - timedelta(days=15)).isoformat()
            soon_date = (date.today() + timedelta(days=30)).isoformat()
            valid_date = (date.today() + timedelta(days=300)).isoformat()

            # Mark ISO 9001 expired -> must BLOCK tnd-02 (KVS YD100)
            svc.update_vault_doc("iso9001", cert_no="ISO-9001-2023-001", expires_on=past_date, file_ref="iso9001.pdf")
            vault = svc.get_cert_vault()
            iso_row = next(r for r in vault["certificates"] if r["cert_id"] == "iso9001")
            self.assertEqual(iso_row["validity_status"], "EXPIRED")
            self.assertEqual(vault["expired_count"], 1)

            with self.assertRaises(PreSubmissionBlockedError) as ctx:
                svc.submit_bid("tnd-02", 38900, "YURAPC Desktop YD100", "MSME Exemption")
            self.assertIn("EXPIRED in Vault", str(ctx.exception))

            # Update ISO 9001 to expiring in 30 days -> WARN (still allowed to submit)
            svc.update_vault_doc("iso9001", cert_no="ISO-9001-2026-R1", expires_on=soon_date, file_ref="iso9001_r1.pdf")
            audit = svc.pre_submit_check("tnd-02", 38900, "YURAPC Desktop YD100", "MSME Exemption")
            self.assertTrue(audit["can_submit"])
            self.assertTrue(any(c["id"] == "cert_mandatory" and c["status"] == "WARN" for c in audit["checks"]))

            # Update ISO 9001 to 300 days out -> PASS
            svc.update_vault_doc("iso9001", cert_no="ISO-9001-2026-R2", expires_on=valid_date, file_ref="iso9001_r2.pdf")
            audit2 = svc.pre_submit_check("tnd-02", 38900, "YURAPC Desktop YD100", "MSME Exemption")
            self.assertTrue(any(c["id"] == "cert_mandatory" and c["status"] == "PASS" for c in audit2["checks"]))

    def test_vault_http_endpoints(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = TenderOSService(Path(tmp) / "vault_http.db")
            server = HTTPServer(("127.0.0.1", 0), build_handler(svc))
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                future = (date.today() + timedelta(days=200)).isoformat()
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/vault/bis_crs",
                    data=json.dumps({
                        "cert_no": "R-84001234",
                        "issuer": "BIS India",
                        "expires_on": future,
                        "file_ref": "bis_yd100.pdf",
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="PUT",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    saved = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(saved["cert_no"], "R-84001234")

                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/vault", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    vault = json.loads(resp.read().decode("utf-8"))
                    bis = next(r for r in vault["certificates"] if r["cert_id"] == "bis_crs")
                    self.assertEqual(bis["cert_no"], "R-84001234")
                    self.assertEqual(bis["validity_status"], "VALID")
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()

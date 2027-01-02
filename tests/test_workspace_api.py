"""Integration tests for v4.4 shared workspace, MAF conflict ledger, orders & bid overrides APIs."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app.api import TenderOSService
from app.server import build_handler


class TestWorkspaceApi(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "ws.db"
        self.service = TenderOSService(self.db_path)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), build_handler(self.service))
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self._tmp.cleanup()

    def _req(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=data,
            method=method,
            headers={"Content-Type": "application/json"} if data is not None else {},
        )
        try:
            with urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))

    def test_maf_lock_conflict_detection_and_delete(self) -> None:
        st, r1 = self._req(
            "PUT",
            "/api/maf-locks/ml-1",
            {"mafNo": "YURA-MAF-2026-001", "partnerId": "si-niyura", "bidNo": "GEM/2026/B/8447904", "status": "Locked"},
        )
        self.assertEqual(st, 200)
        self.assertEqual(r1["conflict_bids"], [])

        # Second SI on same bid triggers conflict
        st, r2 = self._req(
            "PUT",
            "/api/maf-locks/ml-2",
            {"mafNo": "YURA-MAF-2026-002", "partnerId": "si-greenzon", "bidNo": "GEM/2026/B/8447904", "status": "Active"},
        )
        self.assertEqual(st, 200)
        self.assertEqual(r2["conflict_bids"], ["GEM/2026/B/8447904"])

        # Missing required fields returns 400
        st, _ = self._req("PUT", "/api/maf-locks/bad", {"mafNo": "", "bidNo": ""})
        self.assertEqual(st, 400)

        # Delete resolves conflict
        st, r3 = self._req("DELETE", "/api/maf-locks/ml-2")
        self.assertEqual(st, 200)
        self.assertTrue(r3["deleted"])
        self.assertEqual(r3["conflict_bids"], [])

    def test_orders_and_bid_overrides_workspace_snapshot(self) -> None:
        st, _ = self._req(
            "PUT",
            "/api/orders/ord-1",
            {"bidNo": "GEM/2026/B/8404739", "buyer": "Police Dept A&N", "stage": "Dispatched", "contractValL": 36.6},
        )
        self.assertEqual(st, 200)

        st, _ = self._req(
            "PUT",
            "/api/bid-overrides/real-8447904",
            {"qty": 2, "valueCr": 0.012, "msmeEmdExempt": True},
        )
        self.assertEqual(st, 200)

        st, ws = self._req("GET", "/api/workspace")
        self.assertEqual(st, 200)
        self.assertEqual(len(ws["orders"]), 1)
        self.assertEqual(ws["orders"][0]["gemcNo"] if "gemcNo" in ws["orders"][0] else ws["orders"][0]["bidNo"], "GEM/2026/B/8404739")
        self.assertEqual(ws["bid_overrides"]["real-8447904"]["qty"], 2)

        st, d1 = self._req("DELETE", "/api/orders/ord-1")
        self.assertEqual(st, 200)
        self.assertTrue(d1["deleted"])

        st, d2 = self._req("DELETE", "/api/bid-overrides/real-8447904")
        self.assertEqual(st, 200)
        self.assertTrue(d2["deleted"])

        st, h = self._req("GET", "/api/health")
        self.assertEqual(st, 200)
        self.assertEqual(h["version"], "2.0.0")

    def test_bid_decisions_crud_validation_and_snapshot(self) -> None:
        st, r1 = self._req("PUT", "/api/bid-decisions/real-8412761", {"decision": "go"})
        self.assertEqual(st, 200)
        self.assertEqual(r1["decision"], "GO")

        st, r2 = self._req("PUT", "/api/bid-decisions/real-8444216", {"decision": "NO_GO"})
        self.assertEqual(st, 200)
        self.assertEqual(r2["decision"], "NO_GO")

        st, _ = self._req("PUT", "/api/bid-decisions/real-8444216", {"decision": "MAYBE"})
        self.assertEqual(st, 400)

        st, all_dec = self._req("GET", "/api/bid-decisions")
        self.assertEqual(st, 200)
        self.assertEqual(all_dec, {"real-8412761": "GO", "real-8444216": "NO_GO"})

        st, ws = self._req("GET", "/api/workspace")
        self.assertEqual(st, 200)
        self.assertEqual(ws["bid_decisions"], {"real-8412761": "GO", "real-8444216": "NO_GO"})

        # Clearing with empty string deletes the entry
        st, r3 = self._req("PUT", "/api/bid-decisions/real-8444216", {"decision": ""})
        self.assertEqual(st, 200)
        self.assertEqual(r3["decision"], "")

        st, d1 = self._req("DELETE", "/api/bid-decisions/real-8412761")
        self.assertEqual(st, 200)
        self.assertTrue(d1["deleted"])

        st, all_dec2 = self._req("GET", "/api/bid-decisions")
        self.assertEqual(st, 200)
        self.assertEqual(all_dec2, {})

    def test_compliances_crud_and_snapshot(self) -> None:
        st, r1 = self._req(
            "PUT",
            "/api/compliances/mgt7a_fy26",
            {"status": "filed", "dueDate": "2026-11-29", "refNo": "SRN-Z998811", "notes": "Confirmed with CS"},
        )
        self.assertEqual(st, 200)
        self.assertEqual(r1["record"]["status"], "FILED")
        self.assertEqual(r1["record"]["refNo"], "SRN-Z998811")

        st, _ = self._req("PUT", "/api/compliances/mgt7a_fy26", {"status": "INVALID"})
        self.assertEqual(st, 400)

        st, all_c = self._req("GET", "/api/compliances")
        self.assertEqual(st, 200)
        self.assertIn("mgt7a_fy26", all_c)

        st, ws = self._req("GET", "/api/workspace")
        self.assertEqual(st, 200)
        self.assertEqual(ws["compliances"]["mgt7a_fy26"]["refNo"], "SRN-Z998811")

        st, d1 = self._req("DELETE", "/api/compliances/mgt7a_fy26")
        self.assertEqual(st, 200)
        self.assertTrue(d1["deleted"])

    def test_products_crud_validation_and_snapshot(self) -> None:
        st, r1 = self._req(
            "PUT",
            "/api/product-overrides/sku-yd100",
            {
                "bisRNo": "R-41009999",
                "gemCatId": "5116877-999",
                "baseCostInr": 42500,
                "leadDays": 12,
                "miiPctActual": 62,
                "stockStatus": "Ready Stock",
                "datasheetFile": "YD100_Rev2026.pdf",
                "notes": "Verified internal BOM",
            },
        )
        self.assertEqual(st, 200)
        self.assertEqual(r1["record"]["bisRNo"], "R-41009999")
        self.assertEqual(r1["record"]["leadDays"], 12)

        # Validation: out-of-range MII and negative cost must return 400
        st, _ = self._req("PUT", "/api/product-overrides/sku-yd100", {"miiPctActual": 120})
        self.assertEqual(st, 400)
        st, _ = self._req("PUT", "/api/product-overrides/sku-yd100", {"baseCostInr": -50})
        self.assertEqual(st, 400)

        # User product variant CRUD + validation
        st, _ = self._req("PUT", "/api/products/sku-u-bad", {"code": ""})
        self.assertEqual(st, 400)

        st, p1 = self._req(
            "PUT",
            "/api/products/sku-u-1",
            {"code": "yt100-pro-14", "name": "YURATAB Pro 14", "category": "Tablets"},
        )
        self.assertEqual(st, 200)
        self.assertEqual(p1["record"]["code"], "YT100-PRO-14")

        st, prods = self._req("GET", "/api/products")
        self.assertEqual(st, 200)
        self.assertIn("sku-yd100", prods["overrides"])
        self.assertEqual(len(prods["user_products"]), 1)

        st, ws = self._req("GET", "/api/workspace")
        self.assertEqual(st, 200)
        self.assertEqual(ws["product_overrides"]["sku-yd100"]["gemCatId"], "5116877-999")
        self.assertEqual(ws["user_products"][0]["code"], "YT100-PRO-14")

        st, d1 = self._req("DELETE", "/api/product-overrides/sku-yd100")
        self.assertEqual(st, 200)
        self.assertTrue(d1["deleted"])

        st, d2 = self._req("DELETE", "/api/products/sku-u-1")
        self.assertEqual(st, 200)
        self.assertTrue(d2["deleted"])

    def test_aftersales_crud_validation_and_snapshot(self) -> None:
        # Validation: missing buyer/summary must return 400
        st, _ = self._req("PUT", "/api/tickets/tk-bad", {"buyer": ""})
        self.assertEqual(st, 400)

        st, tk = self._req(
            "PUT",
            "/api/tickets/tk-1",
            {
                "ticketNo": "SRV-20270102-001",
                "buyer": "IIT Bombay",
                "gemcNo": "GEMC-511687712345",
                "sku": "YD100",
                "serialNo": "YUR-2027-001",
                "issueType": "Hardware Fault",
                "priority": "CRITICAL",
                "city": "Mumbai",
                "engineer": "Field Lead",
                "summary": "PSU replacement request",
                "status": "OPEN",
                "createdAt": "2027-01-02",
            },
        )
        self.assertEqual(st, 200)
        self.assertEqual(tk["record"]["buyer"], "IIT Bombay")
        self.assertEqual(tk["record"]["priority"], "CRITICAL")

        st, tlist = self._req("GET", "/api/tickets")
        self.assertEqual(st, 200)
        self.assertEqual(len(tlist["items"]), 1)
        self.assertEqual(tlist["items"][0]["id"], "tk-1")

        # Warranty asset validation & CRUD
        st, _ = self._req("PUT", "/api/warranty-assets/as-bad", {"serialNo": ""})
        self.assertEqual(st, 400)

        st, ast = self._req(
            "PUT",
            "/api/warranty-assets/as-1",
            {
                "serialNo": "YUR-2027-001",
                "sku": "YD100",
                "buyer": "IIT Bombay",
                "gemcNo": "GEMC-511687712345",
                "deliveryDate": "2027-01-02",
                "warrantyYears": 3,
                "warrantyEnd": "2030-01-02",
                "nonReturnHdd": True,
                "notes": "CRAC signed",
            },
        )
        self.assertEqual(st, 200)
        self.assertEqual(ast["record"]["serialNo"], "YUR-2027-001")
        self.assertTrue(ast["record"]["nonReturnHdd"])

        st, alist = self._req("GET", "/api/warranty-assets")
        self.assertEqual(st, 200)
        self.assertEqual(len(alist["items"]), 1)

        st, ws = self._req("GET", "/api/workspace")
        self.assertEqual(st, 200)
        self.assertEqual(len(ws["service_tickets"]), 1)
        self.assertEqual(ws["service_tickets"][0]["ticketNo"], "SRV-20270102-001")
        self.assertEqual(len(ws["warranty_assets"]), 1)
        self.assertEqual(ws["warranty_assets"][0]["warrantyEnd"], "2030-01-02")

        st, d1 = self._req("DELETE", "/api/tickets/tk-1")
        self.assertEqual(st, 200)
        self.assertTrue(d1["deleted"])

        st, d2 = self._req("DELETE", "/api/warranty-assets/as-1")
        self.assertEqual(st, 200)
        self.assertTrue(d2["deleted"])


if __name__ == "__main__":
    unittest.main()

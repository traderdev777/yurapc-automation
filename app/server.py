"""Zero-dependency stdlib HTTP JSON server for TenderOS REST API."""

from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from app.api import PreSubmissionBlockedError, TenderOSService

WEB_INDEX_PATH = Path(__file__).resolve().parent.parent / "web" / "index.html"


def build_handler(service: TenderOSService):
    class TenderOSHandler(BaseHTTPRequestHandler):
        def _send_html(self, code: int, html_bytes: bytes) -> None:
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html_bytes)))
            self.end_headers()
            self.wfile.write(html_bytes)

        def _send_json(self, code: int, payload) -> None:
            raw = json.dumps(payload, indent=2).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0:
                return {}
            return json.loads(self.rfile.read(length).decode("utf-8"))

        def do_OPTIONS(self) -> None:
            self._send_json(204, {})

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path in ("/", "/index.html"):
                if WEB_INDEX_PATH.exists():
                    self._send_html(200, WEB_INDEX_PATH.read_bytes())
                else:
                    self._send_json(404, {"error": "web/index.html not found"})
            elif path == "/data/live_feed.json":
                feed_file = WEB_INDEX_PATH.parent / "data" / "live_feed.json"
                if feed_file.exists():
                    self._send_json(200, json.loads(feed_file.read_text(encoding="utf-8")))
                else:
                    self._send_json(404, {"error": "data/live_feed.json not found"})
            elif path == "/api/live-feed":
                self._send_json(200, service.get_live_feed())
            elif path == "/api/health":
                self._send_json(200, {"status": "ok", "service": "tenderos-stdlib", "version": "2.0.0"})
            elif path == "/api/workspace":
                self._send_json(200, service.get_workspace_snapshot())
            elif path == "/api/maf-locks":
                self._send_json(200, service.get_maf_locks())
            elif path == "/api/orders":
                self._send_json(200, service.get_orders())
            elif path == "/api/bid-overrides":
                self._send_json(200, service.get_bid_overrides())
            elif path == "/api/bid-decisions":
                self._send_json(200, service.get_bid_decisions())
            elif path == "/api/compliances":
                self._send_json(200, service.get_compliances())
            elif path == "/api/products":
                self._send_json(200, service.get_products())
            elif path == "/api/product-overrides":
                self._send_json(200, service.get_product_overrides())
            elif path == "/api/tickets":
                self._send_json(200, service.get_service_tickets())
            elif path == "/api/warranty-assets":
                self._send_json(200, service.get_warranty_assets())
            elif path == "/api/profile":
                self._send_json(200, service.get_profile().to_dict())
            elif path == "/api/certificates/recommendations":
                self._send_json(200, service.get_cert_recommendations())
            elif path == "/api/vault":
                self._send_json(200, service.get_cert_vault())
            elif path == "/api/portfolio/dq-health":
                from urllib.parse import parse_qs
                qs = parse_qs(urlparse(self.path).query)
                sim = [s.strip() for s in qs.get("simulated_certs", [""])[0].split(",") if s.strip()]
                self._send_json(200, service.get_portfolio_dq_health(sim))
            elif path == "/api/analytics/market":
                self._send_json(200, service.get_analytics())
            elif path == "/api/rivals":
                self._send_json(200, service.get_rivals())
            elif path == "/api/rivals/bidders":
                from urllib.parse import parse_qs
                qs = parse_qs(urlparse(self.path).query)
                brand = qs.get("brand", [None])[0]
                status = qs.get("status", [None])[0]
                self._send_json(200, service.get_actual_bidders(brand=brand, status=status))
            elif path == "/api/rivals/daily-report":
                from urllib.parse import parse_qs
                qs = parse_qs(urlparse(self.path).query)
                days = int(qs.get("days", ["7"])[0])
                rival = qs.get("rival", [None])[0]
                self._send_json(200, service.get_daily_rival_reports(days=days, rival=rival))
            elif path == "/api/submissions":
                self._send_json(200, service.store.list_submissions())
            else:
                self._send_json(404, {"error": f"Unknown endpoint: {path}"})

        def do_PUT(self) -> None:
            path = urlparse(self.path).path
            try:
                if path == "/api/profile":
                    self._send_json(200, service.update_profile(self._read_json()).to_dict())
                elif path.startswith("/api/vault/"):
                    cid = path.split("/", 3)[3]
                    body = self._read_json()
                    self._send_json(
                        200,
                        service.update_vault_doc(
                            cid,
                            str(body.get("cert_no", "")),
                            str(body.get("issuer", "")),
                            str(body.get("issued_on", "")),
                            str(body.get("expires_on", "")),
                            str(body.get("file_ref", "")),
                            str(body.get("notes", "")),
                        ),
                    )
                elif path.startswith("/api/maf-locks/"):
                    lid = path.split("/", 3)[3]
                    self._send_json(200, service.upsert_maf_lock(lid, self._read_json()))
                elif path.startswith("/api/orders/"):
                    oid = path.split("/", 3)[3]
                    self._send_json(200, service.upsert_order(oid, self._read_json()))
                elif path.startswith("/api/bid-overrides/"):
                    bid_id = path.split("/", 3)[3]
                    self._send_json(200, service.upsert_bid_override(bid_id, self._read_json()))
                elif path.startswith("/api/bid-decisions/"):
                    bid_id = path.split("/", 3)[3]
                    body = self._read_json()
                    self._send_json(200, service.upsert_bid_decision(bid_id, str(body.get("decision", ""))))
                elif path.startswith("/api/compliances/"):
                    cid = path.split("/", 3)[3]
                    self._send_json(200, service.upsert_compliance(cid, self._read_json()))
                elif path.startswith("/api/product-overrides/"):
                    sku_id = path.split("/", 3)[3]
                    self._send_json(200, service.upsert_product_override(sku_id, self._read_json()))
                elif path.startswith("/api/products/"):
                    pid = path.split("/", 3)[3]
                    self._send_json(200, service.upsert_user_product(pid, self._read_json()))
                elif path.startswith("/api/tickets/"):
                    tid = path.split("/", 3)[3]
                    self._send_json(200, service.upsert_service_ticket(tid, self._read_json()))
                elif path.startswith("/api/warranty-assets/"):
                    aid = path.split("/", 3)[3]
                    self._send_json(200, service.upsert_warranty_asset(aid, self._read_json()))
                else:
                    self._send_json(404, {"error": f"Unknown endpoint: {path}"})
            except (KeyError, ValueError) as exc:
                self._send_json(400, {"error": str(exc)})

        def do_DELETE(self) -> None:
            path = urlparse(self.path).path
            if path.startswith("/api/maf-locks/"):
                lid = path.split("/", 3)[3]
                self._send_json(200, service.delete_maf_lock(lid))
            elif path.startswith("/api/orders/"):
                oid = path.split("/", 3)[3]
                self._send_json(200, service.delete_order(oid))
            elif path.startswith("/api/bid-overrides/"):
                bid_id = path.split("/", 3)[3]
                self._send_json(200, service.delete_bid_override(bid_id))
            elif path.startswith("/api/bid-decisions/"):
                bid_id = path.split("/", 3)[3]
                self._send_json(200, service.delete_bid_decision(bid_id))
            elif path.startswith("/api/compliances/"):
                cid = path.split("/", 3)[3]
                self._send_json(200, service.delete_compliance(cid))
            elif path.startswith("/api/product-overrides/"):
                sku_id = path.split("/", 3)[3]
                self._send_json(200, service.delete_product_override(sku_id))
            elif path.startswith("/api/products/"):
                pid = path.split("/", 3)[3]
                self._send_json(200, service.delete_user_product(pid))
            elif path.startswith("/api/tickets/"):
                tid = path.split("/", 3)[3]
                self._send_json(200, service.delete_service_ticket(tid))
            elif path.startswith("/api/warranty-assets/"):
                aid = path.split("/", 3)[3]
                self._send_json(200, service.delete_warranty_asset(aid))
            else:
                self._send_json(404, {"error": f"Unknown endpoint: {path}"})

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            try:
                body = self._read_json()
                if path == "/api/tenders/scan":
                    self._send_json(200, service.scan_and_rank(body.get("weights"), body.get("simulated_certs")))
                elif path == "/api/tenders/import-live":
                    self._send_json(200, service.import_live_feed(body))
                elif path == "/api/rfp/parse":
                    self._send_json(200, service.parse_and_evaluate_rfp(body.get("raw_text", "")))
                elif path == "/api/rivals/moves":
                    self._send_json(
                        200,
                        service.log_rival_move(
                            body["rival_name"],
                            body.get("move_type", "Pricing Move"),
                            body.get("severity", "Medium"),
                            body["summary"],
                            body.get("tender_bid_no", ""),
                        ),
                    )
                elif path == "/api/profile/analyze-website":
                    self._send_json(
                        200,
                        service.analyze_business_source(
                            url=body.get("url"),
                            raw_html=body.get("raw_html"),
                            apply=bool(body.get("apply", False)),
                        ),
                    )
                elif path.startswith("/api/tenders/") and path.endswith("/optimal-price"):
                    tid = path.split("/")[3]
                    self._send_json(200, service.get_optimal_price(tid))
                elif path.startswith("/api/tenders/") and path.endswith("/pre-submit-check"):
                    tid = path.split("/")[3]
                    self._send_json(
                        200,
                        service.pre_submit_check(
                            tid,
                            float(body["unit_price_excl_gst"]),
                            body.get("offered_model", ""),
                            body.get("emd_mode", "Bank Guarantee (ePBG)"),
                            body.get("simulated_certs"),
                            body.get("doc_acks"),
                        ),
                    )
                elif path.startswith("/api/tenders/") and path.endswith("/dossier"):
                    tid = path.split("/")[3]
                    self._send_json(200, service.build_dossier(tid, float(body["unit_price_excl_gst"]), body.get("offered_model", "Apex SKU"), body.get("emd_mode", "Bank Guarantee (ePBG)")))
                elif path.startswith("/api/tenders/") and path.endswith("/submit"):
                    tid = path.split("/")[3]
                    self._send_json(
                        200,
                        service.submit_bid(
                            tid,
                            float(body["unit_price_excl_gst"]),
                            body.get("offered_model", ""),
                            body.get("emd_mode", "Bank Guarantee (ePBG)"),
                            body.get("simulated_certs"),
                            body.get("doc_acks"),
                        ),
                    )
                else:
                    self._send_json(404, {"error": f"Unknown endpoint: {path}"})
            except PreSubmissionBlockedError as exc:
                self._send_json(422, {"error": str(exc), "audit": exc.audit})
            except (KeyError, ValueError) as exc:
                self._send_json(400, {"error": str(exc)})

        def log_message(self, fmt: str, *args) -> None:
            sys.stderr.write(f"[TenderOS] {fmt % args}\n")

    return TenderOSHandler


def main(host: str = "127.0.0.1", port: int = 8080) -> None:
    svc = TenderOSService()
    server = ThreadingHTTPServer((host, port), build_handler(svc))
    print(f"TenderOS API listening on http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()

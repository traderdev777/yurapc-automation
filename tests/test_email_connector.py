"""Unit tests for merge-safe live_sync.py and free Gmail IMAP/SMTP email_connector.py."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.email_connector import (
    DEFAULT_ALERT_TO,
    build_alert_email,
    parse_tender_alert_email,
    run_sync_and_alert,
)
from app.live_sync import merge_and_save_live_feed, merge_live_feeds


class TestMergeSafeLiveSync(unittest.TestCase):
    def test_merge_preserves_oems_moves_spreads_and_dedupes_bids(self) -> None:
        existing = {
            "schema_version": "2.4",
            "mode": "real_data_only",
            "sources": [{"label": "GeM", "url": "https://gem.gov.in"}],
            "yuratech_record": {"totalBids": 13102},
            "oem_profiles": [{"id": "hp", "brand": "HP"}],
            "rival_moves": [{"id": "mv-1", "entity": "HP"}],
            "verified_l1_l2_spreads": [{"bidNo": "GEM/2026/B/7708801", "pct": 7.2}],
            "live_tenders": [
                {"id": "real-8438129", "bidNo": "GEM/2026/B/8438129", "title": "Existing Desktop"}
            ],
        }
        incoming = {
            "sync_mode": "gmail_imap_sync",
            "live_tenders": [
                {"bidNo": "gem/2026/b/8438129", "title": "Duplicate Case"},
                {"bidNo": "GEM/2027/B/9001234", "title": "New High End Desktop", "buyer": "MoD Pune"},
            ],
            "rival_moves": [{"id": "mv-2", "entity": "VOLTRIQ"}],
        }
        merged, added = merge_live_feeds(existing, incoming)
        self.assertEqual(len(added), 1)
        self.assertEqual(added[0]["bidNo"], "gem/2027/b/9001234".upper().replace("gem", "GEM"))
        self.assertEqual(len(merged["live_tenders"]), 2)
        self.assertEqual(len(merged["oem_profiles"]), 1)
        self.assertEqual(len(merged["rival_moves"]), 2)
        self.assertEqual(len(merged["verified_l1_l2_spreads"]), 1)
        self.assertEqual(merged["yuratech_record"]["totalBids"], 13102)

    def test_merge_and_save_persists_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fp = Path(tmp) / "live_feed.json"
            fp.write_text(json.dumps({
                "live_tenders": [{"bidNo": "GEM/2026/B/1000001", "title": "Seed Bid"}],
                "oem_profiles": [{"id": "acer", "brand": "Acer"}],
            }), encoding="utf-8")
            merged, added = merge_and_save_live_feed(
                {"live_tenders": [{"bidNo": "GEM/2027/B/2000002", "title": "Fresh Bid"}]},
                fp,
            )
            self.assertEqual(len(added), 1)
            reloaded = json.loads(fp.read_text(encoding="utf-8"))
            self.assertEqual(len(reloaded["live_tenders"]), 2)
            self.assertEqual(reloaded["oem_profiles"][0]["id"], "acer")


class TestEmailConnector(unittest.TestCase):
    def test_parse_gem_email_alert_real_fields_and_null_undisclosed(self) -> None:
        subject = "GeM Bid Alert: GEM/2027/B/8512345 — Tablet Computer"
        body = (
            "Bid Number: GEM/2027/B/8512345\n"
            "Buyer: Directorate of Education, Mumbai, Maharashtra\n"
            "Quantity: 50\n"
            "Closing Date: 15-01-2027\n"
            "EMD Amount: Rs. 50000\n"
            "MSE Relaxation: No\n"
            "View: https://bidplus.gem.gov.in/showbidDocument/8512345\n"
        )
        rows = parse_tender_alert_email(subject, body, "alerts@gem.gov.in")
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual(r["bidNo"], "GEM/2027/B/8512345")
        self.assertEqual(r["portal"], "GeM")
        self.assertEqual(r["category"], "Tablets")
        self.assertEqual(r["skuId"], "sku-yt100")
        self.assertEqual(r["region"], "West")
        self.assertEqual(r["qty"], 50)
        self.assertEqual(r["closingDate"], "2027-01-15")
        self.assertIsNone(r["valueCr"])
        self.assertEqual(r["valueLabel"], "Verify PDF")
        self.assertFalse(r["msmeEmdExempt"])
        self.assertIn("YT100", r["riskNote"])
        self.assertIn("NO MSE", r["riskNote"])
        self.assertEqual(r["sourceUrl"], "https://bidplus.gem.gov.in/showbidDocument/8512345")

    def test_parse_cppp_email_alert(self) -> None:
        rows = parse_tender_alert_email(
            "eProcure Alert 2027_MOD_765432_1",
            "Organisation: Indian Railways, Bhopal\nItem: All in One PC\nEnd Date: 2027-01-20\n"
            "Estimated Value: Rs. 45 Lakhs\nLink: https://eprocure.gov.in/eprocure/app?id=765432",
            "eprocure-noreply@nic.in",
        )
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual(r["portal"], "CPPP")
        self.assertEqual(r["category"], "All-in-One PCs")
        self.assertEqual(r["region"], "Central")
        self.assertAlmostEqual(r["valueCr"], 0.45, places=3)
        self.assertEqual(r["closingDate"], "2027-01-20")

    def test_build_alert_email_contains_recipient_urgent_and_new(self) -> None:
        feed = {
            "live_tenders": [
                {"bidNo": "GEM/2026/B/8436140", "buyer": "GIDC", "closingDate": "2027-01-01", "daysLeft": 2, "valueLabel": "Verify PDF", "emdLabel": "₹60,500", "msmeEmdExempt": False, "sourceUrl": "https://gem.gov.in"}
            ],
            "verified_l1_l2_spreads": [{"pct": 14.1}],
        }
        added = [{"bidNo": "GEM/2027/B/9990001", "buyer": "BARC Mumbai", "closingDate": "2027-01-10", "valueLabel": "₹1.20 Cr", "emdLabel": "Verify PDF", "msmeEmdExempt": True, "sourceUrl": "https://bidplus.gem.gov.in"}]
        subject, plain, html_body = build_alert_email(feed, added, recipient=DEFAULT_ALERT_TO)
        self.assertEqual(DEFAULT_ALERT_TO, "traderdev25007@gmail.com")
        self.assertIn("1 New Live Bid", subject)
        self.assertIn("traderdev25007@gmail.com", plain)
        self.assertIn("GEM/2027/B/9990001", html_body)
        self.assertIn("NO MSE", html_body)
        self.assertNotIn("None", plain)

    def test_dry_run_and_missing_credentials_graceful(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            dry = run_sync_and_alert(dry_run=True)
            self.assertEqual(dry["status"], "dry_run")
            self.assertEqual(dry["recipients"], ["traderdev25007@gmail.com"])
            skipped = run_sync_and_alert(dry_run=False)
            self.assertEqual(skipped["status"], "skipped_no_credentials")

    def test_weekly_digest_email_and_escaping(self) -> None:
        from datetime import datetime, timedelta, timezone
        from app.email_connector import build_weekly_digest_email, run_weekly_digest

        soon = (datetime.now(timezone.utc).date() + timedelta(days=2)).isoformat()
        feed = {
            "live_tenders": [
                {"bidNo": "GEM/2027/B/1111111", "buyer": "<script>alert(1)</script> Buyer", "closingDate": soon, "emdLabel": "₹50,000", "category": "Tablets", "skuId": "sku-yt100", "title": "Tablet Computer (Android 14 / 12GB)"}
            ],
            "si_partners": [{"id": "si-1"}],
            "oem_partners": [{"id": "op-1", "name": "Microsoft", "category": "OS / Software", "supplyRisk": "High", "agreementStatus": "Verify"}],
            "verified_l1_l2_spreads": [{"pct": 14.1}],
            "rival_moves": [{"date": soon, "entity": "Acer", "summary": "Bid activity"}],
        }
        soon_amc = (datetime.now(timezone.utc).date() + timedelta(days=30)).isoformat()
        tickets = [
            {"ticketNo": "SRV-20270102-001", "buyer": "IIT Bombay", "priority": "CRITICAL", "status": "OPEN", "summary": "PSU down <img src=x onerror=alert(1)>"},
            {"ticketNo": "SRV-20270102-002", "buyer": "Closed Buyer", "priority": "CRITICAL", "status": "CLOSED", "summary": "Done"},
        ]
        assets = [
            {"serialNo": "YUR-2024-009", "buyer": "C-DAC Mumbai", "warrantyEnd": soon_amc},
        ]
        subj, plain, html_body = build_weekly_digest_email(
            feed, service_tickets=tickets, warranty_assets=assets
        )
        self.assertIn("1 Bids Closing in 7 Days", subj)
        self.assertIn("Microsoft", plain)
        self.assertIn("PRODUCT CATALOG & SPEC-GAP WATCH", plain)
        self.assertIn("YT701", plain)
        self.assertIn("Android 14–16 vs YT100 12/13", plain)
        self.assertIn("AFTER-SALES SERVICE SLA & AMC RENEWALS", plain)
        self.assertIn("Open tickets: 1 (Critical: 1)", plain)
        self.assertIn("AMC due ≤90d: 1", plain)
        self.assertIn("SRV-20270102-001", plain)
        self.assertIn("YUR-2024-009", plain)
        self.assertIn("CE LVD 2014/35/EU (IPAFG0093)", plain)
        self.assertIn("ISO/IEC 27001:2022 (IM-56250/0925)", plain)
        self.assertNotIn("27001:2013", plain)
        self.assertIn("Product Catalog &amp; Spec-Gap Watch", html_body)
        self.assertIn("After-Sales Service SLA &amp; AMC Renewals", html_body)
        self.assertNotIn("<script>", html_body)
        self.assertNotIn("<img src=x", html_body)
        self.assertIn("&lt;script&gt;", html_body)
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(run_weekly_digest(dry_run=True)["status"], "dry_run")
            self.assertEqual(run_weekly_digest(dry_run=False)["status"], "skipped_no_credentials")

    def test_daily_rivals_report_email_and_escaping(self) -> None:
        from app.email_connector import build_daily_rivals_report_email, run_daily_rivals_report

        feed = {
            "oem_profiles": [{"brand": "HP", "type": "Global Brand", "threat": "CRITICAL", "openBids": 137}],
            "rival_moves": [{"date": "2027-01-01", "entity": "VOLTRIQ", "entityType": "Indian Local OEM", "moveType": "Award", "summary": "<b>Test</b> <script>x</script>", "sourceUrl": "javascript:alert(1)"}],
            "verified_l1_l2_spreads": [{"bidNo": "7306536", "buyer": "Public GeM", "yuratechQuote": "₹7.38 L", "l2Bidder": "LAYA TECH", "l2Quote": "₹7.44 L", "spreadPct": 0.8}],
        }
        subj, plain, html_body = build_daily_rivals_report_email(feed, "traderdev25007@gmail.com")
        self.assertIn("1 OEMs", subj)
        self.assertIn("1 Moves", subj)
        self.assertIn("1 L1–L2 Spreads", subj)
        self.assertIn("VOLTRIQ", plain)
        self.assertIn("7306536", plain)
        self.assertIn("HP", plain)
        self.assertNotIn("<script>", html_body)
        self.assertNotIn("javascript:", html_body)
        self.assertIn("&lt;script&gt;", html_body)
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(run_daily_rivals_report(dry_run=True)["status"], "dry_run")
            self.assertEqual(run_daily_rivals_report(dry_run=False)["status"], "skipped_no_credentials")

    def test_daily_dq_report_email_and_escaping(self) -> None:
        from datetime import datetime, timedelta, timezone
        from app.email_connector import build_daily_dq_report_email, run_daily_dq_report

        future = (datetime.now(timezone.utc).date() + timedelta(days=5)).isoformat()
        feed = {
            "live_tenders": [
                {
                    "bidNo": "GEM/2027/B/9990001",
                    "buyer": "<script>alert(1)</script> Dept",
                    "closingDate": future,
                    "skuId": "sku-yt100",
                    "title": "Tablet Computer",
                    "riskNote": "High DQ risk — NO MSE relax",
                }
            ]
        }
        subj, plain, html_body = build_daily_dq_report_email(feed, "traderdev25007@gmail.com")
        self.assertIn("9 Disqualified Bids Explained", subj)
        self.assertIn("3 MII/MSE", subj)
        self.assertIn("1 Active Watch", subj)
        self.assertIn("9842232", plain)
        self.assertIn("UDYAM-MH-18-0272018", plain)
        self.assertIn("YT100 Tablet", plain)
        self.assertIn("No MSE relaxation", plain)
        self.assertIn("GEM/2026/B/7867167", plain)
        self.assertNotIn("<script>", html_body)
        self.assertIn("&lt;script&gt;", html_body)
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(run_daily_dq_report(dry_run=True)["status"], "dry_run")
            self.assertEqual(run_daily_dq_report(dry_run=False)["status"], "skipped_no_credentials")


if __name__ == "__main__":
    unittest.main()

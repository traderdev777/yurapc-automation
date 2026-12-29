"""Unit tests for TenderOS matching, priority scoring, cert ROI, dossier, and persistence."""

import tempfile
import unittest
from pathlib import Path

from app.api import PreSubmissionBlockedError, TenderOSService
from app.connectors import ingest_all_portals
from app.data import CERTIFICATES, DEFAULT_COMPANY, SEED_TENDERS
from app.engine import evaluate_tender, rank_tenders, recommend_certificates
from app.models import PriorityWeights


class TestTenderOSEngine(unittest.TestCase):
    def test_portal_ingestion_deduplicates_all_tenders(self):
        tenders = ingest_all_portals(DEFAULT_COMPANY)
        self.assertEqual(len(tenders), len(SEED_TENDERS))
        self.assertEqual(len({t.bid_no for t in tenders}), len(SEED_TENDERS))

    def test_missing_cert_blocks_and_simulation_unlocks(self):
        drdo_tender = next(t for t in SEED_TENDERS if t.id == "tnd-05")
        before = evaluate_tender(drdo_tender, DEFAULT_COMPANY)
        self.assertEqual(before.eligibility, "Blocked")
        self.assertIn("stqc", before.missing_required_certs)

        after = evaluate_tender(
            drdo_tender,
            DEFAULT_COMPANY,
            simulated_certs=["stqc"],
        )
        self.assertEqual(after.eligibility, "Eligible")
        self.assertGreater(after.win_probability, before.win_probability)

    def test_msme_emd_exemption_applied(self):
        kvs = next(t for t in SEED_TENDERS if t.id == "tnd-02")
        ev = evaluate_tender(kvs, DEFAULT_COMPANY)
        self.assertEqual(ev.effective_emd_lakhs, 0.0)

        sbi = next(t for t in SEED_TENDERS if t.id == "tnd-09")
        ev_sbi = evaluate_tender(sbi, DEFAULT_COMPANY)
        self.assertGreater(ev_sbi.effective_emd_lakhs, 0.0)

    def test_priority_weights_rerank_correctly(self):
        urgent_heavy = PriorityWeights(business_fit=5, win_prob=5, margin=5, strategic=5, urgency=80, cert_readiness=0)
        ranked = rank_tenders(SEED_TENDERS, DEFAULT_COMPANY, urgent_heavy)
        self.assertLessEqual(ranked[0].days_left, 11)

    def test_cert_recommendations_surface_critical_blockers(self):
        recs = recommend_certificates(CERTIFICATES, SEED_TENDERS, DEFAULT_COMPANY)
        top_missing = [r for r in recs if not r.is_held]
        self.assertTrue(any(r.cert_id == "iso27001" for r in top_missing))
        self.assertTrue(any(r.cert_id == "epr_ewaste" for r in top_missing))
        self.assertTrue(all(r.unlocked_value_cr >= 0 for r in top_missing))

    def test_service_dossier_and_sqlite_submission(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = TenderOSService(Path(tmp) / "test.db")
            scan = svc.scan_and_rank()
            self.assertEqual(scan["total_matched"], 12)

            dossier = svc.build_dossier("tnd-02", 38900, "YURAPC Desktop YD100", "MSME Exemption")
            self.assertEqual(len(dossier["documents"]), 5)
            self.assertIn("Class-I Local Supplier", dossier["documents"]["mii_self_certification"])

            # Anti-DQ gate MUST block tnd-01 (missing epr_ewaste & turnover below Rs 65 Cr)
            with self.assertRaises(PreSubmissionBlockedError) as ctx:
                svc.submit_bid("tnd-01", 51500, "YURAPC AIO Desktop YA100", "MSME Exemption")
            self.assertFalse(ctx.exception.audit["can_submit"])
            self.assertGreaterEqual(ctx.exception.audit["failed_count"], 2)

            # Anti-DQ gate MUST block YT100 tablet without MII origin proof
            yt_audit = svc.pre_submit_check("tnd-07", 13200, "YURAPC Tablet YT100", "MSME Exemption")
            self.assertEqual(yt_audit["status"], "BLOCKED")
            self.assertTrue(any(c["id"] == "pq_mii_origin" and c["status"] == "FAIL" for c in yt_audit["checks"]))

            # Anti-DQ gate MUST block invalid MSME Exemption on SBI (tnd-09)
            sbi_audit = svc.pre_submit_check("tnd-09", 49500, "YURAPC Desktop YD100", "MSME Exemption")
            self.assertTrue(any(c["id"] == "pq_emd_instrument" and c["status"] == "FAIL" for c in sbi_audit["checks"]))
            self.assertTrue(any(c["id"] == "cert_iso27001_2022" and c["status"] == "FAIL" for c in sbi_audit["checks"]))

            # Fully compliant KVS bid (tnd-02 + YD100) MUST pass and return audit token
            passed = svc.pre_submit_check("tnd-02", 38900, "YURAPC Desktop YD100", "MSME Exemption")
            self.assertTrue(passed["can_submit"])
            receipt = svc.submit_bid("tnd-02", 38900, "YURAPC Desktop YD100", "MSME Exemption")
            self.assertTrue(receipt["ack_ref"].startswith("ACK-"))
            self.assertTrue(receipt["audit_token"].startswith("AUD-"))
            self.assertEqual(len(svc.store.list_submissions()), 1)


if __name__ == "__main__":
    unittest.main()

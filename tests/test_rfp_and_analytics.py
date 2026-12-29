"""Unit tests for RFP parser, optimal bid pricing solver, and market intelligence."""

import tempfile
import unittest
from pathlib import Path

from app.analytics import get_market_intelligence, solve_optimal_bid_price
from app.api import TenderOSService
from app.data import DEFAULT_COMPANY, SEED_TENDERS
from app.engine import evaluate_tender
from app.rfp_parser import parse_rfp_text


SAMPLE_RFP = """
Supply of 2,500 All-in-One Desktop PCs for Regional Judicial Complexes
Bid No: GEM/2026/B/7199204
Buyer: High Court e-Committee, New Delhi
Estimated Value: Rs 14.5 Cr
EMD: Rs 29.0 Lakhs
Minimum Average Annual Turnover: Rs 45 Cr
Local Content Requirement: 50% (Class-I Make in India)
Closing in 12 days
Mandatory Certificates: ISO 9001:2015, ISO 27001:2022, BIS CRS (IS 13252), CPCB E-Waste EPR, GeM OEM Panel
Specs: Intel Core i5 14th Gen, 16 GB DDR5, 512 GB NVMe SSD, TPM 2.0, Windows 11 Pro, 3-Year On-Site Warranty.
"""


class TestRFPAndAnalytics(unittest.TestCase):
    def test_rfp_parser_extracts_structured_fields(self):
        parsed = parse_rfp_text(SAMPLE_RFP)
        t = parsed["tender"]
        self.assertEqual(t.bid_no, "GEM/2026/B/7199204")
        self.assertEqual(t.portal, "GeM")
        self.assertEqual(t.category, "All-in-One PCs")
        self.assertEqual(t.qty, 2500)
        self.assertAlmostEqual(t.value_cr, 14.5, places=1)
        self.assertAlmostEqual(t.emd_lakhs, 29.0, places=1)
        self.assertEqual(t.days_left, 12)
        self.assertIn("iso27001", t.required_certs)
        self.assertIn("epr_ewaste", t.required_certs)
        self.assertIn("mii_class1", t.required_certs)
        self.assertGreaterEqual(parsed["confidence_pct"], 80)

    def test_rfp_parser_rejects_empty_text(self):
        with self.assertRaises(ValueError):
            parse_rfp_text("   ")

    def test_optimal_bid_price_maximizes_expected_profit(self):
        tender = SEED_TENDERS[0]
        ev = evaluate_tender(tender, DEFAULT_COMPANY)
        opt = solve_optimal_bid_price(tender, ev)
        self.assertGreater(opt["optimal_unit_price"], opt["landed_cost_per_unit"])
        self.assertGreater(opt["expected_profit_cr"], 0)
        self.assertGreaterEqual(opt["win_probability_pct"], 5.0)

    def test_service_exposes_rfp_and_analytics(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = TenderOSService(Path(tmp) / "test.db")
            res = svc.parse_and_evaluate_rfp(SAMPLE_RFP)
            self.assertEqual(res["evaluation"]["eligibility"], "Blocked")
            self.assertIn("iso27001", res["evaluation"]["missing_required_certs"])

            opt = svc.get_optimal_price("tnd-02")
            self.assertIn("optimal_unit_price", opt)

            intel = get_market_intelligence()
            self.assertEqual(len(intel["competitors"]), 5)
            self.assertGreater(intel["overall_win_rate_pct"], 0)


if __name__ == "__main__":
    unittest.main()

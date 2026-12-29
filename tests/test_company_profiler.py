"""Unit tests for the automated OEM website Business DNA profiler."""

import tempfile
import unittest
from pathlib import Path

from app.api import TenderOSService
from app.company_profiler import (
    analyze_business_html,
    apply_patch_to_profile,
    validate_public_url,
)
from app.data import DEFAULT_COMPANY


SAMPLE_OEM_HTML = """
<!DOCTYPE html>
<html>
<head>
  <title>IndraByte Computing | Make in India Hardware OEM</title>
  <meta property="og:site_name" content="IndraByte Computing Pvt Ltd" />
  <meta name="description" content="Manufacturer of commercial desktops, business laptops, rackmount servers, and thin clients." />
</head>
<body>
  <h1>Indigenous Enterprise Computing</h1>
  <p>Headquartered in Pune, Maharashtra with 55+ service centres across India.</p>
  <p>Annual turnover Rs 190 Cr. Assembly capacity 60,000 units/year with 62% local content.</p>
  <p>Certifications: ISO 9001:2015, ISO 27001:2022, BIS CRS IS 13252, CPCB E-Waste EPR, GeM OEM Panel, MSME Udyam, RoHS.</p>
  <p>Dual Intel Xeon servers, DDR5 ECC, NVMe SSD, Windows 11 Pro and Linux desktops with 3-year on-site warranty.</p>
</body>
</html>
"""


class TestCompanyProfiler(unittest.TestCase):
    def test_extracts_oem_dna_from_html(self):
        result = analyze_business_html(SAMPLE_OEM_HTML, source_label="https://indrabyte.example")
        patch = result["profile_patch"]
        self.assertEqual(patch["name"], "IndraByte Computing Pvt Ltd")
        self.assertIn("Desktops", patch["products"])
        self.assertIn("Laptops", patch["products"])
        self.assertIn("Servers", patch["products"])
        self.assertIn("Thin Clients", patch["products"])
        self.assertIn("iso27001", patch["held_certs"])
        self.assertIn("epr_ewaste", patch["held_certs"])
        self.assertIn("mii_class1", patch["held_certs"])
        self.assertEqual(patch["annual_turnover_cr"], 190.0)
        self.assertEqual(patch["plant_capacity_units"], 60000)
        self.assertEqual(patch["service_centers"], 55)
        self.assertEqual(patch["local_content_pct"], 62.0)
        self.assertGreaterEqual(result["confidence_pct"], 85)

    def test_ssrf_guard_blocks_private_and_non_http_urls(self):
        for bad_url in [
            "file:///etc/passwd",
            "http://localhost:8080/secret",
            "http://127.0.0.1/admin",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.5/internal",
        ]:
            with self.subTest(url=bad_url):
                with self.assertRaises(ValueError):
                    validate_public_url(bad_url)

    def test_service_analyzes_and_applies_profile_patch(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = TenderOSService(Path(tmp) / "test.db")
            res = svc.analyze_business_source(raw_html=SAMPLE_OEM_HTML, apply=True)
            self.assertEqual(svc.get_profile().name, "IndraByte Computing Pvt Ltd")
            self.assertIn("iso27001", svc.get_profile().held_certs)
            self.assertIn("scan_summary", res)
            self.assertEqual(res["scan_summary"]["total_matched"], 12)

            patched = apply_patch_to_profile(DEFAULT_COMPANY, {"name": "Custom OEM"})
            self.assertEqual(patched.name, "Custom OEM")
            self.assertEqual(patched.annual_turnover_cr, DEFAULT_COMPANY.annual_turnover_cr)


if __name__ == "__main__":
    unittest.main()

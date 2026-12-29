"""NLP/regex tender notice & RFP clause extractor for Indian government IT hardware bids."""

from __future__ import annotations

import hashlib
import re
from typing import Any

from app.models import Tender

CERT_PATTERNS: dict[str, list[str]] = {
    "iso9001": [r"iso\s*9001"],
    "iso14001": [r"iso\s*14001"],
    "iso27001": [r"iso(?:/iec)?\s*27001"],
    "iso20000": [r"iso(?:/iec)?\s*20000"],
    "iso45001": [r"iso\s*45001"],
    "bis_crs": [r"\bbis\b", r"is\s*13252", r"\bcrs\b"],
    "mii_class1": [r"make\s+in\s+india", r"\bmii\b", r"class[\s-]*i\s+local", r"local\s+content"],
    "gem_oem": [r"gem\s+oem", r"oem\s+panel", r"vendor\s+assessment", r"rites"],
    "epr_ewaste": [r"\bepr\b", r"e[\s-]*waste", r"\bcpcb\b"],
    "stqc": [r"\bstqc\b", r"cert[\s-]*in", r"firmware\s+security"],
    "mil_std": [r"mil[\s-]*std[\s-]*810", r"\bip65\b", r"\bip67\b", r"ruggedis(?:ed|ed|ation)?"],
    "tco_epeat": [r"\btco\s*(?:9|8)?", r"\bepeat\b"],
    "rohs": [r"\brohs\b"],
    "energy_star": [r"energy\s*star", r"\bbee\b\s*star"],
}

CATEGORY_RULES: list[tuple[str, list[str], float, float]] = [
    ("Rugged Devices", [r"rugged", r"tactical\s+laptop", r"mil[\s-]*std"], 118000, 142000),
    ("Servers", [r"\bserver\b", r"\bxeon\b", r"rackmount", r"\b2u\b"], 232000, 298000),
    ("Workstations", [r"workstation", r"threadripper", r"quadro", r"\brtx\s*\d{4}"], 289000, 355000),
    ("All-in-One PCs", [r"all[\s-]*in[\s-]*one", r"\baio\b"], 45500, 52500),
    ("Thin Clients", [r"thin\s+client", r"fanless", r"\bvdi\b"], 13200, 16800),
    ("Tablets", [r"\btablet\b", r"android\s+\d+", r"\bmdm\b"], 10900, 13400),
    ("Monitors", [r"\bmonitors?\b", r"ips\s+display", r"21\.5\"|23\.8\"|32\""], 9400, 12200),
    ("Laptops", [r"\blaptop\b", r"notebook", r"ultrabook"], 49800, 59500),
    ("Desktops", [r"\bdesktop\b", r"commercial\s+pc", r"core\s+i[3579]"], 34800, 41500),
]

SPEC_TOKENS = [
    "desktop", "laptop", "aio", "all-in-one", "server", "xeon", "workstation",
    "thin client", "rugged", "tablet", "monitor", "ips", "intel", "amd", "nvme", "ssd", "ddr5",
    "ddr4", "tpm", "bis", "windows", "linux", "ubuntu", "on-site", "warranty",
    "make in india", "ip65", "gpu", "rtx",
]


def _extract_first_float(patterns: list[str], text: str, default: float) -> float:
    for pat in patterns:
        m = re.search(pat, text, flags=re.IGNORECASE)
        if m:
            raw = m.group(1).replace(",", "")
            try:
                return float(raw)
            except ValueError:
                continue
    return default


def parse_rfp_text(raw_text: str) -> dict[str, Any]:
    """Extract structured tender parameters and build a normalized Tender object."""
    text = raw_text.strip()
    if not text:
        raise ValueError("RFP text cannot be empty")
    lower = text.lower()

    # Bid ID detection
    bid_match = re.search(r"\b((?:GEM|CPPP|IREPS|BEL|NIC|MH|UP|TN|KA)[A-Z0-9/_-]{5,24})\b", text, flags=re.IGNORECASE)
    short_hash = hashlib.sha1(text.encode("utf-8")).hexdigest()[:6].upper()
    bid_no = bid_match.group(1).upper() if bid_match else f"RFP/2026/PARSED/{short_hash}"

    # Portal detection
    if "gem" in lower or bid_no.startswith("GEM"):
        portal = "GeM"
    elif "ireps" in lower or "railway" in lower:
        portal = "IREPS"
    elif "defence" in lower or "mod " in lower or "drdo" in lower or "army" in lower:
        portal = "Defence"
    elif "cppp" in lower or "eprocure" in lower or "aiims" in lower:
        portal = "CPPP"
    else:
        portal = "State e-Procure"

    # Buyer detection
    buyer_match = re.search(r"(?:buyer|department|organization|ministry|procuring entity)\s*[:\-]\s*([^\n.;]+)", text, flags=re.IGNORECASE)
    buyer = buyer_match.group(1).strip()[:72] if buyer_match else f"{portal} Procuring Authority"

    # Category & default unit pricing
    category, unit_cost, mid_l1 = "Desktops", 34800.0, 41500.0
    for cat, pats, cost, l1 in CATEGORY_RULES:
        if any(re.search(p, lower) for p in pats):
            category, unit_cost, mid_l1 = cat, cost, l1
            break

    # Quantity
    qty = int(_extract_first_float([
        r"(?:quantity|qty|total\s+units|supply\s+of)\s*[:\-]?\s*(\d{1,3}(?:,\d{3})+|\d{2,6})\s*(?:units|nos|pcs|laptops|desktops|servers|tablets|pcs)?",
        r"(\d{1,3}(?:,\d{3})+|\d{2,6})\s+(?:units|nos\.?|desktops|laptops|all-in-one|servers|tablets|workstations|thin\s+clients)",
    ], text, 1000))
    qty = max(1, min(200000, qty))

    # Contract Value (Cr or Lakhs)
    val_cr = _extract_first_float([
        r"(?:estimated\s+value|bid\s+value|contract\s+value|tender\s+value)\s*[:\-]?\s*(?:rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)\s*(?:cr|crore|crores)",
        r"(?:rs\.?|inr|₹)\s*(\d+(?:\.\d+)?)\s*(?:cr|crore|crores)",
    ], text, 0.0)
    if val_cr <= 0:
        val_l = _extract_first_float([
            r"(?:estimated\s+value|bid\s+value)\s*[:\-]?\s*(?:rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)\s*(?:lakh|lakhs|\bl\b)",
        ], text, 0.0)
        val_cr = round(val_l / 100.0, 2) if val_l > 0 else round((qty * mid_l1) / 1e7, 2)

    # EMD (Lakhs)
    emd_lakhs = _extract_first_float([
        r"\bemd\b[^\d]{0,18}(?:rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)\s*(?:lakh|lakhs|\bl\b)",
    ], text, round(val_cr * 2.0, 1))

    # Turnover (Cr)
    min_turnover = _extract_first_float([
        r"turnover[^\d]{0,28}(?:rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)\s*(?:cr|crore|crores)",
    ], text, max(10.0, round(val_cr * 2.8, 0)))

    # Local content %
    min_mii = _extract_first_float([
        r"(?:local\s+content|mii)[^\d]{0,24}(\d{2,3})\s*%",
    ], text, 50.0)

    # Closing days
    days_left = int(_extract_first_float([
        r"(?:closes?\s+in|closing\s+in|due\s+in|deadline)\s*[:\-]?\s*(\d{1,3})\s*days?",
    ], text, 14))
    days_left = max(1, min(120, days_left))

    # Certs detection
    detected_certs: list[str] = []
    for cert_id, pats in CERT_PATTERNS.items():
        if any(re.search(p, lower) for p in pats):
            detected_certs.append(cert_id)
    if not detected_certs:
        detected_certs = ["iso9001", "bis_crs"]

    # MSME exemption detection
    msme_exempt = not bool(re.search(r"no\s+msme\s+exemption|emd\s+exemption\s*[:\-]?\s*no|non[\s-]*exempt", lower))

    # Spec tokens
    found_tokens = [tok for tok in SPEC_TOKENS if tok in lower]
    if not found_tokens:
        found_tokens = [category.lower().split()[0], "warranty", "bis"]

    # Title heuristic
    first_line = next((ln.strip() for ln in text.splitlines() if len(ln.strip()) > 12), "")
    title = first_line[:88] if first_line else f"Supply of {qty:,} {category}"

    tender = Tender(
        id=f"rfp-{short_hash.lower()}",
        bid_no=bid_no,
        title=title,
        buyer=buyer,
        portal=portal,
        category=category,
        region="Pan-India" if "pan-india" in lower or "all india" in lower else "North",
        qty=qty,
        value_cr=round(val_cr, 2),
        emd_lakhs=round(emd_lakhs, 1),
        days_left=days_left,
        unit_cost_est=unit_cost,
        min_turnover_cr=min_turnover,
        min_local_content_pct=min_mii,
        min_capacity_units=max(1000, qty * 2),
        msme_emd_exempt=msme_exempt,
        required_certs=detected_certs,
        preferred_certs=["energy_star"] if "energy_star" not in detected_certs else [],
        l1_low=round(mid_l1 * 0.93, -2),
        l1_high=round(mid_l1 * 1.06, -2),
        strategic_base=82.0 if val_cr >= 10 else 72.0,
        competition_count=4,
        spec_tokens=found_tokens,
        competitors=["HP India", "Dell India", "Lenovo India", "Acer India"],
        risk_note=f"Auto-parsed from RFP text ({len(detected_certs)} cert clauses detected). Verify physical PDF corrigenda prior to submission.",
    )

    confidence = min(98, 56 + (10 if bid_match else 0) + (8 if buyer_match else 0) + min(16, len(detected_certs) * 4) + (8 if len(found_tokens) >= 4 else 0))

    return {
        "confidence_pct": confidence,
        "detected_cert_ids": detected_certs,
        "detected_spec_tokens": found_tokens,
        "tender": tender,
    }

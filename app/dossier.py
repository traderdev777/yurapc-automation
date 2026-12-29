"""Automated bid dossier and statutory declaration generator."""

from __future__ import annotations

from datetime import date

from app.models import CompanyProfile, Tender


def generate_bid_dossier(
    tender: Tender,
    company: CompanyProfile,
    unit_price_excl_gst: float,
    offered_model: str,
    emd_mode: str = "Bank Guarantee (ePBG)",
) -> dict[str, str]:
    """Generate the five core mandatory Indian government bid documents."""
    today = date.today().strftime("%d %B %Y")
    subtotal = unit_price_excl_gst * tender.qty
    gst = subtotal * 0.18
    total = subtotal + gst
    mii_class = "Class-I Local Supplier" if company.local_content_pct >= 50 else "Class-II Local Supplier"

    return {
        "maf": (
            f"MANUFACTURER AUTHORIZATION FORM (MAF)\nDate: {today}\n"
            f"Bid Reference: {tender.bid_no}\nTo: {tender.buyer}\n\n"
            f"We, {company.name} (CIN: {company.cin}), operating from {company.hq} "
            f"(capacity: {company.plant_capacity_units:,} units/yr), authorize direct OEM "
            f"participation for {tender.qty:,} units of {offered_model} ({tender.category}), "
            f"backed by {company.service_centers} authorized service hubs across India."
        ),
        "cover_and_non_blacklist": (
            f"COVER LETTER & NON-BLACKLISTING UNDERTAKING\nDate: {today}\n"
            f"Bid No: {tender.bid_no} | Portal: {tender.portal}\n\n"
            f"{company.name} (GSTIN: {company.gstin}) submits this compliant bid for '{tender.title}'. "
            f"We certify we are not blacklisted/debarred by any Central/State Government body or PSU. "
            f"Annual Turnover: Rs {company.annual_turnover_cr} Cr | Net Worth: Rs {company.net_worth_cr} Cr."
        ),
        "mii_self_certification": (
            f"PPP-MII ORDER 2017 SELF-CERTIFICATION\nDate: {today}\n"
            f"Bid Reference: {tender.bid_no}\n\n"
            f"{company.name} certifies that {offered_model} qualifies as a {mii_class} "
            f"with {company.local_content_pct}% verified local content (tender minimum: {tender.min_local_content_pct}%)."
        ),
        "warranty_escalation_matrix": (
            f"ON-SITE WARRANTY & ESCALATION MATRIX\nBid: {tender.bid_no} | Buyer: {tender.buyer}\n"
            f"Service Hubs: {company.service_centers} | Model: {offered_model}\n"
            "L1 (0-4h): Remote triage | L2 (4-24h): On-site engineer NBD | "
            "L3 (>24h): Regional manager & standby unit | L4: VP Customer Success."
        ),
        "boq_commercial_summary": (
            f"COMMERCIAL PRICE BID / BOQ SUMMARY\nBid: {tender.bid_no} | Qty: {tender.qty:,}\n"
            f"Unit Price (Excl. GST): Rs {unit_price_excl_gst:,.2f}\n"
            f"Subtotal (Excl. GST): Rs {subtotal:,.2f}\n"
            f"GST (18%): Rs {gst:,.2f}\n"
            f"Total All-Inclusive: Rs {total:,.2f} (Rs {total / 1e7:.2f} Cr)\n"
            f"EMD Mode: {emd_mode}"
        ),
    }

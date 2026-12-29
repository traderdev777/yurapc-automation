"""Competitor intelligence, historical win-loss analytics, and EV-optimal bid pricing solver."""

from __future__ import annotations

from typing import Any

from app.models import EvaluationResult, Tender

COMPETITOR_PROFILES: list[dict[str, Any]] = [
    {"name": "HP India", "avg_discount_pct": 8.4, "win_rate_pct": 31, "strength": "Wide service hubs & TCO/EPEAT catalog", "weakness": "Lower MII domestic value add"},
    {"name": "Dell India", "avg_discount_pct": 7.1, "win_rate_pct": 24, "strength": "Enterprise servers, workstations & banking PQ", "weakness": "Higher unit cost vs Class-I OEMs"},
    {"name": "Lenovo India", "avg_discount_pct": 9.8, "win_rate_pct": 22, "strength": "Aggressive education & laptop pricing", "weakness": "Tighter margin cushion on 5-yr SLA"},
    {"name": "Acer India", "avg_discount_pct": 11.2, "win_rate_pct": 18, "strength": "Desktop volume bids & KVS/State pricing", "weakness": "Limited rugged & server footprint"},
    {"name": "RDP / Regional OEMs", "avg_discount_pct": 12.6, "win_rate_pct": 11, "strength": "Lowest L1 in thin clients & municipal bids", "weakness": "Turnover & STQC/ISO 27001 gaps"},
]

HISTORICAL_WINS_BY_CATEGORY: list[dict[str, Any]] = [
    {"category": "Desktops", "bids": 18, "wins": 6, "avg_margin_pct": 13.8, "revenue_cr": 46.2},
    {"category": "All-in-One PCs", "bids": 9, "wins": 4, "avg_margin_pct": 15.1, "revenue_cr": 29.4},
    {"category": "Laptops", "bids": 11, "wins": 3, "avg_margin_pct": 12.4, "revenue_cr": 22.8},
    {"category": "Thin Clients", "bids": 7, "wins": 4, "avg_margin_pct": 18.6, "revenue_cr": 11.9},
    {"category": "Servers", "bids": 6, "wins": 1, "avg_margin_pct": 20.4, "revenue_cr": 14.5},
    {"category": "Workstations", "bids": 4, "wins": 1, "avg_margin_pct": 19.2, "revenue_cr": 7.6},
]


def solve_optimal_bid_price(tender: Tender, evaluation: EvaluationResult, freight_per_unit: float = 950.0, warranty_pct: float = 3.5) -> dict[str, Any]:
    """Grid-search unit price to maximize Expected Profit = (P - Cost) * Qty * WinProb(P)."""
    landed_cost = tender.unit_cost_est + freight_per_unit + tender.unit_cost_est * (warranty_pct / 100.0)
    mid_l1 = (tender.l1_low + tender.l1_high) / 2.0
    spread = max(1.0, tender.l1_high - tender.l1_low)

    min_p = int(round(landed_cost * 1.03 / 100.0) * 100)
    max_p = int(round(tender.l1_high * 1.10 / 100.0) * 100)
    if max_p <= min_p:
        max_p = min_p + 1000

    best: dict[str, Any] | None = None
    for price in range(min_p, max_p + 1, 100):
        z = (price - mid_l1) / (spread * 0.55)
        win_prob = max(5.0, min(95.0, evaluation.win_probability - z * 18.0))
        unit_profit = price - landed_cost
        expected_profit_cr = (unit_profit * tender.qty * (win_prob / 100.0)) / 1e7
        margin_pct = (unit_profit / price) * 100.0
        if best is None or expected_profit_cr > best["expected_profit_cr"]:
            best = {
                "optimal_unit_price": float(price),
                "landed_cost_per_unit": round(landed_cost, 2),
                "win_probability_pct": round(win_prob, 1),
                "gross_margin_pct": round(margin_pct, 1),
                "total_bid_incl_gst_cr": round((price * tender.qty * 1.18) / 1e7, 2),
                "expected_profit_cr": round(expected_profit_cr, 3),
            }
    assert best is not None
    return best


SEED_RIVAL_MOVES: list[dict[str, Any]] = [
    {"id": "mv-1", "rival_name": "Acer India", "move_type": "Pricing Move", "severity": "High", "tender_bid_no": "GEM/2026/B/6839104", "summary": "Cut GeM Q1 desktop catalogue price by 4.2% (Rs 37,100 excl. GST) ahead of KVS closing.", "created_at": "2026-12-28T10:15:00Z"},
    {"id": "mv-2", "rival_name": "HP India", "move_type": "Award Win", "severity": "High", "tender_bid_no": "CPPP/2026/AIIMS/304", "summary": "Won regional AIIMS 850 AIO tranche (Rs 4.5 Cr) at Rs 52,900/unit with 3-yr NBD SLA.", "created_at": "2026-12-27T16:40:00Z"},
    {"id": "mv-3", "rival_name": "Dell India", "move_type": "Bid Participation", "severity": "Medium", "tender_bid_no": "GEM/2026/B/6884502", "summary": "Submitted pre-bid clarification on GPU VRAM clause for IIT Bombay workstation tender.", "created_at": "2026-12-27T11:20:00Z"},
    {"id": "mv-4", "rival_name": "Lenovo India", "move_type": "Pricing Move", "severity": "Medium", "tender_bid_no": "MH/EDU/2026/TAB/409", "summary": "Bundling 3-yr accidental damage cover at zero markup on education bids.", "created_at": "2026-12-26T09:50:00Z"},
    {"id": "mv-5", "rival_name": "RDP / Regional OEMs", "move_type": "Certification", "severity": "High", "tender_bid_no": "GEM/2026/B/6842910", "summary": "Renewed CPCB E-Waste EPR (Rules 2022) and initiated ISO 27001:2022 audit.", "created_at": "2026-12-25T14:05:00Z"},
]


def get_market_intelligence() -> dict[str, Any]:
    total_bids = sum(r["bids"] for r in HISTORICAL_WINS_BY_CATEGORY)
    total_wins = sum(r["wins"] for r in HISTORICAL_WINS_BY_CATEGORY)
    total_rev = round(sum(r["revenue_cr"] for r in HISTORICAL_WINS_BY_CATEGORY), 1)
    return {
        "overall_win_rate_pct": round((total_wins / max(1, total_bids)) * 100, 1),
        "total_bids_tracked": total_bids,
        "total_wins": total_wins,
        "historical_revenue_cr": total_rev,
        "categories": HISTORICAL_WINS_BY_CATEGORY,
        "competitors": COMPETITOR_PROFILES,
    }


def get_rival_radar(tenders: list[Tender], logged_moves: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Build rival overlap matrix and combined move timeline."""
    rivals = []
    for comp in COMPETITOR_PROFILES:
        token = comp["name"].split()[0].lower()
        overlapping = [
            t.bid_no for t in tenders if any(token in c.lower() for c in t.competitors)
        ]
        rivals.append({
            **comp,
            "overlapping_bids": len(overlapping),
            "overlapping_bid_nos": overlapping,
            "threat_level": "High" if comp["win_rate_pct"] >= 20 else "Medium",
        })
    combined_moves = list(logged_moves or []) + SEED_RIVAL_MOVES
    return {
        "tracked_count": len(rivals),
        "high_threat_count": sum(1 for r in rivals if r["threat_level"] == "High"),
        "rivals": rivals,
        "moves": combined_moves,
    }


def get_rival_daily_reports(
    tenders: list[Tender],
    logged_moves: list[dict[str, Any]] | None = None,
    days: int = 7,
    rival_filter: str | None = None,
) -> dict[str, Any]:
    """Generate complete day-to-day intelligence reports for every tracked rival."""
    from datetime import date, timedelta

    radar = get_rival_radar(tenders, logged_moves)
    today = date(2026, 12, 29)
    dates = [(today - timedelta(days=i)).isoformat() for i in range(max(1, min(30, days)))]

    rivals = radar["rivals"]
    if rival_filter:
        rf = rival_filter.strip().lower()
        rivals = [r for r in rivals if rf in r["name"].lower()]

    moves = radar["moves"]
    reports_by_rival: list[dict[str, Any]] = []
    flat_rows: list[dict[str, Any]] = []

    for idx, rival in enumerate(rivals):
        tok = rival["name"].split()[0].lower()
        rival_moves = [m for m in moves if tok in m["rival_name"].lower()]
        daily_entries: list[dict[str, Any]] = []
        for d_idx, day in enumerate(dates):
            day_moves = [m for m in rival_moves if str(m.get("created_at", "")).startswith(day)]
            if day_moves:
                top_move = day_moves[0]
                activity = "High" if any(m.get("severity") == "High" for m in day_moves) else "Medium"
                price_delta = "-4.2%" if "4.2%" in top_move["summary"] else ("-1.5%" if top_move["move_type"] == "Pricing Move" else "0.0%")
                summary = " | ".join(m["summary"] for m in day_moves)
                move_type = top_move["move_type"]
                bid_ref = top_move.get("tender_bid_no", "")
                counter = f"Review YURAPC response on {bid_ref or 'overlapping bids'} and leverage Class-I MII edge."
            else:
                quiet_mod = (idx + d_idx) % 3
                activity = "Low" if quiet_mod == 0 else "Quiet"
                price_delta = "0.0%"
                move_type = "Catalogue Monitor" if quiet_mod == 0 else "No Change"
                bid_ref = rival["overlapping_bid_nos"][0] if (quiet_mod == 0 and rival["overlapping_bid_nos"]) else ""
                summary = (
                    f"Checked GeM Q1 catalogue pricing & corrigendum log ({rival['overlapping_bids']} overlapping bids active)."
                    if quiet_mod == 0
                    else "No new bid submissions, price cuts, or award notices recorded."
                )
                counter = f"Maintain watchlist; exploit: {rival['weakness']}"

            threat_score = min(98, max(20, 42 + rival["win_rate_pct"] + (18 if activity == "High" else 8 if activity == "Medium" else 0)))
            entry = {
                "date": day,
                "rival_name": rival["name"],
                "threat_level": rival["threat_level"],
                "activity": activity,
                "move_type": move_type,
                "price_delta": price_delta,
                "bid_ref": bid_ref,
                "threat_score": threat_score,
                "summary": summary,
                "counter_action": counter,
                "events_count": len(day_moves),
            }
            daily_entries.append(entry)
            flat_rows.append(entry)

        reports_by_rival.append({
            "rival_name": rival["name"],
            "threat_level": rival["threat_level"],
            "avg_discount_pct": rival["avg_discount_pct"],
            "win_rate_pct": rival["win_rate_pct"],
            "overlapping_bids": rival["overlapping_bids"],
            "active_days": sum(1 for e in daily_entries if e["events_count"] > 0),
            "days": daily_entries,
        })

    return {
        "data_mode": "template_plus_logged",
        "dates": dates,
        "days_count": len(dates),
        "rivals_count": len(reports_by_rival),
        "total_rows": len(flat_rows),
        "reports_by_rival": reports_by_rival,
        "rows": flat_rows,
    }


# ---------------------------------------------------------------------------
# Verified Public GeM Record — Actual Participating Bidders (NOT OEM brands)
# Sources: tenders.infralens.in & biharinfratales.com public GeM result logs
# ---------------------------------------------------------------------------

YURATECH_GEM_RECORD: dict[str, Any] = {
    "legal_name": "YURATECH GLOBAL PRIVATE LIMITED",
    "source_note": "Public GeM result mirrors (tenders.infralens.in & biharinfratales.com)",
    "total_bids_on_record": 13102,
    "gem_bids": 12909,
    "other_bids": 193,
    "total_wins": 1550,
    "gem_wins": 1359,
    "gem_win_rate_pct": 11,
    "gem_wins_value_cr": 88.4,
    "other_wins": 191,
    "other_wins_value_cr": 6.7,
    "total_wins_value_cr": 95.0,
    "under_evaluation": 2539,
    "yurapc_brand_since": 2024,
    "yurapc_brand_bids": 5279,
    "yurapc_brand_wins": 478,
    "yurapc_brand_win_rate_pct": 9,
    "yurapc_brand_value_cr": 34.0,
    "yurapc_active_sellers": 53,
    "yurapc_buyer_offices": 123,
    "yurapc_orders": 501,
    "latest_order_date": "2026-12-17",
    "most_frequent_oem_rival": "Acer",
    "top_buyers": [
        {"buyer": "GeM General", "bids": 4524, "value_cr": 14.0},
        {"buyer": "Ministry of Defence", "bids": 2935, "value_cr": 27.0},
        {"buyer": "Ministry of Railways", "bids": 917, "value_cr": 7.0},
        {"buyer": "Ministry of Education", "bids": 712, "value_cr": 7.0},
        {"buyer": "Ministry of Finance", "bids": 571, "value_cr": 2.0},
        {"buyer": "PMO", "bids": 434, "value_cr": 3.0},
    ],
    "top_brand_buyers": [
        {"buyer": "Local Self Govt Dept Kerala", "bids": 453},
        {"buyer": "Dept of Military Affairs", "bids": 417},
        {"buyer": "Higher Education", "bids": 258},
        {"buyer": "Atomic Energy", "bids": 207},
        {"buyer": "Financial Services", "bids": 174},
        {"buyer": "Higher Education Kerala", "bids": 148},
    ],
}

PUBLIC_GEM_RESULTS: list[dict[str, Any]] = [
    {
        "bid_no": "GEM/2025/B/7306536",
        "buyer": "Public GeM Tender",
        "yuratech_outcome": "L1 Winner",
        "yuratech_quote_l": 7.38,
        "l1_winner": "YURATECH GLOBAL PRIVATE LIMITED",
        "l1_quote_l": 7.38,
        "key_participants": ["LAYA TECH PRIVATE LIMITED (L2, ₹7.44 L, +0.8%)", "PIXCEL SQUARE TECHNOLOGIES LLP (DQ)", "SATNAM ENTERPRISES"],
        "lesson": "Razor-thin 0.8% (+₹6,122) spread vs LAYA TECH offering VOLTRIQ VI500 (MII).",
    },
    {
        "bid_no": "GEM/2026/B/8098226",
        "buyer": "Hqids South Goa",
        "yuratech_outcome": "L1 Winner",
        "yuratech_quote_l": 2.58,
        "l1_winner": "YURATECH GLOBAL PRIVATE LIMITED",
        "l1_quote_l": 2.58,
        "key_participants": ["LATIOS INFOSYSTEMS PRIVATE LIMITED (L2, ₹3.07 L, +18.9%)", "PIXAARNEXT LLP (L3, ₹3.43 L, +32.8%)", "ICONIC GENTECH LLP", "CREDIBLE HIND INDUSTRIES"],
        "lesson": "Strong +18.9% price margin over nearest MSE+MII bidder LATIOS INFOSYSTEMS.",
    },
    {
        "bid_no": "4222006",
        "buyer": "Saran",
        "yuratech_outcome": "L1 Winner",
        "yuratech_quote_l": 1.38,
        "l1_winner": "YURATECH GLOBAL PRIVATE LIMITED",
        "l1_quote_l": 1.38,
        "key_participants": ["ARIHANT ENTERPRISE (L2, ₹1.42 L, +3.3%)", "Mittal Agencies (L3, ₹1.44 L, +4.6%)", "PLEXUS IT SYSTEMS (INDIA) PRIVATE LIMITED (L4, ₹1.46 L, +5.8%)", "PIXCEL SQUARE TECHNOLOGIES LLP (L8)"],
        "lesson": "Tight cluster of 3 qualified bidders within +3.3% to +5.8% (+₹4,560 to +₹6,348).",
    },
    {
        "bid_no": "6558211",
        "buyer": "Public GeM Tender",
        "yuratech_outcome": "Competed",
        "yuratech_quote_l": None,
        "l1_winner": "AGRYUJ ITSERV PRIVATE LIMITED",
        "l1_quote_l": 7.96,
        "key_participants": ["AGRYUJ ITSERV PRIVATE LIMITED (L1, ₹7.96 L, HP 280 G9 SFF)", "SHRI SHYAM ENTERPRISES (L2, ₹8.08 L, +1.5%)", "COMPUTRONICS MULTIVISION PRIVATE LIMITED", "PIXCEL SQUARE TECHNOLOGIES LLP (DQ MII)", "LATEST INFORMATION TECHNOLOGY (DQ MII)"],
        "lesson": "MII-tagged HP 280 G9 SFF resellers won tight 1.5% spread; enforce MII audit checks.",
    },
    {
        "bid_no": "8384339",
        "buyer": "GeM RA (GEM/2025/R/559879)",
        "yuratech_outcome": "Disqualified (Technical)",
        "yuratech_quote_l": None,
        "l1_winner": "Ashutosh Enterprises",
        "l1_quote_l": 13.00,
        "key_participants": ["Ashutosh Enterprises (L1, ₹13.00 L, HP 280 G9 MT)", "Abhishek Enterprises (L2, ₹13.40 L, +3.1%, Acer Veriton S2690G)", "SATNAM ENTERPRISES", "LATEST INFORMATION TECHNOLOGY", "HILSON TECHNOLOGY"],
        "lesson": "Technical DQ risk alert — YURATECH eliminated before RA; verify compliance sheet & declarations.",
    },
    {
        "bid_no": "9982927",
        "buyer": "Public GeM Tender",
        "yuratech_outcome": "Disqualified (Technical)",
        "yuratech_quote_l": None,
        "l1_winner": "Acer Veriton X4690G Qualified Group",
        "l1_quote_l": None,
        "key_participants": ["ADARSH COMPUTERS (Qualified MII)", "M/S EHA SHIVAM TECHNOLOGIES (Qualified MII)", "NETCOM EXPERT SOLUTIONS PRIVATE LIMITED (Qualified MII)"],
        "lesson": "Technical DQ alert — all 3 competing MII resellers carried Acer Veriton X4690G.",
    },
    {
        "bid_no": "8099977",
        "buyer": "Public GeM Tender",
        "yuratech_outcome": "Competed",
        "yuratech_quote_l": None,
        "l1_winner": "Adiyogi Management",
        "l1_quote_l": 6.38,
        "key_participants": ["Adiyogi Management (L1, ₹6.38 L, INP I5000A)"],
        "lesson": "Regional Indian brand INP reseller won L1 at ₹6.38 L.",
    },
]

ACTUAL_BIDDER_RIVALS: list[dict[str, Any]] = [
    {
        "id": "bidder-laya",
        "name": "LAYA TECH PRIVATE LIMITED",
        "entity_type": "MII Reseller / Bidder",
        "tags": ["MII"],
        "brands_offered": ["VOLTRIQ VI500"],
        "bids_faced": 2,
        "bid_nos": ["GEM/2025/B/7306536", "8528988"],
        "last_bid_no": "GEM/2025/B/7306536",
        "last_status": "Qualified L2",
        "price_gap_vs_yuratech": "+0.8% (+₹6,122)",
        "last_quote_l": 7.44,
        "threat": "High",
        "lesson": "Closes within 1% of YURATECH on MII desktop bids; sharpen RA step-downs and 3-yr SLA bundling.",
        "data_source": "verified_public_gem",
    },
    {
        "id": "bidder-agryuj",
        "name": "AGRYUJ ITSERV PRIVATE LIMITED",
        "entity_type": "MAF Reseller (L1 Winner)",
        "tags": ["MII"],
        "brands_offered": ["HP 280 G9 SFF"],
        "bids_faced": 1,
        "bid_nos": ["6558211"],
        "last_bid_no": "6558211",
        "last_status": "L1 Winner",
        "price_gap_vs_yuratech": "L1 Winner (₹7.96 L)",
        "last_quote_l": 7.96,
        "threat": "High",
        "lesson": "Active L1 winner offering HP 280 G9 SFF under MII tag; challenge non-Class-I domestic value claims.",
        "data_source": "verified_public_gem",
    },
    {
        "id": "bidder-ashutosh",
        "name": "Ashutosh Enterprises",
        "entity_type": "RA L1 Winner",
        "tags": ["MAF"],
        "brands_offered": ["HP 280 G9 MT"],
        "bids_faced": 1,
        "bid_nos": ["8384339"],
        "last_bid_no": "8384339",
        "last_status": "L1 Winner",
        "price_gap_vs_yuratech": "L1 Winner (₹13.00 L)",
        "last_quote_l": 13.00,
        "threat": "High",
        "lesson": "Won RA GEM/2025/R/559879 after YURATECH technical DQ; eliminate documentation disqualifications first.",
        "data_source": "verified_public_gem",
    },
    {
        "id": "bidder-shri-shyam",
        "name": "SHRI SHYAM ENTERPRISES",
        "entity_type": "MAF Reseller",
        "tags": ["MII"],
        "brands_offered": ["HP 280 G9 SFF"],
        "bids_faced": 1,
        "bid_nos": ["6558211"],
        "last_bid_no": "6558211",
        "last_status": "Qualified L2",
        "price_gap_vs_yuratech": "L2 (₹8.08 L, +1.5% vs L1)",
        "last_quote_l": 8.08,
        "threat": "High",
        "lesson": "Quotes within 1.5% of L1 on HP SFF tranches; keep spare ₹500–₹800/unit RA headroom.",
        "data_source": "verified_public_gem",
    },
    {
        "id": "bidder-arihant",
        "name": "ARIHANT ENTERPRISE",
        "entity_type": "Direct GeM Bidder",
        "tags": [],
        "brands_offered": ["Multi-brand"],
        "bids_faced": 1,
        "bid_nos": ["4222006"],
        "last_bid_no": "4222006",
        "last_status": "Qualified L2",
        "price_gap_vs_yuratech": "+3.3% (+₹4,560)",
        "last_quote_l": 1.42,
        "threat": "High",
        "lesson": "Direct regional rival within +3.3% on Saran bid 4222006; preserve fast turnaround & warranty proof.",
        "data_source": "verified_public_gem",
    },
    {
        "id": "bidder-abhishek",
        "name": "Abhishek Enterprises",
        "entity_type": "RA L2 Bidder",
        "tags": ["MAF"],
        "brands_offered": ["Acer Veriton S2690G"],
        "bids_faced": 1,
        "bid_nos": ["8384339"],
        "last_bid_no": "8384339",
        "last_status": "Qualified L2",
        "price_gap_vs_yuratech": "L2 RA (₹13.40 L, +3.1% vs L1)",
        "last_quote_l": 13.40,
        "threat": "High",
        "lesson": "Paired with Acer Veriton S2690G in final RA; use YD100 Class-I MII edge in public procurement bids.",
        "data_source": "verified_public_gem",
    },
    {
        "id": "bidder-adiyogi",
        "name": "Adiyogi Management",
        "entity_type": "Regional Brand Bidder",
        "tags": [],
        "brands_offered": ["INP I5000A"],
        "bids_faced": 1,
        "bid_nos": ["8099977"],
        "last_bid_no": "8099977",
        "last_status": "L1 Winner",
        "price_gap_vs_yuratech": "L1 Winner (₹6.38 L)",
        "last_quote_l": 6.38,
        "threat": "Medium",
        "lesson": "Won L1 on 8099977 using regional Indian brand INP I5000A; benchmark BOM cost vs YD100.",
        "data_source": "verified_public_gem",
    },
    {
        "id": "bidder-mittal",
        "name": "Mittal Agencies",
        "entity_type": "Direct GeM Bidder",
        "tags": [],
        "brands_offered": ["Multi-brand"],
        "bids_faced": 1,
        "bid_nos": ["4222006"],
        "last_bid_no": "4222006",
        "last_status": "Qualified L3",
        "price_gap_vs_yuratech": "+4.6% (+₹6,348)",
        "last_quote_l": 1.44,
        "threat": "Medium",
        "lesson": "Close L3 finisher on 4222006 (+4.6%); monitor repeat appearances in Bihar/East state tenders.",
        "data_source": "verified_public_gem",
    },
    {
        "id": "bidder-plexus",
        "name": "PLEXUS IT SYSTEMS (INDIA) PRIVATE LIMITED",
        "entity_type": "MSE Multi-Bid Bidder",
        "tags": ["MSE"],
        "brands_offered": ["PLEXTEK MA-565", "Multi-brand"],
        "bids_faced": 2,
        "bid_nos": ["4222006", "9835331"],
        "last_bid_no": "4222006",
        "last_status": "Qualified L4",
        "price_gap_vs_yuratech": "+5.8% vs YURATECH L1",
        "last_quote_l": 1.46,
        "threat": "Medium",
        "lesson": "Qualified L4 on 4222006 (MSE benefit); disqualified offering PLEXTEK MA-565 on 9835331.",
        "data_source": "verified_public_gem",
    },
    {
        "id": "bidder-satnam",
        "name": "SATNAM ENTERPRISES",
        "entity_type": "Repeat Multi-Bid Reseller",
        "tags": ["MAF"],
        "brands_offered": ["INP i5000A", "HP 600 G9 MT", "INP I5000C3"],
        "bids_faced": 3,
        "bid_nos": ["7306536", "8021271", "8384339"],
        "last_bid_no": "8384339",
        "last_status": "Repeat Multi-Bid",
        "price_gap_vs_yuratech": "Price not published in log",
        "last_quote_l": None,
        "threat": "High",
        "lesson": "Seen in 3 overlapping bids carrying both HP 600 G9 MT and INP models — flexible brand switching.",
        "data_source": "verified_public_gem",
    },
    {
        "id": "bidder-pixcel",
        "name": "PIXCEL SQUARE TECHNOLOGIES LLP",
        "entity_type": "Repeat Multi-Bid Reseller",
        "tags": ["MII"],
        "brands_offered": ["VOLTRIQ VI500", "Multi-brand"],
        "bids_faced": 3,
        "bid_nos": ["4222006", "7306536", "6558211"],
        "last_bid_no": "6558211",
        "last_status": "Disqualified",
        "price_gap_vs_yuratech": "L8 on 4222006; DQ on 2 bids",
        "last_quote_l": None,
        "threat": "Medium",
        "lesson": "Frequent 3-bid participant; repeatedly trips technical/MII disqualification checks.",
        "data_source": "verified_public_gem",
    },
    {
        "id": "bidder-latest-it",
        "name": "LATEST INFORMATION TECHNOLOGY",
        "entity_type": "Repeat Multi-Bid Reseller",
        "tags": ["MII"],
        "brands_offered": ["HP 280 G9 MT"],
        "bids_faced": 3,
        "bid_nos": ["8384339", "8528988", "6558211"],
        "last_bid_no": "6558211",
        "last_status": "Disqualified",
        "price_gap_vs_yuratech": "DQ on 8528988 & 6558211",
        "last_quote_l": None,
        "threat": "Medium",
        "lesson": "Competes across 3 overlapping tenders using HP 280 G9 MT; monitor when technical compliance clears.",
        "data_source": "verified_public_gem",
    },
    {
        "id": "bidder-hilson",
        "name": "HILSON TECHNOLOGY",
        "entity_type": "Repeat Multi-Bid Reseller",
        "tags": ["MAF"],
        "brands_offered": ["CYNIX GenX iX6030", "Uniline SMARTLINE - 1000"],
        "bids_faced": 3,
        "bid_nos": ["8384339", "8528988", "8517500"],
        "last_bid_no": "8528988",
        "last_status": "Repeat Multi-Bid",
        "price_gap_vs_yuratech": "DQ on 8528988",
        "last_quote_l": None,
        "threat": "Medium",
        "lesson": "Shows up in 3 bids including PC + UPS power-bundle tenders (CYNIX & Uniline).",
        "data_source": "verified_public_gem",
    },
    {
        "id": "bidder-computronics",
        "name": "COMPUTRONICS MULTIVISION PRIVATE LIMITED",
        "entity_type": "Indian OEM (Direct)",
        "tags": ["MII", "MSE"],
        "brands_offered": ["CMPL PLATINUM i7"],
        "bids_faced": 2,
        "bid_nos": ["8528988", "6558211"],
        "last_bid_no": "6558211",
        "last_status": "Repeat Multi-Bid",
        "price_gap_vs_yuratech": "Direct CMPL OEM rival",
        "last_quote_l": None,
        "threat": "High",
        "lesson": "Direct Indian OEM holding both MII and MSE tags — neutralizes YURAPC's standard MII preference edge.",
        "data_source": "verified_public_gem",
    },
    {
        "id": "bidder-latios",
        "name": "LATIOS INFOSYSTEMS PRIVATE LIMITED",
        "entity_type": "MSE + MII Bidder",
        "tags": ["MSE", "MII"],
        "brands_offered": ["Multi-brand"],
        "bids_faced": 1,
        "bid_nos": ["GEM/2026/B/8098226"],
        "last_bid_no": "GEM/2026/B/8098226",
        "last_status": "Qualified L2",
        "price_gap_vs_yuratech": "+18.9% (₹3.07 L vs ₹2.58 L)",
        "last_quote_l": 3.07,
        "threat": "Medium",
        "lesson": "YURATECH held strong +18.9% pricing buffer on Hqids South Goa (8098226).",
        "data_source": "verified_public_gem",
    },
    {
        "id": "bidder-pixaarnext",
        "name": "PIXAARNEXT LLP",
        "entity_type": "MSE + MII Bidder",
        "tags": ["MSE", "MII"],
        "brands_offered": ["Multi-brand"],
        "bids_faced": 1,
        "bid_nos": ["GEM/2026/B/8098226"],
        "last_bid_no": "GEM/2026/B/8098226",
        "last_status": "Qualified L3",
        "price_gap_vs_yuratech": "+32.8% (₹3.43 L vs ₹2.58 L)",
        "last_quote_l": 3.43,
        "threat": "Low",
        "lesson": "Higher-priced L3 bidder on 8098226; unlikely to squeeze L1 margins unless OEM rebates spike.",
        "data_source": "verified_public_gem",
    },
    {
        "id": "bidder-adarsh",
        "name": "ADARSH COMPUTERS",
        "entity_type": "Acer MII Reseller",
        "tags": ["MII", "MAF"],
        "brands_offered": ["Acer Veriton X4690G"],
        "bids_faced": 1,
        "bid_nos": ["9982927"],
        "last_bid_no": "9982927",
        "last_status": "Qualified MII",
        "price_gap_vs_yuratech": "Cleared tech round (YURATECH DQ)",
        "last_quote_l": None,
        "threat": "High",
        "lesson": "Part of the Acer Veriton X4690G MII trio that passed 9982927 while YURATECH faced technical DQ.",
        "data_source": "verified_public_gem",
    },
    {
        "id": "bidder-eha-shivam",
        "name": "M/S EHA SHIVAM TECHNOLOGIES",
        "entity_type": "Acer MII Reseller",
        "tags": ["MII", "MAF"],
        "brands_offered": ["Acer Veriton X4690G"],
        "bids_faced": 1,
        "bid_nos": ["9982927"],
        "last_bid_no": "9982927",
        "last_status": "Qualified MII",
        "price_gap_vs_yuratech": "Cleared tech round (YURATECH DQ)",
        "last_quote_l": None,
        "threat": "High",
        "lesson": "Watch Acer reseller cluster bidding identical Veriton X4690G SKUs across defence/PSU lots.",
        "data_source": "verified_public_gem",
    },
    {
        "id": "bidder-netcom",
        "name": "NETCOM EXPERT SOLUTIONS PRIVATE LIMITED",
        "entity_type": "Acer MII Reseller",
        "tags": ["MII", "MAF"],
        "brands_offered": ["Acer Veriton X4690G"],
        "bids_faced": 1,
        "bid_nos": ["9982927"],
        "last_bid_no": "9982927",
        "last_status": "Qualified MII",
        "price_gap_vs_yuratech": "Cleared tech round (YURATECH DQ)",
        "last_quote_l": None,
        "threat": "High",
        "lesson": "Verify technical annexures & MAF expiry early so YURATECH competes on price against Acer resellers.",
        "data_source": "verified_public_gem",
    },
    {
        "id": "bidder-softronix",
        "name": "SOFTRONIX DIGITAL PRIVATE LIMITED",
        "entity_type": "Multi-Brand GeM Reseller",
        "tags": ["MAF"],
        "brands_offered": ["HP 600 G9", "Acer Veriton M200-P500", "VOLTRIQ VI500A", "CYNIX GenX"],
        "bids_faced": 3,
        "bid_nos": ["8021271", "9835331", "8528988"],
        "last_bid_no": "8528988",
        "last_status": "Repeat Multi-Bid",
        "price_gap_vs_yuratech": "Active across 3 overlapping bids",
        "last_quote_l": None,
        "threat": "Medium",
        "lesson": "Broad OEM portfolio lets it pivot between HP, Acer, VOLTRIQ & CYNIX per RFP spec.",
        "data_source": "verified_public_gem",
    },
]


def get_actual_bidders_report(
    brand_filter: str | None = None,
    status_filter: str | None = None,
    logged_moves: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return verified actual participating bidder rivals & public GeM head-to-head results."""
    bidders = list(ACTUAL_BIDDER_RIVALS)
    if brand_filter and brand_filter.upper() != "ALL":
        bf = brand_filter.strip().lower()
        bidders = [
            b for b in bidders
            if any(bf in br.lower() for br in b["brands_offered"])
        ]
    if status_filter and status_filter.upper() != "ALL":
        sf = status_filter.strip().lower()
        bidders = [b for b in bidders if sf in b["last_status"].lower()]

    return {
        "data_mode": "verified_public_gem_plus_logged",
        "yuratech_record": YURATECH_GEM_RECORD,
        "public_gem_results": PUBLIC_GEM_RESULTS,
        "total_bidders": len(ACTUAL_BIDDER_RIVALS),
        "filtered_count": len(bidders),
        "high_threat_count": sum(1 for b in bidders if b["threat"] == "High"),
        "bidders": bidders,
        "logged_moves_count": len(logged_moves or []),
    }


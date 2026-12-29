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

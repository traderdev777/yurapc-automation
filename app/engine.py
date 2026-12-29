"""Core AI matching, priority scoring, L1 pricing, and certificate ROI engine."""

from __future__ import annotations

import math
from typing import Iterable

from app.models import (
    Certificate,
    CertRecommendation,
    CompanyProfile,
    EvaluationResult,
    PriorityWeights,
    Tender,
)


def compute_semantic_overlap(company_keywords: Iterable[str], tender_tokens: Iterable[str]) -> int:
    """Compute cosine similarity (0-100) between OEM DNA tokens and tender spec tokens."""
    a = {k.strip().lower() for k in company_keywords if k.strip()}
    b = {t.strip().lower() for t in tender_tokens if t.strip()}
    if not a or not b:
        return 0
    intersection = len(a & b)
    score = intersection / math.sqrt(len(a) * len(b))
    # Scale comfortably into 0-100 for UI readability (since company vocab is broader than a single tender)
    return int(max(0, min(100, round((intersection / len(b)) * 75 + score * 45))))


def evaluate_tender(
    tender: Tender,
    company: CompanyProfile,
    weights: PriorityWeights | None = None,
    simulated_certs: Iterable[str] = (),
) -> EvaluationResult:
    """Evaluate a single tender against an OEM profile and optional simulated certificates."""
    w = weights or PriorityWeights()
    held = set(company.held_certs) | set(simulated_certs)

    missing_required = [cid for cid in tender.required_certs if cid not in held]
    missing_preferred = [cid for cid in tender.preferred_certs if cid not in held]

    req_ratio = (len(tender.required_certs) - len(missing_required)) / max(1, len(tender.required_certs))
    pref_ratio = (len(tender.preferred_certs) - len(missing_preferred)) / max(1, len(tender.preferred_certs))
    cert_readiness = round(req_ratio * 76 + pref_ratio * 24)

    # Business DNA fit
    cat_match = 100 if tender.category in company.products else 28
    turnover_ratio = company.annual_turnover_cr / max(1.0, tender.min_turnover_cr)
    turnover_fit = 100 if turnover_ratio >= 1.5 else (84 if turnover_ratio >= 1.0 else max(25, round(turnover_ratio * 78)))
    cap_ratio = company.plant_capacity_units / max(1, tender.qty * 2)
    cap_fit = 100 if cap_ratio >= 1.0 else max(35, round(cap_ratio * 88))
    region_fit = 100 if ("Pan-India" in company.target_regions or tender.region == "Pan-India" or tender.region in company.target_regions) else 62
    mii_diff = company.local_content_pct - tender.min_local_content_pct
    mii_fit = 100 if mii_diff >= 10 else (85 if mii_diff >= 0 else max(30, round(75 + mii_diff * 2)))
    semantic_overlap = compute_semantic_overlap(company.keywords, tender.spec_tokens)

    business_fit = round(
        cat_match * 0.30
        + turnover_fit * 0.20
        + cap_fit * 0.14
        + region_fit * 0.10
        + mii_fit * 0.14
        + semantic_overlap * 0.12
    )

    blockers: list[str] = []
    if missing_required:
        blockers.append(f"{len(missing_required)} mandatory certificate(s) missing")
    if company.annual_turnover_cr < tender.min_turnover_cr:
        blockers.append(f"Turnover below Rs {tender.min_turnover_cr} Cr threshold")
    if tender.category not in company.products:
        blockers.append(f"Product line '{tender.category}' outside current OEM profile")
    if company.local_content_pct < tender.min_local_content_pct:
        blockers.append(f"Local content below {tender.min_local_content_pct}%")

    if missing_required or company.annual_turnover_cr < tender.min_turnover_cr:
        eligibility = "Blocked"
    elif blockers or tender.days_left <= 4:
        eligibility = "Conditional"
    else:
        eligibility = "Eligible"

    # Commercial & Margin fit
    mid_l1 = (tender.l1_low + tender.l1_high) / 2
    freight = 1450 if tender.region == "East" else 950
    landed_cost = tender.unit_cost_est + freight + tender.unit_cost_est * 0.035
    margin_pct_at_mid = ((mid_l1 - landed_cost) / mid_l1) * 100
    margin_score = int(max(8, min(100, round(50 + (margin_pct_at_mid - company.margin_floor_pct) * 5.2))))

    strategic_score = int(min(100, round(tender.strategic_base + (4 if tender.value_cr >= 15 else 0))))

    if tender.days_left <= 4:
        urgency_score = 96
    elif tender.days_left <= 10:
        urgency_score = 88
    elif tender.days_left <= 18:
        urgency_score = 76
    elif tender.days_left <= 26:
        urgency_score = 62
    else:
        urgency_score = 48

    comp_penalty = (tender.competition_count - 2) * 5.5
    rating_bonus = (company.gem_rating - 4.0) * 12.0
    mii_bonus = 9.0 if company.local_content_pct >= 50 else 0.0
    service_bonus = min(8.0, company.service_centers / 7.0)

    raw_win = (
        business_fit * 0.32
        + cert_readiness * 0.34
        + margin_score * 0.14
        + rating_bonus
        + mii_bonus
        + service_bonus
        - comp_penalty
    )
    if missing_required:
        raw_win *= 0.42
    if company.annual_turnover_cr < tender.min_turnover_cr:
        raw_win *= 0.48
    win_prob = int(max(6, min(93, round(raw_win))))

    w_sum = max(1.0, w.business_fit + w.win_prob + w.margin + w.strategic + w.urgency + w.cert_readiness)
    priority_score = round(
        (
            business_fit * w.business_fit
            + win_prob * w.win_prob
            + margin_score * w.margin
            + strategic_score * w.strategic
            + urgency_score * w.urgency
            + cert_readiness * w.cert_readiness
        )
        / w_sum
    )

    if priority_score >= 76 and eligibility != "Blocked":
        tier = "P1"
    elif priority_score >= 62 and eligibility != "Blocked":
        tier = "P2"
    elif priority_score >= 46 or eligibility == "Blocked":
        tier = "P3"
    else:
        tier = "P4"

    expected_value_cr = round(tender.value_cr * (win_prob / 100.0), 2)
    effective_emd = 0.0 if (company.msme_status != "Non-MSME" and tender.msme_emd_exempt) else tender.emd_lakhs
    recommended_unit_price = round((tender.l1_low * 0.45 + tender.l1_high * 0.55) / 100.0) * 100.0

    return EvaluationResult(
        tender_id=tender.id,
        bid_no=tender.bid_no,
        title=tender.title,
        buyer=tender.buyer,
        portal=tender.portal,
        category=tender.category,
        value_cr=tender.value_cr,
        days_left=tender.days_left,
        eligibility=eligibility,
        blockers=blockers,
        missing_required_certs=missing_required,
        missing_preferred_certs=missing_preferred,
        business_fit_score=business_fit,
        semantic_overlap_score=semantic_overlap,
        cert_readiness_score=cert_readiness,
        margin_score=margin_score,
        margin_pct_at_mid=round(margin_pct_at_mid, 1),
        strategic_score=strategic_score,
        urgency_score=urgency_score,
        win_probability=win_prob,
        priority_score=priority_score,
        priority_tier=tier,
        expected_value_cr=expected_value_cr,
        effective_emd_lakhs=effective_emd,
        recommended_unit_price=recommended_unit_price,
    )


def rank_tenders(
    tenders: list[Tender],
    company: CompanyProfile,
    weights: PriorityWeights | None = None,
    simulated_certs: Iterable[str] = (),
) -> list[EvaluationResult]:
    results = [evaluate_tender(t, company, weights, simulated_certs) for t in tenders]
    return sorted(results, key=lambda r: (r.priority_score, r.expected_value_cr), reverse=True)


def recommend_certificates(
    certificates: list[Certificate],
    tenders: list[Tender],
    company: CompanyProfile,
) -> list[CertRecommendation]:
    """Rank missing certifications by tender unlock value and estimated ROI multiple."""
    held = set(company.held_certs)
    recs: list[CertRecommendation] = []
    for cert in certificates:
        is_held = cert.id in held
        required_by = [t for t in tenders if cert.id in t.required_certs]
        preferred_by = [t for t in tenders if cert.id in t.preferred_certs]
        gated = [t.id for t in required_by if not is_held]

        unlocked_value = sum(t.value_cr for t in required_by) if not is_held else 0.0
        est_ev = (
            unlocked_value * 0.28 + len(preferred_by) * 0.65
            if required_by
            else sum(t.value_cr * 0.055 for t in preferred_by)
        )
        roi_multiple = round((est_ev * 100.0) / max(0.5, cert.cost_lakhs), 1)

        if is_held:
            band = "Maintained"
        elif gated and roi_multiple >= 12.0:
            band = "Critical Blocker"
        elif gated or roi_multiple >= 10.0:
            band = "High ROI"
        else:
            band = "Differentiator"

        recs.append(
            CertRecommendation(
                cert_id=cert.id,
                code=cert.code,
                name=cert.name,
                issuer=cert.issuer,
                category=cert.category,
                is_held=is_held,
                cost_lakhs=cert.cost_lakhs,
                timeline_weeks=cert.timeline_weeks,
                gated_tender_ids=gated,
                required_by_count=len(required_by),
                preferred_by_count=len(preferred_by),
                unlocked_value_cr=round(unlocked_value, 1),
                est_incremental_ev_cr=round(est_ev, 1),
                roi_multiple=roi_multiple,
                priority_band=band,
            )
        )
    return sorted(recs, key=lambda r: (r.is_held, -r.roi_multiple))

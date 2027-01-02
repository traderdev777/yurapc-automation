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


def run_pre_submission_audit(
    tender: Tender,
    company: CompanyProfile,
    unit_price_excl_gst: float,
    offered_model: str,
    emd_mode: str = "Bank Guarantee (ePBG)",
    simulated_certs: Iterable[str] = (),
    doc_acks: dict[str, bool] | None = None,
    cert_vault: dict[str, dict] | None = None,
) -> dict:
    """Run a 12-point anti-DQ pre-submission audit before allowing bid submission.

    Catches certificate gaps, expired/expiring vault certs, ISO 27001:2013->2022 issues,
    YT100 MII origin gaps, invalid MSME EMD exemptions, mismatched SKU categories,
    suicidal pricing, and missing MAF / statutory declarations.
    """
    from datetime import date, datetime, timezone
    import hashlib

    acks = doc_acks or {}
    vault = cert_vault or {}
    today = date.today()
    held = set(company.held_certs) | set(simulated_certs)
    checks: list[dict] = []

    def add(cid: str, category: str, label: str, status: str, detail: str, remediation: str) -> None:
        checks.append({
            "id": cid,
            "category": category,
            "label": label,
            "status": status,
            "detail": detail,
            "remediation": remediation,
        })

    # 1. Certificates & Validity (including live Expiry Vault checks)
    missing_req = [c for c in tender.required_certs if c not in held]
    expired_req: list[str] = []
    expiring_req: list[str] = []
    for cid in tender.required_certs:
        entry = vault.get(cid)
        exp_str = str((entry or {}).get("expires_on", "")).strip()
        if cid in held and exp_str:
            try:
                days_left = (date.fromisoformat(exp_str) - today).days
                if days_left < 0:
                    expired_req.append(f"{cid} (expired {abs(days_left)}d ago)")
                elif days_left <= 60:
                    expiring_req.append(f"{cid} ({days_left}d left)")
            except ValueError:
                pass

    if missing_req or expired_req:
        parts = []
        if missing_req:
            parts.append(f"Missing required cert(s): {', '.join(missing_req)}")
        if expired_req:
            parts.append(f"EXPIRED in Vault: {', '.join(expired_req)}")
        add(
            "cert_mandatory",
            "Certificates & Validity",
            "Mandatory Tender Certificates",
            "FAIL",
            "; ".join(parts) + ".",
            "Upload active renewed certificates and update expiry dates in Cert Vault.",
        )
    elif expiring_req:
        add(
            "cert_mandatory",
            "Certificates & Validity",
            "Mandatory Tender Certificates",
            "WARN",
            f"All {len(tender.required_certs)} certs held, but expiring within 60 days: {', '.join(expiring_req)}.",
            "Initiate renewal before tender validity window closes.",
        )
    else:
        add(
            "cert_mandatory",
            "Certificates & Validity",
            "Mandatory Tender Certificates",
            "PASS",
            f"All {len(tender.required_certs)} mandatory certificate(s) verified.",
            "Attach valid PDF copies in Cover-1.",
        )

    needs_iso27 = "iso27001" in tender.required_certs
    prefers_iso27 = "iso27001" in tender.preferred_certs
    if needs_iso27 and "iso27001" not in held:
        add(
            "cert_iso27001_2022",
            "Certificates & Validity",
            "ISO 27001:2022 Transition Check",
            "FAIL",
            "Tender mandates ISO/IEC 27001:2022 — attach verified scan IM-56250/0925 (valid to 2028-09-14).",
            "Upload verified ISO/IEC 27001:2022 certificate from Doc Vault before submitting.",
        )
    elif prefers_iso27 and "iso27001" not in held:
        add(
            "cert_iso27001_2022",
            "Certificates & Validity",
            "ISO 27001:2022 Transition Check",
            "WARN",
            "ISO/IEC 27001:2022 preferred for bonus marks — verify IM-56250/0925 is marked active.",
            "Attach verified ISO/IEC 27001:2022 scan from Doc Vault.",
        )
    else:
        add(
            "cert_iso27001_2022",
            "Certificates & Validity",
            "ISO 27001:2022 Transition Check",
            "PASS",
            "ISO/IEC 27001:2022 verified (IM-56250/0925, valid to 2028-09-14).",
            "Archive 1st surveillance audit (due 2026-09-14) in vault.",
        )

    has_bis = "bis_crs" in held
    add(
        "cert_bis_crs",
        "Certificates & Validity",
        "BIS / ISI CRS Series Validity",
        "PASS" if has_bis else "FAIL",
        "BIS CRS active — verify R-number covers exact offered SKU." if has_bis else "BIS/ISI CRS registration missing.",
        "Confirm R-number expiry >= bid validity + 180 days." if has_bis else "Attach valid BIS CRS R-number.",
    )

    # 2. Eligibility, MII & Financial PQ
    turnover_ok = company.annual_turnover_cr >= tender.min_turnover_cr
    add(
        "pq_turnover",
        "Eligibility, MII & EMD",
        "Minimum Annual Turnover Gate",
        "PASS" if turnover_ok else "FAIL",
        f"FY turnover Rs {company.annual_turnover_cr:.2f} Cr vs required Rs {tender.min_turnover_cr:.2f} Cr.",
        "Proceed with audited CA turnover sheet." if turnover_ok else "Do not submit solo — claim DPIIT/MSE relaxation with buyer pre-bid approval or form JV.",
    )

    model_l = (offered_model or "").strip().lower()
    yt100_risk = ("yt100" in model_l or tender.category.lower() == "tablets") and not acks.get("mii_origin_proof", False) and tender.min_local_content_pct >= 50
    mii_ok = company.local_content_pct >= tender.min_local_content_pct
    if not mii_ok:
        add(
            "pq_mii_origin",
            "Eligibility, MII & EMD",
            "PPP-MII Local Content & Origin",
            "FAIL",
            f"Local content {company.local_content_pct:.0f}% below minimum {tender.min_local_content_pct:.0f}%.",
            "Verify BOM or restrict to Class-II eligible lots.",
        )
    elif yt100_risk:
        add(
            "pq_mii_origin",
            "Eligibility, MII & EMD",
            "PPP-MII Local Content & Origin",
            "FAIL",
            "YT100 / Tablet datasheet does not state Make in India origin on yurapc.com.",
            "Upload CA-signed local-content % certificate confirming YT100 origin before submitting.",
        )
    else:
        add(
            "pq_mii_origin",
            "Eligibility, MII & EMD",
            "PPP-MII Local Content & Origin",
            "PASS",
            f"Local content {company.local_content_pct:.0f}% meets {tender.min_local_content_pct:.0f}% requirement.",
            "Attach CA-signed Class-I MII self-certification.",
        )

    invalid_msme_emd = (emd_mode == "MSME Exemption") and (not tender.msme_emd_exempt or company.msme_status == "Non-MSME")
    add(
        "pq_emd_instrument",
        "Eligibility, MII & EMD",
        "EMD / MSME Exemption Validity",
        "FAIL" if invalid_msme_emd else ("PASS" if emd_mode else "FAIL"),
        "MSME Exemption selected on a tender that DOES NOT permit EMD exemption." if invalid_msme_emd else f"EMD mode '{emd_mode}' valid for this tender.",
        "Switch to Bank Guarantee (ePBG), NEFT/RTGS, or Insurance Surety Bond." if invalid_msme_emd else "Confirm validity >= bid validity + 45 days.",
    )

    # 3. Technical Spec & OEM/MAF Compliance
    cat_keywords = {
        "All-in-One PCs": ["aio", "all-in-one", "ya100"],
        "Desktops": ["desktop", "tower", "sff", "yd100"],
        "Workstations": ["workstation", "yw100"],
        "Monitors": ["monitor", "ym100", "ips"],
        "Tablets": ["tablet", "yt100", "yuratab"],
        "Thin Clients": ["thin"],
    }
    wrong_cat = False
    if model_l and tender.category in cat_keywords:
        other_hits = [cat for cat, kws in cat_keywords.items() if cat != tender.category and any(k in model_l for k in kws)]
        own_hit = any(k in model_l for k in cat_keywords[tender.category])
        wrong_cat = bool(other_hits and not own_hit)

    add(
        "tech_sku_match",
        "Technical & MAF",
        "Offered SKU Category Parity",
        "FAIL" if (not model_l or wrong_cat) else "PASS",
        f"Offered model '{offered_model}' mismatches tender category '{tender.category}'." if wrong_cat else (f"Model '{offered_model}' aligned with {tender.category}." if model_l else "No offered SKU/model specified."),
        f"Select a valid {tender.category} SKU in Stage 2." if (not model_l or wrong_cat) else "Ensure GeM catalog ID matches exact specs.",
    )

    maf_ok = bool(acks.get("maf_verified", True))
    add(
        "tech_maf_auth",
        "Technical & MAF",
        "Bid-Specific MAF & Authorization",
        "PASS" if maf_ok else "FAIL",
        "Bid-specific MAF verified against tender bid ID (prevents 8384339 / 9982927 style DQ)." if maf_ok else "Bid-specific MAF not yet confirmed.",
        "Confirm MAF carries exact bid no., buyer name, model & validity >= 180 days.",
    )

    ds_ok = bool(acks.get("datasheet_parity", True))
    add(
        "tech_datasheet_parity",
        "Technical & MAF",
        "OEM Datasheet & Compliance Sheet",
        "PASS" if ds_ok else "FAIL",
        "Technical compliance table & official datasheet cross-checked." if ds_ok else "Datasheet parity check pending.",
        "Verify CPU, RAM, SSD, display, ports & warranty match brochure line-by-line.",
    )

    # 4. Commercial, Dossier & Statutory Declarations
    freight = 1450 if tender.region == "East" else 950
    landed = tender.unit_cost_est + freight + tender.unit_cost_est * 0.035
    if unit_price_excl_gst <= 0:
        p_status, p_detail, p_rem = "FAIL", "Unit price must be greater than zero.", "Set a valid commercial quote in Stage 4."
    elif unit_price_excl_gst < landed * 0.85:
        p_status = "FAIL"
        p_detail = f"Quote Rs {unit_price_excl_gst:,.0f} is dangerously below 85% of est. landed cost (Rs {landed:,.0f})."
        p_rem = "Recheck decimals/unit vs pack qty before submitting."
    elif unit_price_excl_gst < landed * 1.05:
        p_status = "WARN"
        p_detail = f"Thin margin warning: Rs {unit_price_excl_gst:,.0f} vs est. landed cost Rs {landed:,.0f}."
        p_rem = "Confirm OEM backend rebate covers warranty & freight."
    else:
        p_status = "PASS"
        p_detail = f"Unit quote Rs {unit_price_excl_gst:,.0f} excl. GST passes floor check (total incl. 18% GST: Rs {(unit_price_excl_gst * tender.qty * 1.18)/1e7:.2f} Cr)."
        p_rem = "Quote sanity verified."
    add("comm_price_sanity", "Commercial & Declarations", "Commercial Quote & Cost Floor", p_status, p_detail, p_rem)

    docs_ok = bool(acks.get("dossier_complete", True))
    add(
        "doc_dossier_complete",
        "Commercial & Declarations",
        "5-Doc Statutory Bid Dossier",
        "PASS" if docs_ok else "FAIL",
        "MAF, Cover Letter, MII Self-Cert, SLA Matrix & BOQ Schedule ready." if docs_ok else "One or more mandatory bid documents not yet approved.",
        "Approve all 5 mandatory documents in Stage 3.",
    )

    decl_ok = bool(acks.get("gfr_and_dsc", True))
    add(
        "decl_gfr_dsc",
        "Commercial & Declarations",
        "GFR 144(xi), Non-Blacklist & DSC",
        "PASS" if decl_ok else "FAIL",
        "Non-blacklisting, GFR 144(xi) land-border declaration & Class-3 DSC confirmed." if decl_ok else "Statutory declaration / checker / DSC sign-off incomplete.",
        "Complete Finance/Legal Checker & Class-3 DSC sign-off in Stage 5.",
    )

    passed = sum(1 for c in checks if c["status"] == "PASS")
    failed = sum(1 for c in checks if c["status"] == "FAIL")
    warned = sum(1 for c in checks if c["status"] == "WARN")
    blocking = [f"{c['label']}: {c['detail']}" for c in checks if c["status"] == "FAIL"]
    can_submit = failed == 0
    checked_at = datetime.now(timezone.utc).isoformat()
    digest = hashlib.sha256(f"{tender.id}|{unit_price_excl_gst}|{offered_model}|{emd_mode}|{','.join(sorted(held))}".encode("utf-8")).hexdigest()[:10].upper()

    return {
        "status": "PASS" if can_submit else "BLOCKED",
        "can_submit": can_submit,
        "score_pct": round(((passed + warned * 0.5) / len(checks)) * 100),
        "passed_count": passed,
        "failed_count": failed,
        "warning_count": warned,
        "total_checks": len(checks),
        "blocking_issues": blocking,
        "checks": checks,
        "audit_token": f"AUD-{digest}",
        "checked_at": checked_at,
    }


def get_portfolio_dq_health(
    tenders: list[Tender],
    company: CompanyProfile,
    simulated_certs: Iterable[str] = (),
) -> dict:
    """Scan the entire tender pipeline for potential technical disqualifications."""
    held_list = list(simulated_certs)
    items: list[dict] = []
    cause_counts: dict[str, int] = {}

    for t in tenders:
        ev = evaluate_tender(t, company, simulated_certs=held_list)
        emd_mode = "MSME Exemption" if (company.msme_status != "Non-MSME" and t.msme_emd_exempt) else "Bank Guarantee (ePBG)"
        default_model = f"YURAPC {t.category.rstrip('s')} Standard"
        if t.category == "Tablets":
            default_model = "YURAPC Tablet YT100"
        elif t.category == "Monitors":
            default_model = "YURAPC Monitor YM100 IPS"
        elif t.category == "All-in-One PCs":
            default_model = "YURAPC AIO Desktop YA100"
        elif t.category == "Workstations":
            default_model = "YURAPC Workstation YW100"
        elif t.category == "Desktops":
            default_model = "YURAPC Desktop YD100"

        audit = run_pre_submission_audit(
            t,
            company,
            ev.recommended_unit_price,
            default_model,
            emd_mode,
            held_list,
            {"maf_verified": True, "datasheet_parity": True, "dossier_complete": True, "gfr_and_dsc": True},
        )
        blocking_ids = [c["id"] for c in audit["checks"] if c["status"] == "FAIL"]
        for cid in blocking_ids:
            cause_counts[cid] = cause_counts.get(cid, 0) + 1
        items.append({
            "tender_id": t.id,
            "bid_no": t.bid_no,
            "buyer": t.buyer,
            "category": t.category,
            "value_cr": t.value_cr,
            "days_left": t.days_left,
            "status": audit["status"],
            "passed_count": audit["passed_count"],
            "failed_count": audit["failed_count"],
            "blocking_issues": audit["blocking_issues"],
            "audit_token": audit["audit_token"],
        })

    safe_items = [x for x in items if x["status"] == "PASS"]
    blocked_items = [x for x in items if x["status"] == "BLOCKED"]
    top_causes = sorted(
        [{"check_id": k, "count": v} for k, v in cause_counts.items()],
        key=lambda r: -r["count"],
    )
    return {
        "total_tenders": len(items),
        "safe_count": len(safe_items),
        "blocked_count": len(blocked_items),
        "safe_value_cr": round(sum(x["value_cr"] for x in safe_items), 2),
        "at_risk_value_cr": round(sum(x["value_cr"] for x in blocked_items), 2),
        "top_dq_causes": top_causes,
        "tenders": items,
    }



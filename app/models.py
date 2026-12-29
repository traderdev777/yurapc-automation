"""Domain models for TenderOS OEM tender automation backend."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class CompanyProfile:
    name: str
    cin: str
    gstin: str
    hq: str
    plant_capacity_units: int
    annual_turnover_cr: float
    net_worth_cr: float
    local_content_pct: float
    gem_rating: float
    service_centers: int
    msme_status: str  # Micro | Small | Medium | Non-MSME
    margin_floor_pct: float
    target_regions: list[str]
    products: list[str]
    held_certs: list[str]
    keywords: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PriorityWeights:
    business_fit: float = 24.0
    win_prob: float = 22.0
    margin: float = 18.0
    strategic: float = 14.0
    urgency: float = 10.0
    cert_readiness: float = 12.0


@dataclass
class Certificate:
    id: str
    code: str
    name: str
    issuer: str
    category: str
    cost_lakhs: float
    timeline_weeks: int
    validity_years: int
    win_uplift_pct: float
    roadmap: list[str]


@dataclass
class Tender:
    id: str
    bid_no: str
    title: str
    buyer: str
    portal: str
    category: str
    region: str
    qty: int
    value_cr: float
    emd_lakhs: float
    days_left: int
    unit_cost_est: float
    min_turnover_cr: float
    min_local_content_pct: float
    min_capacity_units: int
    msme_emd_exempt: bool
    required_certs: list[str]
    preferred_certs: list[str]
    l1_low: float
    l1_high: float
    strategic_base: float
    competition_count: int
    spec_tokens: list[str]
    competitors: list[str]
    risk_note: str


@dataclass
class EvaluationResult:
    tender_id: str
    bid_no: str
    title: str
    buyer: str
    portal: str
    category: str
    value_cr: float
    days_left: int
    eligibility: str  # Eligible | Conditional | Blocked
    blockers: list[str]
    missing_required_certs: list[str]
    missing_preferred_certs: list[str]
    business_fit_score: int
    semantic_overlap_score: int
    cert_readiness_score: int
    margin_score: int
    margin_pct_at_mid: float
    strategic_score: int
    urgency_score: int
    win_probability: int
    priority_score: int
    priority_tier: str  # P1 | P2 | P3 | P4
    expected_value_cr: float
    effective_emd_lakhs: float
    recommended_unit_price: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CertRecommendation:
    cert_id: str
    code: str
    name: str
    issuer: str
    category: str
    is_held: bool
    cost_lakhs: float
    timeline_weeks: int
    gated_tender_ids: list[str]
    required_by_count: int
    preferred_by_count: int
    unlocked_value_cr: float
    est_incremental_ev_cr: float
    roi_multiple: float
    priority_band: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

"""REST API router for TenderOS (FastAPI when installed, cleanly importable core)."""

from __future__ import annotations

import random
from dataclasses import asdict
from pathlib import Path
from typing import Any

from app.analytics import (
    get_actual_bidders_report,
    get_market_intelligence,
    get_rival_daily_reports,
    get_rival_radar,
    solve_optimal_bid_price,
)
from app.company_profiler import (
    analyze_business_html,
    apply_patch_to_profile,
    profile_website_url,
)
from app.connectors import ingest_all_portals
from app.data import CERTIFICATES, DEFAULT_COMPANY
from app.dossier import generate_bid_dossier
from app.engine import (
    evaluate_tender,
    get_portfolio_dq_health,
    rank_tenders,
    recommend_certificates,
    run_pre_submission_audit,
)
from app.live_sync import load_live_feed, save_live_feed
from app.models import CompanyProfile, PriorityWeights
from app.rfp_parser import parse_rfp_text
from app.storage import TenderStore


class PreSubmissionBlockedError(ValueError):
    """Raised when the zero-DQ pre-submission verification gate blocks submission."""

    def __init__(self, audit: dict[str, Any]) -> None:
        self.audit = audit
        summary = "; ".join(audit["blocking_issues"][:3]) or "Pre-submission check failed"
        super().__init__(f"Pre-submission anti-DQ gate BLOCKED bid: {summary}")


class TenderOSService:
    """Framework-agnostic service layer used by FastAPI routes and unit tests."""

    def __init__(self, db_path: str | Path = "tenderos.db") -> None:
        self.store = TenderStore(db_path)
        if self.store.load_profile() is None:
            self.store.save_profile(DEFAULT_COMPANY)

    def get_profile(self) -> CompanyProfile:
        return self.store.load_profile() or DEFAULT_COMPANY

    def update_profile(self, data: dict[str, Any]) -> CompanyProfile:
        current = self.get_profile().to_dict()
        current.update(data)
        updated = CompanyProfile(**current)
        self.store.save_profile(updated)
        return updated

    def scan_and_rank(
        self,
        weights: dict[str, float] | None = None,
        simulated_certs: list[str] | None = None,
    ) -> dict[str, Any]:
        profile = self.get_profile()
        tenders = ingest_all_portals(profile)
        w = PriorityWeights(**(weights or {}))
        ranked = rank_tenders(tenders, profile, w, simulated_certs or [])
        return {
            "company": profile.name,
            "total_matched": len(ranked),
            "eligible_count": sum(1 for r in ranked if r.eligibility != "Blocked"),
            "pipeline_value_cr": round(sum(r.value_cr for r in ranked), 2),
            "expected_value_cr": round(sum(r.expected_value_cr for r in ranked), 2),
            "tenders": [r.to_dict() for r in ranked],
        }

    def get_cert_recommendations(self) -> list[dict[str, Any]]:
        profile = self.get_profile()
        tenders = ingest_all_portals(profile)
        return [r.to_dict() for r in recommend_certificates(CERTIFICATES, tenders, profile)]

    def parse_and_evaluate_rfp(self, raw_text: str) -> dict[str, Any]:
        profile = self.get_profile()
        parsed = parse_rfp_text(raw_text)
        tender = parsed["tender"]
        ev = evaluate_tender(tender, profile)
        opt = solve_optimal_bid_price(tender, ev)
        return {
            "confidence_pct": parsed["confidence_pct"],
            "detected_cert_ids": parsed["detected_cert_ids"],
            "detected_spec_tokens": parsed["detected_spec_tokens"],
            "tender": asdict(tender),
            "evaluation": ev.to_dict(),
            "optimal_pricing": opt,
        }

    def get_optimal_price(self, tender_id: str) -> dict[str, Any]:
        profile = self.get_profile()
        tender = next((t for t in ingest_all_portals(profile) if t.id == tender_id), None)
        if tender is None:
            raise KeyError(f"Tender not found: {tender_id}")
        ev = evaluate_tender(tender, profile)
        return solve_optimal_bid_price(tender, ev)

    def get_analytics(self) -> dict[str, Any]:
        return get_market_intelligence()

    def get_rivals(self) -> dict[str, Any]:
        tenders = ingest_all_portals(self.get_profile())
        return get_rival_radar(tenders, self.store.list_rival_moves())

    def get_actual_bidders(self, brand: str | None = None, status: str | None = None) -> dict[str, Any]:
        return get_actual_bidders_report(
            brand_filter=brand,
            status_filter=status,
            logged_moves=self.store.list_rival_moves(),
        )

    def get_daily_rival_reports(self, days: int = 7, rival: str | None = None) -> dict[str, Any]:
        tenders = ingest_all_portals(self.get_profile())
        return get_rival_daily_reports(tenders, self.store.list_rival_moves(), days=days, rival_filter=rival)

    def log_rival_move(
        self,
        rival_name: str,
        move_type: str,
        severity: str,
        summary: str,
        tender_bid_no: str = "",
    ) -> dict[str, Any]:
        if not rival_name.strip() or not summary.strip():
            raise ValueError("rival_name and summary are required")
        return self.store.record_rival_move(rival_name, move_type, severity, summary, tender_bid_no)

    def analyze_business_source(
        self,
        url: str | None = None,
        raw_html: str | None = None,
        apply: bool = False,
    ) -> dict[str, Any]:
        if url:
            result = profile_website_url(url)
        elif raw_html:
            result = analyze_business_html(raw_html, source_label="uploaded_copy")
        else:
            raise ValueError("Provide either 'url' or 'raw_html'")

        if apply:
            updated = apply_patch_to_profile(self.get_profile(), result["profile_patch"])
            self.store.save_profile(updated)
            result["applied_profile"] = updated.to_dict()
            result["scan_summary"] = self.scan_and_rank()
        return result

    def build_dossier(
        self,
        tender_id: str,
        unit_price_excl_gst: float,
        offered_model: str,
        emd_mode: str = "Bank Guarantee (ePBG)",
    ) -> dict[str, Any]:
        profile = self.get_profile()
        tender = next((t for t in ingest_all_portals(profile) if t.id == tender_id), None)
        if tender is None:
            raise KeyError(f"Tender not found: {tender_id}")
        docs = generate_bid_dossier(tender, profile, unit_price_excl_gst, offered_model, emd_mode)
        return {"tender_id": tender.id, "bid_no": tender.bid_no, "documents": docs}

    def get_live_feed(self) -> dict[str, Any]:
        return load_live_feed()

    def import_live_feed(self, payload: dict[str, Any]) -> dict[str, Any]:
        return save_live_feed(payload)

    def get_cert_vault(self) -> dict[str, Any]:
        from datetime import date

        profile = self.get_profile()
        held = set(profile.held_certs)
        stored = self.store.list_vault_docs()
        today = date.today()
        rows: list[dict[str, Any]] = []
        for cert in CERTIFICATES:
            rec = stored.get(cert.id, {})
            exp_str = str(rec.get("expires_on", "")).strip()
            days_left: int | None = None
            if cert.id == "iso27001" and cert.id not in held:
                v_status = "LEGACY_UPGRADE"
            elif cert.id not in held:
                v_status = "MISSING"
            elif exp_str:
                try:
                    days_left = (date.fromisoformat(exp_str) - today).days
                    v_status = "EXPIRED" if days_left < 0 else ("EXPIRING_SOON" if days_left <= 60 else "VALID")
                except ValueError:
                    v_status = "UNSET"
            else:
                v_status = "UNSET"
            rows.append({
                "cert_id": cert.id,
                "code": cert.code,
                "name": cert.name,
                "is_held": cert.id in held,
                "cert_no": rec.get("cert_no", ""),
                "issuer": rec.get("issuer") or cert.issuer,
                "issued_on": rec.get("issued_on", ""),
                "expires_on": exp_str,
                "file_ref": rec.get("file_ref", ""),
                "notes": rec.get("notes", ""),
                "days_to_expiry": days_left,
                "validity_status": v_status,
            })
        return {
            "total_certs": len(rows),
            "expired_count": sum(1 for r in rows if r["validity_status"] == "EXPIRED"),
            "expiring_soon_count": sum(1 for r in rows if r["validity_status"] == "EXPIRING_SOON"),
            "legacy_upgrade_count": sum(1 for r in rows if r["validity_status"] == "LEGACY_UPGRADE"),
            "certificates": rows,
        }

    def update_vault_doc(
        self,
        cert_id: str,
        cert_no: str = "",
        issuer: str = "",
        issued_on: str = "",
        expires_on: str = "",
        file_ref: str = "",
        notes: str = "",
    ) -> dict[str, Any]:
        if not any(c.id == cert_id for c in CERTIFICATES):
            raise KeyError(f"Unknown certificate id: {cert_id}")
        return self.store.upsert_vault_doc(cert_id, cert_no, issuer, issued_on, expires_on, file_ref, notes)

    def pre_submit_check(
        self,
        tender_id: str,
        unit_price_excl_gst: float,
        offered_model: str,
        emd_mode: str = "Bank Guarantee (ePBG)",
        simulated_certs: list[str] | None = None,
        doc_acks: dict[str, bool] | None = None,
    ) -> dict[str, Any]:
        profile = self.get_profile()
        tender = next((t for t in ingest_all_portals(profile) if t.id == tender_id), None)
        if tender is None:
            raise KeyError(f"Tender not found: {tender_id}")
        return run_pre_submission_audit(
            tender,
            profile,
            unit_price_excl_gst,
            offered_model,
            emd_mode,
            simulated_certs or [],
            doc_acks,
            cert_vault=self.store.list_vault_docs(),
        )

    def get_portfolio_dq_health(self, simulated_certs: list[str] | None = None) -> dict[str, Any]:
        profile = self.get_profile()
        tenders = ingest_all_portals(profile)
        return get_portfolio_dq_health(tenders, profile, simulated_certs or [])

    def submit_bid(
        self,
        tender_id: str,
        unit_price_excl_gst: float,
        offered_model: str,
        emd_mode: str = "Bank Guarantee (ePBG)",
        simulated_certs: list[str] | None = None,
        doc_acks: dict[str, bool] | None = None,
    ) -> dict[str, Any]:
        profile = self.get_profile()
        tender = next((t for t in ingest_all_portals(profile) if t.id == tender_id), None)
        if tender is None:
            raise KeyError(f"Tender not found: {tender_id}")
        audit = run_pre_submission_audit(
            tender,
            profile,
            unit_price_excl_gst,
            offered_model,
            emd_mode,
            simulated_certs or [],
            doc_acks,
            cert_vault=self.store.list_vault_docs(),
        )
        if not audit["can_submit"]:
            raise PreSubmissionBlockedError(audit)
        docs = generate_bid_dossier(tender, profile, unit_price_excl_gst, offered_model, emd_mode)
        ack_ref = f"ACK-{tender.portal[:3].upper()}-2026-{random.randint(100000, 999999)}"
        total_incl_gst = round(unit_price_excl_gst * tender.qty * 1.18, 2)
        receipt = self.store.record_submission(
            ack_ref, tender.id, tender.bid_no, unit_price_excl_gst, total_incl_gst, emd_mode, docs
        )
        receipt["audit_token"] = audit["audit_token"]
        receipt["audit_passed_count"] = audit["passed_count"]
        receipt["audit_total_checks"] = audit["total_checks"]
        return receipt

    def _compute_maf_conflicts(self, locks: list[dict[str, Any]]) -> list[str]:
        by_bid: dict[str, set[str]] = {}
        for lock in locks:
            if lock.get("status", "Locked") not in ("Active", "Locked", "Submitted"):
                continue
            bid = str(lock.get("bidNo", "")).strip().upper()
            partner = str(lock.get("partnerId", "")).strip()
            if bid and partner:
                by_bid.setdefault(bid, set()).add(partner)
        return sorted(bid for bid, partners in by_bid.items() if len(partners) > 1)

    def get_maf_locks(self) -> dict[str, Any]:
        items = self.store.list_maf_locks()
        return {"items": items, "conflict_bids": self._compute_maf_conflicts(items)}

    def upsert_maf_lock(self, lock_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not str(payload.get("mafNo", "")).strip() or not str(payload.get("bidNo", "")).strip():
            raise ValueError("mafNo and bidNo are required")
        if not str(payload.get("partnerId", "")).strip():
            raise ValueError("partnerId is required")
        rec = self.store.upsert_maf_lock(lock_id, payload)
        items = self.store.list_maf_locks()
        return {"item": rec, "conflict_bids": self._compute_maf_conflicts(items)}

    def delete_maf_lock(self, lock_id: str) -> dict[str, Any]:
        deleted = self.store.delete_maf_lock(lock_id)
        items = self.store.list_maf_locks()
        return {"deleted": deleted, "conflict_bids": self._compute_maf_conflicts(items)}

    def get_orders(self) -> dict[str, Any]:
        return {"items": self.store.list_orders()}

    def upsert_order(self, order_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not str(payload.get("bidNo", "")).strip() or not str(payload.get("buyer", "")).strip():
            raise ValueError("bidNo and buyer are required")
        return {"item": self.store.upsert_order(order_id, payload)}

    def delete_order(self, order_id: str) -> dict[str, Any]:
        return {"deleted": self.store.delete_order(order_id)}

    def get_bid_overrides(self) -> dict[str, dict[str, Any]]:
        return self.store.list_bid_overrides()

    def upsert_bid_override(self, bid_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return {"bid_id": bid_id.strip(), "override": self.store.upsert_bid_override(bid_id, payload)}

    def delete_bid_override(self, bid_id: str) -> dict[str, Any]:
        return {"deleted": self.store.delete_bid_override(bid_id)}

    def get_bid_decisions(self) -> dict[str, str]:
        return self.store.list_bid_decisions()

    def upsert_bid_decision(self, bid_id: str, decision: str) -> dict[str, Any]:
        bid_key = bid_id.strip()
        if not bid_key:
            raise ValueError("bid_id is required")
        norm = str(decision or "").strip().upper()
        if norm not in ("", "GO", "WATCH", "NO_GO"):
            raise ValueError("decision must be '', 'GO', 'WATCH', or 'NO_GO'")
        if not norm:
            self.store.delete_bid_decision(bid_key)
            return {"bid_id": bid_key, "decision": ""}
        return self.store.upsert_bid_decision(bid_key, norm)

    def delete_bid_decision(self, bid_id: str) -> dict[str, Any]:
        return {"deleted": self.store.delete_bid_decision(bid_id)}

    def get_compliances(self) -> dict[str, dict[str, Any]]:
        return self.store.list_compliances()

    def upsert_compliance(self, item_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        key = item_id.strip()
        if not key:
            raise ValueError("item_id is required")
        status = str(payload.get("status", "VERIFY")).strip().upper()
        if status not in ("VERIFY", "PENDING", "FILED", "VERIFIED", "OVERDUE"):
            raise ValueError("Invalid compliance status")
        clean = {**payload, "status": status}
        return {"item_id": key, "record": self.store.upsert_compliance(key, clean)}

    def delete_compliance(self, item_id: str) -> dict[str, Any]:
        return {"deleted": self.store.delete_compliance(item_id)}

    def get_product_overrides(self) -> dict[str, dict[str, Any]]:
        return self.store.list_product_overrides()

    def upsert_product_override(self, sku_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        key = sku_id.strip()
        if not key:
            raise ValueError("sku_id is required")
        clean = dict(payload)
        if clean.get("miiPctActual") not in (None, ""):
            mii = float(clean["miiPctActual"])
            if mii < 0 or mii > 100:
                raise ValueError("miiPctActual must be between 0 and 100")
            clean["miiPctActual"] = mii
        if clean.get("baseCostInr") not in (None, ""):
            cost = float(clean["baseCostInr"])
            if cost < 0:
                raise ValueError("baseCostInr must be non-negative")
            clean["baseCostInr"] = cost
        if clean.get("leadDays") not in (None, ""):
            lead = float(clean["leadDays"])
            if lead < 0:
                raise ValueError("leadDays must be non-negative")
            clean["leadDays"] = int(lead)
        return {"sku_id": key, "record": self.store.upsert_product_override(key, clean)}

    def delete_product_override(self, sku_id: str) -> dict[str, Any]:
        return {"deleted": self.store.delete_product_override(sku_id)}

    def get_products(self) -> dict[str, Any]:
        return {
            "overrides": self.store.list_product_overrides(),
            "user_products": self.store.list_user_products(),
        }

    def upsert_user_product(self, product_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        key = product_id.strip()
        if not key:
            raise ValueError("product_id is required")
        code = str(payload.get("code", "")).strip().upper()
        name = str(payload.get("name", "")).strip()
        if not code or not name:
            raise ValueError("code and name are required")
        clean = {**payload, "id": key, "code": code, "name": name}
        return {"id": key, "record": self.store.upsert_user_product(key, clean)}

    def delete_user_product(self, product_id: str) -> dict[str, Any]:
        return {"deleted": self.store.delete_user_product(product_id)}

    def get_service_tickets(self) -> dict[str, Any]:
        return {"items": self.store.list_service_tickets()}

    def upsert_service_ticket(self, ticket_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        key = ticket_id.strip()
        if not key:
            raise ValueError("ticket_id is required")
        buyer = str(payload.get("buyer", "")).strip()
        summary = str(payload.get("summary", "")).strip()
        if not buyer or not summary:
            raise ValueError("buyer and summary are required")
        clean = {**payload, "id": key, "buyer": buyer, "summary": summary}
        return {"id": key, "record": self.store.upsert_service_ticket(key, clean)}

    def delete_service_ticket(self, ticket_id: str) -> dict[str, Any]:
        return {"deleted": self.store.delete_service_ticket(ticket_id)}

    def get_warranty_assets(self) -> dict[str, Any]:
        return {"items": self.store.list_warranty_assets()}

    def upsert_warranty_asset(self, asset_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        key = asset_id.strip()
        if not key:
            raise ValueError("asset_id is required")
        serial_no = str(payload.get("serialNo", payload.get("serial_no", ""))).strip()
        buyer = str(payload.get("buyer", "")).strip()
        if not serial_no or not buyer:
            raise ValueError("serialNo and buyer are required")
        clean = {**payload, "id": key, "serialNo": serial_no, "buyer": buyer}
        return {"id": key, "record": self.store.upsert_warranty_asset(key, clean)}

    def delete_warranty_asset(self, asset_id: str) -> dict[str, Any]:
        return {"deleted": self.store.delete_warranty_asset(asset_id)}

    def get_workspace_snapshot(self) -> dict[str, Any]:
        maf = self.get_maf_locks()
        return {
            "vault": self.get_cert_vault(),
            "maf_locks": maf["items"],
            "maf_conflicts": maf["conflict_bids"],
            "orders": self.store.list_orders(),
            "bid_overrides": self.store.list_bid_overrides(),
            "bid_decisions": self.store.list_bid_decisions(),
            "compliances": self.store.list_compliances(),
            "product_overrides": self.store.list_product_overrides(),
            "user_products": self.store.list_user_products(),
            "service_tickets": self.store.list_service_tickets(),
            "warranty_assets": self.store.list_warranty_assets(),
        }


def create_fastapi_app(db_path: str | Path = "tenderos.db"):
    """Create the FastAPI application (requires `fastapi` installed)."""
    import os
    from fastapi import FastAPI, HTTPException

    app = FastAPI(title="TenderOS API", version="2.0.0")
    svc = TenderOSService(os.getenv("TENDEROS_DB_PATH", str(db_path)))

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "tenderos"}

    @app.get("/api/live-feed")
    def live_feed() -> dict[str, Any]:
        return svc.get_live_feed()

    @app.post("/api/tenders/import-live")
    def import_live(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            return svc.import_live_feed(payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/profile")
    def get_profile() -> dict[str, Any]:
        return svc.get_profile().to_dict()

    @app.put("/api/profile")
    def update_profile(payload: dict[str, Any]) -> dict[str, Any]:
        return svc.update_profile(payload).to_dict()

    @app.post("/api/profile/analyze-website")
    def analyze_website(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            return svc.analyze_business_source(
                url=payload.get("url"),
                raw_html=payload.get("raw_html"),
                apply=bool(payload.get("apply", False)),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/tenders/scan")
    def scan(payload: dict[str, Any] | None = None) -> dict[str, Any]:
        body = payload or {}
        return svc.scan_and_rank(body.get("weights"), body.get("simulated_certs"))

    @app.get("/api/vault")
    def get_vault() -> dict[str, Any]:
        return svc.get_cert_vault()

    @app.put("/api/vault/{cert_id}")
    def update_vault(cert_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            return svc.update_vault_doc(
                cert_id,
                str(payload.get("cert_no", "")),
                str(payload.get("issuer", "")),
                str(payload.get("issued_on", "")),
                str(payload.get("expires_on", "")),
                str(payload.get("file_ref", "")),
                str(payload.get("notes", "")),
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/portfolio/dq-health")
    def portfolio_dq_health(simulated_certs: str = "") -> dict[str, Any]:
        sim = [s.strip() for s in simulated_certs.split(",") if s.strip()]
        return svc.get_portfolio_dq_health(sim)

    @app.post("/api/rfp/parse")
    def parse_rfp(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            return svc.parse_and_evaluate_rfp(str(payload.get("raw_text", "")))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/tenders/{tender_id}/optimal-price")
    def optimal_price(tender_id: str) -> dict[str, Any]:
        try:
            return svc.get_optimal_price(tender_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/tenders/{tender_id}/pre-submit-check")
    def pre_submit_check(tender_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            return svc.pre_submit_check(
                tender_id,
                float(payload["unit_price_excl_gst"]),
                str(payload.get("offered_model", "")),
                str(payload.get("emd_mode", "Bank Guarantee (ePBG)")),
                payload.get("simulated_certs"),
                payload.get("doc_acks"),
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/analytics/market")
    def market_analytics() -> dict[str, Any]:
        return svc.get_analytics()

    @app.get("/api/rivals")
    def rivals() -> dict[str, Any]:
        return svc.get_rivals()

    @app.get("/api/rivals/bidders")
    def rivals_bidders(brand: str | None = None, status: str | None = None) -> dict[str, Any]:
        return svc.get_actual_bidders(brand=brand, status=status)

    @app.get("/api/rivals/daily-report")
    def rivals_daily_report(days: int = 7, rival: str | None = None) -> dict[str, Any]:
        return svc.get_daily_rival_reports(days=days, rival=rival)

    @app.post("/api/rivals/moves")
    def log_move(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            return svc.log_rival_move(
                str(payload.get("rival_name", "")),
                str(payload.get("move_type", "Pricing Move")),
                str(payload.get("severity", "Medium")),
                str(payload.get("summary", "")),
                str(payload.get("tender_bid_no", "")),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/certificates/recommendations")
    def cert_recs() -> list[dict[str, Any]]:
        return svc.get_cert_recommendations()

    @app.post("/api/tenders/{tender_id}/dossier")
    def dossier(tender_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            return svc.build_dossier(
                tender_id,
                float(payload["unit_price_excl_gst"]),
                str(payload.get("offered_model", "Apex OEM SKU")),
                str(payload.get("emd_mode", "Bank Guarantee (ePBG)")),
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/tenders/{tender_id}/submit")
    def submit(tender_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            return svc.submit_bid(
                tender_id,
                float(payload["unit_price_excl_gst"]),
                str(payload.get("offered_model", "")),
                str(payload.get("emd_mode", "Bank Guarantee (ePBG)")),
                payload.get("simulated_certs"),
                payload.get("doc_acks"),
            )
        except PreSubmissionBlockedError as exc:
            raise HTTPException(status_code=422, detail={"error": str(exc), "audit": exc.audit}) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/submissions")
    def submissions() -> list[dict[str, Any]]:
        return svc.store.list_submissions()

    @app.get("/api/tickets")
    def get_tickets() -> dict[str, Any]:
        return svc.get_service_tickets()

    @app.put("/api/tickets/{ticket_id}")
    def upsert_ticket(ticket_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            return svc.upsert_service_ticket(ticket_id, payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.delete("/api/tickets/{ticket_id}")
    def delete_ticket(ticket_id: str) -> dict[str, Any]:
        return svc.delete_service_ticket(ticket_id)

    @app.get("/api/warranty-assets")
    def get_warranty_assets() -> dict[str, Any]:
        return svc.get_warranty_assets()

    @app.put("/api/warranty-assets/{asset_id}")
    def upsert_warranty_asset(asset_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            return svc.upsert_warranty_asset(asset_id, payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.delete("/api/warranty-assets/{asset_id}")
    def delete_warranty_asset(asset_id: str) -> dict[str, Any]:
        return svc.delete_warranty_asset(asset_id)

    return app

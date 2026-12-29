"""Live tender feed loader, validator, and optional scheduled API webhook sync."""

from __future__ import annotations

import json
import os
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.company_profiler import validate_public_url

DEFAULT_FEED_PATH = Path(__file__).resolve().parent.parent / "web" / "data" / "live_feed.json"


def load_live_feed(feed_path: Path | None = None) -> dict[str, Any]:
    """Load the current verified live feed JSON snapshot served alongside the web app."""
    path = feed_path or DEFAULT_FEED_PATH
    if not path.exists():
        return {
            "schema_version": "1.0",
            "generated_at": None,
            "sync_mode": "none",
            "live_tenders": [],
            "new_gem_results": [],
            "new_actual_bidders": [],
        }
    return json.loads(path.read_text(encoding="utf-8"))


def normalize_imported_feed(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize an imported live tender/bidder JSON payload."""
    if not isinstance(payload, dict):
        raise ValueError("Feed payload must be a JSON object")

    tenders = payload.get("live_tenders", [])
    if not isinstance(tenders, list):
        raise ValueError("live_tenders must be a list")

    cleaned_tenders: list[dict[str, Any]] = []
    seen_bids: set[str] = set()
    for row in tenders:
        if not isinstance(row, dict):
            continue
        bid_no = str(row.get("bidNo") or row.get("bid_no") or "").strip()
        title = str(row.get("title") or "").strip()
        if not bid_no or not title or bid_no in seen_bids:
            continue
        seen_bids.add(bid_no)
        qty_raw = row.get("qty")
        val_raw = row.get("valueCr")
        emd_raw = row.get("emdLakhs")
        turn_raw = row.get("minTurnoverCr")
        cleaned_tenders.append({
            "id": str(row.get("id") or f"real-{bid_no.split('/')[-1]}"),
            "bidNo": bid_no,
            "title": title,
            "buyer": str(row.get("buyer") or "Public Govt Buyer").strip(),
            "portal": str(row.get("portal") or "GeM").strip(),
            "category": str(row.get("category") or "Desktops").strip(),
            "region": str(row.get("region") or "Pan-India").strip(),
            "qty": int(qty_raw) if qty_raw is not None else None,
            "valueCr": float(val_raw) if val_raw is not None else None,
            "valueLabel": str(row.get("valueLabel") or ("Disclosed" if val_raw is not None else "Not disclosed")),
            "emdLakhs": float(emd_raw) if emd_raw is not None else None,
            "emdLabel": str(row.get("emdLabel") or "Verify PDF"),
            "closingDate": str(row.get("closingDate") or "").strip(),
            "daysLeft": max(1, int(row.get("daysLeft") or 7)),
            "skuId": str(row.get("skuId") or "sku-yd100"),
            "minTurnoverCr": float(turn_raw) if turn_raw is not None else None,
            "minLocalContentPct": float(row.get("minLocalContentPct") or 50),
            "minCapacityUnits": int(row.get("minCapacityUnits") or (int(qty_raw) if qty_raw is not None else 1)),
            "msmeEmdExempt": bool(row.get("msmeEmdExempt", True)),
            "requiredCerts": list(row.get("requiredCerts") or ["iso9001", "bis_crs"]),
            "preferredCerts": list(row.get("preferredCerts") or ["mii_class1"]),
            "l1Low": float(row["l1Low"]) if row.get("l1Low") is not None else None,
            "l1High": float(row["l1High"]) if row.get("l1High") is not None else None,
            "strategicBase": int(row.get("strategicBase") or 80),
            "competitionCount": int(row.get("competitionCount") or 5),
            "competitors": list(row.get("competitors") or []),
            "pastAwardNote": str(row.get("pastAwardNote") or ""),
            "riskNote": str(row.get("riskNote") or "Verify official PDF corrigendums before submitting."),
            "dataSource": str(row.get("dataSource") or "live_verified"),
            "sourceUrl": str(row.get("sourceUrl") or ""),
            "valueDisclosed": bool(row.get("valueDisclosed", val_raw is not None)),
        })

    return {
        "schema_version": str(payload.get("schema_version") or "2.4"),
        "mode": str(payload.get("mode") or "real_data_only"),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sync_mode": str(payload.get("sync_mode") or "api_import"),
        "note": str(payload.get("note") or "Imported via live feed API."),
        "sources": list(payload.get("sources") or []),
        "yuratech_record": payload.get("yuratech_record"),
        "live_tenders": cleaned_tenders,
        "verified_l1_l2_spreads": list(payload.get("verified_l1_l2_spreads") or []),
        "oem_profiles": list(payload.get("oem_profiles") or []),
        "rival_moves": list(payload.get("rival_moves") or []),
        "new_gem_results": list(payload.get("new_gem_results") or []),
        "new_actual_bidders": list(payload.get("new_actual_bidders") or []),
    }


def _dedupe_by_key(existing: list[dict[str, Any]], incoming: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in [*incoming, *existing]:
        if not isinstance(row, dict):
            continue
        ident = str(row.get(key) or "").strip().lower()
        if ident and ident in seen:
            continue
        if ident:
            seen.add(ident)
        out.append(row)
    return out


def merge_live_feeds(existing: dict[str, Any], incoming: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Merge incoming live tenders/moves into existing feed without dropping historical real data."""
    norm_in = normalize_imported_feed(incoming)
    base = existing if isinstance(existing, dict) else {}

    existing_tenders = list(base.get("live_tenders") or [])
    existing_ids = {str(t.get("bidNo") or "").strip().lower() for t in existing_tenders if isinstance(t, dict)}
    added_tenders: list[dict[str, Any]] = []
    for t in norm_in["live_tenders"]:
        bid_key = t["bidNo"].strip().lower()
        if bid_key and bid_key not in existing_ids:
            added_tenders.append(t)
            existing_ids.add(bid_key)

    merged_tenders = [*added_tenders, *existing_tenders]
    merged_sources = list(base.get("sources") or [])
    for src in norm_in["sources"]:
        if src not in merged_sources:
            merged_sources.append(src)

    merged = {
        "schema_version": norm_in["schema_version"] or base.get("schema_version") or "2.4",
        "mode": base.get("mode") or norm_in["mode"] or "real_data_only",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sync_mode": norm_in["sync_mode"],
        "note": base.get("note") or norm_in["note"],
        "sources": merged_sources,
        "yuratech_record": base.get("yuratech_record") or norm_in["yuratech_record"],
        "live_tenders": merged_tenders,
        "verified_l1_l2_spreads": _dedupe_by_key(list(base.get("verified_l1_l2_spreads") or []), norm_in["verified_l1_l2_spreads"], "bidNo"),
        "oem_profiles": _dedupe_by_key(list(base.get("oem_profiles") or []), norm_in["oem_profiles"], "id"),
        "rival_moves": _dedupe_by_key(list(base.get("rival_moves") or []), norm_in["rival_moves"], "id"),
        "new_gem_results": _dedupe_by_key(list(base.get("new_gem_results") or []), norm_in["new_gem_results"], "bidNo"),
        "new_actual_bidders": _dedupe_by_key(list(base.get("new_actual_bidders") or []), norm_in["new_actual_bidders"], "name"),
    }
    return merged, added_tenders


def save_live_feed(payload: dict[str, Any], feed_path: Path | None = None) -> dict[str, Any]:
    normalized = normalize_imported_feed(payload)
    path = feed_path or DEFAULT_FEED_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(normalized, indent=2, ensure_ascii=False), encoding="utf-8")
    return normalized


def merge_and_save_live_feed(incoming: dict[str, Any], feed_path: Path | None = None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Safely merge incoming live payload into live_feed.json and persist only when valid."""
    path = feed_path or DEFAULT_FEED_PATH
    existing = load_live_feed(path)
    merged, added = merge_live_feeds(existing, incoming)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(merged, indent=2, ensure_ascii=False), encoding="utf-8")
    return merged, added


def sync_from_webhook_env(feed_path: Path | None = None) -> dict[str, Any]:
    """Pull live tenders from a user-configured API/aggregator URL (SSRF-validated, merge-safe).

    Set TENDER_FEED_API_URL (and optional TENDER_FEED_API_TOKEN) in environment or GitHub Secrets.
    Never bypasses CAPTCHAs or access controls.
    """
    api_url = os.getenv("TENDER_FEED_API_URL", "").strip()
    if not api_url:
        raise ValueError("TENDER_FEED_API_URL is not configured")
    validate_public_url(api_url)
    headers = {"User-Agent": "TenderOS-YURAPC/3.1", "Accept": "application/json"}
    token = os.getenv("TENDER_FEED_API_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(api_url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    data["sync_mode"] = "scheduled_api_sync"
    merged, added = merge_and_save_live_feed(data, feed_path)
    print(f"Merge-safe sync complete: +{len(added)} new tender(s), {len(merged['live_tenders'])} total.")
    return merged


if __name__ == "__main__":
    updated = sync_from_webhook_env()
    print(f"Synced {len(updated['live_tenders'])} live tenders to {DEFAULT_FEED_PATH}")

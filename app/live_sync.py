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
        cleaned_tenders.append({
            "id": str(row.get("id") or f"live-{bid_no.split('/')[-1]}"),
            "bidNo": bid_no,
            "title": title,
            "buyer": str(row.get("buyer") or "Public Govt Buyer").strip(),
            "portal": str(row.get("portal") or "GeM").strip(),
            "category": str(row.get("category") or "Desktops").strip(),
            "region": str(row.get("region") or "Pan-India").strip(),
            "qty": max(1, int(row.get("qty") or 1)),
            "valueCr": float(row.get("valueCr") or 0.1),
            "emdLakhs": float(row.get("emdLakhs") or 0.0),
            "closingDate": str(row.get("closingDate") or "").strip(),
            "daysLeft": max(1, int(row.get("daysLeft") or 7)),
            "skuId": str(row.get("skuId") or "sku-yd100"),
            "minTurnoverCr": float(row.get("minTurnoverCr") or 0.5),
            "minLocalContentPct": float(row.get("minLocalContentPct") or 50),
            "minCapacityUnits": int(row.get("minCapacityUnits") or max(1, int(row.get("qty") or 1))),
            "msmeEmdExempt": bool(row.get("msmeEmdExempt", True)),
            "requiredCerts": list(row.get("requiredCerts") or ["iso9001", "bis_crs"]),
            "preferredCerts": list(row.get("preferredCerts") or ["mii_class1"]),
            "l1Low": float(row.get("l1Low") or 36000),
            "l1High": float(row.get("l1High") or 44000),
            "strategicBase": int(row.get("strategicBase") or 80),
            "competitionCount": int(row.get("competitionCount") or 5),
            "competitors": list(row.get("competitors") or ["HP Resellers", "Acer Resellers"]),
            "pastAwardNote": str(row.get("pastAwardNote") or "Imported from live tender feed."),
            "riskNote": str(row.get("riskNote") or "Verify official PDF corrigendums before submitting."),
            "dataSource": str(row.get("dataSource") or "live_api"),
            "sourceUrl": str(row.get("sourceUrl") or ""),
            "valueDisclosed": bool(row.get("valueDisclosed", False)),
        })

    return {
        "schema_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sync_mode": str(payload.get("sync_mode") or "api_import"),
        "note": str(payload.get("note") or "Imported via live feed API."),
        "live_tenders": cleaned_tenders,
        "new_gem_results": list(payload.get("new_gem_results") or []),
        "new_actual_bidders": list(payload.get("new_actual_bidders") or []),
    }


def save_live_feed(payload: dict[str, Any], feed_path: Path | None = None) -> dict[str, Any]:
    normalized = normalize_imported_feed(payload)
    path = feed_path or DEFAULT_FEED_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(normalized, indent=2, ensure_ascii=False), encoding="utf-8")
    return normalized


def sync_from_webhook_env(feed_path: Path | None = None) -> dict[str, Any]:
    """Pull live tenders from a user-configured API/aggregator URL (SSRF-validated).

    Set TENDER_FEED_API_URL (and optional TENDER_FEED_API_TOKEN) in environment or GitHub Secrets.
    Never bypasses CAPTCHAs or access controls.
    """
    api_url = os.getenv("TENDER_FEED_API_URL", "").strip()
    if not api_url:
        raise ValueError("TENDER_FEED_API_URL is not configured")
    validate_public_url(api_url)
    headers = {"User-Agent": "TenderOS-YURAPC/1.8", "Accept": "application/json"}
    token = os.getenv("TENDER_FEED_API_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(api_url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    data["sync_mode"] = "scheduled_api_sync"
    return save_live_feed(data, feed_path)


if __name__ == "__main__":
    updated = sync_from_webhook_env()
    print(f"Synced {len(updated['live_tenders'])} live tenders to {DEFAULT_FEED_PATH}")

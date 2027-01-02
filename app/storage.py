"""Lightweight SQLite persistence for OEM profile, bid submissions, and audit trail."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.models import CompanyProfile


class TenderStore:
    def __init__(self, db_path: str | Path = "tenderos.db") -> None:
        self.db_path = str(db_path)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS profile (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    payload TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS submissions (
                    ack_ref TEXT PRIMARY KEY,
                    tender_id TEXT NOT NULL,
                    bid_no TEXT NOT NULL,
                    unit_price REAL NOT NULL,
                    total_incl_gst REAL NOT NULL,
                    emd_mode TEXT NOT NULL,
                    dossier_json TEXT NOT NULL,
                    submitted_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS rival_moves (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    rival_name TEXT NOT NULL,
                    move_type TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    tender_bid_no TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS cert_vault (
                    cert_id TEXT PRIMARY KEY,
                    cert_no TEXT DEFAULT '',
                    issuer TEXT DEFAULT '',
                    issued_on TEXT DEFAULT '',
                    expires_on TEXT DEFAULT '',
                    file_ref TEXT DEFAULT '',
                    notes TEXT DEFAULT '',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS maf_locks (
                    id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS orders (
                    id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS bid_overrides (
                    bid_id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS bid_decisions (
                    bid_id TEXT PRIMARY KEY,
                    decision TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS compliances (
                    item_id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS product_overrides (
                    sku_id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS user_products (
                    id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS service_tickets (
                    id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS warranty_assets (
                    id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )

    def save_profile(self, profile: CompanyProfile) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO profile (id, payload, updated_at) VALUES (1, ?, ?)",
                (json.dumps(profile.to_dict()), now),
            )

    def load_profile(self) -> CompanyProfile | None:
        with self._connect() as conn:
            row = conn.execute("SELECT payload FROM profile WHERE id = 1").fetchone()
            if not row:
                return None
            return CompanyProfile(**json.loads(row["payload"]))

    def record_submission(
        self,
        ack_ref: str,
        tender_id: str,
        bid_no: str,
        unit_price: float,
        total_incl_gst: float,
        emd_mode: str,
        dossier: dict[str, str],
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO submissions
                (ack_ref, tender_id, bid_no, unit_price, total_incl_gst, emd_mode, dossier_json, submitted_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (ack_ref, tender_id, bid_no, unit_price, total_incl_gst, emd_mode, json.dumps(dossier), now),
            )
        return {"ack_ref": ack_ref, "tender_id": tender_id, "bid_no": bid_no, "submitted_at": now}

    def list_submissions(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT ack_ref, tender_id, bid_no, unit_price, total_incl_gst, emd_mode, submitted_at FROM submissions ORDER BY submitted_at DESC"
            ).fetchall()
            return [dict(r) for r in rows]

    def record_rival_move(
        self,
        rival_name: str,
        move_type: str,
        severity: str,
        summary: str,
        tender_bid_no: str = "",
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO rival_moves (rival_name, move_type, severity, summary, tender_bid_no, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (rival_name.strip(), move_type.strip(), severity.strip(), summary.strip(), tender_bid_no.strip(), now),
            )
            return {
                "id": cur.lastrowid,
                "rival_name": rival_name.strip(),
                "move_type": move_type.strip(),
                "severity": severity.strip(),
                "summary": summary.strip(),
                "tender_bid_no": tender_bid_no.strip(),
                "created_at": now,
            }

    def list_rival_moves(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, rival_name, move_type, severity, summary, tender_bid_no, created_at FROM rival_moves ORDER BY id DESC"
            ).fetchall()
            return [dict(r) for r in rows]

    def upsert_vault_doc(
        self,
        cert_id: str,
        cert_no: str = "",
        issuer: str = "",
        issued_on: str = "",
        expires_on: str = "",
        file_ref: str = "",
        notes: str = "",
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO cert_vault
                (cert_id, cert_no, issuer, issued_on, expires_on, file_ref, notes, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cert_id.strip(),
                    cert_no.strip(),
                    issuer.strip(),
                    issued_on.strip(),
                    expires_on.strip(),
                    file_ref.strip(),
                    notes.strip(),
                    now,
                ),
            )
        return {
            "cert_id": cert_id.strip(),
            "cert_no": cert_no.strip(),
            "issuer": issuer.strip(),
            "issued_on": issued_on.strip(),
            "expires_on": expires_on.strip(),
            "file_ref": file_ref.strip(),
            "notes": notes.strip(),
            "updated_at": now,
        }

    def list_vault_docs(self) -> dict[str, dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT cert_id, cert_no, issuer, issued_on, expires_on, file_ref, notes, updated_at FROM cert_vault"
            ).fetchall()
            return {r["cert_id"]: dict(r) for r in rows}

    def upsert_maf_lock(self, lock_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        rec = {**payload, "id": lock_id.strip(), "updated_at": now}
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO maf_locks (id, payload, updated_at) VALUES (?, ?, ?)",
                (rec["id"], json.dumps(rec), now),
            )
        return rec

    def list_maf_locks(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT payload FROM maf_locks ORDER BY updated_at DESC").fetchall()
            return [json.loads(r["payload"]) for r in rows]

    def delete_maf_lock(self, lock_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM maf_locks WHERE id = ?", (lock_id.strip(),))
            return cur.rowcount > 0

    def upsert_order(self, order_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        rec = {**payload, "id": order_id.strip(), "updated_at": now}
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO orders (id, payload, updated_at) VALUES (?, ?, ?)",
                (rec["id"], json.dumps(rec), now),
            )
        return rec

    def list_orders(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT payload FROM orders ORDER BY updated_at DESC").fetchall()
            return [json.loads(r["payload"]) for r in rows]

    def delete_order(self, order_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM orders WHERE id = ?", (order_id.strip(),))
            return cur.rowcount > 0

    def upsert_bid_override(self, bid_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        rec = {**payload, "updated_at": now}
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO bid_overrides (bid_id, payload, updated_at) VALUES (?, ?, ?)",
                (bid_id.strip(), json.dumps(rec), now),
            )
        return rec

    def list_bid_overrides(self) -> dict[str, dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT bid_id, payload FROM bid_overrides").fetchall()
            return {r["bid_id"]: json.loads(r["payload"]) for r in rows}

    def delete_bid_override(self, bid_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM bid_overrides WHERE bid_id = ?", (bid_id.strip(),))
            return cur.rowcount > 0

    def upsert_bid_decision(self, bid_id: str, decision: str) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        key = bid_id.strip()
        val = decision.strip().upper()
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO bid_decisions (bid_id, decision, updated_at) VALUES (?, ?, ?)",
                (key, val, now),
            )
        return {"bid_id": key, "decision": val, "updated_at": now}

    def list_bid_decisions(self) -> dict[str, str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT bid_id, decision FROM bid_decisions").fetchall()
            return {r["bid_id"]: r["decision"] for r in rows}

    def delete_bid_decision(self, bid_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM bid_decisions WHERE bid_id = ?", (bid_id.strip(),))
            return cur.rowcount > 0

    def upsert_compliance(self, item_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        key = item_id.strip()
        rec = {**payload, "updated_at": now}
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO compliances (item_id, payload, updated_at) VALUES (?, ?, ?)",
                (key, json.dumps(rec), now),
            )
        return rec

    def list_compliances(self) -> dict[str, dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT item_id, payload FROM compliances").fetchall()
            return {r["item_id"]: json.loads(r["payload"]) for r in rows}

    def delete_compliance(self, item_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM compliances WHERE item_id = ?", (item_id.strip(),))
            return cur.rowcount > 0

    def upsert_product_override(self, sku_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        key = sku_id.strip()
        rec = {**payload, "updated_at": now}
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO product_overrides (sku_id, payload, updated_at) VALUES (?, ?, ?)",
                (key, json.dumps(rec), now),
            )
        return rec

    def list_product_overrides(self) -> dict[str, dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT sku_id, payload FROM product_overrides").fetchall()
            return {r["sku_id"]: json.loads(r["payload"]) for r in rows}

    def delete_product_override(self, sku_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM product_overrides WHERE sku_id = ?", (sku_id.strip(),))
            return cur.rowcount > 0

    def upsert_user_product(self, product_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        key = product_id.strip()
        rec = {**payload, "id": key, "updated_at": now}
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO user_products (id, payload, updated_at) VALUES (?, ?, ?)",
                (key, json.dumps(rec), now),
            )
        return rec

    def list_user_products(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT payload FROM user_products ORDER BY updated_at ASC").fetchall()
            return [json.loads(r["payload"]) for r in rows]

    def delete_user_product(self, product_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM user_products WHERE id = ?", (product_id.strip(),))
            return cur.rowcount > 0

    def upsert_service_ticket(self, ticket_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        key = ticket_id.strip()
        rec = {**payload, "id": key, "updated_at": now}
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO service_tickets (id, payload, updated_at) VALUES (?, ?, ?)",
                (key, json.dumps(rec), now),
            )
        return rec

    def list_service_tickets(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT payload FROM service_tickets ORDER BY updated_at DESC").fetchall()
            return [json.loads(r["payload"]) for r in rows]

    def delete_service_ticket(self, ticket_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM service_tickets WHERE id = ?", (ticket_id.strip(),))
            return cur.rowcount > 0

    def upsert_warranty_asset(self, asset_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        key = asset_id.strip()
        rec = {**payload, "id": key, "updated_at": now}
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO warranty_assets (id, payload, updated_at) VALUES (?, ?, ?)",
                (key, json.dumps(rec), now),
            )
        return rec

    def list_warranty_assets(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT payload FROM warranty_assets ORDER BY updated_at DESC").fetchall()
            return [json.loads(r["payload"]) for r in rows]

    def delete_warranty_asset(self, asset_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM warranty_assets WHERE id = ?", (asset_id.strip(),))
            return cur.rowcount > 0


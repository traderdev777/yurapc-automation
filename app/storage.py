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

"""
SQLite audit log for contract reviews.

Every AI-generated review is saved as "pending_approval" the moment it's
produced - the AI never has the final word. A human (maker-checker style)
must call the approve/reject endpoint before a review counts as final.
This also means nothing is lost if the browser tab closes: the review_id
lets you come back to it later.
"""
import sqlite3
import json
import uuid
from datetime import datetime, timezone

DB_PATH = "contract_reviews.db"


def _conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = _conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS reviews (
            id TEXT PRIMARY KEY,
            filename TEXT NOT NULL,
            created_at TEXT NOT NULL,
            clause_count INTEGER NOT NULL,
            clauses TEXT NOT NULL DEFAULT '[]',  -- JSON blob: raw extracted clauses, needed for the RAG chatbot
            policy_results TEXT NOT NULL,   -- JSON blob
            risk_score REAL NOT NULL,
            risk_band TEXT NOT NULL,
            floor_hit INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending_approval',  -- pending_approval | approved | rejected
            decided_by TEXT,
            decided_at TEXT,
            decision_notes TEXT
        )
    """)
    # Backfill for any existing DB created before the 'clauses' column existed.
    existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(reviews)").fetchall()}
    if "clauses" not in existing_cols:
        conn.execute("ALTER TABLE reviews ADD COLUMN clauses TEXT NOT NULL DEFAULT '[]'")
    conn.commit()
    conn.close()


def save_review(filename: str, clause_count: int, clauses: list, policy_results: dict, risk: dict) -> str:
    review_id = str(uuid.uuid4())
    conn = _conn()
    conn.execute(
        """INSERT INTO reviews
           (id, filename, created_at, clause_count, clauses, policy_results,
            risk_score, risk_band, floor_hit, status)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending_approval')""",
        (
            review_id,
            filename,
            datetime.now(timezone.utc).isoformat(),
            clause_count,
            json.dumps(clauses),
            json.dumps(policy_results),
            risk["score"],
            risk["band"],
            int(risk["floor_hit"]),
        ),
    )
    conn.commit()
    conn.close()
    return review_id


def _row_to_dict(row: sqlite3.Row) -> dict:
    """
    Shapes a single review the same way regardless of which endpoint asked
    for it (/contracts/review, GET /reviews/{id}, POST /reviews/{id}/decide)
    so the frontend never has to handle two different response shapes.
    """
    d = dict(row)
    d["policy_results"] = json.loads(d["policy_results"])
    d["clauses"] = json.loads(d["clauses"])
    d["review_id"] = d.pop("id")
    d["risk"] = {
        "score": d.pop("risk_score"),
        "band": d.pop("risk_band"),
        "floor_hit": bool(d.pop("floor_hit")),
    }
    return d


def get_review(review_id: str) -> dict | None:
    conn = _conn()
    row = conn.execute("SELECT * FROM reviews WHERE id = ?", (review_id,)).fetchone()
    conn.close()
    return _row_to_dict(row) if row else None


def list_reviews() -> list[dict]:
    conn = _conn()
    rows = conn.execute(
        """SELECT id, filename, created_at, risk_score, risk_band, floor_hit, status,
                  decided_by, decided_at
           FROM reviews ORDER BY created_at DESC"""
    ).fetchall()
    conn.close()
    return [dict(r) | {"floor_hit": bool(r["floor_hit"])} for r in rows]


def decide_review(review_id: str, decision: str, decided_by: str, notes: str | None) -> dict | None:
    """decision must be 'approved' or 'rejected'."""
    if decision not in ("approved", "rejected"):
        raise ValueError("decision must be 'approved' or 'rejected'")
    conn = _conn()
    cur = conn.execute(
        """UPDATE reviews SET status = ?, decided_by = ?, decided_at = ?, decision_notes = ?
           WHERE id = ? AND status = 'pending_approval'""",
        (decision, decided_by, datetime.now(timezone.utc).isoformat(), notes, review_id),
    )
    conn.commit()
    updated = cur.rowcount
    conn.close()
    if updated == 0:
        return None  # either review_id doesn't exist, or it was already decided
    return get_review(review_id)

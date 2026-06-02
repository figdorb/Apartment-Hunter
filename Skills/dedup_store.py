"""
dedup_store.py — Deduplication Store Skill
===========================================
Maintains a persistent SQLite record of every item that has been processed,
so repeat runs only surface genuinely new results.

STANDALONE — no imports from any other skill file.
Copy this single file anywhere and it works independently.

Supported operations:
    check       — filter a list of records down to only previously-unseen ones
    save        — persist a list of records to the store
    mark_sent   — mark records as having been delivered (e.g. emailed)

Unified interface (same across all skills):
    result = DedupStoreSkill().run(inputs: dict) -> dict
    result always contains {"ok": bool}
"""
import sqlite3
from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path


# ---------------------------------------------------------------------------
# Inline base class — keeps this file fully self-contained
# ---------------------------------------------------------------------------
class Skill(ABC):
    name: str = ""
    description: str = ""
    input_schema: dict = {}
    output_schema: dict = {}

    @abstractmethod
    def run(self, inputs: dict) -> dict: ...

    @staticmethod
    def success(**fields) -> dict:
        return {"ok": True, **fields}

    @staticmethod
    def error(message: str, **extra) -> dict:
        return {"ok": False, "error": message, **extra}


# ---------------------------------------------------------------------------
# Skill implementation
# ---------------------------------------------------------------------------
class DedupStoreSkill(Skill):

    name = "dedup_store"

    description = (
        "Maintains a persistent SQLite deduplication store. "
        "Use 'check' to filter a list of records to only new/unseen ones. "
        "Use 'save' to record new items. "
        "Use 'mark_sent' after delivering results so they are not re-sent."
    )

    input_schema = {
        "type": "object",
        "required": ["operation", "records"],
        "properties": {
            "operation": {
                "type": "string",
                "enum": ["check", "save", "mark_sent"],
                "description": "Which operation to perform.",
            },
            "records": {
                "type": "array",
                "description": "List of record dicts. Each must have an 'id' field.",
                "items": {"type": "object"},
            },
            "db_path": {
                "type": "string",
                "description": "Path to the SQLite database file. Defaults to 'seen_items.db' next to this file.",
            },
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "ok":              {"type": "boolean"},
            "new_records":     {"type": "array",   "description": "Records not previously seen (check only)."},
            "duplicate_count": {"type": "integer", "description": "How many were already seen (check only)."},
            "rows_affected":   {"type": "integer", "description": "Rows written or updated (save/mark_sent)."},
            "error":           {"type": "string"},
        },
    }

    # ------------------------------------------------------------------
    def run(self, inputs: dict) -> dict:
        operation = inputs.get("operation")
        records   = inputs.get("records", [])
        db_path   = inputs.get("db_path") or str(
            Path(__file__).resolve().parent / "seen_items.db"
        )

        if not operation:
            return self.error("'operation' is required: 'check', 'save', or 'mark_sent'.")
        if not isinstance(records, list):
            return self.error("'records' must be a list of dicts.")

        try:
            if operation == "check":
                return self._check(records, db_path)
            elif operation == "save":
                return self._save(records, db_path)
            elif operation == "mark_sent":
                return self._mark_sent(records, db_path)
            else:
                return self.error(f"Unknown operation '{operation}'. Use 'check', 'save', or 'mark_sent'.")
        except Exception as exc:
            return self.error(f"Database error: {exc}")

    def _get_connection(self, db_path: str) -> sqlite3.Connection:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("""
            CREATE TABLE IF NOT EXISTS seen_items (
                id          TEXT PRIMARY KEY,
                url         TEXT,
                title       TEXT,
                price       REAL,
                rooms       REAL,
                source      TEXT,
                scraped_at  TEXT,
                sent        INTEGER DEFAULT 0
            )
        """)
        conn.commit()
        return conn

    def _check(self, records: list, db_path: str) -> dict:
        with self._get_connection(db_path) as conn:
            new_records, duplicate_count = [], 0
            for record in records:
                item_id = record.get("id")
                if not item_id:
                    new_records.append(record)
                    continue
                cur = conn.execute("SELECT 1 FROM seen_items WHERE id = ?", (item_id,))
                if cur.fetchone() is None:
                    new_records.append(record)
                else:
                    duplicate_count += 1
        return self.success(new_records=new_records, duplicate_count=duplicate_count)

    def _save(self, records: list, db_path: str) -> dict:
        with self._get_connection(db_path) as conn:
            now = datetime.now().isoformat()
            for r in records:
                conn.execute(
                    "INSERT OR IGNORE INTO seen_items "
                    "(id, url, title, price, rooms, source, scraped_at, sent) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, 0)",
                    (r.get("id"), r.get("url"), r.get("title"),
                     r.get("price"), r.get("rooms"), r.get("source"), now),
                )
            conn.commit()
        return self.success(rows_affected=len(records))

    def _mark_sent(self, records: list, db_path: str) -> dict:
        ids = [r["id"] for r in records if r.get("id")]
        if not ids:
            return self.success(rows_affected=0)
        with self._get_connection(db_path) as conn:
            placeholders = ",".join("?" for _ in ids)
            conn.execute(f"UPDATE seen_items SET sent = 1 WHERE id IN ({placeholders})", ids)
            conn.commit()
        return self.success(rows_affected=len(ids))


# ---------------------------------------------------------------------------
# CLI test
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import json
    skill = DedupStoreSkill()
    samples = [
        {"id": "test-001", "url": "https://example.com/1", "title": "Item 1", "price": 6000, "rooms": 4, "source": "Test"},
        {"id": "test-002", "url": "https://example.com/2", "title": "Item 2", "price": 7000, "rooms": 3, "source": "Test"},
    ]
    print("SAVE:", json.dumps(skill.run({"operation": "save", "records": samples}), indent=2))
    print("CHECK:", json.dumps(skill.run({"operation": "check", "records": samples}), indent=2))
    print("MARK_SENT:", json.dumps(skill.run({"operation": "mark_sent", "records": samples}), indent=2))

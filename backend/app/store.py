"""
Lightweight SQLite persistence for the audit trail:
  - query_log:  every advisory served (intent, verdict, latency, language) for analytics
  - feedback:   stakeholder ratings on advisories (usability evaluation outcome)
  - bulletins:  human-in-the-loop authority bulletins (draft -> approved / rejected)
"""
import json
import os
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional

from app.config import get_settings

_SCHEMA = """
CREATE TABLE IF NOT EXISTS query_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    session_id TEXT,
    query TEXT,
    persona TEXT,
    region TEXT,
    harbor TEXT,
    vessel_class TEXT,
    language TEXT,
    intent TEXT,
    verdict TEXT,
    latency_ms REAL,
    llm_used INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    session_id TEXT,
    query TEXT,
    persona TEXT,
    rating INTEGER NOT NULL,
    comment TEXT
);
CREATE TABLE IF NOT EXISTS bulletins (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_ts REAL NOT NULL,
    updated_ts REAL NOT NULL,
    region TEXT,
    harbor TEXT,
    vessel_class TEXT,
    verdict TEXT,
    title TEXT,
    body TEXT,
    alerts_json TEXT,
    status TEXT NOT NULL DEFAULT 'DRAFT',
    officer TEXT,
    note TEXT
);
"""


class AuditStore:
    def __init__(self, path: str) -> None:
        self.path = path
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self._lock = threading.Lock()
        with self._conn() as c:
            c.executescript(_SCHEMA)

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    # ---------- query log ----------
    def log_query(self, **row: Any) -> None:
        cols = ["session_id", "query", "persona", "region", "harbor", "vessel_class", "language", "intent", "verdict", "latency_ms", "llm_used"]
        values = [row.get(c) for c in cols]
        with self._lock, self._conn() as c:
            c.execute(
                f"INSERT INTO query_log (ts, {', '.join(cols)}) VALUES (?, {', '.join('?' for _ in cols)})",
                [time.time(), *values],
            )

    # ---------- feedback ----------
    def add_feedback(self, session_id: Optional[str], query: str, persona: str, rating: int, comment: str = "") -> int:
        with self._lock, self._conn() as c:
            cur = c.execute(
                "INSERT INTO feedback (ts, session_id, query, persona, rating, comment) VALUES (?, ?, ?, ?, ?, ?)",
                (time.time(), session_id, query, persona, rating, comment),
            )
            return int(cur.lastrowid)

    # ---------- bulletins ----------
    def create_bulletin(self, data: Dict[str, Any]) -> Dict[str, Any]:
        now = time.time()
        with self._lock, self._conn() as c:
            cur = c.execute(
                "INSERT INTO bulletins (created_ts, updated_ts, region, harbor, vessel_class, verdict, title, body, alerts_json, status) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'DRAFT')",
                (
                    now, now, data.get("region"), data.get("harbor"), data.get("vessel_class"), data.get("verdict"),
                    data.get("title"), data.get("body"), json.dumps(data.get("alerts", [])),
                ),
            )
            bid = int(cur.lastrowid)
        return self.get_bulletin(bid)  # type: ignore[return-value]

    def get_bulletin(self, bid: int) -> Optional[Dict[str, Any]]:
        with self._conn() as c:
            r = c.execute("SELECT * FROM bulletins WHERE id = ?", (bid,)).fetchone()
        return self._bulletin_row(r) if r else None

    def list_bulletins(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._conn() as c:
            rows = c.execute("SELECT * FROM bulletins ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [self._bulletin_row(r) for r in rows]

    def decide_bulletin(self, bid: int, status: str, officer: str, note: str = "", body: Optional[str] = None) -> Optional[Dict[str, Any]]:
        with self._lock, self._conn() as c:
            if body is not None:
                c.execute(
                    "UPDATE bulletins SET status = ?, officer = ?, note = ?, body = ?, updated_ts = ? WHERE id = ?",
                    (status, officer, note, body, time.time(), bid),
                )
            else:
                c.execute(
                    "UPDATE bulletins SET status = ?, officer = ?, note = ?, updated_ts = ? WHERE id = ?",
                    (status, officer, note, time.time(), bid),
                )
        return self.get_bulletin(bid)

    @staticmethod
    def _bulletin_row(r: sqlite3.Row) -> Dict[str, Any]:
        d = dict(r)
        d["alerts"] = json.loads(d.pop("alerts_json") or "[]")
        return d

    # ---------- analytics ----------
    def stats(self) -> Dict[str, Any]:
        with self._conn() as c:
            total = c.execute("SELECT COUNT(*) FROM query_log").fetchone()[0]
            avg_latency = c.execute("SELECT AVG(latency_ms) FROM query_log").fetchone()[0] or 0.0

            def group(col: str) -> Dict[str, int]:
                return {
                    (r[0] or "unknown"): r[1]
                    for r in c.execute(f"SELECT {col}, COUNT(*) FROM query_log GROUP BY {col} ORDER BY 2 DESC").fetchall()
                }

            fb = c.execute("SELECT COUNT(*), AVG(rating), SUM(CASE WHEN rating > 0 THEN 1 ELSE 0 END) FROM feedback").fetchone()
            recent_fb = [dict(r) for r in c.execute(
                "SELECT ts, persona, rating, comment, query FROM feedback ORDER BY id DESC LIMIT 8"
            ).fetchall()]
            b = c.execute(
                "SELECT COUNT(*), SUM(CASE WHEN status='APPROVED' THEN 1 ELSE 0 END), "
                "SUM(CASE WHEN status='DRAFT' THEN 1 ELSE 0 END) FROM bulletins"
            ).fetchone()
            recent = [dict(r) for r in c.execute(
                "SELECT ts, query, persona, harbor, intent, verdict, language, latency_ms FROM query_log ORDER BY id DESC LIMIT 12"
            ).fetchall()]
            by_intent, by_verdict, by_language, by_persona, by_region = (
                group("intent"), group("verdict"), group("language"), group("persona"), group("region"),
            )

        fb_count = fb[0] or 0
        return {
            "total_queries": total,
            "avg_latency_ms": round(avg_latency, 1),
            "by_intent": by_intent,
            "by_verdict": by_verdict,
            "by_language": by_language,
            "by_persona": by_persona,
            "by_region": by_region,
            "feedback": {
                "count": fb_count,
                "helpful_pct": round(100.0 * (fb[2] or 0) / fb_count, 1) if fb_count else None,
                "recent": recent_fb,
            },
            "bulletins": {"total": b[0] or 0, "approved": b[1] or 0, "pending": b[2] or 0},
            "recent_queries": recent,
        }


_default_db = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "orca_audit.db")
audit_store = AuditStore(get_settings().database_path or _default_db)

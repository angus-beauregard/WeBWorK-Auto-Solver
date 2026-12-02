from __future__ import annotations
import sqlite3
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS assignments(url TEXT PRIMARY KEY, name TEXT, status TEXT, due_raw TEXT, due_iso TEXT,
  first_seen TEXT, announced INTEGER DEFAULT 0, baseline INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS questions(url TEXT PRIMARY KEY, assignment_url TEXT, name TEXT, qtype TEXT,
  attempts_used INTEGER, attempts_remaining INTEGER, score_pct INTEGER, updated TEXT);
CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY AUTOINCREMENT, question_url TEXT, ts TEXT, kind TEXT, answers TEXT, result TEXT);
CREATE TABLE IF NOT EXISTS spend(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, model TEXT, tokens INTEGER, usd REAL, assignment_url TEXT);
CREATE TABLE IF NOT EXISTS format_notes(key TEXT PRIMARY KEY, note TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS auto_attempts(
  url TEXT NOT NULL, fingerprint TEXT NOT NULL, answers TEXT NOT NULL, status TEXT NOT NULL,
  PRIMARY KEY(url, fingerprint, answers)
);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class DB:
    def __init__(self, path):
        self.c = sqlite3.connect(str(path))
        self.c.row_factory = sqlite3.Row
        self.c.executescript(SCHEMA)

    def sync_assignments(self, sets: list[dict]) -> list[dict]:
        """Upsert; return open assignments not seen before. First ever sync (empty DB) marks nothing as 'baseline'
        so all currently open assignments are treated as new (scope: ALL open)."""
        new = []
        for s in sets:
            row = self.c.execute("SELECT url FROM assignments WHERE url=?", (s["url"],)).fetchone()
            if row is None:
                self.c.execute("INSERT INTO assignments(url,name,status,due_raw,due_iso,first_seen) VALUES(?,?,?,?,?,?)",
                               (s["url"], s["name"], s["status"], s["due_raw"], s["due_iso"], now()))
            else:
                self.c.execute("UPDATE assignments SET status=?, due_raw=?, due_iso=?, name=? WHERE url=?",
                               (s["status"], s["due_raw"], s["due_iso"], s["name"], s["url"]))
        self.c.commit()
        for r in self.c.execute("SELECT * FROM assignments WHERE status='open' AND announced=0"):
            new.append(dict(r))
        return new

    def mark_announced(self, url: str) -> None:
        self.c.execute("UPDATE assignments SET announced=1 WHERE url=?", (url,))
        self.c.commit()

    def upsert_question(self, assignment_url: str, q: dict, qtype: str | None = None) -> None:
        self.c.execute("""INSERT INTO questions(url,assignment_url,name,qtype,attempts_used,attempts_remaining,score_pct,updated)
            VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(url) DO UPDATE SET attempts_used=excluded.attempts_used,
            attempts_remaining=excluded.attempts_remaining, score_pct=excluded.score_pct, updated=excluded.updated,
            qtype=COALESCE(excluded.qtype, qtype)""",
                       (q["url"], assignment_url, q["name"], qtype, q.get("attempts_used"),
                        q.get("attempts_remaining"), q.get("score_pct"), now()))
        self.c.commit()

    def questions(self, assignment_url: str) -> list[dict]:
        return [dict(r) for r in self.c.execute("SELECT * FROM questions WHERE assignment_url=? ORDER BY url", (assignment_url,))]

    def record_spend(self, model, tokens, usd, assignment_url=None) -> None:
        self.c.execute("INSERT INTO spend(ts,model,tokens,usd,assignment_url) VALUES(?,?,?,?,?)", (now(), model, tokens, usd, assignment_url))
        self.c.commit()

    def month_spend(self) -> float:
        ym = datetime.now(timezone.utc).strftime("%Y-%m")
        r = self.c.execute("SELECT COALESCE(SUM(usd),0) FROM spend WHERE ts LIKE ?", (ym + "%",)).fetchone()
        return float(r[0])

    def get_meta(self, key, default=None):
        r = self.c.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return r[0] if r else default

    def set_meta(self, key, value) -> None:
        self.c.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))
        self.c.commit()


    def set_note(self, key: str, note: str) -> None:
        self.c.execute("INSERT OR REPLACE INTO format_notes(key,note,updated) VALUES(?,?,?)", (key, note, now()))
        self.c.commit()

    def notes(self) -> dict:
        return {r[0]: r[1] for r in self.c.execute("SELECT key,note FROM format_notes ORDER BY key")}

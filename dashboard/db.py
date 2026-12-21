"""SQLite persistence for the dashboard."""
from __future__ import annotations

import json
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "news.db"


def utc_now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_conn():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS articles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    summary TEXT DEFAULT '',
    publisher TEXT DEFAULT '',
    source_id TEXT DEFAULT '',
    category TEXT DEFAULT '',
    section TEXT DEFAULT '',
    authority REAL DEFAULT 4.5,
    published_ts REAL NOT NULL,
    published_at TEXT DEFAULT '',
    fetched_at TEXT DEFAULT '',
    topic TEXT DEFAULT '',
    topics_json TEXT DEFAULT '[]',
    entities_json TEXT DEFAULT '[]',
    cues_json TEXT DEFAULT '[]',
    noise_json TEXT DEFAULT '[]',
    dup_of INTEGER DEFAULT NULL,
    also_sources TEXT DEFAULT '',
    created_at TEXT DEFAULT '',
    updated_at TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_articles_pub ON articles(published_ts);
CREATE INDEX IF NOT EXISTS idx_articles_dup ON articles(dup_of);

CREATE TABLE IF NOT EXISTS scores (
    article_id INTEGER NOT NULL,
    exam TEXT NOT NULL,
    score REAL NOT NULL,
    band TEXT NOT NULL,
    raw_score REAL NOT NULL,
    breakdown_json TEXT NOT NULL,
    updated_at TEXT DEFAULT '',
    PRIMARY KEY (article_id, exam)
);
CREATE INDEX IF NOT EXISTS idx_scores_exam ON scores(exam, score);

CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    trigger TEXT DEFAULT '',
    started_at TEXT DEFAULT '',
    finished_at TEXT DEFAULT '',
    status TEXT DEFAULT 'running',
    total_fetched INTEGER DEFAULT 0,
    new_items INTEGER DEFAULT 0,
    total_sources INTEGER DEFAULT 0,
    ok_sources INTEGER DEFAULT 0,
    error_sources INTEGER DEFAULT 0,
    duration_s REAL DEFAULT 0,
    error_summary TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS fetch_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT DEFAULT '',
    source_id TEXT DEFAULT '',
    source_name TEXT DEFAULT '',
    status TEXT DEFAULT '',
    item_count INTEGER DEFAULT 0,
    new_count INTEGER DEFAULT 0,
    error TEXT DEFAULT '',
    duration_s REAL DEFAULT 0,
    fetched_at TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_fetch_log_run ON fetch_log(run_id);
CREATE INDEX IF NOT EXISTS idx_fetch_log_source ON fetch_log(source_id);

CREATE TABLE IF NOT EXISTS meta (
    k TEXT PRIMARY KEY,
    v TEXT
);
"""


def init_db():
    conn = get_conn()
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def _now():
    return utc_now_iso()


# ---------------------------------------------------------------------------
# Runs / fetch logs
# ---------------------------------------------------------------------------
def start_run(run_id, trigger):
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO runs(id, trigger, started_at, status) VALUES(?,?,?,?)",
            (run_id, trigger, _now(), "running"),
        )
        conn.commit()
    finally:
        conn.close()


def finish_run(run_id, status, total_fetched, new_items, total_sources, ok_sources, error_sources, duration_s, error_summary=""):
    conn = get_conn()
    try:
        conn.execute(
            """UPDATE runs SET finished_at=?, status=?, total_fetched=?, new_items=?,
               total_sources=?, ok_sources=?, error_sources=?, duration_s=?, error_summary=?
               WHERE id=?""",
            (_now(), status, total_fetched, new_items, total_sources, ok_sources, error_sources,
             round(duration_s, 2), error_summary[:500], run_id),
        )
        conn.commit()
    finally:
        conn.close()


def add_fetch_logs(run_id, logs):
    now = _now()
    conn = get_conn()
    try:
        conn.executemany(
            """INSERT INTO fetch_log(run_id, source_id, source_name, status, item_count, new_count, error, duration_s, fetched_at)
               VALUES(?,?,?,?,?,?,?,?,?)""",
            [
                (run_id, l.get("source_id", ""), l.get("source_name", ""), l.get("status", ""),
                 int(l.get("item_count", 0)), int(l.get("new_count", 0)), str(l.get("error", ""))[:300],
                 float(l.get("duration_s", 0.0)), now)
                for l in logs
            ],
        )
        conn.commit()
    finally:
        conn.close()


def get_last_run():
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM runs ORDER BY started_at DESC LIMIT 1").fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_running_run():
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM runs WHERE status='running' ORDER BY started_at DESC LIMIT 1").fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def mark_stale_runs_failed():
    conn = get_conn()
    try:
        conn.execute(
            "UPDATE runs SET status='failed', error_summary='server restarted during collection' WHERE status='running'"
        )
        conn.commit()
    finally:
        conn.close()


def get_source_health():
    """Latest fetch log per source."""
    conn = get_conn()
    try:
        rows = conn.execute(
            """SELECT f.* FROM fetch_log f
               JOIN (SELECT source_id, MAX(id) AS mid FROM fetch_log GROUP BY source_id) x
                 ON f.id = x.mid
               ORDER BY f.source_name COLLATE NOCASE"""
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_recent_runs(limit=8):
    conn = get_conn()
    try:
        rows = conn.execute("SELECT * FROM runs ORDER BY started_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Articles
# ---------------------------------------------------------------------------
def existing_urls(urls):
    """Return the subset of URLs already stored."""
    if not urls:
        return set()
    urls = list(set(urls))
    conn = get_conn()
    out = set()
    try:
        for i in range(0, len(urls), 400):
            chunk = urls[i:i + 400]
            q = "SELECT url FROM articles WHERE url IN (%s)" % ",".join("?" * len(chunk))
            out.update(r[0] for r in conn.execute(q, chunk).fetchall())
        return out
    finally:
        conn.close()


def get_run(run_id):
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def upsert_articles(items):
    """Insert/update raw articles. Returns number of genuinely new URLs."""
    if not items:
        return 0
    now_iso = utc_now_iso()
    conn = get_conn()
    try:
        urls = [it["url"] for it in items]
        existing = set()
        for i in range(0, len(urls), 400):
            chunk = urls[i:i + 400]
            q = "SELECT url FROM articles WHERE url IN (%s)" % ",".join("?" * len(chunk))
            existing.update(r[0] for r in conn.execute(q, chunk).fetchall())
        new_count = sum(1 for u in set(urls) if u not in existing)
        conn.executemany(
            """INSERT INTO articles
               (url, title, summary, publisher, source_id, category, section, authority,
                published_ts, published_at, fetched_at, created_at, updated_at)
               VALUES(:url, :title, :summary, :publisher, :source_id, :category, :section, :authority,
                      :published_ts, :published_at, :fetched_at, :fetched_at, :fetched_at)
               ON CONFLICT(url) DO UPDATE SET
                 title = excluded.title,
                 summary = CASE WHEN length(COALESCE(excluded.summary,'')) > length(COALESCE(articles.summary,''))
                                THEN excluded.summary ELSE articles.summary END,
                 category = CASE WHEN COALESCE(articles.category,'')='' THEN excluded.category ELSE articles.category END,
                 authority = MAX(articles.authority, excluded.authority),
                 published_ts = CASE WHEN COALESCE(articles.published_ts,0)=0 THEN excluded.published_ts ELSE articles.published_ts END,
                 updated_at = excluded.updated_at""",
            [
                {
                    "url": it["url"],
                    "title": it["title"][:500],
                    "summary": (it.get("summary") or "")[:900],
                    "publisher": (it.get("publisher") or "")[:120],
                    "source_id": (it.get("source_id") or "")[:60],
                    "category": (it.get("category") or "")[:60],
                    "section": (it.get("section") or "")[:60],
                    "authority": float(it.get("authority") or 4.5),
                    "published_ts": float(it.get("published_ts") or time.time()),
                    "published_at": it.get("published_at") or "",
                    "fetched_at": it.get("fetched_at") or now_iso,
                }
                for it in items
            ],
        )
        conn.commit()
        return new_count
    finally:
        conn.close()


def get_active_articles(cutoff_ts):
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM articles WHERE published_ts >= ? ORDER BY published_ts DESC", (cutoff_ts,)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def apply_dedupe(assignments):
    """assignments: list of (dup_of, also_sources, article_id)."""
    if not assignments:
        return
    conn = get_conn()
    try:
        conn.executemany(
            "UPDATE articles SET dup_of=?, also_sources=? WHERE id=?",
            assignments,
        )
        conn.commit()
    finally:
        conn.close()


def save_scorage(feature_updates, score_rows):
    """Replace scores for current representatives and store extracted features.
    feature_updates: list of (topic, topics_json, entities_json, cues_json, noise_json, id)
    score_rows: list of (article_id, exam, score, band, raw_score, breakdown_json, updated_at)
    """
    now = utc_now_iso()
    conn = get_conn()
    try:
        conn.execute("DELETE FROM scores")
        if feature_updates:
            conn.executemany(
                """UPDATE articles SET topic=?, topics_json=?, entities_json=?, cues_json=?, noise_json=? WHERE id=?""",
                feature_updates,
            )
        if score_rows:
            conn.executemany(
                """INSERT INTO scores(article_id, exam, score, band, raw_score, breakdown_json, updated_at)
                   VALUES(?,?,?,?,?,?,?)""",
                [tuple(r) + (now,) for r in score_rows],
            )
        conn.commit()
    finally:
        conn.close()


def prune_old(days=30):
    cutoff = time.time() - days * 86400
    conn = get_conn()
    try:
        conn.execute("DELETE FROM articles WHERE published_ts < ?", (cutoff,))
        conn.execute("DELETE FROM fetch_log WHERE fetched_at < ?", (datetime.fromtimestamp(cutoff, timezone.utc).isoformat(timespec="seconds"),))
        conn.execute(
            "DELETE FROM runs WHERE id NOT IN (SELECT id FROM runs ORDER BY started_at DESC LIMIT 200)"
        )
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Queries used by the API
# ---------------------------------------------------------------------------
def query_articles(exam, q="", topic="", source="", min_score=None, max_score=None, include_archive=False,
                   sort="priority", limit=40, offset=0, hours=0, now_ts=None):
    now_ts = now_ts or time.time()
    where = ["s.exam = ?", "a.dup_of IS NULL"]
    params = [exam]
    if hours and int(hours) > 0:
        where.append("a.published_ts >= ?")
        params.append(now_ts - int(hours) * 3600)
    if min_score is not None:
        where.append("s.score >= ?")
        params.append(float(min_score))
    elif not include_archive:
        where.append("s.score >= 26")
    if max_score is not None:
        where.append("s.score < ?")
        params.append(float(max_score))
    if topic:
        where.append("a.topic = ?")
        params.append(topic)
    if source:
        where.append("a.publisher = ?")
        params.append(source)
    if q:
        where.append("(a.title LIKE ? OR a.summary LIKE ? OR a.entities_json LIKE ?)")
        like = f"%{q}%"
        params.extend([like, like, like])
    where_sql = " AND ".join(where)
    order_sql = "s.score DESC, a.published_ts DESC" if sort == "priority" else "a.published_ts DESC, s.score DESC"
    conn = get_conn()
    try:
        total = conn.execute(
            f"SELECT COUNT(*) FROM scores s JOIN articles a ON a.id = s.article_id WHERE {where_sql}",
            params,
        ).fetchone()[0]
        rows = conn.execute(
            f"""SELECT a.*, s.score, s.band, s.raw_score, s.breakdown_json
                FROM scores s JOIN articles a ON a.id = s.article_id
                WHERE {where_sql}
                ORDER BY {order_sql}
                LIMIT ? OFFSET ?""",
            params + [int(limit), int(offset)],
        ).fetchall()
        return total, [dict(r) for r in rows]
    finally:
        conn.close()


def query_top_articles(exam, limit=5, min_hours=0, max_hours=72, now_ts=None, min_score=0.0):
    now_ts = now_ts or time.time()
    lo = now_ts - max_hours * 3600 if max_hours else 0
    hi = now_ts - min_hours * 3600 if min_hours else now_ts + 86400
    conn = get_conn()
    try:
        rows = conn.execute(
            """SELECT a.*, s.score, s.band, s.raw_score, s.breakdown_json
               FROM scores s JOIN articles a ON a.id = s.article_id
               WHERE s.exam = ? AND a.dup_of IS NULL AND a.published_ts >= ? AND a.published_ts <= ?
                 AND s.score >= ?
               ORDER BY s.score DESC, a.published_ts DESC LIMIT ?""",
            (exam, lo, hi, float(min_score), int(limit)),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def counts_by_exam(exam, now_ts=None, hours=168):
    now_ts = now_ts or time.time()
    cutoff = now_ts - hours * 3600
    conn = get_conn()
    try:
        row = conn.execute(
            """SELECT COUNT(*) AS active,
                      SUM(CASE WHEN s.score >= 72 THEN 1 ELSE 0 END) AS must_read,
                      SUM(CASE WHEN s.score >= 55 THEN 1 ELSE 0 END) AS high_plus,
                      SUM(CASE WHEN s.score >= 26 THEN 1 ELSE 0 END) AS eligible,
                      SUM(CASE WHEN a.published_ts >= ? THEN CASE WHEN s.score >= 72 THEN 1 ELSE 0 END ELSE 0 END) AS must_read_24h,
                      ROUND(AVG(s.score), 1) AS avg_score,
                      MAX(s.score) AS top_score
               FROM scores s JOIN articles a ON a.id = s.article_id
               WHERE s.exam = ? AND a.dup_of IS NULL AND a.published_ts >= ?""",
            (now_ts - 24 * 3600, exam, cutoff),
        ).fetchone()
        d = dict(row) if row else {}
        fresh = conn.execute(
            """SELECT COUNT(*) FROM scores s JOIN articles a ON a.id = s.article_id
               WHERE s.exam = ? AND a.dup_of IS NULL AND a.published_ts >= ? AND s.score >= 26""",
            (exam, now_ts - 24 * 3600),
        ).fetchone()[0]
        d["fresh_24h"] = fresh
        return d
    finally:
        conn.close()


def topic_distribution(exam, hours=72, now_ts=None, limit=12):
    now_ts = now_ts or time.time()
    cutoff = now_ts - hours * 3600
    conn = get_conn()
    try:
        rows = conn.execute(
            """SELECT a.topic AS topic, COUNT(*) AS n, ROUND(AVG(s.score), 1) AS avg_score,
                      SUM(CASE WHEN s.score >= 55 THEN 1 ELSE 0 END) AS high
               FROM scores s JOIN articles a ON a.id = s.article_id
               WHERE s.exam = ? AND a.dup_of IS NULL AND a.published_ts >= ? AND s.score >= 26
               GROUP BY a.topic ORDER BY n DESC, avg_score DESC LIMIT ?""",
            (exam, cutoff, int(limit)),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def available_filters(exam, now_ts=None, hours=168):
    now_ts = now_ts or time.time()
    cutoff = now_ts - hours * 3600
    conn = get_conn()
    try:
        topics = [r[0] for r in conn.execute(
            """SELECT DISTINCT a.topic FROM scores s JOIN articles a ON a.id = s.article_id
               WHERE s.exam=? AND a.dup_of IS NULL AND a.published_ts>=? AND s.score>=26 AND a.topic<>'' ORDER BY a.topic""",
            (exam, cutoff),
        ).fetchall()]
        sources = sorted({r[0] for r in conn.execute(
            """SELECT DISTINCT a.publisher FROM scores s JOIN articles a ON a.id = s.article_id
               WHERE s.exam=? AND a.dup_of IS NULL AND a.published_ts>=? AND s.score>=26 AND a.publisher<>''
               ORDER BY a.publisher""",
            (exam, cutoff),
        ).fetchall()})
        return topics, sources
    finally:
        conn.close()


def latest_articles_count(now_ts=None):
    now_ts = now_ts or time.time()
    conn = get_conn()
    try:
        row = conn.execute(
            """SELECT COUNT(*) AS reps, COUNT(DISTINCT a.publisher) AS publishers,
                      SUM(CASE WHEN a.published_ts >= ? THEN 1 ELSE 0 END) AS fresh24
               FROM articles a WHERE a.dup_of IS NULL AND a.published_ts >= ?""",
            (now_ts - 24 * 3600, now_ts - 14 * 86400),
        ).fetchone()
        return dict(row) if row else {}
    finally:
        conn.close()

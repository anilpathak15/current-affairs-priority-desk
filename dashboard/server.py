"""Local Flask server for the Current Affairs Priority Desk.

Serves the single-page dashboard from ``static/`` and a small JSON API:

  GET  /api/config            exam metadata + scheduler config
  GET  /api/overview?exam=    stats, PYQ lens snapshot, top picks, filters, source health
  GET  /api/articles?exam=    filtered / paginated ranked list
  GET  /api/top?exam=         top picks only
  GET  /api/stats             global database + run summary
  GET  /api/sources           per-source fetch health
  GET  /api/refresh/status    collection state + last run
  POST /api/refresh           trigger a background collection

Run with:  python dashboard/server.py            (http://127.0.0.1:5050)
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

import collector
import db
import ranker
import sources as source_defs

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

REFRESH_MINUTES = int(os.environ.get("CA_REFRESH_MINUTES", "30"))
STARTUP_STALE_MINUTES = 8
MANUAL_COOLDOWN_S = 8

log = logging.getLogger("server")

app = Flask(__name__, static_folder=str(STATIC_DIR), static_url_path="/static")
app.config["JSON_SORT_KEYS"] = False

_BAND_MIN = {
    "must": 72,
    "high": 55,
    "medium": 40,
    "low": 26,
}

_stop_event = threading.Event()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _json_loads(value, default):
    if not value:
        return default
    try:
        return json.loads(value)
    except Exception:  # noqa: BLE001
        return default


def serialize_article(row):
    breakdown = _json_loads(row.get("breakdown_json"), {})
    publisher = row.get("publisher") or ""
    also = [s.strip() for s in (row.get("also_sources") or "").split(",") if s.strip() and s.strip() != publisher]
    return {
        "id": row["id"],
        "title": row["title"],
        "url": row["url"],
        "summary": row.get("summary") or "",
        "publisher": row.get("publisher") or "",
        "source_id": row.get("source_id") or "",
        "category": row.get("category") or "",
        "section": row.get("section") or "",
        "authority": row.get("authority"),
        "published_ts": row.get("published_ts"),
        "published_at": row.get("published_at") or "",
        "topic": row.get("topic") or "",
        "topics": _json_loads(row.get("topics_json"), []),
        "entities": _json_loads(row.get("entities_json"), []),
        "cues": _json_loads(row.get("cues_json"), []),
        "noise": _json_loads(row.get("noise_json"), []),
        "also_sources": also,
        "score": row.get("score"),
        "band": row.get("band"),
        "raw_score": row.get("raw_score"),
        "breakdown": breakdown,
    }


def _source_health_payload():
    latest = {l["source_id"]: l for l in db.get_source_health()}
    configured = list(source_defs.SOURCES) + [source_defs.WIKI_SOURCE]
    out = []
    for src in configured:
        l = latest.get(src["id"])
        out.append(
            {
                "id": src["id"],
                "name": src["name"],
                "kind": src.get("kind"),
                "publisher": src.get("publisher"),
                "category": src.get("category"),
                "url": src.get("url") or "https://en.wikipedia.org/wiki/Portal:Current_events",
                "status": l["status"] if l else "pending",
                "item_count": l["item_count"] if l else 0,
                "new_count": l["new_count"] if l else 0,
                "error": l["error"] if l else "",
                "duration_s": l["duration_s"] if l else 0,
                "fetched_at": l["fetched_at"] if l else "",
            }
        )
    ok = sum(1 for s in out if s["status"] in ("ok", "empty") and s["status"] != "pending")
    return out, {"total": len(out), "ok": ok, "errors": sum(1 for s in out if s["status"] == "error")}


def _parse_exam(value):
    exam = (value or "cgl").strip().lower()
    return exam if exam in ranker.EXAMS else None


@app.after_request
def _no_cache_api(resp):
    if request.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


# ---------------------------------------------------------------------------
# Routes: static
# ---------------------------------------------------------------------------
@app.get("/")
def index():
    return send_from_directory(str(STATIC_DIR), "index.html")


@app.get("/favicon.ico")
def favicon():
    return ("", 204)


# ---------------------------------------------------------------------------
# Routes: API
# ---------------------------------------------------------------------------
@app.get("/api/config")
def api_config():
    exams = []
    for key in ranker.EXAM_ORDER:
        m = ranker.EXAMS[key]
        exams.append({k: m[k] for k in (
            "key", "label", "short", "subtitle", "tagline", "color", "group", "phase",
            "papers", "gk", "ca", "share", "cycles", "coverage_note", "strategy",
        )})
    return jsonify(
        {
            "exams": exams,
            "exam_order": ranker.EXAM_ORDER,
            "refresh_minutes": REFRESH_MINUTES,
            "generated_at": db.utc_now_iso(),
            "collection": collector.collection_state(),
            "last_run": db.get_last_run(),
        }
    )


@app.get("/api/overview")
def api_overview():
    exam = _parse_exam(request.args.get("exam"))
    if not exam:
        return jsonify({"error": "unknown exam"}), 400
    try:
        hours = int(request.args.get("hours", 168))
    except ValueError:
        hours = 168
    hours = max(1, min(hours, 14 * 24))
    now_ts = time.time()

    snapshot = ranker.profile_snapshot(exam)
    stats = db.counts_by_exam(exam, now_ts=now_ts, hours=hours)
    stats["window_hours"] = hours
    top_rows = db.query_top_articles(exam, limit=5, min_hours=0, max_hours=hours, now_ts=now_ts, min_score=26)
    topics = db.topic_distribution(exam, hours=hours, now_ts=now_ts, limit=14)
    filter_topics, filter_sources = db.available_filters(exam, now_ts=now_ts, hours=hours)

    # 7-day weight for filter dropdowns even if a shorter window is passed
    if hours < 168:
        f_topics, f_sources = db.available_filters(exam, now_ts=now_ts, hours=168)
        filter_topics = sorted(set(filter_topics) | set(f_topics))
        filter_sources = sorted(set(filter_sources) | set(f_sources))

    sources, health = _source_health_payload()
    global_counts = db.latest_articles_count(now_ts)
    last_run = db.get_last_run()

    return jsonify(
        {
            "exam": exam,
            "generated_at": db.utc_now_iso(),
            "window_hours": hours,
            "meta": snapshot["meta"],
            "snapshot": snapshot,
            "stats": stats,
            "global": global_counts,
            "top": [serialize_article(r) for r in top_rows],
            "topics": topics,
            "filters": {"topics": filter_topics, "sources": filter_sources},
            "sources": sources,
            "source_health": health,
            "last_run": last_run,
            "collection": collector.collection_state(),
            "refresh_minutes": REFRESH_MINUTES,
        }
    )


@app.get("/api/articles")
def api_articles():
    exam = _parse_exam(request.args.get("exam"))
    if not exam:
        return jsonify({"error": "unknown exam"}), 400
    q = (request.args.get("q") or "").strip()[:120]
    topic = (request.args.get("topic") or "").strip()
    source = (request.args.get("source") or "").strip()
    band = (request.args.get("band") or "").strip().lower()
    sort = "latest" if (request.args.get("sort") or "").lower() == "latest" else "priority"
    archive = (request.args.get("archive") or "").lower() in ("1", "true", "yes")
    try:
        hours = int(request.args.get("hours", 0))
    except ValueError:
        hours = 0
    try:
        limit = int(request.args.get("limit", 30))
    except ValueError:
        limit = 30
    try:
        offset = int(request.args.get("offset", 0))
    except ValueError:
        offset = 0
    limit = max(1, min(limit, 100))
    offset = max(0, offset)
    hours = max(0, min(hours, 14 * 24))

    band_ranges = {"must": (72, None), "high": (55, 72), "medium": (40, 55), "low": (26, 40)}
    min_score, max_score = None, None
    include_archive = archive
    if band in band_ranges:
        min_score, max_score = band_ranges[band]
    elif band == "all":
        include_archive = True

    total, rows = db.query_articles(
        exam,
        q=q,
        topic=topic,
        source=source,
        min_score=min_score,
        max_score=max_score,
        include_archive=include_archive,
        sort=sort,
        limit=limit,
        offset=offset,
        hours=hours,
        now_ts=time.time(),
    )
    items = [serialize_article(r) for r in rows]

    return jsonify(
        {
            "exam": exam,
            "total": int(total),
            "count": len(items),
            "limit": limit,
            "offset": offset,
            "sort": sort,
            "filters": {"q": q, "topic": topic, "source": source, "band": band, "hours": hours},
            "items": items,
            "generated_at": db.utc_now_iso(),
        }
    )


@app.get("/api/top")
def api_top():
    exam = _parse_exam(request.args.get("exam"))
    if not exam:
        return jsonify({"error": "unknown exam"}), 400
    try:
        limit = max(1, min(int(request.args.get("limit", 5)), 20))
    except ValueError:
        limit = 5
    try:
        hours = max(1, min(int(request.args.get("hours", 168)), 14 * 24))
    except ValueError:
        hours = 168
    rows = db.query_top_articles(exam, limit=limit, min_hours=0, max_hours=hours, min_score=26)
    return jsonify({"exam": exam, "items": [serialize_article(r) for r in rows], "window_hours": hours})


@app.get("/api/stats")
def api_stats():
    now_ts = time.time()
    last_run = db.get_last_run()
    sources, health = _source_health_payload()
    by_exam = {}
    for exam in ranker.EXAM_ORDER:
        by_exam[exam] = db.counts_by_exam(exam, now_ts=now_ts, hours=168)
    return jsonify(
        {
            "generated_at": db.utc_now_iso(),
            "global": db.latest_articles_count(now_ts),
            "by_exam": by_exam,
            "last_run": last_run,
            "runs": db.get_recent_runs(8),
            "source_health": health,
            "collection": collector.collection_state(),
        }
    )


@app.get("/api/sources")
def api_sources():
    sources, health = _source_health_payload()
    return jsonify({"sources": sources, "health": health, "generated_at": db.utc_now_iso()})


@app.get("/api/refresh/status")
def api_refresh_status():
    return jsonify(
        {
            "collection": collector.collection_state(),
            "last_run": db.get_last_run(),
            "refresh_minutes": REFRESH_MINUTES,
            "server_time": db.utc_now_iso(),
        }
    )


@app.post("/api/refresh")
def api_refresh():
    if collector.is_running():
        return (
            jsonify(
                {
                    "started": False,
                    "reason": "already_running",
                    "message": "A collection run is already in progress.",
                    "collection": collector.collection_state(),
                    "last_run": db.get_last_run(),
                }
            ),
            409,
        )
    last = db.get_last_run()
    if last and last.get("finished_at"):
        try:
            age = time.time() - datetime.fromisoformat(last["finished_at"]).timestamp()
        except Exception:  # noqa: BLE001
            age = 999.0
        if age < MANUAL_COOLDOWN_S:
            return (
                jsonify(
                    {
                        "started": False,
                        "reason": "cooldown",
                        "message": "Feeds were refreshed moments ago. Try again in a few seconds.",
                        "retry_after": round(MANUAL_COOLDOWN_S - age, 1),
                        "last_run": last,
                    }
                ),
                429,
            )
    started, _ = collector.start_collection_async("manual")
    return (
        jsonify(
            {
                "started": started,
                "message": "Refresh started." if started else "A collection run is already in progress.",
                "collection": collector.collection_state(),
                "last_run": last,
            }
        ),
        202 if started else 409,
    )


# ---------------------------------------------------------------------------
# Background scheduler
# ---------------------------------------------------------------------------
def _run_age_seconds(run):
    if not run or not run.get("started_at"):
        return None
    try:
        return time.time() - datetime.fromisoformat(run["started_at"]).timestamp()
    except Exception:  # noqa: BLE001
        return None


def _scheduler_loop():
    """Refresh on startup if data is stale, then every REFRESH_MINUTES."""
    time.sleep(0.5)
    first_pass = True
    while not _stop_event.is_set():
        try:
            if not collector.is_running():
                last = db.get_last_run()
                age = _run_age_seconds(last)
                if last is None:
                    log.info("no previous run found — starting initial collection")
                    collector.start_collection_async("startup")
                elif last.get("status") == "running":
                    pass
                else:
                    # First pass after boot: refresh if the last run is older than a
                    # few minutes; later passes: refresh every REFRESH_MINUTES.
                    threshold_min = STARTUP_STALE_MINUTES if first_pass else REFRESH_MINUTES
                    if age is None or age >= threshold_min * 60:
                        log.info("scheduled refresh (last run started %s)", last.get("started_at"))
                        collector.start_collection_async("startup" if first_pass else "schedule")
        except Exception:  # noqa: BLE001
            log.exception("scheduler tick failed")
        first_pass = False
        # wake up every 20s so schedules are responsive without busy-looping
        _stop_event.wait(20)


def start_scheduler():
    t = threading.Thread(target=_scheduler_loop, name="scheduler", daemon=True)
    t.start()
    return t


_boot_lock = threading.Lock()
_booted = False


def boot(no_schedule=False):
    """Prepare the database and (optionally) start the scheduler. Safe to call twice."""
    global _booted
    with _boot_lock:
        if _booted:
            return
        _booted = True
    db.init_db()
    db.mark_stale_runs_failed()
    if not no_schedule:
        start_scheduler()


def main():
    global REFRESH_MINUTES
    parser = argparse.ArgumentParser(description="Current Affairs Priority Desk server")
    parser.add_argument("--host", default=os.environ.get("CA_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("CA_PORT", "5050")))
    parser.add_argument("--refresh-minutes", type=int, default=int(os.environ.get("CA_REFRESH_MINUTES", "30")))
    parser.add_argument("--no-schedule", action="store_true", help="do not run background collection")
    args = parser.parse_args()
    REFRESH_MINUTES = max(5, args.refresh_minutes)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("werkzeug").setLevel(logging.WARNING)

    boot(args.no_schedule)

    print("=" * 62)
    print("  Current Affairs Priority Desk")
    print(f"  Dashboard : http://{args.host}:{args.port}/")
    print(f"  Auto-refresh every {REFRESH_MINUTES} min" + (" (scheduler disabled)" if args.no_schedule else ""))
    print("  Press Ctrl+C to stop")
    print("=" * 62)
    app.run(host=args.host, port=args.port, debug=False, use_reloader=False, threaded=True)


if __name__ == "__main__":
    main()

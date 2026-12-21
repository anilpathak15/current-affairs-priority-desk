"""Feed collection, de-duplication and scoring pipeline.

Run by the server's background scheduler (or directly via ``python
dashboard/collector.py`` for a one-off collection).

Steps per refresh
-----------------
1. Fetch every configured RSS / Google News source concurrently.
2. Fetch Wikipedia's Portal:Current events for the last few days.
3. Upsert articles into SQLite (URL-keyed).
4. Cluster near-duplicate headlines so the same story is counted once and the
   highest-authority version becomes the representative.
5. Extract topic/entity/cue features and score every representative for each
   of the four exam profiles, replacing the scores table atomically.
"""
from __future__ import annotations

import calendar
import html
import json
import logging
import re
import threading
import time
import uuid
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import feedparser
import requests

import db
import ranker
import sources as source_defs

log = logging.getLogger("collector")

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)
REQUEST_TIMEOUT = 22
MAX_AGE_DAYS = 14          # keep news from the last two weeks
KEEP_DAYS = 30             # DB retention
WIKI_DAYS = 3              # include today + previous two UTC days
WIKI_MAX_ITEMS_PER_DAY = 45

_refresh_lock = threading.Lock()
_state = {"running": False, "run_id": None, "trigger": None, "started_at": None, "last_pipeline_error": None}


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)


def clean_text(s, limit=None):
    if not s:
        return ""
    s = _COMMENT_RE.sub(" ", str(s))
    s = _TAG_RE.sub(" ", s)
    s = html.unescape(s)
    s = s.replace("\u00a0", " ").replace("\u200b", "")
    s = _WS_RE.sub(" ", s).strip()
    if limit and len(s) > limit:
        s = s[: limit - 1].rstrip() + "…"
    return s


def clean_title(s):
    s = clean_text(s)
    return s[:420]


def canonical_url(url):
    """Strip tracking parameters / fragments from direct article URLs."""
    if not url:
        return ""
    url = url.strip()
    try:
        parts = urlsplit(url)
    except ValueError:
        return url
    if "news.google.com" in parts.netloc:
        return url  # keep the redirect link intact
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith("utm_")
        and k.lower() not in ("fbclid", "gclid", "ref", "cmp", "outputtype")
    ]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))


def iso_utc(ts):
    return datetime.fromtimestamp(float(ts), tz=timezone.utc).isoformat(timespec="seconds")


def _entry_ts(entry, fallback):
    for key in ("published_parsed", "updated_parsed", "created_parsed"):
        st = entry.get(key)
        if st:
            try:
                return float(calendar.timegm(st))
            except Exception:
                pass
    return fallback


# ---------------------------------------------------------------------------
# RSS / Google News fetching
# ---------------------------------------------------------------------------
def _clean_google_title(title, publisher):
    t = title.strip()
    if publisher:
        suffix = " - " + publisher
        if t.endswith(suffix):
            t = t[: -len(suffix)].strip()
        else:
            # source names occasionally carry a trailing site qualifier
            for tail in (publisher, publisher.replace(" - Google News", "")):
                if t.endswith(" - " + tail):
                    t = t[: -(len(tail) + 3)].strip()
                    break
    if t.endswith(" - Google News"):
        t = t[: -len(" - Google News")].strip()
    return t


def _parse_feed(source, resp_bytes, now_ts):
    parsed = feedparser.parse(resp_bytes)
    items = []
    errors = []
    if getattr(parsed, "bozo", 0) and not parsed.entries:
        errors.append(str(getattr(parsed, "bozo_exception", "parse error"))[:160])
    is_google = source["kind"] == "google"
    max_items = int(source.get("max_items") or 40)
    for entry in parsed.entries[: max_items * 2]:
        if len(items) >= max_items:
            break
        link = (entry.get("link") or "").strip()
        title = clean_title(entry.get("title") or "")
        if not link or not title:
            continue
        raw_summary = entry.get("summary") or entry.get("description") or ""
        if is_google:
            src = entry.get("source") or {}
            publisher = (src.get("title") if isinstance(src, dict) else "") or ""
            publisher = clean_text(publisher, 100)
            title = clean_title(_clean_google_title(title, publisher))
            summary = ""
        else:
            publisher = source.get("publisher") or ""
            summary = clean_text(raw_summary, 900)
            if summary.lower() == title.lower():
                summary = ""
        if not publisher:
            publisher = source.get("name") or "Unknown"
        ts = _entry_ts(entry, now_ts)
        if ts > now_ts + 6 * 3600:      # tolerate clock skew
            ts = now_ts
        if ts < now_ts - MAX_AGE_DAYS * 86400:
            continue
        if is_google:
            authority = ranker.authority_for(publisher, 4.5)
        else:
            authority = float(source.get("authority") or 4.5)
        items.append(
            {
                "url": canonical_url(link),
                "title": title,
                "summary": summary,
                "publisher": publisher,
                "source_id": source["id"],
                "category": source.get("category") or "",
                "section": source.get("section") or "",
                "authority": authority,
                "published_ts": ts,
                "published_at": iso_utc(ts),
                "fetched_at": iso_utc(now_ts),
            }
        )
    return items, errors


def fetch_source(source, now_ts=None):
    now_ts = now_ts or time.time()
    t0 = time.perf_counter()
    log_row = {
        "source_id": source["id"],
        "source_name": source["name"],
        "status": "ok",
        "item_count": 0,
        "error": "",
        "duration_s": 0.0,
    }
    items = []
    try:
        resp = requests.get(
            source["url"],
            timeout=REQUEST_TIMEOUT,
            headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/xml, text/xml, */*"},
        )
        if resp.status_code != 200:
            log_row["status"] = "error"
            log_row["error"] = f"HTTP {resp.status_code}"
        else:
            items, errors = _parse_feed(source, resp.content, now_ts)
            log_row["item_count"] = len(items)
            if not items:
                log_row["status"] = "empty"
                log_row["error"] = errors[0] if errors else "no entries in feed"
    except Exception as exc:  # noqa: BLE001 - one bad source must not kill the run
        log_row["status"] = "error"
        log_row["error"] = f"{type(exc).__name__}: {exc}"[:240]
    log_row["duration_s"] = round(time.perf_counter() - t0, 2)
    return log_row, items


# ---------------------------------------------------------------------------
# Wikipedia Portal:Current events (raw wikitext)
# ---------------------------------------------------------------------------
_WIKI_LINK_RE = re.compile(r"\[\[([^\[\]]+?)\]\]")
_WIKI_EXT_RE = re.compile(r"\[(https?://[^\s\]]+)(?:\s+([^\]]*))?\]")
_WIKI_TEMPLATE_RE = re.compile(r"\{\{[^{}]*\}\}")
_WIKI_REF_RE = re.compile(r"<ref[^>]*>.*?</ref>|<ref[^>]*/>", re.S)
_WIKI_HEAD_RE = re.compile(r"^'''(.+?)'''\s*$|^==+\s*(.+?)\s*==+\s*$")


def _wiki_plain(line):
    """Convert one wikitext bullet into (plain_text, first_external_url)."""
    text = line.lstrip("*").strip()
    ext_url = None
    m = _WIKI_EXT_RE.search(text)
    if m:
        ext_url = m.group(1)
    text = _WIKI_EXT_RE.sub(lambda mm: (mm.group(2) or "").strip(), text)
    text = _WIKI_LINK_RE.sub(lambda mm: mm.group(1).split("|")[-1], text)
    text = _WIKI_TEMPLATE_RE.sub(" ", text)
    text = _WIKI_REF_RE.sub(" ", text)
    text = re.sub(r"'''''|'''|''", "", text)
    text = clean_text(text)
    return text, ext_url


def fetch_wikipedia(now_ts=None):
    now_ts = now_ts or time.time()
    t0 = time.perf_counter()
    src = source_defs.WIKI_SOURCE
    log_row = {
        "source_id": src["id"],
        "source_name": src["name"],
        "status": "ok",
        "item_count": 0,
        "error": "",
        "duration_s": 0.0,
    }
    items = []
    session = requests.Session()
    session.headers.update({"User-Agent": "CurrentAffairsDesk/1.0 (local exam-prep dashboard; polite fetch)"})
    today = datetime.fromtimestamp(now_ts, tz=timezone.utc).date()
    errors = []
    try:
        for back in range(WIKI_DAYS):
            day = today - timedelta(days=back)
            page = f"Portal:Current_events/{day.year}_{day.strftime('%B')}_{day.day}"
            resp = None
            for attempt in range(3):
                try:
                    resp = session.get(
                        "https://en.wikipedia.org/w/index.php",
                        params={"title": page, "action": "raw"},
                        timeout=REQUEST_TIMEOUT,
                    )
                except Exception as exc:  # noqa: BLE001
                    resp = None
                    last_err = f"{day}: {type(exc).__name__}"
                    time.sleep(1.5 * (attempt + 1))
                    continue
                if resp.status_code == 200:
                    break
                last_err = f"{day}: HTTP {resp.status_code}"
                if resp.status_code == 429:
                    time.sleep(2.5 * (attempt + 1))
                else:
                    break
            if resp is None or resp.status_code != 200:
                errors.append(last_err)
                time.sleep(1.0)
                continue
            time.sleep(0.8)  # stay under Wikimedia's burst limits
            raw = resp.text
            day_ts = calendar.timegm((day.year, day.month, day.day, 12, 0, 0, 0, 0, 0))
            section = "World"
            count = 0
            for line in raw.splitlines():
                line = line.strip()
                hm = _WIKI_HEAD_RE.match(line)
                if hm:
                    section = clean_text(hm.group(1) or hm.group(2) or section, 60) or section
                    continue
                if not line.startswith("*"):
                    continue
                body = line.lstrip("*").strip()
                if not body:
                    continue
                # Lines that are only wiki links are event/topic titles, not sentences:
                #   *[[Middle Eastern crisis (2023–present)|Middle Eastern crisis]]
                if re.fullmatch(r"(?:\[\[[^\[\]]+\]\]\s*[|,]?\s*)+", body):
                    continue
                raw_item = line
                text, ext_url = _wiki_plain(raw_item)
                if len(text) < 24 or len(text) > 320:
                    continue
                if text.lower().startswith(("see also", "references", "external links")):
                    continue
                # Drop date-only headers etc.
                if ext_url:
                    url = canonical_url(ext_url)
                else:
                    url = f"https://en.wikipedia.org/wiki/{page.replace(' ', '_')}#{abs(hash(text)) % 10**8}"
                items.append(
                    {
                        "url": url,
                        "title": text[:300],
                        "summary": f"Wikipedia Current Events · {section}",
                        "publisher": src["publisher"],
                        "source_id": src["id"],
                        "category": src["category"],
                        "section": section,
                        "authority": float(src["authority"]),
                        "published_ts": float(day_ts),
                        "published_at": iso_utc(day_ts),
                        "fetched_at": iso_utc(now_ts),
                    }
                )
                count += 1
                if count >= WIKI_MAX_ITEMS_PER_DAY:
                    break
        log_row["item_count"] = len(items)
        if not items:
            log_row["status"] = "empty"
            log_row["error"] = "; ".join(errors)[:240] or "no events parsed"
    except Exception as exc:  # noqa: BLE001
        log_row["status"] = "error"
        log_row["error"] = f"{type(exc).__name__}: {exc}"[:240]
    log_row["duration_s"] = round(time.perf_counter() - t0, 2)
    return log_row, items


# ---------------------------------------------------------------------------
# Near-duplicate clustering
# ---------------------------------------------------------------------------
_STOP = set(
    """the a an and or of in on for to from with by at as is are was were be been being will would
    can could has have had this that these those after before over under new says say said amid
    vs its it his her their they them he she we our you your not no but than then into out up down
    about more most all any some such only also just now here there what which who whom whose when
    where why how top best""".split()
)


def _title_tokens(title):
    t = title.lower()
    t = re.sub(r"['’]s\b", "s", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return [w for w in t.split() if len(w) >= 2 and w not in _STOP]


def _norm_title(title):
    return " ".join(_title_tokens(title))


def cluster_articles(articles, max_gap_days=3.0):
    """Cluster near-duplicate articles.

    Returns (parent_by_id, sources_by_rep) where parent_by_id[id] is the
    representative id and sources_by_rep[rep_id] is a sorted list of publishers.
    Highest-authority, then newest article wins as representative.
    """
    ordered = sorted(
        articles,
        key=lambda a: (-float(a.get("authority") or 0), -float(a.get("published_ts") or 0)),
    )
    reps = []          # each: {id, toks(set), norm, ts, publishers(set)}
    index = defaultdict(list)   # token -> [rep_idx]
    by_norm = {}
    parent = {}
    gap_s = max_gap_days * 86400

    for art in ordered:
        aid = art["id"]
        toks_list = _title_tokens(art.get("title") or "")
        tset = set(toks_list)
        norm = " ".join(toks_list)
        ts = float(art.get("published_ts") or 0)
        publisher = art.get("publisher") or ""
        rep_idx = None
        if norm and norm in by_norm:
            cand = by_norm[norm]
            if abs(reps[cand]["ts"] - ts) <= gap_s:
                rep_idx = cand
        if rep_idx is None and len(tset) >= 2:
            counts = Counter()
            for tok in tset:
                for ri in index.get(tok, ()):
                    if abs(reps[ri]["ts"] - ts) <= gap_s:
                        counts[ri] += 1
            best, best_score = None, 0.0
            for ri, shared in counts.items():
                rt = reps[ri]["toks"]
                # need overlap beyond a single shared token
                if shared < 2 and not (len(tset) <= 2 and shared == len(tset)):
                    continue
                union = len(tset | rt)
                if not union:
                    continue
                jaccard = shared / union
                small, large = (tset, rt) if len(tset) <= len(rt) else (rt, tset)
                containment = shared / len(small) if small else 0.0
                score = jaccard
                if containment >= 0.999 and (shared >= 3 or (len(small) <= 2 and shared == len(small))):
                    # one headline is the other plus a suffix ("...: full list")
                    if len(small) >= 3 and len(large) - len(small) <= max(2, int(0.25 * len(small))):
                        score = max(score, 0.82)
                if score > best_score:
                    best, best_score = ri, score
            if best is not None and best_score >= 0.78:
                rep_idx = best
        if rep_idx is not None:
            rep = reps[rep_idx]
            parent[aid] = rep["id"]
            if publisher:
                rep["publishers"].add(publisher)
            # also attach to identical-key lookup only first time
        else:
            ri = len(reps)
            reps.append({"id": aid, "toks": tset, "norm": norm, "ts": ts, "publishers": {publisher} if publisher else set()})
            parent[aid] = aid
            if norm:
                by_norm.setdefault(norm, ri)
            for tok in tset:
                index[tok].append(ri)

    sources_by_rep = {}
    for rep in reps:
        sources_by_rep[rep["id"]] = sorted(p for p in rep["publishers"] if p)
    return parent, sources_by_rep


# ---------------------------------------------------------------------------
# Dedupe + score
# ---------------------------------------------------------------------------
def dedupe_and_score(now_ts=None):
    now_ts = now_ts or time.time()
    cutoff = now_ts - MAX_AGE_DAYS * 86400
    active = db.get_active_articles(cutoff)
    if not active:
        db.save_scorage([], [])
        return {"active": 0, "representatives": 0, "scored": 0}

    parent, sources_by_rep = cluster_articles(active)
    assignments = []
    for art in active:
        aid = art["id"]
        rep_id = parent.get(aid, aid)
        if rep_id == aid:
            assignments.append((None, ", ".join(sources_by_rep.get(aid, [])), aid))
        else:
            assignments.append((rep_id, None, aid))
    db.apply_dedupe(assignments)

    reps = [a for a in active if parent.get(a["id"], a["id"]) == a["id"]]
    feature_updates = []
    score_rows = []
    ts_cache = {}
    for art in reps:
        features = ranker.extract_features(art.get("title") or "", art.get("summary") or "")
        topics = features["topics"]
        feature_updates.append(
            (
                features["top_topic"],
                json.dumps(topics, ensure_ascii=False),
                json.dumps(features["entities"], ensure_ascii=False),
                json.dumps(features["cues"], ensure_ascii=False),
                json.dumps(features["noise"], ensure_ascii=False),
                art["id"],
            )
        )
        for exam in ranker.EXAM_ORDER:
            key = (art["id"], exam)
            res = ranker.score_article(features, exam, art["published_ts"], art["authority"], now_ts)
            score_rows.append(
                (
                    art["id"],
                    exam,
                    res["score"],
                    res["band"],
                    res["raw_score"],
                    json.dumps(res["breakdown"], ensure_ascii=False),
                )
            )
            ts_cache[key] = res["score"]
    db.save_scorage(feature_updates, score_rows)
    return {"active": len(active), "representatives": len(reps), "scored": len(score_rows)}


# ---------------------------------------------------------------------------
# Full pipeline
# ---------------------------------------------------------------------------
def _dedupe_items_by_url(groups):
    """Collapse repeated URLs across sources; prefer higher authority / richer summary."""
    by_url = {}
    for src_idx, (src, items) in enumerate(groups):
        for it in items:
            url = it["url"]
            prev = by_url.get(url)
            if prev is None:
                by_url[url] = it
                continue
            if float(it.get("authority") or 0) > float(prev.get("authority") or 0):
                # keep richer summary / title from either
                if not it.get("summary") and prev.get("summary"):
                    it["summary"] = prev["summary"]
                by_url[url] = it
            elif not prev.get("summary") and it.get("summary"):
                prev["summary"] = it["summary"]
    return list(by_url.values())


def run_collection(trigger="manual", _lock_held=False):
    """Execute a full refresh. Returns the finished run dict (or None if already running).

    ``_lock_held`` is used by :func:`start_collection_async`, which acquires the
    refresh lock before spawning the thread so status polling never sees a gap.
    """
    if not _lock_held:
        if not _refresh_lock.acquire(blocking=False):
            log.info("collection already running; skip trigger=%s", trigger)
            return None
    run_id = "run_" + uuid.uuid4().hex[:12]
    started = time.time()
    t0 = time.perf_counter()
    _state.update({"running": True, "run_id": run_id, "trigger": trigger, "started_at": iso_utc(started), "last_pipeline_error": None})
    total_fetched = 0
    new_items = 0
    logs = []
    ok_sources = 0
    error_sources = 0
    all_groups = []
    try:
        db.init_db()
        db.start_run(run_id, trigger)
        jobs = []
        with ThreadPoolExecutor(max_workers=8) as pool:
            for src in source_defs.SOURCES:
                jobs.append(pool.submit(fetch_source, src, started))
            jobs.append(pool.submit(fetch_wikipedia, started))
            results = []
            for fut in as_completed(jobs):
                try:
                    results.append(fut.result())
                except Exception as exc:  # noqa: BLE001
                    results.append(({"source_id": "unknown", "source_name": "unknown", "status": "error",
                                     "item_count": 0, "error": f"{type(exc).__name__}: {exc}"[:240],
                                     "duration_s": 0.0}, []))
        # deterministic order: catalogue order
        order = {s["id"]: i for i, s in enumerate(source_defs.SOURCES)}
        order[source_defs.WIKI_SOURCE["id"]] = len(order)
        results.sort(key=lambda r: order.get(r[0].get("source_id"), 999))

        fetched_urls_by_source = {}
        for log_row, items in results:
            logs.append(log_row)
            all_groups.append((log_row, items))
            fetched_urls_by_source[log_row["source_id"]] = {it["url"] for it in items}
            if log_row["status"] in ("ok", "empty"):
                ok_sources += 1
            else:
                error_sources += 1

        merged = _dedupe_items_by_url(all_groups)
        total_fetched = len(merged)
        existing = db.existing_urls([it["url"] for it in merged])
        new_urls = {it["url"] for it in merged} - existing
        new_items = len(new_urls)
        # new_count per source = new URLs this source contributed to the merged set
        attributed = set()
        by_source_items = defaultdict(list)
        for it in merged:
            by_source_items[it["source_id"]].append(it["url"])
        per_source_new = {}
        for sid, urls in by_source_items.items():
            fresh = [u for u in urls if u in new_urls and u not in attributed]
            per_source_new[sid] = len(fresh)
            attributed.update(fresh)
        for log_row in logs:
            log_row["new_count"] = int(per_source_new.get(log_row["source_id"], 0))

        if merged:
            db.upsert_articles(merged)
        db.add_fetch_logs(run_id, logs)
        dedupe_and_score(started)
        try:
            db.prune_old(KEEP_DAYS)
        except Exception as exc:  # noqa: BLE001
            log.warning("prune failed: %s", exc)
        dur = time.perf_counter() - t0
        status = "ok" if error_sources < max(1, len(logs) / 2) else "failed"
        err_summary = "; ".join(f"{l['source_id']}: {l['error']}" for l in logs if l["error"])[:500]
        db.finish_run(run_id, status, total_fetched, new_items, len(logs), ok_sources, error_sources, dur, err_summary)
        log.info("run %s %s fetched=%d new=%d ok=%d err=%d in %.1fs", run_id, status, total_fetched, new_items, ok_sources, error_sources, dur)
    except Exception as exc:  # noqa: BLE001
        _state["last_pipeline_error"] = f"{type(exc).__name__}: {exc}"
        log.exception("collection pipeline failed")
        dur = time.perf_counter() - t0
        try:
            db.finish_run(run_id, "failed", total_fetched, new_items, len(logs) or len(source_defs.SOURCES) + 1,
                          ok_sources, error_sources, dur, f"{type(exc).__name__}: {exc}")
        except Exception:  # noqa: BLE001
            pass
    finally:
        _state.update({"running": False, "run_id": None, "trigger": None, "started_at": None})
        _refresh_lock.release()
    return db.get_run(run_id)


def start_collection_async(trigger="manual"):
    """Start collection in a daemon thread if idle. Returns (started, current_run)."""
    if not _refresh_lock.acquire(blocking=False):
        return False, _state.get("run_id")
    # Mark running before the thread starts so /api/refresh/status is truthful.
    _state.update(
        {
            "running": True,
            "run_id": None,
            "trigger": trigger,
            "started_at": iso_utc(time.time()),
            "last_pipeline_error": None,
        }
    )
    t = threading.Thread(
        target=run_collection, kwargs={"trigger": trigger, "_lock_held": True}, name="collection", daemon=True
    )
    t.start()
    return True, None


def is_running():
    return bool(_state.get("running")) or _refresh_lock.locked()


def collection_state():
    state = dict(_state)
    state["running"] = is_running()
    return state


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    db.init_db()
    db.mark_stale_runs_failed()
    run = run_collection("cli")
    if run:
        print(json.dumps(run, indent=1, ensure_ascii=False))
    else:
        print("collection already running")

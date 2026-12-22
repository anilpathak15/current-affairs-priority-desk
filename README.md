# Current Affairs Priority Desk

A local dashboard that ranks daily current affairs for **SSC CGL, SSC CHSL, BPSC and BSSC** by ten years of previous-year questions (PYQs). It reads news feeds, scores each story against each exam's topic weights and repeatedly-asked entities, and shows what to read first.

**Live static preview (GitHub Pages):** https://anilpathak15.github.io/current-affairs-priority-desk/

**Live app with feed sync (Render, free):** deploy it with the steps below.

## Deploy on Render (free)

The repo has a `render.yaml` blueprint, so Render can set up the web service for you.

1. Go to https://render.com and sign up (the GitHub button is easiest). No card is needed for the free plan.
2. In the Render dashboard, click **New +** and choose **Blueprint**.
3. Pick the repo `anilpathak15/current-affairs-priority-desk` and the branch `main`. Render finds `render.yaml` and shows one web service: `current-affairs-priority-desk`.
4. Click **Apply** (or **Deploy Blueprint**). Render installs `requirements.txt` and starts the app with gunicorn.
5. Wait 1–2 minutes. The first page load can take about a minute while the service wakes up and collects the feeds.
6. Open https://current-affairs-priority-desk.onrender.com/ . If this name is already taken, Render gives your service a different `onrender.com` name; the real URL is shown at the top of the service page.

If Blueprint is not offered, make the service by hand:

- **New + → Web Service**, pick the repo.
- Runtime: Python. Build command: `pip install -r requirements.txt`.
- Start command: `gunicorn --chdir dashboard --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 120 wsgi:app`.
- Add env var `CA_REFRESH_MINUTES=30` (and `PYTHON_VERSION=3.12.6`).

### What to expect on the free plan

- **Sleep:** the service sleeps after 15 minutes with no visitors. The next visit takes about a minute to wake it.
- **Feeds:** the server collects the feeds on boot and then every 30 minutes while it is awake. **Refresh feeds** in the UI also works here.
- **Storage:** the disk is temporary. The SQLite database resets on restart or wake-up, and the app collects the feeds again on boot (about 30 seconds).

## What is in the repo

| Path | Purpose |
| --- | --- |
| `render.yaml` | Render blueprint (free web service, gunicorn start command). |
| `dashboard/wsgi.py` | WSGI entry for gunicorn: merges the PYQ count parts, then boots the app. |
| `dashboard/server.py` | Flask app, API routes and the 30-minute feed scheduler. |
| `dashboard/collector.py`, `dashboard/sources.py` | Feed fetching and source list. |
| `dashboard/ranker.py`, `dashboard/rank_patterns.py` | Ranking engine and its pattern lists. |
| `dashboard/data/pyq_counts/part-*.json` | PYQ entity counts in small parts (merged on startup on hosts). |
| `extracted/ca_summary.json`, `extracted/ca_entities.csv` | Compact PYQ analysis profiles used by the ranker. |
| `index.html` | GitHub Pages entry page (loads the same UI files as the dashboard, plus the static bridge). |
| `dashboard/static/styles.css` | "Examiner's copy" theme: paper stock, ballpoint ink, one red pen. |
| `dashboard/static/app.js` | Vanilla JS front end (exam tabs, filters, OMR sheet, evidence panel). |
| `dashboard/static/static-bridge.js` | Answers `/api/*` calls from the JSON snapshot files. Used only by the Pages build. |
| `dashboard/data/static/*.json` | Static snapshot (config, sources, per-exam overview and 8-story sample). |

## GitHub Pages build

GitHub Pages cannot run Flask, so the live site is a **static snapshot**: `static-bridge.js` intercepts `fetch('/api/...')` and serves JSON from `dashboard/data/static/`.

- Sample size: **8 top-ranked stories per exam** (kept small so it fits easily in the repo).
- Filters, search, topic bars, OMR sheet and the PYQ evidence panel all work client-side on the sample.
- The **Refresh feeds** button only works on the Render app or when you run the app locally; on Pages it reports that the snapshot is static.
- To rebuild the snapshot locally: `py -3 scripts/export_static.py --per-exam 8` (project machine only; the exporter is not in this repo).

## Run locally (full app)

Requires Python 3.10+ with `requirements.txt`:

```
pip install -r requirements.txt
python dashboard/server.py --host 127.0.0.1 --port 5050
```

Then open http://127.0.0.1:5050/. The server reads the local SQLite database (`dashboard/data/news.db`) and the PYQ profile files, collects the feeds every 30 minutes, and re-ranks.

## Not uploaded to GitHub

The local project folder holds large data that was left out of the repository:

- `papers/` — about 1.5 GB of previous-year question PDFs (1327 files). GitHub blocks files over 100 MB and discourages repos over ~1 GB.
- `extracted/` — about 51 MB of OCR/text dumps and JSONL intermediates (661 files). Only the two compact profiles the ranker needs are in the repo.
- `scripts/` — the extraction and pipeline scripts (3.5 MB).
- `dashboard/data/entity_pyq_counts.json` (10 MB) and `dashboard/data/news.db` — the repo holds the counts in `pyq_counts/part-*.json` parts instead.

These stay on the project machine and are what power the local app.

## Ranking in one line

Every story gets a 0–100 score from: exam topic weight (50 pts), recurring PYQ entities (up to 20), exam-style fact cues (up to 10), recency, source authority, exam-specific bonuses, and penalties for previews/colour pieces. Bands: **Must read** (72+), **High** (55+), **Medium** (40+), **Low** (26+).

License: MIT.

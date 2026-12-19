# Current Affairs Priority Desk

A local dashboard that ranks daily current affairs for **SSC CGL, SSC CHSL, BPSC and BSSC** by ten years of previous-year questions (PYQs). It reads news feeds, scores each story against each exam's topic weights and repeatedly-asked entities, and shows what to read first.

**Live static preview (GitHub Pages):** https://anilpathak15.github.io/current-affairs-priority-desk/

## What is in the repo

| Path | Purpose |
| --- | --- |
| `index.html` | GitHub Pages entry page (loads the same UI files as the dashboard, plus the static bridge). |
| `dashboard/static/styles.css` | "Examiner's copy" theme: paper stock, ballpoint ink, one red pen. |
| `dashboard/static/app.js` | Vanilla JS front end (exam tabs, filters, OMR sheet, evidence panel). |
| `dashboard/static/static-bridge.js` | Answers `/api/*` calls from the JSON snapshot files. Used only by the Pages build. |
| `dashboard/data/static/*.json` | Static snapshot (config, sources, per-exam overview and 8-story sample). |

## GitHub Pages build

GitHub Pages cannot run Flask, so the live site is a **static snapshot**: `static-bridge.js` intercepts `fetch('/api/...')` and serves JSON from `dashboard/data/static/`.

- Sample size: **8 top-ranked stories per exam** (kept small so it fits easily in the repo).
- Filters, search, topic bars, OMR sheet and the PYQ evidence panel all work client-side on the sample.
- The **Refresh feeds** button only works when you run the app locally; on Pages it reports that the snapshot is static.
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
- `extracted/` — about 51 MB of OCR/text dumps and JSONL intermediates (661 files).
- `scripts/` — the extraction and pipeline scripts (3.5 MB).
- `dashboard/` Python source, `news.db` and the full PYQ profile JSON files.

These stay on the project machine and are what power the local app.

## Ranking in one line

Every story gets a 0–100 score from: exam topic weight (50 pts), recurring PYQ entities (up to 20), exam-style fact cues (up to 10), recency, source authority, exam-specific bonuses, and penalties for previews/colour pieces. Bands: **Must read** (72+), **High** (55+), **Medium** (40+), **Low** (26+).

License: MIT.

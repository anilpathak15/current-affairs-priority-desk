"""WSGI entry point for hosting (gunicorn / Render).

gunicorn --chdir dashboard wsgi:app --workers 1 --threads 4

Run with one worker only: the scheduler thread must exist once per service.
Set CA_NO_SCHEDULE=1 to skip the background feed collection.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

# Hosts that cannot hold the 10 MB single file get the counts as parts.
# Merge them into the single file before ranker.py loads it.
_DATA_DIR = Path(__file__).resolve().parent / "data"
_TARGET = _DATA_DIR / "entity_pyq_counts.json"
if not _TARGET.exists():
    _merged = {}
    for _part in sorted((_DATA_DIR / "pyq_counts").glob("part-*.json")):
        _merged.update(json.loads(_part.read_text(encoding="utf-8")))
    if _merged:
        _TARGET.write_text(json.dumps(_merged, ensure_ascii=False), encoding="utf-8")

from server import app, boot  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("werkzeug").setLevel(logging.WARNING)

boot(no_schedule=os.environ.get("CA_NO_SCHEDULE") == "1")

__all__ = ["app"]

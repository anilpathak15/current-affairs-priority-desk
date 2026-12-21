"""WSGI entry point for hosting (gunicorn / Render).

gunicorn --chdir dashboard wsgi:app --workers 1 --threads 4

Run with one worker only: the scheduler thread must exist once per service.
Set CA_NO_SCHEDULE=1 to skip the background feed collection.
"""
from __future__ import annotations

import logging
import os

from server import app, boot

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("werkzeug").setLevel(logging.WARNING)

boot(no_schedule=os.environ.get("CA_NO_SCHEDULE") == "1")

__all__ = ["app"]

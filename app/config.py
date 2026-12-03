"""Runtime paths and configuration."""
from __future__ import annotations

import os

VERSION = "1.3.2"

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.environ.get("MR_DATA_DIR") or os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "moonreader.db")
COVERS_DIR = os.path.join(DATA_DIR, "covers")
BACKUPS_DIR = os.path.join(DATA_DIR, "backups")
TMP_DIR = os.path.join(DATA_DIR, "tmp")

HOST = os.environ.get("MR_HOST", "0.0.0.0")
PORT = int(os.environ.get("MR_PORT", "8080"))
APP_PASSWORD = os.environ.get("MR_PASSWORD", "")


def ensure_dirs() -> None:
    for path in (DATA_DIR, COVERS_DIR, BACKUPS_DIR, TMP_DIR):
        os.makedirs(path, exist_ok=True)


def connect():
    from . import db

    ensure_dirs()
    conn = db.connect(DB_PATH)
    db.init(conn)
    return conn

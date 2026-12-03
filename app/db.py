"""SQLite schema, connection helpers and small utilities."""
from __future__ import annotations

import datetime as _dt
import os
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS devices (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL UNIQUE,
    label        TEXT NOT NULL DEFAULT '',
    purchased_on TEXT NOT NULL DEFAULT '',
    price        REAL,
    created_at   TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS sources (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    enabled       INTEGER NOT NULL DEFAULT 1,
    url           TEXT NOT NULL DEFAULT '',
    username      TEXT NOT NULL DEFAULT '',
    password      TEXT NOT NULL DEFAULT '',
    remote_path   TEXT NOT NULL DEFAULT '',
    schedule      TEXT NOT NULL DEFAULT '0 4 * * *',
    insecure_tls  INTEGER NOT NULL DEFAULT 1,
    device_name   TEXT NOT NULL DEFAULT '',
    last_run_at   TEXT,
    last_status   TEXT,
    last_message  TEXT,
    next_run_at   TEXT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS imports (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id     INTEGER,
    source_id     INTEGER,
    filename      TEXT NOT NULL DEFAULT '',
    backup_date   TEXT NOT NULL DEFAULT '',
    sha256        TEXT NOT NULL UNIQUE,
    size          INTEGER NOT NULL DEFAULT 0,
    imported_at   TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    books_seen    INTEGER NOT NULL DEFAULT 0,
    days_written  INTEGER NOT NULL DEFAULT 0,
    note          TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS books (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL DEFAULT '',
    author      TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    cover       TEXT NOT NULL DEFAULT '',
    visible     INTEGER NOT NULL DEFAULT 1,
    status      TEXT NOT NULL DEFAULT '',
    review      TEXT NOT NULL DEFAULT '',
    finished_at TEXT,
    category    TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS book_files (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id     INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    path        TEXT NOT NULL DEFAULT '',
    key         TEXT NOT NULL UNIQUE,
    first_seen  TEXT,
    last_seen   TEXT
);
CREATE INDEX IF NOT EXISTS idx_book_files_book ON book_files(book_id);

CREATE TABLE IF NOT EXISTS reading_days (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id     INTEGER NOT NULL REFERENCES book_files(id) ON DELETE CASCADE,
    device_id   INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    day         INTEGER NOT NULL,           -- days since 1970-01-01
    used_ms     INTEGER NOT NULL DEFAULT 0,
    words       INTEGER NOT NULL DEFAULT 0,
    percent     REAL,
    import_id   INTEGER,
    updated_at  TEXT,
    UNIQUE(file_id, device_id, day)
);
CREATE INDEX IF NOT EXISTS idx_reading_days_day ON reading_days(day);
CREATE INDEX IF NOT EXISTS idx_reading_days_file ON reading_days(file_id);

CREATE TABLE IF NOT EXISTS jobs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kind        TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'running',
    message     TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS book_tags (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id  INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    tag      TEXT NOT NULL,
    position INTEGER NOT NULL DEFAULT 0,
    UNIQUE(book_id, tag)
);
CREATE INDEX IF NOT EXISTS idx_book_tags_tag ON book_tags(tag);
CREATE INDEX IF NOT EXISTS idx_book_tags_book ON book_tags(book_id);

CREATE TABLE IF NOT EXISTS merge_log (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    target_book_id INTEGER NOT NULL,
    payload        TEXT NOT NULL,
    created_at     TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_merge_log_target ON merge_log(target_book_id);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL DEFAULT ''
);
"""

EPOCH = _dt.date(1970, 1, 1)

# Additive migrations for databases created by older versions (v1.0.x).
MIGRATIONS = [
    ("devices", "purchased_on", "TEXT NOT NULL DEFAULT ''"),
    ("devices", "price", "REAL"),
    ("imports", "backup_date", "TEXT NOT NULL DEFAULT ''"),
    ("books", "status", "TEXT NOT NULL DEFAULT ''"),
    ("books", "review", "TEXT NOT NULL DEFAULT ''"),
    ("books", "finished_at", "TEXT"),
    ("books", "category", "TEXT NOT NULL DEFAULT ''"),
    ("books", "progress_manual", "REAL"),
    ("reading_days", "import_id", "INTEGER"),
]


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    return conn


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}


def migrate(conn: sqlite3.Connection) -> list[str]:
    applied = []
    for table, column, ddl in MIGRATIONS:
        if column not in _columns(conn, table):
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
            applied.append(f"{table}.{column}")
    if applied:
        conn.commit()
    _data_migrations(conn)
    return applied


SCHEMA_VERSION = "4"


def _data_migrations(conn: sqlite3.Connection) -> None:
    """One-off, idempotent data fixes for databases created before v1.1."""
    try:
        row = conn.execute("SELECT value FROM settings WHERE key = 'schema_version'").fetchone()
    except sqlite3.OperationalError:
        return
    if row and row["value"] == SCHEMA_VERSION:
        return

    import re

    date_re = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
    ident_re = re.compile(r"\(([^()]+)\)\s*(?:\.mrpro)?$", re.IGNORECASE)

    # 1) backup_date was introduced in 1.1 - recover it from the file name
    for r in conn.execute(
        "SELECT id, filename FROM imports WHERE COALESCE(backup_date, '') = ''"
    ).fetchall():
        m = date_re.search(r["filename"] or "")
        if m:
            conn.execute(
                "UPDATE imports SET backup_date = ? WHERE id = ?", (m.group(0), r["id"])
            )

    # 2) device identity: Moon+ names backups "<date> (<device>).mrpro"; use that
    #    name as the stable identity so a manually typed label cannot fork a
    #    second device (which used to double-count the same reading days).
    for dev in conn.execute("SELECT id, name, label FROM devices").fetchall():
        identities = set()
        for imp in conn.execute(
            "SELECT filename FROM imports WHERE device_id = ?", (dev["id"],)
        ):
            m = ident_re.search(imp["filename"] or "")
            if m:
                identities.add(m.group(1).strip())
        if len(identities) != 1:
            continue
        identity = identities.pop()
        if identity == dev["name"]:
            continue
        if conn.execute("SELECT 1 FROM devices WHERE name = ?", (identity,)).fetchone():
            continue
        conn.execute(
            "UPDATE devices SET name = ?, label = ? WHERE id = ?",
            (identity, dev["label"] or dev["name"], dev["id"]),
        )

    # 3) books read past 97% count as finished; the finish date is the last
    #    day the book was actually read.
    conn.execute(
        """
        UPDATE books SET status = 'finished',
               finished_at = (
                   SELECT date('1970-01-01', MAX(rd.day) || ' days')
                   FROM reading_days rd JOIN book_files f ON f.id = rd.file_id
                   WHERE f.book_id = books.id AND rd.used_ms > 0
               ),
               updated_at = datetime('now','localtime')
        WHERE COALESCE(status, '') = ''
          AND (
              SELECT rd.percent FROM reading_days rd JOIN book_files f ON f.id = rd.file_id
              WHERE f.book_id = books.id AND rd.percent IS NOT NULL
              ORDER BY rd.day DESC, rd.id DESC LIMIT 1
          ) >= 97
          AND EXISTS (
              SELECT 1 FROM reading_days rd JOIN book_files f ON f.id = rd.file_id
              WHERE f.book_id = books.id AND rd.used_ms > 0
          )
        """
    )

    # 4) the old single "category" becomes the first tag of each book
    rows = conn.execute(
        "SELECT b.id, b.category FROM books b WHERE COALESCE(b.category, '') <> '' "
        "AND NOT EXISTS (SELECT 1 FROM book_tags t WHERE t.book_id = b.id)"
    ).fetchall()
    for row in rows:
        tag = " ".join(str(row["category"]).split())
        if tag:
            conn.execute(
                "INSERT OR IGNORE INTO book_tags(book_id, tag, position) VALUES(?,?,0)",
                (row["id"], tag),
            )

    conn.execute(
        "INSERT INTO settings(key, value) VALUES('schema_version', ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (SCHEMA_VERSION,),
    )
    conn.commit()


def init(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    migrate(conn)
    conn.commit()


# ---------------------------------------------------------------- utilities

def day_to_date(day: int) -> _dt.date:
    return EPOCH + _dt.timedelta(days=int(day))


def date_to_day(d: _dt.date) -> int:
    return (d - EPOCH).days


def today_day() -> int:
    return date_to_day(_dt.date.today())


def now_iso() -> str:
    return _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_setting(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO settings(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, str(value)),
    )
    conn.commit()


def ensure_device(conn: sqlite3.Connection, name: str, label: str = "") -> int:
    name = (name or "").strip() or "unknown"
    row = conn.execute("SELECT id FROM devices WHERE name = ?", (name,)).fetchone()
    if row:
        if label:
            conn.execute("UPDATE devices SET label = ? WHERE id = ?", (label, row["id"]))
        return int(row["id"])
    cur = conn.execute(
        "INSERT INTO devices(name, label) VALUES(?, ?)", (name, label or "")
    )
    conn.commit()
    return int(cur.lastrowid)


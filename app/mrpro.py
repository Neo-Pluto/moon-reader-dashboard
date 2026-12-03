"""Parse Moon+ Reader Pro `.mrpro` backups and import them into the local DB.

A `.mrpro` file is a ZIP archive.  The interesting member is
``com.flyersoft.moonreaderp/databases/mrbooks.db`` -- a plain SQLite database
with (at least) these tables::

    books(_id, book, filename, lowerFilename, author, description, ...)
    statistics(_id, filename, usedTime, readWords, dates)

``statistics.dates`` is a newline separated list of daily records::

    <epoch-day>|<used-ms>@<words>[ #<percent>%]

e.g. ``19358|2377679@11241`` or ``20617|133908@996 #67.83%``.
``epoch-day`` counts days since 1970-01-01 (UTC).
"""
from __future__ import annotations

import datetime
import hashlib
import os
import re
import shutil
import sqlite3
import tempfile
import uuid
import zipfile

from . import db

DB_MEMBER_SUFFIX = "mrbooks.db"
_DATE_LINE = re.compile(r"^\s*(-?\d+)\s*\|\s*(-?\d+)\s*@\s*(-?\d+)\s*(?:#\s*([\d.]+)\s*%)?")


def sha256_of(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def file_key(path: str) -> str:
    """Stable key for a book file: basename, lower-cased.

    Moon+ stores full device paths (/sdcard/...) which differ between devices,
    so the basename is the only portable identity.
    """
    name = (path or "").replace("\\", "/").rstrip("/").split("/")[-1]
    name = name.strip().lower()
    return name or "(unnamed)"


def parse_dates(text: str) -> list[tuple[int, int, int, float | None]]:
    out = []
    for line in (text or "").splitlines():
        m = _DATE_LINE.match(line)
        if not m:
            continue
        day = int(m.group(1))
        used = int(m.group(2))
        words = int(m.group(3))
        pct = float(m.group(4)) if m.group(4) is not None else None
        if used < 0:
            used = 0
        if words < 0:
            words = 0
        out.append((day, used, words, pct))
    return out


def _member_map(zf: zipfile.ZipFile) -> dict[str, zipfile.ZipInfo]:
    """Map real paths to zip members.

    Moon+ writes members as ``<pkg>/<n>.tag`` and keeps the real path of each
    index in ``_names.list`` (newline separated, 1-based).  Newer versions may
    store real names directly; support both.
    """
    members = {info.filename: info for info in zf.infolist()}
    mapped: dict[str, zipfile.ZipInfo] = {}
    for name, info in members.items():
        if name.endswith("_names.list"):
            prefix = name[: -len("_names.list")]
            try:
                listing = zf.read(info).decode("utf-8", "replace").splitlines()
            except Exception:
                listing = []
            for idx, real in enumerate(listing, start=1):
                real = real.strip()
                if not real:
                    continue
                tag_name = f"{prefix}{idx}.tag"
                if tag_name in members:
                    mapped[real] = members[tag_name]
    for name, info in members.items():
        mapped.setdefault(name, info)
    return mapped


def _extract_db(backup_path: str, workdir: str) -> str:
    with zipfile.ZipFile(backup_path) as zf:
        mapped = _member_map(zf)
        db_member = None
        journal_member = None
        for real, info in mapped.items():
            if real.endswith(DB_MEMBER_SUFFIX):
                db_member = info
            elif real.endswith(DB_MEMBER_SUFFIX + "-journal"):
                journal_member = info
        if db_member is None:
            raise ValueError("备份中未找到 mrbooks.db，可能不是静读天下的 .mrpro 备份")
        out = os.path.join(workdir, "mrbooks.db")
        with zf.open(db_member) as src, open(out, "wb") as dst:
            dst.write(src.read())
        if journal_member is not None:
            with zf.open(journal_member) as src, open(out + "-journal", "wb") as dst:
                dst.write(src.read())
        return out


def _open_reader(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, timeout=15)
    conn.row_factory = sqlite3.Row
    return conn


def _tables(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def read_backup(backup_path: str, workdir: str | None = None) -> dict:
    """Return the raw content of a backup as plain python structures."""
    if workdir:
        os.makedirs(workdir, exist_ok=True)
    # NOTE: tempfile.mkdtemp() applies 0o700 on Windows which can trip over
    # inherited ACLs in some sandboxes; a plain os.makedirs() is friendlier.
    tmp = os.path.join(workdir or tempfile.gettempdir(), "mrpro-" + uuid.uuid4().hex)
    os.makedirs(tmp, exist_ok=True)
    try:
        db_path = _extract_db(backup_path, tmp)
        conn = _open_reader(db_path)
        try:
            tables = _tables(conn)
            books = []
            if "books" in tables:
                for r in conn.execute(
                    "SELECT book, filename, author, description, category, addTime FROM books"
                ):
                    books.append(
                        {
                            "title": (r["book"] or "").strip(),
                            "filename": (r["filename"] or "").strip(),
                            "author": (r["author"] or "").strip(),
                            "description": (r["description"] or "").strip(),
                            "category": (r["category"] or "").strip(),
                            "add_time": (r["addTime"] or "").strip(),
                        }
                    )
            stats = []
            if "statistics" in tables:
                for r in conn.execute(
                    "SELECT filename, usedTime, readWords, dates FROM statistics"
                ):
                    stats.append(
                        {
                            "filename": (r["filename"] or "").strip(),
                            "used_ms": int(r["usedTime"] or 0),
                            "words": int(r["readWords"] or 0),
                            "days": parse_dates(r["dates"] or ""),
                        }
                    )
            return {"books": books, "stats": stats}
        finally:
            conn.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def backup_date_of(path: str) -> str:
    """Moon+ names backups like ``2026-11-24 (iFlytek EBook Cube2).mrpro``.

    The date is searched anywhere in the name because uploads are stored with a
    ``<timestamp>_`` prefix, and treating those as "today" made an old backup
    look newer than the current one.
    """
    name = os.path.basename(path)
    for m in re.finditer(r"(\d{4})-(\d{2})-(\d{2})", name):
        year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 2000 <= year <= 2100 and 1 <= month <= 12 and 1 <= day <= 31:
            return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    try:
        return datetime.date.fromtimestamp(os.path.getmtime(path)).isoformat()
    except OSError:
        return ""


def device_identity(filename: str) -> str:
    """Stable device key from a Moon+ backup name: ``... (HLTE556N).mrpro``."""
    stem = os.path.splitext(os.path.basename(filename or ""))[0]
    m = re.search(r"\(([^()]+)\)\s*$", stem)
    if m:
        return m.group(1).strip()
    m = re.match(r"^\d{4}-\d{2}-\d{2}\s*[_-]?\s*(.+)$", stem)
    if m:
        return m.group(1).strip()
    return stem.strip()


def import_backup(
    conn: sqlite3.Connection,
    backup_path: str,
    device_name: str,
    source_id: int | None = None,
    force: bool = False,
    note: str = "",
    workdir: str | None = None,
    label: str = "",
) -> dict:
    """Import one `.mrpro` file.  Returns a summary dict.

    De-duplication has two layers:

    * identical file content (SHA-256) is imported once;
    * backups are cumulative per device, so rows are *replaced* per
      (file, device, day) -- never summed.  If an older backup arrives after a
      newer one, only the days that are still missing get filled in, so old
      data can never overwrite or double-count newer data.
    """
    digest = sha256_of(backup_path)
    size = os.path.getsize(backup_path)
    existing = conn.execute(
        "SELECT id, device_id FROM imports WHERE sha256 = ?", (digest,)
    ).fetchone()
    if existing and not force:
        return {
            "skipped": True,
            "reason": "duplicate",
            "import_id": int(existing["id"]),
            "books": 0,
            "days": 0,
        }

    device_id = db.ensure_device(conn, device_name, label)
    backup_date = backup_date_of(backup_path)
    prev = conn.execute(
        "SELECT MAX(backup_date) AS d FROM imports WHERE device_id = ? AND id != ?",
        (device_id, int(existing["id"]) if existing else -1),
    ).fetchone()
    prev_max = (prev["d"] or "") if prev else ""
    stale = bool(backup_date and prev_max and backup_date < prev_max)

    now = db.now_iso()
    if existing:
        import_id = int(existing["id"])
        conn.execute(
            "UPDATE imports SET device_id = ?, source_id = ?, filename = ?, backup_date = ?, "
            "size = ?, imported_at = ?, note = ? WHERE id = ?",
            (device_id, source_id, os.path.basename(backup_path), backup_date, size, now,
             note or ("旧备份：仅补充缺失日期" if stale else ""), import_id),
        )
    else:
        cur = conn.execute(
            "INSERT INTO imports(device_id, source_id, filename, backup_date, sha256, size, "
            "imported_at, note) VALUES(?,?,?,?,?,?,?,?)",
            (device_id, source_id, os.path.basename(backup_path), backup_date, digest, size, now,
             note or ("旧备份：仅补充缺失日期" if stale else "")),
        )
        import_id = int(cur.lastrowid)
    conn.commit()

    data = read_backup(backup_path, workdir=workdir)

    # ---- books & files -------------------------------------------------
    file_cache: dict[str, int] = {
        r["key"]: int(r["id"]) for r in conn.execute("SELECT id, key FROM book_files")
    }
    books_seen = 0
    for b in data["books"]:
        filename = b["filename"]
        if not filename:
            continue
        key = file_key(filename)
        books_seen += 1
        if key in file_cache:
            fid = file_cache[key]
            conn.execute(
                "UPDATE book_files SET path = ?, last_seen = ? WHERE id = ?",
                (filename, now, fid),
            )
            # only fill metadata that is still empty
            conn.execute(
                "UPDATE books SET author = ?, description = ? "
                "WHERE id = (SELECT book_id FROM book_files WHERE id = ?) "
                "AND (author = '' OR description = '')",
                (b["author"], b["description"], fid),
            )
            conn.execute(
                "UPDATE books SET category = ? "
                "WHERE id = (SELECT book_id FROM book_files WHERE id = ?) AND category = ''",
                (b["category"], fid),
            )
            continue
        title = b["title"] or os.path.splitext(key)[0]
        cur = conn.execute(
            "INSERT INTO books(title, author, description, category, updated_at) VALUES(?,?,?,?,?)",
            (title, b["author"], b["description"], b["category"], now),
        )
        book_id = int(cur.lastrowid)
        cur = conn.execute(
            "INSERT INTO book_files(book_id, path, key, first_seen, last_seen) VALUES(?,?,?,?,?)",
            (book_id, filename, key, now, now),
        )
        file_cache[key] = int(cur.lastrowid)

    # ---- daily statistics ---------------------------------------------
    days_written = 0
    for st in data["stats"]:
        filename = st["filename"]
        if not filename or not st["days"]:
            continue
        key = file_key(filename)
        fid = file_cache.get(key)
        if fid is None:
            title = os.path.splitext(key)[0]
            cur = conn.execute(
                "INSERT INTO books(title, updated_at) VALUES(?,?)", (title, now)
            )
            book_id = int(cur.lastrowid)
            cur = conn.execute(
                "INSERT INTO book_files(book_id, path, key, first_seen, last_seen) "
                "VALUES(?,?,?,?,?)",
                (book_id, filename, key, now, now),
            )
            fid = int(cur.lastrowid)
            file_cache[key] = fid
            books_seen += 1

        rows = [(fid, device_id, d, u, w, p, import_id, now) for (d, u, w, p) in st["days"]]
        if stale:
            # older backup: only insert days we have never seen
            cur = conn.executemany(
                "INSERT OR IGNORE INTO reading_days(file_id, device_id, day, used_ms, words, "
                "percent, import_id, updated_at) VALUES(?,?,?,?,?,?,?,?)",
                rows,
            )
        else:
            cur = conn.executemany(
                "INSERT INTO reading_days(file_id, device_id, day, used_ms, words, percent, "
                "import_id, updated_at) VALUES(?,?,?,?,?,?,?,?) "
                "ON CONFLICT(file_id, device_id, day) DO UPDATE SET "
                "used_ms = excluded.used_ms, words = excluded.words, "
                "percent = COALESCE(excluded.percent, reading_days.percent), "
                "import_id = excluded.import_id, updated_at = excluded.updated_at",
                rows,
            )
        days_written += max(0, cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0)

    conn.execute(
        "UPDATE imports SET books_seen = ?, days_written = ? WHERE id = ?",
        (books_seen, days_written, import_id),
    )
    conn.commit()
    return {
        "skipped": False,
        "import_id": import_id,
        "books": books_seen,
        "days": days_written,
        "device_id": device_id,
        "backup_date": backup_date,
        "stale": stale,
        "sha256": digest,
    }

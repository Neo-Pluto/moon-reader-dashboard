"""JSON API handlers."""
from __future__ import annotations

import os
import re
import secrets
import time

from . import config, cron, db, http, mrpro, stats, sync, webdav
from .http import Response, route

IMAGE_SIGNATURES = {
    "png": b"\x89PNG\r\n\x1a\n",
    "jpg": b"\xff\xd8\xff",
    "gif": b"GIF8",
    "webp": b"RIFF",
}


def _int(value, name: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(f"参数 {name} 必须是整数")


# ------------------------------------------------------------------ misc

@route("GET", r"/api/health")
def health(ctx):
    row = ctx.conn.execute(
        "SELECT (SELECT COUNT(*) FROM books) AS books, (SELECT COUNT(*) FROM reading_days) AS days"
    ).fetchone()
    return {"ok": True, "version": config.VERSION, "books": row["books"], "days": row["days"]}


@route("GET", r"/api/overview")
def overview(ctx):
    device_id = ctx.query.get("device_id")
    return stats.overview(ctx.conn, int(device_id) if device_id else None)


# ----------------------------------------------------------------- books

@route("GET", r"/api/books")
def books(ctx):
    include_hidden = ctx.query.get("hidden", "0") == "1"
    finished_within = ctx.query.get("finished_within")
    tags = [t for t in ctx.query.get("tags", "").split(",") if t.strip()]
    return {
        "books": stats.book_list(
            ctx.conn,
            q=ctx.query.get("q", "").strip(),
            sort=ctx.query.get("sort", "recent"),
            include_hidden=include_hidden,
            status=ctx.query.get("status", "").strip(),
            finished_within_days=int(finished_within) if finished_within else None,
            tags=tags,
            tag_mode=ctx.query.get("tag_mode", "any"),
        )
    }


@route("GET", r"/api/tags")
def tags(ctx):
    return {"tags": stats.tags_summary(ctx.conn)}


@route("GET", r"/api/books/(?P<book_id>\d+)")
def book_detail(ctx, book_id):
    detail = stats.book_detail(ctx.conn, int(book_id))
    if detail is None:
        raise ValueError("书籍不存在")
    return detail


BOOK_STATUSES = ("", "unread", "reading", "finished", "dropped")


def _last_read_date(conn, book_id: int) -> str | None:
    row = conn.execute(
        "SELECT MAX(rd.day) AS d FROM reading_days rd JOIN book_files f ON f.id = rd.file_id "
        "WHERE f.book_id = ? AND rd.used_ms > 0",
        (book_id,),
    ).fetchone()
    return db.day_to_date(int(row["d"])).isoformat() if row and row["d"] is not None else None


@route("PATCH", r"/api/books/(?P<book_id>\d+)")
def book_update(ctx, book_id):
    bid = int(book_id)
    current = ctx.conn.execute("SELECT * FROM books WHERE id = ?", (bid,)).fetchone()
    if not current:
        raise ValueError("书籍不存在")
    data = ctx.json
    if "status" in data and str(data["status"]) not in BOOK_STATUSES:
        raise ValueError("书籍状态只能是 unread / reading / finished / dropped 或空")
    fields, args = [], []
    for key in ("title", "author", "description", "review", "category"):
        if key in data:
            fields.append(f"{key} = ?")
            args.append(str(data[key]).strip())
    if "progress_manual" in data:
        raw = data["progress_manual"]
        if raw in (None, ""):
            fields.append("progress_manual = NULL")
        else:
            try:
                value = float(raw)
            except (TypeError, ValueError):
                raise ValueError("进度必须是数字")
            if not 0 <= value <= 100:
                raise ValueError("进度需要在 0–100 之间")
            fields.append("progress_manual = ?")
            args.append(value)
    if "visible" in data:
        fields.append("visible = ?")
        args.append(1 if str(data["visible"]) in ("1", "true", "True") else 0)

    new_status = str(data["status"]) if "status" in data else (current["status"] or "")
    if "status" in data:
        fields.append("status = ?")
        args.append(new_status)

    if "finished_at" in data:
        if new_status != "finished":
            raise ValueError("只有「已读」的书才能设置完成日期")
        value = str(data["finished_at"] or "").strip()
        if value:
            import datetime as _dt

            try:
                _dt.date.fromisoformat(value)
            except ValueError:
                raise ValueError("完成日期格式应为 YYYY-MM-DD")
            fields.append("finished_at = ?")
            args.append(value)
        else:
            fields.append("finished_at = ?")
            args.append(_last_read_date(ctx.conn, bid))
    elif new_status == "finished" and (current["status"] or "") != "finished":
        # auto-fill with the last reading day, editable afterwards
        fields.append("finished_at = ?")
        args.append(current["finished_at"] or _last_read_date(ctx.conn, bid) or db.now_iso()[:10])
    elif "status" in data:
        fields.append("finished_at = NULL")

    if fields:
        fields.append("updated_at = datetime('now','localtime')")
        args.append(bid)
        ctx.conn.execute(f"UPDATE books SET {', '.join(fields)} WHERE id = ?", args)
        ctx.conn.commit()
    row = ctx.conn.execute("SELECT * FROM books WHERE id = ?", (bid,)).fetchone()
    return {"ok": True, "book": dict(row)}


@route("POST", r"/api/books/auto-finish")
def auto_finish(ctx):
    changed = stats.auto_finish_books(ctx.conn)
    return {"ok": True, "changed": changed}


@route("PATCH", r"/api/books/(?P<book_id>\d+)/tags")
def book_tags_set(ctx, book_id):
    bid = int(book_id)
    if not ctx.conn.execute("SELECT 1 FROM books WHERE id = ?", (bid,)).fetchone():
        raise ValueError("书籍不存在")
    raw = ctx.json.get("tags")
    if not isinstance(raw, list):
        raise ValueError("tags 必须是数组")
    cleaned, seen = [], set()
    for item in raw:
        tag = " ".join(str(item or "").split())
        if tag and tag.lower() not in seen:
            seen.add(tag.lower())
            cleaned.append(tag[:40])
    ctx.conn.execute("DELETE FROM book_tags WHERE book_id = ?", (bid,))
    ctx.conn.executemany(
        "INSERT INTO book_tags(book_id, tag, position) VALUES(?,?,?)",
        [(bid, tag, idx) for idx, tag in enumerate(cleaned)],
    )
    ctx.conn.commit()
    return {"ok": True, "tags": cleaned}


@route("POST", r"/api/books/(?P<book_id>\d+)/cover")
def book_cover(ctx, book_id):
    bid = int(book_id)
    if not ctx.conn.execute("SELECT 1 FROM books WHERE id = ?", (bid,)).fetchone():
        raise ValueError("书籍不存在")
    upload = ctx.files().get("cover")
    if not upload or not upload["data"]:
        raise ValueError("缺少 cover 文件")
    data = upload["data"]
    if len(data) > 5 * 1024 * 1024:
        raise ValueError("封面不能超过 5MB")
    ext = None
    for candidate, sig in IMAGE_SIGNATURES.items():
        if data.startswith(sig):
            if candidate == "webp" and data[8:12] != b"WEBP":
                continue
            ext = candidate
            break
    if ext is None:
        raise ValueError("仅支持 png / jpeg / webp / gif 图片")
    name = f"book{bid}_{int(time.time())}_{secrets.token_hex(4)}.{ext}"
    with open(os.path.join(config.COVERS_DIR, name), "wb") as fh:
        fh.write(data)
    old = ctx.conn.execute("SELECT cover FROM books WHERE id = ?", (bid,)).fetchone()["cover"]
    ctx.conn.execute(
        "UPDATE books SET cover = ?, updated_at = datetime('now','localtime') WHERE id = ?",
        (f"/covers/{name}", bid),
    )
    ctx.conn.commit()
    if old and old.startswith("/covers/"):
        try:
            os.remove(os.path.join(config.COVERS_DIR, os.path.basename(old)))
        except OSError:
            pass
    return {"ok": True, "cover": f"/covers/{name}"}


@route("DELETE", r"/api/books/(?P<book_id>\d+)/cover")
def book_cover_delete(ctx, book_id):
    bid = int(book_id)
    row = ctx.conn.execute("SELECT cover FROM books WHERE id = ?", (bid,)).fetchone()
    if not row:
        raise ValueError("书籍不存在")
    ctx.conn.execute("UPDATE books SET cover = '' WHERE id = ?", (bid,))
    ctx.conn.commit()
    if row["cover"].startswith("/covers/"):
        try:
            os.remove(os.path.join(config.COVERS_DIR, os.path.basename(row["cover"])))
        except OSError:
            pass
    return {"ok": True}


# ----------------------------------------------------------------- merge

@route("GET", r"/api/book-files")
def book_files(ctx):
    q = ctx.query.get("q", "").strip().lower()
    sql = """
        SELECT f.id, f.key, f.path, f.book_id, b.title,
               COALESCE(SUM(rd.used_ms), 0) AS ms
        FROM book_files f JOIN books b ON b.id = f.book_id
        LEFT JOIN reading_days rd ON rd.file_id = f.id
        {where}
        GROUP BY f.id ORDER BY ms DESC LIMIT 500
    """
    where, args = "", []
    if q:
        where = "WHERE lower(f.key) LIKE ? OR lower(b.title) LIKE ?"
        args = [f"%{q}%", f"%{q}%"]
    rows = ctx.conn.execute(sql.format(where=where), args).fetchall()
    return {"files": [dict(r) for r in rows]}


@route("POST", r"/api/merge/preview")
def merge_preview(ctx):
    data = ctx.json
    target = _int(data.get("target_book_id"), "target_book_id")
    sources = data.get("source_book_ids") or []
    return stats.merge_preview(ctx.conn, target, [int(s) for s in sources])


@route("POST", r"/api/merge/apply")
def merge_apply(ctx):
    data = ctx.json
    target = _int(data.get("target_book_id"), "target_book_id")
    sources = data.get("source_book_ids") or []
    return stats.merge_apply(ctx.conn, target, [int(s) for s in sources])


@route("GET", r"/api/merges")
def merges(ctx):
    book_id = ctx.query.get("book_id")
    return {"merges": stats.merge_history(ctx.conn, int(book_id) if book_id else None)}


@route("POST", r"/api/merges/(?P<merge_id>\d+)/undo")
def merge_undo(ctx, merge_id):
    return stats.merge_undo(ctx.conn, int(merge_id))


@route("POST", r"/api/books/(?P<book_id>\d+)/unlink-file")
def book_unlink(ctx, book_id):
    data = ctx.json
    return stats.unlink_file(ctx.conn, int(book_id), _int(data.get("file_id"), "file_id"))


# --------------------------------------------------------------- devices

@route("GET", r"/api/devices")
def devices(ctx):
    return {"devices": stats.devices_summary(ctx.conn)}


@route("PATCH", r"/api/devices/(?P<device_id>\d+)")
def device_update(ctx, device_id):
    did = int(device_id)
    if not ctx.conn.execute("SELECT 1 FROM devices WHERE id = ?", (did,)).fetchone():
        raise ValueError("设备不存在")
    data = ctx.json
    fields, args = [], []
    if "label" in data:
        fields.append("label = ?")
        args.append(str(data["label"]).strip())
    if "purchased_on" in data:
        value = str(data["purchased_on"]).strip()
        if value:
            try:
                import datetime as _d

                _d.date.fromisoformat(value)
            except ValueError:
                raise ValueError("购买日期格式应为 YYYY-MM-DD")
        fields.append("purchased_on = ?")
        args.append(value)
    if "price" in data:
        raw = data["price"]
        if raw in (None, ""):
            fields.append("price = NULL")
        else:
            try:
                price = float(raw)
            except (TypeError, ValueError):
                raise ValueError("价格必须是数字")
            if price < 0:
                raise ValueError("价格不能为负数")
            fields.append("price = ?")
            args.append(price)
    if fields:
        args.append(did)
        ctx.conn.execute(f"UPDATE devices SET {', '.join(fields)} WHERE id = ?", args)
        ctx.conn.commit()
    row = ctx.conn.execute("SELECT * FROM devices WHERE id = ?", (did,)).fetchone()
    return {"ok": True, "device": dict(row)}


@route("POST", r"/api/devices/(?P<device_id>\d+)/merge")
def device_merge(ctx, device_id):
    """Merge one device into another. Overlapping days take the larger value,
    never the sum -- the same reading session must not be counted twice."""
    src = int(device_id)
    target = _int(ctx.json.get("target_id"), "target_id")
    if src == target:
        raise ValueError("不能合并到自身")
    src_row = ctx.conn.execute("SELECT * FROM devices WHERE id = ?", (src,)).fetchone()
    tgt_row = ctx.conn.execute("SELECT * FROM devices WHERE id = ?", (target,)).fetchone()
    if not src_row or not tgt_row:
        raise ValueError("设备不存在")
    rows = ctx.conn.execute(
        "SELECT file_id, day, used_ms, words, percent FROM reading_days WHERE device_id = ?",
        (src,),
    ).fetchall()
    merged = 0
    for r in rows:
        existing = ctx.conn.execute(
            "SELECT id, used_ms, words FROM reading_days WHERE file_id = ? AND device_id = ? AND day = ?",
            (r["file_id"], target, r["day"]),
        ).fetchone()
        if existing:
            ctx.conn.execute(
                "UPDATE reading_days SET used_ms = ?, words = ?, "
                "percent = COALESCE(?, percent) WHERE id = ?",
                (max(int(existing["used_ms"]), int(r["used_ms"])),
                 max(int(existing["words"]), int(r["words"])), r["percent"], existing["id"]),
            )
        else:
            ctx.conn.execute(
                "INSERT INTO reading_days(file_id, device_id, day, used_ms, words, percent) "
                "VALUES(?,?,?,?,?,?)",
                (r["file_id"], target, r["day"], r["used_ms"], r["words"], r["percent"]),
            )
            merged += 1
    removed = ctx.conn.execute(
        "DELETE FROM reading_days WHERE device_id = ?", (src,)
    ).rowcount
    ctx.conn.execute("UPDATE imports SET device_id = ? WHERE device_id = ?", (target, src))
    ctx.conn.execute("DELETE FROM devices WHERE id = ?", (src,))
    ctx.conn.commit()
    return {"ok": True, "moved_days": merged, "overlapping_days": len(rows) - merged,
            "removed": removed}


@route("DELETE", r"/api/devices/(?P<device_id>\d+)")
def device_delete(ctx, device_id):
    did = int(device_id)
    row = ctx.conn.execute("SELECT * FROM devices WHERE id = ?", (did,)).fetchone()
    if not row:
        raise ValueError("设备不存在")
    removed = ctx.conn.execute(
        "DELETE FROM reading_days WHERE device_id = ?", (did,)
    ).rowcount
    ctx.conn.execute("UPDATE imports SET device_id = NULL WHERE device_id = ?", (did,))
    ctx.conn.execute("DELETE FROM devices WHERE id = ?", (did,))
    ctx.conn.commit()
    return {"ok": True, "removed_days": int(removed or 0)}


# --------------------------------------------------------------- sources

def _source_dict(row) -> dict:
    return {
        "id": int(row["id"]),
        "name": row["name"],
        "enabled": int(row["enabled"]),
        "url": row["url"],
        "username": row["username"],
        "remote_path": row["remote_path"],
        "schedule": row["schedule"],
        "insecure_tls": int(row["insecure_tls"]),
        "device_name": row["device_name"],
        "last_run_at": row["last_run_at"],
        "last_status": row["last_status"],
        "last_message": row["last_message"],
        "next_run_at": row["next_run_at"],
        "has_password": bool(row["password"]),
    }


@route("GET", r"/api/sources")
def sources(ctx):
    rows = ctx.conn.execute("SELECT * FROM sources ORDER BY id").fetchall()
    return {"sources": [_source_dict(r) for r in rows]}


@route("POST", r"/api/sources")
def source_create(ctx):
    data = ctx.json
    name = str(data.get("name", "")).strip() or "WebDAV"
    url = str(data.get("url", "")).strip()
    if not url:
        raise ValueError("请填写 WebDAV 地址")
    schedule = cron.validate(str(data.get("schedule", "0 4 * * *")))
    cur = ctx.conn.execute(
        "INSERT INTO sources(name, enabled, url, username, password, remote_path, schedule, "
        "insecure_tls, device_name, next_run_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
        (
            name,
            1 if str(data.get("enabled", 1)) in ("1", "true", "True") else 0,
            url,
            str(data.get("username", "")),
            str(data.get("password", "")),
            str(data.get("remote_path", "")),
            schedule,
            1 if str(data.get("insecure_tls", 1)) in ("1", "true", "True") else 0,
            str(data.get("device_name", "")),
            cron.Cron(schedule).next_after().strftime("%Y-%m-%d %H:%M:%S"),
        ),
    )
    ctx.conn.commit()
    return {"ok": True, "id": int(cur.lastrowid)}


@route("PATCH", r"/api/sources/(?P<source_id>\d+)")
def source_update(ctx, source_id):
    sid = int(source_id)
    if not ctx.conn.execute("SELECT 1 FROM sources WHERE id = ?", (sid,)).fetchone():
        raise ValueError("同步源不存在")
    data = ctx.json
    fields, args, next_run = [], [], None
    for key in ("name", "url", "username", "remote_path", "device_name"):
        if key in data:
            fields.append(f"{key} = ?")
            args.append(str(data[key]))
    if "password" in data and str(data["password"]) != "":
        fields.append("password = ?")
        args.append(str(data["password"]))
    if "enabled" in data:
        fields.append("enabled = ?")
        args.append(1 if str(data["enabled"]) in ("1", "true", "True") else 0)
    if "insecure_tls" in data:
        fields.append("insecure_tls = ?")
        args.append(1 if str(data["insecure_tls"]) in ("1", "true", "True") else 0)
    if "schedule" in data:
        schedule = cron.validate(str(data["schedule"]))
        fields.append("schedule = ?")
        args.append(schedule)
        next_run = cron.Cron(schedule).next_after()
        fields.append("next_run_at = ?")
        args.append(next_run.strftime("%Y-%m-%d %H:%M:%S") if next_run else None)
    if fields:
        args.append(sid)
        ctx.conn.execute(f"UPDATE sources SET {', '.join(fields)} WHERE id = ?", args)
        ctx.conn.commit()
    return {"ok": True}


@route("DELETE", r"/api/sources/(?P<source_id>\d+)")
def source_delete(ctx, source_id):
    ctx.conn.execute("DELETE FROM sources WHERE id = ?", (int(source_id),))
    ctx.conn.commit()
    return {"ok": True}


@route("POST", r"/api/sources/(?P<source_id>\d+)/test")
def source_test(ctx, source_id):
    row = ctx.conn.execute("SELECT * FROM sources WHERE id = ?", (int(source_id),)).fetchone()
    if not row:
        raise ValueError("同步源不存在")
    files = webdav.list_mrpro(
        row["url"], row["remote_path"], row["username"], row["password"], bool(row["insecure_tls"])
    )
    return {
        "ok": True,
        "message": f"连接成功，找到 {len(files)} 个 .mrpro 文件",
        "files": [{"name": f["name"], "size": f["size"], "modified": f["modified"]} for f in files[:50]],
    }


@route("GET", r"/api/sources/(?P<source_id>\d+)/files")
def source_files(ctx, source_id):
    row = ctx.conn.execute("SELECT * FROM sources WHERE id = ?", (int(source_id),)).fetchone()
    if not row:
        raise ValueError("同步源不存在")
    path = ctx.query.get("path", row["remote_path"])
    entries = webdav.list_dir(
        row["url"], path, row["username"], row["password"], bool(row["insecure_tls"])
    )
    return {"ok": True, "entries": entries}


@route("POST", r"/api/sources/(?P<source_id>\d+)/fetch")
def source_fetch(ctx, source_id):
    sid = int(source_id)
    if not ctx.conn.execute("SELECT 1 FROM sources WHERE id = ?", (sid,)).fetchone():
        raise ValueError("同步源不存在")
    job_id = sync.start_job("fetch", lambda job_id, conn, sid=sid: sync.fetch_source(sid, job_id, conn))
    return {"ok": True, "job_id": job_id}


# --------------------------------------------------------------- imports

@route("POST", r"/api/import")
def import_upload(ctx):
    upload = ctx.files().get("file")
    if not upload or not upload["data"]:
        raise ValueError("请选择 .mrpro 文件")
    filename = upload["filename"] or "upload.mrpro"
    if not filename.lower().endswith(".mrpro"):
        raise ValueError("只支持 .mrpro 备份文件")
    typed = ctx.form().get("device_name", "").strip()
    # The identity comes from the file name ("<date> (<device>).mrpro") so that
    # typing a different label later cannot fork a second device and
    # double-count the same reading days.
    identity = _device_identity(filename, typed)
    label = typed if typed and typed != identity else ""
    force = ctx.form().get("force", "") in ("1", "true", "on")
    config.ensure_dirs()
    safe = re.sub(r'[\\/:*?"<>|]+', "_", filename)
    path = os.path.join(config.BACKUPS_DIR, f"{int(time.time())}_{safe}")
    with open(path, "wb") as fh:
        fh.write(upload["data"])
    summary = mrpro.import_backup(
        ctx.conn, path, identity, force=force, workdir=config.TMP_DIR, note="upload", label=label
    )
    summary["auto_finished"] = stats.auto_finish_books(ctx.conn)
    return {"ok": True, "summary": summary, "device": identity, "label": label or identity}


def _device_identity(filename: str, typed: str) -> str:
    stem = os.path.splitext(os.path.basename(filename or ""))[0]
    m = re.search(r"\(([^()]+)\)\s*$", stem)
    if m:
        return m.group(1).strip()
    if typed:
        return typed
    return mrpro.device_identity(filename) or "unknown"


@route("GET", r"/api/imports")
def imports(ctx):
    rows = ctx.conn.execute(
        """
        SELECT i.id, i.filename, i.backup_date, i.imported_at, i.books_seen, i.days_written,
               i.size, i.sha256, i.note, d.name AS device, d.label AS device_label
        FROM imports i LEFT JOIN devices d ON d.id = i.device_id
        ORDER BY i.id DESC LIMIT 200
        """
    ).fetchall()
    return {"imports": [dict(r) for r in rows]}


@route("DELETE", r"/api/imports/(?P<import_id>\d+)")
def import_delete(ctx, import_id):
    iid = int(import_id)
    row = ctx.conn.execute("SELECT * FROM imports WHERE id = ?", (iid,)).fetchone()
    if not row:
        raise ValueError("导入记录不存在")
    affected = ctx.conn.execute(
        "SELECT COUNT(DISTINCT f.book_id) AS c FROM reading_days rd "
        "JOIN book_files f ON f.id = rd.file_id WHERE rd.import_id = ?",
        (iid,),
    ).fetchone()["c"]
    removed = ctx.conn.execute("DELETE FROM reading_days WHERE import_id = ?", (iid,)).rowcount
    legacy = False
    if not removed and row["device_id"]:
        # imports made before v1.1 have no per-row link; be explicit instead of
        # silently removing nothing.
        legacy = bool(
            ctx.conn.execute(
                "SELECT 1 FROM reading_days WHERE device_id = ? AND import_id IS NULL LIMIT 1",
                (row["device_id"],),
            ).fetchone()
        )
    ctx.conn.execute("DELETE FROM imports WHERE id = ?", (iid,))
    ctx.conn.commit()
    backup_path = os.path.join(config.BACKUPS_DIR, os.path.basename(row["filename"] or ""))
    if row["filename"] and os.path.isfile(backup_path):
        try:
            os.remove(backup_path)
        except OSError:
            pass
    return {
        "ok": True,
        "removed_days": int(removed or 0),
        "affected_books": int(affected or 0),
        "filename": row["filename"],
        "legacy": legacy,
    }


# ------------------------------------------------------------------ jobs

@route("GET", r"/api/jobs/(?P<job_id>\d+)")
def job(ctx, job_id):
    row = ctx.conn.execute("SELECT * FROM jobs WHERE id = ?", (int(job_id),)).fetchone()
    if not row:
        raise ValueError("任务不存在")
    return {"job": dict(row)}


"""WebDAV synchronisation and background job helpers."""
from __future__ import annotations

import datetime as _dt
import os
import re
import threading
import traceback

from . import config, cron, db, mrpro, stats, webdav


def derive_device_name(filename: str) -> str:
    """'2026-11-24 (iFlytek EBook Cube2).mrpro' -> 'iFlytek EBook Cube2'."""
    stem = os.path.splitext(os.path.basename(filename or ""))[0]
    m = re.search(r"\(([^()]+)\)\s*$", stem)
    if m:
        return m.group(1).strip()
    m = re.match(r"^\d{4}-\d{2}-\d{2}[ _-]+(.+)$", stem)
    if m:
        return m.group(1).strip()
    return stem or "unknown"


def start_job(kind: str, target) -> int:
    """Create a job row and run ``target(job_id, conn)`` in a background thread."""
    conn = config.connect()
    cur = conn.execute(
        "INSERT INTO jobs(kind, status, message) VALUES(?, 'running', '')", (kind,)
    )
    job_id = int(cur.lastrowid)
    conn.commit()
    conn.close()

    def _run() -> None:
        conn2 = config.connect()
        try:
            message = target(job_id, conn2) or "完成"
            conn2.execute(
                "UPDATE jobs SET status = 'ok', message = ?, finished_at = datetime('now','localtime') WHERE id = ?",
                (str(message), job_id),
            )
        except Exception as exc:  # noqa: BLE001 - surfaced to the UI
            conn2.execute(
                "UPDATE jobs SET status = 'error', message = ?, finished_at = datetime('now','localtime') WHERE id = ?",
                (f"{exc}\n{traceback.format_exc(limit=2)}"[:2000], job_id),
            )
        finally:
            conn2.commit()
            conn2.close()

    threading.Thread(target=_run, daemon=True, name=f"job-{job_id}").start()
    return job_id


def fetch_source(source_id: int, job_id: int | None = None, conn=None) -> str:
    """Download new .mrpro backups from a WebDAV source and import them."""
    own = conn is None
    conn = conn or config.connect()
    try:
        src = conn.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
        if not src:
            raise ValueError("同步源不存在")
        name = src["device_name"] or "unknown"
        try:
            files = webdav.list_mrpro(
                src["url"], src["remote_path"], src["username"], src["password"], bool(src["insecure_tls"])
            )
        except webdav.WebDAVError as exc:
            _record(conn, source_id, "error", str(exc))
            raise
        if not files:
            _record(conn, source_id, "ok", "远端目录没有 .mrpro 文件")
            return "远端目录没有 .mrpro 文件"

        results = []
        imported = 0
        for item in files[:20]:
            remote = (src["remote_path"] or "").rstrip("/") + "/" + item["name"] if src["remote_path"] else item["name"]
            stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
            local = os.path.join(config.BACKUPS_DIR, f"{stamp}_{_safe(item['name'])}")
            try:
                webdav.download(
                    src["url"], local, remote, src["username"], src["password"], bool(src["insecure_tls"])
                )
            except webdav.WebDAVError as exc:
                results.append(f"{item['name']}: 下载失败 {exc}")
                continue
            device = src["device_name"] or mrpro.device_identity(item["name"])
            label = ""
            try:
                summary = mrpro.import_backup(
                    conn, local, device, source_id=source_id, workdir=config.TMP_DIR, label=label
                )
            except Exception as exc:  # noqa: BLE001
                results.append(f"{item['name']}: 解析失败 {exc}")
                continue
            if summary.get("skipped"):
                results.append(f"{item['name']}: 已导入过，跳过")
            else:
                imported += 1
                results.append(f"{item['name']}: {summary['books']} 本 / {summary['days']} 天")
        message = f"新导入 {imported} 个备份。" + ("；".join(results) if results else "")
        finished = stats.auto_finish_books(conn)
        if finished:
            message += f"；自动标记 {finished} 本为已读"
        _record(conn, source_id, "ok", message, imported)
        return message
    finally:
        if own:
            conn.close()


def _safe(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', "_", name)


def _record(conn, source_id: int, status: str, message: str, imported: int = 0) -> None:
    row = conn.execute("SELECT schedule FROM sources WHERE id = ?", (source_id,)).fetchone()
    next_run = None
    if row and row["schedule"]:
        try:
            nxt = cron.Cron(row["schedule"]).next_after()
            next_run = nxt.strftime("%Y-%m-%d %H:%M:%S") if nxt else None
        except ValueError:
            next_run = None
    conn.execute(
        "UPDATE sources SET last_run_at = datetime('now','localtime'), last_status = ?, last_message = ?, "
        "next_run_at = ? WHERE id = ?",
        (status, message[:2000], next_run, source_id),
    )
    conn.commit()


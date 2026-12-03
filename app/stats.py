"""Aggregation queries: totals, per-book stats, timelines, streaks, merges."""
from __future__ import annotations

import datetime as _dt
import json
from collections import defaultdict

from . import db

HOUR_MS = 3_600_000


def _hours(ms: int) -> float:
    return round((ms or 0) / HOUR_MS, 1)


def day_date(day: int) -> str:
    return db.day_to_date(day).isoformat()


def _device_index(conn) -> dict[int, dict]:
    return {
        int(r["id"]): {"id": int(r["id"]), "name": r["name"], "label": r["label"] or r["name"]}
        for r in conn.execute("SELECT id, name, label FROM devices")
    }


def _book_progress(conn, book_id: int):
    row = conn.execute(
        """
        SELECT rd.percent FROM reading_days rd
        JOIN book_files f ON f.id = rd.file_id
        WHERE f.book_id = ? AND rd.percent IS NOT NULL
        ORDER BY rd.day DESC, rd.id DESC LIMIT 1
        """,
        (book_id,),
    ).fetchone()
    return float(row["percent"]) if row and row["percent"] is not None else None


def totals(conn) -> dict:
    row = conn.execute(
        """
        SELECT COALESCE(SUM(used_ms), 0) AS ms,
               COALESCE(SUM(words), 0) AS words,
               COUNT(DISTINCT CASE WHEN used_ms > 0 THEN day END) AS active_days,
               MIN(CASE WHEN used_ms > 0 THEN day END) AS first_day,
               MAX(CASE WHEN used_ms > 0 THEN day END) AS last_day
        FROM reading_days
        """
    ).fetchone()
    books = conn.execute("SELECT COUNT(*) AS c FROM books WHERE visible = 1").fetchone()["c"]
    return {
        "ms": int(row["ms"]),
        "hours": _hours(row["ms"]),
        "words": int(row["words"]),
        "books": int(books),
        "active_days": int(row["active_days"]),
        "first_date": day_date(row["first_day"]) if row["first_day"] is not None else None,
        "last_date": day_date(row["last_day"]) if row["last_day"] is not None else None,
    }


def _sum_between(conn, start: int, end: int) -> int:
    row = conn.execute(
        "SELECT COALESCE(SUM(used_ms), 0) AS ms FROM reading_days WHERE day BETWEEN ? AND ?",
        (start, end),
    ).fetchone()
    return int(row["ms"])


def _streaks(conn) -> dict:
    days = [
        int(r["day"])
        for r in conn.execute(
            "SELECT day FROM reading_days WHERE used_ms > 0 GROUP BY day ORDER BY day"
        )
    ]
    if not days:
        return {"current": 0, "longest": 0, "longest_start": None, "longest_end": None}
    longest = run = 1
    best_start = best_end = days[0]
    start = days[0]
    for prev, cur in zip(days, days[1:]):
        if cur == prev + 1:
            run += 1
        else:
            run = 1
            start = cur
        if run > longest:
            longest, best_start, best_end = run, start, cur
    today = db.today_day()
    current = 0
    if days[-1] in (today, today - 1):
        current = 1
        for prev, cur in zip(reversed(days[:-1]), reversed(days)):
            if prev == cur - 1:
                current += 1
            else:
                break
    return {
        "current": current,
        "longest": longest,
        "longest_start": day_date(best_start),
        "longest_end": day_date(best_end),
    }


def _daily_map(conn, start: int, end: int, device_id: int | None = None) -> dict[int, dict[int, int]]:
    sql = (
        "SELECT day, device_id, SUM(used_ms) AS ms FROM reading_days "
        "WHERE day BETWEEN ? AND ?"
    )
    args: list = [start, end]
    if device_id:
        sql += " AND device_id = ?"
        args.append(int(device_id))
    sql += " GROUP BY day, device_id"
    out: dict[int, dict[int, int]] = defaultdict(dict)
    for r in conn.execute(sql, args):
        out[int(r["day"])][int(r["device_id"])] = int(r["ms"])
    return out


def _book_tags(conn, book_id: int) -> list[str]:
    return [
        r["tag"]
        for r in conn.execute(
            "SELECT tag FROM book_tags WHERE book_id = ? ORDER BY position, id", (book_id,)
        )
    ]


def book_row(conn, row) -> dict:
    bid = int(row["id"])
    auto = _book_progress(conn, bid)
    manual = row["progress_manual"] if "progress_manual" in row.keys() else None
    manual = float(manual) if manual is not None else None
    # auto progress from the backup wins, but only when it is meaningful (>1%)
    effective = auto if (auto is not None and auto > 1) else manual
    return {
        "id": bid,
        "title": row["title"] or "",
        "author": row["author"] or "",
        "cover": row["cover"] or "",
        "visible": int(row["visible"]),
        "status": (row["status"] or "") if "status" in row.keys() else "",
        "finished_at": (row["finished_at"] if "finished_at" in row.keys() else None),
        "category": (row["category"] or "") if "category" in row.keys() else "",
        "tags": _book_tags(conn, bid),
        "ms": int(row["ms"] or 0),
        "hours": _hours(row["ms"]),
        "words": int(row["words"] or 0),
        "days": int(row["days"] or 0),
        "last_date": day_date(row["last_day"]) if row["last_day"] is not None else None,
        "progress": effective,
        "progress_auto": auto,
        "progress_manual": manual,
        "file_count": int(row["file_count"] or 0),
        "device_count": int(row["device_count"] or 0),
    }


_BOOK_SQL = """
SELECT b.id, b.title, b.author, b.cover, b.visible, b.status, b.finished_at, b.category,
       b.progress_manual,
       COALESCE(SUM(rd.used_ms), 0) AS ms,
       COALESCE(SUM(rd.words), 0) AS words,
       COUNT(DISTINCT CASE WHEN rd.used_ms > 0 THEN rd.day END) AS days,
       MAX(CASE WHEN rd.used_ms > 0 THEN rd.day END) AS last_day,
       (SELECT COUNT(*) FROM book_files f2 WHERE f2.book_id = b.id) AS file_count,
       (SELECT COUNT(DISTINCT rd2.device_id) FROM reading_days rd2
          JOIN book_files f3 ON f3.id = rd2.file_id
         WHERE f3.book_id = b.id AND rd2.used_ms > 0) AS device_count
FROM books b
LEFT JOIN book_files f ON f.book_id = b.id
LEFT JOIN reading_days rd ON rd.file_id = f.id
WHERE {where}
GROUP BY b.id
"""


def auto_finish_books(conn, threshold: float = 97.0) -> int:
    """Mark books whose latest progress is >= threshold as finished.

    Only books with an unset status are touched, so a manual choice such as
    「在读」or「弃读」is never overridden.  The finish date is the last day the
    book was actually read, and can be edited afterwards.
    """
    rows = conn.execute(
        """
        SELECT b.id,
               (SELECT rd.percent FROM reading_days rd
                  JOIN book_files f ON f.id = rd.file_id
                 WHERE f.book_id = b.id AND rd.percent IS NOT NULL
                 ORDER BY rd.day DESC, rd.id DESC LIMIT 1) AS pct,
               (SELECT MAX(rd.day) FROM reading_days rd
                  JOIN book_files f ON f.id = rd.file_id
                 WHERE f.book_id = b.id AND rd.used_ms > 0) AS last_day
        FROM books b
        WHERE COALESCE(b.status, '') = ''
        """
    ).fetchall()
    changed = 0
    for row in rows:
        if row["pct"] is None or row["last_day"] is None:
            continue
        if float(row["pct"]) >= threshold:
            conn.execute(
                "UPDATE books SET status = 'finished', finished_at = ?, "
                "updated_at = datetime('now','localtime') WHERE id = ?",
                (day_date(int(row["last_day"])), int(row["id"])),
            )
            changed += 1
    if changed:
        conn.commit()
    return changed


def book_list(
    conn,
    q: str = "",
    sort: str = "recent",
    include_hidden: bool = False,
    status: str = "",
    finished_within_days: int | None = None,
    tags: list[str] | None = None,
    tag_mode: str = "any",
) -> list[dict]:
    where = "1 = 1" if include_hidden else "b.visible = 1"
    args: list = []
    if q:
        where += " AND (lower(b.title) LIKE ? OR lower(b.author) LIKE ?)"
        like = f"%{q.lower()}%"
        args += [like, like]
    if status:
        where += " AND b.status = ?"
        args.append(status)
    if finished_within_days is not None:
        where += " AND b.finished_at IS NOT NULL AND date(b.finished_at) >= date('now','localtime', ?)"
        args.append(f"-{int(finished_within_days)} day")
    wanted = [t.strip() for t in (tags or []) if t and t.strip()]
    if wanted:
        placeholders = ",".join("?" * len(wanted))
        if tag_mode == "all" and len(wanted) > 1:
            where += (
                f" AND b.id IN (SELECT book_id FROM book_tags WHERE tag IN ({placeholders}) "
                f"GROUP BY book_id HAVING COUNT(DISTINCT tag) = ?)"
            )
            args += wanted + [len(wanted)]
        else:
            where += f" AND b.id IN (SELECT book_id FROM book_tags WHERE tag IN ({placeholders}))"
            args += wanted
    order = {
        "title": "b.title COLLATE NOCASE ASC",
        "time": "ms DESC",
        "progress": "ms DESC",
        "finished": "b.finished_at DESC NULLS LAST",
        "recent": "last_day DESC NULLS LAST",
    }.get(sort, "last_day DESC NULLS LAST")
    rows = conn.execute(_BOOK_SQL.format(where=where) + f" ORDER BY {order}", args).fetchall()
    return [book_row(conn, r) for r in rows]


def tags_summary(conn) -> list[dict]:
    return [
        {"tag": r["tag"], "count": int(r["c"])}
        for r in conn.execute(
            "SELECT tag, COUNT(*) AS c FROM book_tags GROUP BY tag ORDER BY c DESC, tag ASC"
        )
    ]


def book_detail(conn, book_id: int) -> dict | None:
    row = conn.execute(
        _BOOK_SQL.format(where="b.id = ?"), (book_id,)
    ).fetchone()
    if not row:
        return None
    devices = _device_index(conn)
    files = []
    for r in conn.execute(
        """
        SELECT f.id, f.key, f.path,
               COALESCE(SUM(rd.used_ms), 0) AS ms,
               COUNT(DISTINCT CASE WHEN rd.used_ms > 0 THEN rd.day END) AS days,
               MAX(CASE WHEN rd.used_ms > 0 THEN rd.day END) AS last_day
        FROM book_files f
        LEFT JOIN reading_days rd ON rd.file_id = f.id
        WHERE f.book_id = ? GROUP BY f.id ORDER BY ms DESC
        """,
        (book_id,),
    ):
        fid = int(r["id"])
        prow = conn.execute(
            "SELECT percent FROM reading_days WHERE file_id = ? AND percent IS NOT NULL "
            "ORDER BY day DESC, id DESC LIMIT 1",
            (fid,),
        ).fetchone()
        files.append(
            {
                "id": fid,
                "key": r["key"],
                "path": r["path"],
                "ms": int(r["ms"] or 0),
                "hours": _hours(r["ms"]),
                "days": int(r["days"] or 0),
                "progress": float(prow["percent"]) if prow else None,
                "last_date": day_date(r["last_day"]) if r["last_day"] is not None else None,
            }
        )

    per_device: dict[int, dict] = {}
    timeline: dict[int, dict] = {}
    for r in conn.execute(
        """
        SELECT rd.day, rd.device_id, SUM(rd.used_ms) AS ms, MAX(rd.percent) AS pct
        FROM reading_days rd JOIN book_files f ON f.id = rd.file_id
        WHERE f.book_id = ? GROUP BY rd.day, rd.device_id ORDER BY rd.day DESC
        """,
        (book_id,),
    ):
        did, day, ms = int(r["device_id"]), int(r["day"]), int(r["ms"] or 0)
        info = devices.get(did, {"id": did, "name": f"#{did}", "label": f"#{did}"})
        d = per_device.setdefault(did, {"id": did, "name": info["name"], "label": info["label"],
                                        "ms": 0, "days": 0})
        d["ms"] += ms
        d["days"] += 1
        t = timeline.setdefault(day, {"day": day, "date": day_date(day), "ms": 0,
                                      "percent": None, "devices": []})
        t["ms"] += ms
        t["devices"].append({"id": did, "name": info["name"], "label": info["label"], "ms": ms})
        if r["pct"] is not None and (t["percent"] is None or float(r["pct"]) > t["percent"]):
            t["percent"] = float(r["pct"])

    book = book_row(conn, row)
    meta = conn.execute(
        "SELECT description, review, created_at, updated_at FROM books WHERE id = ?", (book_id,)
    ).fetchone()
    book.update(
        {
            "description": meta["description"] or "",
            "review": meta["review"] or "",
            "created_at": meta["created_at"],
            "updated_at": meta["updated_at"],
        }
    )
    return {
        "book": book,
        "totals": {
            "ms": book["ms"],
            "hours": book["hours"],
            "words": book["words"],
            "days": book["days"],
            "progress": book["progress"],
            "first_date": day_date(
                conn.execute(
                    "SELECT MIN(day) AS d FROM reading_days rd JOIN book_files f "
                    "ON f.id = rd.file_id WHERE f.book_id = ? AND rd.used_ms > 0",
                    (book_id,),
                ).fetchone()["d"]
            )
            if book["ms"]
            else None,
            "last_date": book["last_date"],
        },
        "files": files,
        "devices": sorted(per_device.values(), key=lambda x: -x["ms"]),
        "timeline": [timeline[d] for d in sorted(timeline, reverse=True)][:400],
    }


def overview(conn, device_id: int | None = None) -> dict:
    today = db.today_day()
    daily = _daily_map(conn, today - 364, today, device_id)
    days = [today - i for i in range(364, -1, -1)]
    series = []
    for d in days:
        per = daily.get(d, {})
        series.append(
            {"date": day_date(d), "ms": sum(per.values()), "devices": {str(k): v for k, v in per.items()}}
        )

    devices = _device_index(conn)
    dev_rows = []
    total_ms = 0
    for r in conn.execute(
        "SELECT device_id, SUM(used_ms) AS ms, COUNT(DISTINCT CASE WHEN used_ms > 0 THEN day END) AS days "
        "FROM reading_days GROUP BY device_id ORDER BY ms DESC"
    ):
        ms = int(r["ms"] or 0)
        total_ms += ms
        info = devices.get(int(r["device_id"]), {"id": int(r["device_id"]), "name": "?", "label": "?"})
        dev_rows.append(
            {"id": info["id"], "name": info["name"], "label": info["label"], "ms": ms,
             "days": int(r["days"]), "percent": 0.0}
        )
    for d in dev_rows:
        d["percent"] = round(d["ms"] * 100.0 / total_ms, 1) if total_ms else 0.0

    top = []
    for r in conn.execute(
        _BOOK_SQL.format(where="b.visible = 1") + " ORDER BY ms DESC LIMIT 8"
    ):
        if int(r["ms"] or 0) > 0:
            top.append(book_row(conn, r))

    recent = []
    for r in conn.execute(
        """
        SELECT rd.day, f.book_id, b.title, SUM(rd.used_ms) AS ms
        FROM reading_days rd
        JOIN book_files f ON f.id = rd.file_id
        JOIN books b ON b.id = f.book_id
        WHERE rd.used_ms > 0
        GROUP BY rd.day, f.book_id
        ORDER BY rd.day DESC, ms DESC LIMIT 20
        """
    ):
        book_id, day = int(r["book_id"]), int(r["day"])
        devs = []
        for d in conn.execute(
            """
            SELECT rd.device_id, SUM(rd.used_ms) AS ms
            FROM reading_days rd JOIN book_files f ON f.id = rd.file_id
            WHERE f.book_id = ? AND rd.day = ? AND rd.used_ms > 0
            GROUP BY rd.device_id ORDER BY ms DESC
            """,
            (book_id, day),
        ):
            info = devices.get(int(d["device_id"]), {"id": 0, "name": "?", "label": "?"})
            devs.append({"id": info["id"], "name": info["name"], "label": info["label"],
                         "ms": int(d["ms"])})
        recent.append(
            {"book_id": book_id, "title": r["title"], "date": day_date(day),
             "ms": int(r["ms"]), "devices": devs}
        )

    month_start = _dt.date.today().replace(day=1)
    finished_total = conn.execute(
        "SELECT COUNT(*) AS c FROM books WHERE visible = 1 AND status = 'finished'"
    ).fetchone()["c"]
    finished_30 = conn.execute(
        "SELECT COUNT(*) AS c FROM books WHERE visible = 1 AND status = 'finished' "
        "AND finished_at IS NOT NULL AND date(finished_at) >= date('now','localtime','-30 day')"
    ).fetchone()["c"]
    status_counts = {
        (r["status"] or ""): int(r["c"])
        for r in conn.execute(
            "SELECT status, COUNT(*) AS c FROM books WHERE visible = 1 GROUP BY status"
        )
    }
    return {
        "totals": totals(conn),
        "today": {"ms": _sum_between(conn, today, today), "date": day_date(today)},
        "week": {"ms": _sum_between(conn, today - 6, today)},
        "month": {"ms": _sum_between(conn, db.date_to_day(month_start), today)},
        "streak": _streaks(conn),
        "devices": dev_rows,
        "daily": series,
        "top_books": top,
        "recent": recent,
        "finished": {"total": int(finished_total), "last30": int(finished_30)},
        "status_counts": status_counts,
        "device_filter": int(device_id) if device_id else None,
    }


def devices_summary(conn) -> list[dict]:
    out = []
    for r in conn.execute(
        """
        SELECT d.id, d.name, d.label, d.purchased_on, d.price,
               COALESCE(SUM(rd.used_ms), 0) AS ms,
               COUNT(DISTINCT CASE WHEN rd.used_ms > 0 THEN rd.day END) AS days,
               COUNT(DISTINCT f.book_id) AS books,
               MAX(CASE WHEN rd.used_ms > 0 THEN rd.day END) AS last_day,
               (SELECT COUNT(*) FROM imports i WHERE i.device_id = d.id) AS imports
        FROM devices d
        LEFT JOIN reading_days rd ON rd.device_id = d.id
        LEFT JOIN book_files f ON f.id = rd.file_id
        GROUP BY d.id ORDER BY (d.purchased_on IS NULL OR d.purchased_on = '') ASC,
                               d.purchased_on DESC, ms DESC
        """
    ):
        ms = int(r["ms"] or 0)
        hours = ms / HOUR_MS
        purchased = r["purchased_on"] or ""
        price = float(r["price"]) if r["price"] is not None else None
        days_owned = None
        utilization = None
        if purchased:
            try:
                start = _dt.date.fromisoformat(purchased)
                days_owned = max(1, (_dt.date.today() - start).days + 1)
                utilization = round(min(100.0, int(r["days"] or 0) * 100.0 / days_owned), 1)
            except ValueError:
                days_owned = None
        cost_per_hour = round(price / hours, 2) if (price is not None and hours > 0) else None
        out.append(
            {"id": int(r["id"]), "name": r["name"], "label": r["label"] or r["name"],
             "ms": ms, "hours": _hours(ms), "days": int(r["days"] or 0),
             "books": int(r["books"] or 0),
             "last_date": day_date(r["last_day"]) if r["last_day"] is not None else None,
             "imports": int(r["imports"] or 0),
             "purchased_on": purchased, "price": price,
             "days_owned": days_owned, "utilization": utilization,
             "cost_per_hour": cost_per_hour}
        )
    return out


# --------------------------------------------------------------- merging

def _book_totals(conn, book_id: int) -> tuple[int, int]:
    row = conn.execute(
        """
        SELECT COALESCE(SUM(rd.used_ms), 0) AS ms,
               COUNT(DISTINCT CASE WHEN rd.used_ms > 0 THEN rd.day END) AS days
        FROM reading_days rd JOIN book_files f ON f.id = rd.file_id
        WHERE f.book_id = ?
        """,
        (book_id,),
    ).fetchone()
    return int(row["ms"] or 0), int(row["days"] or 0)


def merge_preview(conn, target_id: int, source_ids: list[int]) -> dict:
    ids = [int(i) for i in source_ids if int(i) != int(target_id)]
    target = conn.execute("SELECT id, title FROM books WHERE id = ?", (target_id,)).fetchone()
    if not target:
        raise ValueError("目标书籍不存在")
    sources = []
    for sid in ids:
        row = conn.execute("SELECT id, title FROM books WHERE id = ?", (sid,)).fetchone()
        if row:
            ms, days = _book_totals(conn, sid)
            sources.append({"id": sid, "title": row["title"], "ms": ms, "days": days})
    before_ms, before_days = _book_totals(conn, target_id)

    all_ids = [int(target_id)] + [s["id"] for s in sources]
    placeholders = ",".join("?" * len(all_ids))
    today = db.today_day()
    daily = []
    per_day: dict[int, dict[int, int]] = defaultdict(dict)
    for r in conn.execute(
        f"""
        SELECT rd.day, f.book_id, SUM(rd.used_ms) AS ms
        FROM reading_days rd JOIN book_files f ON f.id = rd.file_id
        WHERE f.book_id IN ({placeholders}) AND rd.day >= ? AND rd.used_ms > 0
        GROUP BY rd.day, f.book_id
        """,
        (*all_ids, today - 60),
    ):
        per_day[int(r["day"])][int(r["book_id"])] = int(r["ms"])
    for d in sorted(per_day, reverse=True):
        daily.append(
            {"date": day_date(d),
             "per_book": {str(k): v for k, v in per_day[d].items()},
             "total": sum(per_day[d].values())}
        )

    after = conn.execute(
        f"""
        SELECT COALESCE(SUM(rd.used_ms), 0) AS ms,
               COUNT(DISTINCT CASE WHEN rd.used_ms > 0 THEN rd.day END) AS days,
               COUNT(DISTINCT rd.file_id) AS files,
               COUNT(DISTINCT rd.device_id) AS devs
        FROM reading_days rd JOIN book_files f ON f.id = rd.file_id
        WHERE f.book_id IN ({placeholders})
        """,
        tuple(all_ids),
    ).fetchone()
    return {
        "target": {"id": int(target_id), "title": target["title"], "ms": before_ms, "days": before_days},
        "sources": sources,
        "before": {"target_ms": before_ms, "target_days": before_days},
        "after": {"ms": int(after["ms"] or 0), "days": int(after["days"] or 0),
                  "file_count": int(after["files"] or 0), "device_count": int(after["devs"] or 0)},
        "daily": daily,
    }


def _inherit_metadata(conn, target_id: int, src_row) -> None:
    """Carry status / review / cover / manual progress / tags over to the target.

    Values already present on the target always win; tags are unioned.
    """
    tgt = conn.execute(
        "SELECT status, finished_at, review, cover, progress_manual FROM books WHERE id = ?",
        (target_id,),
    ).fetchone()
    fields, args = [], []
    if not (tgt["status"] or "") and (src_row["status"] or ""):
        fields += ["status = ?", "finished_at = ?"]
        args += [src_row["status"], src_row["finished_at"]]
    if not (tgt["review"] or "") and (src_row["review"] or ""):
        fields.append("review = ?")
        args.append(src_row["review"])
    if not (tgt["cover"] or "") and (src_row["cover"] or ""):
        fields.append("cover = ?")
        args.append(src_row["cover"])
    if tgt["progress_manual"] is None and src_row["progress_manual"] is not None:
        fields.append("progress_manual = ?")
        args.append(src_row["progress_manual"])
    if fields:
        args.append(target_id)
        conn.execute(f"UPDATE books SET {', '.join(fields)} WHERE id = ?", args)

    existing = {r["tag"] for r in conn.execute("SELECT tag FROM book_tags WHERE book_id = ?", (target_id,))}
    pos = conn.execute(
        "SELECT COALESCE(MAX(position), -1) AS p FROM book_tags WHERE book_id = ?", (target_id,)
    ).fetchone()["p"]
    for r in conn.execute(
        "SELECT tag FROM book_tags WHERE book_id = ? ORDER BY position, id", (src_row["id"],)
    ):
        if r["tag"] in existing:
            continue
        pos += 1
        conn.execute(
            "INSERT OR IGNORE INTO book_tags(book_id, tag, position) VALUES(?,?,?)",
            (target_id, r["tag"], pos),
        )
        existing.add(r["tag"])


def merge_apply(conn, target_id: int, source_ids: list[int]) -> dict:
    ids = [int(i) for i in source_ids if int(i) != int(target_id)]
    if not ids:
        return {"ok": True, "files_moved": 0, "books_removed": 0, "ms": 0}
    target_row = conn.execute("SELECT title FROM books WHERE id = ?", (target_id,)).fetchone()
    moved = 0
    snapshot_books = []
    moves = []
    for sid in ids:
        src_row = conn.execute(
            "SELECT id, title, author, description, cover, visible, created_at, status, "
            "finished_at, review, progress_manual FROM books WHERE id = ?",
            (sid,),
        ).fetchone()
        if not src_row:
            continue
        snapshot_books.append(dict(src_row))
        snapshot_books[-1]["tags"] = _book_tags(conn, sid)
        for fr in conn.execute("SELECT id FROM book_files WHERE book_id = ?", (sid,)):
            moves.append({"file_id": int(fr["id"]), "book_id": sid})
        cur = conn.execute(
            "UPDATE book_files SET book_id = ? WHERE book_id = ?", (target_id, sid)
        )
        moved += cur.rowcount
        # keep the longest description/author if target lacks one
        src = conn.execute("SELECT author, description FROM books WHERE id = ?", (sid,)).fetchone()
        tgt = conn.execute("SELECT author, description FROM books WHERE id = ?", (target_id,)).fetchone()
        if src and tgt:
            conn.execute(
                "UPDATE books SET author = ?, description = ? WHERE id = ?",
                (tgt["author"] or src["author"], tgt["description"] or src["description"], target_id),
            )
        _inherit_metadata(conn, target_id, src_row)
        conn.execute("DELETE FROM books WHERE id = ?", (sid,))
    if snapshot_books:
        payload = json.dumps(
            {
                "target_title": target_row["title"] if target_row else "",
                "sources": snapshot_books,
                "moves": moves,
            },
            ensure_ascii=False,
        )
        conn.execute(
            "INSERT INTO merge_log(target_book_id, payload) VALUES(?, ?)", (target_id, payload)
        )
    conn.commit()
    ms, _ = _book_totals(conn, target_id)
    return {"ok": True, "files_moved": moved, "books_removed": len(snapshot_books), "ms": ms}


def merge_history(conn, book_id: int | None = None) -> list[dict]:
    sql = "SELECT id, target_book_id, payload, created_at FROM merge_log"
    args: list = []
    if book_id is not None:
        sql += " WHERE target_book_id = ?"
        args.append(int(book_id))
    sql += " ORDER BY id DESC LIMIT 50"
    out = []
    for row in conn.execute(sql, args):
        try:
            data = json.loads(row["payload"])
        except Exception:
            data = {"sources": [], "moves": []}
        out.append(
            {
                "id": int(row["id"]),
                "target_book_id": int(row["target_book_id"]),
                "target_title": data.get("target_title", ""),
                "sources": [
                    {"id": int(b.get("id", 0)), "title": b.get("title", "")}
                    for b in data.get("sources", [])
                ],
                "file_count": len(data.get("moves", [])),
                "created_at": row["created_at"],
            }
        )
    return out


def merge_undo(conn, merge_id: int) -> dict:
    row = conn.execute(
        "SELECT id, target_book_id, payload FROM merge_log WHERE id = ?", (int(merge_id),)
    ).fetchone()
    if not row:
        raise ValueError("合并记录不存在（可能已撤销）")
    data = json.loads(row["payload"] or "{}")
    restored = 0
    for book in data.get("sources", []):
        conn.execute(
            "INSERT OR REPLACE INTO books(id, title, author, description, cover, visible, "
            "status, review, finished_at, progress_manual, created_at, updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,datetime('now','localtime'))",
            (
                int(book.get("id")),
                book.get("title", ""),
                book.get("author", ""),
                book.get("description", ""),
                book.get("cover", ""),
                int(book.get("visible", 1) or 0),
                book.get("status", "") or "",
                book.get("review", "") or "",
                book.get("finished_at"),
                book.get("progress_manual"),
                book.get("created_at"),
            ),
        )
        conn.execute("DELETE FROM book_tags WHERE book_id = ?", (int(book.get("id")),))
        for idx, tag in enumerate(book.get("tags") or []):
            conn.execute(
                "INSERT OR IGNORE INTO book_tags(book_id, tag, position) VALUES(?,?,?)",
                (int(book.get("id")), tag, idx),
            )
        restored += 1
    files = 0
    for mv in data.get("moves", []):
        conn.execute(
            "UPDATE book_files SET book_id = ? WHERE id = ?",
            (int(mv["book_id"]), int(mv["file_id"])),
        )
        files += 1
    conn.execute("DELETE FROM merge_log WHERE id = ?", (int(merge_id),))
    conn.commit()
    return {"ok": True, "restored_books": restored, "files_restored": files}


def unlink_file(conn, book_id: int, file_id: int) -> dict:
    row = conn.execute(
        "SELECT id, key, path FROM book_files WHERE id = ? AND book_id = ?", (file_id, book_id)
    ).fetchone()
    if not row:
        raise ValueError("文件不属于该书")
    title = conn.execute("SELECT title FROM books WHERE id = ?", (book_id,)).fetchone()["title"]
    base = title or row["key"]
    new_title = f"{base} (拆分)"
    cur = conn.execute("INSERT INTO books(title, updated_at) VALUES(?, datetime('now','localtime'))", (new_title,))
    new_id = int(cur.lastrowid)
    conn.execute("UPDATE book_files SET book_id = ? WHERE id = ?", (new_id, file_id))
    conn.commit()
    return {"ok": True, "new_book_id": new_id}


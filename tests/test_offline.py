"""Offline end-to-end tests: synthetic .mrpro fixtures + in-process WSGI calls.

Run with:  python tests/test_offline.py
No network, no Docker, no personal data required.
"""
from __future__ import annotations

import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import uuid
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

TEST_DATA = os.path.join(ROOT, "data", "_offline_test")
os.environ["MR_DATA_DIR"] = TEST_DATA

from app import config, db, mrpro, stats  # noqa: E402

PKG = "com.flyersoft.moonreaderp"


def build_mrpro(path: str, books: list[tuple[str, str, str, str]], stats_rows: list[tuple[str, int, int, str]]):
    """Create a minimal but structurally faithful .mrpro backup."""
    # NOTE: tempfile.mkdtemp() applies 0o700 which breaks under some sandbox ACLs.
    tmp = os.path.join(TEST_DATA, "fixture-" + uuid.uuid4().hex)
    os.makedirs(tmp, exist_ok=True)
    db_path = os.path.join(tmp, "mrbooks.db")
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        CREATE TABLE books (_id integer primary key autoincrement, book text, filename text,
            lowerFilename text, author text, description text, category text, thumbFile text,
            coverFile text, addTime text, favorite text, downloadUrl text, rate text,
            bak1 text, bak2 text);
        CREATE TABLE statistics (_id integer primary key autoincrement, filename text,
            usedTime NUMERIC, readWords NUMERIC, dates text);
        """
    )
    for row in books:
        title, filename, author, desc = row[:4]
        category = row[4] if len(row) > 4 else ""
        conn.execute(
            "INSERT INTO books(book, filename, lowerFilename, author, description, category) "
            "VALUES(?,?,?,?,?,?)",
            (title, filename, filename.lower(), author, desc, category),
        )
    for filename, used, words, dates in stats_rows:
        conn.execute(
            "INSERT INTO statistics(filename, usedTime, readWords, dates) VALUES(?,?,?,?)",
            (filename, used, words, dates),
        )
    conn.commit()
    conn.close()

    names = [f"{PKG}/shared_prefs/sample.xml", f"{PKG}/databases/mrbooks.db"]
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{PKG}/1.tag", "<map/>")
        zf.write(db_path, f"{PKG}/2.tag")
        zf.writestr(f"{PKG}/_names.list", "\n".join(names) + "\n")
    shutil.rmtree(tmp, ignore_errors=True)
    return path


def reset_db():
    if os.path.isdir(TEST_DATA):
        shutil.rmtree(TEST_DATA, ignore_errors=True)
    config.ensure_dirs()


def wsgi_call(path: str, method: str = "GET", body: bytes = b"", content_type: str = "", query: str = ""):
    from app import server

    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": query,
        "SERVER_NAME": "test",
        "SERVER_PORT": "80",
        "SERVER_PROTOCOL": "HTTP/1.1",
        "wsgi.url_scheme": "http",
        "wsgi.input": io.BytesIO(body),
        "CONTENT_LENGTH": str(len(body)),
        "CONTENT_TYPE": content_type,
    }
    captured = {}

    def start_response(status, headers):
        captured["status"] = status
        captured["headers"] = headers

    payload = b"".join(server.app(environ, start_response))
    return int(captured["status"].split()[0]), payload


def multipart(fields: dict, files: dict) -> tuple[bytes, str]:
    import uuid

    boundary = "----test" + uuid.uuid4().hex
    out = b""
    for k, v in fields.items():
        out += f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    for k, (name, blob) in files.items():
        out += (
            f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; filename="{name}"\r\n'
            f"Content-Type: application/octet-stream\r\n\r\n"
        ).encode() + blob + b"\r\n"
    out += f"--{boundary}--\r\n".encode()
    return out, f"multipart/form-data; boundary={boundary}"


# ------------------------------------------------------------------ tests

def test_import_two_devices():
    reset_db()
    day1, day2 = db.date_to_day(__import__("datetime").date(2026, 11, 20)), db.date_to_day(
        __import__("datetime").date(2026, 11, 21)
    )
    phone = os.path.join(TEST_DATA, "phone.mrpro")
    build_mrpro(
        phone,
        [("时间简史", "/sdcard/时间简史.txt", "霍金", "简介A")],
        [("/sdcard/时间简史.txt", 3600_000, 1200, f"{day1}|3600000@1200 #10.0%\n{day2}|1800000@600\n")],
    )
    tablet = os.path.join(TEST_DATA, "tablet.mrpro")
    build_mrpro(
        tablet,
        [("时间简史", "/sdcard/Books/时间简史.txt", "霍金", "")],
        [("/sdcard/Books/时间简史.txt", 7200_000, 2400, f"{day1}|7200000@2400 #12.5%\n")],
    )

    conn = config.connect()
    r1 = mrpro.import_backup(conn, phone, "手机", workdir=config.TMP_DIR)
    r2 = mrpro.import_backup(conn, tablet, "平板", workdir=config.TMP_DIR)
    assert not r1["skipped"] and r1["days"] == 2, r1
    assert not r2["skipped"] and r2["days"] == 1, r2

    # same basename on both devices -> one book, two device rows
    books = stats.book_list(conn)
    assert len(books) == 1, books
    book = books[0]
    assert book["ms"] == 3600_000 + 7200_000 + 1800_000, book["ms"]
    assert book["device_count"] == 2, book

    detail = stats.book_detail(conn, book["id"])
    assert len(detail["devices"]) == 2, detail["devices"]
    first_day = [t for t in detail["timeline"] if t["day"] == day1][0]
    assert len(first_day["devices"]) == 2, first_day
    assert first_day["ms"] == 3600_000 + 7200_000, first_day
    assert detail["book"]["progress"] == 12.5, detail["book"]["progress"]

    # re-import is deduplicated by SHA-256
    again = mrpro.import_backup(conn, phone, "手机", workdir=config.TMP_DIR)
    assert again["skipped"] is True, again

    # a new backup for the same device replaces that day instead of adding
    newer = os.path.join(TEST_DATA, "phone2.mrpro")
    build_mrpro(
        newer,
        [("时间简史", "/sdcard/时间简史.txt", "霍金", "")],
        [("/sdcard/时间简史.txt", 5400_000, 1800, f"{day1}|5400000@1800 #11.0%\n")],
    )
    mrpro.import_backup(conn, newer, "手机", workdir=config.TMP_DIR)
    ov = stats.overview(conn)
    assert ov["totals"]["ms"] == 5400_000 + 7200_000 + 1800_000, ov["totals"]
    conn.close()


def test_merge_and_unlink():
    reset_db()
    day = db.date_to_day(__import__("datetime").date(2026, 11, 20))
    a = os.path.join(TEST_DATA, "a.mrpro")
    build_mrpro(
        a,
        [
            ("时间简史", "/sdcard/时间简史.txt", "霍金", ""),
            ("时间简史2", "/sdcard/时间简史2.txt", "霍金", ""),
        ],
        [
            ("/sdcard/时间简史.txt", 3600_000, 1000, f"{day}|3600000@1000\n"),
            ("/sdcard/时间简史2.txt", 7200_000, 2000, f"{day}|7200000@2000\n"),
        ],
    )
    conn = config.connect()
    mrpro.import_backup(conn, a, "手机", workdir=config.TMP_DIR)
    books = {b["title"]: b for b in stats.book_list(conn)}
    assert set(books) == {"时间简史", "时间简史2"}, books

    target, source = books["时间简史"]["id"], books["时间简史2"]["id"]
    preview = stats.merge_preview(conn, target, [source])
    assert preview["before"]["target_ms"] == 3600_000, preview["before"]
    assert preview["after"]["ms"] == 10_800_000, preview["after"]

    result = stats.merge_apply(conn, target, [source])
    assert result["files_moved"] == 1 and result["ms"] == 10_800_000, result

    detail = stats.book_detail(conn, target)
    assert detail["totals"]["days"] == 1
    assert detail["timeline"][0]["ms"] == 10_800_000
    assert len(detail["files"]) == 2

    # merge is recorded and can be undone (files + deleted book come back)
    history = stats.merge_history(conn, target)
    assert len(history) == 1 and history[0]["file_count"] == 1, history
    undo = stats.merge_undo(conn, history[0]["id"])
    assert undo["restored_books"] == 1 and undo["files_restored"] == 1, undo
    assert stats.book_detail(conn, target)["totals"]["ms"] == 3_600_000
    assert stats.book_detail(conn, source)["totals"]["ms"] == 7_200_000
    assert stats.merge_history(conn, target) == []

    # merge again for the unlink check below
    stats.merge_apply(conn, target, [source])
    detail = stats.book_detail(conn, target)

    unlinked_ms = detail["files"][1]["ms"]
    unlink = stats.unlink_file(conn, target, detail["files"][1]["id"])
    assert unlink["new_book_id"] != target
    assert stats.book_detail(conn, target)["totals"]["ms"] == 10_800_000 - unlinked_ms
    assert stats.book_detail(conn, unlink["new_book_id"])["totals"]["ms"] == unlinked_ms
    conn.close()


def test_api_surface():
    reset_db()
    status, body = wsgi_call("/api/health")
    assert status == 200 and json.loads(body)["ok"] is True, body

    status, body = wsgi_call("/api/books", query="sort=time")
    assert status == 200 and json.loads(body)["books"] == [], body

    status, body = wsgi_call("/api/nope")
    assert status == 404, body

    status, body = wsgi_call("/api/merge/preview", "POST", b'{"target_book_id": 999, "source_book_ids": []}',
                             "application/json")
    assert status == 400 and "书籍不存在" in json.loads(body)["error"], body

    # invalid cron is rejected
    status, body = wsgi_call("/api/sources", "POST",
                             json.dumps({"name": "x", "url": "http://h/dav", "schedule": "bad"}).encode(),
                             "application/json")
    assert status == 400, body

    # upload a real fixture through the multipart endpoint
    fixture = os.path.join(TEST_DATA, "upload.mrpro")
    build_mrpro(fixture, [("上传测试", "/sdcard/上传测试.txt", "作者", "")],
                [("/sdcard/上传测试.txt", 60000, 100, "20700|60000@100\n")])
    blob = open(fixture, "rb").read()
    body_data, ctype = multipart({"device_name": "上传设备"}, {"file": ("upload.mrpro", blob)})
    status, body = wsgi_call("/api/import", "POST", body_data, ctype)
    assert status == 200, body
    summary = json.loads(body)["summary"]
    assert summary["books"] == 1 and summary["days"] == 1, summary

    status, body = wsgi_call("/api/devices")
    devices = json.loads(body)["devices"]
    assert any(d["name"] == "上传设备" for d in devices), devices

    status, body = wsgi_call("/api/merges")
    assert status == 200 and json.loads(body)["merges"] == [], body

    status, body = wsgi_call("/api/merges/999/undo", "POST", b"{}", "application/json")
    assert status == 400 and "不存在" in json.loads(body)["error"], body

    # non-image cover is rejected
    body_data, ctype = multipart({}, {"cover": ("x.txt", b"not an image")})
    status, body = wsgi_call("/api/books/1/cover", "POST", body_data, ctype)
    assert status == 400 and "png" in json.loads(body)["error"], body


def test_stale_backup_never_double_counts():
    """Moon+ keeps every backup file; an old one must not overwrite newer data."""
    reset_db()
    day1 = db.date_to_day(__import__("datetime").date(2026, 11, 1))
    day2 = db.date_to_day(__import__("datetime").date(2026, 11, 2))
    older = os.path.join(TEST_DATA, "2026-11-01 (phone).mrpro")
    build_mrpro(
        older,
        [("书", "/sdcard/书.txt", "作者", "")],
        [("/sdcard/书.txt", 3600_000, 100, f"{day1}|3600000@100\n")],
    )
    newer = os.path.join(TEST_DATA, "2026-11-20 (phone).mrpro")
    build_mrpro(
        newer,
        [("书", "/sdcard/书.txt", "作者", "")],
        [("/sdcard/书.txt", 9000_000, 300, f"{day1}|7200000@200\n{day2}|1800000@100\n")],
    )
    conn = config.connect()
    mrpro.import_backup(conn, older, "phone", workdir=config.TMP_DIR)
    mrpro.import_backup(conn, newer, "phone", workdir=config.TMP_DIR)
    assert stats.totals(conn)["ms"] == 9_000_000, stats.totals(conn)

    # a different older backup (same date in the name) arrives late
    late_old = os.path.join(TEST_DATA, "2026-11-01 (phone).mrpro")
    os.remove(late_old)
    build_mrpro(
        late_old,
        [("书", "/sdcard/书.txt", "作者", "")],
        [("/sdcard/书.txt", 600_000, 10, f"{day1}|600000@10\n")],
    )
    result = mrpro.import_backup(conn, late_old, "phone", workdir=config.TMP_DIR)
    assert result["stale"] is True, result
    # nothing was overwritten and nothing was added
    assert stats.totals(conn)["ms"] == 9_000_000, stats.totals(conn)
    note = conn.execute("SELECT note, backup_date FROM imports ORDER BY id DESC LIMIT 1").fetchone()
    assert "旧备份" in note["note"] and note["backup_date"] == "2026-11-01", dict(note)

    # same device, different day: only the missing day is filled
    newer2 = os.path.join(TEST_DATA, "2026-11-25 (phone).mrpro")
    build_mrpro(
        newer2,
        [("书", "/sdcard/书.txt", "作者", "")],
        [("/sdcard/书.txt", 10_800_000, 400, f"{day1}|7200000@200\n{day2}|3600000@200\n")],
    )
    mrpro.import_backup(conn, newer2, "phone", workdir=config.TMP_DIR)
    assert stats.totals(conn)["ms"] == 10_800_000, stats.totals(conn)
    conn.close()


def test_delete_import():
    reset_db()
    day = db.date_to_day(__import__("datetime").date(2026, 11, 10))
    path = os.path.join(TEST_DATA, "2026-11-10 (phone).mrpro")
    build_mrpro(path, [("书", "/sdcard/书.txt", "", "")],
                [("/sdcard/书.txt", 3600_000, 100, f"{day}|3600000@100\n")])
    conn = config.connect()
    mrpro.import_backup(conn, path, "phone", workdir=config.TMP_DIR)
    assert stats.totals(conn)["ms"] == 3600_000

    status, body = wsgi_call("/api/imports")
    imports = json.loads(body)["imports"]
    assert len(imports) == 1 and imports[0]["backup_date"] == "2026-11-10", imports

    status, body = wsgi_call(f"/api/imports/{imports[0]['id']}", "DELETE")
    assert status == 200, body
    payload = json.loads(body)
    assert payload["removed_days"] == 1, payload
    assert stats.totals(conn)["ms"] == 0, stats.totals(conn)
    assert json.loads(wsgi_call("/api/imports")[1])["imports"] == []

    status, body = wsgi_call("/api/imports/999", "DELETE")
    assert status == 400, body
    conn.close()


def test_book_status_and_review():
    reset_db()
    day = db.date_to_day(__import__("datetime").date(2026, 11, 12))
    path = os.path.join(TEST_DATA, "b.mrpro")
    build_mrpro(path, [("书", "/sdcard/书.txt", "", "")],
                [("/sdcard/书.txt", 1000, 10, f"{day}|1000@10\n")])
    conn = config.connect()
    mrpro.import_backup(conn, path, "phone", workdir=config.TMP_DIR)
    conn.close()
    book_id = json.loads(wsgi_call("/api/books")[1])["books"][0]["id"]

    status, body = wsgi_call(f"/api/books/{book_id}", "PATCH",
                             json.dumps({"status": "finished", "review": "很好读"}).encode(),
                             "application/json")
    assert status == 200, body
    book = json.loads(body)["book"]
    assert book["status"] == "finished" and book["finished_at"], book
    assert book["review"] == "很好读"

    ov = json.loads(wsgi_call("/api/overview")[1])
    assert ov["finished"] == {"total": 1, "last30": 1}, ov["finished"]
    assert ov["status_counts"].get("finished") == 1

    finished = json.loads(wsgi_call("/api/books", query="status=finished")[1])["books"]
    assert len(finished) == 1 and finished[0]["id"] == book_id, finished

    status, body = wsgi_call(f"/api/books/{book_id}", "PATCH",
                             json.dumps({"status": "reading"}).encode(), "application/json")
    book = json.loads(body)["book"]
    assert book["status"] == "reading" and book["finished_at"] is None, book

    status, body = wsgi_call(f"/api/books/{book_id}", "PATCH",
                             json.dumps({"status": "nonsense"}).encode(), "application/json")
    assert status == 400, body


def test_device_cost_and_overview_filter():
    reset_db()
    day1 = db.date_to_day(__import__("datetime").date(2026, 11, 1))
    day2 = db.date_to_day(__import__("datetime").date(2026, 11, 2))
    p1 = os.path.join(TEST_DATA, "2026-11-01 (phone).mrpro")
    build_mrpro(p1, [("书", "/sdcard/书.txt", "", "")],
                [("/sdcard/书.txt", 3600_000, 1, f"{day1}|3600000@1\n")])
    p2 = os.path.join(TEST_DATA, "2026-11-02 (tablet).mrpro")
    build_mrpro(p2, [("书", "/sdcard/书.txt", "", "")],
                [("/sdcard/书.txt", 7200_000, 2, f"{day2}|7200000@2\n")])
    conn = config.connect()
    mrpro.import_backup(conn, p1, "phone", workdir=config.TMP_DIR)
    mrpro.import_backup(conn, p2, "tablet", workdir=config.TMP_DIR)
    conn.close()

    devices = json.loads(wsgi_call("/api/devices")[1])["devices"]
    phone = [d for d in devices if d["name"] == "phone"][0]

    status, body = wsgi_call(f"/api/devices/{phone['id']}", "PATCH",
                             json.dumps({"purchased_on": "2026-10-01", "price": 1000}).encode(),
                             "application/json")
    assert status == 200, body
    devices = json.loads(wsgi_call("/api/devices")[1])["devices"]
    phone = [d for d in devices if d["name"] == "phone"][0]
    assert phone["purchased_on"] == "2026-10-01" and phone["price"] == 1000.0
    assert phone["cost_per_hour"] == 1000.0, phone
    assert 0 < phone["utilization"] <= 100, phone

    status, body = wsgi_call(f"/api/devices/{phone['id']}", "PATCH",
                             json.dumps({"purchased_on": "bad-date"}).encode(), "application/json")
    assert status == 400, body

    all_ov = json.loads(wsgi_call("/api/overview")[1])
    filtered = json.loads(wsgi_call("/api/overview", query=f"device_id={phone['id']}")[1])
    assert filtered["device_filter"] == phone["id"]
    assert sum(d["ms"] for d in filtered["daily"]) == 3600_000
    assert sum(d["ms"] for d in all_ov["daily"]) == 10_800_000
    # totals stay global so the KPI row does not jump around while filtering
    assert filtered["totals"]["ms"] == all_ov["totals"]["ms"]


def test_device_merge_takes_max_not_sum():
    reset_db()
    day = db.date_to_day(__import__("datetime").date(2026, 11, 5))
    a = os.path.join(TEST_DATA, "2026-11-05 (phone-a).mrpro")
    build_mrpro(a, [("书", "/sdcard/书.txt", "", "")],
                [("/sdcard/书.txt", 3600_000, 100, f"{day}|3600000@100\n")])
    b = os.path.join(TEST_DATA, "2026-11-05 (phone-b).mrpro")
    build_mrpro(b, [("书", "/sdcard/书.txt", "", "")],
                [("/sdcard/书.txt", 7200_000, 200, f"{day}|7200000@200\n")])
    conn = config.connect()
    mrpro.import_backup(conn, a, "phone-a", workdir=config.TMP_DIR)
    mrpro.import_backup(conn, b, "phone-b", workdir=config.TMP_DIR)
    assert stats.totals(conn)["ms"] == 10_800_000
    conn.close()

    devices = json.loads(wsgi_call("/api/devices")[1])["devices"]
    by_name = {d["name"]: d["id"] for d in devices}
    status, body = wsgi_call(f"/api/devices/{by_name['phone-a']}/merge", "POST",
                             json.dumps({"target_id": by_name["phone-b"]}).encode(),
                             "application/json")
    assert status == 200, body
    payload = json.loads(body)
    assert payload["overlapping_days"] == 1 and payload["moved_days"] == 0, payload

    conn = config.connect()
    # same session counted once: the larger value wins
    assert stats.totals(conn)["ms"] == 7_200_000, stats.totals(conn)
    assert len([d for d in stats.devices_summary(conn)]) == 1
    conn.close()


def test_import_uses_filename_identity():
    reset_db()
    day1 = db.date_to_day(__import__("datetime").date(2026, 11, 6))
    day2 = db.date_to_day(__import__("datetime").date(2026, 11, 7))
    p1 = os.path.join(TEST_DATA, "2026-11-06 (Pixel 9).mrpro")
    build_mrpro(p1, [("书", "/sdcard/书.txt", "", "")],
                [("/sdcard/书.txt", 3600_000, 10, f"{day1}|3600000@10\n")])
    p2 = os.path.join(TEST_DATA, "2026-11-07 (Pixel 9).mrpro")
    build_mrpro(p2, [("书", "/sdcard/书.txt", "", "")],
                [("/sdcard/书.txt", 7200_000, 20,
                  f"{day1}|3600000@10\n{day2}|7200000@20\n")])

    for path, typed in ((p1, "我的手机"), (p2, "备用机")):
        blob = open(path, "rb").read()
        body, ctype = multipart({"device_name": typed}, {"file": (os.path.basename(path), blob)})
        status, raw = wsgi_call("/api/import", "POST", body, ctype)
        assert status == 200, raw
        payload = json.loads(raw)
        assert payload["device"] == "Pixel 9", payload

    devices = json.loads(wsgi_call("/api/devices")[1])["devices"]
    assert len(devices) == 1, devices
    assert devices[0]["name"] == "Pixel 9"
    assert devices[0]["label"] == "备用机", devices[0]

    conn = config.connect()
    # second backup replaced day1 and added day2 -> no double counting
    assert stats.totals(conn)["ms"] == 10_800_000, stats.totals(conn)
    conn.close()


def test_auto_finish_category_and_finished_date():
    reset_db()
    day = db.date_to_day(__import__("datetime").date(2026, 11, 18))
    path = os.path.join(TEST_DATA, "2026-11-18 (phone).mrpro")
    build_mrpro(
        path,
        [("读完的书", "/sdcard/读完.txt", "作者", "简介", "科幻")],
        [("/sdcard/读完.txt", 7200_000, 300, f"{day}|7200000@300 #98.6%\n")],
    )
    blob = open(path, "rb").read()
    body, ctype = multipart({"device_name": "手机"}, {"file": (os.path.basename(path), blob)})
    status, raw = wsgi_call("/api/import", "POST", body, ctype)
    assert status == 200, raw
    assert json.loads(raw)["summary"]["auto_finished"] == 1, raw

    books = json.loads(wsgi_call("/api/books", query="status=finished")[1])["books"]
    assert len(books) == 1, books
    book = books[0]
    assert book["status"] == "finished"
    assert book["finished_at"] == "2026-11-18", book
    assert book["category"] == "科幻", book

    # manual override of the finish date and the category
    status, body = wsgi_call(f"/api/books/{book['id']}", "PATCH",
                             json.dumps({"finished_at": "2026-11-20", "category": "科幻小说"}).encode(),
                             "application/json")
    assert status == 200, body
    updated = json.loads(body)["book"]
    assert updated["finished_at"] == "2026-11-20" and updated["category"] == "科幻小说", updated

    # a book still in progress must not be auto-finished
    day2 = db.date_to_day(__import__("datetime").date(2026, 11, 19))
    p2 = os.path.join(TEST_DATA, "2026-11-19 (phone).mrpro")
    build_mrpro(p2, [("在读的书", "/sdcard/在读.txt", "", "")],
                [("/sdcard/在读.txt", 1000, 5, f"{day2}|1000@5 #40.0%\n")])
    blob = open(p2, "rb").read()
    body, ctype = multipart({"device_name": "手机"}, {"file": ("x.mrpro", blob)})
    status, raw = wsgi_call("/api/import", "POST", body, ctype)
    assert status == 200, raw
    rows = json.loads(wsgi_call("/api/books", query="q=在读")[1])["books"]
    assert rows and rows[0]["status"] == "", rows


def test_backup_date_with_upload_prefix():
    from app.mrpro import backup_date_of, device_identity

    assert backup_date_of("/x/1795782060_2026-09-05 (HLTE556N).mrpro") == "2026-09-05"
    assert backup_date_of("/x/2026-11-24 (iFlytek EBook Cube2).mrpro") == "2026-11-24"
    assert device_identity("1795782060_2026-09-05 (HLTE556N).mrpro") == "HLTE556N"
    assert device_identity("2026-11-24 (iFlytek EBook Cube2).mrpro") == "iFlytek EBook Cube2"


def test_tags_progress_and_filters():
    reset_db()
    d1 = db.date_to_day(__import__("datetime").date(2026, 11, 1))
    d2 = db.date_to_day(__import__("datetime").date(2026, 11, 20))
    p1 = os.path.join(TEST_DATA, "2026-11-01 (phone).mrpro")
    build_mrpro(p1, [("甲书", "/sdcard/甲.txt", "", "")],
                [("/sdcard/甲.txt", 1000, 10, f"{d1}|1000@10 #0.5%\n")])
    p2 = os.path.join(TEST_DATA, "2026-11-20 (phone).mrpro")
    build_mrpro(p2, [("乙书", "/sdcard/乙.txt", "", "")],
                [("/sdcard/乙.txt", 2000, 20, f"{d2}|2000@20 #60.0%\n")])
    for path in (p1, p2):
        blob = open(path, "rb").read()
        body, ctype = multipart({"device_name": "手机"}, {"file": (os.path.basename(path), blob)})
        status, raw = wsgi_call("/api/import", "POST", body, ctype)
        assert status == 200, raw

    books = json.loads(wsgi_call("/api/books")[1])["books"]
    # default sort is "recent": 乙书 was read later
    assert [b["title"] for b in books] == ["乙书", "甲书"], [b["title"] for b in books]
    jia = next(b for b in books if b["title"] == "甲书")
    yi = next(b for b in books if b["title"] == "乙书")

    # manual progress is used only when the backup value is missing or <= 1%
    wsgi_call(f"/api/books/{jia['id']}", "PATCH",
              json.dumps({"progress_manual": 40}).encode(), "application/json")
    wsgi_call(f"/api/books/{yi['id']}", "PATCH",
              json.dumps({"progress_manual": 40}).encode(), "application/json")
    books = {b["title"]: b for b in json.loads(wsgi_call("/api/books")[1])["books"]}
    assert books["甲书"]["progress"] == 40, books["甲书"]
    assert books["乙书"]["progress"] == 60, books["乙书"]
    assert books["乙书"]["progress_auto"] == 60 and books["乙书"]["progress_manual"] == 40

    status, raw = wsgi_call(f"/api/books/{jia['id']}/tags", "PATCH",
                            json.dumps({"tags": ["玄幻", "合集", "玄幻"]}).encode(),
                            "application/json")
    assert status == 200, raw
    wsgi_call(f"/api/books/{yi['id']}/tags", "PATCH",
              json.dumps({"tags": ["合集"]}).encode(), "application/json")
    assert json.loads(raw)["tags"] == ["玄幻", "合集"]

    tags = {t["tag"]: t["count"] for t in json.loads(wsgi_call("/api/tags")[1])["tags"]}
    assert tags == {"合集": 2, "玄幻": 1}, tags

    assert len(json.loads(wsgi_call("/api/books", query="tags=合集")[1])["books"]) == 2
    assert len(json.loads(wsgi_call("/api/books", query="tags=玄幻")[1])["books"]) == 1
    assert len(json.loads(wsgi_call("/api/books", query="tags=玄幻,合集&tag_mode=all")[1])["books"]) == 1
    assert len(json.loads(wsgi_call("/api/books", query="tags=玄幻,合集&tag_mode=any")[1])["books"]) == 2

    detail = json.loads(wsgi_call(f"/api/books/{jia['id']}")[1])
    assert detail["book"]["tags"] == ["玄幻", "合集"], detail["book"]["tags"]
    assert detail["book"]["progress"] == 40


def test_merge_inherits_status_tags_and_undo_restores():
    reset_db()
    day = db.date_to_day(__import__("datetime").date(2026, 11, 15))
    path = os.path.join(TEST_DATA, "2026-11-15 (phone).mrpro")
    build_mrpro(
        path,
        [("主书", "/sdcard/主.txt", "", ""), ("副书", "/sdcard/副.txt", "", "")],
        [
            ("/sdcard/主.txt", 1000, 10, f"{day}|1000@10 #50.0%\n"),
            ("/sdcard/副.txt", 2000, 20, f"{day}|2000@20 #100.0%\n"),
        ],
    )
    conn = config.connect()
    mrpro.import_backup(conn, path, "手机", workdir=config.TMP_DIR)
    conn.close()

    books = json.loads(wsgi_call("/api/books")[1])["books"]
    main = next(b for b in books if b["title"] == "主书")
    sub = next(b for b in books if b["title"] == "副书")

    wsgi_call(f"/api/books/{sub['id']}", "PATCH",
              json.dumps({"status": "finished", "review": "副书的简评"}).encode(), "application/json")
    wsgi_call(f"/api/books/{sub['id']}/tags", "PATCH",
              json.dumps({"tags": ["标签B"]}).encode(), "application/json")
    wsgi_call(f"/api/books/{main['id']}/tags", "PATCH",
              json.dumps({"tags": ["标签A"]}).encode(), "application/json")

    status, raw = wsgi_call("/api/merge/apply", "POST",
                            json.dumps({"target_book_id": main["id"], "source_book_ids": [sub["id"]]}).encode(),
                            "application/json")
    assert status == 200, raw

    merged = json.loads(wsgi_call(f"/api/books/{main['id']}")[1])["book"]
    assert merged["status"] == "finished", merged
    assert merged["review"] == "副书的简评", merged
    assert merged["tags"] == ["标签A", "标签B"], merged["tags"]
    assert merged["finished_at"] == "2026-11-15", merged

    history = json.loads(
        wsgi_call("/api/merges", query=f"book_id={main['id']}")[1]
    )["merges"]
    status, raw = wsgi_call(f"/api/merges/{history[0]['id']}/undo", "POST", b"{}", "application/json")
    assert status == 200, raw
    restored = json.loads(wsgi_call(f"/api/books/{sub['id']}")[1])["book"]
    assert restored["status"] == "finished" and restored["tags"] == ["标签B"], restored


def test_webdav_urls():
    from app.webdav import normalize_url

    assert normalize_url("http://h/dav", "") == "http://h/dav/"
    assert normalize_url("http://h/dav/", "sub") == "http://h/dav/sub"
    assert normalize_url("http://h/dav/", "sub/a.mrpro") == "http://h/dav/sub/a.mrpro"
    assert normalize_url("http://h/dav/", "中文 文件.mrpro") == (
        "http://h/dav/%E4%B8%AD%E6%96%87%20%E6%96%87%E4%BB%B6.mrpro"
    ), normalize_url("http://h/dav/", "中文 文件.mrpro")


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS {name}")
            except Exception as exc:  # noqa: BLE001
                failures += 1
                import traceback

                traceback.print_exc()
                print(f"FAIL {name}: {exc}")
    print("OK" if not failures else f"{failures} failing")
    sys.exit(1 if failures else 0)

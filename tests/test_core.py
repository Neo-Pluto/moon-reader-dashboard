"""Small unit tests: cron parsing, date decoding, merge arithmetic."""
from __future__ import annotations

import datetime as dt
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import cron, db  # noqa: E402


def test_cron_next_daily():
    c = cron.Cron("0 4 * * *")
    nxt = c.next_after(dt.datetime(2026, 11, 27, 3, 0))
    assert nxt == dt.datetime(2026, 11, 27, 4, 0), nxt
    nxt = c.next_after(dt.datetime(2026, 11, 27, 5, 0))
    assert nxt == dt.datetime(2026, 11, 28, 4, 0), nxt


def test_cron_every_6_hours():
    c = cron.Cron("0 */6 * * *")
    nxt = c.next_after(dt.datetime(2026, 11, 27, 7, 30))
    assert nxt == dt.datetime(2026, 11, 27, 12, 0), nxt


def test_cron_weekday_monday():
    c = cron.Cron("30 2 * * 1")
    nxt = c.next_after(dt.datetime(2026, 11, 27, 10, 0))  # Friday
    assert nxt == dt.datetime(2026, 11, 30, 2, 30), nxt


def test_invalid_cron():
    try:
        cron.Cron("bad")
    except ValueError:
        return
    raise AssertionError("should raise")


def test_parse_dates_with_percent():
    from app.mrpro import parse_dates

    rows = parse_dates("19358|2377679@11241\n20617|133908@996 #67.83%\n")
    assert rows == [(19358, 2377679, 11241, None), (20617, 133908, 996, 67.83)], rows


def test_day_roundtrip():
    d = dt.date(2026, 11, 27)
    assert db.day_to_date(db.date_to_day(d)) == d


def test_schema_and_merge_math():
    from app import stats

    tmp = os.path.join(os.path.dirname(__file__), "..", "data", "_unit")
    os.makedirs(tmp, exist_ok=True)
    path = os.path.join(tmp, "unit.db")
    if os.path.exists(path):
        os.remove(path)
    conn = db.connect(path)
    db.init(conn)
    a = conn.execute("INSERT INTO books(title) VALUES('A')").lastrowid
    b = conn.execute("INSERT INTO books(title) VALUES('B')").lastrowid
    fa = conn.execute("INSERT INTO book_files(book_id, key) VALUES(?, 'a.txt')", (a,)).lastrowid
    fb = conn.execute("INSERT INTO book_files(book_id, key) VALUES(?, 'b.txt')", (b,)).lastrowid
    dev = db.ensure_device(conn, "phone")
    day = db.date_to_day(dt.date(2026, 11, 20))
    conn.execute(
        "INSERT INTO reading_days(file_id, device_id, day, used_ms) VALUES(?,?,?,?)",
        (fa, dev, day, 3600_000),
    )
    conn.execute(
        "INSERT INTO reading_days(file_id, device_id, day, used_ms) VALUES(?,?,?,?)",
        (fb, dev, day, 7200_000),
    )
    conn.commit()
    preview = stats.merge_preview(conn, a, [b])
    assert preview["after"]["ms"] == 10_800_000, preview
    stats.merge_apply(conn, a, [b])
    detail = stats.book_detail(conn, a)
    assert detail["totals"]["ms"] == 10_800_000, detail["totals"]
    assert len(detail["files"]) == 2
    assert detail["timeline"][0]["ms"] == 10_800_000
    conn.close()


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS {name}")
            except Exception as exc:  # noqa: BLE001
                failures += 1
                print(f"FAIL {name}: {exc}")
    sys.exit(1 if failures else 0)

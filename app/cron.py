"""Minimal 5-field cron expression support (minute hour dom month dow)."""
from __future__ import annotations

import datetime as _dt

_FIELDS = [
    ("minute", 0, 59),
    ("hour", 0, 23),
    ("dom", 1, 31),
    ("month", 1, 12),
    ("dow", 0, 6),
]


def _parse(expr: str, lo: int, hi: int) -> set[int]:
    values: set[int] = set()
    for part in expr.split(","):
        part = part.strip()
        if not part:
            continue
        step = 1
        if "/" in part:
            part, step_s = part.split("/", 1)
            step = max(1, int(step_s))
        if part == "*":
            start, end = lo, hi
        elif "-" in part:
            a, b = part.split("-", 1)
            start, end = int(a), int(b)
        else:
            start = end = int(part)
        start = max(lo, start)
        end = min(hi, end)
        values.update(range(start, end + 1, step))
    return values


class Cron:
    def __init__(self, expr: str):
        self.expr = (expr or "").strip()
        parts = self.expr.split()
        if len(parts) != 5:
            raise ValueError(f"cron 表达式需要 5 个字段，当前为 {len(parts)} 个: {expr!r}")
        parsed = {}
        for (name, lo, hi), text in zip(_FIELDS, parts):
            parsed[name] = _parse(text, lo, hi)
        self.minutes = sorted(parsed["minute"])
        self.hours = sorted(parsed["hour"])
        self.doms = parsed["dom"]
        self.months = parsed["month"]
        self.dows = {0 if d == 7 else d for d in parsed["dow"]}
        self.dom_star = parts[2].strip() == "*"
        self.dow_star = parts[4].strip() == "*"

    def _day_ok(self, d: _dt.date) -> bool:
        if d.month not in self.months:
            return False
        dom_ok = d.day in self.doms
        dow_ok = (d.weekday() + 1) % 7 in self.dows  # python Mon=0 -> cron Sun=0
        if self.dom_star and self.dow_star:
            return dom_ok and dow_ok
        if self.dom_star:
            return dow_ok
        if self.dow_star:
            return dom_ok
        return dom_ok or dow_ok

    def next_after(self, after: _dt.datetime | None = None) -> _dt.datetime | None:
        cur = (after or _dt.datetime.now()).replace(second=0, microsecond=0)
        cur += _dt.timedelta(minutes=1)
        for _ in range(366 * 5):
            if not self._day_ok(cur.date()):
                cur = _dt.datetime.combine(cur.date() + _dt.timedelta(days=1), _dt.time(0, 0))
                continue
            for hour in self.hours:
                if hour < cur.hour:
                    continue
                start_min = cur.minute if hour == cur.hour else 0
                for minute in self.minutes:
                    if minute < start_min:
                        continue
                    return cur.replace(hour=hour, minute=minute, second=0, microsecond=0)
            cur = _dt.datetime.combine(cur.date() + _dt.timedelta(days=1), _dt.time(0, 0))
        return None


def validate(expr: str) -> str:
    Cron(expr)
    return expr.strip()

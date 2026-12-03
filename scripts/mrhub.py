#!/usr/bin/env python3
"""Command line helper for Moon Reader Hub (no HTTP needed).

Examples
--------
    python scripts/mrhub.py serve --port 8080
    python scripts/mrhub.py import --device 手机 ~/backups/*.mrpro
    python scripts/mrhub.py list --limit 20
    python scripts/mrhub.py stats

Data directory comes from $MR_DATA_DIR (default: <repo>/data), the same one the
Docker image uses (/data).
"""
from __future__ import annotations

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

os.environ.setdefault("MR_DATA_DIR", os.path.join(ROOT, "data"))

from app import config, db, mrpro, stats  # noqa: E402


def cmd_import(args) -> int:
    conn = config.connect()
    total_books = total_days = 0
    for path in args.files:
        if not os.path.isfile(path):
            print(f"! 跳过不存在的文件: {path}")
            continue
        try:
            summary = mrpro.import_backup(
                conn, path, args.device, force=args.force, workdir=config.TMP_DIR
            )
        except Exception as exc:  # noqa: BLE001
            print(f"✗ {os.path.basename(path)}: {exc}")
            continue
        if summary.get("skipped"):
            print(f"= {os.path.basename(path)}: 已导入过（SHA-256 重复），跳过")
        else:
            total_books += summary["books"]
            total_days += summary["days"]
            print(f"✓ {os.path.basename(path)}: {summary['books']} 本 / {summary['days']} 天")
    t = stats.totals(conn)
    print(f"\n合计: {t['books']} 本书, {t['hours']} 小时, {t['active_days']} 个活跃日")
    print(f"本次新增: {total_books} 本 / {total_days} 天")
    conn.close()
    return 0


def cmd_list(args) -> int:
    conn = config.connect()
    books = stats.book_list(conn, include_hidden=True)
    for b in books[: args.limit]:
        pct = f"{b['progress']:.1f}%" if b["progress"] is not None else "—"
        print(f"{b['id']:>4}  {b['hours']:>8.1f}h  {pct:>7}  {b['title']}")
    print(f"\n共 {len(books)} 本")
    conn.close()
    return 0


def cmd_stats(args) -> int:
    conn = config.connect()
    ov = stats.overview(conn)
    t, s = ov["totals"], ov["streak"]
    print(f"总时长   {t['hours']} 小时 ({t['words']} 字)")
    print(f"书籍     {t['books']} 本")
    print(f"活跃     {t['active_days']} 天，{t['first_date']} ~ {t['last_date']}")
    print(f"连续     当前 {s['current']} 天 / 最长 {s['longest']} 天 ({s['longest_start']} ~ {s['longest_end']})")
    print(f"今日     {ov['today']['ms'] / 3600000:.2f} 小时")
    for d in ov["devices"]:
        print(f"设备     {d['label']}  {d['ms'] / 3600000:.1f}h  {d['percent']}%  {d['days']} 天")
    conn.close()
    return 0


def cmd_serve(args) -> int:
    from app import scheduler, server

    config.HOST = args.host
    config.PORT = args.port
    sched = scheduler.Scheduler()
    sched.start()
    server.serve()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Moon Reader Hub CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_import = sub.add_parser("import", help="导入 .mrpro 备份")
    p_import.add_argument("files", nargs="+")
    p_import.add_argument("--device", required=True, help="设备名，例如 手机")
    p_import.add_argument("--force", action="store_true", help="忽略 SHA-256 重复检测")
    p_import.set_defaults(func=cmd_import)

    p_list = sub.add_parser("list", help="列出书籍")
    p_list.add_argument("--limit", type=int, default=20)
    p_list.set_defaults(func=cmd_list)

    sub.add_parser("stats", help="打印总体统计").set_defaults(func=cmd_stats)

    p_serve = sub.add_parser("serve", help="启动 Web 服务")
    p_serve.add_argument("--host", default=os.environ.get("MR_HOST", "0.0.0.0"))
    p_serve.add_argument("--port", type=int, default=int(os.environ.get("MR_PORT", "8080")))
    p_serve.set_defaults(func=cmd_serve)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

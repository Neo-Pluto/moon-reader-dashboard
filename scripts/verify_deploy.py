#!/usr/bin/env python3
"""Post-deployment smoke check.

    python scripts/verify_deploy.py --url http://192.168.132.100:8080

Exit code 0 means the API is reachable and returns coherent data.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request


def get(url: str, password: str = ""):
    req = urllib.request.Request(url)
    if password:
        import base64

        token = base64.b64encode(f":{password}".encode()).decode()
        req.add_header("Authorization", "Basic " + token)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.status, json.loads(resp.read() or b"{}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8080")
    ap.add_argument("--password", default="")
    args = ap.parse_args()
    base = args.url.rstrip("/")

    try:
        status, health = get(base + "/api/health", args.password)
    except Exception as exc:  # noqa: BLE001
        print(f"✗ 无法连接 {base}/api/health: {exc}")
        return 1
    print(f"✓ health  ({status})  版本 {health.get('version')}  书籍 {health.get('books')}")

    status, books = get(base + "/api/books?sort=time", args.password)
    count = len(books.get("books", []))
    print(f"✓ books   ({status})  {count} 本可见书籍")

    status, ov = get(base + "/api/overview", args.password)
    totals = ov.get("totals", {})
    print(f"✓ overview({status})  总时长 {totals.get('hours')} 小时, "
          f"活跃 {totals.get('active_days')} 天, 最长连续 {ov.get('streak', {}).get('longest')} 天")
    devices = ov.get("devices", [])
    print(f"   设备: {', '.join(d.get('label') or d.get('name') for d in devices) or '（暂无）'}")

    status, sources = get(base + "/api/sources", args.password)
    print(f"✓ sources ({status})  {len(sources.get('sources', []))} 个 WebDAV 源")

    status, imports = get(base + "/api/imports", args.password)
    print(f"✓ imports ({status})  {len(imports.get('imports', []))} 条导入记录")
    return 0


if __name__ == "__main__":
    sys.exit(main())

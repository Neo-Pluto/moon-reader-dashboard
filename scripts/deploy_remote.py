#!/usr/bin/env python3
"""One-shot remote deployment helper (Windows / Linux / macOS).

Packages the project, copies it to <user>@<host>:/home/moonreader and runs
`bash deploy.sh` there.

    python scripts/deploy_remote.py --host 192.168.132.100 --user wm \
        --password 'secret' --port 22

Password auth relies on `ssh` + `SSH_ASKPASS`.  If that is not supported on the
current platform, the script falls back to an interactive `scp`/`ssh` session
where the user types the password.
"""
from __future__ import annotations

import argparse
import os
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXCLUDE_DIRS = {"data", "tests", "__pycache__", ".git", ".idea", "node_modules"}
EXCLUDE_FILES = {".DS_Store", "Thumbs.db"}


def build_tarball() -> str:
    tmp = tempfile.mkdtemp(prefix="mrhub-")
    path = os.path.join(tmp, "moonreader.tar.gz")
    with tarfile.open(path, "w:gz") as tar:
        for entry in sorted(os.listdir(ROOT)):
            if entry in EXCLUDE_DIRS:
                continue
            full = os.path.join(ROOT, entry)
            if os.path.basename(full) in EXCLUDE_FILES:
                continue
            tar.add(full, arcname=entry)
    return path


def make_askpass(password: str) -> tuple[str, bool]:
    """Create an SSH_ASKPASS helper; returns (path, is_windows_batch)."""
    tmp = tempfile.mkdtemp(prefix="mrhub-askpass-")
    if os.name == "nt":
        path = os.path.join(tmp, "askpass.cmd")
        with open(path, "w", encoding="ascii") as fh:
            fh.write("@echo off\r\n")
            fh.write("echo " + password.replace("^", "^^").replace("%", "%%") + "\r\n")
        return path, True
    path = os.path.join(tmp, "askpass.sh")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("#!/bin/sh\n")
        fh.write("printf '%s\\n' " + "'" + password.replace("'", "'\\''") + "'\n")
    os.chmod(path, 0o700)
    return path, False


def ssh_env(password: str) -> dict:
    env = os.environ.copy()
    askpass, _ = make_askpass(password)
    env["SSH_ASKPASS"] = askpass
    env["SSH_ASKPASS_REQUIRE"] = "force"
    env.pop("DISPLAY", None)
    env["SSH_ASKPASS_SILENT"] = "1"
    return env


def run(cmd: list[str], env: dict | None = None, stdin=None) -> int:
    print("$", " ".join(cmd))
    proc = subprocess.run(cmd, env=env, stdin=stdin)
    return proc.returncode


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", required=True)
    ap.add_argument("--user", required=True)
    ap.add_argument("--password", default=os.environ.get("MR_SSH_PASSWORD", ""))
    ap.add_argument("--port", default="22")
    ap.add_argument("--remote-dir", default="/home/moonreader")
    ap.add_argument("--interactive", action="store_true", help="让 ssh/scp 自己询问密码")
    args = ap.parse_args()

    target = f"{args.user}@{args.host}"
    base = ["-o", "StrictHostKeyChecking=accept-new", "-p", args.port]
    env = None if (args.interactive or not args.password) else ssh_env(args.password)

    tarball = build_tarball()
    print(f"打包完成: {tarball} ({os.path.getsize(tarball)} bytes)")

    remote = f"mkdir -p {args.remote_dir}/data && tar xzf - -C {args.remote_dir}"
    print("==> 上传并解包")
    with open(tarball, "rb") as fh:
        proc = subprocess.run(["ssh", *base, target, remote], stdin=fh, env=env)
    if proc.returncode != 0:
        print("上传失败；可以改用 scp 手动上传。", file=sys.stderr)
        return proc.returncode

    print("==> 远程构建并启动")
    code = run(["ssh", *base, target,
                f"cd {args.remote_dir} && bash deploy.sh"], env=env)
    if code == 0:
        print(f"\n完成: http://{args.host}:8080/")
    return code


if __name__ == "__main__":
    sys.exit(main())

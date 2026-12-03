#!/usr/bin/env python3
"""Entry point: start the scheduler and the HTTP server."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import scheduler, server  # noqa: E402


def main() -> None:
    sched = scheduler.Scheduler()
    sched.start()
    try:
        server.serve()
    finally:
        sched.stop()


if __name__ == "__main__":
    main()

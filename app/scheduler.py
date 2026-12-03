"""Background scheduler: fires WebDAV pulls according to each source's cron."""
from __future__ import annotations

import datetime as _dt
import threading
import traceback

from . import config, cron, sync

CHECK_INTERVAL = 20  # seconds


class Scheduler:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="scheduler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        self._bootstrap()
        while not self._stop.wait(CHECK_INTERVAL):
            try:
                self.tick()
            except Exception:  # noqa: BLE001
                traceback.print_exc()

    def _bootstrap(self) -> None:
        """Compute next_run_at for sources that do not have one yet."""
        conn = config.connect()
        try:
            for row in conn.execute("SELECT id, schedule, next_run_at FROM sources WHERE enabled = 1"):
                if row["next_run_at"]:
                    continue
                try:
                    nxt = cron.Cron(row["schedule"]).next_after()
                except ValueError:
                    nxt = None
                conn.execute(
                    "UPDATE sources SET next_run_at = ? WHERE id = ?",
                    (nxt.strftime("%Y-%m-%d %H:%M:%S") if nxt else None, row["id"]),
                )
            conn.commit()
        finally:
            conn.close()

    def tick(self) -> None:
        conn = config.connect()
        now = _dt.datetime.now()
        now_s = now.strftime("%Y-%m-%d %H:%M:%S")
        try:
            due = conn.execute(
                "SELECT id, name, schedule, next_run_at FROM sources "
                "WHERE enabled = 1 AND next_run_at IS NOT NULL AND next_run_at <= ?",
                (now_s,),
            ).fetchall()
            for row in due:
                sid = int(row["id"])
                try:
                    nxt = cron.Cron(row["schedule"]).next_after(now)
                except ValueError:
                    nxt = None
                conn.execute(
                    "UPDATE sources SET next_run_at = ? WHERE id = ?",
                    (nxt.strftime("%Y-%m-%d %H:%M:%S") if nxt else None, sid),
                )
                conn.commit()
                sync.start_job("fetch", lambda job_id, c, sid=sid: sync.fetch_source(sid, job_id, c))
        finally:
            conn.close()

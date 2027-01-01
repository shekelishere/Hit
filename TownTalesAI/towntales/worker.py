"""The process that does the heavy work, one job at a time.

It is separate from the web server so the apps stay responsive during a render,
and so jobs keep going no matter which phone or browser is connected.
"""
from __future__ import annotations

import logging
import os
import sys
import threading
import time
import traceback

from . import config, db


def _exit_with_parent() -> None:
    """The server holds our stdin open. When it goes away, so do we."""
    def wait():
        try:
            while sys.stdin.buffer.read(1):
                pass
        except (OSError, ValueError):
            pass
        os._exit(0)
    threading.Thread(target=wait, daemon=True).start()


def _keep_awake(on: bool) -> None:
    """Stops Windows from going to sleep in the middle of a job. The screen may still turn off."""
    if config.IS_WINDOWS:
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if on else 0x80000000)


class Cancel:
    """Polls the job's cancel flag at most three times a second."""

    def __init__(self, jid: str):
        self.jid, self.checked, self.value = jid, 0.0, False

    def __call__(self) -> bool:
        if not self.value and time.monotonic() - self.checked > 0.33:
            self.checked = time.monotonic()
            job = db.get_job(self.jid)
            self.value = job is None or bool(job["cancel"])
        return self.value


def run_job(job: dict) -> None:
    cancelled = Cancel(job["id"])
    update = lambda **f: db.update_job(job["id"], **f)  # noqa: E731
    try:
        if job["type"] == "models":
            from . import engines, models
            story = job["params"]["story_model"]
            tick = lambda label, d, t: update(stage="download", progress=d / max(1, t), message=f"{label}: {models.gb(d)} of {models.gb(t)}")  # noqa: E731
            engines.install_all(tick)
            models.download_models(story, tick, cancelled)
            db.update_settings({"story_model": story})
        else:
            from .pipeline import Pipeline
            Pipeline(job, update, cancelled).run()
        update(status="done", progress=1, finished=time.time(), message="Done")
    except InterruptedError:
        update(status="cancelled", finished=time.time(), message="Stopped")
    except Exception as e:  # the message goes to the apps, the trace to the log
        logging.error("job %s failed\n%s", job["id"], traceback.format_exc())
        text = str(e) if isinstance(e, (RuntimeError, ValueError)) else f"{type(e).__name__}: {e}"
        update(status="failed", finished=time.time(), error=text[:600])


def main() -> None:
    config.ensure_dirs()
    logging.basicConfig(filename=config.LOGS / "worker.log", level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")
    db.init()
    if "--attached" in sys.argv:
        _exit_with_parent()
    db.requeue_interrupted()
    while True:
        job = db.claim_next_job()
        if job:
            _keep_awake(True)
            try:
                run_job(job)
            finally:
                _keep_awake(False)
        elif "--once" in sys.argv:
            return
        else:
            time.sleep(0.5)


if __name__ == "__main__":
    main()

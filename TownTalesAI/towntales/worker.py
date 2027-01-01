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


def _exit_with_parent(pid: int) -> None:
    """Ends this process, and any engine it started, as soon as the server is gone.

    It must not do this by reading stdin: on Windows a pending read on a pipe
    deadlocks the loading of numpy, OpenCV and ONNX Runtime.
    """
    if config.IS_WINDOWS:
        import ctypes
        from ctypes import wintypes as w
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.restype = k.CreateJobObjectW.restype = k.GetCurrentProcess.restype = w.HANDLE
        k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
        k.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
        k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
        k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]

        # A job that closes with this process takes the engines down with it.
        class Limits(ctypes.Structure):
            _fields_ = [("times", ctypes.c_int64 * 2), ("flags", w.DWORD), ("sets", ctypes.c_size_t * 2), ("count", w.DWORD),
                        ("affinity", ctypes.c_size_t), ("classes", w.DWORD * 2), ("io", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]
        limits = Limits(flags=0x2000)  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        job = k.CreateJobObjectW(None, None)
        if not (k.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)) and k.AssignProcessToJobObject(job, k.GetCurrentProcess())):
            logging.warning("engines are not tied to the worker, error %s", ctypes.get_last_error())
        parent = k.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE

        def wait():
            if parent:
                k.WaitForSingleObject(parent, 0xFFFFFFFF)
            os._exit(0)
    else:
        import signal
        os.setpgid(0, 0)

        def wait():
            while os.getppid() == pid:
                time.sleep(0.5)
            os.killpg(0, signal.SIGKILL)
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
    if "--parent" in sys.argv:
        _exit_with_parent(int(sys.argv[sys.argv.index("--parent") + 1]))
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

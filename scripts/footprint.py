"""How much of the computer a request takes: time, processor, memory and disk, with every program that it starts.

    python scripts/footprint.py -- daw make "heavy footsteps on gravel"

Windows does the counting, with a job object around the whole family, so nothing is missed between two looks.
"""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import threading
import time
from ctypes import wintypes as w

_k = ctypes.WinDLL("kernel32", use_last_error=True)
_k.CreateJobObjectW.restype = w.HANDLE
_k.CreateJobObjectW.argtypes = [w.LPVOID, w.LPCWSTR]
_k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
_k.QueryInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD, w.LPVOID]


class _Accounting(ctypes.Structure):  # JOBOBJECT_BASIC_AND_IO_ACCOUNTING_INFORMATION
    _fields_ = [("user", ctypes.c_int64), ("kernel", ctypes.c_int64), ("period_user", ctypes.c_int64), ("period_kernel", ctypes.c_int64),
                ("faults", w.DWORD), ("started", w.DWORD), ("active", w.DWORD), ("ended", w.DWORD), ("io", ctypes.c_uint64 * 6)]


class _Limits(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    _fields_ = [("basic", ctypes.c_byte * 64), ("io", ctypes.c_uint64 * 6), ("process", ctypes.c_size_t), ("job", ctypes.c_size_t),
                ("peak_process", ctypes.c_size_t), ("peak_job", ctypes.c_size_t)]


def measure(command: list[str], env: dict[str, str] | None = None) -> dict[str, float]:
    job, used, limits = _k.CreateJobObjectW(None, None), _Accounting(), _Limits()

    def look() -> float:
        _k.QueryInformationJobObject(job, 8, ctypes.byref(used), ctypes.sizeof(used), None)
        return (used.user + used.kernel) / 1e7
    start, busiest, ended = time.perf_counter(), 0.0, threading.Event()
    child = subprocess.Popen(command, env={**os.environ, **(env or {})}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=0x4)  # started asleep
    _k.AssignProcessToJobObject(job, int(child._handle))  # type: ignore[attr-defined]
    ctypes.WinDLL("ntdll").NtResumeProcess(w.HANDLE(int(child._handle)))  # type: ignore[attr-defined]

    def watch() -> None:
        nonlocal busiest
        before, at = 0.0, time.perf_counter()
        while not ended.wait(0.5):
            now, spent = time.perf_counter(), look()
            busiest, before, at = max(busiest, (spent - before) / (now - at)), spent, now
    watcher = threading.Thread(target=watch)
    watcher.start()
    out = child.communicate()[0]
    ended.set()
    watcher.join()
    seconds, spent = time.perf_counter() - start, look()
    _k.QueryInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits), None)
    if child.returncode:
        print(out.decode("utf-8", "replace")[-1500:], file=sys.stderr)
    return {"exit": child.returncode, "seconds": round(seconds, 1), "cpu_seconds": round(spent, 1), "cores_on_average": round(spent / seconds, 1),
            "cores_at_most": round(busiest, 1), "of_cores": os.cpu_count() or 1, "peak_memory_mb": round(limits.peak_job / 1e6), "read_mb": round(used.io[3] / 1e6),
            "written_mb": round(used.io[4] / 1e6), "programs": used.started}


if __name__ == "__main__":
    asked = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    if asked[:1] == ["daw"]:
        asked = [sys.executable, "-m", "cli_daw", *asked[1:]]
    print(json.dumps(measure(asked)))

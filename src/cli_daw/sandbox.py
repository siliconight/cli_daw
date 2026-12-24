"""Runs the engine in a Windows AppContainer with a job object.

Confined, the process can read Windows, Program Files and the folders granted here. It
can write only to its own work folder. It has no network and cannot start programs.
"""

from __future__ import annotations

import ctypes
import msvcrt
import os
import subprocess
import threading
import time
from ctypes import wintypes as w
from functools import lru_cache
from pathlib import Path

from .errors import BLOCKED, DawError

PROFILE = "cli-daw.worker"
MEMORY_LIMIT = 6 * 1024**3
TIMED_OUT = 0x102

_k = ctypes.WinDLL("kernel32", use_last_error=True)
_a = ctypes.WinDLL("advapi32", use_last_error=True)
_u = ctypes.WinDLL("userenv", use_last_error=True)


class _Capabilities(ctypes.Structure):
    _fields_ = [("sid", w.LPVOID), ("capabilities", w.LPVOID), ("count", w.DWORD), ("reserved", w.DWORD)]


class _StartupInfo(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("reserved", w.LPWSTR), ("desktop", w.LPWSTR), ("title", w.LPWSTR),
                ("x", w.DWORD), ("y", w.DWORD), ("xs", w.DWORD), ("ys", w.DWORD), ("xc", w.DWORD),
                ("yc", w.DWORD), ("fill", w.DWORD), ("flags", w.DWORD), ("show", w.WORD),
                ("cb2", w.WORD), ("reserved2", w.LPVOID), ("stdin", w.HANDLE), ("stdout", w.HANDLE),
                ("stderr", w.HANDLE), ("attributes", w.LPVOID)]


class _ProcessInfo(ctypes.Structure):
    _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]


class _JobLimits(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64), ("flags", w.DWORD),
                ("min_set", ctypes.c_size_t), ("max_set", ctypes.c_size_t), ("processes", w.DWORD),
                ("affinity", ctypes.c_size_t), ("priority", w.DWORD), ("scheduling", w.DWORD),
                ("io", ctypes.c_uint64 * 6), ("process_memory", ctypes.c_size_t),
                ("job_memory", ctypes.c_size_t), ("peak_process", ctypes.c_size_t),
                ("peak_job", ctypes.c_size_t)]


_k.CreateJobObjectW.restype = w.HANDLE
_k.CreateJobObjectW.argtypes = [w.LPVOID, w.LPCWSTR]
_k.CreateMutexW.restype = w.HANDLE
_k.CreateMutexW.argtypes = [w.LPVOID, w.BOOL, w.LPCWSTR]
_k.ReleaseMutex.argtypes = [w.HANDLE]
_k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD]
_k.TerminateJobObject.argtypes = [w.HANDLE, w.UINT]
_k.InitializeProcThreadAttributeList.argtypes = [w.LPVOID, w.DWORD, w.DWORD, ctypes.POINTER(ctypes.c_size_t)]
_k.UpdateProcThreadAttribute.argtypes = [w.LPVOID, w.DWORD, ctypes.c_size_t, w.LPVOID, ctypes.c_size_t,
                                         w.LPVOID, w.LPVOID]
_k.DeleteProcThreadAttributeList.argtypes = [w.LPVOID]
_k.CreateProcessW.argtypes = [w.LPCWSTR, w.LPWSTR, w.LPVOID, w.LPVOID, w.BOOL, w.DWORD, w.LPVOID,
                              w.LPCWSTR, w.LPVOID, w.LPVOID]
_k.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
_k.WaitForSingleObject.restype = w.DWORD
_k.GetExitCodeProcess.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]
_k.CloseHandle.argtypes = [w.HANDLE]
_k.LocalFree.argtypes = [w.LPVOID]
_a.ConvertSidToStringSidW.argtypes = [w.LPVOID, ctypes.POINTER(w.LPWSTR)]
_u.CreateAppContainerProfile.argtypes = [w.LPCWSTR] * 3 + [w.LPVOID, w.DWORD, ctypes.POINTER(w.LPVOID)]
_u.CreateAppContainerProfile.restype = ctypes.c_long
_u.DeriveAppContainerSidFromAppContainerName.argtypes = [w.LPCWSTR, ctypes.POINTER(w.LPVOID)]
_u.DeriveAppContainerSidFromAppContainerName.restype = ctypes.c_long


def _unavailable(detail: str) -> DawError:
    return DawError("confinement_unavailable", f"Windows could not restrict the plugin process ({detail}).",
                    "If you fully trust this plugin, approve it again with --trusted.", BLOCKED)


@lru_cache
def _container() -> tuple[int, str]:
    sid = w.LPVOID()
    result = _u.CreateAppContainerProfile(PROFILE, "CLI DAW plugin worker", "Runs audio plugins",
                                          None, 0, ctypes.byref(sid))
    if result & 0xFFFFFFFF == 0x800700B7:  # already exists
        result = _u.DeriveAppContainerSidFromAppContainerName(PROFILE, ctypes.byref(sid))
    text = w.LPWSTR()
    if result != 0 or not _a.ConvertSidToStringSidW(sid, ctypes.byref(text)):
        raise _unavailable(f"code 0x{result & 0xFFFFFFFF:08X}")
    value = text.value
    _k.LocalFree(text)
    return sid.value, value


@lru_cache(maxsize=256)
def grant(path: Path, rights: str = "RX") -> None:
    """Add the container to a file or folder's permissions. Existing ones are kept."""
    # Two processes editing the same permissions at once can lose a change.
    mutex = _k.CreateMutexW(None, False, "Local\\cli-daw-permissions")
    _k.WaitForSingleObject(mutex, 60_000)
    try:
        _grant(path, rights)
    finally:
        _k.ReleaseMutex(mutex)
        _k.CloseHandle(mutex)


def _grant(path: Path, rights: str) -> None:
    inherit = "(OI)(CI)" if path.is_dir() else ""
    icacls = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32" / "icacls.exe"

    def edit(*options: str) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run([str(icacls), str(path), *options], capture_output=True,
                              creationflags=subprocess.CREATE_NO_WINDOW)

    sid = _container()[1]
    if rights == "RX" and sid.encode() in edit().stdout:
        return
    if edit("/grant", f"*{sid}:{inherit}({rights})", "/Q").returncode:
        raise _unavailable(f"no permission to share {path.name} with it")


def readable_by_default(path: Path) -> bool:
    """Windows already lets every AppContainer read Program Files."""
    roots = [os.environ.get(k) for k in ("PROGRAMFILES", "PROGRAMFILES(X86)")]
    return any(root and path.is_relative_to(root) for root in roots)


class Stopped(KeyboardInterrupt):
    """Someone asked for the work to end. It passes through every handler for ordinary errors, like Ctrl+C does."""


STOP = threading.Event()  # set by the AI server


def check_stop() -> None:
    if STOP.is_set():
        raise Stopped


def _wait(process: int, timeout: float, stop: Path | None) -> bool:
    """Waits in short steps, because Python only notices Ctrl+C between them."""
    end = time.monotonic() + timeout
    while (left := end - time.monotonic()) > 0:
        check_stop()  # leaving closes the job, and with it the worker
        try:
            if _k.WaitForSingleObject(process, max(1, int(min(left, 0.2) * 1000))) != TIMED_OUT:
                return True
        except KeyboardInterrupt:
            if stop is None or stop.exists():
                raise
            stop.touch()
            end = min(end, time.monotonic() + 5)
    return False


def run(exe: Path, request: bytes, work: Path, env: dict[str, str], timeout: float,
        confined: bool = True, stop: Path | None = None) -> tuple[int | None, bytes]:
    """Returns the exit code (None after a timeout) and standard output.

    With a stop file, Ctrl+C creates that file and lets the worker end by itself.
    """
    (work / "request.json").write_bytes(request)
    handles: list[int] = []
    job = _k.CreateJobObjectW(None, None)
    limits = _JobLimits(flags=0x2000 | 0x400 | 0x200 | 0x8, processes=1, job_memory=MEMORY_LIMIT)
    if not job or not _k.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
        raise _unavailable("job object")
    try:
        with (work / "request.json").open("rb") as stdin, (work / "response.json").open("w+b") as stdout, \
                (work / "engine.log").open("wb") as stderr:
            handles = [msvcrt.get_osfhandle(f.fileno()) for f in (stdin, stdout, stderr)]
            for handle in handles:
                os.set_handle_inheritable(handle, True)
            handle_array = (w.HANDLE * 3)(*handles)
            job_array = (w.HANDLE * 1)(job)
            attributes = [(0x20002, handle_array), (0x2000D, job_array)]
            if confined:
                attributes.append((0x20009, _Capabilities(_container()[0], None, 0, 0)))
            size = ctypes.c_size_t()
            _k.InitializeProcThreadAttributeList(None, len(attributes), 0, ctypes.byref(size))
            storage = ctypes.create_string_buffer(size.value)
            if not _k.InitializeProcThreadAttributeList(storage, len(attributes), 0, ctypes.byref(size)):
                raise _unavailable("attribute list")
            for key, value in attributes:
                if not _k.UpdateProcThreadAttribute(storage, 0, key, ctypes.byref(value),
                                                    ctypes.sizeof(value), None, None):
                    raise _unavailable("attribute")
            startup = _StartupInfo(flags=0x100, stdin=handles[0], stdout=handles[1], stderr=handles[2],
                                   attributes=ctypes.addressof(storage))
            startup.cb = ctypes.sizeof(startup)
            info = _ProcessInfo()
            block = ctypes.create_unicode_buffer(
                "".join(f"{k}={v}\0" for k, v in sorted(env.items(), key=lambda i: i[0].upper())) + "\0")
            # Detached: no console, so no helper process counts against the limit of one.
            started = _k.CreateProcessW(str(exe), ctypes.create_unicode_buffer(f'"{exe}"'), None, None,
                                        True, 0x80000 | 0x400 | 0x8, block, str(exe.parent),
                                        ctypes.byref(startup), ctypes.byref(info))
            error = ctypes.get_last_error()
            _k.DeleteProcThreadAttributeList(storage)
            if not started:
                raise _unavailable(f"error {error}")
            code = w.DWORD()
            try:
                if not _wait(info.process, timeout, stop):
                    _k.TerminateJobObject(job, 1)
                    _k.WaitForSingleObject(info.process, 10_000)
                    return None, b""
                _k.GetExitCodeProcess(info.process, ctypes.byref(code))
            finally:
                _k.CloseHandle(info.thread)
                _k.CloseHandle(info.process)
            stdout.seek(0)
            return code.value, stdout.read()
    finally:
        _k.CloseHandle(job)  # also ends anything still running

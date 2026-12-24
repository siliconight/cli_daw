"""CLI DAW stays in the background unless the user says otherwise."""

import json
import os
import subprocess
import sys
import time

import pytest

from cli_daw import jobs, power
from cli_daw.files import app_home

LOOK = ("import ctypes, json; from cli_daw import power, mcp; import subprocess, sys;"
        "say = \"import ctypes; k = ctypes.WinDLL('kernel32'); k.GetCurrentProcess.restype = ctypes.c_void_p; k.GetPriorityClass.argtypes = [ctypes.c_void_p];"
        "print(k.GetPriorityClass(k.GetCurrentProcess()))\";"
        "power.apply(listening={listening});"
        "print(json.dumps([power.cores(), int(subprocess.run([sys.executable, '-c', say], capture_output=True).stdout)]))")


def look(mode: str, listening: bool = False) -> tuple[int, int]:
    """The processors and the priority that a program started by CLI DAW gets."""
    out = subprocess.run([sys.executable, "-c", LOOK.replace("{listening}", str(listening))], capture_output=True, text=True, env={**os.environ, "CLI_DAW_POWER": mode}, check=True)
    return tuple(json.loads(out.stdout))


def test_the_limits_reach_every_program_that_is_started():
    all_cores = power.cores()
    cores, priority = look("light")
    assert cores == (all_cores - all_cores // 2 if all_cores > 2 else all_cores) and priority == 0x4000
    assert look("full") == (all_cores, 0x20)
    assert look("light", listening=True)[1] == 0x20  # live sound must not stutter


@pytest.mark.parametrize("mask, half", [(0xFFFF, 0xFF00), (0b1111, 0b1100), (0b111, 0b110), (0b11, 0b11), (1, 1)])
def test_half_of_the_processors(mask, half):
    assert power._half(mask) == half


def test_the_choice_is_kept(daw, monkeypatch):
    monkeypatch.delenv("CLI_DAW_POWER")
    assert power.mode() == "light"
    try:
        assert daw("power", "full")[1]["result"]["mode"] == "full" and power.mode() == "full"
        (app_home() / "power.json").write_text("{broken")
        assert power.mode() == "light"
    finally:
        monkeypatch.setenv("CLI_DAW_POWER", "full")
        power.apply()


def test_starting_the_program_takes_little_memory():
    from ctypes import WinDLL, Structure, byref, c_size_t, sizeof, wintypes

    class Memory(Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD), *((n, c_size_t) for n in ("a", "b", "c", "d", "e", "f", "pagefile", "peak_pagefile"))]
    code = "import cli_daw.cli, sys; print('ready', flush=True); sys.stdin.read()"
    env = {k: v for k, v in os.environ.items() if k != "OPENBLAS_NUM_THREADS"}
    with subprocess.Popen([getattr(sys, "_base_executable", sys.executable), "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          env={**env, "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}) as child:
        assert child.stdout.readline().strip() == b"ready"
        found, kernel = Memory(), WinDLL("kernel32")
        kernel.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD]
        assert kernel.K32GetProcessMemoryInfo(int(child._handle), byref(found), sizeof(found))
        child.stdin.close()
    assert found.pagefile < 150e6


def test_working_files_of_a_killed_program_are_cleared():
    work = app_home() / "work"
    for name in ("old", "new", "open"):
        (work / name).mkdir(parents=True)
        (work / name / "a.wav").write_bytes(b"x")
    long_ago = time.time() - 3 * 24 * 3600
    for path in (work / "old" / "a.wav", work / "old", work / "open" / "a.wav", work / "open"):
        os.utime(path, (long_ago, long_ago))
    with (work / "open" / "a.wav").open("rb"):
        jobs.tidy()
        assert sorted(p.name for p in work.iterdir()) == ["new", "open"]

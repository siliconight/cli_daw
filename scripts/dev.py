"""Developer tasks: fetch pinned dependencies, build, and test.

    python scripts/dev.py fetch | build | test | all

Large files go in the work folder: $CLI_DAW_WORK, or the path written in a
.workdir file at the repository root, or .work/ by default.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEPS = json.loads((ROOT / "deps.json").read_text(encoding="utf-8"))
CONFIG = "Release"


def work_dir() -> Path:
    marker = ROOT / ".workdir"
    chosen = os.environ.get("CLI_DAW_WORK") or (
        marker.read_text(encoding="utf-8").strip() if marker.exists() else ""
    )
    return Path(chosen) if chosen else ROOT / ".work"


WORK = work_dir()
SDK = WORK / "sdk" / "vst3sdk"
JSON_HPP = WORK / "sdk" / "json.hpp"
MINIAUDIO_H = WORK / "sdk" / "miniaudio.h"
BUILD = WORK / "build"


def env() -> dict[str, str]:
    temp = WORK / "tmp"
    temp.mkdir(parents=True, exist_ok=True)
    return {
        **os.environ,
        "TMP": str(temp),
        "TEMP": str(temp),
        "CLI_DAW_BIN": str(BUILD / "bin"),
        "PYTHONPATH": str(ROOT / "src"),
        "CLI_DAW_STUDIO": os.environ.get("CLI_DAW_STUDIO", str(WORK / "studio")),
        "CLI_DAW_UHE": os.environ.get("CLI_DAW_UHE", str(WORK / "u-he-installers")),
    }


def run(*cmd: object, cwd: Path = ROOT) -> None:
    subprocess.run([str(c) for c in cmd], cwd=cwd, env=env(), check=True)


def download(url: str) -> bytes:
    """A server that is too busy for a moment is asked again, up to three times."""
    for wait in (5, 20, 0):
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                return response.read()
        except OSError as e:  # also when the server answers with an error, or not at all
            if not wait or getattr(e, "code", 500) < 500:
                raise
            print(f"{url}: {e}. Trying again in {wait} seconds", flush=True)
            time.sleep(wait)
    raise AssertionError


def fetch() -> None:
    sdk = DEPS["vst3sdk"]
    if not (SDK / ".git").exists():
        SDK.parent.mkdir(parents=True, exist_ok=True)
        run("git", "clone", "-q", "--depth", "1", "--branch", sdk["tag"], sdk["repo"], SDK)
        run("git", "submodule", "update", "-q", "--init", "--depth", "1", *sdk["submodules"], cwd=SDK)
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=SDK, capture_output=True, text=True, check=True
    ).stdout.strip()
    if head != sdk["commit"]:
        sys.exit(f"VST3 SDK is at {head}, expected {sdk['commit']}")

    for name, path in {"nlohmann_json": JSON_HPP, "miniaudio": MINIAUDIO_H}.items():
        dep = DEPS[name]
        if not path.exists():
            data = download(dep["url"])
            if hashlib.sha256(data).hexdigest() == dep["sha256"]:
                path.write_bytes(data)
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != dep["sha256"]:
            sys.exit(f"{path.name} does not match its pinned SHA-256")


def build() -> None:
    run(
        "cmake", "-S", ROOT, "-B", BUILD, "-G", "Visual Studio 17 2022", "-A", "x64",
        f"-DVST3_SDK_ROOT={SDK.as_posix()}", f"-DJSON_INCLUDE_DIR={JSON_HPP.parent.as_posix()}",
        f"-DMINIAUDIO_INCLUDE_DIR={MINIAUDIO_H.parent.as_posix()}",
    )
    run("cmake", "--build", BUILD, "--config", CONFIG, "--parallel", "8", "--", "/v:m", "/nologo")


def test() -> None:
    """Run the native and Python suites side by side; they share no files."""
    jobs = {
        "ctest": ["ctest", "--test-dir", str(BUILD), "-C", CONFIG, "--output-on-failure", "-j", "4"],
        "pytest": [sys.executable, "-m", "pytest", "-q", "-n", "6", str(ROOT / "tests")],
    }

    def job(cmd: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(cmd, cwd=ROOT, env=env(), text=True, encoding="utf-8",
                              errors="replace", stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    with ThreadPoolExecutor() as pool:
        results = dict(zip(jobs, pool.map(job, jobs.values())))
    for name, result in results.items():
        print(f"--- {name} (exit {result.returncode})\n{result.stdout}")
    if any(r.returncode for r in results.values()):
        sys.exit(1)


if __name__ == "__main__":
    tasks = {"fetch": [fetch], "build": [build], "test": [test], "all": [fetch, build, test]}
    if len(sys.argv) != 2 or sys.argv[1] not in tasks:
        sys.exit(__doc__)
    for task in tasks[sys.argv[1]]:
        task()

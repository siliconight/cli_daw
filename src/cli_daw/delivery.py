"""Smaller copies of finished audio, made by Pressor, a program that comes with this one and only runs when it is asked for.

Pressor gets copies of finished WAV files in a folder of its own. What comes back is decoded and compared with the WAV before it
is kept. The WAV files stay as they are, and every other export works without FFmpeg, which Pressor needs and which the user can add with one choice.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

from . import meter, power, small_files
from .errors import BLOCKED, DawError
from .files import promote, sha256, staging_name
from .paths import is_link
from .wavefile import decode

VERSION = "3.13.5"
# The list of checksums inside the reviewed release. It vouches for every other file.
LIST, LIST_SHA256 = "RELEASE_MANIFEST_SHA256.txt", "a36aa573190d2900980cd75f17105895ea5cddb59fabd86947dae090467763c6"
NEEDED = re.compile(r"(?:pressor|encoder|app)\.py|pressor\.(?:profiles|routing|wwise)\.json|VERSION\.txt|LICENSE|pressor/.+\.py")
ROLES = {"music": "Music", "sfx": "SFX"}  # Pressor's own rules choose how careful it is by the name of the folder
SHORTER = 256  # samples that the format may leave off the silent end of a sound
LONGER = 2048  # nearly silent samples that it may leave behind a short sound, because it works in blocks


# The Python of an installed copy does not look beside a script for its modules, so it is told where they are.
RUN = "import runpy, sys; sys.path.insert(0, sys.argv[1]); sys.argv = sys.argv[2:]; runpy.run_path(sys.argv[0], run_name='__main__')"


def _home() -> Path:
    """Pressor's folder: the one that comes with CLI DAW, unless another is named."""
    return Path(os.environ.get("CLI_DAW_PRESSOR") or Path(__file__).parent / "pressor")


def size(text: str) -> int:
    """'4MB' in bytes."""
    found = re.fullmatch(r"\s*([\d.]+)\s*(kb|mb|gb)?\s*", text, re.I)
    try:
        value = float(found[1]) * {"kb": 1e3, "mb": 1e6, "gb": 1e9}.get((found[2] or "").lower(), 1) if found else 0
    except ValueError:
        value = 0
    if not value >= 1:
        raise DawError("invalid_input", f"'{text}' is not a file size.", "Write it as 4MB or 500KB.")
    return int(value)


def _program(folder: Path) -> dict[str, bytes]:
    """The files of Pressor that are needed to run it, each checked against the reviewed release."""
    listed = folder / LIST
    if not listed.is_file():
        raise DawError("pressor_missing", "Smaller files need Pressor, and its folder is not there.",
                       f"It comes with CLI DAW, so install CLI DAW again. Its place is {folder}.", BLOCKED)
    if sha256(listed) != LIST_SHA256:
        raise DawError("pressor_unknown", f"This is not the version of Pressor that was reviewed, {VERSION}.", "Install CLI DAW again.", BLOCKED)
    found = {}
    for line in listed.read_text(encoding="utf-8").splitlines():
        digest, _, name = line.partition("  ")
        name = name.strip().replace("\\", "/")
        if not NEEDED.fullmatch(name) or ".." in name:
            continue
        path = folder / name
        if not path.is_file() or is_link(path) or sha256(path) != digest:
            raise DawError("pressor_changed", f"{name} in Pressor's folder is missing or was changed.", "Install CLI DAW again.", BLOCKED)
        found[name] = path.read_bytes()
    return found


def available() -> bool:
    """Whether smaller copies can be made here. Looks for the files, and does not check or start them."""
    return (_home() / LIST).is_file() and all(_found(n) for n in ("ffmpeg", "ffprobe"))


def _found(name: str) -> str | Path | None:
    """The one that the user named, then the one that we brought, then any other on this computer."""
    return os.environ.get(f"CLI_DAW_{name.upper()}") or small_files.program(name) or shutil.which(name)


def _tool(name: str) -> Path:
    path = _found(name)
    if not path or not Path(path).is_file():
        raise DawError("ffmpeg_missing", f"Smaller files need {name}, which was not found.", small_files.HINT, BLOCKED)
    return Path(path).resolve()


def _call(command: list[str], work: Path, timeout: float) -> subprocess.CompletedProcess[bytes]:
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "COMSPEC", "NUMBER_OF_PROCESSORS") if k in os.environ}
    env |= {k: str(work) for k in ("TEMP", "TMP", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "HOME")} | {"PYTHONIOENCODING": "utf-8", "PATH": ""}
    try:
        return subprocess.run(command, cwd=work, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise DawError("pressor_slow", "Making the smaller files took too long and was stopped.", "Your WAV files are finished and unchanged.") from None


def _decoded(path: Path, probe: Path, mpeg: Path, work: Path) -> tuple[np.ndarray, int, str]:
    asked = _call([str(probe), "-v", "error", "-show_entries", "stream=codec_name,channels,sample_rate", "-of", "json", str(path)], work, 60)
    streams = json.loads(asked.stdout or b"{}").get("streams", [])
    if asked.returncode or len(streams) != 1:
        raise ValueError("it cannot be read")
    channels, rate = int(streams[0]["channels"]), int(streams[0]["sample_rate"])
    raw = _call([str(mpeg), "-v", "error", "-i", str(path), "-f", "f32le", "-"], work, 300)
    if raw.returncode:
        raise ValueError("it cannot be decoded")
    return np.frombuffer(raw.stdout, "<f4").reshape(-1, channels).astype(np.float64), rate, str(streams[0]["codec_name"])


def compare(before: np.ndarray, after: np.ndarray, loop: bool) -> dict[str, Any]:
    """How a smaller copy differs from the original. Raises ValueError when it is not good enough to keep."""
    lost = len(before) - len(after)
    if not loop and 0 < -lost <= LONGER and np.abs(after[len(before):]).max() < 0.03 * np.abs(after).max():
        after = after[:len(before)]
        lost = 0
    if lost < 0 or lost > (0 if loop else SHORTER):
        raise ValueError(f"its length changed by {-lost} samples")
    power = [10 * np.log10(float((x**2).mean()) + 1e-12) for x in (before, after)]
    if len(before) < 48000:  # the meter hears the middle best, and a click is over long before that
        edge = np.zeros((24000, before.shape[1]))
        heard = [np.vstack([edge, x, edge]) for x in (before, after)]
    else:
        heard = [before, after]
    old, new = (meter.bands(np.repeat(x, 2, 1) if x.shape[1] == 1 else x) for x in heard)
    tone = max((abs(a - b) for a, b in zip(old, new) if a > -30), default=0.0)
    if abs(power[1] - power[0]) > 1.5 or tone > 3:
        raise ValueError(f"its level changed by {power[1] - power[0]:.1f} dB and its tone by {tone:.1f} dB")
    if loop:  # the step from the last sample to the first must not stand out from the steps inside
        step, usual = float(np.abs(after[0] - after[-1]).max()), float(np.percentile(np.abs(np.diff(after, axis=0)).max(1), 99.9))
        if step > 1.5 * usual + 1e-3:
            raise ValueError("its loop would click")
    peak = float(np.abs(after).max(initial=0))
    return {"level_change_db": round(power[1] - power[0], 2), "tone_change_db": round(tone, 2), "samples_lost": lost,
            "peak_dbfs": round(20 * np.log10(max(peak, 1e-9)), 2)}


def optimize(folder: Path, files: list[dict[str, Any]], role: str, limit: int | None = None, extra: dict[str, str] | None = None) -> dict[str, Any]:
    """Write smaller copies of WAV files into a folder beside them. Each file has a name, its SHA-256, and whether it loops."""
    program, mpeg, probe = _program(_home()), _tool("ffmpeg"), _tool("ffprobe")
    target = folder / "small"
    staged = staging_name(target)
    done, failed = [], []
    with tempfile.TemporaryDirectory(prefix="cli-daw-small-", ignore_cleanup_errors=True) as temporary:
        work = Path(temporary)
        for name, data in program.items():
            (work / "app" / name).parent.mkdir(parents=True, exist_ok=True)
            (work / "app" / name).write_bytes(data)
        source = work / "in" / ROLES[role]
        source.mkdir(parents=True)
        for f in files:
            shutil.copyfile(folder / f["file"], source / f["file"])
            if sha256(source / f["file"]) != f["sha256"]:
                raise DawError("file_changed", f"{f['file']} was changed after it was exported.", "Export it again.")
        seconds = sum((folder / f["file"]).stat().st_size for f in files) / 288_000
        ran = _call([sys.executable, "-E", "-s", "-c", RUN, str(work / "app"), str(work / "app" / "pressor.py"), "--input", str(work / "in"), "--output", str(work / "out"), "--profile", role,
                     "--strict-routing", "--fail-on-lossy-inputs", "--structured-output", "--keep-larger", "--output-format", "ogg", "--workers", str(min(8, power.cores())),
                     "--ffmpeg", str(mpeg), "--ffprobe", str(probe)], work, 120 + 2 * seconds)
        made = {p.stem: p for p in (work / "out").rglob("*.ogg") if "encoded" in p.parts}
        staged.mkdir()
        try:
            for f in files:
                original, copy = folder / f["file"], made.get(Path(f["file"]).stem)
                try:
                    if copy is None:
                        raise ValueError("Pressor did not make it")
                    audio, before = decode(original.read_bytes()), original.stat().st_size
                    after, rate, codec = _decoded(copy, probe, mpeg, work)
                    if (rate, after.shape[1], codec) != (audio.rate, audio.channels, "vorbis"):
                        raise ValueError(f"it came back as {codec} with {after.shape[1]} channels at {rate} Hz")
                    facts = compare(audio.samples[:, :audio.channels], after, f["loop"])
                except ValueError as e:
                    failed.append({"file": f["file"], "reason": str(e)})
                    continue
                name = f"{Path(f['file']).stem}.ogg"
                shutil.copyfile(copy, staged / name)
                done.append({"file": name, "from": f["file"], "from_sha256": f["sha256"], "sha256": sha256(staged / name), "bytes_before": before,
                             "bytes": copy.stat().st_size, "loop": f["loop"], **facts})
            if not done:
                detail = ran.stderr.decode("utf-8", "replace").strip().splitlines()[-1:] or [f["reason"] for f in failed[:1]]
                raise DawError("pressor_failed", f"No smaller file could be made: {detail[0][:200] if detail else 'unknown reason'}.", "Your WAV files are finished and unchanged.")
            before, after = sum(d["bytes_before"] for d in done), sum(d["bytes"] for d in done)
            status = "optimized" if not failed else "partly"
            if limit and after > limit:
                status = "target_unmet"
            result = {"schema_version": 1, "status": status, "program": f"Pressor {VERSION}", "profile": role, "format": "ogg", "bytes_before": before, "bytes": after,
                      "smaller_percent": round(100 * (1 - after / before), 1), "limit_bytes": limit, "files": done, "failed": failed}
            for name, text in {**(extra or {}), "delivery.json": json.dumps(result, indent=2, ensure_ascii=False)}.items():
                (staged / name).write_text(text, encoding="utf-8", newline="\n")
            promote(staged, target)
        finally:
            if staged.exists():
                shutil.rmtree(staged)
    return {"folder": str(target), **result}


def _bytes(count: int) -> str:
    return f"{count / 1e6:.1f} MB" if count >= 1e6 else f"{count / 1e3:.0f} KB"


def lines(result: dict[str, Any]) -> list[str]:
    text = [f"Smaller copies: {result['folder']}", f"  {_bytes(result['bytes_before'])} became {_bytes(result['bytes'])}, {result['smaller_percent']:g}% smaller. The WAV files are unchanged."]
    if result["status"] == "target_unmet":
        text.append(f"  That is more than the {_bytes(result['limit_bytes'])} you asked for. Going lower would cost quality, so it was not done.")
    text += [f"  {f['file']} has no smaller copy: {f['reason']}." for f in result["failed"]]
    text += [f"  {f['file']} now peaks at {f['peak_dbfs']:g} dBFS, which can clip." for f in result["files"] if f["peak_dbfs"] > 0]
    return text

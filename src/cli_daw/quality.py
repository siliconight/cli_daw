"""The check that every new song and sound goes through before anyone hears it.

It looks for faults that can be measured, and for nothing else. What can be put right safely is put right, and only if a second export proves it.
The rest is said openly. Whether it sounds good stays a question for people.
"""

from __future__ import annotations

import copy
import shutil
from typing import Any

import numpy as np

from . import listen, meter, repair
from .errors import DawError
from .project import Project
from .song import find

MOST = 3.0  # dB that a part which stands apart may be lowered
MONO = 4.5  # dB. Unrelated sides lose 3 in mono, which is harmless
SMALL = -16.0  # dB: the least that a sound needs above 200 Hz, against the whole, or a phone plays nothing
OFFSET = 0.01


def effect(audio: np.ndarray, loop: bool, rate: int = 48000) -> list[str]:
    """What is wrong with one finished sound effect. Usually nothing."""
    if not np.isfinite(audio).all():
        return ["it holds values that are no numbers"]
    found = []
    both, middle = float((audio**2).mean()), float((audio.mean(1) ** 2).mean())
    if both < 1e-12:
        return ["it is silent"]
    if (loss := meter.db(both) - meter.db(middle + 1e-15)) > MONO:
        found.append(f"it loses {loss:.0f} dB on a phone, which plays both sides as one")
    if np.abs(audio.mean(0)).max() > OFFSET:
        found.append("it does not swing around zero, so it can click")
    power = np.abs(np.fft.rfft(audio.mean(1), 1 << len(audio).bit_length())) ** 2
    if middle > 1e-12 and 10 * np.log10(power[round(200 * 2 * (len(power) - 1) / rate):].sum() / power.sum() + 1e-9) < SMALL:
        found.append("nearly all of it is too deep for a small speaker")
    if loop and np.abs(audio[0] - audio[-1]).max() > 1.5 * np.abs(np.diff(audio, axis=0)).max():
        found.append("it clicks where it starts over")
    return found


def _count(report: dict[str, Any]) -> int:
    return sum(f["kind"] != "contrast" for f in report["findings"])


def _settle(project: Project, report: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Lower the parts that stand apart from the others, a little, and keep it only if that helped and harmed nothing."""
    locked, moves = set(project.song.get("locks", [])), {}
    ids = {b["id"] for b in project.song["buses"]}
    for f in report["findings"]:
        if f["kind"] == "apart" and (bus := f"{f['part']}-bus") in ids and not locked & {bus, f["part"]}:
            moves[bus] = max(moves.get(bus, 0), min(MOST, f["by"] + 0.5))
    if not moves:
        return report, []
    trial = copy.deepcopy(project.song)
    for bus, by in moves.items():
        node = find(trial, bus)
        node["gain_db"] = round(node.get("gain_db", 0) - by, 2)
    after = listen.run(repair._Draft(project, trial))  # type: ignore[arg-type]
    if _count(after) >= _count(report) or {f["kind"] for f in after["findings"]} - {f["kind"] for f in report["findings"]}:
        shutil.rmtree(project.root / "renders" / after["export"], ignore_errors=True)  # our own attempt from a moment ago
        return report, []
    project.commit(trial, "Settle the mix: " + ", ".join(f"{b} -{by:.1f} dB" for b, by in moves.items()))
    return after, [f"The {b.removesuffix('-bus')} stood apart from the others, so it is {by:.1f} dB softer." for b, by in moves.items()]


def song(project: Project) -> dict[str, list[str]]:
    """Check a new song, put right what is safe to put right, and say what is left."""
    fixed = []
    try:
        mended = repair.run(project)
        if mended["changed"]:
            kinds = {r["fault"] for r in mended["reasons"]}
            fixed += ["The melody was covered, and can be followed now."] if "covered" in kinds else []
            fixed += ["The song was too loud at its peaks, and no longer is."] if "clipped" in kinds else []
    except DawError as e:
        if e.code != "repair_failed":
            raise
    report, more = _settle(project, listen.run(project))
    left = [f"At {listen._clock(f['start_seconds'])}: {f['observation']} {f['why_it_matters']}" for f in report["findings"]]
    return {"fixed": fixed + more, "left": left[:6]}

"""Finds a known recording inside finished audio, even under other sounds.

Pairs of strong points in the spectrum, and the time between them, survive mixing, EQ and changes of level. When many
pairs agree on one moment, the recording is in there. A copy at another speed or pitch is not found.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from .errors import DawError
from .fx.shape import resample
from .measure import load

RATE, SIZE, HOP = 12000, 1024, 128
ENOUGH = 22  # pairs that agree on one moment. In ten real songs, accidents reached 18 and hidden recordings started at 27
Marks = dict[tuple[int, int, int], list[int]]


def _points(audio: np.ndarray, rate: int) -> list[tuple[int, int]]:
    """Moments and frequencies that stand out from everything around them."""
    mono = resample(audio, rate / RATE)[:, 0] + 0.0 if rate != RATE else audio[:, 0]
    if len(mono) < SIZE:
        mono = np.pad(mono, (0, SIZE - len(mono)))
    views = np.lib.stride_tricks.sliding_window_view(mono, SIZE)[::HOP]
    level = np.log(np.abs(np.fft.rfft(views * np.hanning(SIZE), axis=1))[:, 4:480] + 1e-7)
    high = level
    for axis, reach in ((0, 6), (1, 9)):  # the highest neighbor, one direction after the other
        padded = np.pad(high, [(reach, reach) if a == axis else (0, 0) for a in (0, 1)], constant_values=-99)
        high = np.lib.stride_tricks.sliding_window_view(padded, 2 * reach + 1, axis=axis).max(-1)
    found = (level == high) & (level > level.max() - 8.5)
    return [(int(t), int(f)) for t, f in zip(*np.nonzero(found))]


def marks(audio: np.ndarray, rate: int) -> Marks:
    both = np.repeat(audio.mean(1, keepdims=True), 2, 1)
    points = _points(both, rate)
    result: Marks = defaultdict(list)
    for i, (t, f) in enumerate(points):
        pairs = 0
        for t2, f2 in points[i + 1:]:
            if t2 - t > 60 or pairs == 8:
                break
            if t2 - t >= 2 and abs(f2 - f) < 120:
                result[f, f2, t2 - t].append(t)
                pairs += 1
    return result


def find(audio: np.ndarray, rate: int, known: dict[str, Marks]) -> list[dict[str, Any]]:
    """Which known recordings are heard, and when. The strongest first."""
    heard, result = marks(audio, rate), []
    for name, source in known.items():
        moments: Counter[int] = Counter()
        for (f, f2, gap), times in source.items():
            seen = {(t - own) // 2 for d in (-1, 0, 1) for t in heard.get((f, f2, gap + d), ()) for own in times}
            moments.update(seen)
        if not moments:
            continue
        joined = {m: n + moments.get(m + 1, 0) for m, n in moments.items()}
        moment = max(joined, key=joined.__getitem__)
        size = sum(map(len, source.values()))
        usual = float(np.median(list(joined.values())))
        if joined[moment] >= max(ENOUGH, 5 * usual):
            result.append({"name": name, "at_seconds": round(max(0, moment * 2 * HOP / RATE), 2), "agreeing": joined[moment], "share": round(joined[moment] / size, 2)})
    return sorted(result, key=lambda r: -r["agreeing"])


def check(path: Path, folder: Path) -> dict[str, Any]:
    """Compare a finished file with every WAV and FLAC file in a folder."""
    if not folder.is_dir():
        raise DawError("file_missing", f"{folder} is not a folder.", "Name the folder with the recordings to look for.")
    files = [p for p in sorted(folder.rglob("*")) if p.suffix.lower() in (".wav", ".flac") and p.is_file() and p.resolve() != path.resolve()]
    if not files or len(files) > 5000:
        raise DawError("no_recordings", f"{folder} must hold between 1 and 5000 WAV or FLAC files.")
    known, skipped = {}, []
    for file in files:
        try:
            source = load(file)
            known[str(file.relative_to(folder))] = marks(source.samples.astype(np.float64), source.rate)
        except DawError:
            skipped.append(file.name)
    heard = load(path)
    short = [n for n, m in known.items() if sum(map(len, m.values())) < ENOUGH]
    return {"found": find(heard.samples.astype(np.float64), heard.rate, known), "compared": len(known), "skipped": skipped, "too_short_to_tell": short}

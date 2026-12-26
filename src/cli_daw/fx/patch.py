"""A small synthesizer for effects: oscillators, noise, filters, envelopes and modulation, played from a list of plain numbers.

A patch is one voice. Times are in milliseconds, tones in Hz. A value that moves is a list of points, [[ms, value], ...]. The same patch and
seed always give the same sound. With `round`, the voice is a loop without a seam: its end runs into its own beginning.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .shape import RATE, fast

Patch = dict[str, Any]
SLOPES = {"white": 0.0, "pink": 0.5, "brown": 1.0}
KERNELS = 14  # different grains, which are then scattered
MOST_GRAINS = 6000


def _points(value: Any, t: np.ndarray, log: bool = True) -> np.ndarray:
    """A number, or a line through points, at every moment. Tones move evenly for the ear."""
    if not isinstance(value, list):
        return np.full(len(t), float(value))
    at, what = np.array([p[0] for p in value], float) / 1000, np.array([p[1] for p in value], float)
    return np.exp(np.interp(t, at, np.log(np.maximum(what, 1e-3)))) if log else np.interp(t, at, what)


def _wander(rs: np.random.RandomState, n: int, every: float, circle: bool) -> np.ndarray:
    """A smooth random line between -1 and 1 with a new direction every so many milliseconds."""
    count = max(3, round(n / RATE / every * 1000)) if circle else max(4, int(n / RATE / every * 1000) + 4)
    marks = rs.uniform(-1, 1, count)
    x = np.arange(n) / n * count if circle else np.arange(n) / RATE / every * 1000
    i = x.astype(int)
    f = x - i
    f = f * f * (3 - 2 * f)
    return marks[i % count] * (1 - f) + marks[(i + 1) % count] * f


def _step(phase: np.ndarray, width: np.ndarray) -> np.ndarray:
    """What takes the edge off a jump, so that it does not fold back as false tones."""
    late, soon = phase < width, phase > 1 - width
    result = np.zeros_like(phase)
    a, b = phase[late] / width[late], (phase[soon] - 1) / width[soon]
    result[late], result[soon] = 2 * a - a * a - 1, b * b + 2 * b + 1
    return result


def _wave(kind: str, turns: np.ndarray, pace: np.ndarray, width: float) -> np.ndarray:
    phase, pace = turns % 1, np.clip(pace, 1e-6, 0.49)
    if kind == "sine":
        return np.sin(2 * np.pi * turns)
    if kind == "triangle":
        return 1 - 4 * np.abs(phase - 0.5)
    saw = 2 * phase - 1 - _step(phase, pace)
    if kind == "saw":
        return saw
    other = (phase + 1 - width) % 1
    wave = saw - (2 * other - 1 - _step(other, pace))
    return wave - wave.mean() if len(wave) else wave


def _noise(rs: np.random.RandomState, n: int, color: str) -> np.ndarray:
    size = n if n % 2 == 0 else n + 1
    freq = np.maximum(np.fft.rfftfreq(size, 1 / RATE), 25)
    return np.fft.irfft(np.fft.rfft(rs.normal(0, 1, size)) * (1000 / freq) ** SLOPES[color] * (freq > 25), size)[:n]


def _answer(kind: str, ratio: np.ndarray, q: float) -> np.ndarray:
    """How a filter with two poles answers at so many times its own frequency."""
    below = 1 - ratio**2 + 1j * ratio / q
    return {"lp": 1 / below, "hp": -(ratio**2) / below, "bp": 1j * ratio / q / below}[kind]


def _filter(x: np.ndarray, kind: str, center: np.ndarray, q: float, circle: bool) -> np.ndarray:
    """A filter that may move. Many still ones side by side are faded into each other. It never sounds before what it filters."""
    n = len(x)
    size = n if circle else fast(n + RATE // 5)
    spectrum, freq = np.fft.rfft(x, size), np.fft.rfftfreq(size, 1 / RATE)
    center = np.clip(center, 25, 20000)

    def still(hz: float) -> np.ndarray:
        return np.fft.irfft(spectrum * _answer(kind, freq / hz, q), size)[:n]
    if np.ptp(center) < 1e-9:
        return still(float(center[0]))
    step = 0.22 if q > 2 else 0.4  # octaves
    place = np.log2(center) / step
    result = np.zeros(n)
    for mark in range(int(np.floor(place.min())), int(np.ceil(place.max())) + 1):
        share = np.maximum(0, 1 - np.abs(place - mark))
        if share.any():
            result += still(2 ** (mark * step)) * share
    return result


def _level(p: Patch, t: np.ndarray, rs: np.random.RandomState, circle: bool) -> np.ndarray:
    level = np.ones(len(t))
    ms = t * 1000
    if "env" in p:
        attack, decay, sustain, release = p["env"]
        hold = p.get("hold", 0)
        level = np.minimum(1, ms / max(attack, 0.05))
        after = np.maximum(0, ms - attack)
        level *= sustain + (1 - sustain) * np.exp(-4.6 * after / max(decay, 0.1))
        if sustain and ("hold" in p or "swell" not in p):
            level *= np.exp(-4.6 * np.maximum(0, ms - attack - hold) / max(release, 1))
    if "swell" in p:
        level = level * _points(p["swell"], t, log=False)
    if "am" in p:
        hz, depth = p["am"]
        if circle:
            hz = max(1, round(hz * len(t) / RATE)) * RATE / len(t)
        level = level * (1 - depth * (0.5 + 0.5 * np.cos(2 * np.pi * hz * t)))
    if "uneven" in p:
        every, depth = p["uneven"]
        level = level * 10 ** (depth * (_wander(rs, len(t), every, circle) - 1) / 40)
    if "gate" in p:  # it breaks off and comes back, for uneven stretches
        short, long = p["gate"]
        at, on, open_ = 0, True, np.zeros(len(t))
        while at < len(t):
            end = at + max(8, int(rs.uniform(short, long) / 1000 * RATE))
            open_[at:end] = on * rs.uniform(0.5, 1)
            at, on = end, not on
        kernel = np.hanning(99)[1:-1]
        level = level * np.convolve(np.pad(open_, 48, "wrap" if circle else "edge"), kernel / kernel.sum(), "valid")
    return level


def _voice(p: Patch, n: int, rs: np.random.RandomState, scale: float = 1.0) -> np.ndarray:
    """One voice, in mono, without its repeats."""
    t, circle = np.arange(n) / RATE, bool(p.get("round"))
    if "partials" in p:  # tones that each die away in their own time, as in anything that is struck
        x = np.zeros(n)
        for hz, decay, db in p["partials"]:
            if hz * scale < 20000:
                x += 10 ** (db / 20) * np.sin(2 * np.pi * hz * scale * t + rs.uniform(0, 6.28)) * np.exp(-4600 * t / decay)
        x *= np.minimum(1, t / 0.0004)
    elif "noise" in p:
        x = _noise(rs, n, p["noise"])
    else:
        hz = _points(p.get("hz", 440), t) * scale
        if "drift" in p:
            hz = hz * 2 ** (p["drift"][1] / 12 * _wander(rs, n, p["drift"][0], circle))
        if "vib" in p:
            rate = max(1, round(p["vib"][0] * n / RATE)) * RATE / n if circle else p["vib"][0]
            hz = hz * 2 ** (p["vib"][1] / 12 * np.sin(2 * np.pi * rate * t))
        turns = np.cumsum(hz) / RATE
        if circle:
            turns *= max(1, round(turns[-1])) / turns[-1]
        turns -= turns[0]
        pace = hz / RATE
        if "fm" in p:
            other, depth, decay = p["fm"]
            bend = depth * np.sin(2 * np.pi * (turns * other)) * (np.exp(-4.6 * t * 1000 / decay) if decay else 1)
            turns = turns + bend / (2 * np.pi)
        x = _wave(p.get("osc", "sine"), turns, pace, p.get("width", 0.5))
    if "ring" in p:
        rate = max(1, round(p["ring"] * n / RATE)) * RATE / n if circle else p["ring"]
        x = x * np.sin(2 * np.pi * rate * t)
    early = _level(p, t, rs, circle) if "drive" in p or "formants" in p else None
    if early is not None:
        x = x * early
    if drive := p.get("drive", 0):
        x = np.tanh(x / max(1e-9, np.abs(x).max()) * (1 + 7 * drive)) + 0.08 * drive * x**2
    q = p.get("q", 0.7)
    for kind in ("hp", "lp", "bp"):
        if kind in p:
            center = _points(p[kind], t) * (scale if kind == "bp" else 1)
            if "flow" in p and kind != "hp":
                center = center * 2 ** (p["flow"][1] * _wander(rs, n, p["flow"][0], circle))
            x = _filter(x, kind, center, q if kind == "bp" else min(q, 1.2), circle)
    if "formants" in p:  # a mouth or a pipe: a few narrow filters side by side
        x = sum(10 ** (db / 20) * _filter(x, "bp", _points(hz, t) * scale**0.3, width, circle) for hz, width, db in p["formants"])
    return x if early is not None else x * _level(p, t, rs, circle)


def _length(p: Patch) -> int:
    """How long one grain or one repeat needs, in samples."""
    if "partials" in p:
        ms = max(d for _, d, _ in p["partials"]) * 1.4
    elif "env" in p:
        attack, decay, sustain, release = p["env"]
        ms = attack + (p.get("hold", 0) + release * 1.4 if sustain else decay * 1.4)
    else:
        ms = 100
    if "swell" in p:
        ms = max(ms if "env" in p else 0, p["swell"][-1][0])
    return max(32, round(ms / 1000 * RATE))


def _scatter(p: Patch, n: int, rs: np.random.RandomState) -> np.ndarray:
    """Many small events. `count` of them fall within `over` ms, with tones between `low` and `high` times the patch's own.

    With `thin` above 1 they come fast at first and then ever more slowly. `fade` is how many dB the last ones are softer.
    """
    g, circle = p["grains"], bool(p.get("round"))
    one = {k: v for k, v in p.items() if k not in ("grains", "repeat", "round")}
    size = min(n, _length(one))
    kernels = []
    for _ in range(min(KERNELS, g["count"])):
        scale = float(np.exp(rs.uniform(np.log(g.get("low", 0.8)), np.log(g.get("high", 1.25)))))
        x = _voice(one, size, rs, scale) * np.minimum(1, np.arange(size, 0, -1) / 24)
        kernels.append(x / max(1e-9, np.abs(x).max()))
    over = min(n, round(g["over"] / 1000 * RATE)) if not circle else n
    result = np.zeros(n + size)
    count = min(MOST_GRAINS, g["count"])
    places = np.sort(rs.uniform(0, 1, count)) if g.get("loose", 1) else np.arange(count) / count
    if not circle:
        places[0] = 0
    for i, x in enumerate(places ** g.get("thin", 1)):
        at = min(n - 1, int(x * over))
        level = 10 ** (-(rs.uniform(0, g.get("spread", 9)) + g.get("fade", 0) * x) / 20)
        result[at:at + size] += kernels[rs.randint(len(kernels))] * level
    if circle:
        result[:size] += result[n:n + size]
    return result[:n]


def _repeated(p: Patch, n: int, rs: np.random.RandomState) -> np.ndarray:
    """The same event again at each of these times: [ms, dB, times its tone]."""
    one = {k: v for k, v in p.items() if k not in ("repeat", "round")}
    result = np.zeros(n)
    for ms, db, scale in p["repeat"]:
        at = round(ms / 1000 * RATE)
        size = min(n - at, _length(one)) if "grains" not in one else n - at
        if size > 0:
            x = _scatter(one, size, rs) if "grains" in one else _voice(one, size, rs, scale)
            x[-min(size, 48):] *= np.linspace(1, 0, min(size, 48))
            result[at:at + size] += x / max(1e-9, np.abs(x).max()) * 10 ** (db / 20)
    return result


def play(p: Patch, n: int, rs: np.random.RandomState) -> np.ndarray:
    """A patch in stereo. `wide` from 0 to 1 says how much its two sides differ."""
    run = _repeated if "repeat" in p else _scatter if "grains" in p else _voice
    middle = run(p, n, rs)
    if not (wide := p.get("wide", 0)):
        return np.repeat(middle[:, None], 2, 1)
    side = run(p, n, rs)
    side *= np.abs(middle).max() / max(1e-9, np.abs(side).max())
    a, b = np.cos(wide * np.pi / 4), np.sin(wide * np.pi / 4)
    return np.stack([a * middle + b * side, a * middle - b * side], 1)

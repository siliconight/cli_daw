"""Sounds made from nothing: noise, wind, drops, bubbles, thumps, rings, tones, whooshes, engines, scrapes, throats, springs and knocks.

The same settings and seed always give the same sound. Each one comes back in stereo with a peak of 1.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .patch import play
from .shape import RATE, fast, filtered

# How a struck thing rings: its partials, how long it rings, and how much sooner the high ones stop.
MATERIALS = {"metal": ((1, 2.32, 2.76, 4.25, 5.4, 6.93, 8.93, 11.3, 13.7), 1.0, 0.35), "glass": ((1, 2.8, 4.1, 5.4, 7.9, 9.6, 12.2), 0.45, 0.3),
             "wood": ((1, 2.57, 4.9, 6.2, 8.8), 0.07, 0.9), "stone": ((1, 1.83, 3.1, 4.7, 6.6), 0.03, 0.6),
             "crystal": ((1, 2, 3.01, 4.17, 5.43, 6.8), 1.6, 0.5), "plastic": ((1, 2.1, 3.4, 5.2), 0.04, 0.8),
             "string": ((1, 2.01, 3.03, 4.07, 5.13, 6.22, 7.35, 8.5), 1.0, 0.6), "bar": ((1, 3.93, 9.2), 1.0, 0.9)}
Spec = dict[str, Any]


def _slow(rs: np.random.RandomState, length: int, every: float) -> np.ndarray:
    """A line that wanders smoothly between -1 and 1, with a new direction every so many seconds."""
    points = max(4, math.ceil(length / RATE / every) + 3)
    marks, x = rs.uniform(-1, 1, points), np.arange(length) / RATE / every + rs.uniform()
    i = x.astype(int)
    f = x - i
    f = f * f * (3 - 2 * f)
    return marks[i] * (1 - f) + marks[np.minimum(i + 1, points - 1)] * f


def _colored(rs: np.random.RandomState, length: int, slope: float) -> np.ndarray:
    """Noise that rises or falls by so many dB per octave. The sides are related, as they are in a real place."""
    size = fast(length)
    noise = rs.normal(0, 1, (size, 2)).astype(np.float32)  # precise far beyond what a 24-bit file holds, and twice as fast
    noise = noise @ np.array([[0.9, 0.436], [0.436, 0.9]], np.float32)
    freq = np.maximum(np.fft.rfftfreq(size, 1 / RATE), 20)
    curve = (freq / 1000) ** (slope / 6.0206) * (freq > 25).astype(np.float32)
    return np.fft.irfft(np.fft.rfft(noise, axis=0) * curve.astype(np.float32)[:, None], size, axis=0)[:length]


def _moving(noise: np.ndarray, center: np.ndarray, octaves: float) -> np.ndarray:
    """Noise heard through a window that moves up and down: the center in Hz for each sample."""
    size = fast(len(noise))
    spectrum, freq = np.fft.rfft(noise, size, axis=0), np.log2(np.maximum(np.fft.rfftfreq(size, 1 / RATE), 1))
    place, step = np.log2(np.clip(center, 25, 18000)), max(0.2, octaves / 2)
    marks = np.arange(math.floor((place.min() - 2 * octaves) / step), math.ceil((place.max() + 2 * octaves) / step) + 1) * step
    result = np.zeros_like(noise)
    for mark in marks:
        share = np.exp(-0.5 * ((place - mark) / octaves) ** 2).astype(np.float32)
        if share.max() < 0.01 or mark > 14.2:
            continue
        band = spectrum * np.maximum(0, 1 - np.abs(freq - mark) / step).astype(np.float32)[:, None]
        result += np.fft.irfft(band, size, axis=0)[:len(noise)] * share[:, None]
    return result


def _grains(rs: np.random.RandomState, length: int, density: float, kernels: list[np.ndarray], spread: float) -> np.ndarray:
    """Many small events at random moments, places and strengths, each with one of a few shapes."""
    result = np.zeros((2, length + max(map(len, kernels))))
    count = rs.poisson(density * length / RATE / len(kernels), len(kernels))
    for kernel, n in zip(kernels, np.maximum(count, 1 if density * length / RATE > len(kernels) else count)):
        at, strength, place = rs.randint(0, length, n), 10 ** (-rs.exponential(spread, n) / 20), rs.uniform(0.15, 0.85, n) * np.pi / 2
        for start, left, right in zip(at.tolist(), (strength * np.cos(place)).tolist(), (strength * np.sin(place)).tolist()):
            stop = start + len(kernel)
            result[0, start:stop] += kernel * left
            result[1, start:stop] += kernel * right
    return result[:, :length].T


def _noise(rs: np.random.RandomState, s: Spec, n: int) -> np.ndarray:
    return _colored(rs, n, s.get("color", -3))


def _wind(rs: np.random.RandomState, s: Spec, n: int) -> np.ndarray:
    rough, hz = s.get("rough", 0.5), s.get("hz", 400)
    gust = _slow(rs, n, 3.1) * 0.6 + _slow(rs, n, 0.9) * 0.3 + _slow(rs, n, 0.23) * 0.1
    low = _moving(_colored(rs, n, -5), hz * 2 ** (gust * (0.5 + rough)), 0.7)
    whistle = _moving(_colored(rs, n, -3), hz * 3.1 * 2 ** (gust * (0.6 + rough) + 0.1 * _slow(rs, n, 0.4)), 0.2)
    return (low + whistle * 0.5 * rough) * (10 ** (gust * (6 + 12 * rough) / 20))[:, None]


def _drops(rs: np.random.RandomState, s: Spec, n: int) -> np.ndarray:
    """Rain, gravel, sparks or fire: short ticks, each with its own tone."""
    hz, decay = s.get("hz", 3000), s.get("decay", 0.004)
    kernels = []
    for _ in range(24):
        own = decay * 2 ** rs.uniform(-1.2, 1.2)
        t = np.arange(round(min(0.4, own * 7) * RATE) + 8) / RATE
        tone = np.sin(2 * np.pi * min(16000, hz * 2 ** rs.uniform(-1.3, 1.3)) * t + rs.uniform(0, 6.28))
        kernels.append((tone * 0.6 + rs.normal(0, 0.6, len(t))) * np.exp(-t / own))
    return _grains(rs, n, s.get("density", 100), kernels, 4 + 14 * s.get("rough", 0.5))


def _bubbles(rs: np.random.RandomState, s: Spec, n: int) -> np.ndarray:
    """Water: every bubble rings for a moment and rises in pitch as it reaches the surface."""
    kernels = []
    for _ in range(40):
        hz = min(9000, s.get("hz", 700) * 2 ** rs.normal(0.3, 0.9))
        own = 0.13 * (hz / 400) ** -0.8 * s.get("decay", 0.1) * 10
        t = np.arange(round(min(0.5, own * 6) * RATE) + 8) / RATE
        rise = 1 + rs.uniform(0, 1.2) * t / own * 0.12
        kernels.append(np.sin(2 * np.pi * hz * t * rise) * np.exp(-t / own) * np.minimum(1, t / 0.0008) * (400 / hz) ** 0.3)
    return _grains(rs, n, s.get("density", 60), kernels, 4 + 14 * s.get("rough", 0.5))


def _glide(s: Spec, n: int, over: float) -> np.ndarray:
    """The phase, in turns, of a tone that glides from hz to hz_end."""
    begin = s.get("hz", 440)
    end = s.get("hz_end", begin)
    return np.cumsum(end + (begin - end) * np.exp(-np.arange(n) / RATE / over)) / RATE


def _thump(rs: np.random.RandomState, s: Spec, n: int) -> np.ndarray:
    t = np.arange(n) / RATE
    wave = np.sin(2 * np.pi * _glide({"hz": 160, "hz_end": 48, **s}, n, s.get("glide", 0.025)))
    click = _colored(rs, n, -2)[:, 0] * np.exp(-t / 0.002) * 0.25 * s.get("rough", 0.3)
    return np.repeat(((wave + click) * np.exp(-t / s.get("decay", 0.12)) * np.minimum(1, t / 0.0006))[:, None], 2, 1)


def _ring(rs: np.random.RandomState, s: Spec, n: int) -> np.ndarray:
    ratios, long, damp = MATERIALS[s.get("material", "metal")]
    t, rough, base = np.arange(n) / RATE, s.get("rough", 0.3), s.get("decay", 1.0) * long
    result = np.zeros((n, 2))
    for i, ratio in enumerate(ratios):
        for side in (-1, 1):  # nothing real is perfectly round, so each partial is a close pair that beats
            hz = s.get("hz", 400) * ratio * (1 + rs.uniform(-0.03, 0.03) * rough) * (1 + side * rs.uniform(0.0003, 0.003))
            if hz < 18000:
                level, place = rs.uniform(0.4, 1) / (1 + i) ** 0.6, rs.uniform(0.25, 0.75) * np.pi / 2
                wave = level * np.sin(2 * np.pi * hz * t + rs.uniform(0, 6.28)) * np.exp(-t / base * ratio**damp)
                result += wave[:, None] * [math.cos(place), math.sin(place)]
    strike = _colored(rs, n, 0) * np.exp(-t / (0.0015 + 0.004 * rough))[:, None]
    return (result / np.abs(result).max() + strike * (0.15 + 0.35 * rough) / 3) * np.minimum(1, t / 0.0003)[:, None]


def _tone(rs: np.random.RandomState, s: Spec, n: int) -> np.ndarray:
    """A bright or soft electric tone. Roughness bends it with a second tone that does not fit."""
    t, rough = np.arange(n) / RATE, s.get("rough", 0.2)
    phase = _glide(s, n, s.get("glide", 0.08))
    result = np.zeros((n, 2))
    ratio = [0.5, 1, 1.5, 2, 1.414, 2.76, 3.51][rs.randint(7) if rough > 0.35 else rs.randint(4)]
    for shift, sides in ((-0.0025, (1, 0.35)), (0, (0.7, 0.7)), (0.0025, (0.35, 1))):
        p = phase * (1 + shift) + rs.uniform()
        bend = np.sin(2 * np.pi * p * ratio) * rough * 6 * np.exp(-t / max(0.05, s.get("decay", 0.4)))
        result += np.sin(2 * np.pi * p + bend)[:, None] * sides
    return result * (np.exp(-t / s.get("decay", 0.4)) * np.minimum(1, t / 0.002))[:, None]


def _whoosh(rs: np.random.RandomState, s: Spec, n: int) -> np.ndarray:
    """Something rushes past: it swells and brightens, and falls away again. `glide` is the moment it passes, from 0 to 1."""
    x, top = np.arange(n) / n, min(0.95, max(0.05, s.get("glide", 0.55)))
    near = np.where(x < top, x / top, (1 - x) / (1 - top))
    low, high = s.get("hz", 200), s.get("hz_end", 2500)
    swell = near ** (2.2 + 2 * s.get("rough", 0.3)) * 10 ** (_slow(rs, n, 0.06) * 6 * s.get("rough", 0.3) / 20)
    air = _moving(_colored(rs, n, -2), low * (high / low) ** (near**1.5), 0.6)
    body = _moving(_colored(rs, n, -5), low * 0.6 * (1 + near), 0.5)
    return (air / np.abs(air).max() + 0.7 * body / np.abs(body).max()) * swell[:, None]


def _engine(rs: np.random.RandomState, s: Spec, n: int) -> np.ndarray:
    """One bang for each cylinder, ringing in the exhaust. Its hertz are bangs per second."""
    rough, begin = s.get("rough", 0.4), s.get("hz", 60)
    speed = begin * (s.get("hz_end", begin) / begin) ** (np.arange(n) / n) * (1 + 0.012 * rough * _slow(rs, n, 0.35))
    turns = np.cumsum(speed) / RATE
    at = np.searchsorted(turns, np.arange(1, int(turns[-1]) + 1))
    at = np.minimum(n - 1, np.maximum(0, at + (rs.normal(0, 0.02 * rough, len(at)) * RATE / begin).astype(int)))
    cylinders = rs.uniform(1 - 0.6 * rough, 1, 8)
    bangs = np.zeros(n)
    np.add.at(bangs, at, cylinders[np.arange(len(at)) % 8] * rs.uniform(1 - 0.3 * rough, 1, len(at)))
    t = np.arange(round(0.12 * RATE)) / RATE
    size = fast(n + len(t))
    result = np.zeros((n, 2))
    for side in range(2):
        pipe = sum(np.sin(2 * np.pi * hz * rs.uniform(0.97, 1.03) * t) * np.exp(-t / own) * level
                   for hz, own, level in ((62, 0.03, 1), (118, 0.02, 0.9), (240, 0.012, 0.6), (530, 0.006, 0.45), (1300, 0.003, 0.3)))
        pipe = pipe + rs.normal(0, 0.35 * rough, len(t)) * np.exp(-t / 0.004)
        push = np.exp(-t / 0.02)
        pipe = pipe - push * pipe.sum() / push.sum()  # or fast bangs would pile up into a push that nobody hears
        result[:, side] = np.fft.irfft(np.fft.rfft(bangs, size) * np.fft.rfft(pipe, size), size)[:n]
    air = _colored(rs, n, -4)
    pulse = np.convolve(bangs, np.exp(-np.arange(960) / 240), "full")[:n]
    return filtered(np.tanh(result * 1.4) + air / np.abs(air).max() * (0.1 + 0.5 * pulse)[:, None] * (0.2 + 0.4 * rough), "high", 20)


def _through(rs: np.random.RandomState, source: np.ndarray, modes: list[tuple[float, float, float]]) -> np.ndarray:
    """Something that is struck or rubbed, ringing in a body with these pitches, seconds and levels."""
    t = np.arange(round(0.5 * RATE)) / RATE
    size = fast(len(source) + len(t))
    result = np.zeros((len(source), 2))
    for side in range(2):
        body = sum(level * rs.uniform(0.7, 1.3) * np.sin(2 * np.pi * hz * rs.uniform(0.985, 1.015) * t + rs.uniform(0, 6.28)) * np.exp(-t / own) for hz, own, level in modes)
        result[:, side] = np.fft.irfft(np.fft.rfft(source, size) * np.fft.rfft(body, size), size)[:len(source)]
    return result


def _scrape(rs: np.random.RandomState, s: Spec, n: int) -> np.ndarray:
    """Heavy stone dragged over floorboards: it sticks, lets go, and the wood under it groans. Its hertz are slips per second."""
    rough, rate = s.get("rough", 0.6), s.get("hz", 45)
    pull = rate * (s.get("hz_end", rate) / rate) ** (np.arange(n) / n) * 2 ** (0.9 * _slow(rs, n, 0.4) + 0.5 * rough * _slow(rs, n, 0.09))
    turns = np.cumsum(pull) / RATE
    at = np.searchsorted(turns, np.arange(1, int(turns[-1]) + 1))
    at = np.clip(at + (rs.normal(0, 0.18 * rough, len(at)) * RATE / rate).astype(int), 0, n - 1)
    press = 10 ** (_slow(rs, n, 0.25) * 7 / 20)
    slips = np.zeros(n)
    np.add.at(slips, at, press[at] * 10 ** (-rs.exponential(4, len(at)) / 20))
    grit = _colored(rs, n, 1)[:, 0]
    rub = np.convolve(slips, np.exp(-np.arange(1440) / 380), "full")[:n]
    source = slips + 0.05 * grit / np.abs(grit).max() * rub
    boards = [(hz * rs.uniform(0.9, 1.1), own, level) for hz, own, level in
              ((88, 0.09, 1), (171, 0.06, 0.9), (263, 0.05, 0.8), (412, 0.035, 0.6), (690, 0.02, 0.45), (1180, 0.012, 0.35), (2300, 0.006, 0.3), (4100, 0.003, 0.25))]
    result = _through(rs, source, boards)
    return result / np.abs(result).max() + 0.25 * (grit / np.abs(grit).max() * rub / rub.max())[:, None]


def _spring(rs: np.random.RandomState, s: Spec, n: int) -> np.ndarray:
    """A long spring or wire that is struck at one end. High tones run through it faster than low ones, so a click arrives as a falling
    sweep, and again after each trip there and back. `hz` is the tone that arrives after `glide` seconds; a longer wire has a longer glide.
    """
    size = fast(2 * n + RATE)
    freq = np.fft.rfftfreq(size, 1 / RATE)
    hz, arrive, rough = s.get("hz", 1000), s.get("glide", 0.03), s.get("rough", 0.3)
    result = np.zeros((n, 2))
    for side in range(2):
        for coil in range(2):  # two takes that never agree completely
            own = arrive * rs.uniform(0.94, 1.06)
            total = np.zeros(len(freq), complex)
            for trip in range(6):
                far = own * (2 * trip + 1)
                loss = np.exp(-far / s.get("decay", 0.12)) * np.exp(-freq * far / (900 + 2600 * (1 - rough)))
                total += loss * (-1) ** trip * np.exp(-2j * np.pi * 2 * far * np.sqrt(hz * freq))
            total *= (freq / (freq + 90)) ** 4 / (1 + (freq / 14000) ** 4)
            total *= 1 + 0.5 * rough * np.interp(freq, np.linspace(0, RATE / 2, 90), rs.uniform(-1, 1, 90))  # what it hangs from colors it
            result[:, side] += np.fft.irfft(total, size)[:n] * (1 if coil == side else 0.5)
    return result


# How a floor or a panel answers: how long it rings, how much of that lies low, and how much of the contact itself is heard.
PANELS = {"wood": (0.013, 0.2, 0.6), "stone": (0.005, 0.1, 1.0), "metal": (0.05, 0.1, 0.6), "blade": (0.55, -0.15, 0.5)}


def _knock(rs: np.random.RandomState, s: Spec, n: int) -> np.ndarray:
    """A shoe on a floor, or anything blunt on a panel. A wide surface has dozens of short tones that do not belong together, so no
    note is heard. A single tone would be a drum. With `glide`, the sole rolls on and the toe lands after so many seconds.
    """
    ring, dark, contact = PANELS.get(s.get("material", "wood"), PANELS["wood"])
    rough, base, later = s.get("rough", 0.5), s.get("hz", 90), s.get("glide", 0)
    push = np.zeros(n)
    t = np.arange(n) / RATE

    def land(at: float, level: float, soft: float) -> None:
        for hit in range(1 + rs.randint(1, 4)):  # the edge of a heel never lands all at once
            x = t - at - (hit > 0) * rs.uniform(0.002, 0.012)
            push[:] += level * (1 if hit == 0 else rs.uniform(0.2, 0.6)) * np.where(x > 0, np.exp(-np.maximum(x, 0) / soft) * np.minimum(1, np.maximum(x, 0) / 0.0004), 0) * rs.normal(0, 1, n)
    land(0.0, 1.0, rs.uniform(0.002, 0.004))
    if later:
        land(later, rs.uniform(0.35, 0.6), rs.uniform(0.004, 0.008))
        roll = np.where(t < later * 1.6, np.sin(np.pi * np.minimum(1, t / (later * 1.6))), 0)  # grit under the sole
        push += rough * 0.9 * roll * (rs.uniform(0, 1, n) < 900 / RATE) * rs.normal(0, 1, n)
    modes = []
    for hz in base * 2 ** (np.sort(rs.uniform(0, 6, 56))):
        modes.append((float(hz), ring * (hz / 300) ** -0.55 * rs.uniform(0.6, 1.4), float((hz / base) ** -dark * rs.uniform(0.3, 1))))
    body = _through(rs, push, modes)
    touch = np.diff(push, prepend=0.0) * 0.5 + push * 0.5
    touch /= np.abs(touch).max()
    return body / np.abs(body).max() + contact * touch[:, None]


def _throat(rs: np.random.RandomState, s: Spec, n: int) -> np.ndarray:
    """A large animal: folds that flap unevenly, a second voice an octave below, breath, and a mouth that opens and closes again."""
    rough, x = s.get("rough", 0.6), np.arange(n) / n
    begin, end = s.get("hz", 70), s.get("hz_end", s.get("hz", 70) * 0.7)
    rise = np.where(x < 0.25, 0.8 + 0.8 * x, 1.0) * begin * (end / begin) ** x
    hz = rise * 2 ** (0.12 * _slow(rs, n, 0.13) + 0.10 * rough * _slow(rs, n, 0.018))
    phase = np.cumsum(hz) / RATE
    flap = (phase % 1) ** 3 - 0.25  # air builds up, and bursts through
    lower = (phase / 2 % 1) ** 4 - 0.2
    breath = _colored(rs, n, -1)
    breath /= np.abs(breath).max()
    air = breath * (0.25 + 0.9 * (phase % 1)[:, None] ** 2)
    voice = flap + lower * (0.4 + 0.6 * rough) * (1 + _slow(rs, n, 0.07)) / 1.5
    source = voice[:, None] * (1 + 0.7 * rough * _slow(rs, n, 0.03))[:, None] + air * (0.35 + 0.5 * rough)
    mouth = np.sin(np.pi * np.clip(x * 1.15, 0, 1)) ** 0.7
    size = s.get("hz", 70) / 70
    shift = size ** 0.45
    result = 0.35 * _moving(source.astype(np.float32), np.full(n, 110.0 * shift), 0.7)
    for low, high, width, level in ((260, 620, 0.32, 1.0), (750, 1250, 0.25, 0.8), (1900, 2700, 0.3, 0.55), (3400, 4300, 0.4, 0.3)):
        result += level * _moving(source.astype(np.float32), (low + (high - low) * mouth) * shift, width)
    return result


KINDS = {"noise": _noise, "wind": _wind, "drops": _drops, "bubbles": _bubbles, "thump": _thump, "ring": _ring, "tone": _tone,
         "whoosh": _whoosh, "engine": _engine, "scrape": _scrape, "throat": _throat, "spring": _spring, "knock": _knock,
         "patch": lambda rs, s, n: play(s["patch"], n, rs)}


def make(spec: Spec) -> np.ndarray:
    sound = KINDS[spec["kind"]](np.random.RandomState(spec.get("seed", 0)), spec, max(16, round(spec["seconds"] * RATE)))
    sound = np.asarray(sound, np.float64)
    peak = np.abs(sound).max()
    return sound / peak if peak > 0 else sound

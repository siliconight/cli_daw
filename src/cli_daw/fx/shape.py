"""Shaping a recording: speed, pitch, direction, tone, drive, level and place.

Everything works on the whole sound at once and in samples, so a change always lands on the same sample. Nothing
here looks ahead, so the start of a sound stays as sharp as it was recorded.
"""

from __future__ import annotations

import math
from fractions import Fraction
from functools import lru_cache

import numpy as np

RATE = 48000
_TAPS, _FINE = 32, 512  # neighbors on each side of a new sample, and steps of the table between two samples


def fast(length: int) -> int:
    """The next length that a Fourier transform handles quickly."""
    top = 1 << max(3, length - 1).bit_length()
    return next(n for n in (top // 8 * 5, top // 4 * 3, top // 8 * 7, top) if n >= length)


@lru_cache
def _table() -> np.ndarray:
    x = np.arange(_TAPS * _FINE + 2) / _FINE
    return np.sinc(x) * np.i0(9 * np.sqrt(np.maximum(0, 1 - (x / _TAPS) ** 2))) / np.i0(9)


def _weights(away: np.ndarray, narrow: float) -> np.ndarray:
    away = np.minimum(np.abs(away) / narrow * _FINE, _TAPS * _FINE)
    low, table = away.astype(np.int64), _table()
    return (table[low] + (table[low + 1] - table[low]) * (away - low)) / narrow


def resample(audio: np.ndarray, step: float, length: int | None = None) -> np.ndarray:
    """Read the sound at another speed: a step of 2 is twice as fast and an octave up."""
    if not 1 / 64 <= step <= 64:
        raise ValueError("step")
    length = max(1, round(len(audio) / step)) if length is None else length
    if step == 1 and length == len(audio):
        return audio.copy()
    narrow = max(1.0, step)  # reading faster needs a lower limit, or high tones fold back down
    reach = math.ceil(_TAPS * narrow)
    padded = np.vstack([np.zeros((reach, 2)), audio, np.zeros((reach + 1, 2))])
    result = np.empty((length, 2))
    offsets = np.arange(-reach + 1, reach + 1)
    ratio = Fraction(step).limit_denominator(640)
    if abs(ratio - Fraction(step)) * length < Fraction(1, 10**6):  # such as 44.1 to 48 kHz: the same few places come back
        views = np.lib.stride_tricks.sliding_window_view(padded, len(offsets), axis=0)
        for first in range(min(ratio.denominator, length)):
            whole, part = divmod(first * ratio.numerator, ratio.denominator)
            count = len(range(first, length, ratio.denominator))
            places = np.minimum(np.arange(count) * ratio.numerator + whole + 1, len(views) - 1)
            result[first::ratio.denominator] = views[places] @ _weights(offsets - part / ratio.denominator, narrow)
        return result
    chunk = max(1, 4_000_000 // len(offsets))
    for at in range(0, length, chunk):
        place = np.arange(at, min(length, at + chunk)) * step
        whole = np.floor(place).astype(np.int64)
        weights = _weights(offsets[None, :] - (place - whole)[:, None], narrow)
        index = np.clip(whole[:, None] + offsets[None, :] + reach, 0, len(padded) - 1)
        result[at:at + chunk] = np.einsum("ij,ijk->ik", weights, padded[index])
    return result


def stretch(audio: np.ndarray, factor: float) -> np.ndarray:
    """Make a sound longer or shorter at the same pitch, by overlapping short pieces where they match best."""
    target = max(1, round(len(audio) * factor))
    window, hop, search = 1920, 960, 480
    if factor == 1 or len(audio) < 2 * window:  # too short to cut up: only the length can be set
        return np.vstack([audio, np.zeros((max(0, target - len(audio)), 2))])[:target]
    curve = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(window) / window)
    mono = np.pad(audio.sum(1), (0, 2 * window + search))
    source = np.vstack([audio, np.zeros((2 * window + search, 2))])
    result, weight = np.zeros((target + 2 * window, 2)), np.zeros(target + 2 * window)
    result[:hop], weight[:hop] = audio[:hop], 1.0  # the attack is kept as it is
    begin = 0
    for at in range(0, target, hop):
        if at:
            ideal, wanted = round(at / factor), mono[begin + hop:begin + hop + window]
            first = min(max(0, ideal - search), len(mono) - window - 2 * search)
            place = mono[first:first + window + 2 * search]
            likeness = np.correlate(place, wanted, "valid")
            power = np.concatenate([[0.0], np.cumsum(place**2)])
            begin = first + int(np.argmax(likeness / np.sqrt(power[window:] - power[:-window] + 1e-9)))
        piece = source[begin:begin + window]
        shape = curve.copy()
        if not at:
            shape[:hop] = 0
        result[at:at + window] += piece * shape[:len(piece), None]
        weight[at:at + window] += shape
    return (result / np.maximum(weight, 1e-3)[:, None])[:target]


def pitch(audio: np.ndarray, semitones: float) -> np.ndarray:
    """Higher or lower at the same length. A change of speed sounds more natural when the length may change too."""
    if not semitones:
        return audio.copy()
    ratio = 2 ** (semitones / 12)
    return resample(stretch(audio, ratio), ratio, len(audio))


def _response(kind: str, cutoff: float, freq: np.ndarray) -> np.ndarray:
    """A filter that falls 24 dB per octave."""
    s = 1j * freq / cutoff
    result = np.ones(len(freq), complex)
    for damping in (0.7654, 1.8478):
        result *= (s * s if kind == "high" else 1) / (s * s + damping * s + 1)
    return result


def filtered(audio: np.ndarray, kind: str, begin: float, end: float | None = None, over: float | None = None) -> np.ndarray:
    """A low or high pass that may sweep from one frequency to another, over some seconds or the whole sound."""
    end = begin if end is None else end
    size = fast(len(audio) + RATE // 2)
    spectrum, freq = np.fft.rfft(audio, size, axis=0), np.fft.rfftfreq(size, 1 / RATE)

    def at(cutoff: float) -> np.ndarray:
        return np.fft.irfft(spectrum * _response(kind, cutoff, freq)[:, None], size, axis=0)[:len(audio)]
    if begin == end:
        return at(begin)
    count = max(2, math.ceil(abs(math.log2(end / begin)) * 4) + 1)  # a quarter of an octave apart, blended in between
    time = np.arange(len(audio)) / max(1, round((over or len(audio) / RATE) * RATE))
    place = np.minimum(time, 1) * (count - 1)
    result = np.zeros_like(audio)
    for i in range(count):
        share = np.maximum(0, 1 - np.abs(place - i))
        if share.any():
            result += at(begin * (end / begin) ** (i / (count - 1))) * share[:, None]
    return result


def drive(audio: np.ndarray, amount: float) -> np.ndarray:
    """Push the sound into soft saturation. Its peak stays where it was, so it gets thicker and not just louder."""
    peak = float(np.abs(audio).max(initial=0))
    if not amount or not peak:
        return audio.copy()
    push = 10 ** (amount * 24 / 20)
    size = fast(len(audio) + 512)  # four times as many samples, so that new overtones do not fold back
    fine = np.fft.irfft(np.fft.rfft(audio / peak, size, axis=0), 4 * size, axis=0) * 4
    bent = np.tanh(fine * push) / math.tanh(push)
    spectrum = np.fft.rfft(bent, axis=0)[:size // 2 + 1]
    spectrum[-1] = 0
    result = np.fft.irfft(spectrum, size, axis=0)[:len(audio)] / 4
    return result * peak / max(1e-9, float(np.abs(result).max()))


def envelope(length: int, points: list[list[float]]) -> np.ndarray:
    """Level over time from points of seconds and dB."""
    seconds, levels = zip(*points)
    return 10 ** (np.interp(np.arange(length) / RATE, seconds, levels) / 20)


def fade(audio: np.ndarray, into: float = 0.0, out: float = 0.0) -> np.ndarray:
    """Smooth ends. The first and the last sample are silent when a fade is asked for."""
    result = audio.copy()
    for seconds, part in ((into, slice(None)), (out, slice(None, None, -1))):
        size = min(len(audio), round(seconds * RATE))
        if size:
            result[part][:size] *= (0.5 - 0.5 * np.cos(np.pi * np.arange(size) / size))[:, None]
    return result


def pan(audio: np.ndarray, begin: float, end: float | None = None) -> np.ndarray:
    """-1 is left and 1 is right. A sound may move while it plays."""
    place = np.linspace(begin, begin if end is None else end, len(audio))
    angle = (place + 1) * np.pi / 4
    if not place.any():
        return audio.copy()
    wide = np.maximum(0, 1 - np.abs(place))[:, None]  # toward one side, both channels move there
    middle = audio.mean(1, keepdims=True)
    return (audio * wide + middle * (1 - wide)) * np.stack([np.cos(angle), np.sin(angle)], 1) * math.sqrt(2)


def tilt(audio: np.ndarray, low: float, high: float) -> np.ndarray:
    """Raise or lower the lows (below 200 Hz) and the highs (above 3 kHz), gently and without looking ahead."""
    if not low and not high or not len(audio):
        return audio.copy()
    size = fast(len(audio) + RATE // 10)
    s = 1j * np.fft.rfftfreq(size, 1 / RATE)
    a, b = 10 ** (low / 40), 10 ** (high / 40)
    curve = (s / 200 + a) / (s / 200 + 1 / a) * (s / 3000 * b + 1) / (s / 3000 / b + 1)
    return np.fft.irfft(np.fft.rfft(audio, size, axis=0) * curve[:, None], size, axis=0)[:len(audio)]


@lru_cache(maxsize=32)
def _echoes(seconds: float, before: float, seed: int) -> np.ndarray:
    """A room: first echoes, then a tail that darkens as it fades. Its lows and highs are cut, so that it adds no mud."""
    rs, n = np.random.RandomState(seed), round(seconds * RATE)
    t = np.arange(n) / RATE
    noise = rs.normal(0, 1, (n, 2))
    result = np.zeros((n, 2))
    for low, high, share in ((250, 900, 1.0), (900, 2500, 0.8), (2500, 6500, 0.5)):
        band = filtered(filtered(noise, "high", low), "low", high)
        result += band * np.exp(-6.9 * t / (seconds * share))[:, None]
    result *= np.minimum(1, t / 0.02)[:, None]
    first = np.zeros((n, 2))
    for _ in range(10):
        at = int(rs.uniform(0, 0.05) * RATE)
        if at < n:
            first[at] += rs.uniform(-1, 1, 2) * np.exp(-at / RATE / 0.03)
    first = filtered(filtered(first, "high", 250), "low", 6000)
    whole = result / np.sqrt((result**2).sum() / 2) + 0.7 * first / max(1e-9, np.sqrt((first**2).sum() / 2))
    return np.vstack([np.zeros((round(before * RATE), 2)), whole])


def room(audio: np.ndarray, seconds: float, level: float, before: float = 0.015, seed: int = 1) -> np.ndarray:
    """The place a sound happens in, added behind it. The result is longer by the length of the room."""
    echoes = _echoes(seconds, before, seed)
    length = len(audio) + len(echoes)
    size = fast(length)
    wet = np.fft.irfft(np.fft.rfft(audio, size, axis=0) * np.fft.rfft(echoes, size, axis=0), size, axis=0)[:length]
    wet *= 10 ** (level / 20)
    wet[:len(audio)] += audio
    return wet


# What about a kilometer of air takes from each frequency, in dB, on a mild day.
_AIR = ((125, 250, 500, 1000, 2000, 4000, 8000, 16000), (0.4, 1.3, 2.7, 4.7, 9.9, 29, 105, 300))


def smear_seconds(meters: float) -> float:
    """How long the lows of one short blast go on arriving."""
    return 1.8 * (1 - math.exp(-meters / 900))


def away(audio: np.ndarray, meters: float, seed: int = 1) -> np.ndarray:
    """A loud sound from far off. A crack leaves, and a roll arrives.

    All of it travels at one speed, but not on one path: some comes straight, and the rest by way of the ground, hills and layers of
    air, each a little later. The air eats the highs, and more on every detour. So what is left of the highs comes first and is over at
    once, and the lows swell in behind them and go on.
    """
    rs, spread = np.random.RandomState(seed), smear_seconds(meters)
    n = round((spread + 0.05) * RATE)
    t = np.arange(n) / RATE
    straight = 0.75 * math.exp(-meters / 700)  # the share that comes on one path
    path = np.zeros((n, 2))
    for lowest, highest, share in ((20, 160, 1.0), (160, 500, 0.6), (500, 1800, 0.3), (1800, 12000, 0.08)):
        last = max(0.004, spread * share)
        band = filtered(filtered(rs.normal(0, 1, (n, 2)), "high", lowest), "low", highest)
        band *= (np.minimum(1, t / (last * 0.18)) * np.exp(-5 * t / last))[:, None]
        path += band * math.sqrt((highest - lowest) / 24000 / ((band**2).sum() / 2))  # as much of its band as a single click has
    path *= math.sqrt(1 - straight)
    path[0] += math.sqrt(straight)
    length = len(audio) + n
    size = fast(length)
    freq = np.maximum(np.fft.rfftfreq(size, 1 / RATE), 20)
    air = 10 ** (-np.interp(np.log2(freq), np.log2(_AIR[0]), _AIR[1]) * meters / 1000 / 20)
    return np.fft.irfft(np.fft.rfft(audio, size, axis=0) * np.fft.rfft(path, size, axis=0) * air[:, None], size, axis=0)[:length]


def around(audio: np.ndarray, length: int, blend: float = 0.5) -> np.ndarray:
    """Fill a circle of so many samples with a steady sound, so that the end runs into the beginning."""
    fold = max(1, min(round(blend * RATE), len(audio) // 3, length // 3))
    count = max(1, math.ceil(length / (len(audio) - fold)))
    edges = np.round(np.arange(count + 1) * length / count).astype(int)
    result = np.zeros((length, 2))
    rise = np.sin(np.pi / 2 * (np.arange(fold) + 0.5) / fold)[:, None]
    fall = rise[::-1]
    size = [b - a for a, b in zip(edges, edges[1:])]
    pieces = [audio[:s + fold] if i % 2 == 0 else audio[len(audio) - s - fold:] for i, s in enumerate(size)]
    for i, (at, piece) in enumerate(zip(edges, pieces)):
        old = pieces[i - 1][size[i - 1]:]
        new = piece[:fold]
        alike = float((old * new).sum() / math.sqrt((old**2).sum() * (new**2).sum() + 1e-20))
        even = np.sqrt(1 + 2 * rise * fall * max(-0.7, alike))  # keeps the level when both sides are alike
        result[at:at + fold] = (old * fall + new * rise) / even
        result[at + fold:at + size[i]] = piece[fold:size[i]]
    return result

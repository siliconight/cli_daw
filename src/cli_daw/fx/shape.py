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
    size = 1 << (len(audio) + RATE // 2).bit_length()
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
    fine = resample(audio / peak, 0.25)  # four times as many samples, so that new overtones do not fold back
    bent = np.tanh(fine * push) / math.tanh(push)
    result = resample(bent, 4, len(audio))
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

"""Loudness and simple tone measurements."""

from __future__ import annotations

from pathlib import Path

import numpy as np

SILENCE = -120.0
BANDS = ((20, 120), (120, 400), (400, 2000), (2000, 6000), (6000, 16000))


def db(power: float) -> float:
    return max(SILENCE, float(10 * np.log10(power + 1e-15)))


def read_float(path: Path) -> np.ndarray:
    """A stereo float32 WAV written by our own engine."""
    return np.fromfile(path, "<f4", offset=58).reshape(-1, 2).astype(np.float64)


def _weighting(freq: np.ndarray) -> np.ndarray:
    """The K-weighting curve of ITU-R BS.1770, as power."""
    w = 2j * np.pi * np.maximum(freq, 1)
    w0, q, high = 2 * np.pi * 1681.97, 0.7072, 10 ** (3.99984 / 20)
    middle = high**0.49967
    shelf = (high * w * w + middle * w0 / q * w + w0 * w0) / (w * w + w0 / q * w + w0 * w0)
    w1 = 2 * np.pi * 38.135
    return np.abs(shelf * w * w / (w * w + w1 / 0.5003 * w + w1 * w1)) ** 2


def loudness(audio: np.ndarray, rate: int = 48000) -> float:
    """Integrated loudness in LUFS, with the standard's gating. Silence gives -120."""
    block = int(0.4 * rate)
    if len(audio) < block:
        audio = np.vstack([audio, np.zeros((block - len(audio), 2))])
    size = 1 << len(audio).bit_length()  # lengths with large prime factors take minutes
    spectrum = np.fft.rfft(audio, size, axis=0)
    weighted = np.fft.irfft(spectrum * np.sqrt(_weighting(np.fft.rfftfreq(size, 1 / rate)))[:, None],
                            size, axis=0)[:len(audio)]
    total = np.vstack([[0.0, 0.0], np.cumsum(weighted**2, 0)])
    starts = np.arange(0, len(audio) - block + 1, block // 4)
    power = ((total[starts + block] - total[starts]) / block).sum(1)
    levels = -0.691 + 10 * np.log10(power + 1e-15)
    heard = power[levels > -70]
    if not len(heard):
        return SILENCE
    gate = -0.691 + 10 * np.log10(heard.mean()) - 10
    return float(-0.691 + 10 * np.log10(heard[-0.691 + 10 * np.log10(heard) > gate].mean()))


def bands(audio: np.ndarray, rate: int = 48000) -> list[float]:
    """How the energy is spread over five bands, in dB relative to the whole."""
    size = 1 << len(audio).bit_length()
    power = (np.abs(np.fft.rfft(audio * np.hanning(len(audio))[:, None], size, axis=0)) ** 2).sum(1)
    freq = np.fft.rfftfreq(size, 1 / rate)
    whole = power.sum() + 1e-15
    return [round(max(-60.0, db(power[(freq >= a) & (freq < b)].sum() / whole)), 1) for a, b in BANDS]


def presence(audio: np.ndarray, low: float, high: float, rate: int = 48000) -> float:
    """Average level between two frequencies, in dB."""
    size = 1 << len(audio).bit_length()
    power = (np.abs(np.fft.rfft(audio, size, axis=0)) ** 2).sum(1)
    freq = np.fft.rfftfreq(size, 1 / rate)
    return db(power[(freq >= low) & (freq < high)].sum() / max(1, len(audio)) / size)


def margin(tune: np.ndarray, rest: np.ndarray, rate: int = 48000) -> float:
    """How far a melody stands above everything else, in dB: only while it sounds, and in the range that carries it."""
    size = rate // 5
    count = len(tune) // size
    loud = (tune[:count * size].reshape(count, -1) ** 2).mean(1)
    on = np.repeat(loud > loud.max() / 60, size)
    return round(presence(tune[:count * size][on], 250, 4000, rate) - presence(rest[:count * size][on], 250, 4000, rate), 1)


def width(audio: np.ndarray) -> float:
    """Energy of the sides relative to the middle, in dB."""
    mid, side = audio.sum(1) / 2, (audio[:, 0] - audio[:, 1]) / 2
    return round(max(-60.0, db((side**2).sum() / ((mid**2).sum() + 1e-15))), 1)

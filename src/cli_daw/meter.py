"""Loudness and simple tone measurements."""

from __future__ import annotations

from functools import lru_cache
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


@lru_cache(maxsize=8)
def _curve(size: int, rate: int) -> np.ndarray:
    """The same curve for the lengths of the last few sounds, as level."""
    return np.sqrt(_weighting(np.fft.rfftfreq(size, 1 / rate)))


def _blocks(audio: np.ndarray, rate: int, seconds: float = 0.4) -> np.ndarray:
    """Weighted power of each stretch, every 100 ms."""
    block = int(seconds * rate)
    if len(audio) < block:
        audio = np.vstack([audio, np.zeros((block - len(audio), 2))])
    size = 1 << len(audio).bit_length()  # lengths with large prime factors take minutes
    spectrum = np.fft.rfft(audio, size, axis=0)
    weighted = np.fft.irfft(spectrum * _curve(size, rate)[:, None], size, axis=0)[:len(audio)]
    total = np.vstack([[0.0, 0.0], np.cumsum(weighted**2, 0)])
    starts = np.arange(0, len(audio) - block + 1, rate // 10)
    return ((total[starts + block] - total[starts]) / block).sum(1)


def momentary(audio: np.ndarray, rate: int = 48000) -> float:
    """The loudest 400 ms in LUFS. For single hits, where an average over the whole sound says little."""
    return max(SILENCE, float(-0.691 + 10 * np.log10(_blocks(audio, rate).max() + 1e-15)))


def loudness(audio: np.ndarray, rate: int = 48000) -> float:
    """Integrated loudness in LUFS, with the standard's gating. Silence gives -120."""
    power = _blocks(audio, rate)
    levels = -0.691 + 10 * np.log10(power + 1e-15)
    heard = power[levels > -70]
    if not len(heard):
        return SILENCE
    gate = -0.691 + 10 * np.log10(heard.mean()) - 10
    return float(-0.691 + 10 * np.log10(heard[-0.691 + 10 * np.log10(heard) > gate].mean()))


def average(audio: np.ndarray, rate: int = 48000) -> float:
    """Loudness over everything, quiet passages included. Only this one compares two versions fairly: with the gate, a quiet verse that
    gets a little louder starts to count, and the louder version seems to be the softer one."""
    return max(SILENCE, float(-0.691 + 10 * np.log10(_blocks(audio, rate).mean() + 1e-15)))


def short_term(audio: np.ndarray, rate: int = 48000) -> np.ndarray:
    """Loudness of each 3 seconds in LUFS, every 100 ms."""
    return np.maximum(SILENCE, -0.691 + 10 * np.log10(_blocks(audio, rate, 3.0) + 1e-15))


def loudness_range(audio: np.ndarray, rate: int = 48000) -> float:
    """How far the quiet and the loud passages lie apart, in LU, by EBU Tech 3342."""
    power = _blocks(audio, rate, 3.0)
    power = power[-0.691 + 10 * np.log10(power + 1e-15) >= -70]
    if not len(power):
        return 0.0
    levels = -0.691 + 10 * np.log10(power)
    levels = levels[levels >= -0.691 + 10 * np.log10(power.mean()) - 20]
    low, high = np.percentile(levels, [10, 95])
    return float(high - low)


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


CARRIES = ((200, 0.7), (400, 1.0), (1600, 1.1), (3200, 1.3), (6400, 1.0), (12000, 0.0))  # from where to where ears pick a part out


def apart(parts: dict[str, np.ndarray], rate: int = 48000) -> dict[str, dict[str, float]]:
    """How each part sits among the others, half a second at a time, while at least two others can be heard.

    `usual` is its middle distance to the sum of all others in dB, `most` what one half second in four goes beyond, and
    `share` how much of the time it sounds in company.
    """
    size = rate // 2
    count = min((len(x) for x in parts.values()), default=0) // size
    if not count:
        return {}
    freq, weight = np.fft.rfftfreq(size, 1 / rate), np.zeros(size // 2 + 1)
    for (low, w), (high, _) in zip(CARRIES, CARRIES[1:]):
        weight[(freq >= low) & (freq < high)] = w
    window = np.hanning(size)[None, :, None]
    power = {p: ((np.abs(np.fft.rfft(x[:count * size].reshape(count, size, 2) * window, axis=1)) ** 2).sum(2) * weight).sum(1) for p, x in parts.items()}
    whole = np.sum(list(power.values()), axis=0) + 1e-9
    heard = {p: (v > whole * 0.004) & (whole > whole.max() * 1e-4) for p, v in power.items()}
    company = np.sum(list(heard.values()), axis=0)
    result = {}
    for p, v in power.items():
        on = heard[p] & (company >= 3)
        if on.sum() >= 4:
            distance = 10 * np.log10(v[on] / (whole - v + 1e-9)[on])
            result[p] = {"usual": round(float(np.median(distance)), 1), "most": round(float(np.percentile(distance, 75)), 1), "share": round(float(on.mean()), 2)}
    return result


def width(audio: np.ndarray) -> float:
    """Energy of the sides relative to the middle, in dB."""
    mid, side = audio.sum(1) / 2, (audio[:, 0] - audio[:, 1]) / 2
    return round(max(-60.0, db((side**2).sum() / ((mid**2).sum() + 1e-15))), 1)


def true_peak(audio: np.ndarray) -> float:
    """The highest point between the samples as well, in dBTP, at four times the sample rate."""
    most, size, edge = 0.0, 1 << 16, 256
    for at in range(0, len(audio), size):
        part = np.zeros((size + 2 * edge, 2))
        begin, end = max(0, at - edge), min(len(audio), at + size + edge)
        part[begin - at + edge:end - at + edge] = audio[begin:end]
        fine = np.fft.irfft(np.fft.rfft(part, axis=0), 4 * len(part), axis=0) * 4
        most = max(most, float(np.abs(fine[4 * edge:-4 * edge]).max()))
    return round(db(most**2), 2)


# ISO 226:2003, equal loudness: frequency, exponent, linear gain and threshold of hearing.
_EARS = np.array([
    (20, .532, -31.6, 78.5), (25, .506, -27.2, 68.7), (31.5, .480, -23.0, 59.5), (40, .455, -19.1, 51.1), (50, .432, -15.9, 44.0),
    (63, .409, -13.0, 37.5), (80, .387, -10.3, 31.5), (100, .367, -8.1, 26.5), (125, .349, -6.2, 22.1), (160, .330, -4.5, 17.9),
    (200, .315, -3.1, 14.4), (250, .301, -2.0, 11.4), (315, .288, -1.1, 8.6), (400, .276, -0.4, 6.2), (500, .267, 0.0, 4.4),
    (630, .259, 0.3, 3.0), (800, .253, 0.5, 2.2), (1000, .250, 0.0, 2.4), (1250, .246, -2.7, 3.5), (1600, .244, -4.1, 1.7),
    (2000, .243, -1.0, -1.3), (2500, .243, 1.7, -4.2), (3150, .243, 2.5, -6.0), (4000, .242, 1.2, -5.4), (5000, .242, -2.1, -1.5),
    (6300, .245, -7.1, 6.0), (8000, .254, -11.2, 12.6), (10000, .271, -10.7, 13.9), (12500, .301, -3.1, 12.3)]).T


def ears(freq: np.ndarray, phon: float) -> np.ndarray:
    """How much less than 1 kHz each frequency is heard at this listening level, in dB."""
    f, exponent, gain, threshold = _EARS
    felt = 4.47e-3 * (10 ** (0.025 * phon) - 1.15) + (0.4 * 10 ** ((threshold + gain) / 10 - 9)) ** exponent
    level = 10 / exponent * np.log10(felt) - gain + 94
    return phon - np.interp(np.log(np.maximum(freq, 1)), np.log(f), level)


WHISPER, NORMAL, LOUD = 45, 75, 90  # phon: turned right down, a normal working level, turned right up


def translation(audio: np.ndarray, rate: int = 48000) -> dict[str, float]:
    """What the ear gets when the same master is played quietly and loudly. The curves only judge; they are never an EQ.

    `whisper_loss`: how many dB more than the melody range (250 Hz to 4 kHz) the whole mix fades when turned down.
    `loud_sub` and `loud_edge`: how far the lowest octaves and the 2 to 8 kHz range stand from the melody range at high level, in dB.
    """
    size = 1 << len(audio).bit_length()
    freq = np.fft.rfftfreq(size, 1 / rate)
    power = (np.abs(np.fft.rfft(audio, size, axis=0)) ** 2).sum(1)

    def heard(phon: float, low: float, high: float) -> float:
        on = (freq >= low) & (freq < high)
        return db((power[on] * 10 ** (ears(freq[on], phon) / 10)).sum())
    middle = {p: heard(p, 250, 4000) for p in (WHISPER, NORMAL, LOUD)}
    return {"whisper_loss": round(heard(NORMAL, 20, 16000) - middle[NORMAL] - heard(WHISPER, 20, 16000) + middle[WHISPER], 1),
            "loud_sub": round(heard(LOUD, 20, 90) - middle[LOUD], 1),
            "loud_edge": round(heard(LOUD, 2000, 8000) - heard(LOUD, 250, 2000), 1)}

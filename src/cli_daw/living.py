"""Does an instrument behave like a thing, or like a table that is read out?

Each number answers one question that a listener would ask. They catch the faults of a "computery" sound. They cannot tell
whether a sound is beautiful: that stays with people. The rules behind them are in docs/sound-rules.md.
"""

from __future__ import annotations

import numpy as np

RATE = 48000
EDGES = 60 * 2 ** (np.arange(0, 25) / 3)  # thirds of an octave from 60 Hz to 15 kHz

# What the probe plays: (seconds, length, force). Two equal notes, a soft one, a hard one, and a long one.
PROBE = [(0.0, 0.8, .7), (3.0, 0.8, .7), (6.0, 0.8, .3), (9.0, 0.8, .98), (12.0, 5.0, .7)]
LENGTH = 18.0


def _bands(x: np.ndarray) -> np.ndarray:
    """dB in each band, from 0 for the loudest and no lower than -50, where nobody hears it beside the rest."""
    x = np.atleast_2d(x.T).T
    power = (np.abs(np.fft.rfft(x * np.hanning(len(x))[:, None], axis=0)) ** 2).sum(1)
    hz = np.fft.rfftfreq(len(x), 1 / RATE)
    found = np.array([power[(hz >= a) & (hz < b)].sum() for a, b in zip(EDGES, EDGES[1:], strict=False)])
    return np.maximum(10 * np.log10(found / max(found.max(), 1e-20) + 1e-12), -50)


def _tilt(x: np.ndarray) -> float:
    """The center of what is heard, in octaves above 60 Hz."""
    weight = 10 ** (_bands(x) / 20)
    return float((weight * np.arange(len(weight)) / 3).sum() / weight.sum())


def measure(audio: np.ndarray) -> dict[str, float]:
    """Numbers for a recording of the probe, as 48 kHz stereo."""
    def cut(at: float, seconds: float) -> np.ndarray:
        return audio[round(at * RATE):round((at + seconds) * RATE)]

    first, second = cut(0.0, 0.6).mean(1), cut(3.0, 0.6).mean(1)
    # The best match at any small shift, so that a copy that only comes later still counts as a copy
    size = 2 * len(first)
    match = np.fft.irfft(np.fft.rfft(first, size) * np.conj(np.fft.rfft(second, size)), size)
    alike = float(np.abs(np.r_[match[:480], match[-480:]]).max() / max(np.sqrt((first ** 2).sum() * (second ** 2).sum()), 1e-12))
    # The long note after its start, in pieces of a quarter of a second. One that has died away by itself did move.
    pieces = np.array([_bands(cut(13 + i * 0.25, 0.25)) for i in range(15)])
    heard = pieces.mean(0) > -35
    long = cut(12.0, 4.0)
    both = np.sqrt((long[:, 0] ** 2).sum() * (long[:, 1] ** 2).sum())
    return {"alike": round(alike, 3), "moves": round(float(pieces.std(0)[heard].mean()), 2) if np.abs(cut(16, 0.7)).max() > 1e-4 else 9.0,
            "force": round(_tilt(cut(9.0, 0.5)) - _tilt(cut(6.0, 0.5)), 2),
            "sides": round(float((long[:, 0] * long[:, 1]).sum() / max(both, 1e-12)), 3)}


# (the number, the smallest and largest that are fine, what is wrong outside of that)
LIMITS: dict[str, tuple[float, float, str]] = {
    "alike": (0, 0.97, "every note is a copy of the last"),
    "moves": (0.45, 9, "a held note stands still"),
    "force": (0.12, 9, "playing harder is only louder"),
    "sides": (-0.2, 0.985, "the sound has no width"),
}


def faults(found: dict[str, float], role: str) -> list[str]:
    """What gives this sound away as a machine. The low end of a bass has to be steady and stay in the middle, so it may be narrow."""
    return [says for name, (low, high, says) in LIMITS.items()
            if not low <= found[name] <= (0.99 if (name, role) == ("alike", "bass") else high) and not (name == "sides" and role == "bass")]

"""Calibrated measurements of finished audio: what is in it, at which moment, and in which units.

Audio goes in piece by piece, so a long song needs little memory, and the pieces may have any size. Nothing here changes the audio. A
measurement that a signal cannot support is None, with a status that says why, and never a number that looks real.

Units. A sample of 1.0 is full scale. `dbfs` compares an amplitude with 1.0, so a full sine wave has an RMS of -3.01 dBFS. A power density is in
FS² per Hz, and the power of a band is its integral, so all bands together give the mean square of the signal.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any

import numpy as np

BANDS = ((20, 60), (60, 150), (150, 400), (400, 1000), (1000, 2500), (2500, 6000), (6000, 20000))
NAMES = ("sub", "bass", "low_mid", "mid", "high_mid", "presence", "air")
BRANCHES = {"fast": (512, 128), "general": (2048, 512), "detailed": (8192, 1024)}  # samples in a window and from one to the next, at up to 48 kHz
VALID, WEAK, NOT = "valid", "insufficient_signal", "not_applicable"
QUIET = 10 ** (-60 / 20)  # what counts as silence
LEAST = 0.05  # seconds that silence lasts
FLOOR = 1e-12  # power below which nothing is said about shape or stereo: -120 dB
AT_ONCE = 256  # windows
RATES = (44100, 48000, 88200, 96000)


def dbfs(amplitude: float) -> float | None:
    """An amplitude in dB below full scale. Silence has none."""
    return float(20 * np.log10(amplitude)) if amplitude > 0 else None


def power_db(power: float) -> float | None:
    return float(10 * np.log10(power)) if power > 0 else None


def sizes(branch: str, rate: int) -> tuple[int, int]:
    """Window and step in samples. At double rates both double, so that they last as long."""
    window, step = BRANCHES[branch]
    return (window * 2, step * 2) if rate > 48000 else (window, step)


def shares(window: int, rate: int, bands: Iterable[tuple[float, float]] = BANDS) -> np.ndarray:
    """How much of each frequency step belongs to each band. A step on the edge is divided between both sides."""
    wide = rate / window
    middle = np.arange(window // 2 + 1) * wide
    low, high = np.maximum(middle - wide / 2, 0), np.minimum(middle + wide / 2, rate / 2)
    return np.array([np.clip(np.minimum(high, b) - np.maximum(low, a), 0, None) / (high - low) for a, b in bands])


class Waveform:
    """Peaks, level, offset, overload and silence of every channel."""

    def __init__(self, rate: int, channels: int):
        self.rate, self.at = rate, 0
        self.sum, self.square, self.peak, self.peak_at = (np.zeros(channels) for _ in range(4))
        self.over, self.invalid = np.zeros(channels, int), np.zeros(channels, int)
        self.over_at: int | None = None
        self.silent: list[tuple[int, int]] = []
        self.quiet_from: int | None = 0
        self.first_heard: int | None = None
        self.last_heard: int | None = None
        self.zero = True

    def feed(self, x: np.ndarray) -> np.ndarray:
        """Takes the next piece. Gives it back with invalid samples set to 0, so that they spoil nothing that follows."""
        if not len(x):
            return x
        good = np.isfinite(x)
        self.invalid += (~good).sum(0)
        x = np.where(good, x, 0.0)
        size = np.abs(x)
        top = size.max(0)
        where = size.argmax(0) + self.at
        self.peak_at = np.where(top > self.peak, where, self.peak_at)
        self.peak = np.maximum(self.peak, top)
        self.sum += x.sum(0)
        self.square += (x * x).sum(0)
        over = size > 1.0
        self.over += over.sum(0)
        if self.over_at is None and over.any():
            self.over_at = self.at + int(over.any(1).argmax())
        loud = size.max(1) > QUIET
        self.zero = self.zero and not top.any()
        edges = np.flatnonzero(np.diff(np.concatenate([[self.quiet_from is None], loud]).astype(np.int8)))
        for e in edges:
            if loud[e]:  # the sound begins again
                self._rest(self.quiet_from or 0, self.at + e)
                self.quiet_from = None
            else:
                self.quiet_from = self.at + int(e)
        if loud.any():
            places = np.flatnonzero(loud)
            self.first_heard = self.at + int(places[0]) if self.first_heard is None else self.first_heard
            self.last_heard = self.at + int(places[-1])
        self.at += len(x)
        return x

    def _rest(self, begin: int, end: int) -> None:
        if end - begin >= LEAST * self.rate:
            self.silent.append((int(begin), int(end)))

    def finish(self) -> dict[str, Any]:
        if self.quiet_from is not None:
            self._rest(self.quiet_from, self.at)
            self.quiet_from = None
        n = max(1, self.at)
        rms = np.sqrt(self.square / n)
        channels = []
        for c in range(len(rms)):
            peak, level = dbfs(self.peak[c]), dbfs(rms[c])
            channels.append({"status": VALID if self.peak[c] > 0 else WEAK, "peak_dbfs": peak, "peak_at": int(self.peak_at[c]) if peak is not None else None, "rms_dbfs": level,
                             "crest_db": peak - level if peak is not None and level is not None else None, "dc": float(self.sum[c] / n),
                             "over_full_scale": int(self.over[c]), "invalid_samples": int(self.invalid[c])})
        return {"samples": self.at, "seconds": self.at / self.rate, "channels": channels, "first_overload_at": self.over_at, "digital_silence": self.zero,
                "heard_from": self.first_heard, "heard_to": None if self.last_heard is None else self.last_heard + 1, "silences": self.silent}


@dataclass
class Frames:
    """One resolution of a signal. Every row is one window. It begins at `start` samples, and what it says holds for its whole length."""
    rate: int
    window: int
    step: int
    start: np.ndarray
    valid: np.ndarray  # how many samples of each window are really there
    power: np.ndarray  # windows x channels x bands, FS²
    cross: np.ndarray  # windows x bands: what left and right have in common, FS²
    total: np.ndarray  # windows x channels, FS²
    centroid: np.ndarray  # Hz, weighted by power, or NaN when there is too little of it
    flux: np.ndarray  # 0 to 1: how much of the shape is new since the window before. A change in level alone gives 0
    density: np.ndarray  # channels x frequencies: the average power density of whole windows, FS² per Hz
    full: np.ndarray = field(init=False)

    def __post_init__(self) -> None:
        self.full = self.valid == self.window

    @property
    def middle(self) -> np.ndarray:
        """The time in the middle of each window, in seconds."""
        return (self.start + self.window / 2) / self.rate

    @property
    def frequencies(self) -> np.ndarray:
        return np.arange(self.window // 2 + 1) * self.rate / self.window


class Spectra:
    """Windows of one length over the signal. The first begins at sample 0, and they always lie in the same places."""

    def __init__(self, rate: int, channels: int, window: int, step: int):
        self.rate, self.window, self.step = rate, window, step
        self.shape = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(window) / window)  # a periodic Hann window
        self.wide = rate / window
        self.scale = np.full(window // 2 + 1, 2.0) / (rate * (self.shape**2).sum())
        self.scale[0] /= 2
        self.scale[-1] /= 2
        self.shares = shares(window, rate)
        self.freq = np.arange(window // 2 + 1) * self.wide
        self.rest = np.zeros((0, channels))
        self.next = 0
        self.rows: list[tuple[np.ndarray, ...]] = []
        self.density, self.count = np.zeros((channels, window // 2 + 1)), 0
        self.before: np.ndarray | None = None
        self.watch: Callable[[np.ndarray, np.ndarray], None] | None = None  # sees where each window begins, and its power density

    def feed(self, x: np.ndarray) -> None:
        self.rest = np.vstack([self.rest, x])
        many = (len(self.rest) - self.window) // self.step + 1
        done = 0
        while done < many:
            part = min(AT_ONCE, many - done)
            at = (done + np.arange(part))[:, None] * self.step + np.arange(self.window)
            self._take(self.rest[at], np.full(part, self.window))
            done += part
        if many > 0:
            self.rest = self.rest[many * self.step:]

    def _take(self, frames: np.ndarray, valid: np.ndarray) -> None:
        spectrum = np.fft.rfft(frames * self.shape[None, :, None], axis=1)
        density = np.abs(spectrum) ** 2 * self.scale[None, :, None]
        power = np.einsum("fkc,bk->fcb", density, self.shares) * self.wide
        cross = np.einsum("fk,bk->fb", (spectrum[:, :, 0] * spectrum[:, :, -1].conj()).real * self.scale, self.shares) * self.wide
        both = density.mean(2)
        whole = both.sum(1)
        heard = whole * self.wide > FLOOR
        centroid = np.where(heard, (both @ self.freq) / np.maximum(whole, 1e-300), np.nan)
        form = both / np.maximum(whole, 1e-300)[:, None]
        earlier = np.vstack([form[:1] if self.before is None else self.before, form[:-1]])
        flux = np.where(heard, np.maximum(form - earlier, 0).sum(1), 0.0)
        self.before = form[-1:]
        full = valid == self.window
        self.density += density[full].sum(0).T
        self.count += int(full.sum())
        self.rows.append((self.next + np.arange(len(frames)) * self.step, valid, power, cross, density.sum(1) * self.wide, centroid, flux))
        if self.watch:
            self.watch(self.rows[-1][0][full], density[full])
        self.next += len(frames) * self.step

    def finish(self) -> Frames:
        """The last windows reach past the end. They are kept, marked by how much of them is real."""
        while len(self.rest) > (0 if not self.rows else self.window - self.step):
            real = min(len(self.rest), self.window)
            frame = np.zeros((1, self.window, self.rest.shape[1]))
            frame[0, :real] = self.rest[:real]
            self._take(frame, np.array([real]))
            self.rest = self.rest[self.step:]
        columns = [np.concatenate(c) for c in zip(*self.rows)] if self.rows else [np.zeros(0)] * 7
        start, valid, power, cross, total, centroid, flux = columns
        return Frames(self.rate, self.window, self.step, start, valid, power, cross, total, centroid, flux, self.density / max(1, self.count))


class Analyzer:
    """Feed it a signal in pieces, then finish."""

    def __init__(self, rate: int, channels: int, branches: Iterable[str] = BRANCHES):
        if rate not in RATES or channels not in (1, 2):
            raise ValueError("only mono and stereo at 44.1, 48, 88.2 or 96 kHz can be measured")
        self.channels = channels
        self.waveform = Waveform(rate, channels)
        self.spectra = {b: Spectra(rate, channels, *sizes(b, rate)) for b in branches}

    def feed(self, x: np.ndarray) -> None:
        x = np.asarray(x, np.float64)
        if x.ndim != 2 or x.shape[1] != self.channels:
            raise ValueError("the pieces must have one column for each channel")
        for piece in pieces(x, 1 << 16):
            clean = self.waveform.feed(piece)
            for s in self.spectra.values():
                s.feed(clean)

    def finish(self) -> tuple[dict[str, Any], dict[str, Frames]]:
        return self.waveform.finish(), {b: s.finish() for b, s in self.spectra.items()}


def pieces(x: np.ndarray, size: int) -> Iterator[np.ndarray]:
    for at in range(0, len(x), size):
        yield x[at:at + size]


def measure(x: np.ndarray, rate: int, branches: Iterable[str] = BRANCHES) -> tuple[dict[str, Any], dict[str, Frames]]:
    analyzer = Analyzer(rate, x.shape[1], branches)
    analyzer.feed(x)
    return analyzer.finish()


def band_levels(frames: Frames, begin: int = 0, end: int | None = None) -> dict[str, dict[str, Any]]:
    """The power of each band between two samples, from the windows that lie inside, and how left and right relate in it.

    `share` is the part of everything between 20 Hz and 20 kHz. `side` is the part that is lost in mono, and `correlation` goes from -1 to 1.
    """
    end = int(frames.start[-1] + frames.window) if end is None and len(frames.start) else end or 0
    inside = frames.full & (frames.start >= begin) & (frames.start + frames.window <= end)
    count, result = int(inside.sum()), {}
    power = frames.power[inside].mean(0) if count else np.zeros(frames.power.shape[1:])
    cross = frames.cross[inside].mean(0) if count else np.zeros(len(BANDS))
    whole = power.mean(0).sum()
    for i, (name, (low, high)) in enumerate(zip(NAMES, BANDS)):
        if low >= frames.rate / 2:
            result[name] = {"hz": [low, high], "status": NOT, "level_db": None, "share": None, "side": None, "correlation": None, "windows": 0}
            continue
        left, right = power[0, i], power[-1, i]
        mean = (left + right) / 2
        heard = mean > FLOOR
        side, middle = (mean - cross[i]) / 2, (mean + cross[i]) / 2
        two = frames.power.shape[1] == 2
        both = two and min(left, right) > FLOOR
        result[name] = {"hz": [low, min(high, frames.rate // 2)], "status": VALID if heard else WEAK, "level_db": power_db(mean) if heard else None,
                        "share": float(mean / whole) if heard else None, "side": float(max(0.0, side) / (side + middle)) if heard and two else None,
                        "correlation": float(np.clip(cross[i] / np.sqrt(left * right), -1, 1)) if both else None, "windows": count}
    return result


def tone(frames: Frames, hz: float, channel: int = 0) -> float:
    """The peak amplitude of a steady sine wave at one frequency. Only for test signals whose frequency lies on a step of the spectrum."""
    k = round(hz * frames.window / frames.rate)
    near = frames.density[channel, max(0, k - 2):k + 3].sum() * frames.rate / frames.window
    return float(np.sqrt((1 if k in (0, frames.window // 2) else 2) * near))

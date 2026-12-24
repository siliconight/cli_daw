"""Measures a finished audio file, finds its tempo, and cuts exact loops from it.

`report` describes a file in broad traits: how loud, how even, how bright, how wide, how fast. These may guide a new
piece, because they hold no melody, no rhythm and no sound of the source.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np

from . import meter
from .errors import IO, DawError
from .files import check_new_output, staging_name
from .fx import flac, shape
from .wavefile import Audio, decode, encode

MAX_MINUTES = 30


def load(path: Path) -> Audio:
    try:
        if path.stat().st_size > 2 * 1024**3:
            raise DawError("too_large", f"{path.name} is too large.")
        data = path.read_bytes()
    except OSError as e:
        raise DawError("file_missing", f"{path} cannot be read.", "Check the file name.", IO) from e
    audio = flac.decode(data) if data[:4] == b"fLaC" else decode(data)
    if len(audio.samples) > MAX_MINUTES * 60 * audio.rate:
        raise DawError("too_large", f"{path.name} is longer than {MAX_MINUTES} minutes.")
    return audio


def onsets(audio: np.ndarray, rate: int) -> tuple[np.ndarray, float]:
    """How suddenly the sound grows, about 172 times per second, and that number."""
    hop, size = round(rate / 172), 1 << math.ceil(math.log2(rate / 24))
    mono = audio.mean(1)
    count = max(0, (len(mono) - size) // hop + 1)
    if count < 8:
        return np.zeros(0), rate / hop
    freq = np.fft.rfftfreq(size, 1 / rate)
    edges = np.searchsorted(freq, np.geomspace(40, min(16000, rate / 2.2), 25))
    window, bands = np.hanning(size), np.empty((count, 24))
    views = np.lib.stride_tricks.sliding_window_view(mono, size)[::hop]
    for at in range(0, count, 2000):
        power = np.abs(np.fft.rfft(views[at:at + 2000] * window, axis=1)) ** 2
        total = np.concatenate([np.zeros((len(power), 1)), np.cumsum(power, 1)], 1)
        bands[at:at + 2000] = total[:, edges[1:]] - total[:, edges[:-1]]
    level = 10 * np.log10(bands + bands.max() * 1e-6 + 1e-12)
    growth = np.concatenate([[0, 0], np.maximum(0, level[2:] - level[:-2]).mean(1)])
    return growth, rate / hop


def tempo(audio: np.ndarray, rate: int) -> dict[str, float] | None:
    """Beats per minute, how sure that is from 0 to 1, and the second at which a beat falls. Nothing if there is no pulse."""
    growth, fps = onsets(audio, rate)
    if len(growth) < fps * 4 or growth.max() <= 0:
        return None
    x = growth - growth.mean()
    size = 1 << (2 * len(x)).bit_length()
    alike = np.fft.irfft(np.abs(np.fft.rfft(x, size)) ** 2, size)[:len(x)]
    alike /= alike[0] * (1 - np.arange(len(x)) / len(x)) + 1e-9
    lags = np.arange(len(x) // 2)

    def score(bpm: float) -> float:
        beat = 60 * fps / bpm
        steps = [m for m in (1, 2, 3, 4, 8) if beat * m < len(lags) - 1]
        return float(np.mean([np.interp(beat * m, lags, alike[:len(lags)]) for m in steps])) if steps else -1.0
    speeds = np.arange(55, 210, 0.25)
    prior = np.exp(-0.5 * (np.log2(speeds / 118) / 0.9) ** 2)  # between two equal answers, the usual speed
    raw = np.array([score(b) for b in speeds])
    best = float(speeds[int(np.argmax(raw * prior))])
    fine = np.arange(best - 0.5, best + 0.5, 0.01)
    longest = max(1, int((len(lags) - 2) / (60 * fps / best)))
    far = [m for m in (longest, longest // 2, 4, 1) if m >= 1]
    best = float(fine[int(np.argmax([np.mean([np.interp(60 * fps / b * m, lags, alike[:len(lags)]) for m in far]) for b in fine]))])
    sure = max(0.0, min(1.0, score(best)))
    if sure < 0.12:
        return None
    beat = 60 * fps / best
    phases = np.arange(0, beat, 0.25)
    sums = [np.interp(np.arange(p, len(growth) - 1, beat), np.arange(len(growth)), growth).mean() for p in phases]
    return {"bpm": round(best, 2), "sure": round(sure, 2), "beat_seconds": round(float(phases[int(np.argmax(sums))]) / fps, 3)}


def report(audio: np.ndarray, rate: int, channels: int = 2) -> dict[str, Any]:
    peak, power = float(np.abs(audio).max(initial=0)), float((audio**2).mean())
    top = np.abs(audio).max(1)
    flat = int((np.convolve(top >= 0.999, np.ones(4), "valid") >= 4).sum()) if len(top) > 4 else 0
    growth, fps = onsets(audio, rate)
    hits = 0
    if len(growth):
        edge = growth.mean() + 1.5 * growth.std()
        hits = int(((growth[1:-1] > edge) & (growth[1:-1] >= growth[:-2]) & (growth[1:-1] > growth[2:])).sum())
    both = math.sqrt(float((audio[:, 0] ** 2).sum() * (audio[:, 1] ** 2).sum()))
    long = len(audio) >= 3 * rate
    pulse = tempo(audio, rate)
    return {"seconds": round(len(audio) / rate, 3), "sample_rate": rate, "channels": channels,
            "peak_dbfs": round(meter.db(peak**2), 2), "true_peak_dbtp": meter.true_peak(audio), "rms_dbfs": round(meter.db(power), 1),
            "crest_db": round(meter.db(peak**2) - meter.db(power), 1), "loudness_lufs": round(meter.loudness(audio, rate), 1),
            "momentary_max_lufs": round(meter.momentary(audio, rate), 1),
            "short_term_max_lufs": round(float(meter.short_term(audio, rate).max()), 1) if long else None,
            "loudness_range_lu": round(meter.loudness_range(audio, rate), 1) if long else None,
            "dc_offset": round(float(np.abs(audio.mean(0)).max()), 5), "clipped_runs": flat,
            "silent": peak < 1e-5, "side_to_side": None if both < 1e-9 else round(float((audio[:, 0] * audio[:, 1]).sum()) / both, 2),
            "width_db": meter.width(audio), "tone_db": meter.bands(audio, rate), "bands_hz": [list(b) for b in meter.BANDS],
            "attacks_per_second": round(hits / (len(audio) / rate), 2), "tempo": pulse}


def words(r: dict[str, Any]) -> list[str]:
    """The same as plain statements."""
    if r["silent"]:
        return [f"{r['seconds']:g} s of silence"]
    pulse = f"{r['tempo']['bpm']:g} BPM{'' if r['tempo']['sure'] > 0.4 else ', but the pulse is weak'}" if r["tempo"] else "no steady pulse"
    tone = "bright" if r["tone_db"][3] > -9 else "dark" if r["tone_db"][3] < -20 else "balanced in tone"
    lines = [f"{r['seconds']:g} s, {r['sample_rate']} Hz, {'mono' if r['channels'] == 1 else 'stereo'}",
             f"Loudness: {r['loudness_lufs']:g} LUFS on average, {r['momentary_max_lufs']:g} at its loudest moment"
             + (f", range {r['loudness_range_lu']:g} LU" if r["loudness_range_lu"] is not None else ""),
             f"Peak: {r['peak_dbfs']:g} dBFS, {r['true_peak_dbtp']:g} dBTP between samples; {r['crest_db']:g} dB above the average level",
             f"Character: {tone}, {'mono' if r['width_db'] < -40 else 'narrow' if r['width_db'] < -15 else 'wide'}, {pulse}, {r['attacks_per_second']:g} attacks per second"]
    if r["clipped_runs"]:
        lines.append(f"Clipped: {r['clipped_runs']} places sit flat at full scale.")
    if r["true_peak_dbtp"] > -1 and not r["clipped_runs"]:
        lines.append("Some players will distort this: it rises above -1 dBTP between its samples.")
    if r["dc_offset"] > 0.003:
        lines.append(f"The whole file is shifted by {r['dc_offset']:g}, which wastes room and can click.")
    if r["side_to_side"] is not None and r["side_to_side"] < -0.3:
        lines.append("Both sides largely cancel out in mono.")
    return lines


def cut(path: Path, out: Path, *, bars: float, bpm: float | None = None, beats: int = 4, start: float | None = None) -> dict[str, Any]:
    """An exact number of bars from a recording, as a loop without a seam. The recording itself is not changed."""
    check_new_output(out)
    source = load(path)
    audio, rate = source.samples.astype(np.float64), source.rate
    pulse = None
    if bpm is None:
        pulse = tempo(audio, rate)
        if not pulse or pulse["sure"] < 0.25:
            raise DawError("no_pulse", "The tempo of this recording is not clear.", "Say it with --bpm.")
        bpm = pulse["bpm"]
    if not 20 <= bpm <= 400 or not 0 < bars <= 256 or not 1 <= beats <= 32:
        raise DawError("invalid_input", "Use 20 to 400 BPM, up to 256 bars and 1 to 32 beats in a bar.")
    length = round(bars * beats * 60 / bpm * rate)
    fold = min(round(0.012 * rate), length // 4)  # so short that no attack is heard twice
    if len(audio) < length + 2:
        raise DawError("too_short", f"{bars:g} bars at {bpm:g} BPM need {length / rate:.2f} s, and the recording has {len(audio) / rate:.2f} s.", "Ask for fewer bars.")
    if start is None:
        growth, fps = onsets(audio, rate)
        beat = 60 / bpm
        first = pulse["beat_seconds"] if pulse else 0.0
        places = [t for n in range(int(len(audio) / rate / beat) + 1) if (t := first + n * beat) * rate + length + fold <= len(audio)] or [0.0]
        # The best place starts on a strong attack, and what follows its end is like its beginning.
        def fits(t: float) -> float:
            a, b = round(t * rate), round(t * rate) + length
            size = min(rate // 4, len(audio) - b)
            one, two = audio[a:a + size], audio[b:b + size]
            alike = meter.bands(one, rate), meter.bands(two, rate)
            strength = float(growth[max(0, round(t * fps) - 3):round(t * fps) + 4].max(initial=0)) if len(growth) else 0.0
            return strength - 0.2 * float(np.abs(np.subtract(*alike)).mean())
        start = max(places, key=fits)
        near = audio[max(0, round((start - 0.02) * rate)):round((start + 0.04) * rate)]
        loud = np.abs(near).max(1)
        start = max(0, round((start - 0.02) * rate)) / rate + max(0, int(np.argmax(loud > loud.max() * 0.1)) - rate // 1000) / rate
    at = round(start * rate)
    if at < 0 or at + length > len(audio):
        raise DawError("too_short", "The recording ends before the loop does.", "Start earlier, or ask for fewer bars.")
    piece = audio[at:at + length].copy()
    # The last moments blend into what comes just before the beginning, so that the start stays as sharp as it was.
    before = audio[max(0, at - fold):at]
    if fold := len(before):
        rise = np.sin(np.pi / 2 * (np.arange(fold) + 0.5) / fold)[:, None] ** 2
        piece[-fold:] = piece[-fold:] * (1 - rise) + before * rise
    else:
        piece = shape.fade(piece, 0, 0.004)
    staged = staging_name(out)
    try:
        staged.write_bytes(encode(piece, rate, source.channels, loop=True))
        staged.rename(out)
    finally:
        staged.unlink(missing_ok=True)
    return {"file": str(out), "frames": length, "seconds": round(length / rate, 4), "bpm": bpm, "bars": bars, "start_seconds": round(at / rate, 4),
            "tempo_found": pulse}

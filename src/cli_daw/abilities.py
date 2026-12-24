"""What an instrument can do, found out by playing it: joined notes, the mod wheel, the pedal.

Nothing is guessed from a name. What was not tried, or did not give a clear answer, is unknown, and
songs do not use it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import mido
import numpy as np

from . import audition, meter, sounds

RATE = audition.RATE
WHEEL = 0.45  # as far as songs ever move it
UP = 4  # semitones from the first note of the pair to the second
# Start of each trial, in seconds: the same note twice, with the wheel, a pair that overlaps, the second note alone, the pedal.
PLAIN, AGAIN, TURNED, PAIR, ALONE, PEDAL, END = 0.0, 2.5, 5.0, 7.5, 10.5, 13.0, 15.0


def write_test(pitch: int, path: Path) -> None:
    def note(at: float, length: float, p: int) -> list[tuple[int, int, mido.Message]]:
        return [(round(at * 1000), 1, mido.Message("note_on", note=p, velocity=95)),
                (round((at + length) * 1000), 0, mido.Message("note_off", note=p))]

    def control(at: float, number: int, value: float) -> tuple[int, int, mido.Message]:
        return round(at * 1000), 0, mido.Message("control_change", control=number, value=round(value * 127))
    events = [*note(PLAIN, 1.5, pitch), *note(AGAIN, 1.5, pitch), control(TURNED - 0.2, 1, WHEEL), *note(TURNED, 1.5, pitch),
              control(TURNED + 2, 1, 0), *note(PAIR, 1.0, pitch), *note(PAIR + 0.5, 1.2, pitch + UP), *note(ALONE, 1.2, pitch + UP),
              control(PEDAL - 0.1, 64, 1), *note(PEDAL, 0.4, pitch), control(END - 0.1, 64, 0)]
    track, now = mido.MidiTrack([mido.MetaMessage("set_tempo", tempo=1_000_000)]), 0
    for at, _, message in sorted(events, key=lambda e: e[:2]):
        track.append(message.copy(time=at - now))
        now = at
    file = mido.MidiFile(ticks_per_beat=1000)
    file.tracks.append(track)
    file.save(path)


def _level(audio: np.ndarray) -> float:
    return meter.db(float((audio**2).mean()))


def _near(audio: np.ndarray, pitch: int, besides: int) -> float:
    """Level of the first overtones of one note, in dB, leaving out those that the other note has as well."""
    size = 1 << 17
    power = (np.abs(np.fft.rfft(audio * np.hanning(len(audio))[:, None], size, axis=0)) ** 2).sum(1)
    freq, total = np.fft.rfftfreq(size, 1 / RATE), 0.0
    root, other = (440 * 2 ** ((p - 69) / 12) for p in (pitch, besides))
    for k in range(1, 7):
        if min(abs(root * k / (other * j) - 1) for j in range(1, 9)) > 0.05:
            total += float(power[np.abs(freq - root * k) < root * k * 0.015 + 6].sum())
    return meter.db(total)


def vibrato(audio: np.ndarray, pitch: int) -> tuple[float, float]:
    """How far the pitch swings around the note, in cents, and how many times a second. Only regular swings of 3 to 9 Hz count."""
    x = audio.sum(1)
    size, hz = 1 << len(x).bit_length(), 440 * 2 ** ((pitch - 69) / 12)
    freq = np.fft.fftfreq(size, 1 / RATE)
    alone = np.fft.ifft(np.fft.fft(x, size) * 2 * ((freq > hz * 0.8) & (freq < hz * 1.25)))[:len(x)]
    if _level(np.abs(alone)) < _level(x) - 30:
        return 0.0, 0.0  # too little of the note's own pitch to follow
    turn = np.angle(alone[1:] * alone[:-1].conj()) * RATE / (2 * np.pi)
    step = RATE // 100
    turn = turn[: len(turn) // step * step].reshape(-1, step).mean(1)
    cents = 1200 * np.log2(np.maximum(turn, 1) / hz)
    cents = np.clip(cents - np.median(cents), -400, 400)[5:-5]
    swing = np.abs(np.fft.rfft(cents * np.hanning(len(cents)), 1024)) * 4 / len(cents)
    rates = np.fft.rfftfreq(1024, 0.01)
    on = (rates >= 3) & (rates <= 9)
    best = int(np.argmax(np.where(on, swing, 0)))
    regular = swing[best] > 0.6 * swing[(rates > 1.5) & (rates < 20)].max()
    return (round(float(swing[best]), 1), round(float(rates[best]), 1)) if regular else (0.0, 0.0)


def _top(audio: np.ndarray) -> float:
    """How much of the sound is above 1.5 kHz, in dB."""
    return max(-60.0, meter.presence(audio, 1500, 12000) - meter.presence(audio, 60, 1500))


def read(audio: np.ndarray, pitch: int) -> dict[str, Any]:
    """The answers. `joins`: the second of two overlapping notes takes over from the first. `stacks`: both sound."""
    def part(at: float, length: float) -> np.ndarray:
        return audio[round(at * RATE):round((at + length) * RATE)]
    result: dict[str, Any] = {}
    held, again, turned = (part(at + 0.4, 1.05) for at in (PLAIN, AGAIN, TURNED))

    # Compared at the same age, because a plucked note fades by itself.
    old, new = _near(part(PLAIN + 0.7, 0.28), pitch, pitch + UP), _near(part(ALONE + 0.2, 0.28), pitch + UP, pitch)
    both = part(PAIR + 0.7, 0.28)
    old_left, new_there = _near(both, pitch, pitch + UP) - old, _near(both, pitch + UP, pitch) - new
    # Some of the old note is always found where only the new one plays: the measurement's own floor.
    floor = _near(part(ALONE + 0.2, 0.28), pitch, pitch + UP) - old
    if new_there > -9 and _level(part(PLAIN + 0.7, 0.28)) > -60:
        if old_left < max(-15.0, floor + 3) and floor < -12:
            result["joins"] = True
        elif old_left > max(-9.0, floor + 6):
            result["stacks"] = True

    if min(_level(held), _level(again)) > -60:
        noise, louder = abs(_top(held) - _top(again)), _level(turned) - (_level(held) + _level(again)) / 2
        brighter = _top(turned) - (_top(held) + _top(again)) / 2
        still = max(vibrato(held, pitch)[0], vibrato(again, pitch)[0])
        swing, rate = vibrato(turned, pitch)
        steady = -3 < louder < 4
        if swing > max(8, 2 * still) and swing < 90 and steady and abs(brighter) < 8:
            result["wheel"] = {"does": "vibrato", "cents": swing, "hz": rate}
        elif brighter > max(3, 3 * noise) and brighter < 15 and steady and swing < max(8, 1.5 * still):
            result["wheel"] = {"does": "brighter", "db": round(brighter, 1)}
        elif abs(brighter) < max(1, 2 * noise) and abs(louder) < 1 + abs(_level(held) - _level(again)):
            result["wheel"] = {"does": "nothing"}
        else:
            result["wheel"] = {"does": "unclear"}
        after = _level(part(PEDAL + 0.9, 0.3)) - _level(part(PLAIN + 2.0, 0.3))
        result["pedal"] = after > 12 and _level(part(PEDAL + 0.9, 0.3)) > _level(held) - 40
    return result


def check(sound: dict[str, Any], roles: list[str], work: Path) -> dict[str, Any]:
    """Plays the trials through the real instrument, in the part where it matters most."""
    role = next(r for r in ("lead", "bass", "keys", "pad", "texture") if r in roles)
    pitch = sounds.PITCH[role][0]
    if "keys" in sound:
        shift = sounds.shift_into(sound["keys"], {pitch, pitch + UP})
        if shift is None:
            return {}
        pitch += shift
    low = sounds.lower(sound, role)
    midi = work / f"{abs(hash(sound['file'])):x}-can.mid"
    write_test(pitch + low, midi)
    return read(audition.play(sound, midi, midi.with_suffix(".wav"), END), pitch)

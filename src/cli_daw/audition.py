"""Does a sound hold up across its whole part? And what did a listener think of it?

The first scan plays one note. Here a sound plays its range from high to low, then one note at three
strengths, then nothing, because a sound that has to stop must also stop.
"""

from __future__ import annotations

import tempfile
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import mido
import numpy as np

from . import meter, production, recorded, render_test, sfizz, sounds, vcse
from .errors import BLOCKED, DawError
from .files import check_new_output, promote, staging_name

RATE = 48000
# Octaves from high to low: whatever still rings from the note before belongs to the next one too.
RANGE = {"bass": (52, 40, 28), "lead": (84, 72, 60), "keys": (84, 72, 60, 48), "pad": (74, 62, 50), "texture": (74, 62, 50)}
FORCES = (30, 75, 120)
_TIMES = {"slow": (1.6, 0.8, 1.0, 0.5, 5.0), "quick": (0.7, 0.6, 0.4, 0.4, 4.0), "drum": (0.1, 0.7, 0.1, 0.7, 2.0)}


def _times(role: str) -> tuple[float, float, float, float, float]:
    return _TIMES["drum" if role in sounds.DRUMS else "slow" if role in ("pad", "texture") else "quick"]


def pitches(sound: dict[str, Any], role: str) -> list[int]:
    """The notes to try: only keys that the instrument really has."""
    if role in sounds.DRUMS:
        return [sound.get("note", sounds.WRITTEN[role])]
    if "keys" not in sound:
        return [p + sounds.lower(sound, role) for p in RANGE[role]]
    shift = sounds.shift_into(sound["keys"], set(sounds.PITCH[role])) or 0
    return [p + shift for p in RANGE[role] if p + shift in set(sound["keys"])]


def write_test(role: str, notes: list[int], path: Path) -> float:
    """Saves the test as MIDI, 1 tick per millisecond. Returns its length in seconds."""
    long, gap, short, rest, tail = _times(role)
    steps = [(p, 90, long, gap) for p in notes] + [(notes[len(notes) // 2], v, short, rest) for v in FORCES]
    track = mido.MidiTrack([mido.MetaMessage("set_tempo", tempo=1_000_000)])
    wait = 0.0
    for pitch, force, length, after in steps:
        track.append(mido.Message("note_on", note=pitch, velocity=force, time=round(wait * 1000)))
        track.append(mido.Message("note_off", note=pitch, time=round(length * 1000)))
        wait = after
    file = mido.MidiFile(ticks_per_beat=1000)
    file.tracks.append(track)
    file.save(path)
    return len(notes) * (long + gap) + len(FORCES) * (short + rest) + tail


def measure(audio: np.ndarray, role: str, notes: list[int]) -> dict[str, Any]:
    long, gap, short, rest, _ = _times(role)

    def part(at: float, length: float) -> np.ndarray:
        return audio[round(at * RATE):round((at + length) * RATE)]
    held = [part(i * (long + gap), long) for i in range(len(notes))]
    start = len(notes) * (long + gap)
    hits = [part(start + i * (short + rest), short + (rest / 2 if role in sounds.DRUMS else 0)) for i in range(len(FORCES))]
    top = max(float((np.lib.stride_tricks.sliding_window_view(np.abs(audio).max(1), 4800)[::2400]).mean(1).max()), 1e-9)
    off = [sounds.off_pitch(h, p) for h, p in zip(held, notes)]
    return {"levels": [round(meter.loudness(h), 1) for h in held], "forces": [round(meter.loudness(h), 1) for h in hits],
            "after": round(20 * np.log10(float(np.abs(audio[-RATE // 2:]).max(1).mean()) / top + 1e-9), 1),
            **({} if role in sounds.DRUMS else {"tuned": [sounds.in_tune(h, (p,), below=True) for h, p in zip(held, notes)],
                                                "cents": [c for c, _ in off], "octaves": [o for _, o in off]})}


FLAT = 22  # cents. Struck bars are tuned up to 17 sharp, and our ears take that for brightness


def problem(role: str, m: dict[str, Any], *, real: bool = False) -> str | None:
    """Why a sound does not hold up across its part, or None if it does. `real` instruments may be what they are:
    a kalimba rings with tones that are no overtones, and a flute is weak at the bottom."""
    if m["after"] > -25:
        return "does not stop after the last note"
    if min(m["levels"]) < -55:
        return "silent in part of its range"
    if real and abs(float(np.median(m.get("cents", [0])))) > FLAT:  # one string may stray, but not the whole instrument
        return "flat or sharp against other instruments"
    if real and float(np.median(m.get("octaves", [0]))) >= 2:
        return "sounds octaves away from its keys"
    if role in sounds.DRUMS or real:
        return None
    if min(m["tuned"]) < (0.2 if role == "texture" else 0.6):
        return "out of tune in part of its range"
    if max(m["levels"]) - min(m["levels"]) > 18:
        return "far quieter in part of its range"
    if m["forces"][-1] < m["forces"][0] - 4:
        return "quieter when played harder"
    return None


def check(sound: dict[str, Any], role: str, work: Path) -> dict[str, Any]:
    """Plays the test through the real instrument. `sound` needs its file, synth, and keys or note."""
    notes = pitches(sound, role)
    name = f"{abs(hash((sound['file'], sound.get('note'), role))):x}"
    midi = work / f"{name}-range.mid"
    seconds = write_test(role, notes, midi)
    return measure(play(sound, midi, work / f"{name}-range.wav", seconds), role, [p - sounds.lower(sound, role) for p in notes])


def play(sound: dict[str, Any], midi: Path, out: Path, seconds: float) -> np.ndarray:
    """One sound of the library playing a MIDI file through its real instrument."""
    file = Path(sound["file"])
    how: dict[str, Any] = {"sfz": file, "sounds": recorded.root()} if "recorded" in sound else {"patch": file}
    try:
        render_test.render(sfizz.PLUGIN_NAME if "recorded" in sound else sound["synth"], midi, out, seconds=seconds,
                           sample_format="float32", **how)
        return meter.read_float(out)
    finally:
        out.unlink(missing_ok=True)
        out.with_name(out.name + ".json").unlink(missing_ok=True)


BPM = 100  # of the phrases in vcse.PHRASES


def echoed(audio: np.ndarray, level: float = -9) -> np.ndarray:
    """A soft echo in time with the phrase, so that a sound is not judged bone dry. Its lows and highs are cut."""
    size = 1 << len(audio).bit_length()
    freq = np.maximum(np.fft.rfftfreq(size, 1 / RATE), 1)
    low, high = production.ECHO_BAND
    band = 1 / np.sqrt(1 + (low / freq) ** 4) / np.sqrt(1 + (freq / high) ** 4)
    wet = np.fft.irfft(np.fft.rfft(audio, size, axis=0) * band[:, None], size, axis=0)[:len(audio)] * 10 ** (level / 20)
    result, step = audio.copy(), round(production.echo_seconds(BPM) * RATE)
    for repeat in range(1, 5):
        side = np.array([1.0, 0.7] if repeat % 2 else [0.7, 1.0])
        result[step * repeat:] += wet[:-step * repeat] * 0.55 ** (repeat - 1) * side
    return result


def candidates(library: dict[str, Any], role: str, count: int) -> list[dict[str, Any]]:
    """Good sounds for a role that nobody has rated yet, each unlike the others."""
    known = {key.split(":")[0][:12] for key in sounds.ratings() if key.endswith(":" + role)}
    return sounds.choose(library, role, count, f"audition/{role}/{len(known)}", exclude=known, unheard=True, slow=True)


def reel(library: dict[str, Any], role: str, out: Path, count: int = 5) -> list[dict[str, Any]]:
    """One listening clip: the same phrase by several sounds, equally loud, with a short silence in between."""
    out = out.absolute()
    check_new_output(out)
    found = candidates(library, role, count)

    def one(item: tuple[int, dict[str, Any]]) -> np.ndarray | None:
        i, sound = item
        midi = work / f"{i}.mid"
        seconds = vcse.write_phrase(role, midi, notes_for(sound, role)) + 1
        try:
            audio = play(sound, midi, work / f"{i}.wav", seconds)
        except DawError:
            return None
        audio = echoed(audio) if role in ("lead", "keys", "pad") else audio
        return audio * 10 ** ((-20 - meter.loudness(audio)) / 20)
    with tempfile.TemporaryDirectory(prefix="cli-daw-audition-") as folder:
        work = Path(folder)
        with ThreadPoolExecutor(4) as pool:
            parts = [(s, a) for s, a in zip(found, pool.map(one, enumerate(found))) if a is not None]
    if not parts:
        raise DawError("audition_failed", f"None of the {role} sounds could be played.", "Run 'daw presets scan' again.", BLOCKED)
    level = min(1.0, 0.89 / max(float(np.abs(a).max()) for _, a in parts))
    gap, at, order, chunks = np.zeros((RATE, 2)), 0.0, [], []
    for sound, audio in parts:
        order.append({"at": round(at, 1), "id": sound["id"], "name": sound["name"], "synth": sound["synth"], "role": role})
        chunks += [audio * level, gap]
        at += (len(audio) + len(gap)) / RATE
    data = (np.clip(np.concatenate(chunks), -1, 1) * 8388607).astype("<i4").view("u1").reshape(-1, 4)[:, :3].tobytes()
    staged = staging_name(out)
    try:
        with staged.open("xb") as f, wave.open(f, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(3)
            w.setframerate(RATE)
            w.writeframes(data)
        promote(staged, out)
    finally:
        staged.unlink(missing_ok=True)
    return order


def notes_for(sound: dict[str, Any], role: str) -> list[tuple[float, float, int, float]]:
    """The phrase for this role, on keys that the sound has."""
    if role in sounds.DRUMS:
        return [(at, length, sound.get("note", sounds.WRITTEN[role]), force) for at, length, _, force in vcse.PHRASES["hat"][::1 if role == "hat" else 2]]
    phrase = vcse.PHRASES.get(role, vcse.PHRASES["pad"])
    if "keys" not in sound:
        return [(at, length, p + sounds.lower(sound, role), force) for at, length, p, force in phrase]
    keys = sound["keys"]
    shift = sounds.shift_into(keys, {p for _, _, p, _ in phrase})
    if shift is None:
        shift = sounds.shift_into(keys, set(sounds.PITCH[role])) or 0

    def near(p: int) -> int:
        """The same note in another octave, if the instrument does not have this one."""
        same = [k for k in keys if (k - p) % 12 == 0]
        return min(same, key=lambda k: abs(k - p)) if same else min(keys, key=lambda k: abs(k - p))
    return [(at, length, near(p + shift), force) for at, length, p, force in phrase]


def status(library: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """How far each role is: sounds that passed the checks, and sounds a listener gave 4 or 5. Synth parts want three of those."""
    heard = sounds.ratings()
    result = {}
    for role in sounds.ROLES:
        good = [s for s in sounds.usable(library, role) if heard.get(f"{s['sha256']}:{role}", {}).get("score", 0) >= sounds.APPROVED]
        need = 3 if role in ("pad", "keys", "lead", "bass") else 1
        result[role] = {"usable": len(sounds.usable(library, role)), "rated": sum(k.endswith(":" + role) for k in heard),
                        "approved": [s["name"] for s in good], "needed": need, "done": len(good) >= need}
    return result

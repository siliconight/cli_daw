"""The range test, listeners' ratings, and the clips to listen to."""

import hashlib
import json
import wave
from pathlib import Path

import numpy as np
import pytest

from cli_daw import audition, sounds
from cli_daw.errors import DawError

RATE = 48000


def sung(role, notes, *, stuck=False, wrong=None, silent=None, backwards=False):
    """Audio as a well-behaved synth would answer the range test, with one fault if asked."""
    long, gap, short, rest, tail = audition._times(role)
    parts = []
    steps = [(p, 90, long, gap) for p in notes] + [(notes[len(notes) // 2], v, short, rest) for v in audition.FORCES]
    for i, (pitch, force, length, after) in enumerate(steps):
        t = np.arange(round(length * RATE)) / RATE
        hz = 440 * 2 ** ((pitch + (0.7 if i == wrong else 0) - 69) / 12)
        power = 150 - force if backwards else force
        parts += [np.sin(2 * np.pi * hz * t) * (0 if i == silent else power / 300), np.zeros(round(after * RATE))]
    parts.append(np.zeros(round(tail * RATE)))
    audio = np.concatenate(parts)
    if stuck:
        audio += 0.1 * np.sin(2 * np.pi * 220 * np.arange(len(audio)) / RATE)
    return np.stack([audio, audio], 1)


def fault(role="lead", **kind):
    notes = list(audition.RANGE[role])
    return audition.problem(role, audition.measure(sung(role, notes, **kind), role, notes))


@pytest.mark.parametrize("role", list(audition.RANGE))
def test_a_sound_that_holds_up_passes(role):
    assert fault(role) is None


def test_each_fault_is_named():
    assert "stop" in fault(stuck=True)
    assert "tune" in fault(wrong=0) and "tune" in fault("bass", wrong=1)
    assert "silent" in fault(silent=2)
    assert "quieter" in fault(backwards=True)
    kalimba = audition.measure(sung("keys", [72, 60, 48], wrong=1), "keys", [72, 60, 48])
    assert audition.problem("keys", kalimba) and audition.problem("keys", kalimba, real=True) is None


@pytest.fixture
def library(home):
    def one(name, synth="Surge XT", **more):
        m = {"lufs": -20, "peak": -6, "attack_ms": 10, "bands": [-20, -6, -3, -10, -20], "width": -10, "sustain": -3, "release": -40,
             "velocity": 8, "moves": 2, "tuned": 1}
        return {"name": name, "synth": synth, "roles": ["lead"], "tags": [], "license": "x", "file": "x", "measured": {"lead": m}, "problems": {}, **more}
    made = {"version": sounds.VERSION, "sounds": {hashlib.sha256(bytes([i])).hexdigest(): s for i, s in enumerate(
        [one("Alpha"), one("Beta"), one("Ours", "VCSE"), one("Twin"), one("Twin")])}}
    sounds.index_path().parent.mkdir(parents=True, exist_ok=True)
    sounds.index_path().write_text(json.dumps(made))
    return made


def names(library):
    return [s["name"] for s in sounds.rank(library, "lead")]


def test_ratings_decide_what_new_songs_use(library):
    assert "Ours" not in names(library)
    sounds.rate(library, "ours", 4)
    assert names(library)[0] == "Ours"
    sounds.rate(library, "Beta", 5, "lead", "sings")
    assert names(library)[0] == "Beta"
    sounds.rate(library, "Beta", 2)
    assert "Beta" not in names(library)
    sounds.rate(library, "ours", 3)
    assert "Ours" not in names(library)
    shipped = sum(k.endswith(":lead") for k in json.loads((Path(sounds.__file__).parent / "ratings.json").read_text(encoding="utf-8"))["ratings"])
    assert audition.status(library)["lead"] == {"usable": 5, "rated": shipped + 2, "approved": [], "needed": 3, "done": False}


@pytest.mark.parametrize("name,score,role,code", [("Alpha", 6, None, "rating_invalid"), ("Alph", 4, None, "not_found"),
                                                  ("Twin", 4, None, "not_found"), ("Alpha", 4, "bass", "role_unknown")])
def test_unclear_ratings_are_refused(library, home, name, score, role, code):
    with pytest.raises(DawError) as e:
        sounds.rate(library, name, score, role)
    assert e.value.code == code and not (sounds.app_home() / "ratings.json").exists()


def test_damaged_ratings_are_ignored_but_never_written_over(library):
    path = sounds.app_home() / "ratings.json"
    path.write_text("{oops")
    assert "Alpha" in names(library)
    with pytest.raises(DawError):
        sounds.rate(library, "Alpha", 4)
    assert path.read_text() == "{oops"


def test_a_reel_is_equally_loud_and_skips_rated_sounds(library, tmp_path, monkeypatch):
    def play(sound, midi, out, seconds):
        level = 0.02 if sound["name"] == "Alpha" else 0.3
        return np.repeat(np.sin(2 * np.pi * 440 * np.arange(round(seconds * RATE)) / RATE)[:, None] * level, 2, 1)
    monkeypatch.setattr(audition, "play", play)
    sounds.rate(library, "Beta", 4)
    order = audition.reel(library, "lead", tmp_path / "a.wav", 5)
    assert sorted(s["name"] for s in order) == ["Alpha", "Ours", "Twin", "Twin"]
    with wave.open(str(tmp_path / "a.wav")) as w:
        assert w.getframerate() == RATE and w.getsampwidth() == 3
        raw = np.frombuffer(w.readframes(w.getnframes()), np.uint8).reshape(-1, 3)
    audio = (raw[:, 2].astype(np.int8).astype(float) * 65536 + raw[:, 1] * 256.0 + raw[:, 0]).reshape(-1, 2) / 2**23
    peaks = [np.abs(audio[round((s["at"] + 1) * RATE):round((s["at"] + 3) * RATE)]).max() for s in order]
    assert max(peaks) / min(peaks) < 1.02 and max(peaks) < 1
    with pytest.raises(DawError):
        audition.reel(library, "lead", tmp_path / "a.wav")


def test_a_phrase_stays_on_keys_the_instrument_has():
    short = {"keys": list(range(60, 73))}
    assert {p for _, _, p, _ in audition.notes_for(short, "keys")} <= set(short["keys"])
    assert {p for _, _, p, _ in audition.notes_for({"note": 41}, "kick")} == {41}

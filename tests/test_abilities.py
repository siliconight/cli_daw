"""What instruments prove they can do, and how songs play slurs, wheels and pedals because of it."""

import mido
import numpy as np
import pytest

from cli_daw import abilities, bounce, compose, perform, players, sounds
from cli_daw.compose import Note
from cli_daw.song import track_events

RATE, PITCH = 48000, 62


def synth(tmp_path, *, voices="mono", wheel="nothing", pedal=False):
    """Plays the test file the way a small synth with these abilities would."""
    abilities.write_test(PITCH, tmp_path / "t.mid")
    audio, now, down, turned, held = np.zeros(round(abilities.END * RATE)), 0.0, {}, 0.0, False
    spans, wheels, pedals = [], [(0.0, 0.0)], []
    for message in mido.MidiFile(tmp_path / "t.mid"):
        now += message.time
        if message.type == "note_on":
            if voices == "mono" and down:
                for p, at in list(down.items()):
                    spans.append((p, at, now))
                    del down[p]
            down[message.note] = now
        elif message.type == "note_off" and message.note in down:
            spans.append((message.note, down.pop(message.note), now))
        elif message.type == "control_change" and message.control == 1:
            wheels.append((now, message.value / 127))
        elif message.type == "control_change":
            pedals.append((now, message.value > 63))
    for p, at, end in spans:
        if pedal and any(on and t < end for t, on in pedals) and end > abilities.PEDAL:
            end = abilities.END - 0.1
        t = np.arange(round(at * RATE), round(end * RATE)) / RATE
        turned = [v for w, v in wheels if w <= at][-1]
        hz = 440 * 2 ** ((p - 69) / 12)
        swing = 30 / 1200 * np.log(2) * hz * turned / abilities.WHEEL * (wheel == "vibrato")
        phase = 2 * np.pi * hz * t - swing / 5.5 * np.cos(2 * np.pi * 5.5 * t)
        for k in range(1, 12):
            level = 0.2 / k**1.5 * (1 + (k > 4) * 1.2 * turned * (wheel == "brighter")) * (1 - 0.8 * turned * (wheel == "volume"))
            audio[round(at * RATE):round(end * RATE)] += level * np.sin(k * phase)
    return np.stack([audio, audio], 1)


@pytest.mark.parametrize("voices,answer", [("mono", "joins"), ("poly", "stacks")])
def test_overlapping_notes_join_or_stack(tmp_path, voices, answer):
    found = abilities.read(synth(tmp_path, voices=voices), PITCH)
    assert {"joins", "stacks"} & set(found) == {answer}


@pytest.mark.parametrize("wheel,answer", [("nothing", "nothing"), ("vibrato", "vibrato"), ("brighter", "brighter"), ("volume", "unclear")])
def test_the_wheel_is_only_used_for_what_it_proved(tmp_path, wheel, answer):
    found = abilities.read(synth(tmp_path, wheel=wheel), PITCH)["wheel"]
    assert found["does"] == answer
    if answer == "vibrato":
        assert found["cents"] == pytest.approx(30, abs=4) and found["hz"] == pytest.approx(5.5, abs=0.3)


@pytest.mark.parametrize("pedal", [True, False])
def test_the_pedal_is_heard(tmp_path, pedal):
    assert abilities.read(synth(tmp_path, pedal=pedal), PITCH)["pedal"] is pedal


def test_a_note_that_fades_by_itself_was_not_replaced(tmp_path):
    whole = synth(tmp_path, voices="poly")
    t = np.arange(len(whole)) / RATE
    starts = np.array([abilities.PLAIN, abilities.AGAIN, abilities.TURNED, abilities.PAIR, abilities.ALONE, abilities.PEDAL])
    age = t - starts[np.searchsorted(starts, t, side="right") - 1]
    assert "joins" not in abilities.read(whole * np.exp(-3 * age)[:, None], PITCH)


def test_silence_proves_nothing():
    assert abilities.read(np.zeros((round(abilities.END * RATE), 2)), PITCH) == {}


def test_a_wide_vibrato_is_played_smaller():
    def sound(**plays):
        return {"synth": "TyrellN6", "tags": [], "plays": plays}
    assert sounds.wheel(sound(wheel={"does": "vibrato", "cents": 80})) == 0.3
    assert sounds.wheel(sound(wheel={"does": "vibrato", "cents": 15})) == 1
    assert sounds.wheel(sound(wheel={"does": "unclear"})) is None and sounds.wheel(sound()) is None
    assert sounds.mono(sound(joins=True)) and not sounds.mono(sound(stacks=True)) and sounds.mono(sound())


def notes(*rows):
    return [Note(*r) for r in rows]


def test_slurs_join_neighbors_and_let_go_where_a_singer_would():
    line = notes((0, 2, 60), (2, 2, 62), (4, 2, 62), (6, 2, 69), (8, 2, 67), (12, 2, 65), (14, 2, 64, 0.9), (16, 2, 60, 0.9))
    #            step ->62     repeated   leap       step      rest       strong but close   strong landing after a third
    assert players.slurs(line) == {0, 6, 12}
    assert players.slurs(line, "determined") == set()
    run = notes(*((i, 1, 60 + i % 3) for i in range(40)))
    joined = players.slurs(run)
    assert all(any(k not in joined for k in range(i, i + 17)) for i in range(24))  # a new bow at least once a bar


def slurred_track(**playing):
    played = [{"tick": 0, "duration": 700, "pitch": 60, "velocity": 80, "slur": True}, {"tick": 960, "duration": 500, "pitch": 62, "velocity": 80},
              {"tick": 1920, "duration": 500, "pitch": 62, "velocity": 80}]
    song = {"timebase": {"ppq": 960}, "patterns": {"p": {"length_ticks": 3840, "notes": played, "controllers": [
        {"tick": 0, "number": 1, "value": 0.4}, {"tick": 0, "number": 64, "value": 1.0}]}}}
    return track_events(song, {"clips": [{"pattern": "p", "start_tick": 3840, "length_ticks": 3840}], **({"playing": playing} if playing else {})})


def test_each_instrument_plays_a_slur_its_own_way():
    plain, wheel = slurred_track()
    assert [n["duration"] for n in plain] == [960, 500, 500] and "slur" not in plain[0]  # touching, never two notes at once
    joined, turned = slurred_track(joins=True, wheel=0.5)
    assert [n["duration"] for n in joined] == [1008, 500, 500]
    assert [c["value"] for c in wheel] == [0.4, 1.0] and [c["value"] for c in turned] == [0.2, 1.0]


def test_composed_melodies_have_slurs_and_separate_notes():
    for seed in (1, 2, 3):
        score = compose.write(compose.complete({"template": "trip-hop", "seed": seed, "minutes": 2}))
        lead = [n for s in score.sections if s.id in score.parts["lead"] for n in perform.play(score, "lead", s)]
        share = sum(n.get("slur", False) for n in lead) / len(lead)
        assert 0.05 < share < 0.6, (seed, share)
        assert not any(n.get("slur") for s in score.sections if s.id in score.parts["bass"] for n in perform.play(score, "bass", s))


def test_a_loop_begins_with_the_pedals_where_the_song_has_them():
    node = {"notes": [{"tick": 100, "duration": 10}], "gain_automation": [], "pan_automation": [], "inserts": [],
            "controllers": [{"tick": 1000, "channel": 0, "number": 64, "value": 1.0}, {"tick": 3900, "channel": 0, "number": 1, "value": 0.5}]}
    bounce._play_end_first(node, 4000, 1000)
    got = [(c["tick"], c["number"], c["value"]) for c in node["controllers"]]
    assert got[0] == (0, 64, 1.0)  # pressed long before the part that is played first
    assert (900, 1, 0.5) in got and {(1000, 64, 0.0), (1000, 1, 0.0)} <= set(got)  # nothing left over when the song begins
    assert (2000, 64, 1.0) in got


def test_the_midi_file_says_what_it_leaves_out(song, project):
    content = song({"a": [(0, 960, 60, 100)]}, bars=1)
    content["tracks"][0]["gain_automation"] = [{"tick": 0, "value": 0.0}]
    left = " / ".join(bounce.midi_leaves_out(content))
    assert "sounds themselves" in left and "Volume" in left and "Mute" not in left and "Audio" not in left

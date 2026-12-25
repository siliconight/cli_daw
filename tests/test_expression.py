"""Playing with a hand: parts that listen to each other, and notes that go on after they were struck. See docs/sound-rules.md."""

import json

import numpy as np
import pytest
from test_players import BANDS, score

from cli_daw import assemble, audition, perform, players, song, vcse
from cli_daw.compose import STEP

SEEDS = range(1, 7)


def _per_bar(pattern, bars, bar):
    force = [[] for _ in range(bars)]
    for n in pattern["notes"]:
        force[min(bars - 1, n["tick"] // bar)].append(n["velocity"])
    return np.array([np.mean(f) if f else np.nan for f in force])


def test_bass_and_chords_grow_with_the_melody():
    alike = {"bass": [], "keys": []}
    for template, band in BANDS:
        for seed in SEEDS:
            s = score(template, band, seed)
            played, bar = assemble.patterns(s), s.meter.steps * STEP
            for section in s.sections:
                for part in alike:
                    if f"{section.id}-lead" not in played or f"{section.id}-{part}" not in played:
                        continue
                    a, b = (_per_bar(played[f"{section.id}-{p}"], section.bars, bar) for p in ("lead", part))
                    both = ~np.isnan(a) & ~np.isnan(b)
                    if both.sum() >= 4 and a[both].std() > 0 and b[both].std() > 0:
                        alike[part].append(np.corrcoef(a[both], b[both])[0, 1])
    assert {p: len(v) > 20 and np.mean(v) > 0.45 for p, v in alike.items()} == {"bass": True, "keys": True}, {p: np.mean(v) for p, v in alike.items()}


@pytest.mark.parametrize("template,band", BANDS)
def test_parts_that_strike_together_land_together(template, band):
    gaps = []
    for seed in SEEDS:
        s = score(template, band, seed)
        played, ms = assemble.patterns(s), 960 * s.spec["bpm"] / 60_000
        for section in s.sections:
            landed = {}
            for part in ("kick", "bass", "keys"):
                ticks = [n["tick"] for n in played.get(f"{section.id}-{part}", {"notes": []})["notes"]]
                for step in {n.step for n in s.parts.get(part, {}).get(section.id, [])} if ticks else ():
                    near = min(ticks, key=lambda t: abs(t - step * STEP - players.HEADROOM * ms))
                    landed.setdefault(step, []).append(near / ms)
            gaps += [max(g) - min(g) for g in landed.values() if len(g) > 1]
    assert len(gaps) >= 10 and np.percentile(gaps, 95) < 25


@pytest.mark.parametrize("template,band", BANDS)
def test_a_hand_goes_on_shaping_held_notes(template, band):
    for seed in SEEDS:
        s = score(template, band, seed)
        for name, p in assemble.patterns(s).items():
            points = [(c["tick"], c["value"]) for c in p.get("controllers", []) if c["number"] == 11 and "pitch" not in c]
            if not points:
                assert name.partition("-")[2] not in players.STREAM, name
                continue
            assert points[0][0] == 0 and abs(points[0][1] - points[-1][1]) < 0.08, name  # sections join
            assert max(abs(a[1] - b[1]) for a, b in zip(points, points[1:] or points)) < 0.13, name
            assert all(0.35 <= v <= 1 for _, v in points)
            for n in p["notes"]:
                alone = all(m is n or m["tick"] + m["duration"] <= n["tick"] or m["tick"] >= n["tick"] + n["duration"] for m in p["notes"])
                if alone and n["duration"] >= 8 * STEP:
                    during = [v for t, v in points if n["tick"] <= t < n["tick"] + n["duration"]]
                    assert during and max(during) - min(during) > 0.05, (name, n)


def test_expression_goes_only_to_instruments_that_answer():
    pattern = {"length_ticks": 960, "notes": [], "origin": {"category": "generated"},
               "controllers": [{"tick": 0, "number": 11, "value": 0.5}, {"tick": 0, "number": 64, "value": 1.0}]}
    made = {"patterns": {"a": pattern}, "timebase": {"ppq": 960}}
    clip = {"pattern": "a", "start_tick": 0, "length_ticks": 960}
    heard = {know: [c["number"] for c in song.track_events(made, {"clips": [clip], "playing": {"expression": know}})[1]] for know in (True, False)}
    assert heard == {True: [11, 64], False: [64]}
    pattern["origin"] = {"category": "user"}  # what somebody wrote or recorded is theirs, and is played as it is
    assert [c["number"] for c in song.track_events(made, {"clips": [clip]})[1]] == [11, 64]


def test_our_synth_answers_expression_with_level_and_tone(tmp_path):
    """The same held chord, with the expression low and then high."""
    import mido
    assert vcse.ready()
    sound = {"file": str(vcse.FOLDER / "hearth.vcse"), "synth": "VCSE"}
    found = {}
    for value in (45, 125):
        track = mido.MidiTrack([mido.MetaMessage("set_tempo", tempo=1_000_000), mido.Message("control_change", control=11, value=value)])
        track += [mido.Message("note_on", note=p, velocity=95, time=0) for p in (57, 60, 64)]
        track += [mido.Message("note_off", note=p, time=4000 if p == 57 else 0) for p in (57, 60, 64)]
        file = mido.MidiFile(ticks_per_beat=1000)
        file.tracks.append(track)
        file.save(tmp_path / "a.mid")
        audio = np.asarray(audition.play(sound, tmp_path / "a.mid", tmp_path / f"{value}.wav", 4))[96000:180000].mean(1)
        power = np.abs(np.fft.rfft(audio * np.hanning(len(audio)))) ** 2
        freq = np.fft.rfftfreq(len(audio), 1 / 48000)
        found[value] = 10 * np.log10(power.sum()), 10 * np.log10(power[freq > 1200].sum() / power[freq < 600].sum())
    assert found[125][0] > found[45][0] + 3 and found[125][1] > found[45][1] + 2, json.dumps(found)


@pytest.mark.parametrize("template,band", [("trip-hop", "electric"), ("synthwave", "machines"), ("synthwave", "layered")])
def test_the_voices_of_a_held_chord_take_turns(template, band):
    crests, chords = [], 0
    for seed in SEEDS:
        for name, p in assemble.patterns(score(template, band, seed)).items():
            own = [c for c in p.get("controllers", []) if "pitch" in c]
            assert not own or name.rpartition("-")[2] in ("pad", "texture"), name  # one line, or struck strings, have nobody to give way to
            if not name.endswith("-pad"):
                continue
            begun, together = {}, {}
            for n in p["notes"]:
                line = [c["value"] for c in own if c["pitch"] == n["pitch"] and n["tick"] <= c["tick"] < n["tick"] + n["duration"]]
                company = [m for m in p["notes"] if m is not n and m["tick"] < n["tick"] + STEP and m["tick"] + m["duration"] > n["tick"] + 3 * STEP]
                if n["duration"] < 6 * STEP or not company:
                    continue
                assert line and max(abs(a - b) for a, b in zip(line, line[1:] or line)) < 0.1, (name, n)  # no steps
                assert 1 - players.ASIDE <= min(line) and max(line) > 0.97, (name, n)  # everyone gets a turn
                if not any(m["pitch"] > n["pitch"] and m["tick"] < n["tick"] + n["duration"] and m["tick"] + m["duration"] > n["tick"] for m in p["notes"]):
                    assert min(line) > 1 - players.ASIDE / 2, (name, n)  # the top note never steps far back
                begun[id(n)] = line.index(max(line)) / len(line)
                together.setdefault(round((n["tick"] - 60) / (2 * STEP)), []).append((n["pitch"], begun[id(n)], min(line)))
            for chord in (sorted(c) for c in together.values() if len(c) > 2):
                chords += 1
                crests.append(len({round(c[1], 1) for c in chord}))
    assert chords > 20 and np.mean(crests) > 2


@pytest.mark.parametrize("template,band", BANDS)
def test_the_note_that_carries_the_message_trembles_and_grows(template, band):
    seen = 0
    for seed in SEEDS:
        s = score(template, band, seed, purpose="listen")
        patterns, greatest = assemble.patterns(s), 0
        for section in s.sections:
            weights = players.bearers(s, "lead", section)
            greatest += sum(w == 1 for w in weights.values())
            notes = patterns.get(f"{section.id}-lead", {"notes": []})["notes"]
            points = [(c["tick"], c["value"]) for c in patterns.get(f"{section.id}-lead", {}).get("controllers", []) if c["number"] == 11 and "pitch" not in c]
            bearing = players.played(weights, notes)
            wheel = [(c["tick"], c["value"]) for c in perform.vibrato(notes, section.bars * s.meter.steps * STEP, bearing=bearing)]
            for n in notes:
                if bearing.get(n["tick"], 0) < 1 or n["duration"] < 6 * STEP:
                    continue
                part = lambda a, b, line: [max((p for p in line if p[0] <= n["tick"] + (a + (b - a) * i / 20) * n["duration"]), key=lambda p: p[0])[1]  # noqa: B023
                                           for i in range(20)]
                seen += 1
                assert np.mean(part(0.5, 0.85, points)) > np.mean(part(0, 0.3, points)) + 0.12, (seed, n)  # it carries through
                assert max(part(0.05, 0.3, wheel)) < 0.05 < max(part(0.7, 1, wheel))  # plain first, then the quiver
        assert greatest <= 1, seed
    assert seen >= 2


@pytest.mark.parametrize("template,band", [("trip-hop", "electric"), ("synthwave", "machines"), ("synthwave", "layered")])
def test_a_chord_leans_on_its_top_note(template, band):
    lifted = []
    for seed in SEEDS:
        s = score(template, band, seed)
        for name, p in assemble.patterns(s).items():
            if name.endswith("-pad"):
                together = {}
                for n in p["notes"]:
                    together.setdefault(round((n["tick"] - 60) / (2 * STEP)), []).append((n["pitch"], n["velocity"]))
                for chord in (sorted(c) for c in together.values() if len(c) > 2):
                    lifted.append(chord[-1][1] - np.mean([v for _, v in chord[1:-1]]))
    assert len(lifted) > 20 and np.mean(lifted) > 3

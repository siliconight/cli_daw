"""What the owner's ear decided: which presets play in songs, and that no synth poses as a real instrument."""

import json
from pathlib import Path

import numpy as np

from cli_daw import orchestra, players, sounds

LIBRARY = sounds.cc0(json.loads((Path(sounds.__file__).parent / "packs/measured.json").read_text(encoding="utf-8")))


def test_no_synth_poses_as_a_real_instrument_and_picked_presets_play():
    library = sounds.cc0(json.loads((Path(sounds.__file__).parent / "packs/measured.json").read_text(encoding="utf-8")))
    ours: set[str] = set()
    for role in ("pad", "keys", "lead", "texture", "bass", "kick", "snare", "hat", "perc"):
        ranked = sounds.rank(library, role)
        synths = [s for s in ranked if "recorded" not in s]
        assert len(ranked) >= 12 and synths and not [s["name"] for s in synths if sounds.poses(s)]
        ours |= {s["name"] for s in synths if s["synth"] == "VCSE"}
    assert ours == {"Lyrical Lead", "Hammered Keys", "Soft Electric Keys", "Spatial Pluck", "Airy Pad", "Warm Ensemble", "Dark Drone",
                    "Evolving Texture", "Snap", "Air Grain", "Environmental Texture", "Warm Trip Hop Bass", "Cinematic Pulse Bass",
                    "Clean Foundation Bass", "Weathered Memory Lead", "Fractured Acid Lead", "Floating Unease Lead",
                    "Hollow Log Knock", "Dry Seed Shaker", "Clay Pot Tap", "Dirt Scuff", "Loose Skin Thump", "Pebble Tick",
                    "Bark Crack", "Grain Rattle", "Buried Root Groan", "Smeared Glass Snare", "Warm Rounded Thump", "Low Punch",
                    "Hearth", "Grounded", "Low Ember", "Pressure",
                    "Velvet Current II", "Quiet Signal", "Obsidian Drop"}
    poser = {"synth": "OB-Xf", "tags": []}
    assert all(sounds.poses({**poser, "name": n}) for n in ("Acoustic Piano 1", "OB Piano", "Alto Sax", "E. Piano 4", "Slap Bass", "Euphonium Ensemble"))
    assert not any(sounds.poses({**poser, "name": n}) for n in ("Silky Polybrass", "String Machine", "Warmth", "Velux", "Snare 1"))
    assert not sounds.poses({**poser, "name": "Marimba", "recorded": "x"})


def test_mellow_is_told_from_bright():
    dark, bright = ({"bands": [-60, -30, 0, top, -40]} for top in (-30, -8))
    assert sounds.mellow(dark) == 1 and sounds.mellow(bright) == 0


def test_a_bass_that_fades_in_only_plays_held_notes():
    m = {"lufs": -20, "peak": -9, "attack_ms": 580, "bands": [-3, -3, -12, -30, -40], "width": -60, "sustain": -1, "release": -5, "velocity": 6, "moves": 1, "tuned": 1.0}
    library = {"sounds": {"a" * 64: {"synth": "OB-Xf", "name": "Slow Drone", "roles": ["bass"], "tags": [], "file": "x", "measured": {"bass": m}, "problems": {}}}}
    assert sounds.problem("bass", m) is None
    assert not sounds.rank(library, "bass") and len(sounds.rank(library, "bass", slow=True)) == 1


def beat(ring: float, start: float = 60, end: float = 60):
    """A soft click, then a body that rings for so long while its pitch moves from one place to another."""
    t = np.arange(24000) / 48000
    pitch = end + (start - end) * np.exp(-t / 0.08)
    body = np.sin(2 * np.pi * np.cumsum(pitch) / 48000) * np.exp(-t / ring)
    return np.repeat((body + 0.5 * np.random.default_rng(1).normal(size=len(t)) * np.exp(-t / 0.005))[:, None], 2, 1) * 0.3


def test_a_drum_that_holds_a_note_is_told_from_one_that_thumps():
    sings, thumps = sounds.holds_a_note(beat(0.15)), sounds.holds_a_note(beat(0.04, 190, 55))
    assert sings > 0.7 and thumps < 0.45, (sings, thumps)


def test_songs_take_dry_drums_before_singing_ones():
    library = sounds.cc0(json.loads((Path(sounds.__file__).parent / "packs/measured.json").read_text(encoding="utf-8")))
    for role in sounds.DRUMS:
        ranked = sounds.rank(library, role)
        dry = [s["m"]["sings"] <= sounds.SINGS[role] for s in ranked]
        assert sum(dry) >= 12 and dry == sorted(dry, reverse=True), (role, sum(dry), len(dry))


def test_a_part_that_wants_a_recorded_drum_never_gets_one_that_rings_on_a_note():
    library, own = LIBRARY, 0
    for role in sounds.DRUMS:
        for seed in range(25):
            for real in ([True], [False]):
                picked = sounds.choose(library, role, 1, str(seed), real=real, mood=["dark"], style=["gritty"])[0]
                assert picked["m"]["sings"] <= sounds.SINGS[role], (role, picked["name"])
                assert real[0] or "recorded" not in picked
                own += real[0] and "recorded" not in picked
    assert own  # drums of our own that were picked by ear play beside the recordings


def test_the_orchestra_has_no_drum_that_rings_on_a_note():
    for name in {*orchestra.LOW_DRUMS}:
        assert sounds._dry(sounds.rank(LIBRARY, "kick", like=name, real=True), "kick"), name


def test_a_named_drum_gives_a_dry_hit_and_the_electric_band_has_picked_kicks():
    picked = {name: {sounds.choose(LIBRARY, role, 1, str(seed), real=[True], like={0: name})[0]["name"] for seed in range(12)}
              for role in ("kick", "perc") for name in players.BANDS["electric"]["cast"][role]}
    assert all(name in found for name, some in picked.items() for found in some), picked
    assert not any("Conga 3" in some for some in picked.values()) and {"Low Punch"} == picked["Low Punch"]

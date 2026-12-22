"""Builds "Undertow": 40 original bars in A minor at 84 BPM, played by six free u-he synths.

    python examples/undertow.py NEW_PROJECT_FOLDER U-HE_FOLDER SURGE_FOLDER [--no-strip]

U-HE_FOLDER is where the synths keep their data. Surge XT provides only the shared reverb.
Every note is written here by hand. By default each synth runs through a channel strip of
compressor, preamp and EQ from Airwindows Consolidated.
"""

import copy
import json
import sys
from pathlib import Path

from midnight import layer, pattern

from cli_daw import edit, pulse
from cli_daw.project import Project

BAR = 3840
CHORDS = [([57, 60, 64, 71], 33), ([57, 60, 64, 69], 41), ([55, 60, 62, 64], 36), ([55, 59, 62, 64], 43),
          ([57, 60, 64, 71], 33), ([55, 57, 60, 64], 41), ([53, 57, 60, 64], 38), ([57, 59, 62, 64], 40)]


def pad():
    items = [(bar * 4, 3.95, p, 70 + 4 * i) for bar, (chord, _) in enumerate(CHORDS[:7]) for i, p in enumerate(chord)]
    items += [(28, 1.95, p, 76) for p in CHORDS[7][0]]
    return items + [(30, 1.95, p, 72) for p in (56, 59, 62, 64)]


def choir():
    return [(bar * 4, 7.9, p, 70) for bar, notes in ((0, (72, 76)), (2, (71, 76)), (4, (72, 76)), (6, (69, 74)))
            for p in notes]


def keys():
    items = []
    for bar, (chord, _) in enumerate(CHORDS):
        top = [p + 12 for p in chord]
        for i, step in enumerate((0, 2, 3, 1, 2, 0, 3, 2)):
            at = bar * 4 + i * 0.5 + (0.04 if i % 2 else 0)
            pitch = 68 if bar == 7 and i >= 4 and top[step] == 69 else top[step]
            items.append((at, 0.45, pitch, (84, 58, 70, 62, 80, 56, 74, 60)[i]))
    return items


def bass():
    items = []
    for bar, (_, root) in enumerate(CHORDS):
        for at, length, up, velocity in ((0, 0.7, 0, 104), (0.75, 0.4, 0, 80), (1.5, 0.45, 12, 88), (2, 0.45, 0, 96),
                                         (2.75, 0.4, 0, 82), (3.5, 0.4, 7 if bar % 2 else 12, 90)):
            items.append((bar * 4 + at, length, root + up, velocity))
    return items


LEAD = [(0.5, 0.45, 76, 84), (1, 1.4, 81, 100), (2.5, 0.45, 79, 84), (3, 0.9, 76, 88), (4, 2.4, 77, 96),
        (6.5, 0.45, 76, 80), (7, 0.9, 72, 84), (8, 2.9, 74, 94), (11, 0.9, 76, 84), (12, 1.4, 74, 90),
        (13.5, 1.9, 71, 84), (16.5, 0.45, 76, 86), (17, 1.4, 81, 102), (18.5, 0.45, 83, 90), (19, 0.9, 84, 100),
        (20, 1.9, 81, 100), (22, 1.9, 79, 90), (24, 1.4, 77, 96), (25.5, 0.45, 76, 84), (26, 1.9, 74, 92),
        (28, 1.9, 74, 88), (30, 1.8, 71, 84)]
PEAK = [*LEAD[:11], (14, 0.9, 74, 88), (15, 0.9, 79, 96), (16, 1.4, 84, 108), (17.5, 0.45, 83, 96), (18, 1.9, 81, 104),
        (20, 0.9, 84, 106), (21, 0.9, 81, 98), (22, 1.9, 79, 98), (24, 0.9, 81, 104), (25, 0.9, 77, 96),
        (26, 0.9, 76, 94), (27, 0.9, 74, 92), (28, 1.9, 76, 100), (30, 1.8, 80, 100)]
KICK = [(0, 0.4, 36, 118), (1.75, 0.3, 36, 84), (2.5, 0.4, 36, 108), (4, 0.4, 36, 116), (5.75, 0.3, 36, 82),
        (6.5, 0.4, 36, 108), (7.5, 0.3, 36, 78)]
SNARE = [(1, 0.3, 60, 106), (3, 0.3, 60, 112), (5, 0.3, 60, 106), (7, 0.3, 60, 114), (7.75, 0.2, 60, 62)]
HATS = [(i * 0.5 + (0.04 if i % 2 else 0), 0.2, 60, (92, 56, 78, 62)[i % 4]) for i in range(16)]
OUTRO = [(0, 7.9, p, 72) for p in CHORDS[0][0]] + [(8, 6, p, 66) for p in (57, 60, 64, 69)]

# track: (synth, preset, pan, level sent to the reverb)
SOUNDS = {
    "pad": ("TyrellN6", "OBX Strings", 0, -9), "choir": ("ZebraCM", "Frosted Glass", 0.1, -6),
    "keys": ("TripleCheese", "Homesick Piano", -0.25, -10), "bass": ("TyrellN6", "The Bull", 0, None),
    "sub": ("Podolski", "TUC Dark Wide Bass", 0, None), "lead": ("TyrellN6", "PWM Lead", 0.12, -8),
    "texture": ("Zebralette3", "Spectral Swell", 0.3, -8), "kick": ("BazilleCM", "Airy Kick", 0, None),
    "snare": ("Zebralette3", "Splash Snare", 0.05, -12), "hats": ("Zebralette3", "Cym High Hat", -0.2, -18)}
# Level into the strip, then compressor, preamp and EQ. The preamps only add color when driven.
STRIPS: dict[str, tuple[float, list[tuple[str, dict[str, float]]]]] = {
    "pad": (-1.2, [("VariMu", {"intensity": 0.2}), ("Mackity", {"input": 0.2}), ("Baxandall2", {"bass": 0.44,
        "treble": 0.58})]),
    "choir": (4.5, [("VariMu", {"intensity": 0.2}), ("Tube2", {"input": 1, "tube": 1}), ("Baxandall2",
        {"bass": 0.46, "treble": 0.6})]),
    "keys": (7.8, [("ButterComp2", {"compress": 0.5}), ("Mackity", {"input": 0.2}), ("Baxandall2",
        {"bass": 0.55, "treble": 0.58})]),
    "bass": (-2.0, [("VariMu", {"intensity": 0.25}), ("Mackity", {"input": 0.22}), ("Baxandall2", {"bass": 0.5,
        "treble": 0.62})]),
    "sub": (-0.4, [("ButterComp2", {"compress": 0.3}), ("Tube2", {"input": 1, "tube": 1}), ("Baxandall2",
        {"bass": 0.5, "treble": 0.5})]),
    "lead": (-5.3, [("ButterComp2", {"compress": 0.4}), ("Mackity", {"input": 0.2}), ("Baxandall2",
        {"bass": 0.6, "treble": 0.52})]),
    "kick": (4.6, [("ButterComp2", {"compress": 0.2}), ("Mackity", {"input": 0.22}), ("Baxandall2",
        {"bass": 0.54, "treble": 0.6})]),
    "snare": (4.9, [("ButterComp2", {"compress": 0.3}), ("Mackity", {"input": 0.25}), ("Baxandall2",
        {"bass": 0.58, "treble": 0.56})]),
    "hats": (2.7, [("ButterComp2", {"compress": 0.2}), ("Mackity", {"input": 0.18}), ("Baxandall2",
        {"bass": 0.5, "treble": 0.47})]),
    "texture": (2.0, [("VariMu", {"intensity": 0.2}), ("Tube2", {"input": 1, "tube": 0.7}), ("Baxandall2",
        {"bass": 0.5, "treble": 0.56})]),
}
# Both sets give every part the same loudness, so the two versions can be compared fairly.
FADERS: dict[str, dict[str, float]] = {
    "plain": {"pad": -4.2, "choir": -2.5, "keys": 2.8, "bass": -4.0, "sub": -4.4, "lead": -7.3, "texture": -6.0,
        "kick": 2.6, "snare": 0.9, "hats": -2.3, "space": 2.0, "master": 1.0},
    "strip": {"pad": -15.6, "choir": -16.9, "keys": -18.2, "bass": -15.9, "sub": -13.8, "lead": -16.0,
        "texture": -18.4, "kick": -9.7, "snare": -18.7, "hats": -14.3, "space": 1.9, "master": 1}}

FORM = {"schema_version": 1, "target_bars": 40, "sections": [
    {"id": "intro", "name": "Intro", "bars": 4, "energy": 0.3, "layers": [
        layer("pad", "pad"), layer("keys", "keys"), layer("texture", "choir")]},
    {"id": "verse", "name": "Verse", "bars": 8, "energy": 0.6, "layers": [
        layer(t, t) for t in ("pad", "keys", "bass", "kick", "hats")] + [layer("sub", "bass"), layer("snare",
        "snare", 5)]},
    {"id": "theme", "name": "Theme", "bars": 8, "energy": 0.8, "layers": [
        layer(t, t) for t in ("pad", "keys", "bass", "kick", "hats", "snare", "lead")] + [layer("sub", "bass")]},
    {"id": "break", "name": "Break", "bars": 4, "energy": 0.3, "layers": [
        layer("pad", "pad"), layer("choir", "choir"), layer("keys", "keys"), layer("texture", "choir")]},
    {"id": "peak", "name": "Peak", "bars": 12, "energy": 1.0, "layers": [
        layer(t, t) for t in ("pad", "choir", "keys", "bass", "kick", "hats", "snare")] + [
        layer("sub", "bass"), layer("lead", "lead-peak"), layer("texture", "choir")]},
    {"id": "outro", "name": "Outro", "bars": 4, "energy": 0.2, "layers": [layer("pad", "outro")]}]}


def build(folder: Path, uhe: Path, surge: Path, strip: bool = True, levels: dict | None = None) -> Project:
    project = Project.create(folder, edit.new_song("Undertow", bpm=84, bars=40, key="A minor"))
    song = copy.deepcopy(project.song)
    song["patterns"] = {name: pattern(bars, items) for name, bars, items in (
        ("pad", 8, pad()), ("choir", 8, choir()), ("keys", 8, keys()), ("bass", 8, bass()), ("lead", 8, LEAD),
        ("lead-peak", 8, PEAK), ("kick", 2, KICK), ("snare", 2, SNARE), ("hats", 2, HATS), ("outro", 4, OUTRO))}
    for p in song["patterns"].values():
        p["origin"] = {**p["origin"], "source": "examples/undertow.py"}
    faders = levels or FADERS["strip" if strip else "plain"]
    for name, (synth, preset, pan, send) in SOUNDS.items():
        patch = sorted(uhe.rglob(f"{synth}.data/Presets/**/{preset}.h2p"))[0]
        track = {"id": name, "name": name.capitalize(), "type": "instrument", "output": "master", "clips": [],
                 "instrument": edit.plugin_spec(project, synth, patch=patch, category="approved-library",
                                                license=f"Included with {synth}"),
                 "gain_db": faders.get(name, -12), "pan": pan,
                 "sends": [{"bus": "space", "level_db": send}] if send is not None else []}
        if strip and name in STRIPS:
            track["trim_db"], chain = STRIPS[name]
            track["inserts"] = [{"id": f"{name}-{effect.lower()}", **edit.airwindows_spec(project, effect, settings)}
                                for effect, settings in chain]
        song["tracks"].append(track)
    reverb = edit.plugin_spec(project, "Surge XT Effects", parameters=[
        {"id": 887087884, "value": 0.3666667}, {"id": 720135347, "value": 1.0}, {"id": 720135340, "value": 0.55}])
    song["buses"].insert(0, {"id": "space", "name": "Shared reverb", "output": "master",
                             "gain_db": faders.get("space", 0), "inserts": [{"id": "reverb", **reverb}]})
    song, _ = pulse.arrange(song, FORM, project.head["revision"])
    master = song["buses"][-1]
    master["trim_db"] = faders.get("master", 0)
    master["gain_db"] = -1
    master["inserts"] = [{"id": "glue", **edit.airwindows_spec(project, "ButterComp2", {"compress": 0.25})},
                         {"id": "limiter", **edit.airwindows_spec(project, "ADClip8", {"boost": 0.2})}]
    master["gain_automation"] = [{"tick": 0, "value": 0}, {"tick": 38 * BAR, "value": 0},
                                 {"tick": 39 * BAR, "value": -14}, {"tick": 40 * BAR - 60, "value": -144}]
    project.commit(song, "Write Undertow")
    return project


if __name__ == "__main__":
    arguments = [a for a in sys.argv[1:] if a != "--no-strip"]
    if len(arguments) != 3:
        sys.exit(__doc__)
    print(json.dumps({"created": str(build(*map(Path, arguments), strip="--no-strip" not in sys.argv).root)}))

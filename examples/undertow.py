"""Builds "Undertow": 40 original bars in A minor at 84 BPM, played by six free u-he synths.

    python examples/undertow.py NEW_PROJECT_FOLDER U-HE_FOLDER SURGE_FOLDER

U-HE_FOLDER is where the synths keep their data. Surge XT provides only the shared reverb.
Every note is written here by hand. Each main part is two or three layered synths through the
standard channel strip in cli_daw/production.py, which uses Airwindows Consolidated.
"""

import copy
import sys
from pathlib import Path

from midnight import layer, pattern

from cli_daw import edit, pulse
from cli_daw.production import pump, role_inserts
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

BELLS = [(at, length, pitch + 12, round(velocity * 0.8)) for at, length, pitch, velocity in PEAK]

# part: its role, level into the strip, level after it, reverb send, and layers of
# (synth, preset, level, pan). Two or three synths share each main part.
PARTS: dict[str, dict] = {
    "pad": {"role": "pad", "trim": -1.0, "gain": -17.5, "send": -9, "layers": {
        "pad-strings": ("TyrellN6", "OBX Strings", -1.2, -0.35), "pad-air": ("Zebralette3", "Fragility", -5.3, 0.35),
        "pad-body": ("ZebraCM", "Subtle Phazor Strings", -3.9, 0)}},
    "lead": {"role": "lead", "trim": -1.0, "gain": -15.3, "send": -8, "layers": {
        "lead-main": ("TyrellN6", "PWM Lead", -6.3, 0), "lead-edge": ("TyrellN6", "Sad Gli", -11.2, 0.35),
        "lead-bells": ("TripleCheese", "Soft Bells", 3.1, -0.45)}},
    "keys": {"role": "keys", "trim": -0.3, "gain": -18.1, "send": -10, "layers": {
        "keys-piano": ("TripleCheese", "Homesick Piano", 5.6, -0.4), "keys-glass": ("Zebralette3", "DX Bell Pianos", 3.6, 0.4)}},
    "bass": {"role": "bass", "trim": -1.1, "gain": -10.9, "send": None, "layers": {
        "bass-main": ("TyrellN6", "The Bull", -4.0, 0), "bass-sub": ("Podolski", "UH Long Bass", 0.9, 0),
        "bass-growl": ("TyrellN6", "Blood Pressure Bass", -6.9, 0)}},
    "choir": {"role": "texture", "trim": 0.7, "gain": -19.5, "send": -6, "layers": {
        "choir-glass": ("ZebraCM", "Frosted Glass", 4.7, 0), "choir-swell": ("Zebralette3", "Spectral Swell", 0.6, 0)}},
    "kick": {"role": "kick", "trim": 0.0, "gain": -7.0, "send": None, "layers": {"kick-main": ("BazilleCM", "Airy Kick", 4.6, 0)}},
    "snare": {"role": "snare", "trim": -0.1, "gain": -16.4, "send": -12, "layers": {
        "snare-crack": ("Zebralette3", "Splash Snare", 4.0, 0.05), "snare-body": ("ZebraCM", "Acoustic Snare", 5.3, 0)}},
    "hats": {"role": "hats", "trim": 4.0, "gain": -19.4, "send": -18, "layers": {
        "hats-main": ("Zebralette3", "Cym High Hat", 4.6, -0.2)}}}
REVERB_GAIN = 4.2
# Slow left-right movement: (bars for one full sweep, how far)
DRIFT = {"choir": (8, 0.35), "lead-bells": (4, 0.6), "pad-air": (16, 0.6)}


def parts(*names: str, **enter: int) -> list[dict]:
    """Every layer of a part plays the same notes."""
    found = []
    for name in names:
        part, _, notes = name.partition("=")
        for track in PARTS[part]["layers"]:
            wanted = notes or part
            if track == "lead-bells":
                if wanted != "lead-peak":
                    continue  # saved for the peak, an octave up
                wanted = "bells"
            found.append(layer(track, wanted, enter.get(part, 1)))
    return found


FORM = {"schema_version": 1, "target_bars": 40, "sections": [
    {"id": "intro", "name": "Intro", "bars": 4, "energy": 0.3, "layers": parts("pad", "keys", "choir")},
    {"id": "verse", "name": "Verse", "bars": 8, "energy": 0.6,
     "layers": parts("pad", "keys", "bass", "kick", "hats", "snare", snare=5)},
    {"id": "theme", "name": "Theme", "bars": 8, "energy": 0.8,
     "layers": parts("pad", "keys", "bass", "kick", "hats", "snare", "lead")},
    {"id": "break", "name": "Break", "bars": 4, "energy": 0.3, "layers": parts("pad", "choir", "keys")},
    {"id": "peak", "name": "Peak", "bars": 12, "energy": 1.0,
     "layers": parts("pad", "choir", "keys", "bass", "kick", "hats", "snare", "lead=lead-peak")},
    {"id": "outro", "name": "Outro", "bars": 4, "energy": 0.2, "layers": parts("pad=outro")}]}


def drift(center: float, bars: int, depth: float) -> list[dict]:
    points = []
    for i, bar in enumerate(range(0, 41, bars // 4)):
        points.append({"tick": bar * BAR, "value": round(max(-1, min(1, center + depth * (0, 1, 0, -1)[i % 4])), 3)})
    return points


def build(folder: Path, uhe: Path, surge: Path) -> Project:
    project = Project.create(folder, edit.new_song("Undertow", bpm=84, bars=40, key="A minor"))
    song = copy.deepcopy(project.song)
    song["patterns"] = {name: pattern(bars, items) for name, bars, items in (
        ("pad", 8, pad()), ("choir", 8, choir()), ("keys", 8, keys()), ("bass", 8, bass()), ("lead", 8, LEAD),
        ("lead-peak", 8, PEAK), ("bells", 8, BELLS), ("kick", 2, KICK), ("snare", 2, SNARE), ("hats", 2, HATS),
        ("outro", 4, OUTRO))}
    for p in song["patterns"].values():
        p["origin"] = {**p["origin"], "source": "examples/undertow.py"}
    master, buses = song["buses"][-1], []
    for name, part in PARTS.items():
        for track, (synth, preset, gain, pan) in part["layers"].items():
            patch = sorted(uhe.rglob(f"{synth}.data/Presets/**/{preset}.h2p"))[0]
            instrument = edit.plugin_spec(project, synth, patch=patch, category="approved-library",
                                          license=f"Included with {synth}")
            song["tracks"].append({"id": track, "name": track, "type": "instrument", "output": f"{name}-bus",
                                   "clips": [], "instrument": instrument, "gain_db": gain, "pan": pan})
            if track in DRIFT:
                song["tracks"][-1]["pan_automation"] = drift(0, *DRIFT[track])
        bus = {"id": f"{name}-bus", "name": f"{name.capitalize()} group", "output": "master", "trim_db": part["trim"],
               "gain_db": part["gain"], "inserts": role_inserts(project, name, part["role"])}
        if part["send"] is not None:
            bus["sends"] = [{"bus": "space", "level_db": part["send"]}]
        if name in DRIFT:
            bus["pan_automation"] = drift(0, *DRIFT[name])
        buses.append(bus)
    reverb = edit.plugin_spec(project, "Surge XT Effects", parameters=[
        {"id": 887087884, "value": 0.3666667}, {"id": 720135347, "value": 1.0}, {"id": 720135340, "value": 0.55}])
    song["buses"] = [*buses, {"id": "space", "name": "Shared reverb", "output": "master", "gain_db": REVERB_GAIN,
                              "inserts": [{"id": "reverb", **reverb}]}, master]
    song, _ = pulse.arrange(song, FORM, project.head["revision"])
    pump(song, "bass-bus")  # a slow song: the bass rises in a straight line across each bar
    master = song["buses"][-1]
    master["trim_db"], master["gain_db"] = 1, -1
    master["inserts"] = [{"id": "glue", **edit.airwindows_spec(project, "ButterComp2", {"compress": 0.25})},
                         {"id": "limiter", **edit.airwindows_spec(project, "ADClip8", {"boost": 0.2})}]
    master["gain_automation"] = [{"tick": 0, "value": 0}, {"tick": 38 * BAR, "value": 0},
                                 {"tick": 39 * BAR, "value": -14}, {"tick": 40 * BAR - 60, "value": -144}]
    project.commit(song, "Write Undertow")
    return project


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    print(f"Created {build(*map(Path, sys.argv[1:])).root}")

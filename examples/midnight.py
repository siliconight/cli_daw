"""Builds "Midnight": 48 original bars in D minor at 64 BPM, played by Surge XT.

    python examples/midnight.py NEW_PROJECT_FOLDER SURGE_FOLDER

SURGE_FOLDER is where 'daw setup' installed Surge XT. Every note, and the noise loop, is
written here by hand. Then export it with: daw bounce NEW_PROJECT_FOLDER --stems --midi
"""

import copy
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

from cli_daw import edit, pulse
from cli_daw.project import Project

BEAT, BAR = 960, 3840
MINE = {"category": "user-authored", "source": "examples/midnight.py", "license": "Same as this repository"}

# (chord, bass note) for each bar of the eight-bar progression.
CHORDS = [([53, 57, 60, 64], 38), ([53, 57, 60, 62], 34), ([52, 55, 57, 60], 41), ([52, 55, 60, 62], 36),
          ([50, 53, 57, 58], 43), ([50, 53, 57, 60], 33), ([50, 53, 57, 64], 34), ([50, 52, 55, 57], 33)]


def notes(*items):
    """(beat from the start of the pattern, length in beats, pitch, velocity)"""
    return [{"tick": round(b * BEAT), "duration": round(n * BEAT), "pitch": p, "velocity": v} for b, n, p, v in items]


def pattern(bars, items):
    return {"length_ticks": bars * BAR, "notes": notes(*sorted(items)), "origin": MINE}


def pad():
    items = []
    for bar, (chord, _) in enumerate(CHORDS[:7]):
        items += [(bar * 4 + i * 0.02, 3.95, p, 60 + 4 * i) for i, p in enumerate(chord)]
    # The last bar resolves from the suspended fourth to the third.
    items += [(28 + i * 0.02, 1.95, p, 62) for i, p in enumerate((50, 52, 55, 57))]
    return items + [(30 + i * 0.02, 1.95, p, 58) for i, p in enumerate((49, 52, 55, 57))]


def keys():
    items = []
    for bar, (chord, _) in enumerate(CHORDS):
        top = [p + 12 for p in chord]
        if bar == 7:
            top[0] = 61
        for beat, step, velocity in ((0, 0, 66), (0.51, 2, 48), (1.02, 3, 58), (1.76, 1, 44), (2.51, 2, 56), (3.27, 3, 46)):
            items.append((bar * 4 + beat, 0.9, top[step], velocity + (bar % 2) * 3))
    return items


def bass():
    items = []
    for bar, (_, root) in enumerate(CHORDS):
        items += [(bar * 4, 2.3, root, 84), (bar * 4 + 2.5, 1.0, root, 70)]
        if bar % 2:
            items.append((bar * 4 + 3.5, 0.45, root + 7, 62))
    return items


MELODY = [(0, 1, 69, 66), (1, 1.4, 74, 78), (2.5, 1.4, 76, 70), (4, 2, 77, 84), (6, 1, 76, 72), (7, 0.9, 74, 66),
          (8, 3, 72, 74), (14, 0.9, 67, 60), (15, 0.9, 72, 66), (16, 1, 70, 70), (17, 1.4, 74, 78), (18.5, 1.4, 77, 80),
          (20, 2, 76, 80), (22, 1, 74, 68), (23, 0.9, 69, 62), (24, 3, 74, 74), (30, 0.9, 73, 64), (31, 0.9, 76, 60)]
# The same tune with a higher, busier answer in its second half.
PEAK = [*MELODY[:9], (16, 1, 74, 78), (17, 1.4, 77, 84), (18.5, 1.4, 79, 86), (20, 1.5, 81, 92), (21.5, 0.5, 79, 78),
        (22, 1, 77, 78), (23, 0.9, 76, 72), (24, 1.5, 77, 82), (25.5, 0.5, 76, 70), (26, 1.8, 74, 74), (28, 1.8, 76, 76),
        (30, 0.9, 73, 70), (31, 0.9, 69, 62)]
KICK = [(0, 0.3, 36, 100), (2.5, 0.3, 36, 78), (4, 0.3, 36, 98), (5.75, 0.3, 36, 62), (6.5, 0.3, 36, 84)]
SNARE = [(1, 0.2, 60, 78), (3, 0.2, 60, 84), (5, 0.2, 60, 76), (7, 0.2, 60, 86), (7.76, 0.1, 60, 40)]


def outro():
    items = [(i * 0.03, 7.9, p, 58) for i, p in enumerate(CHORDS[0][0])]
    items += [(8 + i * 0.03, 3.9, p, 54) for i, p in enumerate(CHORDS[1][0])]
    return items + [(12 + i * 0.05, 1.6, p, 50) for i, p in enumerate((50, 57, 60, 64))]


def noise_loop(path, rate=48000):
    """One bar of soft, slightly swung brushes, made from seeded noise."""
    rng, frames = np.random.default_rng(64), rate * 60 * 4 // 64
    audio = np.zeros(frames)
    for i, level in enumerate((0.5, 0.25, 0.8, 0.3, 0.55, 0.25, 0.9, 0.4)):
        at = int((i * 0.5 + (0.06 if i % 2 else 0)) * rate * 60 / 64)
        burst = np.diff(rng.normal(size=6001), prepend=0)[:6000] * np.exp(-np.arange(6000) / 900) * level * 0.09
        burst[:48] *= np.linspace(0, 1, 48)
        audio[at:at + 6000] += burst[:frames - at]
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())


# track: (patch, fader, pan, level sent to the reverb)
SOUNDS = {
    "pad": ("Pads/MKS-70 Warm Pad", -7, 0, -8), "keys": ("Keys/Soft Suitcase", -1, -0.25, -10),
    "bass": ("Basses/Mellow", -10, 0, None), "melody": ("Plucks/Fantasy Bell", 0, 0.2, -6),
    "kick": ("Percussion/Kick 909ish", -3, 0, None), "snare": ("Percussion/Drum One", 1, 0.08, -9)}


def layer(track, name, enter=1, leave=None):
    return {"track": track, "pattern": name, "enter_bar": enter, **({"exit_bar": leave} if leave else {})}


FORM = {"schema_version": 1, "target_bars": 48, "sections": [
    {"id": "intro", "name": "Intro", "bars": 8, "energy": 0.2, "layers": [layer("pad", "pad"), layer("keys", "keys", 5)]},
    {"id": "development", "name": "Development", "bars": 16, "energy": 0.5, "layers": [
        layer("pad", "pad"), layer("keys", "keys"), layer("bass", "bass"), layer("kick", "kick", 5),
        layer("snare", "snare", 9), layer("melody", "melody", 9)]},
    {"id": "peak", "name": "Peak", "bars": 12, "energy": 0.9, "layers": [
        layer("pad", "pad"), layer("keys", "keys"), layer("bass", "bass"), layer("kick", "kick"),
        layer("snare", "snare"), layer("melody", "melody-peak")]},
    {"id": "release", "name": "Release", "bars": 8, "energy": 0.4, "layers": [
        layer("pad", "pad"), layer("keys", "keys"), layer("bass", "bass"), layer("kick", "kick", 1, 4)]},
    {"id": "outro", "name": "Outro", "bars": 4, "energy": 0.1, "layers": [layer("pad", "outro")]}]}


def build(folder: Path, surge: Path) -> Project:
    project = Project.create(folder, edit.new_song("Midnight", bpm=64, bars=48, key="D minor"))
    song = copy.deepcopy(project.song)
    song["patterns"] = {"pad": pattern(8, pad()), "keys": pattern(8, keys()), "bass": pattern(8, bass()),
                        "melody": pattern(8, MELODY), "melody-peak": pattern(8, PEAK), "kick": pattern(2, KICK),
                        "snare": pattern(2, SNARE), "outro": pattern(4, outro())}
    patches = next(surge.rglob("patches_factory"))
    for name, (patch, gain, pan, send) in SOUNDS.items():
        song["tracks"].append({
            "id": name, "name": name.capitalize(), "type": "instrument", "output": "master", "clips": [],
            "instrument": edit.plugin_spec(project, "Surge XT", patch=patches / f"{patch}.fxp"),
            "gain_db": gain, "pan": pan,
            "sends": [{"bus": "space", "level_db": send}] if send is not None else []})
    # Reverb 2, fully wet, with a decay of about five seconds.
    reverb = edit.plugin_spec(project, "Surge XT Effects", parameters=[
        {"id": 887087884, "value": 0.3666667}, {"id": 720135347, "value": 1.0}, {"id": 720135340, "value": 0.63}])
    song["buses"].insert(0, {"id": "space", "name": "Shared reverb", "output": "master", "gain_db": 7,
                             "inserts": [{"id": "reverb", **reverb}]})
    song, _ = pulse.arrange(song, FORM, project.head["revision"])
    song["tracks"].append({"id": "brushes", "name": "Brushes", "type": "audio", "output": "master", "clips": [],
                           "gain_db": 1, "pan": -0.12, "sends": [{"bus": "space", "level_db": -14}]})
    with tempfile.TemporaryDirectory() as temporary:
        loop = Path(temporary) / "brushes.wav"
        noise_loop(loop)
        for bar in range(13, 41):
            edit.add_audio(project, song, song["tracks"][-1], loop, (bar - 1) * BAR, MINE)
    pad_track, master = song["tracks"][0], song["buses"][-1]
    pad_track["gain_automation"] = [{"tick": 0, "value": -14}, {"tick": 3 * BAR, "value": 0},
                                    {"tick": 8 * BAR, "value": -2},
                                    {"tick": 20 * BAR, "value": -2}, {"tick": 24 * BAR, "value": 1.5},
                                    {"tick": 36 * BAR, "value": 1.5}, {"tick": 38 * BAR, "value": -1}]
    song["tracks"][3]["gain_automation"] = [{"tick": 0, "value": -2, "step": True}, {"tick": 24 * BAR, "value": 1.5}]
    master["gain_db"] = -4
    master["gain_automation"] = [{"tick": 0, "value": 0}, {"tick": 46 * BAR + 2 * BEAT, "value": 0},
                                 {"tick": 47 * BAR + 2 * BEAT, "value": -18}, {"tick": 48 * BAR - 60, "value": -144}]
    pulse.define_loop(song, "Peak loop", 24 * BAR, 32 * BAR)
    project.commit(song, "Write Midnight")
    return project


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    print(f"Created {build(Path(sys.argv[1]), Path(sys.argv[2])).root}")

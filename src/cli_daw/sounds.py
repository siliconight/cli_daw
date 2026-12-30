"""The sound library: which presets are installed, what they sound like, and which one fits.

Tags come from two places, and both are kept: what the preset's maker wrote, and what we
measured by playing it through the real synth. Tags describe a sound. They cannot prove a mood.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import re
import tempfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import mido
import numpy as np

from . import brief, meter, obxf, recorded, riffs, sfizz, surge, uhe, vcse
from .catalog import Catalog
from .errors import BLOCKED, DawError
from .files import app_home, save_own_json, sha256

VERSION = 1
Sound = dict[str, Any]
ROLES = ("pad", "texture", "keys", "lead", "bass", "kick", "snare", "hat", "perc")
DRUMS = ("kick", "snare", "hat", "perc")

# What each u-he category is good for. Anything rhythmic plays its own pattern, so it is left out.
CATEGORIES = {
    "Pads": ("pad",), "Pads:Soundscape": ("texture",), "Pads:Drones": ("texture",), "Pads:Evolving": ("pad", "texture"),
    "Pads:Airy": ("pad", "texture"), "Pads:Rhythmic": (), "FX:Ambient": ("texture",),
    "Keys:Piano": ("keys",), "Keys:Plucks": ("keys",), "Keys:Bells": ("keys",), "Keys:Mallets": ("keys",),
    "Keys:Guitars": ("keys",), "Keys:Synth": ("keys",), "Keys:Analogue": ("keys",), "Keys:Digital": ("keys",),
    "Keys:Strings": ("pad",), "Keys:Vocal": ("pad",), "Leads": ("lead",), "Leads:Rhythmic": (),
    "Bass": ("bass",), "Bass:Rhythmic": (), "Bass:FX Bass": (),
    "Drums:Kicks": ("kick",), "Drums:Snares": ("snare",), "Drums:Claps": ("snare",),
    "Drums:Percussion": ("perc",), "Drums:Metal": ("perc",), "Drums:Toms": ("perc",)}
SURGE_FOLDERS = {"Pads": ("pad",), "Leads": ("lead",), "Basses": ("bass",), "Keys": ("keys",), "Plucks": ("keys",),
                 "Winds": ("lead",), "Drums": ("drum",), "Percussion": ("drum",)}
OBXF_FOLDERS = {**SURGE_FOLDERS, "Brass": ("lead", "pad"), "Strings": ("pad",), "Voices": ("pad",), "Organs": ("keys", "pad"),
                "Bells": ("keys",), "Mallets": ("keys",), "Guitars": ("keys",), "Soundscapes": ("texture",),
                "Atmospheres": ("texture",)}  # its imitations of real instruments are left out
DRUM_WORDS = (("hat", r"hat|\bhh\b"), ("kick", r"kick|\bbd\b"), ("snare", r"snare|clap|\bsd\b|rim"),
              ("perc", r"perc|shaker|clave|tom\b|bongo|conga|tamb|wood|cowbell|tick|block"))
CHARACTERS = {"synthetic", "bright", "moving", "soft", "phat", "clean", "dirty", "dark", "thin", "natural",
              "aggressive", "constant"}

# Moods and styles, as tags to look for (positive) or avoid (negative). These are preferences.
WORDS: dict[str, dict[str, float]] = {
    "melancholic": {"dark": 1, "soft": 1, "moving": 0.5, "natural": 0.5, "bright": -0.6, "aggressive": -1},
    "nostalgic": {"soft": 0.7, "analogue": 1, "strings": 0.7, "phat": 0.4, "digital": -0.4, "aggressive": -0.8},
    "hopeful": {"bright": 0.8, "soft": 0.6, "clean": 0.8, "dark": -0.7, "aggressive": -0.7},
    "serene": {"soft": 1, "clean": 0.8, "airy": 0.8, "aggressive": -1, "dirty": -0.8, "bright": -0.2},
    "unsettling": {"dark": 0.8, "moving": 0.8, "dirty": 0.7, "drones": 0.8, "clean": -0.5},
    "tense": {"dark": 0.7, "aggressive": 0.6, "dirty": 0.6, "soft": -0.4},
    "dark": {"dark": 1.2, "phat": 0.3, "bright": -1},
    "warm": {"phat": 0.8, "soft": 0.8, "analogue": 0.8, "thin": -0.8, "bright": -0.3},
    "bright": {"bright": 1.2, "dark": -1}, "cold": {"thin": 0.6, "digital": 0.8, "clean": 0.5, "phat": -0.5},
    "gritty": {"dirty": 1.2, "aggressive": 0.4, "clean": -0.8}, "dreamy": {"soft": 1, "moving": 0.8, "airy": 0.9},
    "energetic": {"bright": 0.7, "aggressive": 0.6, "phat": 0.5, "soft": -0.4},
    "aggressive": {"aggressive": 1.2, "dirty": 0.6, "soft": -0.8},
}


def index_path() -> Path:
    return app_home() / "sounds.json"


def _tag_lines(text: str, key: str) -> list[str]:
    found = re.search(key + r":\s*\n'([^'\n]*)'", text)
    return [w.strip()[:40] for w in found[1].replace("\\r\\n", ",").split(",") if w.strip()] if found else []


def _drum(name: str) -> tuple[str, ...]:
    return next(((role,) for role, words in DRUM_WORDS if re.search(words, name.lower())), ())


def plays_itself(name: str) -> bool:
    """True if the name says the preset plays a pattern or chord of its own."""
    return bool(re.search(r"\b(arp|arpeggiat\w*|seq|sequen\w*|loop|groove|beats?|riff|chords?)\b", name, re.I))


def describe(path: Path) -> Sound | None:
    """What a preset file says about itself. None if it is not a playable single sound."""
    if path.suffix.lower() == vcse.SUFFIX:
        return vcse.describe(path)
    with path.open("rb") as f:
        head = f.read(16384)
    if plays_itself(path.stem):
        return None  # plays a pattern of its own
    if path.suffix.lower() == ".h2p":
        note, _, rest = head.decode("latin-1").partition("*/")
        made_for = re.search(r"^#AM=(\w+)", rest, re.M)
        if not made_for or made_for[1] not in uhe.SYNTHS:
            return None
        categories, features = _tag_lines(note, "Categories"), _tag_lines(note, "Features")
        if any(c.startswith(("Seq+Arp", "Other")) for c in categories) or {"BPM", "Chord"} & set(features):
            return None
        roles: list[str] = []
        for c in categories:
            fits = CATEGORIES.get(c, CATEGORIES.get(c.split(":")[0], ()))
            roles += _drum(path.stem) or fits if c.startswith("Drums") else fits
        words = _tag_lines(note, "Character") + features + [c.split(":")[1] for c in categories if ":" in c]
        return {"synth": made_for[1], "name": path.stem, "roles": sorted(set(roles)),
                "tags": sorted({w.lower() for w in words})}
    if obxf.is_patch(head):
        patch = obxf.program(path)
        license, folder = obxf.license(patch), path.parent.name
        fits = OBXF_FOLDERS.get(folder, ())
        if fits == ("drum",):
            fits = _drum(path.stem)
        words = [w for w in re.findall(r"[a-z]+", path.stem.lower()) if w in CHARACTERS]
        tags = {*words, "analogue", folder.lower(), "poly" if obxf.notes_at_once(patch) >= 4 else "mono"}
        return {"synth": obxf.PLUGIN_NAME, "name": path.stem, "roles": sorted(fits), "tags": sorted(tags),
                "license": license} if license else None
    if path.suffix.lower() == ".fxp":
        fits = SURGE_FOLDERS.get(path.parent.name, ())
        if fits == ("drum",):
            fits = _drum(path.stem)
        words = [w for w in re.findall(r"[a-z]+", path.stem.lower()) if w in CHARACTERS]
        return {"synth": surge.PLUGIN_NAME, "name": path.stem, "roles": sorted(fits), "tags": sorted(set(words))}
    return None


def wheel_adds_vibrato(sound: Sound) -> bool:
    """Whether the maker says the mod wheel is vibrato. Other wheels are left alone."""
    try:
        with open(sound["file"], "rb") as f:
            note = f.read(16384).decode("latin-1").partition("*/")[0]
    except OSError:
        return False
    return bool(re.search(r"\b(MW|ModW|Mod ?Wheel)\s*[=-]\s*vibrato\b", note, re.I))


VIBRATO, OPENING = 24, 5  # how far songs go: cents to each side, and dB of extra highs


def wheel(sound: Sound) -> float | None:
    """How much of the usual wheel movement suits this sound. None if the wheel is not proven to do something musical."""
    if "plays" not in sound:
        return 1.0 if wheel_adds_vibrato(sound) else None
    turned = sound["plays"].get("wheel", {})
    if turned.get("does") == "vibrato":
        return round(min(1.0, VIBRATO / turned["cents"]), 2)
    return round(min(1.0, OPENING / turned["db"]), 2) if turned.get("does") == "brighter" else None


def bowed(sound: Sound) -> bool:
    """Whether these are recorded strings that hold their notes."""
    return sound["synth"] == "Recorded strings" and not sound["name"].endswith((", plucked", ", short"))


def steel(sound: Sound) -> bool:
    """Whether this is a recorded guitar whose pick can be heard."""
    return "recorded" in sound and sound["name"] in ("Archtop guitar", "Steel guitar")


def mono(sound: Sound) -> bool:
    """Whether a synth sound plays one note at a time. What it did when it was tried comes first.
    Without that, and unless its maker is clear about it, it is treated as if it does."""
    if "recorded" in sound:
        return False
    tried = sound.get("plays", {})
    if tried.get("joins") or tried.get("stacks"):
        return bool(tried.get("joins"))
    tags = set(sound["tags"])
    if sound["synth"] != surge.PLUGIN_NAME:
        return "poly" not in tags or "mono" in tags
    try:
        text = Path(sound["file"]).read_bytes().decode("latin-1")
    except OSError:
        return True
    def setting(name: str) -> str:
        found = re.search(rf'<{name} type="\d" value="(-?\d+)"', text)
        return found[1] if found else "0"
    scenes = ["ab"[setting("scene_active") == "1"]] if setting("scenemode") == "0" else ["a", "b"]
    return any(setting(f"{s}_polymode") != "0" for s in scenes)


WRITTEN = {"kick": 36, "snare": 60, "hat": 60, "perc": 60}  # the key the composer writes for each drum
PITCH = {"bass": (38,), "lead": (74,), "keys": (69,), "pad": (53, 57, 60, 64), "texture": (57, 64)}
_PPQ, _SECONDS = 1000, {"pad": 4.0, "texture": 4.0, "kick": 1.2, "snare": 1.2, "hat": 1.2, "perc": 1.2}


# How much of a drum may sit on one tone (holds_a_note) before it plays a note of its own against the music.
SINGS = {"kick": 0.25, "snare": 0.35, "hat": 0.5, "perc": 0.35}


def _fixture(role: str, path: Path, notes: tuple[int, ...] = ()) -> None:
    """A loud note or chord, then a quiet one. Drums get two hits. 1 tick is 1 ms at 60 BPM."""
    drum, slow = role in DRUMS, role in ("pad", "texture")
    first, second, end = (0, 600, 100) if drum else (0, 2800, 2200) if slow else (0, 1500, 1000)
    notes = notes or PITCH.get(role) or (WRITTEN[role],)
    events = [(at + (length if off else 0), off, p, v) for at, length, v in ((first, end, 100), (second, end // 3, 50))
              for p in notes for off in (0, 1)]
    track, now = mido.MidiTrack([mido.MetaMessage("set_tempo", tempo=1_000_000)]), 0
    for at, off, p, v in sorted(events, key=lambda e: (e[0], -e[1])):
        track.append(mido.Message("note_off" if off else "note_on", note=p, velocity=0 if off else v, time=at - now))
        now = at
    file = mido.MidiFile(ticks_per_beat=_PPQ)
    file.tracks.append(track)
    file.save(path)


def analyze(audio: np.ndarray, role: str, rate: int = 48000, notes: tuple[int, ...] = ()) -> dict[str, Any]:
    """`notes` are the pitches that should be heard. Level, attack, sustain, tone, width, tuning and velocity response of the fixture."""
    drum, slow = role in DRUMS, role in ("pad", "texture")
    first, second, held = (0, 0.6, 0.5) if drum else (0, 2.8, 2.2) if slow else (0, 1.5, 1.0)
    body = audio[int(first * rate):int((first + held) * rate)]
    step = rate // 100
    envelope = np.sqrt((body[:len(body) // step * step].reshape(-1, step, 2) ** 2).mean((1, 2)))
    top = envelope.max() + 1e-9
    attack = int(np.argmax(envelope >= 0.7 * top)) * 10
    after = audio[int((first + held + 0.15) * rate):int((first + held + 0.25) * rate)]
    soft = audio[int(second * rate):int((second + held / 3) * rate)]
    hard = audio[int(first * rate):int((first + held / 3) * rate)]
    result = {"lufs": round(meter.loudness(body), 1), "peak": round(20 * math.log10(np.abs(audio).max() + 1e-9), 1),
              "attack_ms": attack, "bands": meter.bands(body), "width": meter.width(body),
              "sustain": round(20 * math.log10((envelope[-max(3, len(envelope) // 8):].mean() + 1e-9) / top), 1),
              "release": round(20 * math.log10((np.sqrt((after**2).mean()) + 1e-9) / top), 1),
              "velocity": round(meter.db((hard**2).mean()) - meter.db((soft**2).mean()), 1)}
    if drum:
        result["sings"] = holds_a_note(body, rate)
    else:
        result["moves"] = _moves(body, rate)
        result["tuned"] = in_tune(body, notes or PITCH[role], rate)
    return result


def holds_a_note(hit: np.ndarray, rate: int = 48000) -> float:
    """0 to 1: how much of a hit lies within a semitone of its strongest tone. A short, falling or rough sound spreads
    out and gives the ear no note to name. A steady tone sings, and argues with the bass and the chords."""
    size, start = 1 << 17, int(np.abs(hit).max(1).argmax()) + rate // 50  # the front of a hit is noise; what follows can sing
    if (hit[start:]**2).sum() < 0.03 * (hit**2).sum():  # nothing worth hearing follows
        start = 0
    hit = hit[start:]
    power, freq = (np.abs(np.fft.rfft(hit, size, axis=0)) ** 2).sum(1), np.fft.rfftfreq(size, 1 / rate)
    power = power * (freq > 25) * freq**2 / (freq**2 + 200**2)  # the ear hears a low tone less than a high one
    total = np.concatenate([[0], np.cumsum(power)])
    middle = np.arange(np.searchsorted(freq, 35), np.searchsorted(freq, 8000))
    low, high = np.searchsorted(freq, freq[middle] / 2 ** (1 / 12)), np.searchsorted(freq, freq[middle] * 2 ** (1 / 12))
    return round(float((total[high] - total[low]).max() / (total[-1] + 1e-15)), 2)


def in_tune(body: np.ndarray, pitches: tuple[int, ...], rate: int = 48000, *, below: bool = False) -> float:
    """0 to 1: how much of the sound belongs to the notes that were asked for, or to one of their octaves below.
    `below` also counts every overtone of a sound that is itself an octave lower."""
    size = 1 << 18
    mono = body.sum(1) * np.hanning(len(body))
    power, freq = np.abs(np.fft.rfft(mono, size)) ** 2, np.fft.rfftfreq(size, 1 / rate)
    most = 40 if below else 16
    near, blur = np.zeros(len(freq), bool), 2 * rate / len(body)  # a short note cannot be told apart more finely than this
    for pitch in pitches:
        for root in (440 * 2 ** ((pitch - 69) / 12) * m for m in (0.25, 0.5, 1)):
            partials = np.maximum(1, np.round(freq / root))
            close = np.abs(1200 * np.log2(np.maximum(freq, 1) / (root * partials))) < 40
            if len(body) < rate:
                close |= np.abs(freq - root * partials) < blur
            near |= close & (partials <= (most if root * (2.02 if below else 1.01) > 440 * 2 ** ((pitch - 69) / 12) else 1))
    heard = freq > 25
    return round(float(power[near & heard].sum() / (power[heard].sum() + 1e-15)), 2)


def off_pitch(body: np.ndarray, pitch: int, rate: int = 48000) -> tuple[int, int]:
    """How many cents a note is above or below its key, and how many octaves above it the sound begins (9: no octave of it is heard)."""
    size = 1 << 18
    power, freq, votes = np.abs(np.fft.rfft(body.sum(1) * np.hanning(len(body)), size)) ** 2, np.fft.rfftfreq(size, 1 / rate), []
    for octave in range(4):
        wanted = 440 * 2 ** ((pitch - 69) / 12 + octave)
        near = np.flatnonzero(np.abs(np.log2(np.maximum(freq, 1) / wanted)) < 0.75 / 12)
        if wanted < 9000 and len(near):
            peak = near[np.argmax(power[near])]
            votes.append((float(power[peak]), 1200 * np.log2(freq[peak] / wanted)))
    most, total = float(power[freq > 25].max()), sum(p for p, _ in votes)
    if total <= 0:
        return 0, 0
    return round(sum(p * c for p, c in votes) / total), next((i for i, (p, _) in enumerate(votes) if p > most * 10 ** -3.5), 9)


def _moves(body: np.ndarray, rate: int) -> float:
    """How much the tone changes while a note is held, in dB. A plain, unmoving wave is near 0."""
    size = rate // 10
    mono = body[int(0.3 * rate):].sum(1)
    if len(mono) < size * 3:
        return 0.0
    frames = np.lib.stride_tricks.sliding_window_view(mono, size)[::size // 2] * np.hanning(size)
    power, freq = np.abs(np.fft.rfft(frames)) ** 2, np.fft.rfftfreq(size, 1 / rate)
    edges = [(60, 200), (200, 600), (600, 1500), (1500, 4000), (4000, 12000)]
    bands = np.stack([power[:, (freq >= a) & (freq < b)].sum(1) for a, b in edges], 1) + 1e-12
    share = 10 * np.log10(bands / bands.sum(1, keepdims=True))  # the tone, whatever the level does
    heard = share.mean(0) > -30
    return round(float(share[:, heard].std(0).mean()), 2)


def quality(sound: Sound) -> float:
    """0 to 1: how much life the sound itself holds. For a recording: how many levels of force and takes were
    recorded, and how far each note is stretched. For a synth: whether its tone moves and answers to force."""
    drum = "note" in sound
    if (depth := sound.get("depth")) and not (drum and "analogue" in sound["tags"]):  # a drum machine never varied
        force, takes = min(1, (depth["layers"] - 1) / 2), min(1, depth["takes"] - 1)
        stretched = 0 if drum else min(1, max(0, depth["apart"] - 2) / 5)
        return round(0.5 * force + (0.5 * takes if drum else 0.2 * takes + 0.3 * (1 - stretched)), 3)
    if "recorded" in sound or "moves" not in sound["m"]:
        return 0.5  # a drum synth, or not known yet
    return round(0.6 * min(1, sound["m"]["moves"] / 2.5) + 0.4 * min(1, max(0, sound["m"]["velocity"]) / 10), 3)


# A synth that poses as a real instrument is what makes a song sound like a cheap keyboard. Real instruments are played by
# recordings, and synths only play what is a synth's own. Synth brass, string machines and electronic drums are such sounds.
POSING = re.compile(
    r"\b(?:e\.? ?pianos?|pianos?|ep|cp seventy|honky tonk|guitars?|guitary|banjo|mandolin|sitar|koto|marimba|xylophone|vibraphone|glockenspiel|celesta|kalimba"
    r"|harps?|harpsi|harpkies|harpsichord|arpsichord|clavinet|clav|accordion|harmonica|steel drums|pizzi(?:cato)?|(?:(?:alto|tenor|soprano|baritone) )?sax(?:ophone)?"
    r"|oboe|clarinet|english horn|piccolo|flutes?|recorders?|bassoon|trumpets?|trombones?|tuba|euphonium|french horns?|horn section|reed horns|vuvuzela"
    r"|violins?|violas?|violord|cellos?|(?:double|acoustic|electric|slap|picked|fretless) bass|(?:marcato|attack|fast|high|low|tremolo) strings|string section"
    r"|choir|(?:church|percussive|rotary) organ|organ flutes|tonewheels|congas?|bongos?|tambourine|shaker|cowbell|(?:brush|marching) snare|snare roll)\b", re.I)


def poses(sound: Sound) -> bool:
    return "recorded" not in sound and sound["synth"] != vcse.PLUGIN_NAME and bool(POSING.search(sound["name"].replace("_", " ")))


def mellow(m: dict[str, Any]) -> float:
    """0 to 1: how little a sound holds above 2 kHz. Every melody and keyboard sound of our synth that its owner picked is mellow, and most others are not."""
    return min(1.0, max(0.0, (-10 - max(m["bands"][3], m["bands"][4])) / 18))


OUT_OF_TUNE = "not in tune with the notes played"


def lower(sound: Sound, role: str) -> int:
    """How many semitones below the key a sound is heard. It has to be played that much higher."""
    return sound.get("lower", {}).get(role, 0)


SPEAKS = 150  # ms. A bass that needs longer than this can only play held notes


def problem(role: str, m: dict[str, Any]) -> str | None:
    """Why a sound cannot be used for this role, or None if it can."""
    if m["lufs"] < -46:
        return "almost silent"
    if m.get("tuned", 1) < {"texture": 0.29, "pad": 0.7, "bass": 0.7}.get(role, 0.75):
        return OUT_OF_TUNE
    if role == "pad" and m["sustain"] < -20 or role == "bass" and m["sustain"] < -30:
        return "fades out while the note is held"
    if role in ("keys", "bass", "lead") and m["attack_ms"] > {"keys": 120, "bass": 1500, "lead": 260}[role]:
        return "starts too slowly"
    if role == "bass" and max(m["bands"][0], m["bands"][1]) < -6:
        return "too thin for a bass"
    if role in DRUMS and (m["attack_ms"] > 80 or m["sustain"] > -12):
        return "not a short hit"
    if role == "kick" and max(m["bands"][0], m["bands"][1]) < -6:
        return "no low end"
    if role == "snare" and max(m["bands"][2:]) < -14:
        return "a drum without its snares"
    if role == "hat" and max(m["bands"][3], m["bands"][4]) < -5:
        return "not bright enough"
    return None


def find_presets(folders: list[Path]) -> list[Path]:
    found: list[Path] = []
    for folder in folders:
        if not folder.is_dir():
            raise DawError("folder_missing", f"{folder} is not a folder.", "Check the path.")
        found += [p for p in folder.rglob("*") if p.suffix.lower() in (".h2p", ".fxp", vcse.SUFFIX) and p.is_file()]
    return sorted(set(found))


def _recorded_jobs() -> list[tuple[Path, str, Sound]]:
    """Recorded instruments. Each key of a drum is a sound of its own: a rim, a slap, an open tone."""
    jobs = []
    for item in recorded.instruments():
        digest, keys = sha256(item["path"]), recorded.keys(item["path"])
        sound = {"synth": f"Recorded {item['family'].lower()}", "name": item["name"], "roles": item["roles"],
                 "tags": sorted({"recorded", *item["tags"]}), "recorded": item["id"], "license": item["license"],
                 "depth": recorded.depth(item["path"])}
        if item["roles"] and item["roles"][0] in DRUMS:
            for key in keys[:16]:
                name = f"{item['name']} {keys.index(key) + 1}" if len(keys) > 1 else item["name"]
                jobs.append((item["path"], hashlib.sha256(f"{digest}:{key}".encode()).hexdigest(), {**sound, "name": name, "note": key}))
        elif item["roles"] and keys:
            jobs.append((item["path"], digest, {**sound, "keys": keys}))
    return jobs


def piano_of(sound: Sound) -> str | None:
    """Pianos are played lower than other keys and get a channel strip of their own."""
    return next((kind for kind in ("electric-piano", "piano") if "recorded" in sound and kind in sound["tags"]), None)


def _like(sound: Sound, wanted: str) -> bool:
    return wanted.lower() in sound["tags"] or wanted.lower() in sound["name"].lower()


def shift_into(keys: list[int], pitches: set[int], margin: int = 0, low: bool = False) -> int | None:
    """The octave shift that puts every pitch on a key the instrument has. None if there is none.

    `low` prefers the octave below, where a piano is warm instead of tinkling.
    """
    known = set(keys)
    for shift in (-12, 0, 12) if low else (0, 12, -12):
        if all(p + shift + m in known for p in pitches for m in (-margin, 0, margin)):
            return shift
    return None


def _pitched(measured: dict[str, Any], problems: dict[str, str]) -> list[str]:
    return [r for r in measured if r not in problems and r not in DRUMS]


def _ranged(known: Sound) -> bool:
    """Whether every part this sound suits was also tried across its range, and its abilities too."""
    return all("range" in m or role in known["problems"] for role, m in known["measured"].items()) \
        and all("sings" in m for role, m in known["measured"].items() if role in DRUMS) \
        and ("plays" in known or not _pitched(known["measured"], known["problems"]))


def scan(folders: list[Path], *, limit: int | None = None, workers: int = 6,
         say: Callable[[str], None] = lambda _: None) -> dict[str, Any]:
    """Play every usable preset through its real synth and measure it. Known sounds are skipped.
    One that suits its part is then played across its whole range as well (audition.py)."""
    from . import abilities, audition, render_test
    library = load(required=False)
    if vcse.ready():
        folders = [*folders, vcse.FOLDER]
        now = {str(i["path"]): sha256(i["path"]) for i in vcse.instruments()}
        library["sounds"] = {k: s for k, s in library["sounds"].items()  # a recipe that was changed is a new sound
                             if Path(s["file"]).suffix != vcse.SUFFIX or now.get(s["file"], k) == k and Path(s["file"]).is_file()}
        for path, digest in now.items():
            if digest in library["sounds"]:
                library["sounds"][digest].update(vcse.describe(Path(path)) or {})
    ready = {c["name"] for e in Catalog().plugins.values() if e["status"] == "ready" for c in e.get("classes", [])}
    jobs = []
    for path in find_presets(folders):
        sound = describe(path)
        if sound and sound["roles"] and sound["synth"] in ready:
            digest = sha256(path)
            known = library["sounds"].get(digest)
            if known and known["file"] == str(path) and set(known["measured"]) >= set(sound["roles"]) \
                    and all("moves" in m for r, m in known["measured"].items() if r not in DRUMS) and _ranged(known) \
                    and ("lower" in known or known["problems"].get("bass") != OUT_OF_TUNE):
                continue
            jobs.append((path, digest, sound))
    if sfizz.PLUGIN_NAME in ready:
        found = _recorded_jobs()
        offered = {digest for _, digest, _ in found}
        if found:  # instruments that left the pack, and maps as they were before a change, are no longer chosen
            library["sounds"] = {k: s for k, s in library["sounds"].items() if "recorded" not in s or k in offered}
        for _, digest, sound in found:  # names and tags can be corrected without playing the sound again
            if digest in library["sounds"]:
                library["sounds"][digest].update(sound)
        jobs += [j for j in found if (known := library["sounds"].get(j[1])) is None
                 or known["file"] != str(j[0]) or set(known["measured"]) | set(known.get("unfit", ())) < set(j[2]["roles"]) or not _ranged(known)]
    jobs = jobs[:limit]
    failed = 0

    def measure(job: tuple[Path, str, Sound]) -> tuple[str, Sound | None]:
        path, digest, sound = job
        measured, unfit, problems = {}, [], {}
        for role in sound["roles"]:
            notes, play = (), {"patch": path}
            if "recorded" in sound:
                play = {"sfz": path, "sounds": recorded.root()}
                shift = 0 if "note" in sound else shift_into(sound["keys"], set(PITCH[role]))
                if shift is None:
                    unfit.append(role)
                    continue
                notes = (sound["note"],) if "note" in sound else tuple(p + shift for p in PITCH[role])
            song = work / (f"{role}-{'-'.join(map(str, notes))}.mid" if notes else f"{role}.mid")
            if notes:
                song = song.with_name(f"{digest[:20]}-{song.name}")
                _fixture(role, song, notes)
            out = work / f"{digest[:20]}-{role}.wav"
            try:
                render_test.render(sfizz.PLUGIN_NAME if "recorded" in sound else sound["synth"], song, out, **play,
                                   seconds=_SECONDS.get(role, 2.2), sample_format="float32")
                m = measured[role] = analyze(meter.read_float(out), role, notes=notes)
                if role == "bass" and "recorded" not in sound and problem(role, m) == OUT_OF_TUNE:
                    sound = {**sound, "lower": {}}
                    for low in (12, 24):  # many are built to sound one or two octaves below the key, so play them that much higher
                        higher = work / f"{digest[:20]}-{low}.mid"
                        _fixture(role, higher, tuple(p + low for p in PITCH[role]))
                        out.unlink(missing_ok=True)
                        out.with_name(out.name + ".json").unlink(missing_ok=True)
                        render_test.render(sound["synth"], higher, out, **play, seconds=2.2, sample_format="float32")
                        tried = analyze(meter.read_float(out), role)
                        if problem(role, tried) is None:
                            m = measured[role] = tried
                            sound = {**sound, "lower": {role: low}}
                            break
                if not (fault := problem(role, m)):
                    m["range"] = audition.check({**sound, "file": str(path)}, role, work)
                    fault = audition.problem(role, m["range"], real="recorded" in sound)
                if fault:
                    problems[role] = fault
            except DawError:
                return digest, None
            finally:
                out.unlink(missing_ok=True)
                out.with_name(out.name + ".json").unlink(missing_ok=True)
        if fits := _pitched(measured, problems):
            try:
                sound = {**sound, "plays": abilities.check({**sound, "file": str(path)}, fits, work)}
            except DawError:
                return digest, None
        license = "Included with Surge XT" if sound["synth"] == surge.PLUGIN_NAME else f"Included with {sound['synth']}"
        if unfit:
            sound = {**sound, "unfit": unfit}
        return digest, {"license": license, **sound, "file": str(path), "measured": measured, "problems": problems}

    with tempfile.TemporaryDirectory(prefix="cli-daw-sounds-") as folder:
        work = Path(folder)
        for role in ROLES:
            _fixture(role, work / f"{role}.mid")
        with ThreadPoolExecutor(workers) as pool:
            for done, (digest, sound) in enumerate(pool.map(measure, jobs), 1):
                if sound:
                    library["sounds"][digest] = sound
                else:
                    failed += 1
                if done % 100 == 0:
                    save_own_json(index_path(), library)
                    say(f"Measured {done} of {len(jobs)} sounds.")
    save_own_json(index_path(), library)
    return {"measured": len(jobs) - failed, "failed": failed, "total": len(library["sounds"]),
            "roles": {r: len(usable(library, r)) for r in ROLES}}


def load(required: bool = True) -> dict[str, Any]:
    try:
        library = json.loads(index_path().read_text(encoding="utf-8"))
        if library.get("version") == VERSION:
            return library
    except (OSError, ValueError, AttributeError):
        pass
    if required:
        raise DawError("no_sounds", "The sound library is empty.",
                       "Measure your installed sounds first: daw presets scan FOLDER", BLOCKED)
    return {"version": VERSION, "sounds": {}}


# Songs must be free to sell without royalties or credit. These sounds stay out of new songs until their
# makers confirm that, unless someone asks for them by name. docs/rights.md has the evidence for each source.
HELD = {"Zebralette3": "Its license file speaks of purchase and registration, so its terms for the free version are not clear."}
# Our own instruments join new songs once a listener gives them at least 4 of 5. Until then, ask for them by name.
UNHEARD = {vcse.PLUGIN_NAME}
APPROVED, REFUSED = 4, 2


def yours(sound: Sound) -> bool:
    """Whether it came from the user's own folder, see own_sounds.py."""
    return "mine" in sound.get("tags", ()) and str(sound.get("recorded", "")).startswith("own/")


def cc0(library: dict[str, Any], mine: bool = False) -> dict[str, Any]:
    """Only sounds that nobody else holds any rights in: CC0 recordings and presets, our own instruments, and what the user made. With `mine`,
    also the rest of the user's own, which the rights sheet then calls not clear."""
    return {**library, "sounds": {k: s for k, s in library["sounds"].items() if str(s.get("license", "")).startswith("CC0") or s.get("license") == vcse.LICENSE or yours(s) and (mine or s.get("license") == "Yours")}}


def lead_with_mine(library: dict[str, Any]) -> dict[str, Any]:
    """The user's own instruments play every part that they are fit for."""
    covered = {r for s in library["sounds"].values() if yours(s) for r in s["measured"] if r not in s["problems"]}
    return {**library, "sounds": {k: s if yours(s) else {**s, "measured": {r: m for r, m in s["measured"].items() if r not in covered}} for k, s in library["sounds"].items()}}


def ratings() -> dict[str, dict[str, Any]]:
    """What listeners said, by sound and role. The ones that come with the program count until the user says otherwise."""
    result: dict[str, dict[str, Any]] = {}
    for path in (Path(__file__).parent / "ratings.json", app_home() / "ratings.json"):
        try:
            result |= {k: v for k, v in json.loads(path.read_text(encoding="utf-8"))["ratings"].items() if v["score"] in range(1, 6)}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return result


def rate(library: dict[str, Any], name: str, score: int, role: str | None = None, note: str = "") -> list[Sound]:
    """Remember what a listener thinks of a sound: 1 fails, 3 is usable, 5 carries a song. Without a role, it counts for all of them."""
    if score not in range(1, 6):
        raise DawError("rating_invalid", "A rating is a whole number from 1 to 5.", "1 fails, 3 is usable, 5 carries a song.")
    exact = [d for d, s in library["sounds"].items() if name.lower() in (s["name"].lower(), d[:12])]
    if len(exact) != 1:
        close = sorted({s["name"] for s in library["sounds"].values() if name.lower() in s["name"].lower()})[:8]
        raise DawError("not_found", f"{len(exact) or 'No'} sounds are called '{name}'.",
                       "Use the ID that 'daw presets search' shows." if exact else f"Did you mean: {', '.join(close)}?" if close else "Check the name.")
    sound = library["sounds"][exact[0]]
    roles = [r for r in sound["measured"] if role in (None, r)]
    if not roles:
        raise DawError("role_unknown", f"{sound['name']} is not a {role} sound.", f"Choose from: {', '.join(sound['measured'])}.")
    path = app_home() / "ratings.json"
    try:
        mine = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        mine = {"ratings": {}}
    except (OSError, ValueError) as e:  # never write over opinions that cannot be read
        raise DawError("ratings_unreadable", f"{path} cannot be read.", "Repair or move that file, then try again.") from e
    for r in roles:
        mine["ratings"][f"{exact[0]}:{r}"] = {"name": sound["name"], "synth": sound["synth"], "score": score, **({"note": note} if note else {})}
    save_own_json(path, mine)
    return [{"id": exact[0][:12], "name": sound["name"], "synth": sound["synth"], "role": r, "score": score} for r in roles]


def usable(library: dict[str, Any], role: str, asked: str | None = None) -> list[Sound]:
    """Sounds that passed their checks for a role, in a stable order. Some are only for players who ask for them by name."""
    return [{"id": digest[:12], "sha256": digest, **{k: v for k, v in s.items() if k != "measured"}, "m": s["measured"][role]}
            for digest, s in sorted(library["sounds"].items())
            if role in s["measured"] and role not in s["problems"] and ("seat-only" not in s["tags"] or s["name"] == asked)]


def tags_of(sound: Sound) -> set[str]:
    """The maker's words plus what the measurements show."""
    m, tags = sound["m"], set(sound["tags"])
    top = max(m["bands"][3], m["bands"][4])
    if not tags & {"bright", "dark"}:
        tags.add("bright" if top > -14 else "dark" if top < -26 else "neutral")
    if m["attack_ms"] >= 250:
        tags |= {"slow", "soft"}
    if m["width"] > -6:
        tags.add("wide")
    return tags


def _fit(tags: set[str], words: list[str]) -> float:
    """0 to 1: how well the tags suit the words. 0.5 when nothing is known."""
    score = reach = 0.0
    for word in words:
        for tag, weight in WORDS.get(word, {word: 1.0}).items():
            score += weight * (tag in tags)
            reach += abs(weight)
    return 0.5 + 0.5 * score / reach if reach else 0.5


def difference(a: Sound, b: Sound) -> float:
    """0 to 1: how much two sounds differ in tone, attack and width."""
    tone = sum(abs(x - y) for x, y in zip(a["m"]["bands"], b["m"]["bands"])) / 60
    attack = abs(math.log2((a["m"]["attack_ms"] + 20) / (b["m"]["attack_ms"] + 20))) / 4
    return min(1.0, 0.6 * tone + 0.25 * attack + 0.15 * (a["synth"] != b["synth"]))


# How suitable a sound is for its role, from measurements: 0 to 1.
def _suits(role: str, m: dict[str, Any]) -> float:
    b = m["bands"]
    if role == "pad":
        return min(1, m["tuned"]) * (1 - min(1, max(0, -m["sustain"] - 8) / 20)) * (1 if m["attack_ms"] > 30 else 0.75)
    if role == "bass":
        stops_dead = m.get("release", 0) < -100  # sounds chopped off wherever a note ends
        return min(1, max(0.2, 1 + (max(b[0], b[1] - 2) + 2) / 12)) * m["tuned"] * (0.8 if stops_dead else 1)
    if role == "lead":
        return m["tuned"] * (1 - min(0.7, m["attack_ms"] / 400)) * (1 - min(0.6, max(0, -m["sustain"] - 6) / 40))
    if role == "keys":
        return m["tuned"] * (1 - min(0.8, m["attack_ms"] / 150)) * (1 if m["sustain"] < -5 else 0.7)
    if role == "kick":
        return min(1, max(0.1, 1 + (b[0] + 2) / 10))
    if role == "hat":
        return min(1, max(0.1, 1 + (b[4] + 4) / 14)) * (1 if m["sustain"] < -30 else 0.6)
    return 0.8


HATS = ("/Hi-Hat Cymbal.sfz", "/rusty-hihat.sfz")


def can_open(sound: Sound) -> bool:
    """A recorded hi-hat, struck closed: three keys higher it is struck open. The rock kit also has a loose one between them."""
    return sound.get("recorded", "").endswith(HATS) and sound.get("note") == 42


def has_rim(sound: Sound) -> bool:
    """A recorded snare that also has the stick laid across the rim, one key higher than its open stroke."""
    where, note = sound.get("recorded", ""), sound.get("note")
    return where.endswith("/Snare Drum, Modern 2.sfz") and note == 61 or where.endswith("/rusty-snare.sfz") and note == 60


def whole_kit(sound: Sound) -> bool:
    """Toms and cymbals on one map, so each key that is written has a drum of its own."""
    return sound.get("recorded", "").endswith("/rusty-toms-cymbals.sfz")


def _rings(sound: Sound) -> bool:
    """A hi-hat that is open. Struck in quick time it blurs, or opens and shuts on every note, as no drummer would."""
    if sound.get("recorded", "").endswith(HATS):
        return sound["note"] != 42
    return bool(re.search(r"\b(open|loose)\b", sound["name"], re.I))


def rank(library: dict[str, Any], role: str, *, mood: list[str] | None = None, style: list[str] | None = None,
         avoid: list[str] | None = None, beside: list[Sound] | None = None, exclude: set[str] | None = None,
         synths: list[str] | None = None, used: dict[str, int] | None = None,
         pitches: set[int] | None = None, real: bool | None = None, like: str | None = None,
         unheard: bool = False, slow: bool = False, margin: int = 2) -> list[Sound]:
    """Usable sounds for a role, best first, each with its score and the reasons.

    `avoid` words are strict: a sound with that tag is left out. `beside` are sounds already chosen,
    so a sound that differs from them scores higher. `used` counts the sounds each synth already
    plays. Every synth has a flavor of its own, so a song that leans on one sounds like one.
    `pitches` are the notes to be played, because a real instrument has a range. `margin` keeps some semitones free around them, to slide into. `real` asks for
    only recordings (True) or only synths (False), and `like` for a tag or a name. `unheard` lets in
    our own instruments before anyone has approved them, so that they can be judged. `slow` allows a bass that
    fades in, for music whose bass notes are held.
    """
    if role not in ROLES:
        raise DawError("role_unknown", f"There is no role '{role}'.", f"Choose from: {', '.join(ROLES)}.")
    result, heard = [], ratings()
    for sound in usable(library, role, like):
        rating = heard.get(f"{sound['sha256']}:{role}", {}).get("score")
        waits = sound["synth"] in UNHEARD and not unheard and (rating or 0) < APPROVED and sound["name"] != like
        held = sound["synth"] in HELD or waits or (rating or 5) <= REFUSED
        if role == "hat" and _rings(sound) and not like:
            continue
        if poses(sound) and not like:
            continue
        if sound["name"] in riffs.ELECTRIC and like != sound["name"]:
            continue  # the bare signal of a pickup, for a band that brings an amplifier
        if role == "lead" and steel(sound) and not like:
            continue  # listeners did not like it with a tune. For strummed chords it is the best guitar here
        if role == "bass" and sound["m"]["attack_ms"] > SPEAKS and not slow:
            continue
        if plays_itself(sound["name"]) or held and sound["synth"] not in (synths or ()):
            continue
        tags = tags_of(sound)
        if sound["id"] in (exclude or ()) or (synths and sound["synth"] not in synths) or tags & set(avoid or ()):
            continue
        if real is not None and real != ("recorded" in sound) or like and not _like(sound, like):
            continue
        if pitches and "keys" in sound:
            shift = shift_into(sound["keys"], pitches, margin=margin, low=role == "keys" and piano_of(sound) is not None)
            if shift is None:
                continue
            sound["shift"] = shift
        near = [difference(sound, other) for other in beside or []]
        fits = _fit(tags, mood or [])
        if mood and (meant := brief.moods_of(sound.get("intent", ()))):  # what its makers wrote it for
            fits = max(fits, 0.5 + 0.5 * len(meant & set(mood)) / len(set(mood)))
        response = sound["m"]["velocity"]
        parts = {"mood": fits, "role": _suits(role, sound["m"]), "style": _fit(tags, style or []),
                 "contrast": min(near) if near else 0.5, "expression": min(1, max(0, response) / 8),
                 "quality": quality(sound), "level": 1 - min(1, max(0, -28 - sound["m"]["lufs"]) / 18)}
        # A melody or a chord part stands in front, so a lifeless sound costs more there than in the background.
        weights = {"mood": 0.22, "role": 0.20, "style": 0.13, "contrast": 0.13, "expression": 0.05, "level": 0.07,
                   "quality": 0.20 if role in ("lead", "keys", "pad") else 0.12}
        repeats = 0.05 * (used or {}).get(sound["synth"], 0)
        # An ear counts for more than any measurement, but not so much that every song uses the same few sounds.
        liked = 0.03 * (rating - 3) if rating else 0
        if "recorded" not in sound and role in ("lead", "keys", "bass"):  # a loud mood may still want an edge
            liked += (0.04 if {"aggressive", "energetic", "gritty", "bright"} & set(mood or ()) else 0.1) * (mellow(sound["m"]) - 0.5)
        if role in DRUMS and not like and sound["m"].get("sings", 0) > SINGS[role]:  # only when nothing drier is left
            liked -= 0.5 + sound["m"]["sings"]
        result.append({**sound, **({"rating": rating} if rating else {}), "tags": sorted(tags),
                       "score": round(sum(weights[k] * parts[k] for k in weights) - repeats + liked, 4), "why": {k: round(v, 2) for k, v in parts.items()}})
    result.sort(key=lambda s: (-s["score"], s["id"]))
    return result


def _dry(best: list[Sound], role: str) -> list[Sound]:
    return [s for s in best if s["m"].get("sings", 0) <= SINGS[role]]


def _drums(library: dict[str, Any], role: str, real: bool | None, wanted: dict[str, Any]) -> list[Sound]:
    """Where a recorded drum is wanted, drums of our own that people picked by ear may play too. One that rings on a note
    comes last, after every dry drum of the other kind."""
    every = rank(library, role, **wanted)
    fit = [s for s in every if real is None or real == ("recorded" in s) or real and s.get("rating", 0) >= APPROVED]
    return _dry(fit, role) or _dry(every, role) or fit or every


def choose(library: dict[str, Any], role: str, count: int, seed: str, *, real: list[bool] | None = None,
           like: dict[int, str] | None = None, deep: int | None = None, **wishes: Any) -> list[Sound]:
    """Pick layers for one part: good fits that differ from each other. The same seed picks the same.

    `real` says which layers should be recordings. A layer takes the other kind if nothing fits.
    `like` gives layers a tag or name. Earlier songs do not rule those out: a piano is a member of the band.
    `deep` is a layer that must have most of its sound in the lowest octaves, so it can become a sub bass.
    """
    chance = random.Random(int.from_bytes(hashlib.sha256(seed.encode()).digest()[:8], "big"))
    picked: list[Sound] = []
    for i in range(count):
        used = dict(wishes.get("used") or {})
        for s in picked:
            used[s["synth"]] = used.get(s["synth"], 0) + 1
        wanted = {**wishes, "used": used, "beside": [*(wishes.get("beside") or []), *picked],
                  "exclude": {*(wishes.get("exclude") or ()), *(s["id"] for s in picked)}}
        best = []
        if like and i in like:
            if like[i] == "Rhodes" and not rank(library, role, **{**wanted, "exclude": set(), "avoid": [], "like": "Rhodes"}):
                like = {**like, i: "electric-piano"}  # the nearest thing to one
            named = {**wanted, "exclude": set(), "avoid": [], "like": like[i]}
            best = (rank(library, role, **named, real=True) if real and real[i] else []) or rank(library, role, **named)  # not a synth of that name
            if role in DRUMS:  # of a drum with many hits, one that gives no note
                best = _dry(best, role) or best
        if not best and role in DRUMS:
            best = _drums(library, role, real[i] if real else None, wanted)
        best = best or (rank(library, role, **wanted, real=real[i]) if real else []) or rank(library, role, **wanted)
        if not best:
            break
        if i == deep:
            best = [s for s in best if s["m"]["bands"][0] > -4] or sorted(best, key=lambda s: -s["m"]["bands"][0])[:4]
        # Layers of one part come from different synths, as long as there are enough of them.
        best = [s for s in best if s["synth"] not in {p["synth"] for p in picked}] or best
        close = [s for s in best[:14] if s["score"] > best[0]["score"] - 0.12]
        picked.append(chance.choices(close, [math.exp((s["score"] - best[0]["score"]) * 25) for s in close])[0])
    if not picked:
        raise DawError("no_sound_for_role", f"No installed sound can play the {role} part.",
                       "Scan more sounds with 'daw presets scan FOLDER', or leave that part out.", BLOCKED)
    return picked

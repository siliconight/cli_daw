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

from . import meter, surge, uhe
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


PITCH = {"bass": (38,), "lead": (74,), "keys": (69,), "pad": (53, 57, 60, 64), "texture": (57, 64)}
_PPQ, _SECONDS = 1000, {"pad": 4.0, "texture": 4.0, "kick": 1.2, "snare": 1.2, "hat": 1.2, "perc": 1.2}


def _fixture(role: str, path: Path) -> None:
    """A loud note or chord, then a quiet one. Drums get two hits. 1 tick is 1 ms at 60 BPM."""
    drum, slow = role in DRUMS, role in ("pad", "texture")
    first, second, end = (0, 600, 100) if drum else (0, 2800, 2200) if slow else (0, 1500, 1000)
    notes = PITCH.get(role, (36 if role == "kick" else 60,))
    events = [(at + (length if off else 0), off, p, v) for at, length, v in ((first, end, 100), (second, end // 3, 50))
              for p in notes for off in (0, 1)]
    track, now = mido.MidiTrack([mido.MetaMessage("set_tempo", tempo=1_000_000)]), 0
    for at, off, p, v in sorted(events, key=lambda e: (e[0], -e[1])):
        track.append(mido.Message("note_off" if off else "note_on", note=p, velocity=0 if off else v, time=at - now))
        now = at
    file = mido.MidiFile(ticks_per_beat=_PPQ)
    file.tracks.append(track)
    file.save(path)


def analyze(audio: np.ndarray, role: str, rate: int = 48000) -> dict[str, Any]:
    """Level, attack, sustain, tone, width, tuning and velocity response of the fixture."""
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
    if not drum:
        size = 1 << 18
        mono = body.sum(1) * np.hanning(len(body))
        power, freq = np.abs(np.fft.rfft(mono, size)) ** 2, np.fft.rfftfreq(size, 1 / rate)
        near = np.zeros(len(freq), bool)
        for pitch in PITCH[role]:
            for root in (440 * 2 ** ((pitch - 69) / 12) * m for m in (0.25, 0.5, 1)):
                partials = np.maximum(1, np.round(freq / root))
                close = np.abs(1200 * np.log2(np.maximum(freq, 1) / (root * partials))) < 40
                near |= close & (partials <= (16 if root * 1.01 > 440 * 2 ** ((pitch - 69) / 12) else 1))
        heard = freq > 25
        result["tuned"] = round(float(power[near & heard].sum() / (power[heard].sum() + 1e-15)), 2)
    return result


def problem(role: str, m: dict[str, Any]) -> str | None:
    """Why a sound cannot be used for this role, or None if it can."""
    if m["lufs"] < -46:
        return "almost silent"
    if m.get("tuned", 1) < {"texture": 0.35, "pad": 0.7, "bass": 0.7}.get(role, 0.75):
        return "not in tune with the notes played"
    if role == "pad" and m["sustain"] < -20 or role == "bass" and m["sustain"] < -30:
        return "fades out while the note is held"
    if role in ("keys", "bass", "lead") and m["attack_ms"] > {"keys": 120, "bass": 150, "lead": 260}[role]:
        return "starts too slowly"
    if role == "bass" and max(m["bands"][0], m["bands"][1]) < -6:
        return "too thin for a bass"
    if role in DRUMS and (m["attack_ms"] > 80 or m["sustain"] > -12):
        return "not a short hit"
    if role == "kick" and max(m["bands"][0], m["bands"][1]) < -6:
        return "no low end"
    if role == "hat" and max(m["bands"][3], m["bands"][4]) < -5:
        return "not bright enough"
    return None


def find_presets(folders: list[Path]) -> list[Path]:
    found: list[Path] = []
    for folder in folders:
        if not folder.is_dir():
            raise DawError("folder_missing", f"{folder} is not a folder.", "Check the path.")
        found += [p for p in folder.rglob("*") if p.suffix.lower() in (".h2p", ".fxp") and p.is_file()]
    return sorted(set(found))


def scan(folders: list[Path], *, limit: int | None = None, workers: int = 6,
         say: Callable[[str], None] = lambda _: None) -> dict[str, Any]:
    """Play every usable preset through its real synth and measure it. Known sounds are skipped."""
    from . import render_test
    library = load(required=False)
    ready = {c["name"] for e in Catalog().plugins.values() if e["status"] == "ready" for c in e.get("classes", [])}
    jobs = []
    for path in find_presets(folders):
        sound = describe(path)
        if sound and sound["roles"] and sound["synth"] in ready:
            digest = sha256(path)
            known = library["sounds"].get(digest)
            if known and known["file"] == str(path) and set(known["measured"]) >= set(sound["roles"]):
                continue
            jobs.append((path, digest, sound))
    jobs = jobs[:limit]
    failed = 0

    def measure(job: tuple[Path, str, Sound]) -> tuple[str, Sound | None]:
        path, digest, sound = job
        measured = {}
        for role in sound["roles"]:
            out = work / f"{digest[:20]}-{role}.wav"
            try:
                render_test.render(sound["synth"], work / f"{role}.mid", out, patch=path,
                                   seconds=_SECONDS.get(role, 2.2), sample_format="float32")
                measured[role] = analyze(meter.read_float(out), role)
            except DawError:
                return digest, None
            finally:
                out.unlink(missing_ok=True)
                out.with_name(out.name + ".json").unlink(missing_ok=True)
        license = "Included with Surge XT" if sound["synth"] == surge.PLUGIN_NAME else f"Included with {sound['synth']}"
        return digest, {**sound, "file": str(path), "license": license, "measured": measured,
                        "problems": {r: p for r, m in measured.items() if (p := problem(r, m))}}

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


def usable(library: dict[str, Any], role: str) -> list[Sound]:
    """Sounds that passed their checks for a role, in a stable order."""
    return [{"id": digest[:12], "sha256": digest, **{k: v for k, v in s.items() if k != "measured"}, "m": s["measured"][role]}
            for digest, s in sorted(library["sounds"].items()) if role in s["measured"] and role not in s["problems"]]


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
        return min(1, max(0.2, 1 + (max(b[0], b[1] - 2) + 2) / 12)) * m["tuned"]
    if role == "lead":
        return m["tuned"] * (1 - min(0.7, m["attack_ms"] / 400)) * (1 - min(0.6, max(0, -m["sustain"] - 6) / 40))
    if role == "keys":
        return m["tuned"] * (1 - min(0.8, m["attack_ms"] / 150)) * (1 if m["sustain"] < -5 else 0.7)
    if role == "kick":
        return min(1, max(0.1, 1 + (b[0] + 2) / 10))
    if role == "hat":
        return min(1, max(0.1, 1 + (b[4] + 4) / 14)) * (1 if m["sustain"] < -30 else 0.6)
    return 0.8


def rank(library: dict[str, Any], role: str, *, mood: list[str] | None = None, style: list[str] | None = None,
         avoid: list[str] | None = None, beside: list[Sound] | None = None, exclude: set[str] | None = None,
         synths: list[str] | None = None, used: dict[str, int] | None = None) -> list[Sound]:
    """Usable sounds for a role, best first, each with its score and the reasons.

    `avoid` words are strict: a sound with that tag is left out. `beside` are sounds already chosen,
    so a sound that differs from them scores higher. `used` counts the sounds each synth already
    plays. Every synth has a flavor of its own, so a song that leans on one sounds like one.
    """
    if role not in ROLES:
        raise DawError("role_unknown", f"There is no role '{role}'.", f"Choose from: {', '.join(ROLES)}.")
    result = []
    for sound in usable(library, role):
        if plays_itself(sound["name"]):
            continue
        tags = tags_of(sound)
        if sound["id"] in (exclude or ()) or (synths and sound["synth"] not in synths) or tags & set(avoid or ()):
            continue
        near = [difference(sound, other) for other in beside or []]
        response = sound["m"]["velocity"]
        parts = {"mood": _fit(tags, mood or []), "role": _suits(role, sound["m"]), "style": _fit(tags, style or []),
                 "contrast": min(near) if near else 0.5, "expression": min(1, max(0, response) / 8),
                 "level": 1 - min(1, max(0, -28 - sound["m"]["lufs"]) / 18)}
        weights = {"mood": 0.25, "role": 0.25, "style": 0.15, "contrast": 0.15, "expression": 0.10, "level": 0.10}
        repeats = 0.05 * (used or {}).get(sound["synth"], 0)
        result.append({**sound, "tags": sorted(tags), "score": round(sum(weights[k] * parts[k] for k in weights) - repeats, 4),
                       "why": {k: round(v, 2) for k, v in parts.items()}})
    result.sort(key=lambda s: (-s["score"], s["id"]))
    return result


def choose(library: dict[str, Any], role: str, count: int, seed: str, **wishes: Any) -> list[Sound]:
    """Pick layers for one part: good fits that differ from each other. The same seed picks the same."""
    chance = random.Random(int.from_bytes(hashlib.sha256(seed.encode()).digest()[:8], "big"))
    picked: list[Sound] = []
    for _ in range(count):
        used = dict(wishes.get("used") or {})
        for s in picked:
            used[s["synth"]] = used.get(s["synth"], 0) + 1
        best = rank(library, role, **{**wishes, "used": used, "beside": [*(wishes.get("beside") or []), *picked],
                                      "exclude": {*(wishes.get("exclude") or ()), *(s["id"] for s in picked)}})
        if not best:
            break
        # Layers of one part come from different synths, as long as there are enough of them.
        best = [s for s in best if s["synth"] not in {p["synth"] for p in picked}] or best
        close = [s for s in best[:14] if s["score"] > best[0]["score"] - 0.12]
        picked.append(chance.choices(close, [math.exp((s["score"] - best[0]["score"]) * 25) for s in close])[0])
    if not picked:
        raise DawError("no_sound_for_role", f"No installed sound can play the {role} part.",
                       "Scan more sounds with 'daw presets scan FOLDER', or leave that part out.", BLOCKED)
    return picked

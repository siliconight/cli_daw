"""Sample libraries the user downloaded: SFZ ones as they are, Decent Sampler ones written out as SFZ.

They are copied into the folder of recorded instruments, so songs find and share them the same way.
A Decent Sampler library is read from its own files. Its player is not needed.
"""

from __future__ import annotations

import json
import math
import re
import shutil
import uuid
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from .. import archive, sfizz
from ..errors import BLOCKED, DawError
from ..files import app_home, save_own_json

FOLDER = "own"
AUDIO = {".wav", ".flac", ".aif", ".aiff", ".ogg"}
MAX_BYTES = 8 * 1024**3
KEPT = AUDIO | {".sfz", ".dspreset", ".txt", ".md", ".pdf"}
Settings = dict[str, str]


def index_path() -> Path:
    return app_home() / "own-instruments.json"


def load() -> list[dict[str, Any]]:
    try:
        found = json.loads(index_path().read_text(encoding="utf-8"))["instruments"]
    except (OSError, ValueError, KeyError, TypeError):
        return []
    return found if isinstance(found, list) else []


def _bad(name: str, why: str) -> DawError:
    return DawError("library_invalid", f"{name} cannot be used: {why}", "Nothing was added.", BLOCKED)


# Decent Sampler to SFZ

def _gain(text: str) -> float:
    text = text.strip()
    return 10 ** (float(text[:-2]) / 20) if text.lower().endswith("db") else max(0.0, float(text))


def _number(s: Settings, name: str, default: float) -> float:
    value = float(s.get(name, default))
    if not math.isfinite(value):
        raise ValueError(name)
    return value


def _words(text: str) -> list[str]:
    return [w.strip() for w in text.split(",") if w.strip()]


OWN_LEVEL = {"volume", "globalVolume", "groupVolume", "globalPan", "groupPan", "globalTuning", "groupTuning", "tuning",
             "globalTranspose", "transpose", "tags", "enabled", "name"}  # these are not passed down
TRIGGERS = {"attack": None, "release": "release", "first": "first", "legato": "legato"}


def to_sfz(text: str, find: Any) -> tuple[str, Counter[str]]:
    """SFZ for one preset, and what had to be left out. `find` turns a sample's path into one that exists, or None."""
    if "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
        raise ValueError("it declares things a preset does not need")
    root = ElementTree.fromstring(text)
    top = root.find("groups")
    if root.tag != "DecentSampler" or top is None:
        raise ValueError("it is not a Decent Sampler preset")
    left: Counter[str] = Counter()
    if root.find("effects") is not None or any(True for _ in root.iter("effect")):
        left["effects"] = 1
    tags = {t.get("name", ""): t for t in root.iter("tag")}
    zones: list[tuple[Settings, float, float, float, int, set[str]]] = []
    for group in top.findall("group"):
        left["oscillators"] += len(group.findall("oscillator"))
        if group.get("enabled", "true") == "false":
            continue
        for sample in group.findall("sample"):
            if sample.get("enabled", "true") == "false":
                continue
            s = {k: v for level in (top, group) for k, v in level.attrib.items() if k not in OWN_LEVEL} | dict(sample.attrib)
            named = {w for level in (top, group, sample) for w in _words(level.get("tags", ""))}
            if any(tags[n].get("enabled", "true") == "false" for n in named if n in tags):
                continue
            gain = (_gain(top.get("globalVolume", top.get("volume", "1"))) * _gain(group.get("groupVolume", group.get("volume", "1")))
                    * _gain(sample.get("volume", "1")) * math.prod(_gain(tags[n].get("volume", "1")) for n in named if n in tags))
            pan = _number(s, "pan", 0) + float(top.get("globalPan", 0)) + float(group.get("groupPan", 0))
            tune = float(top.get("globalTuning", 0)) + float(group.get("groupTuning", 0)) + float(sample.get("tuning", 0))
            shift = round(float(top.get("globalTranspose", 0)) + float(group.get("transpose", 0)))
            zones.append((s, gain, pan, tune, shift, named))
    muting = sorted({w for s, *_ in zones for w in _words(s.get("silencedByTags", ""))})
    lines, turns = [], Counter()
    regions = []
    for s, gain, pan, tune, shift, named in zones:
        trigger = s.get("trigger", "attack")
        if (trigger not in TRIGGERS or any(k.startswith("onLoCC") for k in s) or s.get("sampleMode", "normal") != "normal"
                or s.get("previousNotes") or s.get("legatoInterval") or s.get("delayUnit", "seconds") != "seconds"):
            left["special samples"] += 1
            continue
        path = find(s.get("path", ""))
        if path is None:
            left["missing or unknown sample files"] += 1
            continue
        if gain <= 1e-5:
            continue
        low, high = (round(_number(s, k, d)) - shift for k, d in (("loNote", 0), ("hiNote", 127)))
        if high < 0 or low > 127 or high < low:
            continue
        softest, loudest = (min(127, max(0, round(_number(s, k, d)))) for k, d in (("loVel", 0), ("hiVel", 127)))
        r: dict[str, Any] = {"sample": path, "lokey": max(0, low), "hikey": min(127, high),
                             "pitch_keycenter": round(_number(s, "rootNote", 60)) - shift,
                             "lovel": max(1, softest), "hivel": max(1, loudest), "volume": round(20 * math.log10(gain), 2)}
        if not 0 <= r["pitch_keycenter"] <= 127:
            left["special samples"] += 1
            continue
        if TRIGGERS[trigger]:
            r["trigger"] = trigger
        if pan:
            r["pan"] = max(-100, min(100, round(pan, 1)))
        track = _number(s, "pitchKeyTrack", 1)
        if track != 1:
            r["pitch_keytrack"] = round(100 * track)
            tune *= 1 if s.get("tuningIgnoresKeyTrack") == "true" else track
        if cents := round(100 * tune):
            r["transpose"], r["tune"] = int(cents / 100), cents - 100 * int(cents / 100)
        r["amp_veltrack"] = round(100 * _number(s, "ampVelTrack", 1))
        for ours, names in (("ampeg_delay", ("ampEnvDelay",)), ("ampeg_attack", ("ampEnvAttack", "attack")), ("ampeg_hold", ("ampEnvHold",)),
                            ("ampeg_decay", ("ampEnvDecay", "decay")), ("ampeg_release", ("ampEnvRelease", "release")), ("delay", ("delay",))):
            if name := next((n for n in names if n in s), None):
                r[ours] = round(max(0.0, _number(s, name, 0)), 4)
        if name := next((n for n in ("ampEnvSustain", "sustain") if n in s), None):
            r["ampeg_sustain"] = round(100 * max(0.0, min(1.0, _number(s, name, 1))), 2)
        for ours, theirs in (("offset", "start"), ("end", "end"), ("loop_start", "loopStart"), ("loop_end", "loopEnd")):
            if theirs in s:
                r[ours] = max(0, round(_number(s, theirs, 0)))
        if s.get("ampEnvEnabled") == "false":
            r["loop_mode"] = "one_shot"
        elif s.get("loopEnabled") == "false":
            r["loop_mode"] = "no_loop"
        elif s.get("loopEnabled") == "true":
            r["loop_mode"] = "loop_sustain" if s.get("loopDuringRelease") == "false" else "loop_continuous"
        for key, value in s.items():
            if found := re.fullmatch(r"(lo|hi)CC(\d{1,3})", key):
                r[f"{found[1]}cc{int(found[2])}"] = round(float(value))
        if quiet := _words(s.get("silencedByTags", "")):
            r["off_by"] = muting.index(quiet[0]) + 1
            r["off_mode"] = "normal" if s.get("silencingMode") == "normal" else "fast"
        if own := sorted(named & set(muting)):
            r["group"] = muting.index(own[0]) + 1
        if s.get("seqMode", "always") != "always":  # a song must sound the same each time, so random ones take turns too
            turn = max(1, round(_number(s, "seqPosition", 1)))
            place = tuple(r[k] for k in ("lokey", "hikey", "lovel", "hivel")) + (trigger,)
            turns[place] = max(turns[place], turn, round(_number(s, "seqLength", 0)))
            r["seq_position"], r["_place"] = turn, place
        regions.append(r)
    if not regions:
        raise ValueError("no samples in it can be played")
    for r in regions:
        if place := r.pop("_place", None):
            r["seq_length"] = turns[place]
        lines.append("<region> " + " ".join(f"{k}={v}" for k, v in r.items() if k != "sample") + f"\nsample={r['sample']}")
    # In Decent Sampler, half the velocity is half the level. SFZ would square it.
    head = "// Written by CLI DAW from a Decent Sampler preset.\n<global> amp_velcurve_1=0.0079 amp_velcurve_127=1\n"
    return head + "\n".join(lines) + "\n", +left


def _finder(base: Path, root: Path) -> Any:
    """Looks up samples without minding upper and lower case, and never outside the library."""
    known = {p.relative_to(root).as_posix().casefold(): p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in AUDIO}

    def find(path: str) -> str | None:
        parts = list(base.relative_to(root).parts)
        for part in path.replace("\\", "/").split("/"):
            if part == "..":
                if not parts:
                    return None
                parts.pop()
            elif part not in ("", "."):
                parts.append(part)
        found = known.get("/".join(parts).casefold())
        if not found or re.search(r"[$=\r\n]|//", found.name):
            return None
        up = len(base.relative_to(root).parts)
        return "../" * up + found.relative_to(root).as_posix()
    return find


# Single notes to SFZ

NOTE = re.compile(r"(?<![A-Za-z0-9])([A-Ga-g])(#|s|b)?(-?\d)(?![A-Za-z0-9])")


def from_notes(work: Path, title: str = "") -> None:
    """Write an SFZ for recordings with a note in each name, such as "Kalimba C4.wav". Several of one note take turns."""
    keys: dict[int, list[Path]] = {}
    for p in sorted(p for p in work.rglob("*") if p.is_file() and p.suffix.lower() in (".wav", ".flac")):
        if (m := NOTE.search(p.stem)) and not re.search(r"[$=\r\n]|//", p.relative_to(work).as_posix()):
            key = 12 * (int(m[3]) + 1) + dict(zip("cdefgab", (0, 2, 4, 5, 7, 9, 11)))[m[1].lower()] + {"#": 1, "s": 1, "b": -1}.get(m[2] or "", 0)
            if 0 <= key <= 127:
                keys.setdefault(key, []).append(p)
    if len(keys) < 3:
        return
    order, lines = sorted(keys), [f"// {' '.join(title.split())}, written by CLI DAW from single notes."]  # the name keeps two such files apart, which are known by their content
    for i, key in enumerate(order):  # each note reaches halfway to its neighbors, and half an octave past the ends
        low = max(0, key - 6) if i == 0 else (order[i - 1] + key) // 2 + 1
        high = min(127, key + 6) if i == len(order) - 1 else (key + order[i + 1]) // 2
        for turn, p in enumerate(keys[key], 1):
            again = f" seq_length={len(keys[key])} seq_position={turn}" if len(keys[key]) > 1 else ""
            lines.append(f"<region> lokey={low} hikey={high} pitch_keycenter={key} ampeg_release=0.4{again}\nsample={p.relative_to(work).as_posix()}")
    (work / "notes.sfz").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


# Adding one

def _unpack(source: Path, into: Path) -> None:
    if source.is_dir():
        sfizz.sound_folder(source)
        files = [p for p in source.rglob("*") if p.is_file() and not p.is_symlink() and p.suffix.lower() in KEPT]
        if sum(p.stat().st_size for p in files) > MAX_BYTES:
            raise _bad(source.name, "it is larger than 8 GB.")
        for p in files:
            target = into / p.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, target)
    elif source.is_file() and source.suffix.lower() in (".zip", ".dslibrary"):
        archive.extract(source, into, max_bytes=MAX_BYTES, skip=["._*", ".ds_store"])
        for p in list(into.rglob("*")):
            if p.is_file() and p.suffix.lower() == ".dslibrary":  # a library inside the download
                inner = p.with_name(p.stem + "-library")
                inner.mkdir()
                archive.extract(p, inner, max_bytes=MAX_BYTES, skip=["._*", ".ds_store"])
        for p in into.rglob("*"):
            if p.is_file() and p.suffix.lower() not in KEPT:
                p.unlink()
    else:
        raise _bad(source.name, "choose a folder, a .zip or a .dslibrary file.")


@contextmanager
def _staging(where: Path) -> Iterator[Path]:
    """A folder to prepare a library in. Those of `tempfile` are private on Windows, also after they were moved, and the confined player
    would then read nothing and play silence."""
    folder = where / f".adding-{uuid.uuid4().hex[:12]}"
    folder.mkdir()
    try:
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def add(source: Path, root: Path, *, roles: list[str], license: str, name: str | None = None, family: str = "Sounds",
        tags: list[str] | None = None, taken: set[str] = frozenset(), notes: bool = False) -> dict[str, Any]:  # type: ignore[assignment]
    title = (name or source.stem.replace("_", " ")).strip()
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40]
    if not slug or not license.strip():
        raise _bad(source.name, "it needs a name and a license.")
    home = root / FOLDER / slug
    if home.exists():
        raise DawError("already_exists", f"There is already a library named '{title}'.", "Choose another name with --name.")
    home.parent.mkdir(parents=True, exist_ok=True)
    left: Counter[str] = Counter()
    broken: list[str] = []
    with _staging(home.parent) as folder:
        work = folder / "library"
        work.mkdir()
        _unpack(source, work)
        for preset in sorted(work.rglob("*.dspreset")):
            target = preset.with_suffix(".sfz")
            try:
                if preset.stat().st_size > 32 * 1024 * 1024:
                    raise ValueError("it is too large")
                text, missing = to_sfz(preset.read_text(encoding="utf-8-sig"), _finder(preset.parent, work))
                left += missing
                if not target.exists():  # the maker's own SFZ is better than ours
                    target.write_text(text, encoding="utf-8", newline="\n")
            except (ValueError, OverflowError, ElementTree.ParseError) as e:
                broken.append(f"{preset.stem}: {e}")
        if notes and not any(work.rglob("*.sfz")):
            from_notes(work, title)
        files = sorted(p for p in work.rglob("*.sfz") if "<region>" in p.read_text(encoding="utf-8", errors="replace"))
        if not files:
            raise _bad(source.name, "; ".join(broken[:3]) or "it has no SFZ or Decent Sampler instrument. Kontakt files cannot be read.")
        added = []
        for p in files:
            label = title if len(files) == 1 else p.stem if p.stem.lower().startswith(title.lower()) else f"{title} {p.stem}"
            while label.lower() in taken:
                label += " (own)"
            taken = {*taken, label.lower()}
            added.append({"file": f"{slug}/{p.relative_to(work).as_posix()}", "name": label, "family": family, "roles": roles,
                          "tags": sorted({"natural", *(tags or [])}), "license": license.strip(), "source": title})
        terms = [p.relative_to(work).as_posix() for p in work.rglob("*")
                 if p.is_file() and re.search(r"licen[sc]e|read.?me|eula|terms", p.name, re.I)]
        work.rename(home)
    save_own_json(index_path(), {"instruments": [*load(), *added]})
    return {"name": title, "folder": str(home), "instruments": added, "left_out": dict(left), "unreadable": broken, "notes": terms}


def remove(title: str) -> list[str]:
    """Stop offering a library to new songs. Songs that use it still find it."""
    if title.lower() not in {i["source"].lower() for i in load()}:
        raise DawError("not_found", f"You have not added a library named '{title}'.", "List them with 'daw recorded list'.")
    save_own_json(index_path(), {"instruments": [{**i, "roles": []} if i["source"].lower() == title.lower() else i for i in load()]})
    return [i["name"] for i in load() if i["source"].lower() == title.lower()]

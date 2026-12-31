"""The sample library for effects: what was imported, who made it, and what its license allows.

Recordings are converted to 48 kHz, and a long recording of many hits is cut into one sample for each.
They stay on this computer. A finished effect may only use sources that are free of conditions.
"""

from __future__ import annotations

import csv
import json
import re
import unicodedata
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from .. import by_hand, meter
from ..errors import BLOCKED, IO, DawError
from ..files import app_folder, app_home, save_own_json, sha256
from ..paths import is_link
from ..wavefile import MAX_BYTES, decode, encode
from . import flac, shape

RATE = shape.RATE
MAX_SECONDS = 1800
# Licenses that let an effect be sold in a game, or in a pack, with no credit and no fee.
FREE = {"CC0-1.0": r"cc[- ]?0(?:[- ]1\.0)?(?: universal)?|creative commons zero", "Public domain": r"public[- ]domain|pd|pdm(?:[- ]1\.0)?",
        "Unlicense": r"(?:the )?unlicense", "Yours": r"yours|mine|own|my own"}
TERMS = "Terms of its maker"  # the user has it from somewhere, and only they can know what it allows. Used only when they ask for it, and never called clear
_ASKS = re.compile(r"[,;]?\s*\b(?:(?:and|but|please)\s+)*(?:(?:made|built|only|just|all)\s+)*(?:(?:using|with|from|out of|use|of)\s+)?(?:(?:only|just|all|some)\s+)*(?:of\s+)?my(?:\s+own)?"
                   r"\s+(?:own\s+)?(?:sound files|sounds|samples|recordings|files|instruments)(?:\s+folder)?(?:\s+only)?\b", re.I)
Item = dict[str, Any]


def license_name(text: str) -> str:
    """The standard name of a license that allows everything, or the text as it was given."""
    text = " ".join(text.split())
    return next((name for name, words in FREE.items() if re.fullmatch(words, text, re.I)), text)


def slug(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", re.sub(r"(?<=[a-z])(?=[A-Z])", "_", plain).lower()).strip("_")[:48].strip("_") or "sample"


def folder() -> Path:
    return by_hand.home() / "fx-samples"


def shipped() -> Path | None:
    """The recordings that came with the installed program. They are only read, so an update can replace them whole."""
    found = app_folder()
    return found / "recordings" if found and (found / "recordings" / "index.json").is_file() else None


def load() -> dict[str, Item]:
    """Every recording there is. The user's own come first when two have the same name."""
    return {name: item for name, item in _all().items() if not item.get("gone")}


def _all() -> dict[str, Item]:
    """Also those that the user took out of their folder: nothing new uses them, but it is still known whose they are."""
    return {name: item for where in reversed(_places()) for name, item in _index(where).items()}


def _places() -> list[Path]:
    """Where recordings are, the user's own first."""
    came = shipped()
    return [folder(), *([app_home() / "fx-samples"] if by_hand.on() else []), *([came] if came else [])]


def origins() -> dict[str, dict[str, Any]]:
    """Whose each recording is, by its fingerprint."""
    return {i["sha256"]: i["origin"] for i in _all().values()}


def asks_mine(text: str) -> tuple[str, bool]:
    """Whether a request wants the user's own sounds, and the rest of its words."""
    return (" ".join(_ASKS.sub(" ", text).split()).strip(" ,;"), True) if _ASKS.search(text) else (text, False)


def allowed(library: dict[str, Item], mine: bool) -> dict[str, Item]:
    """What a request may use. A recording whose terms only the user knows is left alone until they ask for their own sounds."""
    return library if mine else {k: v for k, v in library.items() if v["origin"]["license"] != TERMS}


def retire(names: list[str]) -> None:
    """Let go of the user's own recordings, and of our copies. Projects that use them have copies of their own."""
    index = _index(folder())
    if chosen := [n for n in names if index.get(n, {}).get("mine") and not index[n].get("gone")]:
        for name in chosen:
            index[name]["gone"] = True
        save_own_json(folder() / "index.json", {"schema_version": 1, "samples": index})
        used = {i["sha256"] for i in index.values() if not i.get("gone")}
        for name in chosen:
            if index[name]["sha256"] not in used:
                (folder() / f"{index[name]['sha256'][:32]}.wav").unlink(missing_ok=True)


def _index(where: Path) -> dict[str, Item]:
    path = where / "index.json"
    if not path.exists():
        return {}
    try:
        found = json.loads(path.read_text(encoding="utf-8"))["samples"]
        assert isinstance(found, dict)
        return found
    except (OSError, ValueError, KeyError, TypeError, AssertionError) as e:
        raise DawError("library_damaged", f"The list of samples at {path} cannot be read.",
                       "Restore it from a backup, or move it away and add the recordings again.", IO) from e


def _level(audio: np.ndarray, hop: int) -> np.ndarray:
    """Level in dB every `hop` samples, over twice that time, from the louder channel."""
    total = np.vstack([np.zeros((1, 2)), np.cumsum(audio**2, 0)])
    starts = np.arange(0, max(1, len(audio) - 2 * hop + 1), hop)
    ends = np.minimum(starts + 2 * hop, len(audio))
    return 10 * np.log10(((total[ends] - total[starts]) / (ends - starts)[:, None]).max(1) + 1e-12)


def _strength(level: np.ndarray, at: int) -> float:
    """Average level over the first 100 ms."""
    return float(10 * np.log10(np.mean(10 ** (level[at:at + 40] / 10))))


def hits(audio: np.ndarray) -> list[tuple[int, int]]:
    """Where each separate hit begins and ends. An even sound, such as rain, has none, and stays in one piece."""
    hop = RATE // 400
    level = _level(audio, hop)
    floor, top = float(np.percentile(level, 10)), float(level.max())
    if len(level) < 8 or top < -70 or top - floor < 18:
        return []
    begins: list[int] = []
    strengths: list[float] = []
    wait = round(0.15 * RATE / hop)  # heel and toe, or a shot and its first echo, belong together
    for i in range(len(level)):
        before = level[max(0, i - 24):max(0, i - 1)]  # louder than all of the last 60 ms: a deep drum pulses, but does not grow
        rise = level[i] - (before.max() if len(before) else floor)
        if rise > 8 and level[i] > floor + 12 and level[i:i + 20].max() > top - 30 and (not begins or i - begins[-1] >= wait):
            strength = _strength(level, i)
            ringing = level[max(0, i - 8):max(1, i - 1)].mean() > floor + 8
            if not (ringing and any(i - b < 1.5 * RATE / hop and s > strength + 8 for b, s in zip(begins, strengths))):  # not an echo
                begins.append(i)
                strengths.append(strength)
    result = []
    for begin, following in zip(begins, [*begins[1:], len(level)]):
        peak = float(level[begin:min(following, begin + wait)].max())
        quiet = level[begin:following] < max(floor + 4, peak - 55)
        run = round(0.06 * RATE / hop)
        ends = np.flatnonzero(np.convolve(quiet, np.ones(run), "valid") == run) if len(quiet) >= run else []
        end = begin + int(ends[0]) + run // 2 if len(ends) else following
        first, last = max(0, (begin - 2) * hop), min(len(audio), end * hop)
        loud = np.abs(audio[first:last]).max(1)
        start = first + int(np.argmax(loud > loud.max() * 10 ** (-40 / 20)))  # to the sample
        if last - start > RATE // 100:
            result.append((max(0, start - RATE // 1000), last))
    for i, (begin, end) in enumerate(result[:-1]):  # the next hit does not belong to this one
        result[i] = (begin, min(end, result[i + 1][0]))
    return result


def _pieces(audio: np.ndarray, split: bool) -> list[np.ndarray]:
    found = hits(audio) if split else []
    if not found:
        return [audio]
    return [shape.fade(audio[a:b], 0.0005, min(0.02, (b - a) / RATE / 4)) for a, b in found]


def _words(*texts: str) -> list[str]:
    return sorted({w for text in texts for w in slug_words(text) if len(w) > 1 and not w.isdigit()})


def slug_words(text: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)).encode("ascii", "ignore").decode().lower()
    return re.findall(r"[a-z0-9]+", plain)


def _recordings(source: Path) -> list[Path]:
    if is_link(source) or not source.exists():
        raise DawError("file_missing", f"{source} is not a file or folder that can be read.", "Check the name.", IO)
    if source.is_file():
        return [source]
    found = [p for p in sorted(source.rglob("*")) if p.suffix.lower() in (".wav", ".flac") and p.is_file() and not is_link(p)
             and not any(is_link(q) for q in p.relative_to(source).parents if q != Path("."))
             and not p.name.startswith("._")]
    if not found:
        raise DawError("no_recordings", f"There are no WAV or FLAC files in {source}.", "Unpack it first, or convert other formats to WAV.")
    return found


def _sheets(source: Path) -> dict[str, str]:
    """What a maker wrote about each file, from a table that has a column with file names and one with descriptions."""
    result: dict[str, str] = {}
    for path in sorted(source.rglob("*.csv")) if source.is_dir() else []:
        if is_link(path) or path.stat().st_size > 20_000_000:
            continue
        try:
            rows = list(csv.DictReader(path.read_text(encoding="utf-8-sig", errors="replace").splitlines()))
        except (OSError, csv.Error):
            continue
        for row in rows:
            fields = {str(k).strip().lower(): v for k, v in row.items() if isinstance(v, str)}
            if fields.get("filename") and fields.get("description"):
                result[fields["filename"].strip().lower()] = fields["description"][:500]
    return result


def add(source: Path, *, license: str, maker: str, page: str = "", tags: list[str] | None = None, split: bool = True,
        files: list[Path] | None = None, said: str = "") -> dict[str, Any]:
    """Import a recording, or every WAV and FLAC file in a folder. Files that cannot be used are named, and the others are kept.

    `files` and `said` are for the user's own folder: which of its files to take, and what they said about them by where they put them.
    """
    license = license_name(license)
    if not license or not maker.strip():
        raise DawError("rights_missing", "Say who made the recording and what license it has.", "Use --maker and --license.")
    if license != "Yours" and not page.strip() and not said:
        raise DawError("rights_missing", "Say where the recording came from.", "Use --from with the address of its page.")
    library, added, skipped = _all(), [], []
    gone = {i["sha256"]: name for name, i in library.items() if i.get("gone")}
    known, made = {i["sha256"] for i in library.values() if not i.get("gone")}, {}
    folder().mkdir(parents=True, exist_ok=True)
    described = _sheets(source)
    for path in _recordings(source) if files is None else files:
        where = {"path": str(path)} if files is not None else {}
        try:
            if path.stat().st_size > MAX_BYTES:
                raise DawError("too_large", "It is larger than 2 GB.")
            audio = (flac.decode if path.suffix.lower() == ".flac" else decode)(path.read_bytes())
            if len(audio.samples) > MAX_SECONDS * audio.rate or not 8000 <= audio.rate <= 384000:
                raise DawError("too_large", "It is longer than 30 minutes, or has an unusual sample rate.")
        except (DawError, OSError) as e:
            skipped.append({"file": path.name, "reason": getattr(e, "message", "It cannot be read."), **where, **({"again": True} if where and isinstance(e, OSError) else {})})
            continue
        samples = audio.samples.astype(np.float64)
        if audio.rate != RATE:
            samples = shape.resample(samples, audio.rate / RATE)
        if not np.abs(samples).max(initial=0) > 1e-4:
            skipped.append({"file": path.name, "reason": "It is silent.", **where})
            continue
        origin = {"license": license, "maker": maker.strip()[:200], "page": page.strip()[:500], "file": path.name[:200],
                  "sha256": sha256(path), "added": datetime.now(UTC).date().isoformat(),
                  **({"said": said} if said else {})}
        pieces = _pieces(samples, split)
        about = described.get(path.name.lower(), "")
        base = slug(f"{path.parent.name} {path.stem}" if about and path.parent != source else path.stem)
        for n, piece in enumerate(pieces, 1):
            channels = 1 if audio.channels == 1 or np.array_equal(piece[:, 0], piece[:, 1]) else 2
            data = encode(piece * min(1.0, 0.999 / float(np.abs(piece).max())), RATE, channels)
            target = folder() / f".{uuid.uuid4().hex}.partial"
            try:
                target.write_bytes(data)
                digest = sha256(target)
                if digest in known:
                    skipped.append({"file": path.name, "reason": "It is already in the library.", **where})
                    continue
                target.replace(folder() / f"{digest[:32]}.wav")
            finally:
                target.unlink(missing_ok=True)
            known.add(digest)
            if digest in gone:  # it is back. When nothing was said differently, it is the same recording as before
                old = library.pop(gone.pop(digest))["origin"]
                kept = {**origin, "added": old["added"]} if {**old, "added": ""} == {**origin, "added": ""} else origin
            else:
                kept = origin
            name = f"{base}_{n:02}" if len(pieces) > 1 else base
            while name in library:
                stem, _, last = name.rpartition("_")
                name = f"{stem}_{int(last) + 1:02}" if stem and last.isdigit() else f"{name}_02"
            library[name] = {"sha256": digest, "seconds": round(len(piece) / RATE, 4), "channels": channels,
                             "loudness": round(meter.loudness(piece), 1), "bands": meter.bands(piece), "origin": kept, **({"mine": True} if said else {}),
                             "tags": _words(path.stem, path.parent.name if source.is_dir() and not said else "", about, *(tags or []), *(path.relative_to(source).parts[:-1] if said else ()))}
            added.append(name)
            made.setdefault(str(path), []).append(name)
    if added:
        save_own_json(folder() / "index.json", {"schema_version": 1, "samples": {**{k: v for k, v in _index(folder()).items() if k in library}, **{name: library[name] for name in added}}})
    return {"added": added, "skipped": skipped, "license": license, "free": license in FREE, **({"from": made} if files is not None else {})}


def search(words: str, library: dict[str, Item] | None = None, *, free: bool = False) -> list[tuple[str, Item]]:
    """Samples that have every word, or the closest start of one."""
    library, wanted = load() if library is None else library, slug_words(words)
    found = [(name, item) for name, item in library.items() if not free or item["origin"]["license"] in FREE
             if all(any(tag.startswith(w) or len(tag) > 3 and w.startswith(tag) for tag in (*item["tags"], *slug_words(name))) for w in wanted)]
    return sorted(found, key=lambda f: f[0])


def read(name: str, library: dict[str, Item] | None = None) -> tuple[Item, bytes]:
    library = load() if library is None else library
    if name not in library:
        raise DawError("sample_missing", f"There is no sample called '{name}'.", "Find one with 'daw fx samples search WORDS'.")
    file = f"{library[name]['sha256'][:32]}.wav"
    path = next((p / file for p in _places() if (p / file).is_file()), folder() / file)
    if not path.is_file() or sha256(path) != library[name]["sha256"]:
        raise DawError("file_changed", f"The recording of '{name}' is missing or was changed.", "Add it again.", IO)
    return library[name], path.read_bytes()


def check_free(origins: dict[str, dict[str, Any]]) -> None:
    """Refuse to export anything that someone else has a say in."""
    bad = {name: o["license"] for name, o in origins.items() if o["license"] not in FREE and o["license"] != TERMS}  # with TERMS, the rights sheet says that it is not clear
    if bad:
        listed = ", ".join(f"{name} ({text})" for name, text in sorted(bad.items())[:5])
        raise DawError("rights_unclear", f"These sources are not free to use without conditions: {listed}.",
                       "Nothing was exported. Replace them with CC0 sources or your own recordings.", BLOCKED)

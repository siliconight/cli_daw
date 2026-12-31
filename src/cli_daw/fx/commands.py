"""The daw fx commands."""

from __future__ import annotations

import argparse
import copy
import re
from pathlib import Path
from typing import Any

from .. import delivery
from ..errors import DawError
from . import basics, bones, events, godot, invent, layered, places, ranged, repeats, samples, shooter, vary, words
from . import project as fx
from .recipes import _KNOWN, FILLER, RECIPES, STEADY, UNNAMED, _leads, _root, own_words, requests, understand

NUMBERS = {"at": "seconds from the start", "from": "skip this many seconds of the recording", "length": "use this many seconds of it",
           "speed": "2 is twice as fast and an octave higher", "pitch": "semitones, at the same length", "drive": "0 to 1",
           "fade_in": "seconds", "fade_out": "seconds", "gain": "dB"}


def _numbers(text: str, count: tuple[int, ...]) -> list[float]:
    try:
        found = [float(x) for x in text.split(":")]
    except ValueError:
        found = []
    if len(found) not in count:
        raise DawError("invalid_input", f"'{text}' cannot be read.", "Separate the numbers with ':'.")
    return found


def _filter(text: str) -> dict[str, Any]:
    kind, _, rest = text.partition(":")
    if kind not in ("low", "high"):
        raise DawError("invalid_input", f"'{text}' is not a filter.", "Use low:HZ, or low:FROM:TO:SECONDS to sweep. 'high' works the same way.")
    return {"kind": kind, **dict(zip(("begin", "end", "over"), _numbers(rest, (1, 2, 3))))}


def _apply(layer: dict[str, Any], args: argparse.Namespace) -> None:
    for name in NUMBERS:
        if (value := getattr(args, name)) is not None:
            layer["gain_db" if name == "gain" else name] = value
    if args.reverse is not None:
        layer["reverse"] = args.reverse
    if args.mute is not None:
        layer["mute"] = args.mute
    if args.filter:
        layer["filters"] = [] if args.filter == ["none"] else [_filter(f) for f in args.filter]
    if args.envelope:
        layer.pop("envelope", None)
        if args.envelope != ["none"]:
            layer["envelope"] = [_numbers(p, (2,)) for p in args.envelope]
    if args.pan is not None:
        layer.pop("pan_to", None)
        layer.update(zip(("pan", "pan_to"), _numbers(args.pan, (1, 2))))


def _save(project: fx.FxProject, data: dict[str, Any], action: str, **extra: Any) -> tuple[Any, list[str]]:
    revision = project.commit(data, action)
    return {"revision": revision, "action": action, **extra}, [f"{action}. Saved as version {revision}."]


def _open(args: argparse.Namespace) -> tuple[fx.FxProject, dict[str, Any]]:
    project = fx.FxProject.open(Path(args.project))
    return project, copy.deepcopy(project.song)


def _sound(data: dict[str, Any], name: str) -> dict[str, Any]:
    if name not in data["sounds"]:
        raise DawError("not_found", f"There is no sound called '{name}'.", "See them with 'daw fx show PROJECT'.")
    return data["sounds"][name]


def _layer(sound: dict[str, Any], name: str) -> dict[str, Any]:
    found = next((x for x in sound["layers"] if x["id"] == name), None)
    if not found:
        raise DawError("not_found", f"There is no layer called '{name}'.", f"Choose from: {', '.join(x['id'] for x in sound['layers'])}.")
    return found


def cmd_init(args: argparse.Namespace) -> Any:
    root = Path(args.project)
    project = fx.FxProject.create(root, fx.empty(args.name or root.name))
    return {"project": str(project.root), "revision": 1}, [f"Created {project.root}"]


def cmd_add(args: argparse.Namespace) -> Any:
    project, data = _open(args)
    sound = data["sounds"].setdefault(args.sound, {"layers": []})
    taken = {x["id"] for x in sound["layers"]}
    name = args.layer or next(n for i in range(1, 99) if (n := f"layer_{i}") not in taken)
    if name in taken:
        raise DawError("invalid_input", f"'{args.sound}' already has a layer called '{name}'.", "Change it with 'daw fx set'.")
    layer = {"id": name, "asset": fx.use(project, data, args.sample)}
    _apply(layer, args)
    sound["layers"].append(layer)
    return _save(project, data, f"Add {name} to {args.sound}", layer=layer)


def cmd_set(args: argparse.Namespace) -> Any:
    project, data = _open(args)
    layer = _layer(_sound(data, args.sound), args.layer)
    if args.sample:
        layer["asset"] = fx.use(project, data, args.sample)
    _apply(layer, args)
    return _save(project, data, f"Change {args.layer} of {args.sound}", layer=layer)


def cmd_sound(args: argparse.Namespace) -> Any:
    project, data = _open(args)
    sound = _sound(data, args.sound)
    if args.seconds is not None:
        sound.pop("seconds", None)
        if args.seconds:
            sound["seconds"] = args.seconds
    if args.channels:
        sound["channels"] = args.channels
    if args.gain is not None:
        sound["gain_db"] = args.gain
    return _save(project, data, f"Change {args.sound}")


def cmd_drop(args: argparse.Namespace) -> Any:
    project, data = _open(args)
    sound = _sound(data, args.sound)
    if args.layer:
        sound["layers"].remove(_layer(sound, args.layer))
    else:
        del data["sounds"][args.sound]
    fx.tidy(data)
    return _save(project, data, f"Remove {args.layer + ' from ' if args.layer else ''}{args.sound}")


def cmd_show(args: argparse.Namespace) -> Any:
    project, data = _open(args)
    names = [args.sound] if args.sound else list(data["sounds"])
    lines = [f"{data['name']}, version {project.head['revision']}, {len(data['sounds'])} sounds"]
    for name in names:
        sound = _sound(data, name)
        kind = "mono" if sound.get("channels") == 1 else "stereo"
        lines.append(f"{name}: {f'{sound['seconds']:g} s' if 'seconds' in sound else 'as long as its layers'}, {kind}")
        for layer in sound["layers"]:
            if "make" in layer:
                lines.append(f"  {layer['id']}: made here, {layer['make']['kind']}")
                continue
            origin = data["assets"][layer["asset"]]["origin"]
            extra = ", ".join(f"{k} {v}" for k, v in layer.items() if k not in ("id", "asset"))
            lines.append(f"  {layer['id']}: {layer['asset']} by {origin['maker']}, {origin['license']}" + (f" ({extra})" if extra else ""))
    return {"revision": project.head["revision"], "sounds": {n: data["sounds"][n] for n in names}}, lines


def cmd_export(args: argparse.Namespace) -> Any:
    project = fx.FxProject.open(Path(args.project))
    limit = delivery.size(args.max_size) if args.max_size else None
    done = fx.export(project, args.sound, args.target or "")
    result, lines = _exported(done)
    if limit or args.optimize:
        extra = {}
        if args.target == "godot":
            families: dict[str, list[str]] = {}
            for s in done["sounds"]:
                name = s["file"].removesuffix(".wav")
                families.setdefault(project.song["sounds"][name].get("family", name), []).append(f"{name}.ogg")
            extra = {**godot.resources(families), **godot.imports([s["file"].removesuffix(".wav") for s in done["sounds"] if s["loop"]]), "HOW_TO_USE.txt": godot.SMALL_GUIDE}
        made = delivery.optimize(Path(done["folder"]), done["sounds"], "sfx", limit, extra)
        return {**result, "small": made}, lines + delivery.lines(made)
    return result, lines


def _exported(done: dict[str, Any]) -> tuple[Any, list[str]]:
    lines = [f"Saved {done['folder']}"]
    for s in done["sounds"][:12]:
        lowered = f", turned down {s['lowered_db']:g} dB so that it does not clip" if s["lowered_db"] else ""
        lines.append(f"  {s['file']}: {s['seconds']:.3f} s, {s['loudness']:g} LUFS, peak {s['peak_db']:g} dBTP{', loops' if s['loop'] else ''}{lowered}")
    if len(done["sounds"]) > 12:
        lines.append(f"  ... {len(done['sounds']) - 12} more")
    return done, [*lines, "  RIGHTS.txt: where every sound came from, and what you may do with it"]


def _family(project: fx.FxProject, name: str, family: dict[str, Any], action: str) -> tuple[Any, list[str]]:
    data = copy.deepcopy(project.song)
    facts = vary.put(project, data, name, family)
    revision = project.commit(data, action)
    lines = []
    if facts["count"] < family["count"]:
        lines.append(f"Only {facts['count']} of {family['count']} were different enough to keep. More recordings would give more.")
    if not facts["recordings"]:
        lines.append("Made without recordings.")
    return {"revision": revision, "family": name, **facts}, lines


def _count(count: int | None, default: int = 1) -> int:
    if count is not None and not 1 <= count <= 500:
        raise DawError("invalid_input", "Ask for 1 to 500 sounds.")
    return default if count is None else count


def _nothing(text: str) -> DawError:
    return DawError("not_understood", f"No known kind of sound fits '{text}'.", f"Known kinds: {', '.join(k for k in RECIPES if k not in UNNAMED)}. For anything else, say what it is made of and what it does, such as 'a stone lid that slides and drops', so that a new sound can be designed.")


def cmd_new(args: argparse.Namespace) -> Any:
    project, result, lines = make(args)
    done, text = _exported(fx.export(project, [m["family"] for m in result["families"]]))
    return {**result, "folder": done["folder"]}, [*lines, *text]


def make(args: argparse.Namespace, most: int = 500) -> tuple[fx.FxProject, dict[str, Any], list[str]]:
    """Design every sound that a sentence asks for, and save them in the project. Nothing is exported yet."""
    args = _whose(args)
    args = argparse.Namespace(**{**vars(args), "text": events.mark(args.text)})
    root, library = Path(args.project), samples.allowed(samples.load(), args.mine)
    named = re.search(r"\bbasic\b", args.text.lower()) is not None
    if not named and (found_own := _with_own(args, library, most)):
        return found_own
    if not named and (both := _both(args, library, most)):
        return both
    phrases, each = requests(args.text if named else words.flavored(args.text, library), library)
    found = [(phrase, understand(phrase, library)) for phrase in phrases]
    if not named and len(found) == 1:
        if absent := words.missing(args.text, found[0][1]["kind"] or words.basic(args.text) and "basic"):
            raise DawError("no_recording", f"There is no recording of this yet: {', '.join(absent)}. CLI DAW does not fake what it cannot make well.",
                           "Put a recording of your own into the folder My Samples, see 'daw samples', or ask for something else.")
        if meant := words.known(args.text, found[0][1]["kind"]):
            return _basics(args, [(basics.BASICS[meant[0]], meant[1])], library, most)
    if named or not found[0][1]["kind"]:
        if chosen := basics.asked(args.text, strict=not named):
            return _basics(args, chosen, library, most)
        if not found[0][1]["kind"]:
            raise _nothing(args.text)
    total = sum(asked["count"] or args.count or each or 1 for _, asked in found)
    if most < 500 and total * (args.seconds or 0) > 900:
        raise DawError("too_many", "That asks for more than 15 minutes of sound at once.", "Ask for fewer or shorter sounds.")
    if total > most:
        raise DawError("too_many", f"That asks for more than {most} sounds at once.", "Ask for fewer, or in several requests.")
    if args.name and len(found) > 1:
        raise DawError("invalid_input", f"That sentence asks for {len(found)} different sounds, so one name does not fit.", "Leave --name out, or ask for one sound.")
    several = bool(re.search(r"\b(?:sounds|effects|variations)\b", args.text.lower()))
    if not root.exists():
        fx.FxProject.create(root, fx.empty(getattr(args, "title", "") or root.name))
    project = fx.FxProject.open(root)
    data, taken = copy.deepcopy(project.song), {*project.song["sounds"], *project.song.get("families", {})}
    made, lines, liked = [], [], []
    for phrase, asked in found:
        base = "_".join([asked["kind"], *own_words(asked), *([asked["place"]] if asked["place"] else [])])
        name = args.name or samples.slug(base)[:40]
        if args.name and name in taken:
            raise DawError("invalid_input", f"There is already a sound called '{name}'.", "Choose another name, or use 'daw fx change'.")
        if name in taken and not args.name and (lead := _leads(phrase)):  # "gunshots and distant gunshots": the name says which is which
            name = samples.slug(f"{lead} {base}")[:40]
        name = next(n for i in range(1, 9999) if (n := name if i == 1 else f"{name}_take_{i}") not in taken)
        many = asked["many"] or len(found) > 1 or several
        if flavor := getattr(args, "flavor", None):  # the user's own taste, where the request says nothing
            phrase, mine = flavor(phrase, asked)
            liked += mine
        count = _count(args.count or asked["count"] or each, 8 if many and asked["kind"] not in STEADY else 1)
        family = {"kind": asked["kind"], "words": phrase[:1000], "seed": args.seed, "count": count, **({"seconds": args.seconds} if args.seconds else {}), **_marked(args)}
        if asked["kind"] == "bow" and (more := ranged.shot(phrase)) is not None:  # the user liked the layered release better, 2026-12-28
            family |= {"kind": layered.KIND, "words": f"bow_loose, {more}"[:1000] if more else "bow_loose"}
        facts = vary.put(project, data, name, family)
        taken |= {name, *facts["sounds"]}
        made.append({"family": name, "kind": asked["kind"], "words": phrase, "place": asked["place"], **facts})
        lines.append(f"{name}: {facts['count']} made" + (" without recordings" if not facts["recordings"] else ""))
        if facts["count"] < count:
            lines.append(f"  Only {facts['count']} of {count} were different enough to keep. More recordings would give more.")
        if first := events.BEFORE.get(asked["kind"], "") in asked["events"] and data["sounds"][facts["sounds"][0]].get("hit"):
            lines.append(f"  The {'shot' if asked['kind'] == 'gunshot' else 'blow'} lands {round(first * 1000)} ms after each file starts. For a sound that must answer a button at once, leave out what comes before.")
        if also := [k for k in asked["also"] if k not in RECIPES[asked["kind"]][1]]:
            lines.append(f"  Not made, ask for it on its own: {', '.join(also)}.")
    unknown = list(dict.fromkeys(w for _, asked in found for w in asked["unknown"]))
    if unknown:
        lines.insert(0, f"Not understood, and left out: {', '.join(unknown)}.")
    revision = project.commit(data, f"Make {', '.join(m['family'] for m in made)}"[:200])
    return project, {"revision": revision, **made[0], "sounds": [s for m in made for s in m["sounds"]], "families": made, "unknown": unknown, "taste": list(dict.fromkeys(liked))}, lines


def _whose(args: argparse.Namespace) -> argparse.Namespace:
    """The request without "using my sounds", which becomes a setting of its own."""
    if getattr(args, "mine", False):
        return args
    text, mine = samples.asks_mine(args.text)
    return argparse.Namespace(**{**vars(args), "text": text or args.text, "mine": mine})


def _marked(args: argparse.Namespace) -> dict[str, Any]:
    return {"mine": True} if getattr(args, "mine", False) else {}


def _own(text: str, library: dict[str, samples.Item], mine: bool) -> str | None:
    """The words by which the user's own recordings fit a request better than anything here, or nothing.

    Without "my sounds" they lead only where nothing else is known, such as a dog. A recipe that is known plays them by itself, see Bench.pick.
    """
    owned = {k: v for k, v in library.items() if v.get("mine")}
    if not (tags := {t for i in owned.values() for t in i["tags"]}):
        return None
    kind = understand(words.plain(text), library)["kind"]
    absent = words.missing(text, kind)
    if not absent and (kind or _exact(text, library)):
        return None
    _, bare = repeats.find(text.lower())
    _, bare = places.find(f" {bare} ")
    said = [w for w in samples.slug_words(bare) if len(w) > 2 and w not in FILLER and not w.isdigit() and not (_root(w, _KNOWN) and not _root(w, tags))]
    named = list(dict.fromkeys(tag for w in said if (tag := _root(w, tags))))
    if len(named) < len(said) and not mine and not absent:  # "a crystal growing" is not a recording called "growing plant"
        return None
    whole = " ".join(named)
    return whole if named and samples.search(whole, owned) else next((t for t in named if samples.search(t, owned)), None) if mine or absent else None


def _with_own(args: argparse.Namespace, library: dict[str, samples.Item], most: int) -> tuple[fx.FxProject, dict[str, Any], list[str]] | None:
    """Whatever only the user has a recording of, and the rest of the sentence as always."""
    if not any(i.get("mine") for i in library.values()):
        return None
    if source := _own(args.text, library, args.mine):
        return _from_own(args, source, library, most)
    echo, bare = repeats.find(args.text.lower())
    place, bare = places.find(f" {bare} ")
    where = ("" if not place else " outside" if place == "field" else f" in a {place.replace('_', ' ')}") + (f" with {repeats.SAYS[echo]}" if echo else "")
    pieces = [p.strip() + where for p in re.split(r"[,;.&+]|\b(?:and|plus|also|then)\b", bare) if p.strip()]
    owned = {p: source for p in pieces if (source := _own(p, library, args.mine))}
    if len(pieces) < 2 or not owned:
        return None
    if args.name:
        raise DawError("invalid_input", f"That sentence asks for {len(pieces)} different sounds, so one name does not fit.", "Leave --name out, or ask for one sound.")
    done, lines = [], []
    if rest := " and ".join(p for p in pieces if p not in owned):
        project, first, lines = make(argparse.Namespace(**{**vars(args), "text": rest}), most)
        done.append(first)
    for p, source in owned.items():
        project, more, said = _from_own(argparse.Namespace(**{**vars(args), "text": p}), source, library, most - sum(len(d["sounds"]) for d in done))
        done.append(more)
        lines += said
    return project, {**done[0], "revision": done[-1]["revision"], **{k: [x for d in done for x in d[k]] for k in ("sounds", "families", "unknown", "taste")}}, lines


def _from_own(args: argparse.Namespace, source: str, library: dict[str, samples.Item], most: int) -> tuple[fx.FxProject, dict[str, Any], list[str]]:
    root, asked = Path(args.project), understand(args.text, library)
    count = _count(args.count or asked["count"], 1)
    if count > most:
        raise DawError("too_many", f"That asks for more than {most} sounds at once.", "Ask for fewer, or in several requests.")
    if not root.exists():
        fx.FxProject.create(root, fx.empty(getattr(args, "title", "") or root.name))
    project = fx.FxProject.open(root)
    data, taken = copy.deepcopy(project.song), {*project.song["sounds"], *project.song.get("families", {})}
    base = args.name or samples.slug(source)[:40]
    if args.name and base in taken:
        raise DawError("invalid_input", f"There is already a sound called '{base}'.", "Choose another name, or use 'daw fx change'.")
    name = next(n for i in range(1, 9999) if (n := base if i == 1 else f"{base}_take_{i}") not in taken)
    family = {"kind": "own", "words": args.text[:1000], "from": source, "seed": args.seed, "count": count, **({"seconds": args.seconds} if args.seconds else {}), **_marked(args)}
    facts = vary.put(project, data, name, family)
    lines = [f"{name}: {facts['count']} made from your own recordings"]
    if facts["count"] < count:
        lines.append(f"  Only {facts['count']} of {count} were different enough to keep. More recordings would give more.")
    revision = project.commit(data, f"Make {name}"[:200])
    made = {"family": name, "kind": "own", "words": args.text, "place": asked["place"], **facts}
    return project, {"revision": revision, **made, "families": [made], "unknown": asked["unknown"], "taste": []}, lines


def _exact(text: str, library: dict[str, samples.Item]) -> tuple[layered.Layered, str] | None:
    return layered.asked(text, understand(words.plain(text), library)["kind"] is not None)


def _new(text: str, library: dict[str, samples.Item], seconds: float | None = None, alone: bool = False) -> tuple[layered.Layered, str] | None:
    """A sound that is designed on the spot, when nothing that CLI DAW knows is what these words ask for. What has a recipe keeps it."""
    asked, said = understand(words.plain(text), library), invent.wanted(text)
    absent = words.missing(invent.MADE_ANIMAL.sub(r"\1", text.lower()), asked["kind"])
    if invent.ALIVE.search(text.lower()) or (not said and any(not invent.FEASIBLE.fullmatch(w) for w in absent)):  # nobody can build a dog from parts
        return None
    if not said and not absent:
        if asked["kind"]:
            if not invent.instead(asked["kind"], text, asked["unknown"]):
                return None
        elif meant := words.basic(text):
            if not invent.instead(basics.KIND, text, understand(meant[1], library)["unknown"]):
                return None
        elif basics.asked(text, strict=True) or len(requests(text, library)[0]) > 1 or not (alone or invent.names_a_thing(text)):
            return None
    found = invent.asked(text, seconds)
    if found and not said and not invent.happens(text.lower().split()) and len(understand(found[1], library)["unknown"]) > 1:
        return None  # "a chair thinking about purple" names a chair, but nothing that can be heard
    return found


def design(args: argparse.Namespace, name: str, how: dict[str, Any], more: str = "", most: int = 500) -> tuple[fx.FxProject, dict[str, Any], list[str]]:
    """Make a sound from parts that somebody told, see invent.py."""
    more, mine = samples.asks_mine(more)
    return _basics(argparse.Namespace(**{**vars(args), "mine": mine}), [(invent.thing(invent.title(name), how), more)], samples.allowed(samples.load(), mine), most)


def _only_how(text: str, library: dict[str, samples.Item]) -> bool:
    """Whether words only say how something should be, and name no sound."""
    how, left = layered.stuff(text.lower())
    if any(how.values()):
        return not re.sub(r"\b(?:more|a|bit|little|much|very|also|with|it|make)\b", "", left).strip()
    wish = understand(text, library)
    return not wish["kind"] and not words.basic(text) and (any(wish["traits"].values()) or wish["place"] is not None)


def _both(args: argparse.Namespace, library: dict[str, samples.Item], most: int) -> tuple[fx.FxProject, dict[str, Any], list[str]] | None:
    """A sentence that asks for sounds of both sorts: some have a recipe, and others are basic sounds."""
    sets = [(bones.whole_set(args.text), bones.BREAKS), (ranged.whole_set(args.text), ranged.WEAPONS), shooter.whole_set(args.text) or (None, [])]
    for more, names in sets:
        if more is None or understand(words.plain(more), library)["kind"]:
            continue
        many = understand(more, library)["count"]
        if many and many < len(names):  # fewer than there are kinds: spread over all of them
            names = [names[round(i * (len(names) - 1) / max(1, many - 1))] for i in range(many)]
        each = argparse.Namespace(**{**vars(args), "count": args.count or (round(many / len(names)) if many else None)})
        return _basics(each, [(layered.LAYERED[n], re.sub(r"\b\d+\b", "", more).strip()) for n in names], library, most)
    pieces: list[str] = []
    echo, bare = repeats.find(ranged.together(args.text.lower()))
    place, bare = places.find(f" {bare} ")
    where = ("" if not place else " outside" if place == "field" else f" in a {place.replace('_', ' ')}") + (f" with {repeats.SAYS[echo]}" if echo else "")
    for p in (p.strip() + where for p in re.split(r"[,;.&+]|\b(?:and|plus|also|then)\b", bare) if p.strip()):
        if pieces and _exact(pieces[-1], library) and not _exact(p, library) and _only_how(p, library):
            pieces[-1] += ", " + p  # "an egg that hatches, wetter and darker" is one sound
        elif pieces and invent.goes_on(p) and not _exact(p, library) and not understand(words.plain(p), library)["kind"] and not words.basic(p) and _new(f"{pieces[-1]} {p}", library):
            pieces[-1] += ", " + p  # "a stone lid slides, grinding" is one sound
        else:
            pieces.append(p)
    if len(pieces) == 1 and (exact := _exact(pieces[0], library)):
        return _basics(args, [exact], library, most)
    plain: dict[str, tuple[Any, str]] = {}
    for p in pieces:
        if exact := _exact(p, library):
            plain[p] = exact
        elif new := _new(p, library, args.seconds, alone=len(pieces) == 1):
            plain[p] = new
        elif not understand(words.plain(p), library)["kind"] and (meant := words.basic(p)):
            plain[p] = basics.BASICS[meant[0]], meant[1]
    rest = [p for p in pieces if p not in plain]
    if len(pieces) == 1 and plain and isinstance(plain[pieces[0]][0], layered.Layered):
        return _basics(args, list(plain.values()), library, most)
    if len(pieces) < 2 or not plain or not any(understand(words.plain(p), library)["kind"] for p in rest):
        if len(plain) > 1 and len(plain) == len(pieces):
            return _basics(args, list(plain.values()), library, most)
        built = [p for p, (thing, _) in plain.items() if isinstance(thing, layered.Layered)]
        if built and not any(understand(words.plain(p), library)["kind"] or words.missing(p, None) for p in rest):
            plain[built[0]] = plain[built[0]][0], " ".join([plain[built[0]][1], *rest])  # what is not understood is said, not dropped in silence
            return _basics(args, list(plain.values()), library, most)
        return None
    if args.name:
        raise DawError("invalid_input", f"That sentence asks for {len(pieces)} different sounds, so one name does not fit.", "Leave --name out, or ask for one sound.")
    _, first, lines = make(argparse.Namespace(**{**vars(args), "text": " and ".join(rest)}), most)
    project, second, more = _basics(args, list(plain.values()), library, max(0, most - len(first["sounds"])))
    joined = {k: [*first[k], *second[k]] for k in ("sounds", "families", "unknown", "taste")}
    return project, {**first, "revision": second["revision"], **joined}, [*lines, *more]


def _basics(args: argparse.Namespace, chosen: list[tuple[basics.Basic | layered.Layered, str]], library: dict[str, samples.Item], most: int) -> tuple[fx.FxProject, dict[str, Any], list[str]]:
    """Basic and layered sounds, made fresh so that they can be changed later: asked for by name, or because no recipe knows the thing."""
    root = Path(args.project)
    if sum(args.count or b.versions for b, _ in chosen) > most:
        raise DawError("too_many", f"That asks for more than {most} sounds at once.", "Ask for fewer, or take the finished files with 'daw fx basics'.")
    if args.name and len(chosen) > 1:
        raise DawError("invalid_input", f"That asks for {len(chosen)} different sounds, so one name does not fit.", "Leave --name out, or ask for one sound.")
    if not root.exists():
        fx.FxProject.create(root, fx.empty(getattr(args, "title", "") or root.name))
    project = fx.FxProject.open(root)
    data = copy.deepcopy(project.song)
    made, lines, unknown = [], [], []
    for b, more in chosen:
        built = isinstance(b, layered.Layered)
        wish = understand(layered.stuff(more)[1] if built and b.wet else more, library) if more else {"unknown": [], "place": None, "count": None}
        unknown += wish["unknown"]
        taken = {*data["sounds"], *data.get("families", {})}
        name = args.name or next(n for i in range(1, 9999) if (n := b.name if i == 1 else f"{b.name}_take_{i}") not in taken)
        if name in taken:
            raise DawError("invalid_input", f"There is already a sound called '{name}'.", "Choose another name, or use 'daw fx change'.")
        kind = layered.KIND if built else basics.KIND
        family = {"kind": kind, "words": f"{b.name}, {more}"[:1000] if more else b.name, "seed": args.seed, "count": _count(args.count or wish["count"], b.versions),
                  **({"seconds": args.seconds} if args.seconds and not (built and b.design) else {}), **({"design": b.design} if built and b.design else {}), **_marked(args)}
        facts = vary.put(project, data, name, family)
        made.append({"family": name, "kind": kind, "words": family["words"], "place": wish["place"], **({"invented": invent.described(b.design)} if built and b.design else {}), **facts})
        lines.append(f"{name}: {facts['count']} newly designed, because no recipe fits: {invent.described(b.design)}. Nobody has judged it yet, so please listen." if built and b.design else f"{name}: {facts['count']} made of layers, as {b.about}" if built else f"{name}: {facts['count']} made from the basic sound '{b.name}'")
    if unknown:
        lines.insert(0, f"Not understood, and left out: {', '.join(dict.fromkeys(unknown))}.")
    revision = project.commit(data, f"Make {', '.join(m['family'] for m in made)}"[:200])
    return project, {"revision": revision, **made[0], "sounds": [s for m in made for s in m["sounds"]], "families": made, "unknown": list(dict.fromkeys(unknown)), "taste": []}, lines


def cmd_basics(args: argparse.Namespace) -> Any:
    """List the basic sounds, and put the finished files beside the user's work."""
    from .. import starter
    if args.list:
        found = basics.find(args.words or "")
        return [{"number": b.number, "name": b.name, "group": b.group, "versions": b.versions, "loops": b.loop, "words": b.words} for b in found], \
            [f"{b.number:>3}  {b.name:<24}{basics.GROUPS[b.group][0]}" for b in found] or ["Nothing found."]
    done = starter.basic_sounds(args.words or "")
    return done, [f"{done['count']} basic sounds are in {done['folder']}", "  LIST.txt names them all, and RIGHTS.txt says what you may do with them."]


def cmd_vary(args: argparse.Namespace) -> Any:
    project = fx.FxProject.open(Path(args.project))
    more, mine = samples.asks_mine(args.words or "")
    args = argparse.Namespace(**{**vars(args), "words": more, "mine": mine})
    library = samples.allowed(samples.load(), args.mine)
    if args.source and not samples.search(args.source, library, free=True):
        raise DawError("sample_missing", f"No free recording fits '{args.source}'.", "Look with 'daw fx samples search WORDS'.")
    words = f"{args.name.replace('_', ' ')} {args.words or ''}".strip()
    kind = args.kind or understand(words, library)["kind"] or ("hit" if args.source else None)
    if not kind:
        raise _nothing(words)
    family = {"kind": kind, "words": words, "seed": args.seed, "count": _count(args.count, 12), **({"from": args.source} if args.source else {}), **_marked(args)}
    result, lines = _family(project, args.name, family, f"Make variations of {args.name}")
    done, text = _exported(fx.export(project, [args.name]))
    result["folder"], lines = done["folder"], [*lines, *text]
    closest = f" The two most alike differ by {result['closest_db']:g} dB." if result["closest_db"] is not None else ""
    return result, [f"{result['count']} made, {result['dropped']} replaced.{closest}", *lines]


def cmd_change(args: argparse.Namespace) -> Any:
    project, result, lines = change(args)
    done, text = _exported(fx.export(project, [args.name]))
    return {**result, "folder": done["folder"]}, [*lines, *text]


def change(args: argparse.Namespace) -> tuple[fx.FxProject, dict[str, Any], list[str]]:
    project = fx.FxProject.open(Path(args.project))
    if args.name not in project.song.get("families", {}):
        raise DawError("not_found", f"'{args.name}' was not made from words.", "Change its layers with 'daw fx set'.")
    before = project.song["families"][args.name]
    more, said = "", False
    rest, mine = samples.asks_mine(args.text)
    if mine:
        args, before = argparse.Namespace(**{**vars(args), "text": rest}), {**before, "mine": True}
        if not rest:  # "use my sounds" may be all that is said
            return project, *_family(project, args.name, before, f"Change {args.name}: use own sounds")
    if "design" in before and (new := invent.changed(before["design"], args.text)):
        return project, *_family(project, args.name, {**before, "design": new[0], "words": f"{before['words']}, {new[1]}"[:1000] if new[1] else before["words"], "count": _count(args.count, before["count"])}, f"Change {args.name}: {args.text}"[:200])
    if before["kind"] == layered.KIND and invent.of(before).wet:
        how, more = layered.stuff(args.text.lower())
        said = any(how.values())
    args = argparse.Namespace(**{**vars(args), "text": events.mark(args.text, before["kind"])})
    asked = understand(more if said else args.text, samples.allowed(samples.load(), before.get("mine", False)))
    if not said and not any(asked["traits"].values()) and not asked["details"] and not asked["place"] and not asked["echo"] and not events.marked(args.text) and not args.count:
        raise DawError("not_understood", f"'{args.text}' does not say what to change.", "Try heavier, lighter, further away, closer, darker, brighter, drier, or a place such as 'in a small room'.")
    family = {**before, "words": f"{before['words']}, {args.text}"[:1000], "count": _count(args.count, before["count"])}
    return project, *_family(project, args.name, family, f"Change {args.name}: {args.text}"[:200])


def cmd_history(args: argparse.Namespace) -> Any:
    project = fx.FxProject.open(Path(args.project))
    action = project.undo() if args.action == "undo" else project.redo()
    text = f"{'Undid' if args.action == 'undo' else 'Redid'}: {action}"
    return {"revision": project.head["revision"], "action": text}, [f"{text}. Saved as version {project.head['revision']}."]


def cmd_samples(args: argparse.Namespace) -> Any:
    if args.step == "add":
        tags = [w for t in args.tag or [] for w in samples.slug_words(t)]
        done = samples.add(Path(args.source), license=args.license, maker=args.maker, page=args.page, tags=tags, split=not args.whole)
        lines = [f"Added {len(done['added'])} samples: {', '.join(done['added'][:8])}{' ...' if len(done['added']) > 8 else ''}"]
        lines += [f"Skipped {s['file']}: {s['reason']}" for s in done["skipped"][:10]]
        if not done["free"]:
            lines.append(f"The license '{done['license']}' has conditions, so sounds that use these cannot be exported.")
        return done, lines
    found = samples.search(args.words or "")
    lines = [f"{name}: {i['seconds']:g} s, {i['origin']['license']}, by {i['origin']['maker']}" for name, i in found[:args.top]]
    if len(found) > args.top:
        lines.append(f"... {len(found) - args.top} more")
    return [{"name": n, **i} for n, i in found[:args.top]], lines or ["Nothing found."]


def add_commands(commands: Any, common: argparse.ArgumentParser) -> None:
    steps = commands.add_parser("fx", help="make sound effects for games and film").add_subparsers(dest="action", required=True)
    base = argparse.ArgumentParser(add_help=False, parents=[common])
    base.add_argument("project", help="effects project folder")
    shaping = argparse.ArgumentParser(add_help=False)
    for name, text in NUMBERS.items():
        shaping.add_argument("--" + name.replace("_", "-"), dest=name, type=float, help=text)
    shaping.add_argument("--reverse", action=argparse.BooleanOptionalAction)
    shaping.add_argument("--mute", action=argparse.BooleanOptionalAction)
    shaping.add_argument("--filter", action="append", metavar="KIND:HZ", help="low:800, or low:8000:300:0.5 to sweep; 'none' removes them")
    shaping.add_argument("--envelope", nargs="+", metavar="SECONDS:DB", help="level over time, such as 0:0 0.4:-30; 'none' removes it")
    shaping.add_argument("--pan", metavar="PLACE", help="-1 is left, 1 is right; -1:1 moves (write --pan=-1:1)")

    def add(name: str, run: Any, help: str, *parents: Any) -> argparse.ArgumentParser:
        p = steps.add_parser(name, parents=[base, *parents], help=help)
        p.set_defaults(project_run=run)
        return p
    add("init", cmd_init, "create a project for sound effects").add_argument("--name")
    p = add("add", cmd_add, "add a layer to a sound, which is created if needed", shaping)
    p.add_argument("sound")
    p.add_argument("--sample", required=True, help="a name from 'daw fx samples search'")
    p.add_argument("--layer", help="such as attack, body, texture or tail")
    p = add("set", cmd_set, "change a layer", shaping)
    p.add_argument("sound")
    p.add_argument("layer")
    p.add_argument("--sample")
    p = add("sound", cmd_sound, "set a sound's length, level or channels")
    p.add_argument("sound")
    p.add_argument("--seconds", type=float, help="exact length; 0 means as long as its layers")
    p.add_argument("--channels", type=int, choices=(1, 2))
    p.add_argument("--gain", type=float, metavar="DB")
    p = add("drop", cmd_drop, "remove a sound, or one of its layers")
    p.add_argument("sound")
    p.add_argument("layer", nargs="?")
    add("show", cmd_show, "show how the sounds are made").add_argument("sound", nargs="?")
    p = add("export", cmd_export, "write finished WAV files")
    p.add_argument("sound", nargs="*", help="sounds or families; all of them if none is named")
    p.add_argument("--for", dest="target", choices=("godot",), help="also write what this program needs")
    p.add_argument("--optimize", action="store_true", help="also much smaller OGG copies, made by Pressor")
    p.add_argument("--max-size", help="the size that all copies together should stay under, such as 4MB")
    p = add("new", cmd_new, "make a sound from plain words, such as \"heavy footsteps on gravel\"")
    p.add_argument("text")
    p.add_argument("--count", type=int, help="how many different ones")
    p.add_argument("--seconds", type=float)
    p.add_argument("--name")
    p.add_argument("--seed", type=int, default=1, help="another number gives other sounds")
    p = add("vary", cmd_vary, "make a family of different sounds from a few recordings")
    p.add_argument("name", help="such as gunshot or footstep")
    p.add_argument("--from", dest="source", metavar="WORDS", help="use only recordings with these words")
    p.add_argument("--words", help="how they should be, such as \"heavy, far away\"")
    p.add_argument("--kind", choices=RECIPES)
    p.add_argument("--count", type=int)
    p.add_argument("--seed", type=int, default=1)
    p = add("change", cmd_change, "change a sound that was made from words")
    p.add_argument("name")
    p.add_argument("text", help="such as \"heavier, further away\"")
    p.add_argument("--count", type=int)
    add("undo", cmd_history, "undo the last change")
    add("redo", cmd_history, "redo what was undone")
    p = steps.add_parser("basics", parents=[common], help="200 basic game sounds, ready to use")
    p.add_argument("words", nargs="?", help="a name, a group or plain words; all of them if left out")
    p.add_argument("--list", action="store_true", help="only show their names")
    p.set_defaults(project_run=cmd_basics)
    library = steps.add_parser("samples", help="your library of recordings").add_subparsers(dest="step", required=True)
    p = library.add_parser("add", parents=[common], help="import a WAV file or a folder; recordings of many hits are cut apart")
    p.add_argument("source")
    p.add_argument("--license", required=True, help="such as CC0, or 'mine' for your own recordings")
    p.add_argument("--maker", required=True, help="who recorded it")
    p.add_argument("--from", dest="page", default="", metavar="ADDRESS", help="the page it came from")
    p.add_argument("--tag", action="append", metavar="WORDS")
    p.add_argument("--whole", action="store_true", help="never cut a recording apart")
    p.set_defaults(project_run=cmd_samples)
    p = library.add_parser("search", parents=[common], help="find samples by words")
    p.add_argument("words", nargs="?")
    p.add_argument("--top", type=int, default=20)
    p.set_defaults(project_run=cmd_samples)

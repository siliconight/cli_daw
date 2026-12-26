"""What one person likes, in their own words, on top of what CLI DAW does by itself.

The defaults come with the program. A person's taste is a short list of rules, such as "softer drums" or "less reverb, for metal". It
grows in two ways: they say it, or they change their songs and sounds the same way again and again. It is one file that anybody can read,
in the folder with their songs, so an update or a new installation never touches it. Nothing is trained, and nothing leaves the computer.

What a request says always counts more than a rule.
"""

from __future__ import annotations

import copy
import json
import re
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

import jsonschema

from . import compose, library, revise, settings
from .errors import DawError
from .files import save_own_json

if TYPE_CHECKING:
    from .project import Project

FILE = "My Taste.json"
OFTEN = 3  # different songs or sounds that were changed the same way make a habit
AGAINST = 2  # and this many changes the other way end one that was only noticed
MOST_RULES, MOST_NOTES = 60, 300
CHOICES = ("speed", "tone", "fullness", "scale", "instruments", "drums")  # what may be a habit. A mood belongs to one song
_TEXT = {"type": "string", "maxLength": 200}
SCHEMA = {"type": "object", "required": ["schema_version", "rules", "noticed"], "properties": {
    "schema_version": {"const": 1},
    "rules": {"type": "array", "maxItems": MOST_RULES, "items": {"type": "object", "required": ["id", "kind", "words", "only_for", "learned"], "properties": {
        "id": {"type": "integer", "minimum": 1}, "kind": {"enum": ["songs", "effects"]}, "words": _TEXT, "only_for": _TEXT, "learned": {"type": "boolean"},
        "choices": {"type": "object"}}}},
    "noticed": {"type": "array", "maxItems": MOST_NOTES, "items": {"type": "object", "required": ["kind", "where", "what", "way", "part"], "properties": {
        "kind": {"enum": ["songs", "effects"]}, "where": _TEXT, "what": _TEXT, "way": {"enum": [1, -1]}, "part": _TEXT}}}}}
SAID = {"level": ("louder", "softer"), "bright": ("brighter", "darker"), "deep": ("deeper", "thinner"), "wide": ("wider", "narrower"),
        "space": ("more reverb", "less reverb"), "echo": ("more echo", "less echo"), "speed": ("faster", "slower")}
_ROLES = list(dict.fromkeys(p for parts, _ in revise.ROLES.values() for p in parts))
# Instruments that people name. A rule about one counts in the songs that have it.
_INSTRUMENTS = {"guitar": "electric acoustic nylon steel archtop hollow solid", "piano": "electric upright grand", "organ": "pipe", "violin": "", "viola": "", "cello": "", "harp": "", "zither": "",
                "lyre": "", "banjo": "", "flute": "", "recorder": "", "oboe": "", "clarinet": "", "bassoon": "", "sax": "tenor soprano", "trumpet": "", "trombone": "", "tuba": "", "bagpipe": "",
                "accordion": "", "harmonica": "", "harpsichord": "", "marimba": "", "vibraphone": "", "glockenspiel": "", "xylophone": "", "kalimba": "", "bell": "", "voice": "", "choir": ""}
_ANY_SONG: dict[str, Any] = {"tracks": [{"id": k, "name": f"{v} {k}"} for k, v in _INSTRUMENTS.items()], "buses": [{"id": f"{p}-bus", "name": p} for p in _ROLES]}  # one that has every part


def path() -> Path:
    return library.root() / FILE


def load() -> dict[str, Any]:
    """The person's taste. Without a file, or with one that is broken, only the defaults count, so a song never fails over it."""
    try:
        found = json.loads(path().read_text(encoding="utf-8"))
        jsonschema.validate(found, SCHEMA)
        return found
    except (OSError, ValueError, jsonschema.ValidationError):
        return {"schema_version": 1, "rules": [], "noticed": []}


def _save(data: dict[str, Any], keep: bool = False) -> Path | None:
    """Write it. What cannot be read, or is about to be given up, stays beside it under another name."""
    library.prepare()
    aside = None
    if path().exists() and (keep or load() == {"schema_version": 1, "rules": [], "noticed": []}):
        old = path().read_bytes()
        if keep or old.strip() and _broken(old):
            stamp = time.strftime("%Y-%m-%d %H%M%S")
            aside = next(p for i in range(1, 999) if not (p := path().with_name(f"My Taste until {stamp}{f' {i}' if i > 1 else ''}.json")).exists())
            aside.write_bytes(old)
    save_own_json(path(), data)
    return aside


def _broken(raw: bytes) -> bool:
    try:
        jsonschema.validate(json.loads(raw), SCHEMA)
        return False
    except (ValueError, jsonschema.ValidationError):
        return True


def _role(node: str) -> str:
    return re.sub(r"-\d+$", "", node.removesuffix("-bus"))


def _roles(change: revise.Change) -> set[str]:
    return {_role(p) for p in change.parts}


def _collide(a: revise.Change, b: revise.Change) -> bool:
    return a.kind == b.kind and (not a.parts and not b.parts or bool(_roles(a) & _roles(b)))


def _opposed(rule: revise.Change, asked: list[revise.Change]) -> bool:
    """Whether the request itself wants something else there."""
    for a in asked:
        near = not a.parts or not rule.parts or bool(_roles(a) & _roles(rule))
        if near and (a.kind == rule.kind and a.amount * rule.amount < 0 or rule.kind == "mute" and a.kind == "level" and a.amount > 0):
            return True
    return rule.kind == "mute" and any(a.parts and _roles(a) & _roles(rule) and a.kind != "mute" for a in asked)


def _song_rule(words: str) -> list[revise.Change]:
    changes, unknown = revise.read(words, _ANY_SONG)
    if unknown or not changes or any(c.kind == "new" for c in changes):
        raise DawError("not_understood", f"That is not clear enough to remember{': ' + '; '.join(unknown) if unknown else ''}.",
                       'Name a part and a direction, such as "softer drums", "less reverb on the melody" or "no hats".')
    return changes


def _effect_rule(words: str) -> dict[str, int]:
    from .fx import samples
    from .fx.recipes import understand
    meant = understand(words, samples.load())
    traits = {k: v for k, v in meant["traits"].items() if v}
    if meant["unknown"] or meant["kind"] or meant["place"] or not traits:
        raise DawError("not_understood", "That is not clear enough to remember for sound effects.", 'Use words of character, such as "darker", "crunchy" or "less echo". To keep it to one kind of sound, say which.')
    return traits


def _clean(text: str, most: int = 200) -> str:
    return " ".join("".join(c if c.isprintable() else " " for c in str(text)).split())[:most]


def _scope(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def remember(likes: str = "", kind: str = "songs", only_for: str = "", choices: dict[str, Any] | None = None, *, learned: bool = False) -> dict[str, Any]:
    """Add a rule. One that says something else about the same thing takes the older one's place."""
    words, scope, data = _clean(likes), _scope(_clean(only_for, 80)), load()
    if choices:
        if kind != "songs" or (wrong := set(choices) - set(CHOICES)):
            raise DawError("invalid_input", "Only songs have these choices." if kind != "songs" else f"This cannot be a habit: {', '.join(sorted(wrong))}.", f"Choose from: {', '.join(CHOICES)}.")
        settings.song(choices)
    if not words and not choices:
        raise DawError("invalid_input", "Say what you like, such as 'softer drums'.")
    new = (_song_rule(words) if kind == "songs" else _effect_rule(words)) if words else []
    rules = []
    for r in data["rules"]:
        same = r["kind"] == kind and r["only_for"] == scope
        if same and words and r["words"]:
            old = _song_rule(r["words"]) if kind == "songs" else _effect_rule(r["words"])
            if any(_collide(a, b) for a in new for b in old) if kind == "songs" else set(new) & set(old):
                continue
        if same and choices and r.get("choices") and not r["words"]:
            left = {k: v for k, v in r["choices"].items() if k not in choices}
            if not left:
                continue
            r = {**r, "choices": left}
        rules.append(r)
    if len(rules) >= MOST_RULES:
        raise DawError("too_many", f"There are {MOST_RULES} rules already.", "Forget one first.")
    rule = {"id": max((r["id"] for r in data["rules"]), default=0) + 1, "kind": kind, "words": words, "only_for": scope, "learned": learned, **({"choices": choices} if choices else {})}
    replaced = [say(r) for r in data["rules"] if r["id"] not in {x["id"] for x in rules}]
    _save({**data, "rules": [*rules, rule]})
    return {"remembered": say(rule), "number": rule["id"], "replaced": replaced, "file": str(path())}


def say(rule: dict[str, Any]) -> str:
    chosen = ", ".join(f"{k}: {('yes' if v else 'no') if isinstance(v, bool) else v}" for k, v in rule.get("choices", {}).items())
    return "; ".join(x for x in (rule["words"], chosen) if x) + (f" (only for {rule['only_for']})" if rule["only_for"] else "")


def show() -> dict[str, Any]:
    data = load()
    return {"rules": [{"number": r["id"], "kind": r["kind"], "rule": say(r), "how": "noticed in your changes" if r["learned"] else "you said so"} for r in data["rules"]],
            "file": str(path()), "note": "These come on top of the defaults of CLI DAW. Updates never change them." if data["rules"] else "Nothing yet: everything sounds as CLI DAW does by itself."}


def forget(number: int | None = None, part: str = "", everything: bool = False) -> dict[str, Any]:
    """Give up one rule, all that touch a part or a kind of work, or everything. The old file is kept under another name."""
    data = load()
    word = _scope(part)
    if sum((number is not None, bool(word), everything)) != 1:
        raise DawError("invalid_input", "Say which: a number, a part such as drums, or everything.")

    def goes(r: dict[str, Any]) -> bool:
        if everything:
            return True
        if number is not None:
            return bool(r["id"] == number)
        if word in (r["kind"], r["only_for"]) or word in r.get("choices", {}):
            return True
        named = {_role(p) for p in revise._targets(word, _ANY_SONG)[0]}
        return r["kind"] == "songs" and bool(r["words"]) and bool(named) and any(_roles(c) & named for c in _song_rule(r["words"]))
    gone = [r for r in data["rules"] if goes(r)]
    if not gone and not (everything and data["noticed"]):
        raise DawError("not_found", "There is no such rule.", "See them with 'daw taste'.")
    aside = _save({**data, "rules": [r for r in data["rules"] if r not in gone], "noticed": [] if everything else data["noticed"]}, keep=True)
    return {"forgotten": [say(r) for r in gone], "left": len(data["rules"]) - len(gone), "old_file": str(aside)}


def _fits(rule: dict[str, Any], about: str) -> bool:
    known = set(_scope(about).split())
    return all(w in known or w.removesuffix("s") in known or f"{w}s" in known for w in rule["only_for"].split())


# ---------------------------------------------------------------- songs

def cue(wishes: dict[str, Any], request: str) -> dict[str, Any]:
    """Habits that the composer has to know before the first note. Whatever the request says stays."""
    result = copy.deepcopy(wishes)
    for r in load()["rules"]:
        if r["kind"] == "songs" and r.get("choices") and _fits(r, request):
            try:
                liked = settings.song(r["choices"])
            except DawError:  # somebody edited the file
                continue
            for k, v in liked.items():
                if k == "sounds":
                    result["sounds"] = {**v, **result.get("sounds", {})}
                elif k == "mood":
                    result.setdefault("mood", v) if not result.get("mood") else None
                else:
                    result.setdefault(k, v)
    return result


def season(project: Project, request: str) -> list[str]:
    """Carry out the rules on a song that was just composed. Gives those that did something."""
    rules = [r for r in load()["rules"] if r["kind"] == "songs" and r["words"]]
    if not rules:
        return []
    asked = [*revise.read(request, _ANY_SONG)[0], *revise.read(request, project.song)[0]]
    spec = project.song.get("composition", {}).get("spec", {})
    about = " ".join([request, *(str(spec.get(k, "")) for k in ("guitar", "template", "groove", "scene")), *map(str, spec.get("mood", []))])
    changes: list[revise.Change] = []
    done = []
    for r in rules:
        if not _fits(r, about):
            continue
        mine = [c for c in revise.read(r["words"], project.song)[0] if c.kind != "new" and not _opposed(c, asked)]
        if mine:
            # a rule for this kind of song counts more than a general one
            changes = [c for c in changes if not (r["only_for"] and any(_collide(c, m) for m in mine))] + mine
            done.append(say(r))
    if changes:
        revise.carry_out(project, changes, "Your taste")
    return done if changes else []


# ---------------------------------------------------------------- sound effects

def flavor(phrase: str, asked: dict[str, Any]) -> tuple[str, list[str]]:
    """Words to add to what was asked for, where the request says nothing about them."""
    more, done, taken = [], [], {k for k, v in asked["traits"].items() if v}
    for r in sorted(load()["rules"], key=lambda r: not r["only_for"]):
        if r["kind"] != "effects" or not r["words"] or not _fits(r, f"{phrase} {asked['kind']}"):
            continue
        try:
            traits = _effect_rule(r["words"])
        except DawError:
            continue
        if not set(traits) & taken:
            more.append(r["words"])
            done.append(say(r))
            taken |= set(traits)
    return ", ".join([phrase, *more]), done


# ---------------------------------------------------------------- habits

def notice(kind: str, where: str, request: str, about: str = "") -> list[str]:
    """Remember how something was changed. Gives what has become a rule, or stopped being one."""
    if kind == "songs":
        found = []
        for c in revise.read(request, _ANY_SONG)[0]:
            roles = _roles(c)
            part = "drums" if len(roles) > 1 and roles <= {*compose.DRUMS, "timpani"} else roles.pop() if len(roles) == 1 else "" if not roles else None
            if c.kind in SAID and part is not None:
                found.append((c.kind, 1 if c.amount > 0 else -1, part))
    else:
        from .fx import samples
        from .fx.recipes import understand
        found = [(k, 1 if v > 0 else -1, about) for k, v in understand(request, samples.load())["traits"].items() if v]
    if not found:
        return []
    data, news = load(), []
    for what, way, part in found:
        note = {"kind": kind, "where": _clean(where), "what": what, "way": way, "part": part}
        data["noticed"] = [*data["noticed"], note][-MOST_NOTES:]

        def alike(n: dict[str, Any], direction: int) -> bool:
            return bool(n["kind"] == kind and n["what"] == what and n["way"] == direction and (kind == "effects" or n["part"] == part))
        mine, other = ([n for n in data["noticed"] if alike(n, d)] for d in (way, -way))
        against = [r for r in data["rules"] if r["learned"] and r["words"] == _habit(kind, what, -way, part)]
        if against and len({n["where"] for n in mine}) >= AGAINST:
            data["rules"] = [r for r in data["rules"] if r not in against]
            data["noticed"] = [n for n in data["noticed"] if n not in mine and n not in other]
            news += [f"No longer: {say(r)}" for r in against]
        elif len({n["where"] for n in mine}) >= OFTEN and not other:
            words = _habit(kind, what, way, part)
            parts = {n["part"] for n in mine}
            scope = parts.pop() if kind == "effects" and len(parts) == 1 else ""
            data["noticed"] = [n for n in data["noticed"] if n not in mine]
            if _known(data, kind, words, scope) or len(data["rules"]) >= MOST_RULES:
                continue
            rule = {"id": max((r["id"] for r in data["rules"]), default=0) + 1, "kind": kind, "words": words, "only_for": _scope(scope), "learned": True}
            data["rules"] = [*data["rules"], rule]
            news.append(f"From now on: {say(rule)}")
    _save(data)
    return news


def _known(data: dict[str, Any], kind: str, words: str, scope: str) -> bool:
    """Whether a rule speaks about this already. What a person said is never overruled by what they do."""
    new = _song_rule(words) if kind == "songs" else _effect_rule(words)
    for r in data["rules"]:
        if r["kind"] != kind or not r["words"] or r["only_for"] not in ("", _scope(scope)):
            continue
        old = _song_rule(r["words"]) if kind == "songs" else _effect_rule(r["words"])
        if any(_collide(a, b) for a in new for b in old) if kind == "songs" else set(new) & set(old):
            return True
    return False


def _habit(kind: str, what: str, way: int, part: str) -> str:
    """The plain words of a habit. It is only half a step, because nobody said it in so many words."""
    if kind == "effects":
        from .fx.recipes import TRAITS
        words = TRAITS[what][0 if way > 0 else 1].split()
        return ("close" if words[0] == "near" else words[0]) if words else f"less {TRAITS[what][0].split()[0]}"  # "near" is read as part of a place
    word = SAID[what][0 if way > 0 else 1]
    if what in ("space", "echo"):
        return f"slightly {word}{f' on the {part}' if part else ''}"
    return f"slightly {word}{f' {part}' if part and what != 'speed' else ''}"


def unnotice(kind: str, where: str) -> None:
    """A change that was taken back says nothing about taste."""
    data = load()
    mine = [i for i, n in enumerate(data["noticed"]) if n["kind"] == kind and n["where"].partition("/")[0] == _clean(where)]
    if mine:
        data["noticed"].pop(mine[-1])
        _save(data)

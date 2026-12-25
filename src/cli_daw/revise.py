"""Changes a finished song from plain words, such as "softer drums, brighter melody, more reverb on the keys".

Each wish becomes a small, bounded change to the parts that were named, and to nothing else. Words that were not
understood are reported, and are never guessed at. Everything runs on this computer, without an AI service.
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import airwindows, assemble, bounce, compose, edit, meter, production
from .errors import DawError
from .project import Project
from .song import MASTER, Song, find
from .timeline import Timeline

ROLES = {"drums": (compose.DRUMS + ("timpani",), "drums?|drum ?kit|beats?|percussion"), "kick": (("kick",), "kick drums?|bass drums?|kicks?"),
         "snare": (("snare",), "snare drums?|snares?|claps?"), "hat": (("hat",), "(?:hi-?)?hats?|hi hats?|cymbals?"), "perc": (("perc",), "shakers?|perc"),
         "bass": (("bass",), "bass(?:line)?|low end"), "lead": (("lead",), "melody|melodies|lead|leads|tune"), "counter": (("counter",), "counter ?melody|second melody"),
         "keys": (("keys",), "keys|keyboards?"), "pad": (("pad",), "pads?|chords"), "texture": (("texture",), "textures?|atmosphere|ambience|background"),
         "horns": (("horns",), "horns?|brass"), "winds": (("winds",), "winds|woodwinds?")}
LAYER = {"drums": "drums", "kick": "drums", "snare": "drums", "hat": "drums", "bass": "bass", "lead": "melody", "keys": "keys", "pad": "harmony", "texture": "texture"}
# What each wish does: the kind of change and its size. The first word list makes it larger, the second smaller.
WISHES = {"level": (3.0, "loud(?:er)?|up|strong(?:er)?|forward|prominent|present", "soft(?:er)?|quiet(?:er)?|down|gentl(?:e|er)|subtle|subtler|calm(?:er)?|back"),
          "bright": (3.5, "bright(?:er)?|clear(?:er)?|crisp(?:er)?|sharp(?:er)?|air(?:y|ier)|treble|harsh|shrill", "dark(?:er)?|dull(?:er)?|mellow(?:er)?|muffled|warm(?:er)?"),
          "deep": (3.5, "deep(?:er)?|fat(?:ter)?|thick(?:er)?|heav(?:y|ier)|full(?:er)?|low end|bottom|muddy|boomy", "thin(?:ner)?|light(?:er)?"),
          "wide": (0.12, "wide(?:r)?|spread|spacious", "narrow(?:er)?|centered"),
          "space": (4.0, "reverb|wet(?:ter)?|room|distant|far(?:ther)?|further away", "dry(?:er)?|drier|close(?:r)?"),
          "echo": (4.0, "echo(?:es|ey)?|delays?", "(?!)"),
          "speed": (0.08, "fast(?:er)?|quick(?:er)?|speed", "slow(?:er)?")}
SIZES = {"(?<!too )(?:much|a lot|lots|far|way|very|really)": 1.7, "slight(?:ly)?|a (?:little|bit|touch|hair)|somewhat|bit": 0.5}
FLIP = r"too|less|fewer|not (?:so|as|too)|reduce|lower|decrease|cut"
SMALL = set("a an the and but of on in to for with it its is are be i want would like make please more some bit so that than still them they also "
            "can you could should just add give me my this song track music part parts sound sounds at more increase raise turn feel little lot "
            "too much less fewer not as reduce lower decrease cut have has get all everything whole bring put set instrument instruments up down".split())
MOST = {"level": 9.0, "bright": 9.0, "deep": 9.0, "wide": 0.35}  # how far repeated wishes may go


@dataclass(frozen=True)
class Change:
    kind: str  # one of WISHES, or "mute" or "new"
    amount: float
    parts: tuple[str, ...]  # tracks, buses or layers. Empty is the whole song


def _targets(text: str, song: Song) -> tuple[list[str], list[str], str]:
    """The parts that are named, the layers they belong to, and the text without them."""
    ids = {n["id"] for n in [*song["tracks"], *song["buses"]]}
    nodes: list[str] = []
    layers: list[str] = []

    def node_of(role: str) -> list[str]:
        if f"{role}-bus" in ids:
            return [f"{role}-bus"]
        return [t["id"] for t in song["tracks"] if t["id"] == role or re.fullmatch(rf"{role}-\d+", t["id"])]
    for role, (parts, words) in sorted(ROLES.items(), key=lambda r: r[0] != "counter" and r[0] != "kick"):
        text, found = re.subn(rf"\b(?:{words})\b", " ", text)
        if found:
            here = [n for part in parts for n in node_of(part)]
            nodes += here or [f"?{role}"]
            layers += [LAYER[role]] if role in LAYER else []
    for track in song["tracks"]:  # an instrument by its own name, such as piano or trombone
        for word in re.findall(r"[a-z]{4,}", track["name"].lower()):
            if word not in SMALL and re.search(rf"\b{word}s?\b", text):
                nodes += [t["id"] for t in song["tracks"] if re.search(rf"\b{word}\b", t["name"].lower())]
                text = re.sub(rf"\b{word}s?\b", " ", text)
    return list(dict.fromkeys(nodes)), list(dict.fromkeys(layers)), text


def _wishes(text: str) -> tuple[list[tuple[str, float]], str]:
    size = 1.0
    for words, factor in SIZES.items():
        text, found = re.subn(rf"\b(?:{words})\b", " ", text)
        size = factor if found else size
    result = []
    if re.search(r"\b(?:different|new|another|other|rewrite|change)\b", text):
        text = re.sub(r"\b(?:different|new|another|other|rewrite|change)\b", " ", text)
        result.append(("new", 0.0))
    if re.search(r"\b(?:no|without|remove|mute|drop|delete|lose)\b", text):
        rest = re.sub(r"\b(?:no|without|remove|mute|drop|delete|lose|any)\b", " ", text)
        for kind in ("space", "echo"):
            rest, found = re.subn(rf"\b(?:{WISHES[kind][1]})\b", " ", rest)
            if found:
                return [*result, (f"no-{kind}", 0.0)], rest
        return [*result, ("mute", 0.0)], rest
    turned = -1 if re.search(rf"\b(?:{FLIP})\b", text) else 1
    if turned < 0 and re.search(r"\bturn\b", text):
        turned = 1
    for kind, (step, more, less) in WISHES.items():
        for words, sign in ((more, 1), (less, -1)):
            text, found = re.subn(rf"\b(?:{words})\b", " ", text)
            if found and kind not in [k for k, _ in result]:
                result.append((kind, round(step * size * sign * turned, 3)))
    if not result and turned < 0 and re.search(r"\b(?:less|lower|reduce|decrease|cut|fewer|too much|too many)\b", text):
        result.append(("level", round(-3 * size, 3)))
    elif not result and re.search(r"\b(?:more|raise|increase)\b", text):
        result.append(("level", round(3 * size, 3)))
    return result, text


def read(text: str, song: Song) -> tuple[list[Change], list[str]]:
    """The changes that were asked for, and what was not understood."""
    changes: list[Change] = []
    unknown: list[str] = []
    last: list[tuple[str, float]] = []
    waiting: list[tuple[str, list[str], list[str], list[tuple[str, float]]]] = []  # half a wish, finished by the next words

    said_already: set[tuple[str, str]] = set()

    def ask(words: str, parts: list[str], layers: list[str], wishes: list[tuple[str, float]]) -> None:
        missing = [p[1:] for p in parts if p.startswith("?")]
        unknown.extend(f"{m} (this song has none)" for m in missing)
        here = [p for p in parts if not p.startswith("?")]
        if missing and not here:
            return
        for kind, amount in wishes:
            names = layers if kind == "new" else [p for p in here if (kind, p) not in said_already]  # "quieter drums and hats" is one step
            said_already.update((kind, p) for p in names)
            if here and kind != "mute" and not names and kind != "new":
                continue
            if kind in ("mute", "new") and not names:
                unknown.append(f"{words} (say which part)")
            elif kind == "speed" and here:
                unknown.append(f"{words} (only the whole song can change speed)")
            elif kind == "level" and amount > 0 and not here:
                unknown.append(f"{words} (the song already uses its full level; turn single parts down instead)")
            else:
                changes.append(Change(kind, amount, tuple(names)))
    said = re.sub(r"[^a-z0-9,;.&' -]", " ", text.lower())
    for clause in re.split(r"[,;.&]|\b(?:and|but|then|while|plus)\b", said):
        if not clause.strip():
            continue
        # "Bass" in "bass drum" is not the bass, and "low end" belongs to a part when one is named. Parts come first.
        parts, layers, rest = _targets(clause, song)
        wishes, rest = _wishes(rest)
        left = [w for w in re.findall(r"[a-z][a-z'-]+", rest) if w not in SMALL]
        if re.match(r"\s*(?:please )?(?:keep|leave)\b", clause):
            continue  # nothing else is ever touched
        if left and not (wishes and parts):  # "softer guitar" must not soften the whole song
            unknown.append(" ".join(clause.split()))
            last = []
            continue
        unknown += left
        if not wishes and parts and last:
            wishes = last  # "softer drums and bass"
        if not wishes:
            waiting.append((clause.strip(), parts, layers, []))  # "drums and bass louder"
            continue
        if not parts and all(k not in ("speed", "space", "echo") for k, _ in wishes):
            waiting.append((clause.strip(), [], [], wishes))  # "darker, wider pads"
            last = wishes
            continue
        if parts:
            for words, their_parts, their_layers, their_wishes in waiting:
                if their_wishes:
                    wishes = [*their_wishes, *(w for w in wishes if w[0] not in [k for k, _ in their_wishes])]
                else:
                    parts, layers = [*their_parts, *parts], [*their_layers, *layers]
            waiting = []
        last = wishes
        ask(clause.strip(), parts, layers, wishes)
    for words, parts, layers, wishes in waiting:
        if wishes:
            ask(words, parts, layers, wishes)
        else:
            unknown.append(words)
    return changes, list(dict.fromkeys(unknown))


def _setting(project: Project, node: Song, effect: str) -> tuple[Song, dict[str, float]]:
    """This node's own effect for revisions and its settings. The composer's effects stay as they are."""
    name = f"{node['id']}-revise-{effect.lower()}"
    inserts = node.setdefault("inserts", [])
    item = next((i for i in inserts if i["id"] == name), None)
    if item is None:
        item = {"id": name}
        if node["id"] == MASTER and inserts:  # before the limiter, so that it still catches the peaks
            inserts.insert(len(inserts) - 1, item)
        else:
            inserts.append(item)
        return item, dict(airwindows.EFFECTS[effect])
    data = (project.root / item["state"]["file"]).read_bytes()
    return item, dict(zip(airwindows.EFFECTS[effect], airwindows.settings_of(data)))


def _apply(project: Project, song: Song, change: Change) -> list[str]:
    by, done = change.amount, []
    if change.kind == "speed":
        old = song["tempo_map"][0]["bpm"]
        factor = max(40, min(220, old * (1 + by))) / old
        for point in song["tempo_map"]:
            point["bpm"] = round(point["bpm"] * factor, 2)
        for bus in song["buses"]:
            if any(i["id"] == "tape-echo" for i in bus.get("inserts", [])):  # the echoes stay in time
                fresh = {i["id"]: i for i in production.echo(project, song["tempo_map"][0]["bpm"])}
                bus["inserts"] = [fresh.get(i["id"], i) for i in bus["inserts"]]
        return [f"Tempo: {old:g} to {song['tempo_map'][0]['bpm']:g} BPM"]
    nodes = [find(song, p) for p in change.parts] or [find(song, MASTER)]
    for node in nodes:
        name = "The whole song" if node["id"] == MASTER else node["name"]
        if change.kind == "mute":
            node["mute"] = True
            done.append(f"{name}: muted")
        elif change.kind == "level":
            old = node.get("gain_db", 0.0)
            node["gain_db"] = round(max(-60.0, min(24.0, old + by)), 2)
            done.append(f"{name}: {node['gain_db'] - old:+.1f} dB")
        elif change.kind in ("bright", "deep"):
            item, now = _setting(project, node, "Parametric")
            band, place = ("treble", production.eq((80, 0), (3500, 0), (6000, 0))) if change.kind == "bright" else ("low", production.eq((130, 0), (3500, 0), (6000, 0)))
            before = production.eq_db(now[band])
            after = max(-MOST[change.kind], min(MOST[change.kind], before + by))
            now |= {f"{band}-freq": place[1][f"{band}-freq"], band: production.eq_gain(after)}
            item |= edit.airwindows_spec(project, "Parametric", now)
            done.append(f"{name}: {after - before:+.1f} dB {'above 6 kHz' if band == 'treble' else 'around 130 Hz'}")
        elif change.kind == "wide":
            item, now = _setting(project, node, "Wider")
            before = now["width"]
            now["width"] = max(0.5 - MOST["wide"], min(0.5 + MOST["wide"], before + by))
            item |= edit.airwindows_spec(project, "Wider", now)
            done.append(f"{name}: {'wider' if now['width'] > before else 'narrower' if now['width'] < before else 'as wide as it may get'}")
        else:
            done += _send(song, node, change, name)
    return done


def _send(song: Song, node: Song, change: Change, name: str) -> list[str]:
    """More or less of a shared reverb or echo. For the whole song, the return itself is turned."""
    kind = change.kind.removeprefix("no-")
    ids = [b["id"] for b in song["buses"]]
    shared = next((b for b in (("space", "plate", "room", "reverb") if kind == "space" else ("echo", "delay")) if b in ids), None)
    label = "reverb" if kind == "space" else "echo"
    longer = ["far"] if kind == "space" and "far" in ids and shared != "far" else []  # a synth tune has a longer one as well
    if shared is None:
        raise DawError("not_found", f"This song has no shared {label}.", "Add one with 'daw bus add' and 'daw effect'.")
    if node["id"] == MASTER:
        if change.kind.startswith("no-"):
            for reverb in (shared, *longer):
                find(song, reverb)["mute"] = True
            return [f"All {label}: off"]
        for bus in (find(song, reverb) for reverb in (shared, *longer)):
            bus["gain_db"] = round(max(-60.0, min(24.0, bus.get("gain_db", 0) + change.amount)), 2)
        return [f"All {label}: {change.amount:+.1f} dB"]
    if node["id"].startswith(f"{shared}-") or node["id"] == shared:
        return []
    sends = node.setdefault("sends", [])
    send = next((s for s in sends if s["bus"] == shared), None)
    if change.kind.startswith("no-"):
        node["sends"] = [s for s in sends if s["bus"] not in (shared, *longer)]
        return [f"{name}: no {label}"]
    if send is None:
        if change.amount < 0:
            return [f"{name}: has no {label} already"]
        sends.append({"bus": shared, "level_db": -14.0})
        return [f"{name}: {label} added at -14 dB"]
    for other in (s for s in sends if s["bus"] in longer):
        other["level_db"] = round(max(-60.0, min(6.0, other["level_db"] + change.amount)), 2)
    old = send["level_db"]
    send["level_db"] = round(max(-60.0, min(6.0, old + change.amount)), 2)
    return [f"{name}: {send['level_db'] - old:+.1f} dB of {label}"]


def run(project: Project, words: str, *, save: bool = True, hear: bool = False) -> dict[str, Any]:
    changes, unknown = read(words, project.song)
    if not changes:
        raise DawError("not_understood", "None of that was understood, so nothing was changed" + (f": {'; '.join(unknown)}." if unknown else "."),
                       'Name a part and a direction, like "softer drums", "brighter melody" or "less reverb on the keys".')
    song, done = copy.deepcopy(project.song), []
    for change in changes:
        if change.kind != "new":
            done += _apply(project, song, change)
    layers = list(dict.fromkeys(p for c in changes if c.kind == "new" for p in c.parts))
    if layers and "composition" not in song:
        raise DawError("not_composed", "Only songs from 'daw compose' can get newly written parts.", "Nothing was changed.")
    project.check(song)
    result: dict[str, Any] = {"understood": done + [f"{layer.capitalize()}: written anew" for layer in layers], "not_understood": unknown,
                              "saved": save, "revision": project.head["revision"]}
    before = copy.deepcopy(project.song)
    if save:
        if song != project.song:
            project.commit(song, f"Revise: {words}"[:200])
        for layer in layers:
            assemble.vary(project, layer)
        result["revision"] = project.head["revision"]
    if hear:
        result["compare"] = _compare(project, before, project.song if save else song)
    return result


def _compare(project: Project, before: Song, after: Song) -> dict[str, Any]:
    """The same bars, before and after, and which parts really changed."""
    from .repair import _Draft
    clock, busiest = Timeline(before), max(before.get("sections", []), key=lambda s: s.get("energy", 0), default={"start_bar": 1, "bars": 8})
    first = busiest["start_bar"]
    span = clock.span(f"{first}:{first + min(8, busiest['bars']) - 1}")
    span = (span[0], min(span[1], before["length_ticks"]))
    heard = []
    for label, song in (("before", before), ("after", after)):
        made = bounce.run(_Draft(project, song), span=span, label=f"revise-{label}", stems=True)  # type: ignore[arg-type]
        heard.append((made, {f["node"]: meter.read_float(Path(made["folder"]) / f["file"]) for f in made["files"] if f["role"] == "stem"}))
    changed = []
    for name in sorted({*heard[0][1], *heard[1][1]}):
        a, b = (h[1].get(name) for h in heard)
        if a is None or b is None or len(a) != len(b) or abs(a - b).max() > 1e-4:
            changed.append(name)
    return {"before": f"{heard[0][0]['folder']}/master.wav", "after": f"{heard[1][0]['folder']}/master.wav", "parts_that_changed": changed}

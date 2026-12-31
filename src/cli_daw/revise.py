"""Changes a finished song from plain words, such as "softer drums, brighter melody, more reverb on the keys".

Each wish becomes a small, bounded change to the parts that were named, and to nothing else. Words that were not
understood are reported, and are never guessed at. Everything runs on this computer, without an AI service.
"""

from __future__ import annotations

import copy
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from . import airwindows, assemble, bounce, breaks, compose, edit, evidence, meter, production, thesaurus
from .errors import DawError
from .project import Project
from .song import MASTER, Song, find
from .timeline import Timeline

ROLES = {"drums": (compose.DRUMS + ("timpani", breaks.PART), "drums?|drum ?kit|beats?|percussion"), "kick": (("kick",), "kick drums?|bass drums?|kicks?"),
         "break": ((breaks.PART,), "(?:sampled )?break ?beats?|(?:drum )?breaks?|sampled drums?"), "snare": (("snare",), "snare drums?|snares?|claps?"), "hat": (("hat",), "(?:hi-?)?hats?|hi hats?|cymbals?"), "perc": (("perc",), "shakers?|perc"),
         "bass": (("bass",), "bass(?:line)?|low end"), "lead": (("lead",), "melody|melodies|lead|leads|tune"), "counter": (("counter",), "counter ?melody|second melody"),
         "keys": (("keys",), "keys|keyboards?"), "pad": (("pad",), "pads?|chords"), "texture": (("texture",), "textures?|atmosphere|ambience|background"),
         "horns": (("horns",), "horns?|brass"), "winds": (("winds",), "winds|woodwinds?")}
LAYER = {"drums": "drums", "break": "drums", "kick": "drums", "snare": "drums", "hat": "drums", "bass": "bass", "lead": "melody", "keys": "keys", "pad": "harmony", "texture": "texture"}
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
_WISH = re.compile("|".join(f"(?:{words})" for _, *both in WISHES.values() for words in both))  # "soft" in the name of a sound is no name
MOST = {"level": 9.0, "bright": 9.0, "deep": 9.0, "wide": 0.35}  # how far repeated wishes may go
SHELF = 50  # dB of treble over the whole way of the control, measured on noise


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
    # An instrument by its own name, such as piano or trombone. "Electric guitar" is the track that has both words, and not the electric bass as well.
    names = {t["id"]: {w.removesuffix("s") for w in re.findall(r"[a-z]{4,}|sax", t["name"].lower()) if w not in SMALL and not _WISH.fullmatch(w)} for t in song["tracks"]}
    said = {w for words in names.values() for w in words if re.search(rf"\b{w}s?\b", text)}
    if said:
        most = max(len(said & words) for words in names.values())
        nodes += [i for i, words in names.items() if len(said & words) == most]
        text = re.sub(rf"\b(?:{'|'.join(sorted(said))})s?\b", " ", text)
    if re.search(r"\bstrings?\b", text) and (bowed := [i for i, words in names.items() if words & {"violin", "viola", "cello", "string"}]):
        nodes += bowed
        text = re.sub(r"\bstrings?\b", " ", text)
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
    text = thesaurus.simple(text)
    if flavors := thesaurus.find(text, refused=True):
        text = thesaurus.without(text)
    for kind, (step, more, less) in WISHES.items():
        for words, sign in ((more, 1), (less, -1)):
            text, found = re.subn(rf"\b(?:{words})\b", " ", text)
            if found and kind not in [k for k, _ in result]:
                result.append((kind, round(step * size * sign * turned, 3)))
    result += [(kind, round(WISHES[kind][0] * by * size * turned, 3)) for kind, by in thesaurus.turns(flavors).items() if kind not in [k for k, _ in result]]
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
        elif change.kind == "bright":  # a shelf, so that everything up there moves. The Parametric only has narrow bands
            item, now = _setting(project, node, "Baxandall2")
            before = (now["treble"] - 0.5) * SHELF
            after = max(-MOST["bright"], min(MOST["bright"], before + by))
            now["treble"] = 0.5 + after / SHELF
            item |= edit.airwindows_spec(project, "Baxandall2", now)
            done.append(f"{name}: {after - before:+.1f} dB above 4 kHz")
        elif change.kind == "deep":
            item, now = _setting(project, node, "Parametric")
            before = production.eq_db(now["low"])
            after = max(-MOST["deep"], min(MOST["deep"], before + by))
            now |= {"low-freq": production.eq((130, 0), (3500, 0), (6000, 0))[1]["low-freq"], "low": production.eq_gain(after)}
            item |= edit.airwindows_spec(project, "Parametric", now)
            done.append(f"{name}: {after - before:+.1f} dB around 130 Hz")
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
    result: dict[str, Any] = {"changes": [asdict(c) for c in changes], "understood": done + [f"{layer.capitalize()}: written anew" for layer in layers], "not_understood": unknown,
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


def carry_out(project: Project, changes: list[Change], why: str) -> list[str]:
    """Changes that are known already, such as the user's taste. They are left out where a lock comes first."""
    song = copy.deepcopy(project.song)
    done = [line for c in changes if c.kind != "new" for line in _apply(project, song, c)]
    if song != project.song:
        try:
            project.check(song)
        except DawError:
            return []
        project.commit(song, why)
    return done


def flavored(project: Project) -> list[str]:
    """Turn the mix of a new song the way the words in its request ask for, such as "smoky" or "golden"."""
    names = project.song.get("composition", {}).get("spec", {}).get("flavors", [])
    changes = [Change(kind, round(WISHES[kind][0] * by, 3), ()) for kind, by in thesaurus.turns([n for n in names if n in thesaurus.FLAVORS]).items()]
    return carry_out(project, changes, f"Flavor: {', '.join(names)}") if changes else []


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


CORRECTIONS = 2  # how often a change is taken further when the render does not show it
ENOUGH = 0.4  # the part of a wished step that must be there


def measured(project: Project) -> dict[str, Any]:
    """A report about every part of the song as it is now."""
    return evidence.kept(project) or evidence.analyze(project, Path(bounce.run(project, stems=True)["folder"]).name, ["all"], "quick")


def _exported(song: Song, parts: tuple[str, ...]) -> list[str]:
    """The stems that hold the parts of a wish. Tracks are not exported on their own, but a group is, once all of its tracks were named."""
    group = {t["id"]: t["output"] for t in song["tracks"] if t.get("output", MASTER) != MASTER}
    complete = {b for b in group.values() if all(t in parts for t, out in group.items() if out == b)}
    return list(dict.fromkeys(group[p] if group.get(p) in complete else p for p in parts))


def _shown(change: Change, before: dict[str, Any], after: dict[str, Any]) -> list[dict[str, Any]]:
    """What the audio says about one wish: the value that should have moved, where it was and where it is."""
    found = []
    for part in change.parts or ("master",):
        old = new = None
        step = 0.0
        a, b = (r["sources"].get(part) for r in (before, after))
        said: dict[str, Any] = {"part": part.removesuffix("-bus"), "wish": change.kind, "as_asked": None}
        if a and b and change.kind == "level":
            old, new = a["loudness"]["average_lufs"], b["loudness"]["average_lufs"]
            said |= {"value": "loudness.average_lufs", "before": old, "after": new}
            step = change.amount
        elif a and b and change.kind in ("bright", "deep"):
            band = "air" if change.kind == "bright" else "bass"
            old, new = a["bands"][band]["level_db"], b["bands"][band]["level_db"]
            said |= {"value": f"bands.{band}.level_db", "before": old, "after": new}
            step = change.amount
            if max(a["bands"][band]["share"] or 0, b["bands"][band]["share"] or 0) < 1e-4:
                said["note"] = f"This part has almost nothing {'above 6 kHz' if band == 'air' else 'around 100 Hz'}, so the change can hardly be heard."
        elif a and b and change.kind == "wide":
            old, new = (sum((v["share"] or 0) * (v["side"] or 0) for v in s["bands"].values()) for s in (a, b))
            said |= {"value": "bands.side", "before": round(old, 4), "after": round(new, 4)}
            step = 0.01 if change.amount > 0 else -0.01
        elif change.kind == "speed":
            old, new = (r["sources"]["master"]["samples"][1] / r["sources"]["master"]["sample_rate"] for r in (before, after))
            said |= {"value": "seconds", "before": round(old, 1), "after": round(new, 1)}
            step = -0.02 * old if change.amount > 0 else 0.02 * old
        elif change.kind in MOST:
            said["note"] = "It is not exported on its own, so this change was not measured."
        else:  # a reverb is heard in the part that carries it, and a new tune cannot be judged by numbers
            continue
        if old is not None and new is not None and "note" not in said:
            said["as_asked"] = (new - old) * (1 if step > 0 else -1) >= ENOUGH * abs(step)
        found.append(said)
    return found


def prove(project: Project, words: str) -> dict[str, Any]:
    """Change the song, listen to the result by measuring it, and go a little further where the change does not show.

    At most two corrections, only to the parts that were named, and to the master when it became too loud for a clean file.
    """
    before = evidence.kept(project)
    done = run(project, words)
    changes = [Change(c["kind"], c["amount"], tuple(_exported(project.song, tuple(c["parts"])))) for c in done["changes"]]
    corrected: list[str] = []
    after = measured(project)
    if before is None:
        return {**done, "proof": {"compared": False, "why": "The version before this one was never measured.", "warnings": after["warnings"]}}
    for _ in range(CORRECTIONS):
        song = copy.deepcopy(project.song)
        weak = [Change(c.kind, c.amount, tuple(p for p in c.parts if any(s["part"] == p.removesuffix("-bus") and s["as_asked"] is False for s in _shown(c, before, after))))
                for c in changes if c.kind in MOST and c.parts]
        steps = [line for c in weak if c.parts for line in _apply(project, song, c)]
        peak, earlier = (r["sources"]["master"]["loudness"]["true_peak_dbtp"] for r in (after, before))
        if peak is not None and peak > -0.5 and peak > (earlier if earlier is not None else -99) + 0.1:
            find(song, MASTER)["gain_db"] = round(find(song, MASTER).get("gain_db", 0.0) - peak - 1.0, 2)
            steps.append(f"The whole song: {-peak - 1:+.1f} dB, because it had become too loud for a clean file")
        if not steps or song == project.song:
            break
        try:
            project.check(song)
        except DawError:  # a lock comes first
            break
        project.commit(song, f"Correct: {words}"[:200])
        corrected += steps
        after = measured(project)
    against = evidence.compare(before, after)
    others = [n.removesuffix("-bus") for n in before["sources"] if n in after["sources"] and n not in ("master", "mix") and not any(n in c.parts for c in changes)
              and any(d["what"] == "loudness" for d in evidence.compare(before, after, n)["changed"])]
    return {**done, "revision": project.head["revision"], "proof": {
        "compared": True, "wishes": [s for c in changes for s in _shown(c, before, after)], "corrections": corrected, "whole_song": against["changed"][:12], "got_worse": against["worse"],
        "parts_that_also_changed": others if all(c.kind != "speed" for c in changes) else []}}


def said(proof: dict[str, Any]) -> list[str]:
    """The proof for a person."""
    if not proof["compared"]:
        return [proof["why"], *(f"Warning: {w}" for w in proof["warnings"])]
    answer = {True: "as asked", False: "NOT as asked", None: "cannot be judged"}
    named = {"level": ("loudness", 1, " LUFS"), "bright": ("highs", 1, " dB"), "deep": ("lows", 1, " dB"), "wide": ("share of sound at the sides", 100, "%"), "speed": ("length", 1, " s")}
    lines = []
    for s in proof["wishes"]:
        words = []
        if "value" in s and s["before"] is not None and s["after"] is not None:
            what, times, unit = named[s["wish"]]
            words.append(f"{what} {s['before'] * times:.1f}{unit} to {s['after'] * times:.1f}{unit}, {answer[s['as_asked']]}.")
        lines.append(f"Checked, {s['part']}: {' '.join([*words, *([s['note']] if 'note' in s else [])]) or 'it was too quiet to measure.'}")
    lines += [f"Went further. {c}" for c in proof["corrections"]] + [f"Worse: {w}" for w in proof["got_worse"]]
    return lines + ([f"These changed as well: {', '.join(proof['parts_that_also_changed'])}"] if proof["parts_that_also_changed"] else [])

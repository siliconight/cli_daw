"""Turns a composed score into a project: chosen sounds, layers, channel strips, levels and movement."""

from __future__ import annotations

import copy
import dataclasses
import shutil
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from . import airwindows, bassist, bounce, breaks, character, compose, drummer, edit, engine, guitar, intent, machine, meter, orchestra, originality, perform, players, production, progress, pulse, restraint, riffs, sounds, tune
from .errors import BLOCKED, DawError
from .files import sha256
from .project import Project
from .song import Song
from .timeline import Timeline
from .wavefile import encode

ROLE_OF = {"counter": "lead"}  # which kind of sound a part uses, when the names differ
STRIP_OF = {"horns": "pad", "winds": "pad", "timpani": "piano", "counter": "keys", "hat": "hats", "perc": "hats"}
PANS = {"pad": (-0.35, 0.35, 0), "texture": (0, 0.2), "keys": (-0.4, 0.4), "lead": (0, 0.35, -0.4), "counter": (-0.25,),
        "bass": (0, 0, 0), "kick": (0, 0), "snare": (0.04, 0), "hat": (-0.2,), "perc": (0.35,)}
SENDS = {"pad": -9, "texture": -5, "keys": -9, "lead": -8, "counter": -6, "bass": -20, "snare": -13, "hat": -19, "perc": -10}
# How much of each part is echoed. Sounds as they come from a synth or a sample are too dry to live.
ECHOES = {"lead": -7, "counter": -9, "keys": -9, "pad": -15}
# Players in a small room bring their own air. A bare synth does not: over them it stands dry, in front of the music. So it gets all of its
# echo and a longer space, and the piano a little of the same, which puts both in one place.
FAR = {"lead": -13, "counter": -13, "keys": -23}  # that return gives back 6 dB more than it gets
ENTRY = {"lead": (0, 0.5, 0.85), "kick": (0, 0.7), "snare": (0, 0.6)}  # energy a section needs for each layer
STEEL_BACK, STEEL_TOUCH = 5, 0.75  # dB that a steel guitar with the tune steps back, and how firmly it is picked
NO_AMP = "Our guitar amplifier is missing, so the electric guitar sounds bare. Install CLI DAW again to bring it back."
NO_STRIP = "Airwindows Consolidated is not installed, so the parts are not driven."
PIANO_DROP = 7  # a synth under a piano is a glow around it, not a second instrument
LAYER_DROP = (0, 3, 4)  # how far the second and third layers sit under the first, in dB
SUB_DROP = 5  # a sub measures quieter than it feels, so it sits this far under the layer that carries the tone
DEEP_DROP = (3, 6)  # in slow styles the sub leads instead, and the layers with tone sit this far under it
DEEP_TONE = 420  # Hz, where those layers are cut above, so the bass is felt more than it is heard
REAL_LAYERS = 3  # the fewest recorded layers in a song, not counting drums
ATTEMPTS = 6


def _deep(score: compose.Score) -> bool:
    """Whether the bass is mostly a sub. A driving riff has to be heard, so it keeps its tone."""
    return score.base["bass"] not in ("pulse", "engine") and score.spec.get("sounds", {}).get("bass") != "open"


def _drop(layers: list[sounds.Sound], i: int, sub: int | None = None, deep: bool = False) -> int:
    if "seat" in layers[i]:
        return layers[i]["seat"]["drop"]
    if sub is not None and len(layers) > 1:
        if deep:
            return 0 if i == sub else DEEP_DROP[min(1, sum(n != sub for n in range(i)))]
        return SUB_DROP if i == sub else LAYER_DROP[sum(n != sub for n in range(i))]
    return PIANO_DROP if i and sounds.piano_of(layers[0]) else LAYER_DROP[i]


def bass_shape(score: compose.Score, real: dict[str, list[bool]]) -> str:
    """When the bass gets a high cut, so that only a low sub is left.

    `pure`: the whole bass is a sub. It was asked for, or long notes sit under a low piano, which
    already fills the range above. `split`: one synth layer is the sub and the others leave the
    lowest octave to it, so the bass is deep and still heard on small speakers. `open`: no cut,
    because a single layer has to carry the tone too.
    """
    wishes = score.spec.get("sounds", {})
    wanted = wishes.get("bass")
    if "bass" not in score.parts or wanted == "open" or score.base.get("seated"):
        return "open"
    if wanted == "sub":
        return "pure"
    if wishes.get("recorded") == "all":
        return "open"
    if score.base["bass"] == "sustain" and "keys" in real and _piano(score, real["keys"][0]):
        return "pure"
    return "split" if score.base["layers"].get("bass", 1) > 1 else "open"


def _sub_layer(score: compose.Score, shape: str) -> int | None:
    """The first layer is the sub, so quiet sections have only that. A driving riff keeps its tone first."""
    if shape == "split" and score.base["bass"] in ("pulse", "engine"):
        return score.base["layers"]["bass"] - 1
    return None if shape == "open" else 0


def _bass_filters(project: Project, score: compose.Score, i: int, sub: int) -> list[dict[str, Any]]:
    """The high cut follows the notes: the root notes pass, and what lies above them does not."""
    pitches = sorted(n.pitch for notes in score.parts["bass"].values() for n in notes)
    top = 440 * 2 ** ((pitches[len(pitches) * 3 // 4] - 69) / 12)
    hz = max(80.0, min(130.0, 1.5 * top))
    rate = project.song["sample_rate"]
    if i == sub:
        cuts = {"sub": production.cut_above(hz, rate)}
    else:
        cuts = {"cut": production.cut_below(90), **({"soften": production.cut_above(DEEP_TONE, rate)} if _deep(score) else {})}
    return [*({"id": f"bass-{i + 1}-{name}", **edit.airwindows_spec(project, *cut)} for name, cut in cuts.items()),
            *(production.flanger(project, f"bass-{i + 1}") if i != sub and machine.pushes(score) else [])]


def _strip(project: Project, part: str, layers: list[sounds.Sound], mood: list[str], role: str | None = None) -> list[dict[str, Any]]:
    """The standard strip for the part, adjusted to these sounds and this mood."""
    asked, role = role, role or STRIP_OF.get(part, part)
    piano = sounds.piano_of(layers[0]) if role in ("keys", "lead") else None
    played = not asked and not piano and part not in (*compose.DRUMS, "bass") and sum("recorded" in s for s in layers) * 2 > len(layers)
    if played and part != "timpani":
        role = "played-lead" if part in ("lead", "counter") else "played"
    role = piano or role
    top = max(max(s["m"]["bands"][3], s["m"]["bands"][4]) for s in layers)
    air = max(-3.0, min(9.0, 4 + (-16 - top) * 0.45))  # dull sounds get more air, bright ones get less
    if played:  # above 7 kHz most recordings hold little but noise, and a melody there stands apart from the others
        air = max(-7.0, min(-1.0, air - 4)) if part in ("lead", "counter") else max(-2.0, min(2.0, air))
    drive = 0.03 * (len({"gritty", "aggressive", "energetic", "warm"} & set(mood)) - len({"serene", "cold"} & set(mood)))
    chain = []
    for effect, settings in production.ROLES[role]:
        settings = dict(settings)
        if effect == "Parametric" and part not in ("kick", "bass") and not piano:
            settings["treble"] = production._gain(air)
        if effect == "Mackity":
            settings["input"] = round(max(0.12, min(0.3, settings["input"] + drive)), 3)
        chain.append((effect, edit.airwindows_spec(project, effect, settings)))
    return production.numbered(part, chain)


def choose_sounds(score: compose.Score, library: dict[str, Any]) -> dict[str, list[sounds.Sound]]:
    spec, base = score.spec, score.base
    seed = f"{spec['template']}/{spec.get('seeds', {}).get('sounds', spec['seed'])}"
    wanted = spec.get("sounds", {})
    avoid = {t for word in spec["avoid"] for t in
             ([word] if word not in sounds.WORDS else [k for k, v in sounds.WORDS[word].items() if v >= 1])}
    result: dict[str, list[sounds.Sound]] = {}
    if base.get("seated"):
        return orchestra.cast(score, library, avoid=sorted({*avoid, "electric-piano"}), synths=wanted.get("synths"), exclude=set(wanted.get("exclude", [])))
    real = _real(score)
    shape = bass_shape(score, real)
    piano, warm = _piano(score, real["keys"][0]) if "keys" in real else None, _warm_chords(score)
    for part in (p for p in ("pad", "bass", "lead", "keys", "texture", "counter", *compose.DRUMS) if p in score.parts):
        family = [s for p, chosen in result.items() for s in chosen
                  if (p in compose.DRUMS) == (part in compose.DRUMS)]
        used = Counter(s["synth"] for s in family)
        count = len(real[part])
        cast = players.cast(base, spec, part)
        tone = int(part == "bass" and count > 1 and not _sub_layer(score, shape))  # which layer of a bass is not the sub
        like = {tone: cast} if cast else {0: piano} if part == "keys" and piano else {1: warm} if part == "pad" and warm and count > 1 else None
        if part == "bass" and cast and machine.pushes(score) and (below := _sub_layer(score, shape)) is not None:
            like[below] = machine.SUB
        if part == "bass" and not cast:  # a real bass is bowed under held notes, and plucked in a groove
            like = {i: f"Double bass, {'bowed' if base['bass'] == 'sustain' else 'plucked'}" for i, r in enumerate(real[part]) if r}
        pitches = {n.pitch for notes in score.parts[part].values() for n in notes}
        invited = wanted.get("cast", {}).get(part, [])
        folk = base["keys"] == "guitar" or bool(invited)
        if part == "pad" and len(invited) > 1:  # an organ with a choir behind it
            like = {i: invited[(invited.index(cast) + i) % len(invited)] for i in range(min(count, len(invited)))}
        if folk and part == "keys":
            pitches -= set(guitar.MUTED)  # keys of their own, far below the strings
        margin = 0 if folk and (part != "bass" or invited) else 2
        role = "keys" if cast and part == "lead" else ROLE_OF.get(part, part)
        if cast and part not in compose.DRUMS:  # the first of the band's instruments that has all of these notes
            names = [cast, *(n for n in (*base.get("cast", {}).get(part, []), *base.get("spare", {}).get(part, [])) if n != cast and folk)]
            role, cast = next(((r, n) for n in names for r in dict.fromkeys((role, ROLE_OF.get(part, part)))
                               if (fits := sounds.rank(library, r, like=n, pitches=pitches, margin=margin, synths=wanted.get("synths")))
                               and (not folk or any(s["name"] == n for s in fits))), (role, cast))
            like = {**(like or {}), tone: cast}
        result[part] = sounds.choose(library, role, count, f"{seed}/{part}", real=real[part],
                                     like=like, deep=_sub_layer(score, shape) if part == "bass" else None,
                                     pitches=pitches if part not in compose.DRUMS else None, margin=margin,
                                     mood=spec["mood"] or base["mood"], style=[*base["style"], *spec.get("style", [])],
                                     avoid=sorted({*avoid, "electric-piano"}), beside=family[-4:], used=used, slow=part == "bass" and base["bass"] == "sustain", synths=wanted.get("synths"),
                                     exclude={*wanted.get("exclude", []), *(s["id"] for s in family)})
        if cast and "shift" in result[part][0] and sounds.piano_of(result[part][0]):
            result[part][0]["shift"] = 0  # the band's notes are already written where the instrument is played
    if {"keys", "lead"} <= set(result) and players.cast(base, spec, "lead") == players.cast(base, spec, "keys") != "":
        result["lead"] = [dict(result["keys"][0]), *result["lead"][1:]]  # both hands belong to one player, at one piano
    orchestra.lines_for_mono(result, ENTRY, PANS, LAYER_DROP)
    if (part := base.get("double")) in result:  # a second guitarist on the other side, with the other guitar if there is one. Never a copy
        first = result[part][0]
        other = next((s for name in riffs.ELECTRIC if name != first["name"] and first["name"] in riffs.ELECTRIC
                      for s in sounds.rank(library, "keys", like=name, pitches=pitches_of(score, part), margin=0)), first)
        result[part] = [first, {**other, "shift": 0} if "shift" in other else dict(other)]
    return result


def pitches_of(score: compose.Score, part: str) -> set[int]:
    return {n.pitch for notes in score.parts[part].values() for n in notes} - set(guitar.MUTED)


def _strangers(score: compose.Score, chosen: dict[str, list[sounds.Sound]]) -> list[str]:
    """Who sits in for a member of a folk band, or for an instrument that was asked for. A guitar part played by a piano must never go unnoticed."""
    invited = score.spec.get("sounds", {}).get("cast", {})
    if score.base.get("seated") and orchestra.fights(score):
        return []  # an orchestra at war plays without the guest whose instrument cannot follow
    found = []
    for part, names in (score.base["cast"] if score.base["keys"] == "guitar" else invited).items():
        if part in chosen and part not in compose.DRUMS and score.spec.get("sounds", {}).get("recorded") != "none" and \
                not any({s["name"], s["name"].partition(",")[0]} & {*names, score.spec.get("sounds", {}).get("keys")} or part in invited and any(n.lower() in s["name"].lower() for n in names) for s in chosen[part]):
            found.append(f"The {part} part was written for the {' or '.join(names)}, but is played by the {chosen[part][0]['name']}. 'Add more sounds' in the Start menu brings what is missing.")
    return found


REAL_FIRST = (("keys", 0), ("counter", 0), ("pad", 1), ("lead", 1), ("texture", 0))  # which layers become real when a song has too few


def _real(score: compose.Score) -> dict[str, list[bool]]:
    """Which layers play recordings. Each template has its own chance for each layer.

    Every song is a mix: some parts of the band are always real, and the bottom pad stays a synth.
    """
    wanted, counts = score.spec.get("sounds", {}).get("recorded", "some"), {p: score.base["layers"].get(p, 1) for p in score.parts}
    if wanted != "some":
        result = {p: [wanted == "all"] * n for p, n in counts.items()}
        return {**result, "bass": [False]} if bass_shape(score, result) == "pure" else result
    result = {}
    for part, count in counts.items():
        chances = [*score.base["recorded"].get(part, []), 0, 0, 0]
        rng = compose.chance(score.spec, "sounds", "recorded", part)
        result[part] = [rng.random() < chances[i] for i in range(count)]
    first = REAL_FIRST if score.spec.get("band", players.LAYERED) == players.LAYERED else ()  # a lineup is already decided
    for part, i in first:
        if sum(sum(v) for p, v in result.items() if p not in compose.DRUMS) >= REAL_LAYERS:
            break
        if part in result and i < len(result[part]):
            result[part][i] = True
    sub = _sub_layer(score, shape := bass_shape(score, result))
    if sub is not None:
        if shape == "pure":
            result["bass"] = [False]
        result["bass"][sub] = False  # a synth holds a steady low note, a recorded bass does not
        for part, i in first:
            if sum(sum(v) for p, v in result.items() if p not in compose.DRUMS) >= REAL_LAYERS:
                break
            if part in result and i < len(result[part]):
                result[part][i] = True
    return result


def _piano(score: compose.Score, real: bool) -> str | None:
    """The kind of piano that plays the keys, if any: what the words asked for, or the template's own habit."""
    wanted = score.spec.get("sounds", {})
    if "keys" in wanted:
        return wanted["keys"]
    if real:
        at = compose.chance(score.spec, "sounds", "piano").random()
        for kind, share in score.base["pianos"].items():
            if (at := at - share) < 0:
                return kind
    return None


def _warm_chords(score: compose.Score) -> str | None:
    """Whether a soft electric piano plays the chords inside the pads, under the piano."""
    wanted = score.spec.get("sounds", {})
    if wanted.get("recorded", "some") == "none" or wanted.get("only") == "cc0" or wanted.get("keys") in ("electric-piano", "Rhodes"):
        return None
    return "electric-piano" if compose.chance(score.spec, "sounds", "warm chords").random() < score.base["warm_chords"] else None


def _instrument(project: Project, sound: sounds.Sound) -> dict[str, Any]:
    path = Path(sound["file"])
    if not path.is_file() or ("note" not in sound and sha256(path) != sound["sha256"]):
        raise DawError("sound_changed", f"The sound '{sound['name']}' is missing or has changed since it was measured.",
                       "Run 'daw presets scan' again.", BLOCKED)
    if "recorded" in sound:
        return edit.recorded_spec(sound["recorded"])
    return edit.plugin_spec(project, sound["synth"], patch=path, category="approved-library", license=sound["license"])


def patterns(score: compose.Score, parts: list[str] | None = None, ahead: dict[str, float] | None = None) -> dict[str, dict[str, Any]]:
    """One performed pattern for each part in each section."""
    seeds = score.spec.get("seeds", {})
    result = {}
    for part, sections in score.parts.items():
        if parts is not None and part not in parts:
            continue
        for section in score.sections:
            if section.id not in sections:
                continue
            size = section.bars * score.meter.steps * compose.STEP
            notes = perform.play(score, part, section, (ahead or {}).get(part, 0))
            if part == score.base.get("double"):  # another take by the same player: the same notes, touched and timed a little differently
                again = dataclasses.replace(score, spec={**score.spec, "seeds": {**seeds, "form": seeds.get("form", score.spec["seed"]) + 7919}})
                result[f"{section.id}-{part}-again"] = {"name": f"{section.name}: {part}, second take", "length_ticks": size, "notes": perform.play(again, part, section, (ahead or {}).get(part, 0)),
                                                        "origin": {"category": "user-authored", "source": f"cli-daw composer {compose.VERSION}, {score.spec['template']}, seed {score.spec['seed']}, second take"}}
            pedals = players.pedal(score, section, size) if part in score.base.get("pedal", ()) else []
            pedals += players.current(score, part, section, notes, size)
            if pedals and score.spec["performance"]["style"] != "rigid":
                pedals = sorted([*pedals, *players.voices_apart(part, notes, size)], key=lambda c: c["tick"])
            origin = {"category": "generated", "license": "Yours",
                      "source": f"cli-daw composer {compose.VERSION}, {score.spec['template']}, seed {score.spec['seed']}"
                                + (f", changed {', '.join(f'{k} {v}' for k, v in sorted(seeds.items()))}" if seeds else "")}
            if part in ("lead", "counter"):
                origin["parent"] = "motif"
            for ending in orchestra.ENDINGS.get(part, ()):  # single lines, for a seat or for a mono synth
                if some := orchestra.heard(sections[section.id], ending):
                    alone = dataclasses.replace(score, parts={**score.parts, part: {**sections, section.id: some}})
                    result[f"{section.id}-{part}{ending}"] = {
                        "name": f"{section.name}: {part}, {'one line' if ending == '-line' else 'voice ' + ending[2:]}", "length_ticks": size,
                        "notes": perform.play(alone, part, section, (ahead or {}).get(part, 0)), "origin": dict(origin)}
            result[f"{section.id}-{part}"] = {"name": f"{section.name}: {part}", "length_ticks": size, "notes": notes,
                                              **({"controllers": pedals} if pedals else {}), "origin": origin}
    return result


def arrangement(score: compose.Score, tracks: dict[str, list[str]], singing: set[str],
                shifts: dict[str, int] | None = None, struck: set[str] = frozenset(),  # type: ignore[assignment]
                dry: set[str] = frozenset(),  # type: ignore[assignment]
                seated: dict[str, dict[str, Any]] | None = None, single: set[str] = frozenset(),  # type: ignore[assignment]
                opens: set[str] = frozenset()) -> dict[str, Any]:  # type: ignore[assignment]
    """The Pulse spec: which layers play in each section, and when they enter.

    `shifts` move a track's notes to where its recorded instrument has them. `opens` are drums with a second stroke: hi-hats that
    can open, and snares with the stick across the rim.
    """
    sections = []
    for section in score.sections:
        layers = []
        for part, ids in tracks.items():
            if section.id not in score.parts.get(part, {}):
                continue
            for i, track in enumerate(ids):
                seat = (seated or {}).get(track)
                needed = 0 if part == score.base.get("double") else seat["floor"] if seat else ENTRY.get(part, (0, 0.25, 0.6))[i]
                if section.energy < needed or seat and section.id not in seat.get("only", [section.id]):
                    continue
                if part == "lead" and i and not seat and section.character == "hesitant":
                    continue  # doubt has one voice
                ending = "-again" if i and part == score.base.get("double") else "-line" if track in single else orchestra.tag(seat)
                if ending.startswith("-v") and not orchestra.heard(score.parts[part][section.id], ending):
                    continue
                suffix = "-sung" if track in singing else "-hits" if part == "perc" and track in (shifts or {}) and track not in opens or \
                    part in ("hat", "snare") and track not in opens and \
                    any(n.pitch != sounds.WRITTEN[part] for n in score.parts[part][section.id]) else \
                    "-struck" if track in struck else "-dry" if track in dry else ""
                layer: dict[str, Any] = {"track": track, "pattern": f"{section.id}-{part}{ending}{suffix}"}
                if section.enters.get(part):
                    layer["enter_bar"] = section.enters[part] + 1
                    layer["pattern"] += "-late"
                move = (shifts or {}).get(track, 12 if part == "lead" and i == 2 and not seat else 0)
                if move:
                    layer["transpose"] = move
                layers.append(layer)
        sections.append({"id": section.id, "name": section.name, "bars": section.bars, "energy": section.energy,
                         "layers": layers})
    return {"schema_version": 1, "target_bars": score.bars, "sections": sections}


def _variants(found: dict[str, dict[str, Any]], form: dict[str, Any], score: compose.Score) -> dict[str, dict[str, Any]]:
    """Add the vibrato and late-entry forms that the arrangement asks for, and drop unused patterns.

    A clip plays its pattern from the pattern's start, so a late entry needs one that begins there.
    """
    result: dict[str, dict[str, Any]] = {}
    for section in form["sections"]:
        for layer in section["layers"]:
            wanted = layer["pattern"]
            if wanted in result:
                continue
            made = copy.deepcopy(found[wanted.removesuffix("-late").removesuffix("-sung").removesuffix("-hits").removesuffix("-struck").removesuffix("-dry")])
            if "-sung" in wanted:
                made["controllers"] = _besides(made, 1) + perform.vibrato(made["notes"], made["length_ticks"], bearing=_bearing(score, wanted, made["notes"]))
            if "-hits" in wanted:
                made["notes"] = _hits(made["notes"])
            if "-dry" in wanted:
                made["controllers"] = _besides(made, 64)
            if "-struck" in wanted:
                made["notes"] = _struck(made["notes"], next(s for s in score.sections if s.id == section["id"]), score.meter)
            if wanted.endswith("-late"):
                skip = (layer["enter_bar"] - 1) * score.meter.steps * compose.STEP
                made["length_ticks"] -= skip
                for kind in ("notes", "controllers"):
                    if kind in made:
                        made[kind] = [{**e, "tick": e["tick"] - skip} for e in made[kind] if e["tick"] >= skip]
            result[wanted] = made
    return result


def _bearing(score: compose.Score, pattern: str, notes: list[dict[str, Any]]) -> dict[int, float]:
    """Which of these notes carry the message, by the time they are played at."""
    section = next((s for s in score.sections if pattern.startswith(f"{s.id}-lead")), None)
    return players.played(players.bearers(score, "lead", section), notes) if section else {}


def _besides(pattern: dict[str, Any], number: int) -> list[dict[str, Any]]:
    """A pattern's controllers, without one of them."""
    return [c for c in pattern.get("controllers", []) if c["number"] != number]


def _hits(notes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The same rhythm on one key, for a recorded drum whose other keys are other sounds."""
    result: list[dict[str, Any]] = []
    for n in sorted(notes, key=lambda n: n["tick"]):
        if result and n["tick"] <= result[-1]["tick"]:
            continue
        if result:
            result[-1]["duration"] = min(result[-1]["duration"], max(1, n["tick"] - result[-1]["tick"] - 1))
        softer = 40 if n["pitch"] == drummer.CROSS else 0  # what a stick on the rim would have been
        result.append({**n, "pitch": sounds.WRITTEN["perc"], "velocity": max(1, n["velocity"] - softer)})
    return result


def _struck(notes: list[dict[str, Any]], section: compose.Section, meter: compose.Meter) -> list[dict[str, Any]]:
    """Play every chord anew. A pad can hold a shared note across chords, but a piano's note dies away."""
    beat, result = 4 * compose.STEP, []
    changes = [bar * meter.steps * compose.STEP for bar, _, _ in section.chords]
    for n in notes:
        at, end = n["tick"], n["tick"] + n["duration"]
        for change in (c for c in changes if n["tick"] + beat < c < end - beat):
            result.append({**n, "tick": at, "duration": change - at - 1})
            at = change
        result.append({**n, "tick": at, "duration": end - at})
    return sorted(result, key=lambda n: (n["tick"], n["pitch"]))


def _swells(song: Song, score: compose.Score, target: str, rise: float) -> list[dict[str, Any]]:
    """Lean into each bigger section, and fade the opening in."""
    clock = Timeline(song)
    points = [{"tick": 0, "value": 0.0}] if score.seamless else [
        {"tick": 0, "value": -14.0}, {"tick": clock.tick(min(3, score.sections[0].bars + 1)), "value": 0.0}]
    for a, b in zip(score.sections, score.sections[1:]):
        if b.energy >= a.energy + 0.1 and a.bars >= 4:
            begin, end = clock.tick(b.start + 1 - 2), clock.tick(b.start + 1)
            if begin > points[-1]["tick"]:
                points += [{"tick": begin, "value": 0.0}, {"tick": end - 12, "value": rise}, {"tick": end, "value": 0.0}]
    return points


def plan_of(score: compose.Score, chosen: dict[str, list[sounds.Sound]]) -> dict[str, Any]:
    """A readable record of the musical decisions."""
    return {
        "composer": compose.VERSION, "intent": intent.described(score), "bars": score.bars, "motif": [[a / 4, n / 4, d] for a, n, d in score.motif], "motif_changes": score.history, "inner_voices": score.strokes, "restraint": restraint.described(score),
        "told_as": {s.id: s.character for s in score.sections if s.character},
        **({"tune_told_by": {k: list(v) for k, v in orchestra.tellers(score).items()}} if score.base.get("seated") else {}),
        "sections": [{"id": s.id, "name": s.name, "start_bar": s.start + 1, "bars": s.bars, "energy": s.energy,
                      "chords": [[s.start + b + 1, n, c.name] for b, n, c in s.chords],
                      "parts": {p: s.start + w + 1 for p, w in s.enters.items() if s.id in score.parts.get(p, {})},
                      **({"raised": s.shift} if s.shift else {})}
                     for s in score.sections],
        "sounds": {p: [{"id": s["id"], "synth": s["synth"], "name": s["name"], "tags": s["tags"], "score": s.get("score", 1.0),
                        "why": s.get("why", {"seat": 1.0})} for s in chosen_part] for p, chosen_part in chosen.items()}}


def original_score(spec: compose.Spec, project_id: str = "") -> tuple[compose.Score, dict[str, Any]]:
    """Compose, and write a new melody if it resembles a known one."""
    spec, first = copy.deepcopy(spec), None
    for attempt in range(ATTEMPTS):
        score = compose.write(spec)
        tunes = [originality.melody_of([{"tick": round(n.step * compose.STEP), "duration": round(n.length * compose.STEP),
                                         "pitch": n.pitch} for n in notes])
                 for part in ("lead", "counter") for notes in score.parts.get(part, {}).values()]
        fixed = "motif" in spec or "melody" in spec.get("locked", [])
        if not fixed and attempt < ATTEMPTS // 2 and tune.problems(score):  # the bare tune has to work first
            spec.setdefault("seeds", {})["melody"] = spec.get("seeds", {}).get("melody", spec["seed"]) + 1
            continue
        report = originality.check(tunes, project_id)
        known = [f for f in report["findings"] if not f["source"].startswith("your song")]
        first = first or known
        if not known:
            if first:
                report["rewritten"] = {"attempts": attempt, "because_of": sorted({f["source"] for f in first})}
            return score, report
        if fixed:
            break
        spec.setdefault("seeds", {})["melody"] = spec.get("seeds", {}).get("melody", spec["seed"]) + 1
    raise DawError("melody_not_original", f"The melody resembles {known[0]['source']}.",
                   "Try another seed, or change the motif.", BLOCKED)


def build(root: Path, wishes: compose.Spec, *, balance: bool = True,
          say: Any = lambda _: None) -> tuple[Project, dict[str, Any]]:
    """Compose a new project from a spec."""
    spec = compose.complete(wishes)
    score, report = original_score(spec)
    library = sounds.load()
    if spec.get("sounds", {}).get("only") == "cc0":
        library = sounds.cc0(library, spec["sounds"].get("mine", False))
    if spec.get("sounds", {}).get("mine"):
        try:
            chosen = choose_sounds(score, sounds.lead_with_mine(library))
        except DawError:  # they cannot play everything that this piece needs
            chosen = choose_sounds(score, library)
    else:
        chosen = choose_sounds(score, library)
    strangers = _strangers(score, chosen)
    riffs.equip(score, chosen.get("keys", []))
    spec, base = score.spec, score.base
    spec["title"] = spec.get("title") or root.name.replace("-", " ").replace("_", " ").title()
    song = edit.new_song(spec["title"], bpm=spec["bpm"], meter=spec["meter"], bars=score.bars, key=score.key.name)
    song["seed"] = spec["seed"]
    project = Project.create(root, song)
    warnings: list[str] = []
    song = copy.deepcopy(project.song)
    master, tracks, singing, shifts, buses, struck, dry = song["buses"][-1], {}, set(), {}, [], set(), set()

    def optional(make: Any, without: str) -> Any:
        try:
            return make()
        except DawError as e:
            if e.code not in ("plugin_not_found", "plugin_unapproved", "plugin_missing"):
                raise
            if without not in warnings:
                warnings.append(without)
            return []

    say(progress.LOAD)
    room = base.get("headroom", players.HEADROOM)
    ahead = {p: players.early(layers[0]["m"]["attack_ms"], room) for p, layers in chosen.items()}
    seated: dict[str, dict[str, Any]] = {}
    single: set[str] = set()
    opens: set[str] = set()
    played, shape = patterns(score, ahead=ahead), bass_shape(score, _real(score))
    if picked := "lead" in chosen and sounds.steel(chosen["lead"][0]):
        for name in (n for n in played if n.endswith("-lead")):
            _pick_softly(played[name])
    sub = _sub_layer(score, shape)
    for part, layers in chosen.items():
        tracks[part] = []
        touch = [n["velocity"] for name, p in played.items() if name.endswith(f"-{part}") for n in p["notes"]]
        softer = (100 - sum(touch) / len(touch)) / 50 if touch else 0
        for i, sound in enumerate(layers):
            measured, drum = sound["m"], part in compose.DRUMS
            # Every layer reaches the strip at a similar level, so the strip is driven the same way each time.
            gain = (-4 - measured["peak"] if drum else -21 - measured["lufs"]) - _drop(layers, i, sub if part == "bass" else None, _deep(score))
            # Sounds are measured at velocity 100. Real instruments lose far more level than synths when played softly.
            gain += max(-3.0, min(12.0, softer * measured["velocity"]))
            track = {"id": f"{part}-{i + 1}", "name": f"{part}: {sound['name']}"[:200], "type": "instrument",
                     "output": f"{part}-bus", "clips": [], "instrument": _instrument(project, sound),
                     "gain_db": round(max(-40.0, min(24.0, gain)), 1), "pan": sound["seat"]["pan"] if "seat" in sound else PANS[part][i]}
            if sounds.piano_of(sound):
                track["pan"] = -0.1  # already wide, and often the center of the song
            if sounds.piano_of(sound) == "electric-piano":
                # The slow throb of the built-in tremolo is half of the sound of these pianos.
                track["inserts"] = optional(lambda: [{"id": f"{track['id']}-tremolo", **edit.airwindows_spec(
                    project, "Tremolo", production.TREMOLO)}], NO_STRIP)
                if part == "pad":
                    struck.add(track["id"])
            if part in ("pad", "texture") and sounds.bowed(sound):
                track["inserts"] = optional(lambda: production.distant(project, track["id"]), NO_STRIP)
            if part == "lead" and sounds.steel(sound):
                track["inserts"], track["pan"] = optional(lambda: production.spring(project, track["id"]), NO_STRIP), 0.2
            if sound["name"] in riffs.ELECTRIC:
                track["inserts"] = optional(lambda: production.amplifier(project, track["id"], "heavy" if spec.get("guitar") == "metal" else "driven" if base.get("riff") else "edge", i), NO_AMP)
                track["pan"] = (-0.7, 0.7)[i] if part == base.get("double") else track["pan"]
            if part == "bass" and sub is not None:
                track["inserts"] = optional(lambda: _bass_filters(project, score, i, sub), NO_STRIP)
            if "seat" in sound:
                seated[track["id"]] = sound["seat"]
                if sound.get("octave"):
                    shifts[track["id"]] = sound["octave"]
            if part == "bass" and i == sub and (down := machine.sub_shift(score)):
                shifts[track["id"]] = down
            if part in ("lead", "counter", "texture", "keys") and not orchestra.tag(sound.get("seat")) and sounds.mono(sound):
                single.add(track["id"])
            song["tracks"].append(track)
            tracks[part].append(track["id"])
            if "note" in sound:
                shifts[track["id"]] = sound["note"] - sounds.WRITTEN[part]
                if part == "hat" and sounds.can_open(sound) or part == "snare" and sounds.has_rim(sound) or sounds.whole_kit(sound):
                    opens.add(track["id"])
            elif "keys" in sound:
                shifts[track["id"]] = sound["shift"]
            elif low := sounds.lower(sound, ROLE_OF.get(part, part)):
                shifts[track["id"]] = shifts.get(track["id"], 0) + low
            if part in base.get("pedal", ()) and not sounds.piano_of(sound):
                dry.add(track["id"])  # only pianos have a pedal; it would smear the layers around them
            if part in ("lead", "counter") and spec["performance"]["style"] == "expressive" and (wheel := sounds.wheel(sound)):
                singing.add(track["id"])
                track["playing"] = {"wheel": wheel}
            if part in ("lead", "counter") and sound.get("plays", {}).get("joins"):
                track["playing"] = {**track.get("playing", {}), "joins": True}
            if part in players.STREAM and sound["synth"] == "VCSE":  # ours: expression is loudness and brightness at once
                track["playing"] = {**track.get("playing", {}), "expression": True}
        bus = {"id": f"{part}-bus", "name": f"{part.capitalize()} group", "output": "master",
               "gain_db": round(base["levels"][part] + 17.0, 1),
               "inserts": optional(lambda: _strip(project, part, layers, spec["mood"] or base["mood"],
                                                  ("electric-guitar" if layers[0]["name"] in riffs.ELECTRIC else "dark-hats" if part == "hat" and spec.get("guitar") == "metal" else None) if part not in ("bass", "perc") else ("kit" if sounds.whole_kit(layers[0]) else None) if part == "perc" else "sub" if shape == "pure" else "deep-bass" if shape == "split" and _deep(score) else "driving-bass" if machine.pushes(score) else "engine-bass" if score.base["bass"] == "engine" else ("round-bass" if layers[0]["name"] == bassist.DEEP else "electric-bass") if score.base["bass"] == "rock" else None),
                                   NO_STRIP)}
        buses.append(bus)
    sends = base.get("sends", SENDS)
    space = optional(lambda: production.room(project), NO_STRIP) if base.get("room") else optional(
        lambda: production.reverb(project, spec["bpm"], base["reverb"]["decay"]), "Surge XT Effects is not installed, so there is no reverb.")
    if space:
        for bus in buses:
            if (send := sends.get(bus["id"].removesuffix("-bus"))) is not None:
                bus["sends"] = [{"bus": "space", "level_db": send}]
        buses.append({"id": "space", "name": "Shared reverb", "output": "master", "gain_db": 0, "inserts": space})
    if "plate" in base and (glue := optional(lambda: production.plate(project), NO_STRIP)):
        for bus in buses:
            bus["sends"] = [*bus.get("sends", []), {"bus": "plate", "level_db": 0}]
        buses.append({"id": "plate", "name": "Plate for the whole mix", "output": "master", "gain_db": base["plate"], "inserts": glue})
    bare = {p for p in ("lead", "counter") if p in chosen and "recorded" not in chosen[p][0]} if base.get("room") else set()
    if bare and (far := optional(lambda: production.plate(project), NO_STRIP)):
        for bus in buses:
            if (p := bus["id"].removesuffix("-bus")) in bare | {"keys"}:
                bus["sends"] = [*bus.get("sends", []), {"bus": "far", "level_db": FAR[p]}]
        buses.append({"id": "far", "name": "Longer space for the tune", "output": "master", "gain_db": 0, "inserts": far})
    repeated = base.get("echoes", ECHOES)
    echoes = {b["id"]: repeated[p] - (0 if p in bare else base.get("echo_less", 0)) for b in buses if (p := b["id"].removesuffix("-bus")) in repeated}
    if echoes and (repeats := optional(lambda: production.echo(project, spec["bpm"]), NO_STRIP)):
        for bus in buses:
            if bus["id"] in echoes:
                bus["sends"] = [*bus.get("sends", []), {"bus": "echo", "level_db": echoes[bus["id"]]}]
        back = {"id": "echo", "name": "Shared echo", "output": "master", "gain_db": 0, "inserts": repeats}
        if space:  # the echoes stand in the same room as the players
            back["sends"] = [{"bus": "space", "level_db": -10}]
        buses.insert(next((i for i, b in enumerate(buses) if b["id"] == "space"), len(buses)), back)
    song["buses"] = [*buses, master]

    form = arrangement(score, tracks, singing, shifts, struck, dry, seated, single, opens)
    song["patterns"] = _variants(played, form, score)
    song, _ = pulse.arrange(song, form, project.head["revision"])
    _movement(project, song, score)
    master = song["buses"][-1]
    tape = {"input": 0.55, "flutter": base.get("tape", 0), "soften": 0.55}
    rumble, below = production.cut_below(production.RUMBLE)
    master["inserts"] = optional(lambda: [
        {"id": "rumble", **edit.airwindows_spec(project, rumble, below)},
        *([{"id": "tape", **edit.airwindows_spec(project, "ToTape6", tape)}] if base.get("tape") else []),
        {"id": "glue", **edit.airwindows_spec(project, *production.glue(base["master"]["loudness"]))},
        {"id": "limiter", **edit.airwindows_spec(project, "ADClip8", {"boost": 0.2})}],
        NO_STRIP)
    # Layered synths rise further between the samples than recordings do. Both must stay under -1 dBTP.
    layered = spec.get("band", players.LAYERED) in (players.LAYERED, "machines", "cyberpunk")
    master["gain_db"] = (-1.7 if layered else -1) if master["inserts"] else -6
    song["tail"] = {"policy": "loop"} if score.seamless else {"policy": "append", "seconds": 4 if spec.get("shape") == "sting" else 6}
    song["composition"] = {"schema_version": 1, "spec": spec, "plan": {**plan_of(score, chosen), "ahead_ms": ahead}, "originality": originality.private(report)}
    warnings += strangers
    warnings += [f"This may sound programmed: {fault}." for fault in players.stiffness(score, played)]
    warnings += [f"This may sound lifeless: {fault}." for fault in (dry_parts(song) if space and master["inserts"] else [])]
    if balance:
        say(progress.BALANCE)
        _even(project, song, score, chosen, sub)
        _drive(project, song, score, chosen)
        if breaks.plays(spec):  # a quick draft that is not balanced goes without
            _resample(project, song, score)
        _balance(project, song, score)
        _weave(project, song, score)
        if picked:  # after everything that wants the tune in front
            bus = next(b for b in song["buses"] if b["id"] == "lead-bus")
            bus["gain_db"] = round(bus["gain_db"] - STEEL_BACK, 1)
        if not score.seamless:
            say(progress.OPEN)
            _open_up(project, song, score)
        _soften(project, song)
    project.commit(song, f"Compose {spec['title']}")
    originality.remember(song["project_id"], song["name"], lead_melodies(song))
    return project, {"warnings": warnings, "stand_ins": strangers, "originality": report}


def _pick_softly(pattern: dict[str, Any]) -> None:
    """A pick that touches the strings instead of hitting them. The recordings of soft strokes have no sharp edge that must be cut away."""
    for n in pattern["notes"]:
        n["velocity"] = max(1, round(n["velocity"] * STEEL_TOUCH))


def dry_parts(song: Song) -> list[str]:
    """Parts that would reach the mix as a bare signal: with nothing done to their tone, or with no room around them."""
    found = []
    for bus in song["buses"]:
        name = bus["id"].removesuffix("-bus")
        if name == bus["id"] or name == "kick":  # the shared effects and the master; a kick may be dry
            continue
        if not bus.get("inserts"):
            found.append(f"{name} has no drive or tone shaping")
        if not bus.get("sends"):
            found.append(f"{name} has no room around it")
    return found


def lead_melodies(song: Song) -> list[originality.Melody]:
    return [originality.melody_of(p["notes"]) for k, p in song["patterns"].items() if k.endswith(("-lead", "-lead-sung"))]


def _bows(song: Song, score: compose.Score, depth: float, swell: float) -> list[dict[str, Any]]:
    """Bow and breath: every four bars lean toward the third one and let go, and the last bars before a bigger
    section grow into it. Recorded notes cannot swell by themselves."""
    clock, points = Timeline(song), []
    for s, after in zip(score.sections, [*score.sections[1:], None]):
        bend = swell * character.SWELL[s.character]
        level, grows = depth * (s.energy - 1), after is not None and after.energy > s.energy + 0.1
        for bar in range(0, s.bars, 4):
            size, last = min(4, s.bars - bar), bar + 4 >= s.bars
            points += [{"tick": clock.tick(s.start + bar + 1), "value": round(level - bend, 2)},
                       {"tick": clock.tick(s.start + bar + 1 + max(1, size - 2)), "value": round(level, 2)},
                       {"tick": clock.tick(s.start + bar + 1 + size) - 240, "value": round(level + (1.5 if last and grows else -bend), 2)}]
    return points


# How many dB the highs move for each dB that players swell. Brass opens up the most, and a clarinet the least.
SHELF_LIFT = 0.8  # dB. At its middle setting, Baxandall2 still lifts 2 to 4 kHz by about this much
BRIGHTENS = {"horns": 1.2, "lead": 0.8, "pad": 0.8, "counter": 0.8, "winds": 0.5, "bass": 0.6}


def _effort(project: Project, bus: Song, amount: float) -> None:
    """Players get brighter as they get louder. None of our recorded strings, brass and winds has a control for that, so a
    treble shelf follows the swell. Its average, where louder moments count for more, is flat, so the song gets no brighter."""
    curve = bus["gain_automation"]
    spans = [(b["tick"] - a["tick"], (a["value"] + b["value"]) / 2) for a, b in zip(curve, curve[1:])]
    weights = [t * 10 ** (v / 10) for t, v in spans]
    middle = sum(w * v for w, (_, v) in zip(weights, spans)) / max(1e-9, sum(weights))
    points = [{"tick": p["tick"], "value": round(0.5 + (max(-6.0, min(6.0, amount * (p["value"] - middle))) - SHELF_LIFT) / 48, 4)} for p in curve]
    bus["inserts"] = [*bus.get("inserts", []), {"id": f"{bus['id']}-effort", **edit.airwindows_spec(project, "Baxandall2", {}),
                                                "automation": [{"id": SHELF, "points": points}]}]


def _movement(project: Project, song: Song, score: compose.Score) -> None:
    parts, seed = set(score.parts), score.spec["seed"]
    if "pad" in parts:
        song["buses"][[b["id"] for b in song["buses"]].index("pad-bus")]["gain_automation"] = _swells(song, score, "pad-bus", 2.5)
    if "lead" in parts:
        # The melody steps back in the quieter sections, whatever its sounds do with velocity.
        depth = 6 if score.spec.get("band", players.LAYERED) == players.LAYERED else 3
        clock = Timeline(song)
        song["buses"][[b["id"] for b in song["buses"]].index("lead-bus")]["gain_automation"] = [
            {"tick": clock.tick(s.start + 1), "value": round(depth * (s.energy - 1), 1), "step": True} for s in score.sections]
    if "keys" in parts and score.base["keys"] == "hands":  # the hands play softer in quiet sections, and are heard softer too
        clock = Timeline(song)
        song["buses"][[b["id"] for b in song["buses"]].index("keys-bus")]["gain_automation"] = [
            {"tick": clock.tick(s.start + 1), "value": round(7 * (s.energy - 1), 1), "step": True} for s in score.sections]
    if score.spec.get("band", players.LAYERED) != players.LAYERED:  # the rhythm section grows with the song as well
        clock = Timeline(song)
        for track in song["tracks"]:  # a held chord does not get softer by itself, and it would cover a quiet melody
            if track["id"].startswith(("pad-", "texture-")):
                track["gain_automation"] = [{"tick": clock.tick(s.start + 1), "value": round(7 * (s.energy - 1), 1), "step": True}
                                            for s in score.sections]
        for bus in song["buses"]:
            if bus["id"].removesuffix("-bus") in (*compose.DRUMS, "bass") and not bus.get("gain_automation") and \
                    not (bus["id"] == "bass-bus" and score.base["pump"]):
                bus["gain_automation"] = [{"tick": clock.tick(s.start + 1), "value": round(4 * (s.energy - 1), 1), "step": True}
                                          for s in score.sections]
    if score.base.get("seated"):
        for bus in song["buses"]:
            part = bus["id"].removesuffix("-bus")
            if bend := {"lead": (4, 2.5), "pad": (5, 3), "horns": (5, 3), "winds": (4, 2.5), "counter": (4, 2.5), "bass": (4, 2)}.get(part):
                bus["gain_automation"] = _bows(song, score, *bend)
                if bus.get("inserts"):  # empty when Airwindows is not installed
                    _effort(project, bus, BRIGHTENS[part])
        for track in song["tracks"]:
            track.pop("gain_automation", None)
    end = song["length_ticks"]
    if not score.seamless:
        song["buses"][-1]["gain_automation"] = [  # the last sounds die away inside the added tail
            {"tick": 0, "value": 0.0}, {"tick": end, "value": 0.0},
            {"tick": end + round(4.5 * song["tempo_map"][0]["bpm"] / 60 * song["timebase"]["ppq"]), "value": -60.0}]
    if score.base["keys"] == "machine":
        machine.move(project, song, score)
    elif "bass" in parts and score.base["pump"]:
        production.pump(song, "bass-bus", follow="kick-1" if "kick" in parts and song["tempo_map"][0]["bpm"] >= production.SLOW_BPM else None)
    if "bass" in parts and score.base["bass"] == "sustain" and not score.base.get("seated"):  # a held note lives by what changes inside it
        layers = [t["id"] for t in song["tracks"] if t["id"].startswith("bass-")]
        for i, track in enumerate(layers[1:] or layers):  # the deepest layer stays firm where another one can move
            production.lfo(song, track, "sine" if score.seamless else "random", bars=4 + 4 * (i % 2), depth=4 if layers[1:] else 2, seed=seed + i)
    if any(b["id"] == "echo" for b in song["buses"]):
        production.lfo(song, "echo", "sine", control="pan", bars=2, depth=0.5)  # the repeats wander from side to side
    if "texture" in parts:
        production.lfo(song, "texture-bus", "sine", control="pan", bars=8, depth=0.35)
    if "pad" in parts and not score.base.get("seated") and any(t["id"] == "pad-2" for t in song["tracks"]):
        production.lfo(song, "pad-2", "sine" if score.seamless else "random", control="pan", bars=4, depth=0.45, seed=seed)
    if "keys" in parts and not score.base.get("seated") and any(t["id"] == "keys-2" for t in song["tracks"]):
        production.lfo(song, "keys-2", "triangle", control="pan", bars=4, depth=0.35)
    if "keys" in parts and score.spec.get("band", players.LAYERED) == players.LAYERED:
        production.lfo(song, "keys-1", "sine", control="pan", bars=8, depth=0.2)  # no layer stands still


def _excerpt(song: Song, section: compose.Section, bars: int) -> Song:
    """Only the start of one section, moved to the beginning."""
    short, clock = copy.deepcopy(song), Timeline(song)
    begin, end = clock.tick(section.start + 1), clock.tick(section.start + 1 + bars)
    for track in short["tracks"]:
        kept = []
        for clip in track["clips"]:
            if "asset" in clip:
                kept += _part_of(clip, clock, begin, end)
                continue
            a, b = max(begin, clip["start_tick"]), min(end, clip["start_tick"] + clip["length_ticks"])
            if a < b:
                kept.append({**clip, "start_tick": a - begin, "length_ticks": b - a, "offset_ticks": a - clip["start_tick"]})
        track["clips"] = kept
    for node in [*short["tracks"], *short["buses"]]:
        node.pop("gain_automation", None)
        node.pop("pan_automation", None)
        for insert in node.get("inserts", []):
            if insert["id"].endswith("-effort"):  # it belongs to the swell, which is left out as well
                insert.pop("automation", None)
    short.update(length_ticks=end - begin, sections=[], loops=[], arrangement=None, locks=[], tail={"policy": "exact"})
    short.pop("composition", None)
    return short


def _part_of(clip: dict[str, Any], clock: Timeline, begin: int, end: int) -> list[dict[str, Any]]:
    """What is left of an audio clip between two ticks, as a list of one clip or none."""
    at, first, last = (clock.sample(t) for t in (clip["start_tick"], begin, end))
    a, b = max(at, first), min(at + clip["frames"], last)
    return [{**clip, "start_tick": max(0, clip["start_tick"] - begin), "offset_frames": clip.get("offset_frames", 0) + a - at, "frames": b - a}] if a < b else []


def _resample(project: Project, song: Song, score: compose.Score) -> None:
    """The kit plays two bars, these become a sample, and the sample plays below the kit. See breaks.py."""
    kit = [d for d in ("kick", "snare", "hat") if d in score.parts and any(t["id"] == f"{d}-1" for t in song["tracks"])]
    track, bus = (next((n for n in song[kind] if n["id"] == name), None) for kind, name in (("tracks", f"{breaks.PART}-1"), ("buses", f"{breaks.PART}-bus")))
    if track:  # made before: everything about it stays, except what it plays
        for asset in {c["asset"] for c in track["clips"]}:
            del song["assets"][asset]
        track["clips"] = []
    if "snare" not in kit:
        return
    beat, clock, rate = breaks.BREAKS[score.spec["groove"]], Timeline(song), song["sample_rate"]
    section = max((s for s in score.sections if s.id in score.parts["snare"]), key=lambda s: (s.energy, s.bars >= 4, -s.start))
    late = max(section.enters.get(d, 0) for d in kit)
    first = next((b for b in range(late + late % 2, section.bars - 2, 2) if b % 8 != 6), 0)
    short = _excerpt(song, section, min(section.bars, first + 3))
    short["tracks"] = [t for t in short["tracks"] if t["id"].rpartition("-")[0] in kit]
    for b in short["buses"]:
        b["gain_db"] = -12
        b.pop("sends", None)
    heard = {n.removesuffix("-bus"): x for n, x in _listen(project, short, stems=True).items()}
    levels = score.base["levels"]
    whole = np.sum([heard[d] * 10 ** ((levels[d] - max(-60, meter.loudness(heard[d]))) / 20) for d in kit if d in heard], axis=0)
    step = 60 / song["tempo_map"][0]["bpm"] / 4 * rate
    ahead = round((score.base.get("headroom", players.HEADROOM) if score.spec.get("band", players.LAYERED) != players.LAYERED else 0) * rate / 1000 - 0.012 * rate)  # just before a stroke, wherever a hand puts it
    starts = [(s + score.spec["performance"]["swing"] * (s % 2)) * step for s in range(33)]
    begin, size = round(first * 16 * step) + ahead, round(32 * step)
    phrase = np.pad(whole, ((max(0, -begin), size + rate), (0, 0)))[max(0, begin):][:size]
    aged = breaks.aged(np.tile(phrase, (2, 1)), beat, rate)[size:]  # played twice, so that the compressor is already at work when it begins
    aged = aged * breaks.polarity(aged, phrase)
    slices = breaks.cuts([(round(n.step) - first * 16, n.accent) for d in kit for n in score.parts[d].get(section.id, []) if n.step == int(n.step) and 0 <= n.step - first * 16 < 32])
    plan = breaks.plan(score)
    loops = {edit: breaks.rebuilt(aged, starts, slices, "plain" if edit == "muffled" else edit, beat.speed, rate) for edit in dict.fromkeys(e for _, _, e, _ in plan)}
    if not loops:
        return
    loops = {k: breaks.muffled(x) if k == "muffled" else x for k, x in loops.items()}
    level = 10 ** ((-17 - meter.loudness(next((x for k, x in loops.items() if k == "plain"), next(iter(loops.values()))))) / 20)
    loops = {k: breaks.held_back(x * level) for k, x in loops.items()}
    if not track:
        track = {"id": f"{breaks.PART}-1", "name": "break: the kit, resampled", "type": "audio", "output": f"{breaks.PART}-bus", "clips": [], "gain_db": 0, "pan": 0}
        song["tracks"].append(track)
    if not bus:
        snare = next(b for b in song["buses"] if b["id"] == "snare-bus")
        bus = {"id": f"{breaks.PART}-bus", "name": "Break group", "output": "master", "gain_db": round(levels[breaks.PART] + 17.0, 1), "inserts": []}
        if room := [s for s in snare.get("sends", []) if s["bus"] == "space"]:
            bus["sends"] = [{**room[0], "level_db": round(room[0]["level_db"] - 6, 1)}]
        if "gain_automation" in snare:
            bus["gain_automation"] = copy.deepcopy(snare["gain_automation"])
        song["buses"].insert(song["buses"].index(snare) + 1, bus)
    names = {}
    for edit, audio in loops.items():
        file, digest = project.add_file("assets", encode(audio, rate), ".wav")
        names[edit] = asset = f"{breaks.PART}-{edit}"
        song["assets"][asset] = {"file": file, "sha256": digest, "name": f"Break, {edit}", "frames": len(audio), "sample_rate": rate, "channels": 2,
                                 "origin": {"category": "generated", "source": "This song's own drums, resampled by CLI DAW"}}
    shift = round(ahead / rate * song["tempo_map"][0]["bpm"] / 60 * song["timebase"]["ppq"])
    end = clock.sample(song["length_ticks"])
    for i, (where, bar, edit, until) in enumerate(plan):
        tick = max(0, clock.tick(where.start + 1 + bar) + shift)
        track["clips"].append({"id": f"{breaks.PART}-clip-{i + 1}", "start_tick": tick, "asset": names[edit], "frames": min(len(loops[edit]), round(until * step), end - clock.sample(tick)), "fade_in_frames": 24, "fade_out_frames": 96})


def _listen(project: Project, short: Song, *, stems: bool) -> dict[str, Any]:
    """Render an excerpt outside the project. Gives the audio of the master, or of each stem."""
    with engine.work_folder() as folder:
        trial = Project.create(Path(folder) / "trial", {**short, "tracks": [], "patterns": {},
                                                        "buses": [{"id": "master", "name": "Master"}]})
        for kept in ("plugin-state", *(["assets"] if short.get("assets") else [])):
            shutil.copytree(project.root / kept, trial.root / kept, dirs_exist_ok=True)
        trial.commit(short, "Balance")
        done = Path(bounce.run(trial, stems=stems, sample_format="float32")["folder"])
        if stems:
            return {p.stem.split("-", 1)[1]: meter.read_float(p) for p in (done / "stems").glob("*.wav")}
        return {"master": meter.read_float(done / "master.wav")}


def _even(project: Project, song: Song, score: compose.Score, chosen: dict[str, list[sounds.Sound]], sub: int | None = None) -> None:
    """Hear every layer by itself, as it is really played, and set it to its place beside the first one."""
    tracks, first = {t["id"]: t for t in song["tracks"]}, {}
    todo = {t["id"] for t in song["tracks"] if t["clips"] and t["id"].rpartition("-")[0] not in compose.DRUMS}
    clock = Timeline(song)
    for number, section in enumerate(sorted(score.sections, key=lambda s: (-s.energy, s.start))):
        begin, end = clock.tick(section.start + 1), clock.tick(section.start + 1 + section.bars)
        here = {i for i in todo if any(c["start_tick"] < end and c["start_tick"] + c["length_ticks"] > begin for c in tracks[i]["clips"])}
        if number and not (score.base.get("seated") and here):
            continue  # only an orchestra has players who sit out the fullest section
        late = max((section.enters.get(p, 0) for p in score.parts if section.id in score.parts[p]), default=0)
        short = _excerpt(song, section, min(section.bars, max(late + 4, 8)))
        short["buses"] = [{"id": "master", "name": "Master", "gain_db": -24}]
        short["tracks"] = [{**t, "output": "master", "gain_db": 0, "pan": 0} for t in short["tracks"] if t["clips"] and t["id"] in here]
        for t in short["tracks"]:
            t.pop("pan_automation", None)
        for name, level in sorted((k, meter.loudness(v)) for k, v in _listen(project, short, stems=True).items()):
            part, _, nth = name.rpartition("-")
            if level < -60:
                continue
            todo.discard(name)
            drop = _drop(chosen[part], int(nth) - 1, sub if part == "bass" else None, _deep(score))
            if part not in first:  # the level that a layer with no drop has
                first[part] = level + tracks[name]["gain_db"] + drop
                if nth == "1":
                    continue
            tracks[name]["gain_db"] = round(max(-40.0, min(24.0, first[part] - drop - level)), 1)
        if not todo:
            break


# The preamp clips once peaks pass about -10 dBFS. Synths may lean into it, because that is their weight.
# Real instruments have peaks far above their loudness, so at the same loudness their attacks would be crushed.
PEAK_REAL, PEAK_REAL_DRUM, PEAK_SYNTH = -11.0, -8.0, -4.0


def _drive(project: Project, song: Song, score: compose.Score, chosen: dict[str, list[sounds.Sound]]) -> None:
    """Hear what each strip is fed, and turn it down before the preamp where its peaks are too tall."""
    todo = set(chosen)
    for section in sorted(score.sections, key=lambda s: (-s.energy, s.start)):
        here = {p for p in todo if section.id in score.parts[p]}
        if not here:
            continue
        late = max((section.enters.get(p, 0) for p in here), default=0)
        short = _excerpt(song, section, min(section.bars, max(late + 4, 8)))
        for bus in short["buses"]:
            bus.update(inserts=[], gain_db=-24)
            bus.pop("sends", None)
        short["buses"] = [b for b in short["buses"] if b["id"] not in ("space", "far", "echo")]
        heard = _listen(project, short, stems=True)
        for bus in song["buses"][:-1]:
            part = bus["id"].removesuffix("-bus")
            if part not in here or bus["id"] not in heard or not bus.get("inserts"):
                continue
            peak = 24 + meter.db(np.abs(heard[bus["id"]]).max() ** 2)
            real = any("recorded" in s for s in chosen[part])
            limit = (PEAK_REAL_DRUM if part in compose.DRUMS else PEAK_REAL) if real else PEAK_SYNTH
            if peak > limit:
                bus["trim_db"] = round(max(-18.0, limit - peak), 1)
        todo -= here
        if not todo:
            break


def _balance(project: Project, song: Song, score: compose.Score) -> None:
    """Render the fullest section, measure it, and set the faders, tone and loudness to the template's targets."""
    goal = score.base["master"]
    sends = score.base.get("sends", SENDS)
    levels = dict(score.base["levels"], space=score.base["reverb"]["level"])
    levels["bass"] += 2 * score.base["pump"]  # pumping lowers the average, and it is off during this test
    if bass_shape(score, _real(score)) == "pure":
        levels["bass"] -= 3  # all of its energy is where ears measure less than speakers do
    if "keys" in score.spec.get("sounds", {}):
        levels["keys"] += 2.5  # it was asked for by name, so it is a feature
    faders = {b["id"]: b for b in song["buses"]}
    levelled: dict[str, Any] = {}  # each part of the fullest section, at its new level
    todo, sections = set(score.parts), sorted(score.sections, key=lambda s: (-s.energy, s.start))
    fullest, mix = sections[0], None

    def excerpt(section: compose.Section, here: set[str]) -> Song:
        late = max((section.enters.get(p, 0) for p in here), default=0)
        return _excerpt(song, section, min(section.bars, max(late + 4, 8)))

    for section in sections:
        here = {p for p in todo if section.id in score.parts[p]}
        if not here:
            continue
        short = excerpt(section, here)
        for bus in short["buses"][:-1]:
            bus["gain_db"] = -12  # leave room, so nothing is measured while clipping
        short["buses"][-1]["gain_db"] = -24
        sent = raised = 0.0  # what reaches the reverb now, and once the faders have moved
        heard = _listen(project, short, stems=True)
        for name, audio in heard.items():
            part, loud = name.removesuffix("-bus"), meter.loudness(audio)
            if part not in here and not (section is fullest and part in ("space", breaks.PART)) or loud < -60:
                continue
            change = levels[part] - loud
            if part == "kick":  # loudness hardly counts the deepest kicks, but speakers have to play them
                change = min(change, levels[part] - 1 - meter.db((audio**2).mean()))
            faders[name]["gain_db"] = round(max(-60.0, min(24.0, -12 + change)), 1)
            if part in sends:
                power = 10 ** ((loud + sends[part]) / 10)
                sent, raised = sent + power, raised + power * 10 ** (change / 10)
            if section is fullest:
                audio = audio * 10 ** (change / 20)
                levelled[part] = audio
                mix = audio if mix is None else mix + audio
        if section is fullest and sent and "space" in heard:
            faders["space"]["gain_db"] = round(faders["space"]["gain_db"] - meter.db(raised / sent), 1)
        todo -= here
        if not todo:
            break
    if score.spec.get("band", players.LAYERED) != players.LAYERED:
        mix = _bring_out_melody(faders, levelled, mix, GUEST_MARGIN if players.guest(score.base, score.spec) else score.base.get("lead_margin", LEAD_MARGIN))
    answers = [s for s in score.sections if s.theme in ("sparse", "fragment") and s.id in score.parts.get("counter", {})]
    if answers and "counter-bus" in faders and fullest.id in score.parts["counter"]:
        # Answers use other notes than the peak does, and many sounds are louder in another range.
        short = excerpt(answers[0], {"counter"})
        short["tracks"] = [t for t in short["tracks"] if t["output"] == "counter-bus"]
        short["buses"][-1]["gain_db"] = -24
        loud = meter.loudness(_listen(project, short, stems=True)["counter-bus"])
        if loud > -60:
            change = round(max(-12.0, min(12.0, levels["counter"] + 2 - loud)), 1)
            clock = Timeline(song)
            faders["counter-bus"]["gain_automation"] = [
                {"tick": clock.tick(s.start + 1), "value": change if s in answers else 0.0, "step": True} for s in score.sections]
    if mix is None:
        return
    if "plate" in faders:
        short = excerpt(fullest, set(fullest.enters) & set(score.parts))
        short["buses"][-1]["gain_db"] = -24
        heard = _listen(project, short, stems=True)
        wet = meter.loudness(heard.pop("plate"))
        if wet > -60:
            change = score.base["plate"] + meter.loudness(np.sum(list(heard.values()), axis=0)) - wet
            faders["plate"]["gain_db"] = round(max(-40.0, min(12.0, faders["plate"]["gain_db"] + change)), 1)
    master, trim, lift = song["buses"][-1], goal["loudness"] - 1.5 - meter.loudness(mix), [0.0, 0.0, 0.0]
    if chain := master.get("inserts"):
        chain.insert(-1, {})  # after the compressor, so that it hears the mix and not the EQ
    spread = meter.bands(mix)
    # Each step hears the whole chain, because the compressor and limiter change the result.
    for step in range(4):
        if chain:
            # Dull sounds leave a dull mix, so the highs are lifted as far as this mix needs.
            wanted = [goal.get("low", spread[0]) - spread[0], goal["highs"] - spread[3], goal["air"] - spread[4]]
            lift = [max(-m, min(m, was + more)) for was, more, m in zip(lift, wanted, (1.5, production.MASTER_MOST, production.MASTER_MOST))]
            tone, settings = production.master_tone(*lift)
            chain[-2] = {"id": "tone", **edit.airwindows_spec(project, tone, settings)}
        master["trim_db"] = round(max(-18.0, min(18.0, trim)), 1)
        if step == 3:
            break
        heard = _listen(project, excerpt(fullest, set(fullest.enters) & set(score.parts)), stems=False)["master"]
        spread, missing = meter.bands(heard), goal["loudness"] - meter.loudness(heard)
        if abs(missing) < 0.5 and (not chain or max(abs(goal["highs"] - spread[3]), abs(goal["air"] - spread[4])) < 1):
            break
        trim += missing
    if chain:
        _spare_peaks(project, excerpt(fullest, set(fullest.enters) & set(score.parts)), master,
                     CUT_LAYERED if score.spec.get("band", players.LAYERED) in (players.LAYERED, "machines", "cyberpunk") else CUT_PLAYED)


APART, EASED = 2.0, 4.0  # dB: how far a part may stand above all others together, and the most it is eased back
STILL_LEADS = -2.5  # dB: a melody is not eased below this distance to everything else in its own range


def _weave(project: Project, song: Song, score: compose.Score) -> None:
    """The mix is a forest floor: many things, and one ground. The faders were set where the song is fullest. Here every section is
    heard, and a part that stands apart from the others there is eased back in. The one who carries a song may stand higher."""
    clock, whole, rate = Timeline(song), copy.deepcopy(song), song["sample_rate"]
    whole.pop("composition", None)
    whole["buses"][-1]["gain_db"] = -24
    heard = {n.removesuffix("-bus"): x for n, x in _listen(project, whole, stems=True).items()}
    ground = {n: x for n, x in heard.items() if n not in (*compose.DRUMS, breaks.PART, "space", "far", "echo", "plate")}
    core, eased = "keys" if score.base["keys"] in ("hands", "guitar") else "", {n: [0.0] * len(score.sections) for n in ground}
    for i, s in enumerate(score.sections):
        a, b = (round(clock.sample(clock.tick(s.start + 1 + n))) for n in (0, s.bars))
        now = {n: x[a:b] for n, x in heard.items()}
        for _ in range(4):  # one at a time, the furthest first: when one steps back, another may stand apart
            over = {p: sits["most"] - APART - 3 * (p == core) for p, sits in meter.apart({n: now[n] for n in ground}, rate).items() if p != "bass"}
            if over.get("lead", 0) > 0.5:  # woven in, but never lost
                over["lead"] = min(over["lead"], meter.margin(now["lead"], np.sum([x for n, x in now.items() if n != "lead"], axis=0), rate) - STILL_LEADS)
            over = {p: min(v, EASED + eased[p][i]) for p, v in over.items()}
            part = max(over, key=over.get, default="")
            if not part or over[part] <= 0.5:
                break
            eased[part][i] = round(eased[part][i] - over[part], 1)
            now[part] = now[part] * 10 ** (-over[part] / 20)
    starts = [clock.tick(s.start + 1) if i else 0 for i, s in enumerate(score.sections)]
    for bus in song["buses"]:
        moves = eased.get(bus["id"].removesuffix("-bus"))
        if moves and any(moves):
            bus["gain_automation"] = _shifted_curve(bus.get("gain_automation", []), starts, moves)


def _shifted_curve(points: list[dict[str, Any]], starts: list[int], moves: list[float]) -> list[dict[str, Any]]:
    """A fader curve, moved by a fixed amount in each section."""
    points = points or [{"tick": 0, "value": 0.0, "step": True}]

    def held(tick: int) -> tuple[float, bool]:
        """The level at this time, and whether it stays there until the next point."""
        i = max((i for i, p in enumerate(points) if p["tick"] <= tick), default=0)
        a, b = points[i], points[min(i + 1, len(points) - 1)]
        if a.get("step") or a is b or tick <= a["tick"]:
            return a["value"], bool(a.get("step")) or a is b
        return a["value"] + (b["value"] - a["value"]) * (tick - a["tick"]) / (b["tick"] - a["tick"]), False
    here = {p["tick"] for p in points}
    new = [{**p, "value": round(p["value"] + moves[max(i for i, s in enumerate(starts) if s <= p["tick"] or not i)], 2)} for p in points]
    for tick, before, now in zip(starts[1:], moves, moves[1:]):
        if before == now:
            continue
        level, stays = held(tick - 1)
        if not stays and tick - 1 not in here:
            new.append({"tick": tick - 1, "value": round(level + before, 2)})
        if tick not in here:
            level, stays = held(tick)
            new.append({"tick": tick, "value": round(level + now, 2), **({"step": True} if stays else {})})
    return sorted(new, key=lambda p: p["tick"])


WIDER, SHELF, TREBLE, HIGH = 797433692, 797433692, 797433693, 797433696  # Airwindows controls: first, first, second and fifth
ARC = 11.0  # dB between silence and the fullest section, measured on the finished mix
BOOST_CEILING = -5.0  # dBFS, where peaks of a lifted section may reach; a narrower picture still adds a few dB to them
HELD = 3.5  # dB, how far the held bars fall back


def _stretches(score: compose.Score) -> list[tuple[int, int, float, float]]:
    """First bar, last bar, aperture and wanted level under the peak, for every stretch of the song."""
    most, found = max(s.energy for s in score.sections), []
    for s in score.sections:
        level, wide = -ARC * (1 - s.energy / most), intent.aperture(s)
        if score.turn and score.turn.section == s.id:
            if score.turn.hold:
                found.append((s.start, s.start + score.turn.hold, wide, level))
            found.append((s.start + score.turn.hold, s.start + s.bars, wide * 0.4, level - HELD))
        else:
            found.append((s.start, s.start + s.bars, wide, level))
    return found


def _open_up(project: Project, song: Song, score: compose.Score) -> None:
    """The song starts small and dark in the middle, and opens in level, highs and width where it grows."""
    clock, whole = Timeline(song), copy.deepcopy(song)
    whole.pop("composition", None)
    heard, rate = _listen(project, whole, stems=False)["master"], song["sample_rate"]
    second = song["tempo_map"][0]["bpm"] / 60 * song["timebase"]["ppq"]
    beat, end, parts = song["timebase"]["ppq"], song["length_ticks"], _stretches(score)
    pieces = [heard[round(clock.tick(a + 1) / second * rate):round(clock.tick(b + 1) / second * rate)] for a, b, *_ in parts]
    loud = [meter.loudness(p) for p in pieces]
    goal = max(l for l, (*_, want) in zip(loud, parts) if want > -0.1)
    gains = [max(-9.0, min(15.0, goal + want - l, max(0.0, BOOST_CEILING - meter.db(float(np.abs(p).max()) ** 2))))
             for l, p, (*_, want) in zip(loud, pieces, parts)]

    def line(values: list[float]) -> list[dict[str, Any]]:
        points = [{"tick": 0, "value": round(values[0], 3)}]
        for before, now, (a, *_) in zip(values, values[1:], parts[1:]):
            at = clock.tick(a + 1)
            points += [{"tick": at - beat, "value": round(before, 3)}, {"tick": at, "value": round(now, 3)}]
        return points
    master = song["buses"][-1]
    fade = master["gain_automation"][-1]
    levels = [{"tick": 0, "value": round(gains[0], 3)}]
    for before, now, (a, *_) in zip(gains, gains[1:], parts[1:]):
        # Never louder while the loud part still plays: a rise waits for the change, a fall is over before it.
        begin, done = (clock.tick(a + 1) + beat // 4, clock.tick(a + 1) + beat) if now > before else \
            (clock.tick(a + 1) - beat * (4 if before - now > 4 else 1), clock.tick(a + 1) - beat // 4)
        levels += [{"tick": begin, "value": round(before, 3)}, {"tick": done, "value": round(now, 3)}]
    master["gain_automation"] = [*levels, {"tick": end, "value": round(gains[-1], 3)}, fade]
    tone = next((i for i in master.get("inserts", []) if i["id"] == "tone"), None)
    if tone is None:
        return
    open_, settings = [wide for _, _, wide, _ in parts], airwindows.settings_of((project.root / tone["state"]["file"]).read_bytes())
    tone["automation"] = [{"id": TREBLE, "points": line([_darker(settings[1], 7 * (1 - w)) for w in open_])},
                          {"id": HIGH, "points": line([_darker(settings[4], 4 * (1 - w)) for w in open_])}]
    width = {"id": "aperture", **edit.airwindows_spec(project, "Wider", {"width": 0.5})}
    width["automation"] = [{"id": WIDER, "points": line([0.53 - 0.3 * (1 - w) for w in open_])}]
    master["inserts"].insert(1, width)


def _soften(project: Project, song: Song) -> None:
    """A dynamic EQ that knows what is coming: the finished mix is heard first, and only moments that would hurt are turned down."""
    master = song["buses"][-1]
    if not any(i["id"] == "tone" for i in master.get("inserts", [])):
        return
    whole = copy.deepcopy(song)
    whole.pop("composition", None)
    step = song["timebase"]["ppq"] // 2
    second = song["tempo_map"][0]["bpm"] / 60 * song["timebase"]["ppq"]
    heard = _listen(project, whole, stems=False)["master"]
    _stay_below(master, heard)
    cuts = production.harsh_cuts(heard, round(step / second * song["sample_rate"]))
    cuts = cuts[:song["length_ticks"] // step]
    if not cuts.any():
        return
    points = [{"tick": i * step + step // 2, "value": round(production.eq_gain(-c), 4)} for i, c in enumerate(cuts)]
    points = [p for i, p in enumerate(points) if i in (0, len(points) - 1) or len({q["value"] for q in points[i - 1:i + 2]}) > 1]
    effect, settings = production.eq((200, 0), (production.HARSH, 0), (9000, 0))
    master["inserts"].insert(-1, {"id": "harshness", **edit.airwindows_spec(project, effect, settings),
                                  "automation": [{"id": HIGH, "points": points}]})


def _darker(control: float, db: float) -> float:
    return production.eq_gain(production.eq_db(control) - db)


def sketch_of(spec: compose.Spec) -> compose.Spec:
    """The same song with nothing but its tune and chords on one piano, and a backbeat if it has drums.
    If this does not work, no orchestra will help."""
    spec = copy.deepcopy(spec)
    spec.pop("locked", None)
    spec["title"] = f"{spec.get('title', 'Song')} (sketch)"
    return {**spec, "band": "trio", "sounds": {}, "key_change": spec.get("key_change", False),
            "without": sorted({*spec["without"], "kick", "hat", "perc", "bass", "pad", "texture", "counter"})}


CEILING = -3.7  # dBFS going into the final limiter, measured: this is where it begins to cut
CUT_LAYERED, CUT_PLAYED = 3.0, 1.0  # dB, how far the limiter may cut the tallest peaks


def _spare_peaks(project: Project, short: Song, master: Song, most: float) -> None:
    """A song may end up quieter than its goal, but its peaks are not crushed to get there."""
    trial = short["buses"][-1]
    trial.update(inserts=[i for i in master["inserts"] if i["id"] != "limiter"], trim_db=master["trim_db"], gain_db=0)
    peak = meter.db(np.abs(_listen(project, short, stems=False)["master"]).max() ** 2)
    if (over := peak - CEILING - most) > 0:
        master["trim_db"] = round(max(-24.0, master["trim_db"] - over), 1)


BETWEEN = -1.3  # dBTP, so that every player stays clean, with a little to spare for the tone changes that follow


def _stay_below(master: dict[str, Any], heard: Any) -> None:
    """Peaks can rise higher between the samples than the limiter sees. The final fader makes room for them."""
    if (over := meter.true_peak(heard) - BETWEEN) > 0:
        master["gain_db"] = round(master["gain_db"] - over - 0.05, 1)


LEAD_MARGIN = -1.0  # dB, how far the melody stands above the sum of all other parts in its own range
GUEST_MARGIN = -3.5  # the same beside a full piano: still easy to follow, and inside the music


def _bring_out_melody(faders: dict[str, Any], parts: dict[str, Any], mix: Any, wanted: float = LEAD_MARGIN) -> Any:
    """Loudness alone does not say what leads. Make room for the melody: the parts beside it give way, and it comes up."""
    if "lead" not in parts or len(parts) < 2:
        return mix
    beside = [p for p in ("keys", "pad", "texture", "counter") if p in parts]
    for _ in range(4):
        rest = sum(x for p, x in parts.items() if p != "lead")
        missing = wanted - meter.margin(parts["lead"], rest)
        if missing < 0.5:
            break
        up, down = min(1.5, missing / 2), min(1.5, missing / 2)
        for part, change in [("lead", up), *((p, -down) for p in beside)]:
            faders[f"{part}-bus"]["gain_db"] = round(faders[f"{part}-bus"]["gain_db"] + change, 1)
            parts[part] = parts[part] * 10 ** (change / 20)
    return sum(parts.values())


def vary(project: Project, layer: str, seed: int | None = None) -> dict[str, Any]:
    """Write one layer again with a new seed. Every other note, sound and setting stays as it is."""
    made = project.song.get("composition")
    if not made:
        raise DawError("not_composed", "This project was not written by the composer.", "Start one with 'daw compose'.")
    if layer not in compose.PARTS_OF:
        raise DawError("invalid_input", f"'{layer}' cannot be changed by itself.",
                       f"Choose from: {', '.join(compose.PARTS_OF)}.")
    song, spec = copy.deepcopy(project.song), copy.deepcopy(made["spec"])
    old = spec.get("seeds", {}).get(layer, spec["seed"])
    spec.setdefault("seeds", {})[layer] = old + 1 if seed is None else seed
    score, report = original_score(spec, song["project_id"])
    if made["plan"].get("composer", 1) != compose.VERSION or [[s.id, s.start + 1, s.bars] for s in score.sections] != \
            [[s["id"], s["start_bar"], s["bars"]] for s in made["plan"]["sections"]]:
        raise DawError("composer_changed", "This song was written by another version of the composer.",
                       "Its layers cannot be rewritten one at a time. Compose it again instead.", BLOCKED)
    touched = [p for p in compose.PARTS_OF[layer] if any(t["id"] == f"{p}-1" for t in song["tracks"])]
    if any(p in score.parts for p in compose.PARTS_OF[layer]) and not touched:
        raise DawError("not_found", f"The project has no {layer} part.")
    riffs.equip(score, made["plan"].get("sounds", {}).get("keys", []))
    fresh, count = patterns(score, touched, made["plan"].get("ahead_ms")), 0
    library = {s["recorded"]: s for s in sounds.load(required=False)["sounds"].values() if "recorded" in s}
    for part in touched:
        for track in (t for t in song["tracks"] if t["id"].rpartition("-")[0] == part):
            for clip in track["clips"]:
                base, late = clip["pattern"].removesuffix("-late"), clip["pattern"].endswith("-late")
                name = base.removesuffix("-sung").removesuffix("-hits").removesuffix("-struck").removesuffix("-dry")
                if name not in fresh:
                    continue
                new, before = copy.deepcopy(fresh[name]), song["patterns"][clip["pattern"]]
                if base.endswith("-sung"):
                    new["controllers"] = _besides(new, 1) + perform.vibrato(new["notes"], new["length_ticks"], bearing=_bearing(score, clip["pattern"], new["notes"]))
                if base.endswith("-hits"):
                    new["notes"] = _hits(new["notes"])
                if base.endswith("-dry"):
                    new["controllers"] = _besides(new, 64)
                if base.endswith("-struck"):
                    new["notes"] = _struck(new["notes"], next(s for s in score.sections if name == f"{s.id}-{part}"), score.meter)
                skip = new["length_ticks"] - before["length_ticks"] if late else 0
                for kind in ("notes", "controllers"):
                    if kind in new:
                        new[kind] = [{**e, "tick": e["tick"] - skip} for e in new[kind] if e["tick"] >= skip]
                new["length_ticks"] -= skip
                if "keys" in (playing := library.get(track["instrument"].get("recorded", {}).get("id"), {})) and \
                        sounds.shift_into(playing["keys"], {n["pitch"] + clip.get("transpose", 0) for n in new["notes"]}) != 0:
                    raise DawError("out_of_range", f"The new notes are outside the range of the {playing['name']}.",
                                   "Try another seed with --seed.")
                if part == "lead" and playing and sounds.steel(playing):
                    _pick_softly(new)
                song["patterns"][clip["pattern"]] = new
                count += 1
    if breaks.plays(score.spec) and layer in ("drums", "groove") and any(t["id"] == f"{breaks.PART}-1" for t in song["tracks"]):
        _resample(project, song, score)  # it is made of the drums that just changed
    plan = plan_of(score, {})
    plan["sounds"] = made["plan"]["sounds"]
    song["composition"] = {**made, "spec": score.spec, "plan": plan, "originality": originality.private(report)}
    revision = project.commit(song, f"New {layer}")
    originality.remember(song["project_id"], song["name"], lead_melodies(song))
    return {"revision": revision, "layer": layer, "seed": score.spec["seeds"][layer], "clips_changed": count,
            "originality": report}

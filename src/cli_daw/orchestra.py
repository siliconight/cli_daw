"""Who sits where: one line of the music for each group of players.

A chord is not handed to one instrument. Cellos, violas and violins each sing one voice of it, horns and winds
join as the song opens, and the tune is passed around: a soloist tells it first, and a full section takes it
over when it matters. The same idea serves synths: a mono synth plays one note at a time, so it gets one line,
and a chord on it is recorded several times, once for each voice.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, Any

from . import sounds, voices
from .errors import DawError
from .theory import nearest

if TYPE_CHECKING:
    from .compose import Note, Score

PARTS = ("horns", "winds", "timpani")  # what only an orchestra has
FIGHTS = {"tense", "aggressive", "energetic", "gritty"}
Seat = dict[str, Any]
TOP = 84


def _seat(name: str, voices: tuple[int, ...] | None = None, *, octave: int = 0, floor: float = 0, pan: float = 0, drop: float = 0) -> Seat:
    """`voices`: the lines it plays, or everything. `floor`: the energy a section needs. `drop`: dB under the first."""
    return {"name": name, "voices": voices, "octave": octave, "floor": floor, "pan": pan, "drop": drop}


BAND: dict[str, Any] = {
    "spread": "open", "headroom": 90, "warm_chords": 0, "pianos": {}, "recorded": {}, "cast": {}, "pump": False, "tape": 0.15, "swing": 0,
    "keys": "arp", "bass": "sustain", "seated": True, "use_drums": True,
    "chord_styles": {"romantic": 5, "descent": 1, "pedal": 1},
    "parts": {"pad": 0, "keys": 0.45, "bass": 0.36, "lead": 0.45, "texture": 0.62, "counter": 0.7, "winds": 0.55, "horns": 0.6, "timpani": 0.7},
    "drums": {"kick": 0.75, "snare": 0.85}, "layers": {},
    "levels": {"pad": -20, "lead": -17.5, "keys": -25, "bass": -21.5, "texture": -29, "counter": -23.5, "winds": -25.5, "horns": -22.5,
               "timpani": -23, "kick": -22, "snare": -28, "hat": -40, "perc": -40},
    "sends": {"pad": -8, "lead": -8, "keys": -8, "bass": -15, "texture": -6, "counter": -7, "winds": -6, "horns": -5, "timpani": -7,
              "kick": -9, "snare": -6},
    "reverb": {"level": -24, "decay": 0.55}, "plate": -14, "echo_less": 8, "master": {"loudness": -14, "low": -4.5, "highs": -17, "air": -25}}


def fights(score: Score) -> bool:
    return bool(FIGHTS & set(score.spec["mood"])) and score.spec["bpm"] >= 90


# A didgeridoo has one note, C sharp, so the music comes to it. Its keys are not pitches: each one is another thing that the player does.
GROWLER, HOME = "Didgeridoo", 1
BARK, BARK_DOWN, SHORT, PHRASES = 60, 61, 67, (64, 65)
RISES = {"timpani": 0.3, "kick": 0.55}  # in a wild fight the low drums are there before the peak


def wild(score: Score) -> bool:
    """A fight of tribes: low voices tell the tune, and something growls under the drums."""
    return GROWLER in score.spec.get("sounds", {}).get("cast", {}).get("texture", ()) and fights(score)


def write(score: Score) -> None:
    """The parts that only an orchestra has. Strings, tune and basses are already written."""
    from .compose import Note, chance
    steps, spec = score.meter.steps, score.spec
    lines = {s.id: score.parts.get("pad", {}).get(s.id) or voices.walk(score, s, chance(spec, "harmony", "walk", s.id)) for s in score.sections}
    made: dict[str, dict[str, list[Note]]] = {p: {} for p in (*PARTS, "kick", "snare", "perc")}
    for section in score.sections:
        here, tune = lines[section.id], score.parts.get("lead", {}).get(section.id, [])
        if "horns" in section.enters:
            made["horns"][section.id] = [Note(n.step, n.length, n.pitch, n.accent + 0.1, n.voice) for n in here if n.voice < 3]
        if "winds" in section.enters:
            full = section.energy >= 0.85
            sung = {int(n.step) // (2 * steps) for n in tune}
            made["winds"][section.id] = [Note(n.step, n.length, n.pitch + (12 if n.voice > 1 else 0), n.accent, n.voice) for n in here
                                         # until everybody plays, they breathe: two bars in four, and where the tune is silent
                                         if full or int(n.step) // (2 * steps) % 2 or int(n.step) // (2 * steps) not in sung]
        for part, writer in (("timpani", _timpani), ("kick", _low_drum), ("snare", _march), ("perc", _hand_drum)):
            if part in section.enters and spec["drums"] and part not in spec["without"]:
                made[part][section.id] = writer(score, section)
            if part == "timpani" and wild(score) and score.key.tonic == HOME and section.id in made[part]:
                made[part][section.id] = [*(replace(n, voice=0) for n in made[part][section.id]), *_growls(section, steps)]
    for part in ("kick", "snare", "hat", "perc"):
        score.parts.pop(part, None)
    score.parts.update({p: v for p, v in made.items() if any(v.values())})
    if fights(score) and "keys" in score.parts:
        score.parts["keys"] = {s.id: _driving(score, s) for s in score.sections if s.id in score.parts["keys"]}


def _driving(score: Score, section: Any) -> list[Note]:
    """Short bows that never stop: the low line leans on three, three and two, and the violins answer between."""
    from .compose import Note
    steps, notes = score.meter.steps, []
    accents = {0, 6, 12} if steps >= 14 else {0, steps // 2}
    for bar in range(section.bars):
        for step in range(0, steps, 2):
            _, here = section.chord(bar + step / steps)
            strong, turn = step in accents, bar % 4 == 3 and step >= steps - 4
            notes.append(Note(bar * steps + step, 1.9 if strong else 1.3, here[1] if strong or turn else here[0], 0.95 if strong else 0.45 + 0.1 * (step % 4 == 0), 0))
            if not strong or bar % 2:
                notes.append(Note(bar * steps + step, 1.6 if strong else 1.0, here[3] if step % 4 else here[2], 0.7 if strong else 0.4, 2))
    return notes


def _timpani(score: Score, section: Any) -> list[Note]:
    from .compose import Note
    steps, notes, driving = score.meter.steps, [], fights(score) and section.energy >= 0.8
    for bar, length, chord in section.chords:
        for i in range(length):
            at, pitch = (bar + i) * steps, nearest(46, (chord.low,), 41, 53)
            if not i or driving:
                notes.append(Note(at, 6, pitch, 0.95 if not i else 0.6))
            if driving and i % 2:
                notes += [Note(at + s, 3, pitch, a) for s, a in ((6, 0.5), (12, 0.65), (14, 0.75)) if s < steps]
    return notes


def _low_drum(score: Score, section: Any) -> list[Note]:
    from .compose import Note
    every = 1 if section.energy >= 0.95 and fights(score) else 2 if fights(score) else 4
    return [Note(bar * score.meter.steps, 4, 36, 0.95 if bar % 4 == 0 else 0.65) for bar in range(0, section.bars, every)]


def _growls(section: Any, steps: int) -> list[Note]:
    """One player with one breath: a long growl for two bars, then barks where the drums are strong. When everybody fights, mostly barks."""
    from .compose import Note
    if section.kind == "outro":  # one last growl, further back, so that the low strings can end the story
        return [Note(0, 2 * steps - 1, PHRASES[0], 0.45, 1)]
    notes = []
    for bar in range(section.bars):
        at, turn = bar * steps, bar % 8 if section.energy >= 0.8 else bar % 4
        if turn == 0:
            notes.append(Note(at, 2 * steps - 1, PHRASES[bar // 4 % 2], 0.9, 1))
        elif turn > 1:
            strokes = ((0, BARK, 0.95), (6, SHORT, 0.7), (8, BARK_DOWN, 0.9)) if bar % 4 == 3 else ((0, BARK, 0.95), (6, SHORT, 0.7), (12, BARK, 0.8))
            notes += [Note(at + s, 2 if key != BARK_DOWN else steps - s, key, accent, 1) for s, key, accent in strokes if s < steps]
    return notes


def _hand_drum(score: Score, section: Any) -> list[Note]:
    """Low, light, light, low: a figure for two hands on one drum, with an answer in every second bar. Only for a drummer who was asked to come."""
    from .compose import Note
    cell = (((0, 0.85), (3, 0.4), (6, 0.62), (8, 0.35), (10, 0.45), (12, 0.7)), ((0, 0.8), (3, 0.42), (6, 0.6), (8, 0.5), (11, 0.4), (12, 0.66), (14, 0.5)))
    return [Note(bar * score.meter.steps + s, 1, 60, a) for bar in range(section.bars) for s, a in cell[bar % 2] if s < score.meter.steps]


def _march(score: Score, section: Any) -> list[Note]:
    from .compose import Note
    if not fights(score):
        return []
    cell = (((0, 0.75), (6, 0.35), (8, 0.55), (12, 0.6)), ((0, 0.7), (4, 0.3), (6, 0.35), (8, 0.55), (10, 0.3), (12, 0.65), (14, 0.4), (15, 0.5)))
    return [Note(bar * score.meter.steps + s, 1, 60, a) for bar in range(section.bars) for s, a in cell[bar % 2] if s < score.meter.steps]


def roll(score: Score) -> None:
    """A drum roll that grows through the last bar before the peak."""
    from .compose import Note
    steps = score.meter.steps
    for section, following in zip(score.sections, score.sections[1:]):
        if following.kind == "peak" and score.spec["drums"] and "timpani" not in score.spec["without"]:
            begin = (section.bars - 1) * steps
            pitch = nearest(46, (section.chord(section.bars - 1)[0].low,), 41, 53)
            kept = [n for n in score.parts.get("timpani", {}).get(section.id, []) if n.step < begin]
            score.parts.setdefault("timpani", {})[section.id] = kept + [Note(begin + i, 1, pitch, 0.05 + 0.85 * (i / steps) ** 1.5, 0 if wild(score) else -1) for i in range(steps)]
            section.enters.setdefault("timpani", 0)


def fit(score: Score) -> None:
    """Keep the tune where violins and trumpets can play it, by moving a whole section or, rarely, a note."""
    for notes in score.parts.get("lead", {}).values():
        if notes and max(n.pitch for n in notes) > TOP:
            down = 12 if min(n.pitch for n in notes) - 12 >= 58 else 0
            for n in notes:
                n.pitch -= down or (12 if n.pitch > TOP else 0)


# ---------------------------------------------------------------- who plays it

SECTION = ("Violins", "French horn", "Flute above", "Trumpet, muted")
DEEP = ("Cellos low", "Trombone", "French horn")  # who tells the tune where high voices would whine


def tellers(score: Score) -> dict[str, tuple[str, ...]]:
    """Who sings the tune in each section. Whoever fits what the moment means: one voice for a doubt, brass or low strings for a will, and everybody
    for the end of the story. The violins are kept back until then, where the story has a fight in it."""
    from .compose import chance
    mood = set(score.spec["mood"])
    rng = chance(score.spec, "sounds", "tellers")
    solo = rng.choice(score.spec.get("sounds", {}).get("cast", {}).get("lead") or ("Clarinet", "French horn", "French horn, muted") if mood & {"dark", "tense", "melancholic", "aggressive"} else ("Clarinet", "French horn"))
    # Whoever plays alone needs a recording with several levels of force. The flute has one, so it only joins others.
    others = [n for n in ("Cellos", "Violins", "Clarinet", "French horn") if n != solo]
    result: dict[str, tuple[str, ...]] = {}
    told = [s for s in score.sections if s.id in score.parts.get("lead", {})]
    if wild(score):
        return {s.id: DEEP if s.energy >= 0.8 else ("Cellos low", "Bassoon low") if s.energy >= 0.5 else ("Cellos low",) for s in told}
    for i, section in enumerate(told):
        if section.kind == "peak" or section.energy >= 0.9:
            names = SECTION if mood & FIGHTS else SECTION[:3]
        elif section.character == "determined":
            names = ("Cellos", "Bassoon") if section.id in score.challenged else ("Trumpet, muted", "French horn")
        elif not i or section.character == "hesitant" or section.kind == "outro" or section.theme in ("hint", "echo"):
            names = (solo,)
        elif section.energy >= 0.75:
            names = ("Violins", "French horn")
        elif section.id in score.challenged:
            names = ("Cellos",)
        else:
            names = (others[i % len(others)],)
        result[section.id] = names
    return result


# Who plays the broken chords, the shimmer and the low drum. The same players in every song would give them all one color.
CHORDS = ("Concert harp", "Concert harp", "Folk harp", "Hungarian zither", "Cellos, plucked", "Marimba")
SHIMMER = ("Violins, tremolo", "Cellos, tremolo", "Vibraphone, bowed")
LOW_DRUMS = ("Bass Drum 1", "Bass Drum 1", "Frame Drum", "Bass Drum 3")


def seats(score: Score) -> dict[str, list[Seat]]:
    from .compose import chance
    synths = score.spec.get("sounds", {}).get("recorded") != "all"
    glow = [_seat("", floor=0, drop=6)] if synths else []  # a synth behind the strings, felt more than heard
    haze = [_seat("", floor=0, drop=3)] if synths else []
    # In calm music some of the basses pluck where the others begin to bow, which makes the line clear without making it loud.
    plucked = [_seat("Double bass, plucked", floor=0.5, pan=0.1, drop=3)] if not fights(score) and chance(score.spec, "sounds", "seat", "bass").random() < 0.6 else []
    from . import players
    asked = score.spec.get("sounds", {}).get("cast", {})  # whoever a place or a word brings along takes the seat
    chords, shimmer, low_drum = (chance(score.spec, "sounds", "seat", part).choice(asked.get(part, names)) for part, names in (("keys", CHORDS), ("texture", SHIMMER), ("kick", LOW_DRUMS)))
    result = {
        "pad": [_seat("Cellos", (0,), pan=0.3), _seat("Violas", (1,), pan=0.12), _seat("Violins", (2, 3), pan=-0.35), *glow],
        "horns": [_seat("French horn", (1, 2), pan=-0.2), _seat("Trombone", (0,), floor=0.85, pan=0.25, drop=2)],
        "winds": [_seat("Clarinet", (2,), pan=0.1), _seat("Flute", (3,), floor=0.7, pan=-0.12), _seat("Bassoon", (0,), floor=0.8, pan=0.18, drop=3)],
        "keys": [_seat("Cellos, short", (0,), pan=0.25), _seat("Violins, short", (2,), floor=0.8, pan=-0.3, drop=3),
                 *([_seat(chords, (2,) if players.REACH.get(chords, (0,))[0] > 50 else (0,), floor=0.5, pan=-0.1, drop=2)] if "keys" in asked and not wild(score) else [])] if fights(score)
        else [_seat(chords, pan=-0.25)],
        "bass": [_seat("Double bass, bowed", pan=0.1), *plucked, _seat("Tuba", floor=0.9, drop=4)],
        "texture": [_seat(shimmer, pan=-0.2), *haze], "timpani": [_seat("Timpani", pan=0.08)],
        "counter": [_seat("French horn" if fights(score) else "Cellos", pan=0.2)],
        "kick": [_seat(low_drum)], "snare": [_seat("Snare Drum, Rope Tension", pan=0.15)]}
    if "perc" in asked:
        result["perc"] = [_seat(chance(score.spec, "sounds", "cast", "perc").choice(asked["perc"]), pan=-0.18)]
    if wild(score):
        result["texture"] = [_seat("Cellos, tremolo", pan=-0.2)]
        result["winds"] = [_seat("Bassoon", (0,), pan=0.18)]
        result["horns"] = [_seat("French horn", (1, 2), pan=-0.2), _seat("Trombone", (0,), pan=0.25, drop=1)]
        result["kick"] = [_seat(low_drum), _seat("Bass Drum 3", drop=2)]  # skin above, and depth below
        if score.key.tonic == HOME:
            result["timpani"] = [_seat("Timpani", (0,), pan=0.08), _seat(GROWLER, (1,), pan=-0.05)]
    told = tellers(score)
    names = sorted({n for some in told.values() for n in some}, key=lambda n: (n not in SECTION, n != "Violins", n))
    where = {"Cellos": (-12, 0.2), "French horn": (-12, -0.15), "French horn, muted": (-12, -0.1), "Bassoon": (-12, 0.1), "Flute above": (12, 0), "Violins": (0, -0.2), "Trumpet, muted": (0, 0.2),
             "Cellos low": (-24, 0.2), "Bassoon low": (-24, 0.1), "Trombone": (-24, -0.2)}
    result["lead"] = [{**_seat(n.removesuffix(" above").removesuffix(" low"), octave=where.get(n, (0, 0))[0], pan=where.get(n, (0, 0.05))[1],
                               drop=0 if n == "Violins" else 2), "only": [s for s, some in told.items() if n in some]} for n in names]
    return result


ROLE_OF = {"horns": "pad", "winds": "pad", "timpani": "bass", "counter": "lead"}


def cast(score: Score, library: dict[str, Any], **wishes: Any) -> dict[str, list[sounds.Sound]]:
    """A sound for every seat. A missing recording is replaced by the synth that suits the part best."""
    result: dict[str, list[sounds.Sound]] = {}
    for part, rows in seats(score).items():
        if part not in score.parts:
            continue
        for seat in rows:
            energies = {s.id: s.energy for s in score.sections}
            played = [n for k, notes in score.parts[part].items() if energies[k] >= seat["floor"] and k in seat.get("only", energies)
                      for n in notes if seat["voices"] is None or n.voice in seat["voices"]]
            if not played:
                continue
            if part in ("kick", "snare", "perc"):  # one drum has many hits: the fullest one that gives no note is meant
                hits = sounds.rank(library, part, like=seat["name"], real=True)
                hits = sounds._dry(hits, part) or hits
                sound = hits[0] if hits else None
            elif seat["name"] == GROWLER:
                sound = _growler(library)
            else:
                sound = _named(library, seat["name"], {n.pitch for n in played}, seat["octave"]) if seat["name"] else None
            if sound is None:
                if seat["name"] and (result.get(part) or part == "timpani"):
                    continue  # the others can carry it, and no synth passes for a kettledrum
                role = ROLE_OF.get(part, part)
                try:
                    sound = sounds.choose(library, role, 1, f"{score.spec['template']}/{score.spec['seed']}/{part}",
                                          real=[False], mood=score.spec["mood"] or score.base["mood"], **wishes)[0]
                except DawError:
                    if result.get(part) or part in PARTS:
                        continue
                    raise
                sound = {**sound, "octave": seat["octave"]}
            result.setdefault(part, []).append({**sound, "seat": seat})
    return result


def _growler(library: dict[str, Any]) -> sounds.Sound | None:
    """It plays no scale, so the usual tests for a part do not suit it. These figures were measured on its growls and barks."""
    for digest, s in sorted(library["sounds"].items()):
        if s["name"] == GROWLER and "keys" in s:
            return {"id": digest[:12], "sha256": digest, **{k: v for k, v in s.items() if k != "measured"}, "shift": 0,
                    "m": {"lufs": -25.0, "peak": -9.0, "attack_ms": 8, "velocity": 6.0, "bands": [-3.0, -2.0, -6.0, -18.0, -40.0]}}
    return None


def _named(library: dict[str, Any], name: str, pitches: set[int], octave: int) -> sounds.Sound | None:
    """The recording with this name, moved by octaves until it can play every note."""
    for digest, s in sorted(library["sounds"].items()):
        if "keys" not in s or s["name"] != name or not s["measured"]:
            continue
        sound = {"id": digest[:12], "sha256": digest, **{k: v for k, v in s.items() if k != "measured"}, "m": next(iter(s["measured"].values()))}
        for shift in (octave, octave - 12, octave + 12):
            if all(p + shift in s["keys"] for p in pitches):
                return {**sound, "shift": shift}
    return None


# ---------------------------------------------------------------- one note at a time

def line(notes: list[Note]) -> list[Note]:
    """What a mono synth can play: the highest of the notes that start together, each until the next one, or a moment into it where it slides."""
    from .compose import Note
    top: dict[float, Note] = {}
    for n in notes:
        if n.step not in top or n.pitch > top[n.step].pitch:
            top[n.step] = n
    order = [top[s] for s in sorted(top)]
    def held(n: Note, after: Note | None) -> float:
        return n.length if after is None or n.slide else min(n.length, after.step - n.step)

    return [Note(n.step, held(n, after), n.pitch, n.accent, n.voice, slide=n.slide) for n, after in zip(order, [*order[1:], None])]


def lines_for_mono(chosen: dict[str, list[sounds.Sound]], entry: dict[str, tuple[float, ...]], pans: dict[str, tuple[float, ...]],
                   drops: tuple[int, ...]) -> None:
    """Record a mono synth once for each voice when its part is a chord. Any other part gives it the top line."""
    layers = chosen.get("pad", [])
    if not any(sounds.mono(s) for s in layers):
        return
    made: list[sounds.Sound] = []
    for i, sound in enumerate(layers):
        at = {"floor": entry.get("pad", (0, 0.25, 0.6))[i], "drop": drops[i]}
        if sounds.mono(sound):  # four quieter voices, spread out, add up to one layer
            made += [{**sound, "seat": {**_seat(sound["name"], (v,), pan=p), **at, "drop": drops[i] + 6}} for v, p in enumerate((0.0, -0.4, 0.4, 0.1))]
        else:
            made.append({**sound, "seat": {**_seat(sound["name"], pan=pans["pad"][i]), **at}})
    chosen["pad"] = made


def tag(seat: Seat | None) -> str:
    """The ending of a pattern's name that says which voices it holds."""
    return "-v" + "".join(map(str, seat["voices"])) if seat and seat["voices"] else ""


def heard(notes: list[Note], ending: str) -> list[Note]:
    """The notes a pattern with this ending holds."""
    if ending == "-line":
        return line(notes)
    wanted = {int(c) for c in ending.removeprefix("-v")}
    return [n for n in notes if n.voice in wanted]


ENDINGS = {"timpani": ("-v0", "-v1"), "pad": ("-v0", "-v1", "-v2", "-v3", "-v23", "-v12"), "horns": ("-v12", "-v0"), "winds": ("-v2", "-v3", "-v0"), "keys": ("-v0", "-v2", "-line"),
           "lead": ("-line",), "counter": ("-line",), "texture": ("-line",)}

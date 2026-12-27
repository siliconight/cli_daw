"""What a song is trying to say, decided before any note is written.

Every song answers four questions first: what does it say, what should the listener feel, what is it for,
and where does it hold tension and let it go. The biggest stroke is the turn: before the peak the music
stays on one chord until the ear stops expecting anything. Then a few high notes fall, and the last of them
steps into the first note of the peak.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from . import orchestra
from .theory import Chord, chord_scale, step_from

if TYPE_CHECKING:
    from .compose import Score, Section, Spec

PURPOSES = ("listen", "dance", "background")
# What it says, and what the listener should feel at the end of it.
MEANINGS = {
    "melancholic": ("Something is gone, and it was worth having.", "grief that softens into acceptance"),
    "nostalgic": ("I remember how that light looked.", "a warm ache for another time"),
    "hopeful": ("It is not over yet.", "the courage to take one more step"),
    "serene": ("Nothing is asked of you here.", "shoulders dropping, slow breath"),
    "unsettling": ("Something in this room has moved.", "attention that cannot rest"),
    "tense": ("It is coming, and there is no way around it.", "held breath, then impact"),
    "dark": ("Go down the stairs anyway.", "dread that turns into resolve"),
    "warm": ("Stay a little longer.", "being held"),
    "bright": ("Look up.", "sudden lightness"),
    "cold": ("There is nobody out here.", "distance, and one small light in it"),
    "gritty": ("I am still standing.", "stubborn pride"),
    "dreamy": ("Half asleep, and somebody says your name.", "drifting, then being found"),
    "energetic": ("Now.", "a body that has to move"),
    "aggressive": ("No further.", "anger with a direction")}
PLAIN = ("I have been thinking about this for a long time.", "a thought that slowly becomes clear")
ROLES = {"intro": "opens the space", "outro": "remembers", "peak": "lets go", "chorus": "says it out loud", "bridge": "looks away",
         "build": "tightens", "verse": "tells it quietly", "development": "worries at it", "theme": "says it"}


@dataclass(frozen=True)
class Turn:
    """The stretch that numbs, and the bar where something falls into it."""
    section: str
    hold: int  # first held bar, counted from 0 in the section
    falls: int  # the bar in which the notes fall


def purpose_of(spec: Spec) -> str:
    """What the song is for, when nobody has said."""
    return "background" if spec.get("shape") == "seamless" else "dance" if "energetic" in spec["mood"] else "listen"


def plan_turn(spec: Spec, sections: list[Section], pace: int) -> Turn | None:
    """Only for songs with a peak to turn to. Forms with a bass or a cycle of their own keep it."""
    if spec.get("purpose") == "background" or spec.get("shape") == "seamless" or spec.get("chords") in ("blues", "descent") \
            or "sections" in spec or "progression" in spec:
        return None
    for before, peak in zip(sections, sections[1:]):
        if peak.kind == "peak":
            hold = max(4 if before.bars >= 8 else 2, pace)
            if before.bars < 4 or hold > before.bars or (before.bars - hold) % pace:
                return None
            return Turn(before.id, before.bars - hold, before.bars - 1)
    return None


def held_chord(chords: list[Chord], first: bool, at: int, pace: int, goal: Chord) -> Chord:
    """The chord the music gets stuck on: one that is not yet where the peak begins."""
    here = chords[at // pace % len(chords)]
    if first or here != goal:
        return here
    return next((c for c in chords if c != goal), here)


def take_the_turn(score: Score) -> None:
    """Thin the held bars to a hum, then let a few notes fall from high up into the peak."""
    from .compose import Note, chance
    turn = score.turn
    if not turn:
        return
    at = next(i for i, s in enumerate(score.sections) if s.id == turn.section)
    section, peak, steps = score.sections[at], score.sections[at + 1], score.meter.steps
    playing = {p for p in score.parts if score.parts[p].get(section.id)}
    hum = {"bass", "texture", "kick", "pad" if "pad" in playing else "keys"} | ({"perc", "timpani"} if orchestra.wild(score) else set())
    for part in playing - hum:
        if notes := score.parts.get(part, {}).get(section.id):
            kept = [n for n in notes if n.step < turn.hold * steps]
            for n in kept:
                n.length = min(n.length, turn.hold * steps - n.step)
            score.parts[part][section.id] = kept
    silent = range(section.start + turn.hold + 1, section.start + section.bars + 1)
    score.history = [h for h in score.history if h["bar"] not in silent]
    arrival = sorted(score.parts.get("lead", {}).get(peak.id, []), key=lambda n: (n.step, -n.pitch))
    if not arrival or arrival[0].step >= steps:
        return
    size = chance(score.spec, "melody", "falling").choice((2, 3))  # by step or by third
    chord, _ = section.chord(turn.falls)
    scale, count = chord_scale(chord, score.key), 4 if steps >= 14 else 3
    pitches = [step_from(arrival[0].pitch + peak.shift, 1 + size * (count - 1 - i) - (i == 0) * (size - 2), scale) for i in range(count)]
    top = 84 if score.base.get("seated") else 90
    if max(pitches) > top:  # all of them, because the falling line is the point
        pitches = [p - 12 for p in pitches]
    start = turn.falls * steps + steps - 3 * count
    falling = [Note(start + 3 * i, 3, p, 0.35 + 0.15 * i) for i, p in enumerate(pitches)]
    score.parts["lead"].setdefault(section.id, []).extend(falling)
    section.enters.setdefault("lead", 0)


def start_from_the_core(score: Score) -> None:
    """The first time the idea is told, it stands alone: the tune and one instrument with the chords.
    The others come in after four bars, around a core that does not change."""
    if score.seamless or score.spec.get("purpose") == "dance" or "sections" in score.spec or orchestra.wild(score):  # drums do not stop in a fight of tribes
        return
    first = next((s for s in score.sections if s.theme != "echo" and score.parts.get("lead", {}).get(s.id)), None)
    if first is None or first.kind == "peak" or first.theme != "hint" and first.bars < 8:
        return
    chords = next((p for p in ("keys", "pad") if score.parts.get(p, {}).get(first.id)), None)
    if chords is None:
        return
    first.enters[chords] = first.enters["lead"] = 0
    for part in [p for p in score.parts if p not in ("lead", chords) and score.parts[p].get(first.id)]:
        if first.theme == "hint":
            score.parts[part].pop(first.id)
            first.enters.pop(part, None)
        else:
            first.enters[part] = max(4, first.enters.get(part, 0))


def aperture(section: Section) -> float:
    """How far the picture is open, from 0 (small and focused) to 1 (as wide, low and bright as it gets)."""
    return max(0.0, min(1.0, (section.energy - 0.25) / 0.6))


def described(score: Score) -> dict[str, Any]:
    """The answers, for the plan. A later reader can check the song against them."""
    says, feel = next((MEANINGS[m] for m in score.spec["mood"] if m in MEANINGS), PLAIN)
    turn = score.turn
    return {"says": says, "feel": feel, "for": score.spec.get("purpose", "listen"),
            "path": [{"section": s.id, "does": ROLES.get(s.kind, "says it"), "tension": round(min(1.0, s.energy + 0.25), 2)
                      if turn and s.id == turn.section else round(s.energy * (0.7 if s.kind == "peak" else 0.8), 2)} for s in score.sections],
            **({"turn": {"holds_from_bar": next(s.start for s in score.sections if s.id == turn.section) + turn.hold + 1,
                         "breaks_in_bar": next(s.start for s in score.sections if s.id == turn.section) + turn.falls + 1}} if turn else {})}

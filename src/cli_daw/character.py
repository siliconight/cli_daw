"""The same idea, told by somebody who has changed.

A theme is recognized by its rhythm and its line, so those stay. What changes is everything around them: whether it
dares to land, how it is played, who plays it and who stands beside it. The place in the story decides.

    hesitant    one voice, a breath before the note it lands on, and an ending that stays open
    determined  short firm notes, the landing struck three times, no sigh at the end
    fulfilled   one long breath, with a second voice moving beside it, and an ending that is home
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .theory import nearest

if TYPE_CHECKING:
    from .compose import Note, Score, Section

CALM = {"serene", "dreamy", "warm", "hopeful", "sad", "melancholic", "nostalgic"}
WHOLE = ("statement", "sequence", "same", "glimpse", "fragment")
# How a player's touch changes: force added, length of a note, how freely the time moves.
TOUCH = {"hesitant": (-0.1, 0.92, 1.5), "determined": (0.1, 0.84, 0.5), "fulfilled": (0.04, 1.03, 1.0), "": (0.0, 1.0, 1.0)}
SWELL = {"hesitant": 1.2, "determined": 0.5, "fulfilled": 1.2, "": 1.0}


def give(score: Score, sung: list[Section]) -> None:
    """Decide how each telling feels. Music for dancing, loops and backgrounds tell no story, and get none."""
    spec = score.spec
    if spec.get("purpose") != "listen" or score.seamless or "sections" in spec:
        return
    calm = bool(CALM & set(spec["mood"])) and not {"tense", "aggressive", "energetic", "gritty"} & set(spec["mood"])
    whole = next((s for s in sung if s.theme not in ("hint", "echo")), None)  # the first time it is told and not only hinted at
    for section in sung:
        if section.theme == "echo":
            continue
        if section.kind == "peak":
            section.character = "fulfilled"
        elif section.theme == "hint" or section.kind == "break" or section is whole and section.energy < 0.75:
            section.character = "hesitant"
        elif not calm and (section.id in score.challenged or section.energy >= 0.75):
            section.character = "determined"


def shape(notes: list[Note], how: str, begin: int, last: bool, section: Section, score: Score) -> list[Note]:
    """Tell two bars of the tune in the character of their section. The rhythm and the line of the idea are not touched."""
    from .compose import Note
    who, steps = section.character, score.meter.steps
    if not who or not notes or section.tune:  # a chorus is only a chorus if the same notes come back
        return notes
    made = [Note(n.step, n.length, n.pitch, n.accent) for n in notes]
    end = made[-1]
    lands = how in WHOLE and end.step >= begin + steps
    if who == "hesitant":
        if lands and end.length >= 5:
            end.step, end.length, end.accent = end.step + 2, min(6, end.length - 2), 0.4
            if len(made) > 1:
                made[-2].length = max(1, min(made[-2].length, end.step - made[-2].step - 2))
        elif how == "cadence" and last:
            chord, _ = section.chord(end.step / steps)
            open_note = nearest(end.pitch + 2, chord.tones[2:3] or chord.tones[1:2], end.pitch - 4, end.pitch + 7)
            end.pitch, end.length = open_note, min(end.length, 6)
    elif who == "determined":
        for n in made[:-1] if lands else made:
            n.length = n.length - 1 if 3 <= n.length <= 6 else n.length
        if lands and end.length >= 6:
            made[-1:] = [Note(end.step, 2, end.pitch, 0.95), Note(end.step + 2, 2, end.pitch, 0.6), Note(end.step + 4, end.length - 4, end.pitch, 1.0)]
    else:
        for a, b in zip(made, made[1:]):
            if b.step - a.step - a.length <= 4:
                chord, _ = section.chord(a.step / steps)
                at_home = a.pitch % 12 in chord.tones  # a passing note may lead on, but not linger
                a.length = max(a.length, b.step - a.step if at_home else min(3, b.step - a.step))
    return made


def beside(section: Section, lead: list[Note], score: Score) -> list[Note]:
    """A second voice that moves with the tune, a third or a sixth below it, so that at last it is not alone."""
    from .compose import Note
    result: list[Note] = []
    for n in sorted(lead, key=lambda n: n.step):
        chord, _ = section.chord(n.step / score.meter.steps)
        if n.length < 4 or n.pitch % 12 not in chord.tones or result and n.step < result[-1].step + result[-1].length:
            continue
        near = result[-1].pitch if result else 64
        options = [n.pitch - d for d in (3, 4, 8, 9, 15, 16) if (n.pitch - d) % 12 in chord.tones and 53 <= n.pitch - d <= 71]
        if options:
            result.append(Note(n.step, n.length, min(options, key=lambda p: abs(p - near)), 0.55 + 0.3 * n.accent))
    return result

"""What a bass line needs after its notes are written: room for the kick, less weight where a song is vulnerable, and a tone that lives.

Where a note ends is as much of the groove as where it begins. A higher, clearer bass can carry a quiet moment better than a deep one.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .compose import Score

GROOVES = ("groove", "riff")  # lines that move with the drums. A held bass and a machine's pulse keep their own lengths
QUIET = 0.5  # energy
HIGHEST = 52  # above this a bass is a melody


def refine(score: Score) -> None:
    line = score.parts.get("bass")
    if not line or score.base["bass"] not in GROOVES:
        return
    _give_way(score, line)
    if score.spec.get("sounds", {}).get("bass") != "sub":  # a sub was asked for, so it stays one
        _lighten(score, line)


def _give_way(score: Score, line: dict[str, Any]) -> None:
    """A held note ends a moment before the next kick, so that the kick is felt. Every other bar, the first note stays, for weight."""
    steps = score.meter.steps
    for section, notes in line.items():
        kicks = sorted({n.step for n in score.parts.get("kick", {}).get(section, []) if n.accent >= 0.5})
        for n in notes:
            if n.step % (2 * steps) == 0:
                continue
            hit = next((k for k in kicks if n.step + 2 <= k < n.step + n.length), None)
            if hit is not None:
                n.length = hit - n.step - 0.5


def _lighten(score: Score, line: dict[str, Any]) -> None:
    """Before the song has opened up, the bass sings an octave higher. The low end is then something to arrive at."""
    full = [s for s in score.sections if s.id in line and s.energy >= QUIET]
    for section in score.sections:
        notes = line.get(section.id)
        if notes and full and section.energy < QUIET and max(n.pitch for n in notes) + 12 <= HIGHEST:
            for n in notes:
                n.pitch += 12

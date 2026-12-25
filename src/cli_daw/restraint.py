"""Take away what the song does not need. The last step of writing, when everything is there.

"Don't play what's there, play what's not there." A tune that has been heard goes on in the listener's head, and says more when it is
not played. So the whole song is written first, with the tune in every place that could have it. Then this step asks of each two bars
whether the song would miss them, and lets the band carry the ones that it would not. What stays has room around it.

It never adds a note, and it never fills a gap that it made. How far it goes is the spec's `restraint`, from 0 (keep everything) to 1.
A song that was saved without that word keeps every note it has.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .compose import Score, Section

USUAL = {"listen": 0.6, "background": 0.7, "dance": 0.5}
BREATH = 8  # bars: nobody sings longer than this without taking one
# How little is lost without these two bars. What says something again goes first. What is not in this list is never taken.
SPARE = {"same": 1.0, "sequence": 0.8, "fragment": 0.6, "question": 0.6, "build": 0.55, "urgent": 0.45, "cadence": 0.35}
AGAIN = 0.75  # the whole idea, told once more later in the same section
CARRIES = ("pad", "keys", "texture", "horns", "winds")  # who can hold a place where the tune is silent
BESIDE_PIANO = 0.14  # a piano with both hands is a whole song already, and a tune on top of it soon sounds like decoration
LEAD = 0.5  # steps by which a grace note may come before its bar


def usual(spec: dict[str, Any]) -> float:
    """What a new song gets when nobody has said. One phrase, or a form given by hand, is left as it is."""
    return 0.0 if "sections" in spec or spec.get("shape") == "sting" else USUAL.get(spec.get("purpose", ""), 0.6)


def _within(notes: list[Any], begin: float, end: float) -> list[Any]:
    return [n for n in notes if begin - LEAD <= n.step < end - LEAD]


def _held(score: Score, section: Section, begin: float, end: float) -> bool:
    """Whether somebody holds the harmony all through these bars, so that the silence stands in something."""
    for at in range(int(begin), int(end), score.meter.steps):
        if not any(n.step < at + score.meter.steps and n.step + n.length > at and n.step >= section.enters.get(p, 0) * score.meter.steps
                   for p in CARRIES for n in score.parts.get(p, {}).get(section.id, [])):
            return False
    return True


def bars_of(score: Score) -> list[bool]:
    """For each bar of the song, whether the tune starts a note in it or still holds one for half of it."""
    steps, result = score.meter.steps, []
    for section in score.sections:
        notes = score.parts.get("lead", {}).get(section.id, [])
        for bar in range(section.bars):
            a, b = bar * steps, (bar + 1) * steps
            result.append(any(a - LEAD <= n.step < b - LEAD or min(b, n.step + n.length) - max(a, n.step) >= steps / 2 for n in notes))
    return result


def runs(told: list[bool]) -> list[tuple[int, int]]:
    """Where the tune goes on without a silent bar: first bar and length."""
    found: list[tuple[int, int]] = []
    for i, on in enumerate(told):
        if on and i and told[i - 1]:
            found[-1] = (found[-1][0], found[-1][1] + 1)
        elif on:
            found.append((i, 1))
    return found


def _lay_out(score: Score) -> None:
    """One section, after the idea is known, passes without the tune: the band plays what it stood on, and the listener sings it.
    Chosen by the form alone, so that a new melody has its places where the old one had them."""
    told = [s for s in score.sections if score.parts["lead"].get(s.id) and s.theme in ("full", "sparse", "fragment")]
    if len(told) < 4:
        return
    held = score.turn.section if score.turn else ""
    options = [s for s in told[1:] if s.kind not in ("peak", "chorus") and s.id != held and s.id not in score.challenged
               and _held(score, s, 0, s.bars * score.meter.steps)]
    if options:
        section = max(options, key=lambda s: (s.theme != "fragment", len([p for p in CARRIES if score.parts.get(p, {}).get(s.id)]), s.start))
        _silence(score, section, 0, section.bars, ("lead", "counter"))  # nobody answers when nobody asked
        section.enters.pop("counter", None)
        section.enters.pop("lead", None)


def _silence(score: Score, section: Section, bar: int, bars: int, parts: tuple[str, ...] = ("lead",)) -> None:
    steps = score.meter.steps
    begin, end = bar * steps, (bar + bars) * steps
    if section.character == "fulfilled":  # a voice beside the tune goes with it
        parts = ("lead", "counter")
    for part in parts:
        notes = score.parts.get(part, {}).get(section.id, [])
        gone = {id(n) for n in _within(notes, begin, end)}
        kept = [n for n in notes if id(n) not in gone]
        for n in kept:
            if n.step < begin:
                n.length = min(n.length, begin - n.step)
        if kept:
            score.parts[part][section.id] = kept
        else:
            score.parts.get(part, {}).pop(section.id, None)
    first = section.start + bar + 1
    score.history = [h for h in score.history if h["change"] == "answer" or not first <= h["bar"] < first + bars]
    score.left_out.append({"section": section.id, "bar": first, "bars": bars})


def _alike(score: Score, section: Section, until: int) -> list[Section]:
    """A chorus is only a chorus if the same notes come back. What is taken from one is taken from all."""
    big = ("chorus", "peak")
    if not section.tune or section.kind not in big:
        return [section]
    return [s for s in score.sections if s.tune == section.tune and s.kind in big and s.bars >= until and score.parts["lead"].get(s.id)]


def take_away(score: Score) -> None:
    """Leave out what the song can do without, the most dispensable first, until the tune has room."""
    from . import players, tune
    from .compose import chance
    wish = score.spec.get("restraint", 0)
    if not wish or not any(score.parts.get("lead", {}).values()):
        return
    if wish >= 0.4:
        _lay_out(score)
    guest = players.guest(score.base, score.spec)
    share, steps = 0.8 - 0.6 * wish - (BESIDE_PIANO if guest else 0), score.meter.steps
    whole = 2 if guest else BREATH  # bars of the peak that are always sung
    places = {s.id: s for s in score.sections}
    first = next((h for h in score.history if h["change"] in tune.TOLD), None)
    refused: set[tuple[str, int]] = set()
    while True:
        told = bars_of(score)
        long = {b for start, n in runs(told) if n > BREATH for b in range(start, start + n)}
        full = sum(told) > share * len(told)
        if not long and not full:
            break
        options = []
        for h in score.history:
            section, at = places[h["section"]], h["bar"] - 1
            inside, bars = at - section.start, min(2, places[h["section"]].bars - (at - places[h["section"]].start))
            if (section.id, at) in refused or section.theme in ("echo", "hint"):
                continue
            together = _alike(score, section, inside + bars)
            if any(x.kind == "peak" and (inside < whole or inside + bars >= x.bars) or first and first["bar"] - 1 - x.start == inside for x in together):
                continue
            spare = AGAIN if h["change"] == "statement" and inside >= BREATH else SPARE.get(h["change"])
            notes = score.parts["lead"].get(section.id, [])
            here = _within(notes, inside * steps, (inside + bars) * steps)
            if spare is None or not here or len(here) == len(notes) or not (full or long & {at, at + 1}):
                continue
            beside = sum(not 0 <= b < len(told) or not told[b] for b in (at - 1, at + bars))  # one long silence says more than two short ones
            in_the_way = 0.6 if long & {at, at + 1} else 0
            taste = 0.25 * chance(score.spec, "melody", "restraint", section.id, inside).random()
            options.append((spare + 0.2 * beside + in_the_way + taste, at, h, section, inside, bars))
        if not options:
            break
        _, at, _, section, inside, bars = max(options, key=lambda o: o[:2])
        together = _alike(score, section, inside + bars)
        if not all(_held(score, x, inside * steps, (inside + bars) * steps) for x in together):
            refused.add((section.id, at))
            continue
        before = {(p, x.id): [(n, n.length) for n in score.parts.get(p, {}).get(x.id, [])] for p in ("lead", "counter") for x in together}
        history, faults, count = score.history, len(tune.problems(score)), len(score.left_out)
        for x in together:
            _silence(score, x, inside, bars)
        if len(tune.problems(score)) > faults:  # the song did need it
            for (part, id), notes in before.items():
                if notes:
                    for n, length in notes:
                        n.length = length
                    score.parts[part][id] = [n for n, _ in notes]
            score.history = history
            del score.left_out[count:]
            refused.add((section.id, at))
    score.left_out.sort(key=lambda x: x["bar"])


def described(score: Score) -> dict[str, Any]:
    """For the plan: how much of the song has the tune in it, and where it was taken out."""
    told = bars_of(score)
    return {"bars_with_the_tune": sum(told), "left_out": score.left_out}

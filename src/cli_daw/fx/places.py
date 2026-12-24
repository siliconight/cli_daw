"""Places a sound can happen in: rooms worked out from their walls, and open spaces from what stands around.

A room is heard in two parts. The first reflections come from each wall at its own moment, and tell how large the room
is. After them comes a tail, whose highs fade sooner than its lows. Outdoors there are no walls: a field gives almost
nothing back, trees scatter, houses throw a sound to and fro, and a canyon answers.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

import numpy as np

from . import shape

RATE = shape.RATE
SPEED = 343.0  # meters per second
LOW_CUT = 180  # Hz. What comes back leaves the lows to the sound itself, or they pile up into mud.
# size in meters; seconds until the middle range has faded by 60 dB; how much longer or shorter the lows and highs take;
# how hard the walls are; the level of everything that comes back, in dB of the sound itself, low enough that the sound stays in front; and the share of the first reflections.
PLACES: dict[str, dict[str, Any]] = {
    "car": {"size": (1.5, 2.4, 1.2), "seconds": 0.09, "low": 1.6, "high": 0.5, "hard": 0.6, "level": -5, "first": 0.8},
    "small_room": {"size": (3.3, 4.3, 2.5), "seconds": 0.35, "low": 1.2, "high": 0.75, "hard": 0.8, "level": -6, "first": 0.7},
    "bathroom": {"size": (2.1, 2.9, 2.4), "seconds": 0.8, "low": 0.7, "high": 0.9, "hard": 0.93, "level": -5, "first": 0.55},
    "corridor": {"size": (1.8, 24, 2.6), "seconds": 1.1, "low": 0.9, "high": 0.65, "hard": 0.92, "level": -6, "first": 0.6},
    "hall": {"size": (16, 27, 8), "seconds": 2.0, "low": 1.2, "high": 0.5, "hard": 0.85, "level": -8, "first": 0.35},
    "cathedral": {"size": (24, 70, 23), "seconds": 5.5, "low": 1.2, "high": 0.4, "hard": 0.9, "level": -8, "first": 0.2},
    "warehouse": {"size": (38, 61, 13), "seconds": 3.6, "low": 1.3, "high": 0.45, "hard": 0.92, "level": -8, "first": 0.35},
    "cave": {"size": (8, 14, 5.5), "seconds": 2.6, "low": 1.3, "high": 0.45, "hard": 0.9, "level": -8, "first": 0.3, "uneven": 0.35},
    "tunnel": {"size": (5.2, 90, 4.8), "seconds": 3.0, "low": 1.4, "high": 0.5, "hard": 0.95, "level": -7, "first": 0.45},
    "field": {"seconds": 1.4, "low": 1.2, "high": 0.25, "level": -21, "before": 0.22},
    "forest": {"seconds": 1.5, "low": 1.0, "high": 0.4, "level": -12, "before": 0.03, "trees": 90},
    "street": {"seconds": 1.6, "low": 1.0, "high": 0.55, "level": -9, "before": 0.05, "across": 15.0},
    "canyon": {"seconds": 2.4, "low": 1.2, "high": 0.35, "level": -10, "before": 0.3, "answers": (0.52, 1.13, 1.86)},
}
OPEN = {"field", "forest", "street", "canyon"}
# The first that fits wins. What it covers is taken out of the sentence, so "a small room" does not make the sound small.
_LARGE, _SMALL = r"(?:large |big |huge |great |empty |old |stone |concrete )*", r"(?:small |tiny |little |tiled |empty |old |dark )*"
_WORDS = [(name, re.compile(rf"\b(?:(?:in|inside|on|at|from|through|down|across|under)(?: of)? )?(?:(?:a|an|the|some) )?(?:{words})\b")) for name, words in (
    ("bathroom", rf"{_SMALL}(?:bathroom|shower|restroom|toilet)s?"),
    ("corridor", rf"{_LARGE}{_SMALL}(?:corridor|hallway|stairwell|staircase)s?"),
    ("cathedral", rf"{_LARGE}(?:cathedral|church|temple)(?:e?s)?"),
    ("warehouse", rf"{_LARGE}(?:warehouse|hangar|factory|arena|stadium)s?"),
    ("hall", rf"{_LARGE}(?:hall|theat(?:er|re)|auditorium|ballroom|throne room)s?|(?:large |big |huge |great )+(?:\w+ )?room"),
    ("cave", rf"{_LARGE}{_SMALL}(?:cave|cavern|dungeon|crypt|mine)s?"),
    ("tunnel", rf"{_LARGE}{_SMALL}(?:tunnel|sewer|subway|underpass|vault|bunker)s?"),
    ("canyon", rf"{_LARGE}(?:canyon|valley|gorge|mountain)s?"),
    ("forest", rf"{_LARGE}{_SMALL}(?:forest|wood|jungle|tree)s"  r"|(?:a |the )?(?:forest|jungle)"),
    ("small_room", rf"{_SMALL}(?:bedroom|office|kitchen|closet|cabin|cell|apartment|house)s?|(?:small |tiny |little |tight )+(?:\w+ )?room|indoors|inside$"),
    ("field", rf"{_LARGE}(?:open )?(?:field|desert|meadow|plain)s?|the open|outside|outdoors|open air"))]
_WORDS += [("street", re.compile(r"\b(?:in|on|down|across|between) (?:a |an |the )?(?:\w+ )?(?:street|alley|alleyway|city|town)s?\b")),
           ("car", re.compile(r"\b(?:in|inside) (?:a |an |the |my )?(?:car|truck|vehicle)\b")),
           ("small_room", re.compile(r"\b(?:in|inside) (?:a |an |the )?room\b"))]


_BEFORE = re.compile(r"(?:in|inside|on|at|from|through|down|across|under|outside|outdoors|indoors)\b")


def find(text: str) -> tuple[str | None, str]:
    """The place that a sentence names last, and the sentence without its places."""
    found: list[tuple[int, str]] = []
    for name, pattern in _WORDS:
        at = 0
        while match := pattern.search(text, at):
            at = match.end()
            after = re.match(r"\s*([a-z]+)", text[at:])
            if after and after[1] not in ("and", "or", "with", "plus", "then", "for", "far", "from", "while") and not _BEFORE.match(match[0]):
                continue  # "a vault door" is a door
            found.append((match.start(), name))
            text = text[:match.start()] + ",".ljust(match.end() - match.start()) + text[match.end():]
    return (max(found)[1] if found else None), text


def _walls(place: dict[str, Any], rs: np.random.RandomState, reach: float) -> np.ndarray:
    """The first reflections in a box: every wall works as a mirror, and mirrors show each other."""
    size = np.array(place["size"], float)
    source, ear = size * rs.uniform(0.3, 0.7, 3), size * rs.uniform(0.3, 0.7, 3)
    source[1] = ear[1] + min(1.5, size[1] / 4)
    source[2] = ear[2] = min(1.6, size[2] / 2)
    counts = [np.arange(-n, n + 1) for n in np.minimum(24, np.ceil(reach * SPEED / size / 2)).astype(int)]
    grid = np.stack(np.meshgrid(*counts, (0, 1), (0, 1), (0, 1), indexing="ij"), -1).reshape(-1, 6)
    order, flip = grid[:, :3], grid[:, 3:]
    spots = 2 * order * size + (1 - 2 * flip) * source - ear
    bounces = np.abs(2 * order - flip).sum(1)
    away = np.linalg.norm(spots, axis=1)
    direct = np.linalg.norm(source - ear)
    keep = (bounces > 0) & (away - direct < reach * SPEED)
    spots, bounces, away = spots[keep], bounces[keep], away[keep]
    late = (away - direct) / SPEED * RATE
    if uneven := place.get("uneven", 0):  # rock is not flat, so nothing returns exactly when it should
        late *= rs.uniform(1 - uneven, 1 + uneven, len(late))
    level = place["hard"] ** bounces * direct / away
    level *= np.clip(1 - late / (reach * RATE), 0, 1) ** 0.5
    side = np.clip(spots[:, 0] / away, -1, 1)
    angle = (side + 1) * np.pi / 4
    result = np.zeros((round(reach * 2 * RATE) + 2, 2))
    for softer, cutoff in ((bounces <= 2, 12000), ((bounces > 2) & (bounces <= 6), 7000), (bounces > 6, 4000)):
        part = np.zeros_like(result)
        whole = np.floor(late[softer]).astype(int)
        share = late[softer] - whole
        for c, turn in enumerate((np.cos, np.sin)):
            amount = level[softer] * turn(angle[softer])
            np.add.at(part[:, c], whole, amount * (1 - share))
            np.add.at(part[:, c], whole + 1, amount * share)
        result += shape.filtered(part, "low", cutoff)
    return result


def _tail(place: dict[str, Any], seconds: float, rs: np.random.RandomState, begin: float) -> np.ndarray:
    """What is left once the reflections are too many to tell apart. It grows in, and its highs go first."""
    n = round((begin + seconds * max(1.0, place["low"])) * RATE)
    t = np.maximum(0, np.arange(n) / RATE - begin)
    noise, result = rs.normal(0, 1, (n, 2)), np.zeros((n, 2))
    for lowest, highest, last in ((110, 500, place["low"]), (500, 2500, 1.0), (2500, 10000, place["high"])):
        band = shape.filtered(shape.filtered(noise, "high", lowest), "low", highest)
        result += band * np.exp(-6.9 * t / (seconds * last))[:, None]
    grow = max(0.004, min(0.08, begin))
    result[:round(begin * RATE)] = 0
    return result * np.minimum(1, t / grow)[:, None]


def _outside(place: dict[str, Any], rs: np.random.RandomState) -> np.ndarray:
    """What comes back from the ground, trees, houses or rock."""
    result = np.zeros((round(2.6 * RATE), 2))

    def give(at: float, level: float, side: float, cutoff: float, blur: float = 0.0) -> None:
        length = max(1, round(blur * RATE))
        piece = rs.normal(0, 1, (length, 2)) * np.hanning(length + 2)[1:-1, None] if blur else np.ones((1, 2))
        piece = piece / np.sqrt((piece**2).sum() / 2) * level * np.sqrt([1 - side, 1 + side])
        ready = shape.filtered(np.vstack([piece, np.zeros((960, 2))]), "low", cutoff)
        first = round(at * RATE)
        ready = ready[:max(0, len(result) - first)]
        result[first:first + len(ready)] += ready
    if trees := place.get("trees"):
        for at in np.sort(rs.uniform(0.015, 0.6, trees)):
            give(at, 0.5 * np.exp(-at / 0.16) * rs.uniform(0.3, 1), rs.uniform(-0.9, 0.9), 5000 - 4000 * at, 0.004)
    if across := place.get("across"):
        for i in range(1, 11):  # from house to house and back
            give(i * across / SPEED * 1.0 + rs.uniform(0, 0.006), 0.72**i, 0.7 * (-1) ** i, 7500 / i**0.35, 0.003 + 0.002 * i)
    for i, at in enumerate(place.get("answers", ())):
        give(at, 0.6**i, rs.uniform(-0.8, 0.8), 2600 / (1 + 0.5 * i), 0.05 + 0.04 * i)
    return result


def rings(room: dict[str, Any] | None) -> float:
    """How many seconds go by before a place is silent again."""
    if not room:
        return 0.0
    return len(echoes(room["place"], room["seconds"])) / RATE if "place" in room else float(room["seconds"])


@lru_cache(maxsize=32)
def echoes(name: str, seconds: float, seed: int = 1) -> np.ndarray:
    """Everything that comes back in a place, with the energy of the sound itself."""
    place = PLACES[name]
    rs = np.random.RandomState(seed)
    if "size" in place:
        volume = float(np.prod(place["size"]))
        reach = min(0.12, max(0.02, 0.002 * volume**0.5), max(0.02, seconds * 0.6))
        first, tail, share = _walls(place, rs, reach), _tail(place, seconds, rs, reach * 0.4), place["first"]
    else:
        first, tail = _outside(place, rs), _tail(place, seconds, rs, place["before"])
        share = 0.75 if first.any() else 0.0
    result = np.zeros((max(len(first), len(tail)), 2))
    for part, energy in ((first, share), (tail, 1 - share)):
        if energy:
            result[:len(part)] += part * np.sqrt(energy / ((part**2).sum() / 2))
    result = shape.filtered(result, "high", LOW_CUT)
    loud = np.flatnonzero(np.abs(result).max(1) > np.abs(result).max() * 1e-4)
    return result[:loud[-1] + 1] / np.sqrt((result**2).sum() / 2)


def around(audio: np.ndarray, name: str, seconds: float, level: float) -> np.ndarray:
    """A sound, and the place answering it."""
    back = echoes(name, seconds)
    length = len(audio) + len(back)
    size = shape.fast(length)
    wet = np.fft.irfft(np.fft.rfft(audio, size, axis=0) * np.fft.rfft(back, size, axis=0), size, axis=0)[:length]
    wet *= 10 ** (level / 20)
    if name in OPEN:  # the ground, just below
        wet[288:288 + len(audio)] += 0.3 * shape.filtered(audio, "low", 2500)
    wet[:len(audio)] += audio
    return wet

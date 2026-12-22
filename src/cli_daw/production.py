"""The standard sound: how each part of a song is driven, shaped and widened.

A main part is two or three layered synths feeding one bus. The bus runs a channel strip in
the order of a Manley VOXBOX (compressor, preamp, EQ), then width and movement. The EQ gives
each role its own space. Bass and kick stay in the center.
"""

from __future__ import annotations

from typing import Any

from . import edit
from .errors import DawError
from .project import Project
from .song import Song, find, track_events

Chain = list[tuple[str, dict[str, float]]]


def _cube(hz: float, low: float, span: float) -> float:
    return round(min(1.0, max(0.0, (hz - low) / span)) ** (1 / 3), 4)


def _gain(db: float) -> float:
    """The EQ control for a boost or cut at the center of a band."""
    change = 10 ** (db / 20) - 1
    level = abs(change) ** 0.5 if change <= 1 else change ** (1 / 3)
    return round(0.5 + (level / 4 if change > 0 else -level / 2), 4)


def cut_below(hz: float) -> tuple[str, dict[str, float]]:
    return "BiquadHiLo", {"highpass": round(min(1.0, max(0.0, (hz - 20) / 330)), 4)}


def eq(low: tuple[float, float], high: tuple[float, float], treble: tuple[float, float]) -> tuple[str, dict[str, float]]:
    """Three broad bands, each (Hz, dB): 20-2,220, 600-7,000 and 1,500-16,000 Hz."""
    return "Parametric", {"low-freq": _cube(low[0], 20, 2200), "low": _gain(low[1]),
                          "high-freq": _cube(high[0], 600, 6400), "high": _gain(high[1]),
                          "treble-freq": _cube(treble[0], 1500, 14500), "treble": _gain(treble[1])}


# Each preamp setting expects about -18 LUFS going in; quieter material stays cleaner.
ROLES: dict[str, Chain] = {
    "pad": [cut_below(170), ("VariMu", {"intensity": 0.2}), ("Mackity", {"input": 0.18}),
            eq((420, -4), (1500, -4), (7000, 9)), ("StereoChorus", {"speed": 0.25, "depth": 0.3}),
            ("Wider", {"width": 0.58, "center": 0.5})],
    "lead": [cut_below(200), ("ButterComp2", {"compress": 0.4}), ("Mackity", {"input": 0.2}),
             eq((500, -2), (2200, 6), (6500, 6)), ("StereoChorus", {"speed": 0.35, "depth": 0.1})],
    "keys": [cut_below(150), ("ButterComp2", {"compress": 0.5}), ("Mackity", {"input": 0.2}),
             eq((350, -4), (3200, 7), (9000, 7))],
    "bass": [cut_below(32), ("VariMu", {"intensity": 0.25}), ("Mackity", {"input": 0.22}),
             eq((280, -4), (900, 6), (3000, 2))],
    "texture": [cut_below(300), ("VariMu", {"intensity": 0.2}), ("Tube2", {"input": 1.0, "tube": 0.8}),
                eq((500, -4), (1800, -3), (8000, 6)), ("StereoChorus", {"speed": 0.2, "depth": 0.4}),
                ("Wider", {"width": 0.7, "center": 0.45})],
    "kick": [("ButterComp2", {"compress": 0.2}), ("Mackity", {"input": 0.22}),
             eq((330, -7), (3500, 6), (7000, 0))],
    "snare": [cut_below(110), ("ButterComp2", {"compress": 0.3}), ("Mackity", {"input": 0.25}),
              eq((210, 4), (800, -4), (5500, 5))],
    "hats": [cut_below(350), ("ButterComp2", {"compress": 0.2}), ("Mackity", {"input": 0.18}),
             eq((500, -3), (2500, -3), (10000, 3))],
}


def role_inserts(project: Project, target: str, role: str) -> list[dict[str, Any]]:
    """The standard effects for one part, ready to add to a track or bus."""
    if role not in ROLES:
        raise DawError("role_unknown", f"There is no standard sound for '{role}'.", f"Choose from: {', '.join(ROLES)}.")
    return [{"id": f"{target}-{effect.lower()}", **edit.airwindows_spec(project, effect, settings)}
            for effect, settings in ROLES[role]]


def pump(song: Song, target: str, *, depth_db: float = 8, recover_beats: float = 0.75, follow: str | None = None,
         every_beats: float = 1, start: int = 0, end: int | None = None) -> int:
    """Duck a track or bus on every kick, or on every beat, like sidechain compression.

    It is plain volume automation, so it is exact and needs no plugin. Returns the number of dips.
    """
    if not 0 < depth_db <= 60 or not 0.05 <= recover_beats <= 16 or not 0.125 <= every_beats <= 64:
        raise DawError("invalid_input", "That pumping is out of range.",
                       "Use a depth up to 60 dB, a recovery of 0.05 to 16 beats, and dips at least 0.125 beats apart.")
    node, ppq = find(song, target), song["timebase"]["ppq"]
    if node.get("gain_automation"):
        raise DawError("automation_exists", f"'{target}' already changes volume over time.",
                       f"Clear it with 'daw automate PROJECT {target} gain', or pump a bus it feeds.")
    end = song["length_ticks"] if end is None else min(end, song["length_ticks"])
    if follow:
        source = find(song, follow, ("tracks",))
        if source["type"] != "instrument":
            raise DawError("invalid_input", f"'{follow}' holds audio, not notes.", "Follow a track that plays notes.")
        hits = sorted({n["tick"] for n in track_events(song, source)[0]})
    else:
        step = round(every_beats * ppq)
        hits = list(range(start, end, step))
    hits = [t for t in hits if start <= t < end]
    if not hits:
        raise DawError("invalid_input", "There is nothing to pump to in that part of the song.")
    attack, recover = max(1, ppq // 80), round(recover_beats * ppq)
    points = [{"tick": t, "value": 0.0} for t in (0, hits[0] - attack)] if hits[0] > attack else []
    for i, hit in enumerate(hits):
        following = hits[i + 1] - attack if i + 1 < len(hits) else None
        for part in (0, 0.15, 0.35, 0.6, 1):  # quick at first, then easing back to full level
            tick = hit + round(recover * part)
            value = -depth_db * (1 - part) ** 1.6
            if following is not None and tick >= following:
                break
            points.append({"tick": tick, "value": round(value, 3)})
        # Hold until just before the next hit, then drop over a few milliseconds without a click.
        if following is not None and following > points[-1]["tick"]:
            points.append({"tick": following, "value": points[-1]["value"]})
    if len(points) > 10_000:
        raise DawError("invalid_input", "That is too many dips.", "Pump fewer bars, or dip less often.")
    node["gain_automation"] = points
    return len(hits)

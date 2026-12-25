"""How far a long request has come, for the terminal, for AI apps and for a second window.

A request is a list of steps, and each step has a usual time, learned from earlier runs on this computer. Inside a step, the audio
engine's growing file shows how far it is. So the number is measured, and only the time that is left is an estimate.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from .files import app_home, save_own_json

WRITE, LOAD, BALANCE, OPEN, CHECK, EXPORT, TYPES = ("Writing the notes.", "Loading sounds.", "Balancing the levels.", "Opening the song up.",
                                                    "Checking the mix.", "Exporting the song.", "Writing the other file types.")
CHANGE, EFFECTS, SAVE, SORT = "Changing the song.", "Making the sounds.", "Saving the sounds.", "Sorting everything for the game."
USUAL = {WRITE: 3, LOAD: 12, BALANCE: 90, OPEN: 25, CHECK: 20, EXPORT: 22, TYPES: 6, CHANGE: 5, EFFECTS: 15, SAVE: 5, SORT: 30}  # seconds, for a song of 1.5 minutes
SONG = (WRITE, LOAD, BALANCE, OPEN, CHECK, EXPORT)
ALIVE = 10  # seconds. A note on disk that is older belongs to a program that was ended
EVERY = 0.5


class _Level:
    def __init__(self, steps: list[tuple[str, float]], size: float):
        self.steps, self.size, self.at, self.inner, self.since, self.renders = steps, size, 0, 0.0, time.monotonic(), 0

    def fraction(self, inner: float) -> float:
        whole = sum(s for _, s in self.steps) or 1
        return (sum(s for _, s in self.steps[:self.at]) + self.steps[self.at][1] * inner) / whole


_lock = threading.RLock()
_levels: list[_Level] = []
_state: dict[str, Any] = {}
_ticker: threading.Thread | None = None
quiet = False  # an AI app reads standard output, and nobody reads the rest


def _file() -> Path:
    return app_home() / "progress" / f"{os.getpid()}.json"


def _learned() -> dict[str, dict[str, float]]:
    try:
        found = json.loads((app_home() / "pace.json").read_text(encoding="utf-8"))
        return {k: v for k, v in found.items() if isinstance(v, dict) and all(isinstance(v.get(n), (int, float)) and v[n] > 0 for n in ("seconds", "renders"))}
    except (OSError, ValueError, AttributeError):
        return {}


def usual(step: str, size: float = 1) -> float:
    """Seconds that a step usually takes here. `size` is 1 for a song of 1.5 minutes."""
    return _learned().get(step, {}).get("seconds", USUAL.get(step, 10)) * size


def size_of(minutes: float) -> float:
    return (minutes + 0.5) / 2


def _learn(step: str, seconds: float, renders: int, size: float) -> None:
    if step not in USUAL or seconds < 0.2:
        return
    known = _learned()
    old = known.get(step, {"seconds": seconds / size, "renders": max(1, renders)})
    known[step] = {"seconds": round(0.6 * old["seconds"] + 0.4 * seconds / size, 2), "renders": round(0.6 * old["renders"] + 0.4 * max(1, renders), 2)}
    with contextlib.suppress(OSError):
        save_own_json(app_home() / "pace.json", known)


@contextlib.contextmanager
def job(title: str, steps: list[tuple[str, float]], size: float = 1, *, pieces: bool = False) -> Iterator[None]:
    """A request with its steps and their usual seconds. One inside another fills the step that the outer one is at.
    With `pieces`, each step is a whole song or sound, and its name is shown."""
    global _ticker
    with _lock:
        first = not _levels
        _levels.append(_Level(steps, size))
        if first:
            _state.clear()
            _state.update(title=title, now=steps[0][0], began=time.monotonic(), shown=0.0, width=0, learn=[], pieces=pieces)
            _ticker = threading.Thread(target=_tick, daemon=True)
            _ticker.start()
    try:
        yield
        _leave(_levels[-1])
        if first:
            for step in _state["learn"]:
                _learn(*step)
    finally:
        with _lock:
            _levels.pop()
            if first:
                _wipe()
                _file().unlink(missing_ok=True)
                _state.clear()


def _leave(level: _Level) -> None:
    if _state:
        _state["learn"].append((level.steps[level.at][0], time.monotonic() - level.since, level.renders, level.size))


def step(text: str) -> None:
    """Go on to the step of this name. A name that is not in the list is only shown."""
    with _lock:
        if not _levels:
            return
        level = _levels[-1]
        later = next((i for i, (name, _) in enumerate(level.steps) if name == text and i >= level.at), None)
        if later is not None and later != level.at:
            _leave(level)
            level.at, level.inner, level.since, level.renders = later, 0.0, time.monotonic(), 0
        _state["now"] = text
        plain = not quiet and not _screen() and text.endswith(".")  # a piece of a game has no period, and its own first step comes next
        line = f"{facts()['percent']:3}%  {_line()}"
    if plain:
        print(line, file=sys.stderr, flush=True)


def inside(part: float) -> None:
    """How much of the step is done, from 0 to 1."""
    with _lock:
        if _levels:
            _levels[-1].inner = max(_levels[-1].inner, min(0.99, part))


@contextlib.contextmanager
def rendering(path: Path, size: int) -> Iterator[None]:
    """Watch a file that the audio engine writes. A step can have several renders, and earlier runs know how many."""
    with _lock:
        level = _levels[-1] if _levels else None
        if level:
            usually = max(_learned().get(level.steps[level.at][0], {}).get("renders", {BALANCE: 7, OPEN: 2}.get(level.steps[level.at][0], 1)), level.renders + 1)
            _state["file"] = (path, size, level.renders, usually)
    try:
        yield
    finally:
        with _lock:
            if level:
                _state.pop("file", None)
                level.renders += 1
                inside(level.renders / usually)


def _look() -> None:
    if watched := _state.get("file"):
        path, size, before, usually = watched
        with contextlib.suppress(OSError):
            inside((before + min(1, path.stat().st_size / max(1, size))) / usually)


def facts() -> dict[str, Any]:
    """What is being made, how far it is, and about how long it still takes. Empty when nothing is running."""
    with _lock:
        if not _levels:
            return {}
        _look()
        done = 0.0
        for n, level in enumerate(reversed(_levels)):
            done = level.fraction(done if n else level.inner)
        _state["shown"] = done = max(_state["shown"], min(done, 0.99))  # a longer list of renders than usual must not go backwards
        spent = time.monotonic() - _state["began"]
        whole = sum(s for _, s in _levels[0].steps)
        trust = min(1.0, done * 4)  # at first the usual time counts, later how fast it goes today
        left = (1 - done) * whole * (1 - trust) + (spent * (1 - done) / done * trust if done else 0)
        outer = _levels[0]
        return {"making": _state["title"], "percent": int(done * 100), "now": _state["now"], "step": outer.at + 1, "steps": len(outer.steps),
                **({"piece": outer.steps[outer.at][0]} if _state["pieces"] else {}),
                "seconds_so_far": round(spent), "seconds_left": round(left)}


def clock(seconds: float) -> str:
    seconds = round(seconds)
    return f"{seconds // 3600}:{seconds // 60 % 60:02}:{seconds % 60:02}" if seconds >= 3600 else f"{seconds // 60}:{seconds % 60:02}"


def left(seconds: float) -> str:
    if seconds < 45:
        return "less than a minute left"
    minutes = max(1, round(seconds / 60))
    return f"about {minutes} minute{'s' if minutes > 1 else ''} left" if minutes < 90 else f"about {minutes / 60:.1f} hours left"


def bar(found: dict[str, Any], wide: int = 24) -> str:
    full = round(wide * found["percent"] / 100)
    return f"[{'#' * full}{'-' * (wide - full)}] {found['percent']:3}%  {_piece(found)}{found['now']} {clock(found['seconds_so_far'])} so far, {left(found['seconds_left'])}"


def _piece(found: dict[str, Any]) -> str:
    """'forest battle, 3 of 12: ' for a game, and nothing for a single song."""
    return f"{found['piece']}, {found['step']} of {found['steps']}: " if found.get("piece", ".")[-1:] != "." and found["piece"] != found["now"] else ""


def _line() -> str:
    found = facts()
    return f"{_piece(found)}{found['now']} {left(found['seconds_left']).capitalize()}."


def _screen() -> bool:
    return bool(sys.stderr and sys.stderr.isatty())


def _wipe() -> None:
    if not quiet and _screen() and _state.get("width"):
        print("\r" + " " * _state["width"] + "\r", end="", file=sys.stderr, flush=True)


def _tick() -> None:
    """Draw the bar in place, and leave a note for 'daw progress' in another window."""
    mine, noted = threading.current_thread(), 0.0
    while True:
        with _lock:
            if _ticker is not mine or not (found := facts()):
                return
            if not quiet and _screen():
                text = bar(found)[:max(20, shutil.get_terminal_size().columns - 1)]
                print("\r" + text.ljust(_state["width"]), end="", file=sys.stderr, flush=True)
                _state["width"] = len(text)
            if time.monotonic() - noted > 2:
                noted = time.monotonic()
                with contextlib.suppress(OSError):
                    _file().parent.mkdir(parents=True, exist_ok=True)
                    save_own_json(_file(), found)
        time.sleep(EVERY)


def running() -> list[dict[str, Any]]:
    """Everything that CLI DAW is making on this computer right now, in this window or another."""
    found = []
    for path in sorted((app_home() / "progress").glob("*.json")):
        with contextlib.suppress(OSError, ValueError, TypeError):
            if time.time() - path.stat().st_mtime > ALIVE:
                path.unlink()
            elif isinstance(facts_ := json.loads(path.read_text(encoding="utf-8")), dict) and {"making", "percent", "now", "seconds_so_far", "seconds_left"} <= set(facts_):
                found.append(facts_)
    return found

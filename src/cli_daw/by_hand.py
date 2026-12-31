"""Sounds that no AI program may use: a person at the window can work with them, and nothing else can.

Some makers sell sounds under that condition. They belong on the shelf "No AI" of My Samples. Only the window of CLI DAW may turn this way
of working on, and only for a request of the person who sits at it. Everything else, so every command and everything that an AI app can ask
for, does not look into that shelf, does not know its names, and does not list what was made with it:

  - The recordings and their list are kept apart, in the folder "by-hand" of the program's own files.
  - What is made with them goes into "Made by Hand" in the user's folder, not into "Effects".

What this cannot do: an AI app that may read any file on the computer can open those folders by itself. The guide of the shelf says so.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .errors import DawError
from .files import app_home

SHELF, MADE = "No AI", "Made by Hand"
_person = _on = False


def begin() -> None:
    """This process is the window, so there is a person in front of it. Only window.py says so."""
    global _person
    _person = True


@contextmanager
def working() -> Iterator[None]:
    """One request that may use the shelf. The window does one thing at a time, so nothing else runs meanwhile."""
    global _on
    if not _person:
        raise DawError("not_by_hand", "This is only for a person at the window of CLI DAW.", "Open 'CLI DAW' in the Start menu.")
    before, _on = _on, True
    try:
        yield
    finally:
        _on = before


def person() -> bool:
    """Whether this process is the window, so that no AI app asked for what it does."""
    return _person


def on() -> bool:
    return _on


def home() -> Path:
    """Where the program keeps what belongs to this kind of work."""
    return app_home() / "by-hand" if _on else app_home()

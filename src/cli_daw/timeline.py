"""Converts between bars, ticks and samples. Matches the engine's integer arithmetic."""

from __future__ import annotations

from bisect import bisect_right
from typing import Any

from .errors import DawError


def bar_ticks(ppq: int, meter: dict[str, Any]) -> int:
    ticks, rest = divmod(ppq * 4 * meter["numerator"], meter["denominator"])
    if rest:
        raise DawError("project_invalid", "A time signature does not fit the project's tick resolution.")
    return ticks


class Timeline:
    def __init__(self, song: dict[str, Any]):
        self.ppq, self.rate = song["timebase"]["ppq"], song["sample_rate"]
        self.tempo = [{"tick": t["tick"], "micros_per_quarter": round(60_000_000 / t["bpm"])}
                      for t in song["tempo_map"]]
        self.meter = song["meter_map"]
        self._elapsed = [0]
        for a, b in zip(self.tempo, self.tempo[1:]):
            self._elapsed.append(self._elapsed[-1] + (b["tick"] - a["tick"]) * a["micros_per_quarter"])
        self._bars = [1]  # bar number at each time signature
        for a, b in zip(self.meter, self.meter[1:]):
            self._bars.append(self._bars[-1] + (b["tick"] - a["tick"]) // bar_ticks(self.ppq, a))

    def sample(self, tick: int) -> int:
        i = bisect_right([t["tick"] for t in self.tempo], tick) - 1
        elapsed = self._elapsed[i] + (tick - self.tempo[i]["tick"]) * self.tempo[i]["micros_per_quarter"]
        divisor = self.ppq * 1_000_000
        return (elapsed * self.rate + divisor // 2) // divisor

    def tick(self, bar: float) -> int:
        """Tick of a bar, counted from 1. Bar 2.5 is halfway through the second bar."""
        if bar < 1:
            raise DawError("invalid_bars", "Bars count from 1.")
        i = bisect_right(self._bars, bar) - 1
        return self.meter[i]["tick"] + round((bar - self._bars[i]) * bar_ticks(self.ppq, self.meter[i]))

    def bar(self, tick: int) -> float:
        i = bisect_right([m["tick"] for m in self.meter], tick) - 1
        return self._bars[i] + (tick - self.meter[i]["tick"]) / bar_ticks(self.ppq, self.meter[i])

    def span(self, bars: str) -> tuple[int, int]:
        """'9:16' covers bars 9 to 16, including all of bar 16."""
        first, _, last = bars.partition(":")
        try:
            a, b = int(first), int(last or first)
        except ValueError:
            a, b = 0, 0
        if not 1 <= a <= b:
            raise DawError("invalid_bars", f"'{bars}' is not a range of bars.", "Write it like 9:16.")
        return self.tick(a), self.tick(b + 1)

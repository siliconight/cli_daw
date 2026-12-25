"""Reads Standard MIDI Files into the engine's note and controller lists."""

from __future__ import annotations

import io
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

import mido

from .errors import DawError

MAX_BYTES = 16 * 1024 * 1024
MAX_EVENTS = 500_000
AFTERTOUCH, PITCH_BEND = 128, 129  # VST3's numbers for these controllers


def _check_chunks(data: bytes) -> None:
    """Compare the declared chunk sizes with the real file before parsing it."""
    bad = DawError("invalid_midi", "This is not a valid MIDI file, or it is damaged.",
                   "Export it again from the program that made it.")
    if len(data) < 14 or data[:4] != b"MThd":
        raise bad
    position, tracks = 0, 0
    declared = int.from_bytes(data[10:12], "big")
    while position < len(data):
        if position + 8 > len(data):
            raise bad
        size = int.from_bytes(data[position + 4:position + 8], "big")
        tracks += data[position:position + 4] == b"MTrk"
        position += 8 + size
        if position > len(data):
            raise bad
    if tracks != declared or tracks == 0:
        raise bad


def load(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as f:
            data = f.read(MAX_BYTES + 1)
    except OSError as e:
        raise DawError("midi_missing", f"{path} cannot be read.", "Check the file name.") from e
    if len(data) > MAX_BYTES:
        raise DawError("too_large", "The MIDI file is too large.", "The limit is 16 MB.")
    _check_chunks(data)
    try:
        song = mido.MidiFile(file=io.BytesIO(data))
    except Exception as e:  # mido raises many types for malformed data
        raise DawError("invalid_midi", "This is not a valid MIDI file, or it is damaged.",
                       "Export it again from the program that made it.") from e
    if song.type == 2 or not 0 < song.ticks_per_beat < 0x8000:
        raise DawError("unsupported_midi", "This kind of MIDI file is not supported.",
                       "Export it as type 0 or 1, timed in beats.")
    if sum(len(track) for track in song.tracks) > MAX_EVENTS:
        raise DawError("too_large", "The MIDI file has too many events.",
                       f"The limit is {MAX_EVENTS:,}.")

    notes: list[dict[str, int]] = []
    controllers: list[dict[str, Any]] = []
    tempos: dict[int, int] = {}
    meters: dict[int, tuple[int, int]] = {}
    ignored: set[str] = set()
    for track in song.tracks:
        tick = 0
        open_notes: dict[tuple[int, int], deque[tuple[int, int]]] = defaultdict(deque)

        def close(channel: int, pitch: int, end: int) -> None:
            start, velocity = open_notes[channel, pitch].popleft()
            notes.append({"tick": start, "duration": end - start, "channel": channel,
                          "pitch": pitch, "velocity": velocity})

        for message in track:
            tick += message.time
            kind = message.type
            if kind == "set_tempo":
                if message.tempo < 1:
                    raise DawError("invalid_midi", "The MIDI file contains a tempo of zero.")
                tempos[tick] = message.tempo
            elif kind == "time_signature" and message.numerator > 0:
                meters[tick] = (message.numerator, message.denominator)
            elif kind == "note_on" and message.velocity > 0:
                open_notes[message.channel, message.note].append((tick, message.velocity))
            elif kind in ("note_on", "note_off"):
                if open_notes[message.channel, message.note]:
                    close(message.channel, message.note, tick)
            elif kind == "control_change":
                controllers.append({"tick": tick, "channel": message.channel,
                                    "number": message.control, "value": message.value / 127})
            elif kind == "pitchwheel":
                controllers.append({"tick": tick, "channel": message.channel,
                                    "number": PITCH_BEND, "value": (message.pitch + 8192) / 16383})
            elif kind == "aftertouch":
                controllers.append({"tick": tick, "channel": message.channel,
                                    "number": AFTERTOUCH, "value": message.value / 127})
            elif kind == "polytouch":
                controllers.append({"tick": tick, "channel": message.channel, "pitch": message.note,
                                    "number": AFTERTOUCH, "value": message.value / 127})
            elif kind in ("program_change", "sysex"):
                ignored.add(kind)
        for (channel, pitch), pending in open_notes.items():
            while pending:
                close(channel, pitch, tick)

    notes.sort(key=lambda n: (n["tick"], n["channel"], n["pitch"]))
    controllers.sort(key=lambda c: c["tick"])
    tempos.setdefault(0, 500_000)
    meters.setdefault(0, (4, 4))
    return {
        "ppq": song.ticks_per_beat,
        "tempo": [{"tick": t, "micros_per_quarter": us} for t, us in sorted(tempos.items())],
        "meter": [{"tick": t, "numerator": n, "denominator": d} for t, (n, d) in sorted(meters.items())],
        "notes": notes,
        "controllers": controllers,
        "ignored": sorted(ignored),
    }

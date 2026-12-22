"""Reads WAV files into stereo float audio."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .errors import DawError

MAX_BYTES = 2 * 1024**3


@dataclass
class Audio:
    samples: np.ndarray  # frames x 2, float32
    rate: int
    channels: int


def decode(data: bytes) -> Audio:
    """Mono files play equally on both sides. Anything unusual is refused, never guessed."""
    bad = DawError("invalid_audio_file", "This is not a WAV file that can be used, or it is damaged.",
                   "Export it as a 16-bit, 24-bit or 32-bit float WAV.")
    if len(data) > MAX_BYTES or len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise bad
    at, form, body = 12, b"", None
    while at + 8 <= len(data) and body is None:
        size = int.from_bytes(data[at + 4:at + 8], "little")
        if at + 8 + size > len(data):
            raise bad
        if data[at:at + 4] == b"fmt ":
            form = data[at + 8:at + 8 + size]
        elif data[at:at + 4] == b"data":
            body = memoryview(data)[at + 8:at + 8 + size]
        at += 8 + size + (size & 1)
    if len(form) < 16 or body is None:
        raise bad
    kind, channels = int.from_bytes(form[:2], "little"), int.from_bytes(form[2:4], "little")
    rate, bits = int.from_bytes(form[4:8], "little"), int.from_bytes(form[14:16], "little")
    if kind == 0xFFFE and len(form) >= 26:
        kind = int.from_bytes(form[24:26], "little")
    if channels not in (1, 2) or (kind, bits) not in ((1, 16), (1, 24), (3, 32)) or rate == 0:
        raise bad
    if not len(body) or len(body) % (channels * bits // 8):
        raise bad
    if bits == 32:
        samples = np.frombuffer(body, "<f4").astype(np.float32)
        if not np.isfinite(samples).all():
            raise bad
    elif bits == 16:
        samples = np.frombuffer(body, "<i2").astype(np.float32) / 2**15
    else:
        wide = np.zeros((len(body) // 3, 4), np.uint8)
        wide[:, 1:] = np.frombuffer(body, np.uint8).reshape(-1, 3)
        samples = (wide.view("<i4")[:, 0] / 2**31).astype(np.float32)
    samples = samples.reshape(-1, channels)
    return Audio(np.repeat(samples, 2, axis=1) if channels == 1 else samples, rate, channels)

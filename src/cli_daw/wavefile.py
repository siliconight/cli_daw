"""Reads WAV files into stereo float audio, and writes 24-bit ones."""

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


def _repeats(frames: int, rate: int) -> bytes:
    """The 'smpl' chunk: middle C, and one loop that runs forward from the first frame to the last."""
    words = (0, 0, round(1e9 / rate), 60, 0, 0, 0, 1, 0, 0, 0, 0, frames - 1, 0, 0)
    return b"smpl" + (4 * len(words)).to_bytes(4, "little") + b"".join(w.to_bytes(4, "little") for w in words)


def loops(data: bytes) -> bool:
    """Whether a WAV file says that it repeats."""
    at = 12
    while at + 8 <= len(data):
        size = int.from_bytes(data[at + 4:at + 8], "little")
        if data[at:at + 4] == b"smpl":
            return int.from_bytes(data[at + 36:at + 40], "little") > 0
        at += 8 + size + (size & 1)
    return False


def say_loop(data: bytes) -> bytes:
    """The same file, which now says that it repeats as a whole. Not one sample changes."""
    if loops(data):
        return data
    audio = decode(data)
    whole = data + b"\0" * (len(data) % 2) + _repeats(len(audio.samples), audio.rate)
    return whole[:4] + (len(whole) - 8).to_bytes(4, "little") + whole[8:]


def encode(samples: np.ndarray, rate: int, channels: int = 2, loop: bool = False) -> bytes:
    """A 24-bit WAV file. One channel is the average of both sides. A loop says in the file that it repeats as a whole."""
    wave = samples.mean(1, keepdims=True) if channels == 1 else samples
    whole = np.clip(np.rint(wave * 2**23), -(2**23), 2**23 - 1).astype("<i4")
    body = whole.reshape(-1, 1).view(np.uint8).reshape(-1, 4)[:, :3].tobytes()
    frame = 3 * channels
    form = b"".join(n.to_bytes(size, "little") for n, size in
                    ((1, 2), (channels, 2), (rate, 4), (rate * frame, 4), (frame, 2), (24, 2)))
    pad = b"\0" * (len(body) % 2) + (_repeats(len(whole), rate) if loop else b"")
    size = 4 + 8 + len(form) + 8 + len(body) + len(pad)
    return b"RIFF" + size.to_bytes(4, "little") + b"WAVEfmt " + len(form).to_bytes(4, "little") + form + b"data" + len(body).to_bytes(4, "little") + body + pad

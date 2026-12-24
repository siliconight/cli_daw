"""Reads FLAC files, so that free recordings need no other program first.

Follows RFC 9639. The fingerprint that every FLAC file holds of its own sound is checked, so a mistake here or a
damaged file cannot pass unnoticed.
"""

from __future__ import annotations

import hashlib
from operator import mul

import numpy as np

from ..errors import DawError
from ..wavefile import Audio

MAX_SAMPLES = 60_000_000  # counted over all channels: about ten minutes of stereo at 48 kHz
FIXED = ((), (1,), (2, -1), (3, -3, 1), (4, -6, 4, -1))
SIZES = {8: 256, 9: 512, 10: 1024, 11: 2048, 12: 4096, 13: 8192, 14: 16384, 15: 32768, 1: 192, 2: 576, 3: 1152, 4: 2304, 5: 4608}
DEPTHS = {1: 8, 2: 12, 4: 16, 5: 20, 6: 24, 7: 32}


def _bad(why: str = "") -> DawError:
    return DawError("invalid_audio_file", f"This FLAC file cannot be used, or it is damaged.{' ' + why if why else ''}", "Convert it to WAV.")


class _Bits:
    """Bits of one stretch of the file, as text. Finding the next 1 in text is far faster than looking bit by bit."""

    def __init__(self, data: bytes):
        self.text, self.at = bin(int.from_bytes(b"\1" + data, "big"))[3:], 0

    def take(self, count: int) -> int:
        if not count:
            return 0
        piece = self.text[self.at:self.at + count]
        if len(piece) < count:
            raise IndexError
        self.at += count
        return int(piece, 2)

    def signed(self, count: int) -> int:
        value = self.take(count)
        return value - (1 << count) if count and value >> (count - 1) else value

    def zeros(self) -> int:
        end = self.text.index("1", self.at)
        count, self.at = end - self.at, end + 1
        return count


def _residual(bits: _Bits, size: int, order: int) -> list[int]:
    method = bits.take(2)
    if method > 1:
        raise ValueError
    width, parts = 4 + method, 1 << bits.take(4)
    if size % parts or size // parts < order:
        raise ValueError
    result: list[int] = []
    for part in range(parts):
        count, rice = size // parts - (order if part == 0 else 0), bits.take(width)
        if rice == (1 << width) - 1:
            raw = bits.take(5)
            result += [bits.signed(raw) for _ in range(count)]
            continue
        text, at = bits.text, bits.at
        for _ in range(count):
            end = text.index("1", at)
            at, end = end + 1 + rice, end - at
            value = end << rice | (int(text[at - rice:at], 2) if rice else 0)
            result.append(value >> 1 ^ -(value & 1))
        bits.at = at
    return result


def _subframe(bits: _Bits, size: int, depth: int) -> list[int]:
    if bits.take(1):
        raise ValueError
    kind, wasted = bits.take(6), 0
    if bits.take(1):
        wasted = bits.zeros() + 1
        depth -= wasted
    if kind == 0:
        result = [bits.signed(depth)] * size
    elif kind == 1:
        result = [bits.signed(depth) for _ in range(size)]
    elif 8 <= kind <= 12 or kind >= 32:
        order = kind - 8 if kind <= 12 else kind - 31
        result, shift = [bits.signed(depth) for _ in range(order)], 0
        weights = FIXED[order] if kind <= 12 else ()
        if kind >= 32:
            precision, shift = bits.take(4) + 1, bits.signed(5)
            if precision == 16 or shift < 0:
                raise ValueError
            weights = tuple(bits.signed(precision) for _ in range(order))
        backward = weights[::-1]
        for rest in _residual(bits, size, order):
            result.append(rest + (sum(map(mul, backward, result[-order:])) >> shift) if order else rest)
    else:
        raise ValueError
    return [v << wasted for v in result] if wasted else result


def _frame(data: bytes, at: int, reach: int, depth: int, channels: int) -> tuple[np.ndarray, int]:
    bits = _Bits(data[at:at + reach])
    if bits.take(15) != 0x7FFC:
        raise ValueError
    bits.take(1)
    size_code, rate_code, layout, depth_code, _ = bits.take(4), bits.take(4), bits.take(4), bits.take(3), bits.take(1)
    first = bits.take(8)  # the number of the frame, written like a UTF-8 character
    while first & 0x80 and first & 0x40:
        bits.take(8)
        first = first << 1 & 0xFF
    size = bits.take(8) + 1 if size_code == 6 else bits.take(16) + 1 if size_code == 7 else SIZES[size_code]
    bits.take({12: 8, 13: 16, 14: 16}.get(rate_code, 0))
    bits.take(8)
    if (layout + 1 if layout < 8 else 2) != channels or DEPTHS.get(depth_code, depth) != depth or layout > 10:
        raise ValueError
    side = {8: 1, 9: 0, 10: 1}.get(layout)
    rows = np.array([_subframe(bits, size, depth + (c == side)) for c in range(channels)], np.int64)
    if layout == 8:
        rows[1] = rows[0] - rows[1]
    elif layout == 9:
        rows[0] += rows[1]
    elif layout == 10:
        middle = rows[0] << 1 | rows[1] & 1
        rows = np.stack([middle + rows[1] >> 1, middle - rows[1] >> 1])
    return rows.T, at + (bits.at + 7) // 8 + 2


def decode(data: bytes) -> Audio:
    try:
        if data[:4] != b"fLaC":
            raise ValueError
        at, last, info = 4, False, b""
        while not last:
            last, kind, length = bool(data[at] & 0x80), data[at] & 0x7F, int.from_bytes(data[at + 1:at + 4], "big")
            if kind == 0:
                info = data[at + 4:at + 4 + length]
            at += 4 + length
        packed = int.from_bytes(info[10:18], "big")
        rate, channels, depth, total = packed >> 44, (packed >> 41 & 7) + 1, (packed >> 36 & 31) + 1, packed & (1 << 36) - 1
        largest = int.from_bytes(info[7:10], "big")
    except (ValueError, IndexError):
        raise _bad() from None
    if channels > 2 or not rate or depth not in (8, 12, 16, 20, 24):
        raise _bad("Only mono and stereo are read.")
    if total * channels > MAX_SAMPLES:
        raise _bad("It is too long.")
    parts, count = [], 0
    try:
        while at < len(data) and (not total or count < total):
            part, at = _frame(data, at, largest or 1 << 18, depth, channels)
            parts.append(part)
            count += len(part)
            if count * channels > MAX_SAMPLES:
                raise ValueError
        whole = np.concatenate(parts)
    except (ValueError, IndexError, KeyError, OverflowError):
        raise _bad() from None
    if total and len(whole) != total:
        raise _bad("Its end is missing.")
    width = (depth + 7) // 8
    if any(info[18:34]):
        raw = whole.astype("<i4").reshape(-1, 1).view(np.uint8).reshape(-1, 4)[:, :width].tobytes()
        if hashlib.md5(raw, usedforsecurity=False).digest() != info[18:34]:
            raise _bad("Its sound does not match its fingerprint.")
    samples = (whole / 2 ** (depth - 1)).astype(np.float32)
    return Audio(np.repeat(samples, 2, axis=1) if channels == 1 else samples, rate, channels)

"""FLAC files are read exactly, and damaged ones are refused."""

import hashlib

import numpy as np
import pytest

from cli_daw.errors import DawError
from cli_daw.fx import flac


class Writer:
    def __init__(self):
        self.text = []

    def put(self, value, count):
        self.text.append(format(value & (1 << count) - 1, f"0{count}b") if count else "")

    def bytes(self):
        text = "".join(self.text)
        text += "0" * (-len(text) % 8)
        return int(text, 2).to_bytes(len(text) // 8, "big")


def rice(w, values, k, parts=0):
    w.put(0, 2), w.put(parts, 4)
    size = (len(values) + 2) // (1 << parts)
    at = 0
    for p in range(1 << parts):
        count = size - 2 if p == 0 else size
        w.put(k, 4)
        for v in values[at:at + count]:
            z = v << 1 if v >= 0 else (-v << 1) - 1
            w.text.append("0" * (z >> k) + "1")
            w.put(z & (1 << k) - 1, k)
        at += count


def subframe(w, row, depth, how):
    row = [int(v) for v in row]
    if how == "constant":
        w.put(0, 8), w.put(row[0], depth)
    elif how == "verbatim":
        w.put(1 << 1, 8)
        for v in row:
            w.put(v, depth)
    else:
        w.put((10 if how == "fixed" else 33) << 1, 8)  # both predict from the last two values
        for v in row[:2]:
            w.put(v, depth)
        if how == "lpc":
            w.put(11, 4), w.put(6, 5), w.put(120, 12), w.put(-58, 12)
        guess = (lambda a, b: 2 * b - a) if how == "fixed" else (lambda a, b: (120 * b - 58 * a) >> 6)
        rice(w, [row[i] - guess(row[i - 2], row[i - 1]) for i in range(2, len(row))], 6, 2)


def encode(whole, depth=16, rate=44100, how="fixed", layout=None, block=1024):
    channels = whole.shape[1]
    raw = whole.astype("<i4").reshape(-1, 1).view(np.uint8).reshape(-1, 4)[:, :depth // 8].tobytes()
    body = b""
    for n, at in enumerate(range(0, len(whole), block)):
        part, w = whole[at:at + block], Writer()
        w.put(0x7FFC << 1, 16), w.put(7, 4), w.put(0, 4), w.put(channels - 1 if layout is None else layout, 4), w.put(0, 4), w.put(n, 8)
        w.put(len(part) - 1, 16), w.put(0, 8)
        rows, depths = [part[:, c] for c in range(channels)], [depth] * channels
        if layout == 8:
            rows, depths = [part[:, 0], part[:, 0] - part[:, 1]], [depth, depth + 1]
        elif layout == 9:
            rows, depths = [part[:, 0] - part[:, 1], part[:, 1]], [depth + 1, depth]
        elif layout == 10:
            rows, depths = [part.sum(1) >> 1, part[:, 0] - part[:, 1]], [depth, depth + 1]
        for row, d in zip(rows, depths):
            subframe(w, row, d, how)
        body += w.bytes() + b"\0\0"
    packed = rate << 44 | (channels - 1) << 41 | (depth - 1) << 36 | len(whole)
    info = block.to_bytes(2, "big") * 2 + bytes(6) + packed.to_bytes(8, "big") + hashlib.md5(raw).digest()
    return b"fLaC" + bytes([0x80]) + len(info).to_bytes(3, "big") + info + body


def wave(channels=2, frames=4096, depth=16):
    t = np.arange(frames)
    rng = np.random.default_rng(1)
    rows = [np.sin(t / (9 + 4 * c)) * 0.2 * 2 ** (depth - 1) + rng.normal(0, 20, frames) for c in range(channels)]
    return np.rint(np.stack(rows, 1)).astype(np.int64)


@pytest.mark.parametrize("how", ["verbatim", "fixed", "lpc"])
@pytest.mark.parametrize("depth", [16, 24])
@pytest.mark.parametrize("channels,layout", [(1, None), (2, None), (2, 8), (2, 9), (2, 10)])
def test_every_way_of_packing_is_read_exactly(how, depth, channels, layout):
    if depth == 24 and how != "verbatim":
        whole = wave(channels, 1024, 16)  # quiet, so that the test's fixed packing stays short
    else:
        whole = wave(channels, 1024 if how == "verbatim" else 4096, depth)
    got = flac.decode(encode(whole, depth, how=how, layout=layout))
    assert got.rate == 44100 and got.channels == channels
    assert np.array_equal(np.rint(got.samples.astype(float) * 2 ** (depth - 1))[:, :channels].astype(int), whole)


def test_silence_is_packed_as_one_number():
    assert not flac.decode(encode(np.zeros((2048, 1), np.int64), how="constant")).samples.any()


def test_damage_is_noticed():
    data = encode(wave())
    broken = bytearray(data)
    broken[len(data) // 2] ^= 0x10
    for bad in (bytes(broken), data[:len(data) // 2], b"fLaC", b"fLaC" + bytes(60), b"RIFF" + data[4:]):
        with pytest.raises(DawError):
            flac.decode(bad)

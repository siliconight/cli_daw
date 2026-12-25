"""Other file types for finished audio. The WAV file always stays, and the others are made from it.

MP3 and FLAC come from encoders that are part of Windows. OGG comes from Pressor, which is built in, where someone has installed FFmpeg.
"""

from __future__ import annotations

import ctypes
import json
import shutil
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import numpy as np

from . import delivery
from .errors import BLOCKED, DawError
from .files import app_home, save_own_json, sha256
from .wavefile import decode

KINDS = {"wav": "full quality, 24-bit. Always made, and right for Godot, Unity and Unreal",
         "wav16": "a 16-bit WAV, for CDs and older programs",
         "flac": "the same sound as the WAV in a smaller file, for keeping and for music shops",
         "mp3": "small, plays everywhere: for sending a song to someone",
         "ogg": "small, for games: loops without a gap. Needs FFmpeg",
         "stems": "each group of instruments as its own WAV, for mixing it yourself. Songs only",
         "midi": "the notes, for opening the song in another music program. Songs only"}
SONGS_ONLY = ("stems", "midi")
NAMES = {"wav16": "WAV 16-bit", "flac": "FLAC", "mp3": "MP3", "ogg": "OGG"}
MP3_RATE = 320_000  # bits per second, the best that MP3 has
_TYPES = {"mp3": 0x55, "flac": 0xF1AC}


def read(words: str | list[str] | None) -> list[str]:
    """'mp3, flac' as a list. Without words, the user's own usual choice."""
    given = words if isinstance(words, list) else str(words or "").replace("+", ",").replace(" ", ",").split(",")
    found = list(dict.fromkeys(w.strip().lower().lstrip(".") for w in given if w.strip()))
    if not found:
        return usual()
    if unknown := [w for w in found if w not in KINDS]:
        raise DawError("invalid_input", f"'{unknown[0][:30]}' is not a file type that can be exported.", f"Choose from: {', '.join(KINDS)}. Several can be joined, as in mp3,midi.")
    return ["wav", *(k for k in found if k != "wav")]


def usual() -> list[str]:
    try:
        found = json.loads((app_home() / "exports-usual.json").read_text(encoding="utf-8"))
        return [k for k in found if k in KINDS] or ["wav", "stems"]
    except (OSError, ValueError, TypeError):
        return ["wav", "stems"]


def remember(kinds: list[str]) -> None:
    save_own_json(app_home() / "exports-usual.json", kinds)


def check(kinds: list[str]) -> None:
    """Say what is missing before a song is made, not minutes later."""
    if "ogg" in kinds and not delivery.available():
        raise DawError("ffmpeg_missing", "OGG files need FFmpeg, a free program that was not found here.", "Install it from https://ffmpeg.org and start CLI DAW again, or choose mp3 or flac, which work on every Windows 10 and 11.", BLOCKED)


def convert(wavs: list[Path], loops: list[bool], kinds: list[str]) -> tuple[list[Path], list[str]]:
    """Write the wished types of finished WAV files: beside one song, and in a folder for each type when there are several. Gives the new files, and what was left out and why."""
    made, notes = [], []
    for kind in kinds:
        place = wavs[0].parent / (NAMES[kind] if len(wavs) > 1 else "")
        place.mkdir(exist_ok=True)
        if kind == "ogg":
            check([kind])
            facts = [{"file": w.name, "sha256": sha256(w), "loop": loop} for w, loop in zip(wavs, loops)]
            done = delivery.optimize(wavs[0].parent, facts, "music" if len(wavs) == 1 else "sfx")
            for f in done["files"]:
                made.append(Path(shutil.move(Path(done["folder"]) / f["file"], _free(place / f["file"]))))
            shutil.rmtree(done["folder"])
            notes += [f"{f['file']} has no OGG copy: {f['reason']}." for f in done["failed"]]
        elif kind in ("wav16", "flac", "mp3"):
            for wav, loop in zip(wavs, loops):
                if kind == "mp3" and loop:
                    notes.append(f"{wav.name} repeats. An MP3 adds a short silence, which is heard at every repeat: use the WAV in a game.")
                audio = decode(wav.read_bytes())
                target = _free(place / (f"{wav.stem} 16-bit.wav" if kind == "wav16" else f"{wav.stem}.{kind}"))
                sixteen(target, audio.samples[:, :audio.channels], audio.rate) if kind == "wav16" else encode(target, audio.samples[:, :audio.channels], audio.rate, kind)
                made.append(target)
    return made, notes


def _free(path: Path) -> Path:
    if path.exists():
        raise DawError("output_exists", f"{path.name} is already there.", "It was made earlier from the same song. Delete it first if you want a new one.")
    return path


def sixteen(target: Path, samples: np.ndarray, rate: int) -> None:
    """16 bits with dither: noise far below hearing, so that quiet endings fade out instead of crackling."""
    noise = np.random.default_rng(1).random((2, *samples.shape))
    whole = np.clip(np.rint(samples.astype(np.float64) * 32767 + noise[0] - noise[1]), -32768, 32767).astype("<i2").tobytes()
    channels = samples.shape[1]
    form = b"".join(n.to_bytes(size, "little") for n, size in ((1, 2), (channels, 2), (rate, 4), (rate * 2 * channels, 4), (2 * channels, 2), (16, 2)))
    target.write_bytes(b"RIFF" + (36 + len(whole)).to_bytes(4, "little") + b"WAVEfmt " + (16).to_bytes(4, "little") + form + b"data" + len(whole).to_bytes(4, "little") + whole)


# Media Foundation, the part of Windows that reads and writes media files. Only what one stereo or mono stream needs.

class _Guid(ctypes.Structure):
    _fields_ = [("data", ctypes.c_byte * 16)]


def _guid(text: str) -> _Guid:
    return _Guid.from_buffer_copy(uuid.UUID(text).bytes_le)


_MAJOR, _SUB = _guid("48eba18e-f8c9-4687-bf11-0a74c9f96a8f"), _guid("f7e34c9a-42e8-4714-b74b-cb29d72c35e5")
_AUDIO = _guid("73647561-0000-0010-8000-00aa00389b71")
_CHANNELS, _RATE = _guid("37e48bf5-645e-4c5b-89de-ada9e29b696a"), _guid("5faeeae7-0290-4c31-9e8a-c534f68d9dba")
_BYTES, _BLOCK = _guid("1aab75c8-cfef-451c-ab95-ac034b8e1731"), _guid("322de230-9eeb-43bd-ab7a-ff412251541d")
_BITS = _guid("f2deb57f-40fa-4764-aa33-ed4f2d1ff669")
_SET_NUMBER, _SET_GUID = 21, 24  # places in the tables of IMFAttributes, IMFSinkWriter, IMFSample and IMFMediaBuffer
_ADD_STREAM, _SET_INPUT, _BEGIN, _WRITE, _FINALIZE = 3, 4, 5, 6, 11
_SET_TIME, _SET_LENGTH, _ADD_BUFFER = 36, 38, 42
_LOCK, _UNLOCK, _SET_SIZE = 3, 4, 6


def _do(thing: ctypes.c_void_p, place: int, *values: Any) -> None:
    table = ctypes.cast(thing, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    kinds = [ctypes.c_void_p, *(ctypes.c_void_p if v is None else type(v) for v in values)]
    _ok(ctypes.WINFUNCTYPE(ctypes.c_long, *kinds)(table[place])(thing, *values))


def _ok(code: int) -> None:
    if code < 0:
        raise OSError(f"Media Foundation answered 0x{code & 0xFFFFFFFF:08X}")


@contextmanager
def _made(make: Any, *values: Any) -> Iterator[ctypes.c_void_p]:
    thing = ctypes.c_void_p()
    _ok(make(*values, ctypes.byref(thing)))
    try:
        yield thing
    finally:
        table = ctypes.cast(thing, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[2])(thing)


def _describe(kind: ctypes.c_void_p, tag: int, channels: int, rate: int, bits: int, speed: int) -> None:
    _do(kind, _SET_GUID, ctypes.pointer(_MAJOR), ctypes.pointer(_AUDIO))
    _do(kind, _SET_GUID, ctypes.pointer(_SUB), ctypes.pointer(_guid(f"{tag:08x}-0000-0010-8000-00aa00389b71")))
    numbers = [(_CHANNELS, channels), (_RATE, rate), (_BYTES, speed), *([] if tag == _TYPES["mp3"] else [(_BITS, bits), (_BLOCK, channels * bits // 8)])]
    for name, number in numbers:
        _do(kind, _SET_NUMBER, ctypes.pointer(name), ctypes.c_uint32(number))


def encode(target: Path, samples: np.ndarray, rate: int, kind: str) -> None:
    """Write an MP3 or FLAC file with the encoder of Windows. An unfinished file never gets the real name."""
    if kind == "mp3" and samples.shape[1] == 1:
        samples = np.repeat(samples, 2, axis=1)  # this encoder takes no single channel at a good rate
    channels, bits = samples.shape[1], 24 if kind == "flac" else 16
    whole = np.clip(np.rint(samples.astype(np.float64) * 2 ** (bits - 1)), -2 ** (bits - 1), 2 ** (bits - 1) - 1).astype("<i4")
    data = whole.astype("<i2").tobytes() if bits == 16 else whole.reshape(-1, 1).view(np.uint8).reshape(-1, 4)[:, :3].tobytes()
    block, staged = channels * bits // 8, target.with_name(f".{uuid.uuid4().hex[:8]}.{kind}")
    try:
        system, writing = ctypes.WinDLL("mfplat"), ctypes.WinDLL("mfreadwrite")
        com = ctypes.windll.ole32.CoInitializeEx(None, 0)
        _ok(system.MFStartup(0x20070, 1))
        try:
            create = writing.MFCreateSinkWriterFromURL
            create.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
            with _made(create, str(staged), None, None) as writer, _made(system.MFCreateMediaType) as wished, _made(system.MFCreateMediaType) as given:
                _describe(wished, _TYPES[kind], channels, rate, bits, MP3_RATE // 8 if kind == "mp3" else rate * block)
                _describe(given, 1, channels, rate, bits, rate * block)
                stream = ctypes.c_uint32()
                _do(writer, _ADD_STREAM, wished, ctypes.pointer(stream))
                _do(writer, _SET_INPUT, stream, given, None)
                _do(writer, _BEGIN)
                piece = rate * block
                for at in range(0, len(data), piece):
                    part = data[at:at + piece]
                    with _made(system.MFCreateMemoryBuffer, len(part)) as buffer, _made(system.MFCreateSample) as sample:
                        place = ctypes.c_void_p()
                        _do(buffer, _LOCK, ctypes.pointer(place), None, None)
                        ctypes.memmove(place, part, len(part))
                        _do(buffer, _UNLOCK)
                        _do(buffer, _SET_SIZE, ctypes.c_uint32(len(part)))
                        _do(sample, _ADD_BUFFER, buffer)
                        _do(sample, _SET_TIME, ctypes.c_int64(at // block * 10**7 // rate))
                        _do(sample, _SET_LENGTH, ctypes.c_int64(len(part) // block * 10**7 // rate))
                        _do(writer, _WRITE, stream, sample)
                _do(writer, _FINALIZE)
        finally:
            system.MFShutdown()
            if com >= 0:
                ctypes.windll.ole32.CoUninitialize()
        staged.rename(target)
    except OSError as e:
        raise DawError("encoder_failed", f"Windows could not write the {kind.upper()} file.",
                       "The WAV file is finished and unchanged. Windows N editions need the free Media Feature Pack from Microsoft for this.") from e
    finally:
        staged.unlink(missing_ok=True)

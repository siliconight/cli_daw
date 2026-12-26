"""Nothing that a user's computer can download may be released before it was scanned."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import check_downloads  # noqa: E402


def test_every_download_was_scanned():
    files, record = check_downloads.wanted(), json.loads(check_downloads.RECORD.read_text(encoding="utf-8"))
    assert len(files) > 4000 and all(len(digest) == 64 and size > 0 for digest, size in files.values())
    assert record["found"] == "nothing" and record["scanned_with"] and record["files"] == len(files)
    assert record["list_sha256"] == check_downloads.summary(files), "run scripts/check_downloads.py, because the list of downloads has changed"


@pytest.mark.parametrize("name, data, why", [
    ("a.wav", b"RIFF\x04\0\0\0WAVE", None), ("a.wav", b"MZ" + bytes(20), "is no WAV file"), ("a.wav", b"RIFF\x04\0\0\0WAVEmore", "goes on after its end"),
    ("a.flac", b"fLaC", None), ("a.flac", b"PK", "is no FLAC file"), ("a.sfz", b"<region>", None), ("LICENSE", b"a\0b", "is no text"),
    ("a.txt", b"This program cannot be run in DOS mode", "holds a program")])
def test_a_file_must_be_what_its_name_says(name, data, why):
    assert check_downloads.odd(name, data) == why

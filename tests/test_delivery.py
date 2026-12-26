"""Smaller copies through Pressor. A small stand-in plays its part, because FFmpeg does not belong to this repository."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from cli_daw import delivery
from cli_daw.errors import DawError
from cli_daw.files import sha256
from cli_daw.wavefile import encode

RATE = 48000
STAND_IN = '''
import sys, pathlib
args = dict(zip(sys.argv[1::1], sys.argv[2::1]))
source, out = pathlib.Path(args["--input"]), pathlib.Path(args["--output"])
for f in source.rglob("*.wav"):
    if "missing" in f.name:
        continue
    target = out / "run" / "encoded" / f.parent.name / (f.stem + ".ogg")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(f.read_bytes()[:len(f.read_bytes()) // 9])
'''


def tone(seconds=0.5, level=0.3):
    return level * np.repeat(np.random.RandomState(1).normal(0, 0.3, round(seconds * RATE))[:, None], 2, 1)


@pytest.fixture
def pressor(tmp_path, monkeypatch):
    """An installed stand-in, vouched for by its own list, and files that decode to what they were made from."""
    home = tmp_path / "pressor"
    home.mkdir()
    (home / "pressor.py").write_text(STAND_IN)
    listed = f"{hashlib.sha256((home / 'pressor.py').read_bytes()).hexdigest()}  pressor.py\n"
    (home / delivery.LIST).write_text(listed, newline="\n")
    monkeypatch.setenv("CLI_DAW_PRESSOR", str(home))
    monkeypatch.setattr(delivery, "LIST_SHA256", sha256(home / delivery.LIST))
    monkeypatch.setattr(delivery, "_tool", lambda name: Path(name))
    changes = {}

    def decoded(path, *_):
        audio = tone()[:, :1]
        return changes.get(path.stem, lambda x: x)(audio), RATE, "vorbis"
    monkeypatch.setattr(delivery, "_decoded", decoded)
    return home, changes


def exported(folder, *names, loop=False):
    folder.mkdir()
    for name in names:
        (folder / f"{name}.wav").write_bytes(encode(tone(), RATE, 1))
    return [{"file": f"{n}.wav", "sha256": sha256(folder / f"{n}.wav"), "loop": loop} for n in names]


def test_copies_are_made_beside_the_originals_which_do_not_change(pressor, tmp_path):
    files = exported(tmp_path / "out", "a", "b")
    result = delivery.optimize(tmp_path / "out", files, "sfx", None, {"extra.txt": "x"})
    small = Path(result["folder"])
    assert result["status"] == "optimized" and {p.name for p in small.iterdir()} == {"a.ogg", "b.ogg", "extra.txt", "delivery.json"}
    assert [sha256(tmp_path / "out" / f["file"]) for f in files] == [f["sha256"] for f in files]
    saved = json.loads((small / "delivery.json").read_text(encoding="utf-8"))
    assert saved["files"][0]["bytes"] < saved["files"][0]["bytes_before"] and str(tmp_path) not in json.dumps(saved)


def test_a_size_that_cannot_be_met_is_said(pressor, tmp_path):
    result = delivery.optimize(tmp_path / "out", exported(tmp_path / "out", "a"), "music", 10)
    assert result["status"] == "target_unmet" and any("more than" in line for line in delivery.lines(result))


@pytest.mark.parametrize("name,change,loop", [("quiet", lambda x: x * 0.5, False), ("short", lambda x: x[:-400], False), ("loop", lambda x: x[:-1], True),
                                              ("dull", lambda x: np.cumsum(x, 0) * 0.05, False),
                                              ("click", lambda x: np.vstack([x[:-1], [[0.9]]]), True)])
def test_a_copy_that_differs_too_much_is_not_kept(pressor, tmp_path, name, change, loop):
    files = exported(tmp_path / "out", name, "good", loop=loop)
    pressor[1][name] = change
    result = delivery.optimize(tmp_path / "out", files, "sfx")
    assert result["status"] == "partly" and [f["file"] for f in result["failed"]] == [f"{name}.wav"] and not (Path(result["folder"]) / f"{name}.ogg").exists()


def test_the_pressor_that_comes_along_is_whole_and_starts_in_a_python_that_looks_nowhere(monkeypatch, tmp_path):
    """The Python of an installed copy ignores the folder of a script. Pressor could not start there."""
    monkeypatch.delenv("CLI_DAW_PRESSOR", raising=False)
    program = delivery._program(delivery._home())
    assert {"pressor.py", "encoder.py", "LICENSE", "pressor/pipeline/run_job.py"} <= set(program) and len(program) == 41
    for name, data in program.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(data)
    ran = subprocess.run([sys.executable, "-I", "-c", delivery.RUN, str(tmp_path), str(tmp_path / "pressor.py"), "--help"], capture_output=True, text=True, timeout=60)
    assert ran.returncode == 0 and "--strict-routing" in ran.stdout, ran.stderr


def test_nothing_is_left_behind_when_all_fails(pressor, tmp_path):
    with pytest.raises(DawError, match="No smaller file"):
        delivery.optimize(tmp_path / "out", exported(tmp_path / "out", "missing"), "sfx")
    assert [p.name for p in (tmp_path / "out").iterdir()] == ["missing.wav"]


def test_only_the_reviewed_program_runs(pressor, tmp_path, monkeypatch):
    files = exported(tmp_path / "out", "a")
    (pressor[0] / "pressor.py").write_text("print('changed')")
    with pytest.raises(DawError, match="was changed"):
        delivery.optimize(tmp_path / "out", files, "sfx")
    monkeypatch.setattr(delivery, "LIST_SHA256", "0" * 64)
    with pytest.raises(DawError, match="not the version"):
        delivery.optimize(tmp_path / "out", files, "sfx")
    monkeypatch.setenv("CLI_DAW_PRESSOR", str(tmp_path / "nowhere"))
    with pytest.raises(DawError, match="not there"):
        delivery.optimize(tmp_path / "out", files, "sfx")


@pytest.mark.parametrize("text,wanted", [("4MB", 4_000_000), ("500 kb", 500_000), ("1.5mb", 1_500_000), ("900", 900)])
def test_sizes(text, wanted):
    assert delivery.size(text) == wanted


@pytest.mark.parametrize("text", ["", "big", "0MB", "-4MB", "1.2.3MB"])
def test_sizes_that_mean_nothing(text):
    with pytest.raises(DawError):
        delivery.size(text)


def test_an_export_without_pressor_keeps_the_wav_files(daw, tmp_path, monkeypatch):
    monkeypatch.setenv("CLI_DAW_PRESSOR", str(tmp_path / "nowhere"))
    root = tmp_path / "game"
    daw("fx", "new", root, "click")
    code, out = daw("fx", "export", root, "--optimize")
    assert code != 0 and out["error"]["code"] == "pressor_missing"
    assert len(list((root / "renders").glob("*/click.wav"))) == 2


def test_a_silent_block_behind_a_short_sound_is_no_fault_but_a_loud_one_is():
    before = tone()[:9000, :1] if tone().ndim == 2 else tone()[:9000, None]
    silent, loud = (np.vstack([before, x]) for x in (np.zeros((928, 1)), before[:928]))
    assert delivery.compare(before, silent, False)["samples_lost"] == 0
    for wrong, loop in ((loud, False), (silent, True), (np.vstack([before, np.zeros((5000, 1))]), False)):
        with pytest.raises(ValueError, match="length"):
            delivery.compare(before, wrong, loop)

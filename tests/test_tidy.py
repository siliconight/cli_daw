"""Nothing is left lying around: neither in the repository, nor by deleting what is not ours."""

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import tidy  # noqa: E402


@pytest.mark.skipif(not (ROOT / ".git").exists(), reason="needs the repository")
def test_the_repository_holds_no_leftovers():
    try:
        files = tidy.tracked()
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("git is not here")
    assert tidy.leftovers(files=files) == []


def test_leftovers_are_named(tmp_path):
    for name, text in {"README.md": "see docs/a.md", "docs/a.md": "", "docs/b.md": "", "src/cli_daw/x.py": "", "src/cli_daw/y.py": "from . import x", "take2.wav": ""}.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    found = tidy.leftovers(tmp_path, ["README.md", "docs/a.md", "docs/b.md", "src/cli_daw/x.py", "src/cli_daw/y.py", "take2.wav"])
    assert [f.partition(":")[0] for f in found] == ["take2.wav", "docs/b.md", "src/cli_daw/y.py"]


def test_only_old_machine_made_scratch_is_stale(tmp_path):
    work, old = tmp_path / "tmp", time.time() - 3 * 86400
    names = ("tmpab12cd_x", "tmpzz99zz_y", "cli-daw-game-abcd1234", "my-song", "notes.md", "trial.log")
    for name in names:
        path = work / name
        if "." in name:
            work.mkdir(exist_ok=True)
            path.write_text("x", encoding="utf-8")
        else:
            path.mkdir(parents=True)
            (path / "a.txt").write_text("x", encoding="utf-8")
            os.utime(path / "a.txt", (old, old))
        os.utime(path, (old, old))
    (work / "tmpzz99zz_y" / "new.txt").write_text("somebody still works here", encoding="utf-8")
    assert [p.name for p in tidy.stale(tmp_path, 1)] == ["cli-daw-game-abcd1234", "tmpab12cd_x", "trial.log"]


def test_a_package_must_hold_what_the_repository_holds(tmp_path):
    pytest.importorskip("packaging")
    import package
    source, made = tmp_path / "src", tmp_path / "app"
    for folder in (source, made):
        (folder / "fx").mkdir(parents=True)
        for name in ("a.py", "fx/b.py"):
            (folder / name).write_text("same")
    (made / "bin").mkdir()
    (made / "bin" / "engine.exe").write_text("built, not kept in the repository")
    files = ["README.md", "src/cli_daw/a.py", "src/cli_daw/fx/b.py"]
    assert package.differs(made, source, files) == []
    (made / "a.py").write_text("changed")
    (made / "fx/b.py").unlink()
    (made / "notes.txt").write_text("mine")
    assert package.differs(made, source, files) == ["fx/b.py: missing", "notes.txt: not in the repository", "a.py: not the same"]

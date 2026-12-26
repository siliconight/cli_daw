"""A core rule of CLI DAW: nothing is trained on existing human art. See docs/principles.md."""

import ast
import subprocess
from pathlib import Path

import pytest

from cli_daw import originality, taste
from cli_daw.errors import DawError

ROOT = Path(__file__).parents[1]
CODE = sorted((ROOT / "src").rglob("*.py")) + sorted((ROOT / "scripts").rglob("*.py"))
LEARNING = {"torch", "tensorflow", "keras", "sklearn", "jax", "flax", "onnx", "onnxruntime", "transformers", "diffusers", "music21", "magenta", "lightgbm", "xgboost", "openai", "anthropic"}


def test_there_is_no_machine_learning_inside():
    for path in CODE:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) and not node.level else []
            assert not {n.split(".")[0] for n in names} & LEARNING, path


def test_no_music_and_no_trained_model_lies_in_the_project():
    done = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True)
    if done.returncode:
        pytest.skip("not a git checkout")
    kinds = {".mid", ".midi", ".mp3", ".flac", ".ogg", ".mscz", ".musicxml", ".abc", ".gp5", ".pt", ".pth", ".onnx", ".safetensors", ".pkl", ".npz"}
    found = {f for f in done.stdout.splitlines() if Path(f).suffix.lower() in kinds}
    assert found <= {"examples/chords.mid"}  # our own plain chords, to try an instrument with


def test_known_tunes_are_only_there_to_be_avoided():
    for path in CODE:
        if path.name != "originality.py":
            assert "originality.KNOWN" not in path.read_text(encoding="utf-8-sig"), path
    for name, notes in originality.KNOWN.items():
        tune = [(sum(n for _, n in notes[:i]), length, pitch + 3) for i, (pitch, length) in enumerate(notes)]
        assert name in [f["source"] for f in originality.check([tune])["findings"]] or len(notes) < 9, name


def test_a_name_is_never_a_model(tmp_path, monkeypatch):
    monkeypatch.setenv("CLI_DAW_LIBRARY", str(tmp_path))
    for words in ("songs like Some Famous Band", "in the style of John Smith", "make everything sound like John Smith"):
        with pytest.raises(DawError):
            taste.remember(words)
    assert not (tmp_path / taste.FILE).exists()


def test_the_principle_is_written_where_people_and_ai_apps_look():
    for name in ("README.md", "docs/for-ai.md", "docs/PLAN.md", "llms.txt"):
        assert "principles.md" in (ROOT / name).read_text(encoding="utf-8"), name

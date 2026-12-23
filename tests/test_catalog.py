import json
import subprocess
from pathlib import Path

import pytest
from conftest import note

from cli_daw import catalog, engine
from cli_daw.errors import DawError

SYNTH = "DawFixtureSynth"


def status(out):
    return {i["name"]: i["status"] for i in out["result"]}


def test_scan_finds_plugins_without_running_them(daw, plugins, monkeypatch):
    monkeypatch.setattr(engine, "call", lambda *a, **k: pytest.fail("a plugin was loaded"))
    code, out = daw("plugins", "scan", "--folder", plugins)
    assert code == 0
    assert len(out["result"]) == 8 and set(status(out).values()) == {"needs_approval"}


def test_unapproved_plugin_cannot_render(daw, plugins, midi_file, tmp_path):
    daw("plugins", "scan", "--folder", plugins)
    code, out = daw("render-test", "--plugin", SYNTH, "--midi", midi_file(note(0, 9)),
                    "--out", tmp_path / "a.wav")
    assert (code, out["error"]["code"]) == (4, "plugin_unapproved")


def test_approve_records_details(daw, plugins):
    code, out = daw("plugins", "approve", plugins / f"{SYNTH}.vst3")
    assert code == 0
    code, out = daw("plugins", "inspect", SYNTH)
    item = out["result"]
    assert item["vendor"] == "CLI DAW Tests" and "Instrument" in item["categories"]
    assert item["parameters"][0]["name"] == "Level" and 48000 in item["sample_rates"]
    assert daw("plugins", "inspect", item["class_id"])[0] == 0


@pytest.mark.parametrize("name", ["DawFixtureCrashOnLoad", "DawFixtureHangOnLoad"])
def test_crash_and_hang_are_quarantined(daw, plugins, monkeypatch, name):
    monkeypatch.setenv("CLI_DAW_SCAN_TIMEOUT", "3")
    code, out = daw("plugins", "approve", plugins / f"{name}.vst3")
    assert (code, out["result"]["status"]) == (5, "quarantined")
    # A new scan must not run it again.
    monkeypatch.setattr(engine, "call", lambda *a, **k: pytest.fail("a quarantined plugin was loaded"))
    assert status(daw("plugins", "scan", "--folder", plugins)[1])[name] == "quarantined"
    daw("plugins", "quarantine", "--release", name)
    assert status(daw("plugins", "list")[1])[name] == "needs_approval"
    assert (plugins / f"{name}.vst3").exists()


def test_changed_plugin_is_blocked_until_approved_again(daw, copy_plugin, midi_file, tmp_path):
    path = copy_plugin(SYNTH)
    daw("plugins", "approve", path)
    with catalog.binary_of(path).open("ab") as f:
        f.write(b"\0")
    render = ("render-test", "--plugin", SYNTH, "--midi", midi_file(note(0, 9)),
              "--out", tmp_path / "a.wav", "--seconds", 1)
    code, out = daw(*render)
    assert (code, out["error"]["code"]) == (4, "plugin_changed")
    assert status(daw("plugins", "scan", "--folder", path.parent)[1])[SYNTH] == "changed"
    daw("plugins", "approve", path)
    assert daw(*render)[0] == 0


def test_added_file_changes_the_fingerprint(copy_plugin):
    path = copy_plugin(SYNTH)
    before = catalog.fingerprint(path)
    (path / "Contents" / "extra.dll").write_bytes(b"x")
    assert catalog.fingerprint(path) != before


def test_links_are_not_followed(daw, plugins, tmp_path):
    folder = tmp_path / "scan"
    folder.mkdir()
    subprocess.run(["cmd", "/c", "mklink", "/J", str(folder / "Sneaky.vst3"),
                    str(plugins / f"{SYNTH}.vst3")], check=True, capture_output=True)
    subprocess.run(["cmd", "/c", "mklink", "/J", str(folder / "sub"), str(plugins)],
                   check=True, capture_output=True)
    assert daw("plugins", "scan", "--folder", folder)[1]["result"] == []


def test_link_inside_a_plugin_is_refused(copy_plugin, tmp_path):
    path = copy_plugin(SYNTH)
    (tmp_path / "elsewhere").mkdir()
    subprocess.run(["cmd", "/c", "mklink", "/J", str(path / "Contents" / "Resources"),
                    str(tmp_path / "elsewhere")], check=True, capture_output=True)
    with pytest.raises(DawError, match="link"):
        catalog.fingerprint(path)


@pytest.mark.parametrize("content", [b"", b"MZ", b"MZ" + b"\xff" * 100, b"not a program" * 20])
def test_files_that_are_not_plugins(daw, tmp_path, content):
    (tmp_path / "Fake.vst3").write_bytes(content)
    assert daw("plugins", "approve", tmp_path / "Fake.vst3")[1]["error"]["code"] == "incompatible"


def test_missing_and_unknown(daw, copy_plugin, midi_file, tmp_path):
    song = midi_file(note(0, 9))
    code, out = daw("render-test", "--plugin", "Nope", "--midi", song, "--out", tmp_path / "a.wav")
    assert (code, out["error"]["code"]) == (4, "plugin_missing") and out["error"]["next_step"]
    path = copy_plugin(SYNTH)
    daw("plugins", "approve", path)
    path.rename(path.with_name("moved"))
    code, out = daw("render-test", "--plugin", SYNTH, "--midi", song, "--out", tmp_path / "a.wav")
    assert (code, out["error"]["code"]) == (4, "plugin_missing")


def test_non_ascii_folder(daw, plugins, tmp_path):
    import shutil
    path = shutil.copytree(plugins / f"{SYNTH}.vst3", tmp_path / "Ünïcode 音" / f"{SYNTH}.vst3")
    assert daw("plugins", "approve", path)[1]["result"]["status"] == "ready"


def test_damaged_catalog_is_reported_and_kept(daw, home):
    home.mkdir()
    (home / "catalog.json").write_text("{oops")
    code, out = daw("plugins", "list")
    assert (code, out["error"]["code"]) == (4, "catalog_damaged")
    assert (home / "catalog.json").read_text() == "{oops"


def test_secrets_are_not_passed_to_plugins(monkeypatch, tmp_path):
    monkeypatch.setenv("GITHUB_TOKEN", "hunter2")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "hunter2")
    assert "hunter2" not in json.dumps([engine.worker_env(tmp_path, c) for c in (True, False)])


def probe(copy_plugin, tmp_path):
    path = copy_plugin("DawFixtureProbe")
    (tmp_path / "private.txt").write_text("private")
    (tmp_path / "writable").mkdir()
    (path / "Contents/x86_64-win/probe.txt").write_text(
        f"{tmp_path / 'private.txt'}\n{tmp_path / 'writable' / 'new.txt'}\n")
    return path


def probe_result(daw, path, *options):
    code, out = daw("plugins", "approve", path, *options)
    assert code == 0, out
    return {p["name"]: bool(p["default"]) for p in out["result"]["classes"][0]["parameters"] if p["id"] >= 10}


def test_confined_plugin_cannot_reach_files_network_or_programs(daw, copy_plugin, tmp_path):
    assert probe_result(daw, probe(copy_plugin, tmp_path)) == {
        "read": False, "write": False, "network": False, "launch": False}
    assert not (tmp_path / "writable" / "new.txt").exists()


def test_trusted_plugin_has_normal_access_but_cannot_start_programs(daw, copy_plugin, tmp_path):
    """Also proves that the probe detects access when there is some."""
    assert probe_result(daw, probe(copy_plugin, tmp_path), "--trusted") == {
        "read": True, "write": True, "network": True, "launch": False}

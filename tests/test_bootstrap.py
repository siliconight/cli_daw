import hashlib
import io
import json
import zipfile
from pathlib import Path

import pytest

from cli_daw import archive, bootstrap, catalog, delivery, small_files
from cli_daw.errors import DawError

SYNTH = "DawFixtureSynth"


class Server:
    """Stands in for the publisher. Tests never touch the network."""

    def __init__(self, data: bytes):
        self.data, self.requests = data, 0

    def open(self, artifact):
        self.requests += 1
        response = io.BytesIO(self.data)
        response.headers = {"Content-Length": str(len(self.data))}
        return response


@pytest.fixture
def pack(plugins, monkeypatch):
    buffer = io.BytesIO()
    source = plugins / f"{SYNTH}.vst3"
    with zipfile.ZipFile(buffer, "w") as z:
        for file in source.rglob("*"):
            if file.is_file():
                z.write(file, f"Studio/{SYNTH}.vst3/{file.relative_to(source).as_posix()}")
        z.writestr("Studio/extra.exe", b"not wanted")
    data = buffer.getvalue()
    entry = json.loads(json.dumps(bootstrap.load_pack("studio-free")["entries"][0]))
    entry.update(id="fixture", name="Fixture", version="1", create_folders=["Studio/UserData"],
                 plugins=[{"path": f"Studio/{SYNTH}.vst3", "sha256": catalog.fingerprint(source)}])
    entry["artifact"].update(size=len(data), sha256=hashlib.sha256(data).hexdigest(),
                             unpacked_size=50_000_000)
    content = {"schema_version": 1, "pack": "studio-free", "revision": "t", "signature": "t",
               "entries": [entry]}
    monkeypatch.setattr(bootstrap, "load_pack", lambda name: content)
    server = Server(data)
    monkeypatch.setattr(bootstrap, "_open", server.open)
    return entry, server


@pytest.fixture
def plan_file(daw, pack, tmp_path):
    daw("bootstrap", "plan", "--dest", tmp_path / "studio", "--out", tmp_path / "plan.json")
    return tmp_path / "plan.json"


def install(daw, plan_file):
    return daw("bootstrap", "apply", "--plan", plan_file, "--accept-license", "fixture")


def test_plan_changes_nothing(daw, plan_file, pack, tmp_path):
    assert plan_file.exists() and pack[1].requests == 0 and not (tmp_path / "studio").exists()


def test_install_then_repeat(daw, plan_file, pack, tmp_path):
    code, out = install(daw, plan_file)
    assert (code, out["result"][0]["action"]) == (0, "installed")
    folder = tmp_path / "studio" / "fixture-1"
    assert (folder / "Studio/UserData").is_dir() and not (folder / "Studio/extra.exe").exists()
    assert sorted(p.name for p in (tmp_path / "studio").iterdir()) == ["fixture-1"]
    before = {p: p.stat().st_mtime_ns for p in folder.rglob("*")}
    # The license was accepted the first time, so a repeat needs nothing and changes nothing.
    code, out = daw("bootstrap", "apply", "--plan", plan_file)
    assert (code, out["result"][0]["action"], pack[1].requests) == (0, "already_installed", 1)
    assert before == {p: p.stat().st_mtime_ns for p in folder.rglob("*")}


def test_declined_license_downloads_nothing(daw, plan_file, pack, tmp_path):
    code, out = daw("bootstrap", "apply", "--plan", plan_file)
    assert (code, out["error"]["code"]) == (4, "license_not_accepted")
    assert pack[1].requests == 0 and not (tmp_path / "studio").exists()


@pytest.mark.parametrize("damage", [
    lambda d: d[:-1] + bytes([d[-1] ^ 1]), lambda d: d[:-10], lambda d: d + b"x", lambda d: b""])
def test_wrong_download_installs_nothing(daw, plan_file, pack, tmp_path, damage):
    pack[1].data = damage(pack[1].data)
    code, out = install(daw, plan_file)
    assert (code, out["error"]["code"]) == (4, "hash_mismatch")
    assert list((tmp_path / "studio").iterdir()) == []


def test_unexpected_plugin_is_refused_and_download_is_reused(daw, plan_file, pack, tmp_path):
    good = pack[0]["plugins"][0]["sha256"]
    pack[0]["plugins"][0]["sha256"] = "0" * 64
    code, out = install(daw, plan_file)
    assert out["error"]["code"] == "hash_mismatch" and not (tmp_path / "studio/fixture-1").exists()
    pack[0]["plugins"][0]["sha256"] = good
    assert install(daw, plan_file)[0] == 0 and pack[1].requests == 1


@pytest.mark.parametrize("key, value", [("download", "https://evil.example/x.zip"), ("sha256", "0" * 64),
                                        ("folder", "C:\\Windows")])
def test_edited_plan_is_refused(daw, plan_file, pack, key, value):
    plan = json.loads(plan_file.read_text())
    plan["items"][0][key] = value
    plan_file.write_text(json.dumps(plan))
    code, out = install(daw, plan_file)
    assert (code, out["error"]["code"]) == (4, "plan_changed") and pack[1].requests == 0


def test_unrelated_folder_is_left_alone(daw, plan_file, tmp_path):
    mine = tmp_path / "studio" / "fixture-1" / "mine.txt"
    mine.parent.mkdir(parents=True)
    mine.write_text("mine")
    code, out = install(daw, plan_file)
    assert (code, out["error"]["code"]) == (4, "folder_in_use") and mine.read_text() == "mine"


def test_full_disk(daw, plan_file, pack, tmp_path, monkeypatch):
    monkeypatch.setattr(bootstrap.shutil, "disk_usage", lambda p: type("U", (), {"free": 1000}))
    assert install(daw, plan_file)[1]["error"]["code"] == "disk_full" and pack[1].requests == 0


@pytest.mark.parametrize("url", ["http://github.com/x", "https://github.com.evil.example/x",
                                 "https://evil.example/", "file:///C:/x"])
def test_unapproved_addresses(url):
    with pytest.raises(DawError) as e:
        bootstrap.check_url(url, ["github.com"])
    assert e.value.code == "origin_mismatch"


def test_setup_without_a_terminal_asks_for_nothing(daw, pack, tmp_path):
    code, out = daw("setup", "--dest", tmp_path / "studio")
    assert (code, out["error"]["code"]) == (4, "needs_consent")


def test_shipped_pack_is_complete():
    for entry in bootstrap.load_pack("studio-free")["entries"]:
        assert len(entry["artifact"]["sha256"]) == 64 and entry["license"]["url"].startswith("https://")
        assert all(len(p["sha256"]) == 64 for p in entry["plugins"])


def make_zip(path: Path, names, content=b"x", mode=None) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name in names:
            info = zipfile.ZipInfo("placeholder")
            info.filename = name  # set directly, so ZipInfo does not tidy it
            info.compress_type = zipfile.ZIP_DEFLATED
            if mode:
                info.create_system, info.external_attr = 3, mode << 16
            z.writestr(info, content)
    return path


def test_ffmpeg_is_checked_and_then_used(tmp_path, monkeypatch, daw):
    """It has no plugins. What counts is that the two programs are the reviewed ones, and that OGG export finds them."""
    monkeypatch.setattr(small_files, "app_home", lambda: tmp_path)
    for name in ("CLI_DAW_FFMPEG", "CLI_DAW_FFPROBE"):
        monkeypatch.delenv(name, raising=False)
    content = json.loads(json.dumps(bootstrap.load_pack("small-files")))
    entry = content["entries"][0]
    assert len(entry["artifact"]["sha256"]) == 64 and all(len(p["sha256"]) == 64 for p in entry["programs"].values())
    data = make_zip(tmp_path / "f.zip", [*(p["path"] for p in entry["programs"].values()), "ffmpeg-8.1.1-essentials_build/bin/ffplay.exe"]).read_bytes()
    entry["artifact"].update(size=len(data), sha256=hashlib.sha256(data).hexdigest())
    monkeypatch.setattr(bootstrap, "load_pack", lambda name: content)
    monkeypatch.setattr(bootstrap, "_open", Server(data).open)
    with pytest.raises(DawError, match="not the version"):
        small_files.install()
    assert small_files.program("ffmpeg") is None
    for p in entry["programs"].values():
        p["sha256"] = hashlib.sha256(b"x").hexdigest()
    code, out = daw("small-files")
    assert code == 4 and out["error"]["code"] == "needs_consent"
    folder = Path(small_files.install())
    assert delivery._tool("ffmpeg").is_relative_to(folder.resolve()) and not list(folder.rglob("ffplay.exe"))
    small_files.remove()
    assert not folder.exists()


@pytest.mark.parametrize("names", [
    ["../evil.txt"], ["a/../../evil.txt"], ["/evil.txt"], ["C:/evil.txt"], ["C:evil.txt"],
    ["..\\evil.txt"], ["\\\\server\\share\\x"], ["a.txt:stream"], ["NUL"], ["sub/con.txt"],
    ["trailing."], ["trailing "], ["a\x01b"], ["same.txt", "SAME.TXT"], ["file", "file/child"], ["a//b"]])
def test_unsafe_archives_write_nothing(tmp_path, names):
    (tmp_path / "sentinel").write_text("safe")
    target = tmp_path / "out"
    target.mkdir()
    with pytest.raises(DawError) as e:
        archive.extract(make_zip(tmp_path / "x.zip", ["ok.txt", *names]), target, max_bytes=1000)
    assert e.value.code == "archive_unsafe" and list(target.iterdir()) == []
    assert sorted(p.name for p in tmp_path.iterdir() if p.name != "home") == ["out", "sentinel", "x.zip"]


def test_link_in_archive(tmp_path):
    with pytest.raises(DawError, match="unsafe"):
        archive.extract(make_zip(tmp_path / "x.zip", ["link"], b"C:/Windows", 0o120777), tmp_path / "o",
                        max_bytes=1000)


def test_zip_bomb(tmp_path):
    bomb = make_zip(tmp_path / "x.zip", ["big"], b"\0" * 5_000_000)
    with pytest.raises(DawError, match="more than expected"):
        archive.extract(bomb, tmp_path / "o", max_bytes=1_000_000)


@pytest.mark.parametrize("data", [b"", b"PK\3\4 nonsense", b"\0" * 500])
def test_damaged_archive(tmp_path, data):
    (tmp_path / "x.zip").write_bytes(data)
    with pytest.raises(DawError) as e:
        archive.extract(tmp_path / "x.zip", tmp_path / "o", max_bytes=1000)
    assert e.value.code == "archive_damaged"

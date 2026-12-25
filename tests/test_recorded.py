"""Recorded instruments: the reviewed list, downloading, ranges and use in songs. Nothing is downloaded here."""

import copy
import json
from pathlib import Path

import pytest

from cli_daw import assemble, bounce, brief, compose, edit, recorded, sounds
from cli_daw.errors import DawError
from cli_daw.project import Project

SFZ = b"<group> lokey=50 hikey=80\n<region> sample=a/tone.wav pitch_keycenter=60\n"


def small_pack(files):
    return {"id": "recorded", "schema_version": 1, "title": "Test", "sources": [
        {"id": "Lib", "title": "Test Library", "maker": "Nobody", "repo": "nobody/lib", "commit": "c" * 40, "license": "CC0-1.0",
         "instruments": [{"file": "Flute.sfz", "name": "Flute", "family": "Winds", "roles": ["lead"], "tags": ["soft"]}],
         "files": [[name, len(data), recorded.fingerprint(data)] for name, data in files.items()]}]}


@pytest.fixture
def source(home, monkeypatch):
    """A tiny library behind a stand-in for the internet."""
    files = {"Flute.sfz": SFZ, "a/tone.wav": b"RIFF" + bytes(200)}
    monkeypatch.setattr(recorded, "pack", lambda: small_pack(files))
    asked = []

    def fetch(url, size):
        asked.append(url)
        return files[url.split("c" * 40 + "/")[1]]
    return files, fetch, asked


def test_the_shipped_list_is_sound():
    pack = recorded.pack()
    for s in pack["sources"]:
        assert len(s["commit"]) == 40 and (s["license"].startswith("CC0") or "free of conditions" in s["license"] or "public domain" in s["license"])
        assert "credit" not in s  # no song should owe anyone a credit
        paths = {f[0] for f in s["files"]}
        assert len({p.lower() for p in paths}) == len(s["files"])
        for path in paths:
            recorded._target(Path("x"), s["id"], path)
            assert path.lower().endswith((".sfz", ".wav", ".flac", ".md", ".txt")) or path == "LICENSE", path
        for i in s["instruments"]:
            assert i.get("map", i["file"]) == i["file"] and (i["file"] in paths) != ("map" in i) and set(i["roles"]) <= set(sounds.ROLES)
    names = [i["name"] for s in pack["sources"] for i in s["instruments"]]
    assert len(set(names)) == len(names)


def test_install_checks_continues_and_remembers(source, tmp_path):
    files, fetch, asked = source
    folder = tmp_path / "real"
    result = recorded.install(folder, fetch=fetch)
    assert result["downloaded_files"] == 2 and (folder / "Lib/a/tone.wav").read_bytes() == files["a/tone.wav"]
    assert all(u.startswith("https://raw.githubusercontent.com/nobody/lib/" + "c" * 40) for u in asked)
    (folder / "Lib/a/tone.wav").unlink()
    assert recorded.install(fetch=fetch)["downloaded_files"] == 1  # the folder is remembered
    assert recorded.lookup("flute")["id"] == "Lib/Flute.sfz"


def test_a_changed_file_is_never_saved(source, tmp_path):
    files, fetch, _ = source
    with pytest.raises(DawError) as e:
        recorded.install(tmp_path / "real", fetch=lambda url, size: b"x" * size)
    assert e.value.code == "hash_mismatch"
    assert not [p for p in (tmp_path / "real").rglob("*") if p.is_file()] and recorded.root() is None


@pytest.mark.parametrize("path", ["../x.wav", "/x.wav", "a\\..\\x.wav", "C:x.wav", "a/../../x"])
def test_paths_outside_the_folder_are_refused(path, tmp_path):
    with pytest.raises(DawError):
        recorded._target(tmp_path, "Lib", path)


def test_keys_are_read_from_headers(tmp_path):
    f = tmp_path / "x.sfz"
    f.write_text("<global> hikey=70\n<group> lokey=c4\n<region> sample=a.wav\n<group>\n<region> sample=b.wav key=40 // key=90\n"
                 "<region> sample=c.wav lokey=f#2 hikey=43\n")
    assert recorded.keys(f) == [40, 42, 43, *range(60, 71)]


def test_notes_move_by_octaves_into_the_range():
    keys = list(range(60, 90))
    assert sounds.shift_into(keys, {62, 80}) == 0
    assert sounds.shift_into(keys, {50, 70}) == 12
    assert sounds.shift_into(keys, {30}) is None and sounds.shift_into(keys, {60}, margin=2) == 12


# In songs

def add_recordings(library):
    m = copy.deepcopy(next(s for s in library["sounds"].values() if s["roles"] == ["keys"]))["measured"]["keys"]
    for n, role in enumerate(("pad", "keys", "lead", "bass", "texture", "perc", "hat", "snare", "kick")):
        for i in range(2):
            extra = {"note": 65 + i} if role in sounds.DRUMS else {"keys": list(range(20, 110))}
            library["sounds"][f"f{n}{i}" + "0" * 61] = {
                "synth": f"Recorded {n % 3}", "name": f"Real {role} {i}", "roles": [role], "tags": ["recorded"], "file": "x.sfz",
                "recorded": f"Lib/{role}{i}.sfz", "license": "CC0-1.0", "problems": {}, "measured": {role: m}, **extra}
    return library


@pytest.mark.parametrize("wanted", ["none", "some", "all"])
def test_songs_mix_recordings_with_synths(wanted):
    from test_assemble import make_library
    share = []
    for seed in range(6):
        score = compose.write(compose.complete({"template": "trip-hop", "seed": seed, "minutes": 1, "band": "layered", "sounds": {"recorded": wanted}}))
        found = [s for layers in assemble.choose_sounds(score, add_recordings(make_library())).values() for s in layers]
        share.append(sum("recorded" in s for s in found) / len(found))
    assert {"none": max(share) == 0, "some": 0.2 < sum(share) / 6 < 0.7, "all": min(share) > 0.6}[wanted]


def test_an_instrument_out_of_range_is_not_chosen():
    from test_assemble import make_library
    library = add_recordings(make_library())
    for s in library["sounds"].values():
        if "keys" in s:
            s["keys"] = [60, 61]
    assert not [s for s in sounds.rank(library, "lead", pitches={60, 75}) if "recorded" in s]


def test_recorded_drums_play_one_key_and_survive_vary(song, home, monkeypatch, tmp_path):
    from test_assemble import make_library
    (home / "sounds.json").write_text(json.dumps(add_recordings(make_library())), encoding="utf-8")
    monkeypatch.setattr(assemble, "_instrument", lambda project, sound: {"plugin": song.plugin("DawFixtureSynth")})
    project, _ = assemble.build(tmp_path / "s", {"template": "trip-hop", "seed": 4, "minutes": 0.8, "band": "layered", "sounds": {"recorded": "all"}},
                                balance=False)

    def keys(part):
        return {n["pitch"] + c.get("transpose", 0) for t in project.song["tracks"] if t["id"] == f"{part}-1"
                for c in t["clips"] for n in project.song["patterns"][c["pattern"]]["notes"]}
    assert keys("perc") <= {65, 66} and len(keys("perc")) == 1 and keys("kick") <= {65, 66}
    assemble.vary(project, "drums")
    assert len(keys("perc")) == 1


def test_words_ask_for_real_instruments():
    assert brief.read("calm ambient with real instruments")[0]["sounds"] == {"recorded": "all"}
    assert brief.read("electronic trip-hop")[0]["sounds"] == {"recorded": "none"}
    assert brief.read("acoustic trip-hop, 1 minute")[1] == []


def test_a_song_names_its_recording_and_notices_when_it_is_missing(source, song, daw, tmp_path, monkeypatch):
    files, fetch, _ = source
    recorded.install(tmp_path / "real", fetch=fetch)
    monkeypatch.setattr(edit, "Catalog", lambda: type("C", (), {"lookup": lambda self, name: (0, 0, {"vendor": "", "version": "", **song.plugin("DawFixtureSynth")})})())
    project = Project.create(tmp_path / "s", edit.new_song("S"))
    made = copy.deepcopy(project.song)
    made["tracks"].append({"id": "a", "name": "a", "type": "instrument", "output": "master", "clips": [],
                           "instrument": edit.recorded_spec("Flute")})
    project.commit(made, "Add flute")
    assert str(tmp_path) not in json.dumps(project.song)  # no local paths in the project
    assert bounce.provenance(project.song)[-1]["license"] == "CC0-1.0"
    code, out = daw("provenance", tmp_path / "s")
    assert code == 0 and out["result"]["sources"][-1]["source"] == "Test Library, Flute"
    wanted = project.song["tracks"][0]["instrument"]["recorded"]
    path = recorded.find_file("S", wanted)
    path.write_bytes(SFZ + b"//")
    with pytest.raises(DawError) as e:
        recorded.find_file("S", wanted)
    assert e.value.code == "file_changed"
    path.unlink()
    with pytest.raises(DawError) as e:
        recorded.find_file("S", wanted)
    assert e.value.code == "recorded_missing"


def test_sounds_that_fade_when_played_softly_are_turned_up(song, home, monkeypatch, tmp_path):
    from test_assemble import make_library
    gains = {}
    for response in (2.0, 18.0):
        library = make_library()
        for s in library["sounds"].values():
            if "pad" in s["measured"]:
                s["measured"]["pad"]["velocity"] = response
        (home / "sounds.json").write_text(json.dumps(library), encoding="utf-8")
        monkeypatch.setattr(assemble, "_instrument", lambda project, sound: {"plugin": song.plugin("DawFixtureSynth")})
        project, _ = assemble.build(tmp_path / str(response), {"template": "ambient", "seed": 1, "minutes": 0.5}, balance=False)
        gains[response] = next(t["gain_db"] for t in project.song["tracks"] if t["id"] == "pad-1")
    assert 4 < gains[18.0] - gains[2.0] < 13


def add_pianos(library):
    base = copy.deepcopy(next(s for s in library["sounds"].values() if s["roles"] == ["keys"]))
    for i, (name, tags) in enumerate((("Old upright", ["piano", "earthy-piano"]), ("Bright grand", ["piano"]), ("Rhodes", ["electric-piano"]))):
        roles = ["keys", "pad"] if name == "Rhodes" else ["keys"]
        library["sounds"][f"e{i}" + "0" * 62] = {**base, "name": name, "roles": roles, "measured": {r: base["measured"]["keys"] for r in roles}, "tags": ["natural", *tags], "synth": "Recorded pianos",
                                                 "recorded": f"Lib/{name}.sfz", "keys": list(range(21, 109))}
    return library


def keys_of(seed, **sounds_wish):
    from test_assemble import make_library
    score = compose.write(compose.complete({"template": "trip-hop", "seed": seed, "minutes": 1, "band": "layered", "sounds": sounds_wish}))
    return assemble.choose_sounds(score, add_pianos(add_recordings(make_library())))


def test_a_named_piano_plays_the_keys_low_even_if_used_lately():
    for wanted, name in (("Rhodes", "Rhodes"), ("electric-piano", "Rhodes"), ("earthy-piano", "Old upright")):
        chosen = keys_of(3, keys=wanted, exclude=[f"e{i}" + "0" * 10 for i in range(3)])["keys"]
        assert chosen[0]["name"] == name and chosen[0]["shift"] == -12


def test_every_song_is_a_mix_and_pianos_come_up_often():
    names, chords = [], []
    for seed in range(12):
        chosen = keys_of(seed)
        melodic = [s for p, layers in chosen.items() if p not in sounds.DRUMS for s in layers]
        real = sum("recorded" in s for s in melodic)
        assert 3 <= real < len(melodic)
        names.append(chosen["keys"][0]["name"])
        assert "Rhodes" not in [s["name"] for p, layers in chosen.items() for i, s in enumerate(layers) if (p, i) != ("pad", 1)]
        chords.append(chosen["pad"][1]["name"] == "Rhodes")
    assert names.count("Old upright") >= 5 and 2 <= sum(chords) <= 10  # the piano leads, and the Rhodes adds chords


def test_an_export_names_the_credit_a_license_asks_for():
    song = {"tracks": [{"id": "keys", "instrument": {"recorded": {"id": "a/b.sfz", "name": "Flute", "sha256": "0", "source": "S",
                                                                  "license": "CC-BY-3.0", "credit": "Samples by A"}}}], "buses": []}
    assert bounce.credits(song) == ["Samples by A"]


def test_words_ask_for_a_piano():
    for words, name in (("trip-hop with a wurly", "electric-piano"), ("trip-hop with a rhodes", "Rhodes"), ("ambient, warm piano", "earthy-piano"), ("synthwave, electric piano", "electric-piano")):
        spec, unused = brief.read(words)
        assert spec["sounds"] == {"keys": name} and not unused


def test_a_library_split_over_several_files_is_read(tmp_path):
    """Named values, included files and settings that a region inherits."""
    (tmp_path / "maps").mkdir()
    (tmp_path / "maps" / "low.sfz").write_text("<region> sample=$TAKE-1.wav lovel=1 hivel=63\n<region> sample=$TAKE-2.wav lovel=64\n")
    f = tmp_path / "x.sfz"
    f.write_text('#define $TAKE soft\n/* <region> sample=no.wav key=1 */\n<master> key=60\n<group>\n#include "maps/low.sfz"\n'
                 "<group> trigger=release\n<region> sample=thump.wav\n<master> key=62\n<region> sample=*sine\n")
    assert recorded.keys(f) == [60]
    assert recorded.depth(f) == {"layers": 2, "takes": 1.0, "apart": 1.0}


def test_depth_counts_force_takes_and_stretch(tmp_path):
    f = tmp_path / "x.sfz"
    f.write_text("".join(f"<region> sample={low}-{v}-{take}.wav lokey={low} hikey={low + 3} pitch_keycenter={low} lovel={v} hivel={v + 42} seq_position={take}\n"
                         for low in (60, 64) for v in (0, 43, 86) for take in (1, 2)))
    assert recorded.depth(f) == {"layers": 3, "takes": 2.0, "apart": 4.0}


def test_a_deep_recording_beats_a_flat_one():
    flat, deep = ({"recorded": "x", "tags": [], "m": {"velocity": 10}, "depth": {"layers": n, "takes": t, "apart": a}} for n, t, a in ((1, 1.0, 4.0), (3, 2.0, 2.0)))
    assert sounds.quality(deep) == 1 > 0.4 > sounds.quality(flat)
    still, alive = ({"tags": [], "m": {"velocity": v, "moves": m}} for v, m in ((0, 0.1), (9, 3.0)))
    assert sounds.quality(alive) > 0.9 > 0.1 > sounds.quality(still)

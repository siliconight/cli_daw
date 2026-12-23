"""Libraries the user downloaded: Decent Sampler presets become SFZ, and nothing outside the library is touched."""

import json
import zipfile

import pytest

from cli_daw import recorded, sounds
from cli_daw.errors import DawError
from cli_daw.recorded import own

TOP = '<?xml version="1.0" encoding="UTF-8"?>\n<DecentSampler minVersion="1.0.0">{}</DecentSampler>'


def convert(body):
    return own.to_sfz(TOP.format(body), lambda path: path)


def regions(text):
    return [dict(p.split("=", 1) for p in r.replace("\nsample=", " sample=").split()) for r in text.split("<region> ")[1:]]


def library(tmp_path, presets, samples=("Samples/A.wav",), name="Old Bells.dslibrary"):
    file = tmp_path / name
    with zipfile.ZipFile(file, "w") as z:
        for path, body in presets.items():
            z.writestr(path, TOP.format(body))
        for path in samples:
            z.writestr(path, b"RIFF" + bytes(100))
    return file


def test_settings_pass_down_and_levels_multiply():
    text, left = convert('<groups volume="0.5" attack="0.2" release="1.5" ampVelTrack="0.4"><group volume="-6dB" attack="0.01" pan="-20" groupPan="-90">'
                         '<sample path="a.wav" rootNote="60" loNote="58" hiNote="62" loVel="0" hiVel="90" volume="0.5" tuning="-1.25" sustain="0.5"/>'
                         "</group></groups>")
    [r] = regions(text)
    assert (r["lokey"], r["hikey"], r["pitch_keycenter"], r["lovel"], r["hivel"]) == ("58", "62", "60", "1", "90")
    assert float(r["volume"]) == pytest.approx(-18.06, abs=0.02)
    assert (r["ampeg_attack"], r["ampeg_release"], r["ampeg_sustain"], r["pan"]) == ("0.01", "1.5", "50.0", "-100")
    assert (r["transpose"], r["tune"], r["amp_veltrack"]) == ("-1", "-25", "40") and not left


def test_takes_turns_the_same_way_every_time():
    text, _ = convert('<groups seqMode="random"><group seqPosition="1"><sample path="a.wav" rootNote="60"/></group>'
                      '<group seqPosition="2"><sample path="b.wav" rootNote="60"/></group></groups>')
    assert [(r["seq_position"], r["seq_length"]) for r in regions(text)] == [("1", "2"), ("2", "2")]


def test_a_transpose_moves_the_keys_and_not_the_pitch():
    text, _ = convert('<groups globalTranspose="-12"><group transpose="24"><sample path="a.wav" rootNote="60" loNote="60" hiNote="60"/></group></groups>')
    [r] = regions(text)
    assert r["lokey"] == r["hikey"] == r["pitch_keycenter"] == "48"


def test_drums_loops_and_muting():
    text, _ = convert('<groups><group tags="open" silencedByTags="closed" ampEnvEnabled="false"><sample path="a.wav" rootNote="46"/></group>'
                      '<group tags="closed" loopEnabled="true" loopStart="10" loopEnd="99"><sample path="b.wav" rootNote="42" trigger="release"/></group></groups>')
    open_hat, closed = regions(text)
    assert open_hat["off_by"] == closed["group"] and open_hat["loop_mode"] == "one_shot"
    assert (closed["loop_mode"], closed["loop_start"], closed["loop_end"], closed["trigger"]) == ("loop_continuous", "10", "99", "release")


def test_what_cannot_be_played_is_left_out_and_said():
    text, left = convert('<groups><group enabled="false"><sample path="off.wav" rootNote="60"/></group><group><oscillator waveform="sine"/>'
                         '<sample path="a.wav" rootNote="60"/><sample path="b.wav" rootNote="60" onLoCC64="90" onHiCC64="127"/></group></groups>'
                         '<effects><effect type="reverb"/></effects><tags><tag name="mic2" enabled="false"/></tags>')
    assert len(regions(text)) == 1 and left == {"oscillators": 1, "special samples": 1, "effects": 1}


@pytest.mark.parametrize("text", ["", "<a/>", "<DecentSampler><groups/></DecentSampler>",
                                  '<!DOCTYPE x [<!ENTITY a "b">]><DecentSampler><groups><group><sample path="a.wav"/></group></groups></DecentSampler>',
                                  TOP.format('<groups><group><sample path="a.wav" rootNote="nan"/></group></groups>')])
def test_damaged_presets_are_refused(text):
    with pytest.raises((ValueError, own.ElementTree.ParseError)):
        own.to_sfz(text, lambda path: path)


def test_a_library_joins_the_others(home, tmp_path):
    body = '<groups><group><sample path="..\\samples/a.WAV" rootNote="60"/><sample path="../../../secret.wav" rootNote="61"/></group></groups>'
    result = recorded.add(library(tmp_path, {"Presets/Struck.dspreset": body, "Presets/Frozen.dspreset": body}),
                          roles=["keys"], license="Any music, no credit", tags=["dark"], family="Bells")
    assert {i["name"] for i in result["instruments"]} == {"Old Bells Struck", "Old Bells Frozen"}
    assert result["left_out"] == {"missing or unknown sample files": 2}
    found = recorded.lookup("old bells struck")
    assert "sample=../Samples/A.wav" in found["path"].read_text(encoding="utf-8") and found["license"] == "Any music, no credit"
    assert found["path"].is_relative_to(recorded.root()) and recorded.keys(found["path"]) == list(range(128))
    assert len(sounds._recorded_jobs()) == 2
    with pytest.raises(DawError) as e:
        recorded.add(library(tmp_path, {"x.dspreset": body}), roles=["keys"], license="x")
    assert e.value.code == "already_exists"
    own.remove("Old Bells")
    assert not sounds._recorded_jobs() and recorded.lookup("Old Bells Struck")["path"].is_file()  # songs still find it


def test_nothing_stays_after_a_failure(home, tmp_path):
    with pytest.raises(DawError) as e:
        recorded.add(library(tmp_path, {"x.nki": ""}), roles=["keys"], license="x")
    assert e.value.code == "library_invalid" and "Kontakt" in e.value.message
    assert not own.load() and not any((home / "recorded" / "own").iterdir())


def test_the_index_may_be_damaged(home):
    home.mkdir(parents=True, exist_ok=True)
    own.index_path().write_text(json.dumps({"instruments": 3}), encoding="utf-8")
    assert own.load() == []

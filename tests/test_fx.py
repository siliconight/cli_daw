"""Sound effects: projects, the sample library and shaping (milestones F1 to F3)."""

import json
from pathlib import Path

import numpy as np
import pytest

from cli_daw import meter
from cli_daw.errors import DawError
from cli_daw.fx import project as fx
from cli_daw.fx import samples, shape
from cli_daw.wavefile import decode, encode

RATE = 48000


def tone(seconds, hz=440.0, level=0.5, rate=RATE):
    return np.repeat((level * np.sin(2 * np.pi * hz * np.arange(round(seconds * rate)) / rate))[:, None], 2, 1)


def shots(count, seed=1, every=0.7, noise=3e-5, rate=RATE, spread=18):
    """A recording of separate bangs of different strength over room noise, and the sample where each one starts."""
    rng = np.random.default_rng(seed)
    audio = rng.normal(0, noise, round((count * every + 0.8) * rate))
    starts = []
    for i in range(count):
        at = round((0.4 + i * every + rng.uniform(-0.05, 0.05)) * rate)
        size = round(0.45 * rate)
        bang = rng.normal(0, 1, size) * np.exp(-np.arange(size) / rate / 0.05)
        audio[at:at + size] += 0.6 * 10 ** (-rng.uniform(0, spread) / 20) * bang / 3
        starts.append(at)
    return np.repeat(audio[:, None], 2, 1), starts


def hertz(audio):
    size = 1 << 19
    return np.abs(np.fft.rfft(audio[:, 0] * np.hanning(len(audio)), size)).argmax() * RATE / size


@pytest.fixture
def put(tmp_path):
    def run(name, audio, rate=RATE, channels=2, **about):
        path = tmp_path / f"{name}.wav"
        path.write_bytes(encode(audio, rate, channels))
        return samples.add(path, **{"license": "CC0", "maker": "Somebody", "page": "https://example.org/x", **about})
    return run


# Shaping

def test_written_files_read_back_the_same():
    audio = tone(0.1003)
    for channels in (1, 2):
        back = decode(encode(audio, RATE, channels))
        assert back.channels == channels and np.abs(back.samples - audio).max() < 2e-7


def test_speed_changes_length_and_pitch_and_pitch_keeps_the_length():
    audio = tone(1.0)
    fast = shape.resample(audio, 2)
    assert len(fast) == RATE // 2 and abs(hertz(fast) - 880) < 1
    assert np.abs(fast[2000:-2000] - tone(0.5, 880)[2000:-2000]).max() < 1e-3
    high = shape.pitch(audio, 7)
    assert len(high) == RATE and abs(hertz(high) - 440 * 2 ** (7 / 12)) < 3
    slow = shape.stretch(audio, 1.5)
    assert len(slow) == 72000 and abs(hertz(slow) - 440) < 2


def test_both_ways_of_resampling_agree():
    audio = tone(0.3, 997)
    assert np.abs(shape.resample(audio, 0.91875) - shape.resample(audio, 0.91875 + 1e-7)).max() < 2e-3


def test_reading_faster_does_not_fold_high_tones_down():
    assert np.abs(shape.resample(tone(0.5, 18000), 2)[1000:-1000]).max() < 1e-3


def test_filters_cut_what_they_should_and_sweep_over_time():
    low, high = tone(1, 200), tone(1, 6000)
    kept = shape.filtered(low + high, "low", 1000)
    assert abs(np.abs(kept[9000:-9000]).max() - 0.5) < 0.01 and abs(hertz(kept) - 200) < 1  # only the high tone is gone
    swept = shape.filtered(high, "low", 16000, 300)
    parts = [np.sqrt((swept[a:a + 4800] ** 2).mean()) for a in (2400, 21600, 43000)]
    assert parts[0] > 0.3 and parts[0] > 3 * parts[1] > 30 * parts[2]


def test_nothing_is_heard_before_a_hit_that_was_shaped():
    audio = np.zeros((9600, 2))
    audio[4800:] = shots(1, every=0.1)[0][19200:24000]
    audio[:4800] = 0
    for made in (shape.filtered(audio, "low", 4000, 500), shape.filtered(audio, "high", 300), shape.drive(audio, 0.6)):
        assert np.abs(made[:4700]).max() < 0.003 * np.abs(made).max()


def test_drive_thickens_without_raising_the_peak():
    audio = tone(0.5, 300) * np.exp(-np.arange(24000) / 6000)[:, None]
    driven = shape.drive(audio, 0.5)
    assert abs(np.abs(driven).max() - np.abs(audio).max()) < 1e-6
    assert meter.loudness(driven) > meter.loudness(audio) + 2


def test_pan_moves_and_keeps_the_middle_as_it_is():
    audio = tone(1)
    assert np.array_equal(shape.pan(audio, 0), audio)
    moved = shape.pan(audio, -1, 1)
    assert np.abs(moved[:200, 1]).max() < 0.02 and np.abs(moved[-200:, 0]).max() < 0.02


# The sample library

@pytest.mark.parametrize("seed", range(5))
def test_a_recording_of_twenty_shots_becomes_twenty_clean_samples(put, seed):
    audio, starts = shots(20, seed)
    done = put("Pistol_Shots", audio)
    assert len(done["added"]) == 20
    for (begin, _), true in zip(samples.hits(audio), starts):
        assert -96 <= begin - true <= 24
    for name in done["added"]:
        sample = decode(samples.read(name)[1]).samples
        assert abs(sample[0]).max() == 0 and abs(sample[-1]).max() < 1e-4
        assert np.abs(sample[:480]).max() > 0.2 * np.abs(sample).max()  # it starts at once


def test_shots_that_ring_into_each_other_are_cut_and_steady_sounds_are_not(put):
    assert len(put("rapid", shots(8, every=0.3, spread=6)[0])["added"]) == 8
    rain = np.random.default_rng(3).normal(0, 0.1, (3 * RATE, 2))
    assert put("rain", rain)["added"] == ["rain"]
    assert put("one", shots(6, seed=9)[0], split=False)["added"] == ["one"]


def test_an_echo_belongs_to_its_shot(put):
    """Shots across a valley: the echo comes back while the first sound still rings."""
    rng = np.random.default_rng(2)
    audio = rng.normal(0, 1e-5, (12 * RATE, 2))
    t = np.arange(2 * RATE) / RATE
    for at in (1, 5, 9):
        ring = rng.normal(0, 1, (2 * RATE, 1)) * (0.25 * np.exp(-t / 0.03) + 0.004 * np.exp(-t / 0.4))[:, None]
        audio[at * RATE:(at + 2) * RATE] += ring
        for late, level in ((0.65, 0.1), (0.98, 0.06)):
            first = round((at + late) * RATE)
            audio[first:first + RATE] += ring[:RATE] * level
    assert len(samples.hits(audio)) == 3


def test_a_deep_drum_and_a_swelling_gong_are_one_hit(put):
    t = np.arange(3 * RATE) / RATE
    room = np.random.default_rng(1).normal(0, 1e-4, (3 * RATE + 9600, 2))
    drum = 0.6 * np.sin(2 * np.pi * 42 * t) * np.exp(-t / 0.5) * (1 + 0.6 * np.sin(2 * np.pi * 5 * t)) / 1.6
    gong = 0.5 * np.sin(2 * np.pi * 180 * t) * np.minimum(1, 0.1 + t / 0.5) * np.exp(-t / 1.0)
    for name, sound in (("drum", drum), ("gong", gong)):
        audio = room.copy()
        audio[9600:] += sound[:, None]
        assert len(samples.hits(audio)) <= 1, name


def test_other_sample_rates_are_converted_at_the_right_pitch(put):
    put("high", tone(0.5, 1000, rate=96000), rate=96000, split=False)
    sample = decode(samples.read("high")[1])
    assert sample.rate == RATE and len(sample.samples) == 24000 and abs(hertz(sample.samples) - 1000) < 1


def test_the_library_records_rights_and_finds_words(put):
    put("SmallDoorSlam", tone(0.3), license="cc0 1.0", tags=["wood"], split=False)
    put("engine", tone(0.4, 90), license="CC-BY-NC 4.0", split=False)
    library = samples.load()
    origin = library["small_door_slam"]["origin"]
    assert origin["license"] == "CC0-1.0" and origin["maker"] == "Somebody" and origin["page"] and len(origin["sha256"]) == 64
    assert [n for n, _ in samples.search("doors wood")] == ["small_door_slam"]
    assert samples.search("glass") == [] and [n for n, _ in samples.search("", free=True)] == ["small_door_slam"]
    assert put("again", tone(0.3), split=False)["skipped"][0]["reason"] == "It is already in the library."


@pytest.mark.parametrize("text", ["CC0 but not for games", "CC-BY 4.0", "Royalty free", "unknown", "not CC0", "public domain?"])
def test_only_licenses_without_conditions_count_as_free(text):
    assert samples.license_name(text) not in samples.FREE


def test_a_source_must_have_a_maker_and_a_page(put):
    for about in ({"maker": " "}, {"page": ""}):
        with pytest.raises(DawError, match="Say w"):
            put("x", tone(0.2), **about)
    assert put("x", tone(0.2), license="mine", page="")["free"]


def test_broken_files_are_named_and_the_rest_is_kept(tmp_path):
    folder = tmp_path / "pack"
    folder.mkdir()
    (folder / "good.wav").write_bytes(encode(tone(0.2), RATE))
    (folder / "bad.wav").write_bytes(b"RIFF....not audio")
    (folder / "silent.wav").write_bytes(encode(tone(0.2, level=0), RATE))
    done = samples.add(folder, license="cc0", maker="M", page="p")
    assert done["added"] == ["good"] and {s["file"] for s in done["skipped"]} == {"bad.wav", "silent.wav"}


# Projects and export

@pytest.fixture
def door(daw, tmp_path, put):
    put("thump", shots(1, seed=4, spread=1)[0], split=True)
    put("creak", tone(0.8, 500, 0.2), split=False)
    root = tmp_path / "doors"
    assert daw("fx", "init", root)[0] == 0
    return root


def test_a_sound_has_its_exact_length_starts_at_once_and_ends_without_a_click(daw, door):
    daw("fx", "add", door, "door_slam", "--sample", "thump", "--layer", "attack", "--at", "0.25", "--gain", "14")
    daw("fx", "add", door, "door_slam", "--sample", "creak", "--layer", "tail", "--at", "0.3", "--filter", "low:4000:300", "--pan=-0.5:0.5")
    for seconds, channels in ((0.35, 1), (2.5, 2)):
        daw("fx", "sound", door, "door_slam", "--seconds", seconds, "--channels", channels)
        code, out = daw("fx", "export", door, "door_slam")
        assert code == 0, out
        made = out["result"]["sounds"][0]
        audio = decode((Path(out["result"]["folder"]) / "door_slam.wav").read_bytes())
        assert len(audio.samples) == round(seconds * RATE) == made["frames"] and audio.channels == channels
        loud = np.abs(audio.samples).max(1)
        assert np.argmax(loud > loud.max() * 0.05) < RATE // 200  # within 5 ms
        assert loud[0] == 0 and loud[-1] < 1e-4 and loud[-24:].max() < 0.01
        assert meter.true_peak(audio.samples.astype(float)) <= -0.99
    listed = json.loads((Path(out["result"]["folder"]) / "sources.json").read_text("utf-8"))["sounds"][0]["sources"]
    assert {o["license"] for o in listed.values()} == {"CC0-1.0"} and len(listed) == 2


def test_changes_land_on_exact_samples_and_repeat_exactly(daw, door):
    daw("fx", "add", door, "a", "--sample", "creak", "--layer", "one")
    daw("fx", "add", door, "a", "--sample", "creak", "--layer", "two", "--at", "0.5", "--from", "0.1", "--length", "0.2", "--reverse")
    project = fx.FxProject.open(door)
    first, _ = fx.render(project, "a")
    assert np.array_equal(first, fx.render(project, "a")[0])
    source = decode(samples.read("creak")[1]).samples.astype(float)
    expected = source.copy()
    expected[24000:33600] += source[4800:14400][::-1]
    assert np.abs(first[1000:30000] - expected[1000:30000]).max() < 1e-9


def test_conditions_block_the_export_but_a_muted_layer_does_not(daw, door, put):
    put("borrowed", tone(0.3, 700), license="CC-BY 4.0", split=False)
    daw("fx", "add", door, "x", "--sample", "borrowed", "--layer", "bad")
    code, out = daw("fx", "export", door)
    assert code == 4 and out["error"]["code"] == "rights_unclear" and not list((door / "renders").iterdir())
    daw("fx", "add", door, "x", "--sample", "thump")
    daw("fx", "set", door, "x", "bad", "--mute")
    assert daw("fx", "export", door)[0] == 0


def test_undo_show_and_drop(daw, door):
    daw("fx", "add", door, "x", "--sample", "thump", "--layer", "body")
    daw("fx", "set", door, "x", "body", "--speed", "0.5")
    assert daw("fx", "undo", door)[1]["result"]["action"] == "Undid: Change body of x"
    assert "speed" not in daw("fx", "show", door, "x")[1]["result"]["sounds"]["x"]["layers"][0]
    assert daw("fx", "drop", door, "x")[0] == 0 and fx.FxProject.open(door).song["assets"] == {}


def test_songs_and_effects_are_not_mixed_up(daw, door, tmp_path):
    assert daw("inspect", door)[1]["error"]["code"] == "project_missing"
    daw("init", tmp_path / "song")
    assert daw("fx", "show", tmp_path / "song")[1]["error"]["code"] == "project_missing"


@pytest.mark.parametrize("change", [["--filter", "band:300"], ["--filter", "low:abc"], ["--from", "900"], ["--pan", "4"],
                                    ["--envelope", "1:0", "0.5:0"], ["--speed", "0"], ["--gain", "nan"]])
def test_impossible_settings_are_refused(daw, door, change):
    daw("fx", "add", door, "x", "--sample", "thump", "--layer", "body")
    code, _ = daw("fx", "set", door, "x", "body", *change)
    assert code == 3 and fx.FxProject.open(door).head["revision"] == 2


def test_a_backup_of_effects_is_complete(door, daw, tmp_path):
    daw("fx", "add", door, "x", "--sample", "thump")
    copied = fx.FxProject.open(fx.FxProject.open(door).backup(tmp_path / "copy"))
    assert fx.render(copied, "x")[1]["frames"]

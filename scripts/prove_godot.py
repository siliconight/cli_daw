"""Proof that a game's audio works in Godot while the game runs.

Takes the audio folder of one game, made twice: with small files and with WAV files. Builds a real Godot game from each, lets it play
everything through game_audio.gd, records what Godot puts out, and compares that with the WAV files. Nothing is sent to the speakers.

  python scripts/prove_godot.py SMALL_FOLDER WAV_FOLDER GODOT.exe NEW_FOLDER [--templates FOLDER]

With the folder of Godot's export templates it builds a finished Windows game. Without them, Godot itself runs the packed game.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from cli_daw import meter  # noqa: E402
from cli_daw.wavefile import decode, loops  # noqa: E402

GAME = '''extends Node
var out := OS.get_environment("PROOF_OUT")
var facts := {"files": {}, "live": {}, "songs": {}}

func files(dir: String) -> Array:
	var found: Array = []
	for f in ResourceLoader.list_directory(dir):
		if f.ends_with("/"): found.append_array(files(dir.path_join(f.trim_suffix("/"))))
		elif f.get_extension() in ["ogg", "wav"]: found.append(dir.path_join(f))
	return found

func bus(title: String) -> AudioEffectRecord:
	AudioServer.add_bus()
	var n := AudioServer.bus_count - 1
	AudioServer.set_bus_name(n, title)
	var tape := AudioEffectRecord.new()
	AudioServer.add_bus_effect(n, tape)
	return tape

# What a player node gets out of each file, once through and four seconds more for a loop.
func read_all() -> void:
	for path: String in files("res://audio"):
		var t0 := Time.get_ticks_usec()
		var s: AudioStream = load(path)
		var t1 := Time.get_ticks_usec()
		var repeats: bool = s.loop if s is AudioStreamOggVorbis else s.loop_mode != 0
		var p := s.instantiate_playback()
		p.start(0.0)
		var want := int((s.get_length() + (4.0 if repeats else 0.5)) * AudioServer.get_mix_rate())
		var all := PackedByteArray()
		var spent := 0
		var frames := 0
		while frames < want and p.is_playing():
			var a := Time.get_ticks_usec()
			var got := p.mix_audio(1.0, mini(512, want - frames))
			spent += Time.get_ticks_usec() - a
			frames += got.size()
			all.append_array(got.to_byte_array())
		var title: String = path.get_file().get_basename()
		var f := FileAccess.open(out.path_join(title + ".f32"), FileAccess.WRITE)
		f.store_buffer(all)
		f.close()
		facts.files[title] = {"length": s.get_length(), "loop": repeats, "frames": frames, "load_ms": (t1 - t0) / 1000.0, "decode_ms": spent / 1000.0}

func _ready() -> void:
	facts.engine = Engine.get_version_info().string
	facts.finished_game = OS.has_feature("template")
	facts.mix_rate = AudioServer.get_mix_rate()
	read_all()
	# Every sound of the game, by name, all of them at once.
	var longest := 0.0
	var playing := {}
	for world: String in GameAudio.SOUNDS:
		for kind: String in GameAudio.SOUNDS[world]:
			playing[world + "/" + kind] = GameAudio.sound(world, kind)
	# Every variation, straight from its file, to see whether it stops or goes on.
	var alone := {}
	for path: String in files("res://audio/sounds"):
		var p := AudioStreamPlayer.new()
		p.stream = load(path)
		longest = maxf(longest, p.stream.get_length())
		add_child(p)
		p.play()
		alone[path.get_file().get_basename()] = p
	# The end of every song, and what follows it, on a bus of its own.
	var tapes := {}
	for path: String in files("res://audio/music"):
		var title: String = path.get_file().get_basename()
		var tape := bus(title)
		var p := AudioStreamPlayer.new()
		p.stream = load(path)
		p.bus = title
		add_child(p)
		tape.set_recording_active(true)
		var repeats: bool = p.stream.loop if p.stream is AudioStreamOggVorbis else p.stream.loop_mode != 0
		p.play(p.stream.get_length() - (1.5 if repeats else 6.0))  # a song that ends has almost faded out by then
		tapes[title] = [tape, p]
	# A change from battle to calm music, asked for in the middle of a bar.
	var tape := bus("change")
	GameAudio.music_bus = &"change"
	var world := ""
	for w: String in GameAudio.MUSIC:
		if GameAudio.MUSIC[w].has("battle") and GameAudio.MUSIC[w].has("explore"): world = w
	tape.set_recording_active(true)
	GameAudio.music(world, "battle")
	var began := Time.get_ticks_msec()
	while Time.get_ticks_msec() - began < 1000:  # a timer would count the busy moment before it too
		await get_tree().process_frame
	var clips: AudioStreamInteractive = GameAudio._player.stream
	facts.change = {"world": world}
	var since := Time.get_ticks_msec()
	GameAudio.music(world, "explore")
	while clips.get_clip_name(GameAudio._player.get_stream_playback().get_current_clip_index()) != &"explore" and Time.get_ticks_msec() - since < 15000:
		await get_tree().process_frame
	facts.change.waited = (Time.get_ticks_msec() - since) / 1000.0
	facts.change.now = clips.get_clip_name(GameAudio._player.get_stream_playback().get_current_clip_index())
	while Time.get_ticks_msec() - since < 9000:
		await get_tree().process_frame
	tape.set_recording_active(false)
	tape.get_recording().save_to_wav(out.path_join("change.wav"))
	for title: String in tapes:
		tapes[title][0].set_recording_active(false)
		tapes[title][0].get_recording().save_to_wav(out.path_join("end_" + title + ".wav"))
		facts.songs[title] = tapes[title][1].playing
	await get_tree().create_timer(maxf(0.1, longest + 1.0 - (Time.get_ticks_msec() - since) / 1000.0 - 1.0)).timeout
	for title: String in alone: facts.live[title] = alone[title].playing
	facts.by_name = {}
	for title: String in playing: facts.by_name[title] = is_instance_valid(playing[title]) and playing[title].playing
	var j := FileAccess.open(out.path_join("facts.json"), FileAccess.WRITE)
	j.store_string(JSON.stringify(facts))
	j.close()
	print("ALL DONE")
	get_tree().quit()
'''
PROJECT = 'config_version=5\n[application]\nconfig/name="CLI DAW proof"\nrun/main_scene="res://main.tscn"\n[autoload]\nGameAudio="*res://audio/game_audio.gd"\n[rendering]\nrenderer/rendering_method="gl_compatibility"\ntextures/vram_compression/import_s3tc_bptc=true\n'
SCENE = '[gd_scene load_steps=2 format=3]\n[ext_resource type="Script" path="res://main.gd" id="1"]\n[node name="Main" type="Node"]\nscript = ExtResource("1")\n'
PRESET = '[preset.0]\n\nname="Windows"\nplatform="Windows Desktop"\nrunnable=true\nexport_filter="all_resources"\ninclude_filter=""\nexclude_filter=""\nexport_path=""\nscript_export_mode=2\n\n[preset.0.options]\n\nbinary_format/embed_pck=false\nbinary_format/architecture="x86_64"\n'


def build_and_play(kind: str, audio: Path, godot: Path, out: Path, finished: bool) -> dict:
    """Make the game from one folder, start it, and give what it noted down."""
    project, built, noted = out / f"project-{kind}", out / f"game-{kind}", out / f"output-{kind}"
    shutil.copytree(audio, project / "audio")
    built.mkdir()
    noted.mkdir()
    for name, text in (("project.godot", PROJECT), ("main.tscn", SCENE), ("main.gd", GAME), ("export_presets.cfg", PRESET)):
        (project / name).write_text(text, encoding="utf-8", newline="\n")
    home = {**os.environ, "APPDATA": str(out / f"appdata-{kind}"), "PROOF_OUT": noted.as_posix()}  # Godot's own settings stay untouched, and the two builds never meet
    errors = []

    def run(*command: object, at: Path = project) -> str:
        done = subprocess.run([str(c) for c in command], cwd=at, env=home, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=400)
        errors.extend(line for line in (done.stdout + done.stderr).splitlines() if line.lstrip().startswith(("ERROR", "SCRIPT ERROR", "WARNING", "USER")))
        return done.stdout

    run(godot, "--headless", "--path", project, "--import")
    run(godot, "--headless", "--path", project, "--export-release" if finished else "--export-pack", "Windows", built / ("game.exe" if finished else "game.pck"))
    start = [built / "game.exe"] if finished else [godot, "--main-pack", built / "game.pck"]
    said = run(*start, "--headless", at=built)
    if "ALL DONE" not in said:
        raise SystemExit(f"The game with {kind} files did not finish.\n" + "\n".join(errors[:20]))
    return {**json.loads((noted / "facts.json").read_text(encoding="utf-8")), "errors": errors,
            "audio_mb": sum(p.stat().st_size for p in audio.rglob("*") if p.suffix in (".ogg", ".wav")) / 1e6, "pck_mb": (built / "game.pck").stat().st_size / 1e6}


def at_rate(x: np.ndarray, old: int, new: int) -> np.ndarray:
    """The same sound at another sample rate, exact to the last frequency."""
    n = len(x) + old // 10
    n += -n % old
    f = np.fft.rfft(np.pad(x, ((0, n - len(x)), (0, 0))), axis=0)
    m = n // old * new
    return (np.fft.irfft(f[:m // 2 + 1], m, axis=0) * m / n)[:int(np.ceil(len(x) * new / old))]


def shift(a: np.ndarray, b: np.ndarray, most: int) -> tuple[int, float]:
    """How many samples b comes after a, and how alike they are then (1 is the same)."""
    n = min(len(a), len(b), 441000)
    a, b = a[:n].sum(1), b[:n].sum(1)
    k = 1 << (2 * n - 1).bit_length()
    c = np.fft.irfft(np.fft.rfft(b, k) * np.conj(np.fft.rfft(a, k)), k)
    c = np.r_[c[-most:], c[:most]]
    at = int(c.argmax())
    lag = at - most
    x, y = (a[:n - lag], b[lag:]) if lag >= 0 else (a[-lag:], b[:n + lag])
    return lag, float(x @ y / np.sqrt((x @ x) * (y @ y) + 1e-20))


def level(x: np.ndarray) -> float:
    return 10 * np.log10(float((x**2).mean()) + 1e-12)


def check(name: str, wav: Path, kind: str, facts: dict, out: Path) -> dict:
    """One file: what Godot made of it, beside the original."""
    rate, seen, data = int(facts["mix_rate"]), facts["files"][name], wav.read_bytes()
    audio, noted = decode(data), out / f"output-{kind}"
    ref, raw = at_rate(audio.samples.astype(float), audio.rate, rate), np.fromfile(noted / f"{name}.f32", np.float32).reshape(-1, 2).astype(float)
    got = raw[:len(ref)]
    lag, same = shift(ref, got, 2000)
    long = len(ref) > rate
    tone = [abs(a - b) for a, b in zip(meter.bands(ref, rate), meter.bands(got, rate)) if a > -30] if long else [0.0]
    row = {"name": name, "song": wav.parent.name == "music", "should_loop": loops(data), "loops": seen["loop"], "length_ms": (seen["length"] - len(audio.samples) / audio.rate) * 1000,
           "lag_ms": lag / rate * 1000, "same": same, "level_db": level(got) - level(ref), "tone_db": max(tone, default=0.0), "peak": float(np.abs(raw).max()),
           "load_ms": seen["load_ms"], "core_percent": seen["decode_ms"] / (seen["frames"] / rate) / 10}
    if row["song"]:
        row["live_goes_on"] = facts["songs"][name]
        heard = decode((noted / f"end_{name}.wav").read_bytes()).samples.astype(float)
        turn = int((1.5 if row["loops"] else 6) * rate)
        follows = ref[:3 * rate] if row["should_loop"] else np.zeros((3 * rate, 2))
        late, alike = shift(np.vstack([ref[-turn:], follows]), heard[:turn + 3 * rate + rate], rate)
        row |= {"live_same": alike, "live_late_ms": late / rate * 1000}
        if row["should_loop"]:  # five milliseconds at a time around the turn: is there a hole that the song itself does not have?
            want, step = np.vstack([ref[-turn:], follows]), rate // 200
            mine = heard[late:] if late >= 0 else np.vstack([np.zeros((-late, 2)), heard])
            edges = range(turn - 20 * step, turn + 20 * step, step)
            row["hole_db"] = min(max(level(mine[i:i + step]), -60) - max(level(want[i:i + step]), -60) for i in edges)
            row["jump"] = float(np.abs(np.diff(mine[turn - 5:turn + 6], axis=0)).max() / (np.percentile(np.abs(np.diff(want, axis=0)), 99.9) + 1e-9))
    else:
        row["live_goes_on"] = facts["live"][name]
    return row


def change(facts: dict, audio: Path, wavs: dict[str, Path], noted: Path) -> dict:
    """Where in the recording the calm music starts, counted in bars of the battle music."""
    rate, world = int(facts["mix_rate"]), facts["change"]["world"]
    listed = audio / "assets.json"
    known = {a["simpleName"]: Path(a["filename"]).stem for a in json.loads(listed.read_text(encoding="utf-8"))["assets"]} if listed.exists() else {}
    title = {m: known.get(f"{world}_{m}", f"{world}_{m}") for m in ("battle", "explore")}
    battle, calm = (at_rate(decode(wavs[title[m]].read_bytes()).samples[:6 * 48000].astype(float), 48000, rate) for m in ("battle", "explore"))
    heard = decode((noted / "change.wav").read_bytes()).samples.astype(float)[:9 * rate]
    begin, _ = shift(battle[:rate // 2], heard[:rate], rate // 2)
    late = 2 * rate  # both are heard while they fade across, so the calm music is looked for from its third second on
    at, same = shift(np.vstack([calm[late:5 * rate], np.zeros((4 * rate, 2))]), heard, 8 * rate)
    told = audio / "music" / f"{title['battle']}.ogg.import"
    said = dict(line.split("=") for line in told.read_text(encoding="utf-8").splitlines() if "=" in line) if told.exists() else {}
    result = {**facts["change"], "seconds_after_start": round((at - late - begin) / rate, 3), "calm_same": round(same, 3)}
    if said:
        bar = 60 / float(said["bpm"]) * int(said["bar_beats"])
        result |= {"bar_seconds": round(bar, 3), "bars": round(result["seconds_after_start"] / bar, 3)}
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in ("small", "wav", "godot", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--templates", type=Path)
    o = parser.parse_args()
    out = o.out.resolve()
    out.mkdir(parents=True)
    for kind in ("small", "wav"):
        (out / f"appdata-{kind}").mkdir()
        if o.templates:
            shutil.copytree(o.templates, out / f"appdata-{kind}" / "Godot" / "export_templates" / o.templates.name)
    wavs = {p.stem: p for p in o.wav.rglob("*.wav")}
    with ThreadPoolExecutor(2) as pool:
        small, full = pool.map(lambda k: build_and_play(k, getattr(o, k).resolve(), o.godot.resolve(), out, bool(o.templates)), ("small", "wav"))
    bad, summary = [], {}
    for kind, facts in (("small", small), ("wav", full)):
        if set(facts["files"]) != set(wavs):
            bad.append(f"{kind}: not every file is in the game")
        with ThreadPoolExecutor(4) as pool:
            rows = list(pool.map(lambda n: check(n, wavs[n], kind, facts, out), sorted(wavs)))
        for r in rows:
            wrong = [text for ok, text in ((r["loops"] == r["should_loop"], "its loop setting is wrong"), (r["live_goes_on"] == r["should_loop"], "in the game it stops or goes on when it should not"),
                                           (abs(r["length_ms"]) < 0.1, "its length changed"), (abs(r["lag_ms"]) < 1, "it starts late"), (abs(r["level_db"]) < 1.5, "its level changed"),
                                           (r["tone_db"] < 3, "its tone changed"), (r["same"] > 0.9, "it sounds different"), (r.get("live_same", 1) > 0.95, "the recording of the game differs"),
                                           (r.get("jump", 0) < 1.5, "it clicks where it repeats"), (r.get("hole_db", 0) > -9, "there is a gap where it repeats")) if not ok]
            bad += [f"{kind}: {r['name']}: {w}" for w in wrong]
        facts["errors"] = [e for e in facts["errors"] if "at exit" not in e]  # the game is closed while music plays
        bad += [f"{kind}: {e}" for e in facts["errors"]]
        facts["change"] = change(facts, getattr(o, kind), wavs, out / f"output-{kind}")
        if "bars" in facts["change"] and abs(facts["change"]["bars"] - round(facts["change"]["bars"])) > 0.03:
            bad.append(f"{kind}: the music did not change on the bar")
        if facts["change"]["now"] != "explore":
            bad.append(f"{kind}: the music did not change")
        far = lambda key, some: max((abs(r[key]) for r in some if key in r), default=0.0)  # noqa: E731
        songs, sounds = [r for r in rows if r["song"]], [r for r in rows if not r["song"]]
        summary[kind] = {"engine": facts["engine"], "finished_game": facts["finished_game"], "files": len(rows), "loops": sum(r["loops"] for r in rows), "audio_mb": round(facts["audio_mb"], 1),
                         "pck_mb": round(facts["pck_mb"], 1), "change": facts["change"], "errors": len(facts["errors"]),
                         **{f"{which}_{key}": round(far(key, some), 3) for which, some in (("songs", songs), ("sounds", sounds)) for key in ("length_ms", "lag_ms", "level_db", "tone_db", "load_ms", "core_percent", "peak")},
                         **{f"{which}_least_same": round(min(r["same"] for r in some), 4) for which, some in (("songs", songs), ("sounds", sounds))},
                         "live_least_same": round(min(r["live_same"] for r in songs), 4), "seam_worst_hole_db": round(min(r.get("hole_db", 0) for r in songs), 1), "seam_worst_jump": round(far("jump", songs), 2)}
        (out / f"rows-{kind}.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    summary["wrong"] = bad
    (out / "result.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()

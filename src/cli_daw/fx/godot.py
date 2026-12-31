"""Files for the Godot 4 game engine.

A WAV file that loops says so in the file, which Godot's own import setting "Detect from WAV" follows. Each family gets
one resource that plays a different sound each time.
"""

from __future__ import annotations

import json


def randomizer(files: list[str]) -> str:
    """An AudioStreamRandomizer. Its own default is to play at random without repeating the last one."""
    lines = [f'[gd_resource type="AudioStreamRandomizer" load_steps={len(files) + 1} format=3]', ""]
    lines += [f'[ext_resource type="AudioStream" path={json.dumps(file)} id="{n}"]' for n, file in enumerate(files, 1)]
    lines += ["", "[resource]", f"streams_count = {len(files)}"]
    for n in range(len(files)):
        lines += [f'stream_{n}/stream = ExtResource("{n + 1}")', f"stream_{n}/weight = 1.0"]
    return "\n".join(lines) + "\n"


def resources(families: dict[str, list[str]]) -> dict[str, str]:
    """File names and their text, for families of two or more."""
    return {f"{name}.tres": randomizer(files) for name, files in families.items() if len(files) > 1}


def imports(loops: list[str]) -> dict[str, str]:
    """An OGG file cannot say that it loops, so Godot gets its import setting in a file beside each one."""
    return {f"{name}.ogg.import": '[remap]\n\nimporter="oggvorbisstr"\ntype="AudioStreamOggVorbis"\n\n[params]\n\nloop=true\nloop_offset=0\n' for name in loops}


GUIDE = """Copy this folder anywhere into your Godot 4 project.

- Give a .tres file to an AudioStreamPlayer, AudioStreamPlayer2D or AudioStreamPlayer3D. It plays another variation each time.
- Give a single .wav file to a player for a sound that has no variations.
- A sound with a trigger click or a whoosh in front starts before the blow. "hit_seconds" in sources.json says how long before, and it is the same for all
  versions of one sound. Start the sound that much earlier than the hit, or ask for one without it when the player must hear it at once.
- Loops repeat by themselves: keep the import setting "Loop Mode" on "Detect From WAV".
- Godot makes WAV files smaller when it imports them, at a small cost in quality. For the exact sound, set "Compress > Mode" to "PCM (Uncompressed)" and import again.
- Mono files are for sounds with a place in the world. Stereo files are for backgrounds and menus.
- sources.json lists who made every recording that was used, and its license. No credit is required.
"""

SMALL_GUIDE = """Copy this folder anywhere into your Godot 4 project. It holds smaller copies of the WAV files in the folder above.

- Give a .tres file to an AudioStreamPlayer, AudioStreamPlayer2D or AudioStreamPlayer3D. It plays another variation each time.
- Copy the .import files too: they tell Godot which sounds loop.
- For a sound that plays very often at the same time, the WAV files cost the game less work.
- sources.json in the folder above lists who made every recording that was used, and its license. No credit is required.
"""


def ogg_import(loop: bool, bpm: float = 0, beats: int = 0, bar: int = 4) -> str:
    """Import settings for one OGG file. With its tempo, Godot can change from one piece to another on the bar."""
    return (f'[remap]\n\nimporter="oggvorbisstr"\ntype="AudioStreamOggVorbis"\n\n[params]\n\nloop={"true" if loop else "false"}\nloop_offset=0\n'
            f"bpm={bpm:g}\nbeat_count={beats}\nbar_beats={bar}\n")


def interactive(clips: dict[str, str]) -> str:
    """An AudioStreamInteractive: pieces that take turns. The next one starts from its beginning on the next bar, and they fade across."""
    lines = [f'[gd_resource type="AudioStreamInteractive" load_steps={len(clips) + 1} format=3]', ""]
    lines += [f'[ext_resource type="AudioStream" path={json.dumps(file)} id="{n}"]' for n, file in enumerate(clips.values(), 1)]
    lines += ["", "[resource]", f"clip_count = {len(clips)}"]
    for n, name in enumerate(clips):
        lines += [f"clip_{n}/name = &{json.dumps(name)}", f'clip_{n}/stream = ExtResource("{n + 1}")', f"clip_{n}/auto_advance = 0"]
    lines += ["_transitions = {", 'Vector2i(-1, -1): {', '"fade_beats": 2.0,', '"fade_mode": 3,', '"from_time": 2,', '"to_time": 1', "}", "}"]
    return "\n".join(lines) + "\n"


_PLAYER = '''extends Node
## All music and sounds of the game. Add this file under Project Settings > Globals > Autoload, with the name GameAudio. Then:
##
##   GameAudio.music("game", "menu")             any piece from the list MUSIC
##   GameAudio.music("medieval", "explore")
##   GameAudio.music("medieval", "battle")       changes on the next bar when the world stays the same (at once with WAV files)
##   GameAudio.sound("medieval", "sword")        another variation each time
##   GameAudio.sound("medieval", "sword", node)  at the place of a 2D or 3D node
##   GameAudio.stop_music()

const MUSIC := @MUSIC@
const SOUNDS := @SOUNDS@

## Give these the names of your own audio buses, if you have them.
@export var music_bus := &"Master"
@export var sound_bus := &"Master"

var _here: String = get_script().resource_path.get_base_dir()
var _player: AudioStreamPlayer
var _world := ""


func music(world: String, piece: String) -> void:
	if not MUSIC.has(world) or not MUSIC[world].has(piece):
		push_warning("GameAudio has no music called %s, %s." % [world, piece])
		return
	if _player and _world == world and _player.stream is AudioStreamInteractive and _player.playing:
		var clips := _player.stream as AudioStreamInteractive
		for i in clips.clip_count:
			if clips.get_clip_name(i) == StringName(piece):
				(_player.get_stream_playback() as AudioStreamPlaybackInteractive).switch_to_clip(i)
				return
	stop_music()
	var file: String = MUSIC[world][piece]
	_player = AudioStreamPlayer.new()
	_player.bus = music_bus
	_player.process_mode = Node.PROCESS_MODE_ALWAYS
	add_child(_player)
	_world = world
	var stream: AudioStream = load(_here.path_join("music").path_join(file))
	if stream is AudioStreamInteractive:
		stream = stream.duplicate()
		for i in stream.clip_count:
			if stream.get_clip_name(i) == StringName(piece):
				stream.initial_clip = i
	_player.stream = stream
	_player.play()


func stop_music(seconds := 1.0) -> void:
	if not _player:
		return
	var old := _player
	_player = null
	_world = ""
	var fade := create_tween()
	fade.tween_property(old, "volume_db", -60.0, seconds)
	fade.tween_callback(old.queue_free)


## The sound itself, for a player of your own.
func stream(world: String, name: String) -> AudioStream:
	if not SOUNDS.has(world) or not SOUNDS[world].has(name):
		push_warning("GameAudio has no sound called %s, %s." % [world, name])
		return null
	return load(_here.path_join("sounds").path_join(world).path_join(SOUNDS[world][name]))


## Plays a sound once. Returns its player, so that a loop can be stopped with queue_free().
func sound(world: String, name: String, at: Node = null) -> Node:
	var what := stream(world, name)
	if not what:
		return null
	var player: Node = AudioStreamPlayer3D.new() if at is Node3D else AudioStreamPlayer2D.new() if at is Node2D else AudioStreamPlayer.new()
	player.stream = what
	player.bus = sound_bus
	(at if at is Node3D or at is Node2D else self).add_child(player)
	player.finished.connect(player.queue_free)
	player.play()
	return player
'''


def player(files: list[dict[str, object]], families: dict[str, dict[str, list[str]]], names: dict[str, str],
           lists: dict[tuple[str, str], str], scores: dict[str, str]) -> str:
    """A small script that plays everything by name."""
    music: dict[str, dict[str, str]] = {}
    for f in files:
        if f["kind"] == "music":
            one = f["world"] == "game" or not f["loop"]
            music.setdefault(str(f["world"]), {})[str(f["moment"])] = str(f["name"]) if one else scores[str(f["world"])]
    sounds = {w: {family: lists[w, family] if len(stems) > 1 else names[stems[0]] for family, stems in kinds.items()} for w, kinds in families.items()}
    return _PLAYER.replace("@MUSIC@", json.dumps(music, indent="\t")).replace("@SOUNDS@", json.dumps(sounds, indent="\t"))


NAMES_GUIDE = """
How the files are named
  Category_Source_Action_Details_World_Variant, such as SFX_Sword_Swing_Medieval_01
- SFX effects, FOL footsteps and movement, UI menus, AMB backgrounds, MUS music, VO voices. "Loop" is only on files that repeat.
- 01, 02 and so on are variations of one sound. The .tres with the same name and no number plays another one each time.
- assets.json lists every file with an id that stays the same, how to play it, and its rights sheet.
- In your code, use the short names in game_audio.gd. They stay the same whatever the files are called.
"""


GAME_GUIDE = """Copy this whole folder into your Godot 4 project (4.3 or newer). For another engine, use the files in "music" and "sounds" as they are.

In Godot
1. Open Project > Project Settings > Globals > Autoload. Choose game_audio.gd, and name it GameAudio.
2. Write this anywhere in your game:
     GameAudio.music("game", "menu")
     GameAudio.music("medieval", "battle")
     GameAudio.sound("medieval", "sword")
   The start of game_audio.gd lists all the names.

What is in here
- music    One file for each piece. The .tres of a world holds its calm, battle and faction music, and changes between them on the bar.
  Only the small .ogg files can tell Godot their tempo. With WAV files the music changes at once, and still fades.
- The songs are set to levels that fit each other: battles are the loudest, calm music is a little quieter.
- sounds   One folder for each world, and "game" for the menus. A .tres plays another variation each time.
- .import  Copy these too: they tell Godot which files loop, and how fast the music is.
- RIGHTS.txt and the folder "rights" say where every sound came from. No credit is required.
"""

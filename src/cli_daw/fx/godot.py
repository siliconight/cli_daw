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

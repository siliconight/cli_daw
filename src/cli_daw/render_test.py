"""Renders a MIDI file through one real instrument and optional effects."""

from __future__ import annotations

import json
import platform
import shutil
from pathlib import Path
from typing import Any

from . import __version__, engine, midi, sfizz, surge
from .catalog import Catalog
from .errors import IO, DawError
from .files import check_new_output, promote, sha256, staging_name

MAX_SECONDS = 3600


def parse_parameters(items: list[str]) -> list[dict[str, Any]]:
    parsed = []
    for item in items:
        key, _, value = item.partition("=")
        try:
            number, ident = float(value), int(key)
        except ValueError:
            number, ident = -1.0, -1
        if not (0 <= number <= 1 and 0 <= ident < 2**32):
            raise DawError("invalid_parameter", f"'{item}' is not a valid setting.",
                           "Write ID=VALUE, with a value between 0 and 1.")
        parsed.append({"id": ident, "value": number})
    return parsed


def check_input(path: Path) -> None:
    if not path.is_file():
        raise DawError("state_missing", f"{path} cannot be read.", "Check the file name.")


def verify_wav(path: Path, frames: int, rate: int, sample_format: str) -> None:
    """Independently check the finished file against what was requested."""
    is_float = sample_format == "float32"
    header, sample_bytes = (58, 4) if is_float else (44, 3)
    data_bytes = frames * 2 * sample_bytes
    with path.open("rb") as f:
        head = f.read(header)

    def number(at: int, size: int) -> int:
        return int.from_bytes(head[at:at + size], "little")

    ok = (path.stat().st_size == header + data_bytes and head[:4] == b"RIFF"
          and head[8:16] == b"WAVEfmt " and number(4, 4) == header - 8 + data_bytes
          and number(20, 2) == (3 if is_float else 1) and number(22, 2) == 2
          and number(24, 4) == rate and number(34, 2) == sample_bytes * 8
          and head[-8:-4] == b"data" and number(header - 4, 4) == data_bytes)
    if not ok:
        raise DawError("invalid_output", "The rendered file failed its checks and was discarded.",
                       "Try again. If it repeats, check the disk.", IO)


def render(plugin: str, midi_file: Path, out: Path, *, effects: list[str] | None = None,
           seconds: float = 10.0, rate: int = 48000, block_size: int = 512,
           sample_format: str = "pcm24", parameters: list[str] | None = None,
           effect_parameters: list[str] | None = None, state: Path | None = None,
           save_state: Path | None = None, patch: Path | None = None,
           sfz: Path | None = None, sounds: Path | None = None) -> dict[str, Any]:
    if not 0 < seconds <= MAX_SECONDS:
        raise DawError("invalid_length", "The length must be between 0 and 3600 seconds.")
    frames = round(seconds * rate)
    out = out.absolute()
    manifest_path = out.with_name(out.name + ".json")
    outputs = [out, manifest_path] + ([save_state.absolute()] if save_state else [])
    if len(set(outputs)) != len(outputs):
        raise DawError("output_exists", "The audio and settings need different file names.")
    for target in outputs:
        check_new_output(target)

    song = midi.load(midi_file)
    catalog = Catalog()
    instrument = catalog.resolve(plugin)
    chain = [catalog.resolve(name) for name in effects or []]
    if effect_parameters and len(chain) != 1:
        raise DawError("invalid_parameter", "Effect settings need exactly one effect.")

    staged = {target: staging_name(target) for target in outputs}

    def spec(item: dict[str, Any], settings: list[str] | None) -> dict[str, Any]:
        return {"path": item["path"], "class_id": item["class_id"],
                "parameters": parse_parameters(settings or [])}

    if patch and (state or instrument["name"] != surge.PLUGIN_NAME):
        raise DawError("patch_invalid", "A patch file needs Surge XT, and cannot be combined with --state.")
    if sfz and (state or patch or instrument["name"] != sfizz.PLUGIN_NAME):
        raise DawError("sfz_invalid", "An SFZ file needs sfizz, and cannot be combined with --state or --patch.")
    sfz_settings = sfizz.sfz_state(sfz) if sfz else None
    shared = [sfizz.sound_folder(sounds or sfz.parent)] if sounds or sfz else []
    confined = all(item["confined"] for item in [instrument, *chain])
    main = spec(instrument, parameters)
    try:
        with engine.work_folder() as work:
            # Plugins see only copies in the work folder, never the user's own files.
            if state:
                check_input(state)
                shutil.copyfile(state, work / "in.vstpreset")
                main["state"] = str(work / "in.vstpreset")
            if patch:
                (work / "in.state").write_bytes(surge.patch_state(patch))
                main["component_state"] = str(work / "in.state")
            if sfz_settings:
                (work / "in.state").write_bytes(sfz_settings)
                main["component_state"] = str(work / "in.state")
            if save_state:
                main["save_state"] = str(work / "out.vstpreset")
            report = engine.call("render", {
                "sample_rate": rate, "frames": frames, "block_size": block_size, "ppq": song["ppq"],
                "tempo": song["tempo"], "meter": song["meter"],
                "nodes": [{"id": instrument["name"], "instrument": main, "notes": song["notes"],
                           "controllers": song["controllers"],
                           "inserts": [spec(item, effect_parameters) for item in chain]}],
                "outputs": [{"node": instrument["name"], "path": str(work / "out.wav"),
                             "format": sample_format}],
            }, timeout=max(60.0, seconds * 10), work=work, confined=confined,
                readable=[Path(item["folder"]) for item in [instrument, *chain]] + shared)
            node = report["nodes"][instrument["name"]]
            result = {**report["outputs"][0], "frames": report["frames"], "sample_rate": rate, "channels": 2,
                      **{k: node[k] for k in ("notes_played", "unmapped_controllers", "settings")}}
            shutil.copyfile(work / "out.wav", staged[out])
            if save_state:
                shutil.copyfile(work / "out.vstpreset", staged[save_state.absolute()])
        verify_wav(staged[out], frames, rate, sample_format)

        warnings = []
        if result["silent"]:
            warnings.append("The result is completely silent.")
        if result["clipped_samples"]:
            warnings.append(f"{result['clipped_samples']} samples were too loud and were clipped.")
        if result["unmapped_controllers"]:
            numbers = ", ".join(map(str, result["unmapped_controllers"]))
            warnings.append(f"{instrument['name']} does not respond to MIDI controllers {numbers}.")
        if song["ignored"]:
            warnings.append(f"Ignored in the MIDI file: {', '.join(song['ignored'])}.")

        manifest = {
            "schema_version": 1, "kind": "render_test", "engine_version": __version__,
            "os": platform.platform(), "audio": {**result, "format": sample_format,
                                                 "block_size": block_size,
                                                 "sha256": sha256(staged[out])},
            "midi_sha256": sha256(midi_file),
            "state_sha256": sha256(state) if state else None,
            "patch": {"name": patch.stem, "sha256": sha256(patch)} if patch else None,
            "sfz": {"name": sfz.stem, "sha256": sha256(sfz)} if sfz else None,
            "plugins": [{k: v for k, v in item.items() if k not in ("path", "folder")} for item in [instrument, *chain]],
            "warnings": warnings,
        }
        with staged[manifest_path].open("x", encoding="utf-8", newline="\n") as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False)
        # The manifest goes last: a WAV without one is not a completed render.
        for target in sorted(outputs, key=lambda t: t == manifest_path):
            promote(staged[target], target)
    finally:
        for leftover in staged.values():
            leftover.unlink(missing_ok=True)
    return {"output": str(out), "manifest": str(manifest_path), "warnings": warnings, **result}

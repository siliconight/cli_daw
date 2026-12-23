"""OB-Xf patches: read from file, wrapped as the plugin's own state, and described for the sound library."""

import struct
from xml.etree import ElementTree

import pytest

from cli_daw import engine, obxf, sounds, uhe
from cli_daw.errors import DawError


def patch(license="CC0", body=None, **settings):
    values = {"Polyphony": "0.2258", "Unison": "0.0", "UnisonVoices": "0.2258", "license": license, "author": "A Maker", **settings}
    text = body or '<?xml version="1.0" ?><OB-Xf ob-xf_version="2025-11-14" ' + " ".join(f'{k}="{v}"' for k, v in values.items()) + "><VoiceMatrix/></OB-Xf>"
    chunk = b"VC2!" + struct.pack("<I", len(text)) + text.encode() + b"\0"
    head = b"CcnK\0\0\0\0FPCh\0\0\0\1OBXf\0\0\0\1\0\0\0\1" + b"Name".ljust(28, b"\0")
    return head + struct.pack(">I", len(chunk)) + chunk


def saved(tmp_path, data, name="Pads/Slow Glass.fxp"):
    file = tmp_path / name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(data)
    return file


def test_a_patch_becomes_the_plugins_own_state(tmp_path):
    state = uhe.patch_state(saved(tmp_path, patch()), "OB-Xf")
    assert state[:4] == b"VC2!" and struct.unpack("<I", state[4:8])[0] == len(state) - 9 and state[-1] == 0
    root = ElementTree.fromstring(state[8:-1])
    program = root.find("program")
    assert root.get("ob-xf_version") == program.get("ob-xf_version") == "2025-11-14"
    assert program.get("Polyphony") == "0.2258" and program.find("VoiceMatrix") is not None


@pytest.mark.parametrize("data", [b"", b"x" * 200, patch()[:90], patch(body="<Other/>"), patch(body='<!DOCTYPE a [<!ENTITY b "c">]><OB-Xf ob-xf_version="1"/>')])
def test_other_files_are_refused(tmp_path, data):
    with pytest.raises(DawError) as e:
        obxf.patch_state(saved(tmp_path, data))
    assert e.value.code == "patch_invalid"


def test_the_library_learns_what_a_patch_is_for(tmp_path):
    sound = sounds.describe(saved(tmp_path, patch()))
    assert sound["synth"] == "OB-Xf" and sound["roles"] == ["pad"] and sound["license"] == "CC0, by A Maker"
    assert {"analogue", "poly"} <= set(sound["tags"]) and not sounds.mono(sound)
    stacked = sounds.describe(saved(tmp_path, patch(Unison="1.0"), "Leads/Big.fxp"))
    assert stacked["roles"] == ["lead"] and sounds.mono(stacked)  # all eight voices on each note
    assert sounds.describe(saved(tmp_path, patch(), "General MIDI/Oboe.fxp"))["roles"] == []


def test_only_patches_given_to_everyone_are_used(tmp_path):
    assert sounds.describe(saved(tmp_path, patch(license="All rights reserved"))) is None


def test_a_confined_plugin_gets_folders_of_its_own(tmp_path):
    env = engine.worker_env(tmp_path, True)
    assert env["SYSTEMDRIVE"] == env["USERPROFILE"] == str(tmp_path)
    assert (tmp_path / "ProgramData").is_dir() and (tmp_path / "Documents").is_dir()

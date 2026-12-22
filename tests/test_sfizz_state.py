from pathlib import Path

import pytest

from cli_daw import sfizz
from cli_daw.errors import DawError


@pytest.mark.parametrize("folder", [Path(Path.home().anchor), Path.home(), Path.home().parent])
def test_broad_folders_are_never_shared(folder):
    with pytest.raises(DawError) as e:
        sfizz.sound_folder(folder)
    assert e.value.code == "folder_too_broad"


def test_only_sfz_files_are_accepted(tmp_path):
    (tmp_path / "a.txt").write_text("")
    for path in (tmp_path / "a.txt", tmp_path / "missing.sfz", tmp_path):
        with pytest.raises(DawError):
            sfizz.sfz_state(path)


def test_sfz_needs_sfizz(daw, approve, midi_file, tmp_path):
    approve("DawFixtureSynth")
    (tmp_path / "a.sfz").write_text("")
    code, out = daw("render-test", "--plugin", "DawFixtureSynth", "--midi", midi_file([]),
                    "--sfz", tmp_path / "a.sfz", "--out", tmp_path / "x.wav")
    assert code != 0 and out["error"]["code"] == "sfz_invalid"

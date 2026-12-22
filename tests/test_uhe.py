import struct

import pytest

from cli_daw import uhe
from cli_daw.errors import DawError

PRESET = b"/*@Meta\nAuthor:\n'Me'\n*/\n\n#AM=Podolski\r\n#Vers=10200\r\n#cm=main\r\nCcOp=100.00\r\n\0\0"


def test_the_two_state_layouts(tmp_path):
    path = tmp_path / "a.h2p"
    path.write_bytes(PRESET)
    data = uhe.patch_state(path, "Podolski")
    assert struct.unpack("<I", data[:4])[0] == len(data) - 4
    assert data[4:] == b"#AM=Podolski\n#Vers=10200\n#cm=main\nCcOp=100.00\n\0\0"
    path.write_bytes(PRESET.replace(b"Podolski", b"TyrellN6"))
    assert uhe.patch_state(path, "TyrellN6").startswith(b"#AM=TyrellN6\n")


@pytest.mark.parametrize("data", [b"", b"/* never closed\n#AM=Podolski", b"CcOp=1", b"#AM=Hive\nA=1", b"#AM=Podolski\n\0A=1"])
def test_other_files_are_refused(tmp_path, data):
    path = tmp_path / "a.h2p"
    path.write_bytes(data)
    with pytest.raises(DawError) as e:
        uhe.patch_state(path, "Podolski")
    assert e.value.code == "patch_invalid"


def test_other_plugins_have_no_patch_files(tmp_path):
    with pytest.raises(DawError):
        uhe.patch_state(tmp_path / "a.h2p", "DawFixtureSynth")

import struct
import xml.etree.ElementTree as ET

import pytest

from cli_daw import airwindows
from cli_daw.cli_project import parse_airwindows
from cli_daw.errors import DawError


def test_state_names_the_effect_and_its_settings():
    data = airwindows.effect_state("tube2", {"tube": 0.7})
    magic, size = struct.unpack("<II", data[:8])
    assert magic == 0x21324356 and size == len(data) - 9 and data[-1] == 0
    root = ET.fromstring(data[8:-1].decode())
    assert root.get("currentProcessorName") == "Tube2"
    assert [float(root.get(f"awp_{i}")) for i in range(3)] == [0.5, 0.7, 0.0]


def test_the_plates_are_known():
    for name in ("kPlateA", "kPlateB", "kPlateC", "kPlateD", "kPlate140", "kPlate240"):
        assert airwindows.settings_of(airwindows.effect_state(name, {"predelay": 0.2, "mix": 1.0}))[3:5] == [0.2, 1.0]


@pytest.mark.parametrize("text", ["Nope", "Tube2:warmth=0.5", "Tube2:tube=2", "Tube2:tube=nan", "Tube2:tube=x", "Tube2:tube"])
def test_unknown_names_and_values_are_refused(text):
    with pytest.raises(DawError):
        airwindows.effect_state(*parse_airwindows(text))

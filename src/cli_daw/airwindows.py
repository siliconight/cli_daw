"""Chooses an effect inside Airwindows Consolidated without opening its window.

The plugin holds hundreds of effects and saves the chosen one by name, as XML in JUCE's
binary wrapper. It ignores names it does not know, so only the effects listed here, whose
controls were checked against its source, are accepted.
"""

from __future__ import annotations

import re
import struct

from .errors import DawError

PLUGIN_NAME = "Airwindows Consolidated"
UNITY = 0.5011872053146362  # its input and output level controls at 0 dB
SLOTS = 10
# Every control runs from 0 to 1. The values here apply when a setting is left out.
EFFECTS: dict[str, dict[str, float]] = {
    "ButterComp2": {"compress": 0.3, "output": 0.5, "mix": 1.0},
    # A bus compressor. Threshold runs from -20 to 20 dB, ratio is 1 + 15 times its square, speed 1 to 100 ms (squared).
    "Logical4": {"threshold": 0.5, "ratio": 0.2, "speed": 0.19202, "makeup": 0.5, "mix": 1.0},
    "VariMu": {"intensity": 0.2, "speed": 0.3, "output": 1.0, "mix": 1.0},
    "Tube2": {"input": 0.5, "tube": 0.3},
    "Mackity": {"input": 0.1, "output": 1.0},
    "Baxandall2": {"treble": 0.5, "bass": 0.5},  # 0.5 is flat; 0 to 1 covers -24 to +24 dB
    # Gains at 0.5 are flat. The frequency controls are cubic: low mids, high mids, treble.
    "Parametric": {"treble-freq": 0.5, "treble": 0.5, "treble-reso": 0.5, "high-freq": 0.5, "high": 0.5,
                   "high-reso": 0.5, "low-freq": 0.5, "low": 0.5, "low-reso": 0.5, "mix": 1.0},
    "DeEss": {"intensity": 0.2, "limit": 0.5, "frequency": 0.5},
    "BlockParty": {"pound": 0.1, "mix": 1.0},
    "BiquadHiLo": {"highpass": 0.0, "lowpass": 0.0},  # 0 is off
    # Type 0 is a low-pass. Frequency is cubic, up to half the sample rate. Resonance 0.2854 is neutral.
    "BiquadTriple": {"type": 0.0, "frequency": 1.0, "resonance": 0.2854, "mix": 1.0},
    "StereoChorus": {"speed": 0.3, "depth": 0.3},
    "Wider": {"width": 0.5, "center": 0.5, "mix": 1.0},  # 0.5 leaves the width alone
    "Tremolo": {"speed": 0.5, "depth": 1.0},  # speed 0.735 is about 5.5 Hz
    "kWoodRoom": {"length": 0.5, "derez": 0.5, "filter": 0.25, "early": 0.5, "position": 0.75, "mix": 0.5},
    # Plates keep the dry sound whole up to mix 0.5 and only add to it. Predelay is squared, up to half a second.
    **{f"kPlate{n}": {"input": 1.0, "decay": 0.5, "lowcut": 1.0, "predelay": 0.0, "mix": 0.25} for n in "ABCD"},
    # The newer plates have no low cut. A lower derez is darker and larger.
    **{f"kPlate{n}": {"input": 1.0, "decay": 0.5, "derez": 1.0, "predelay": 0.0, "mix": 0.25} for n in ("140", "240")},
    "ToTape6": {"input": 0.5, "soften": 0.5, "head": 0.5, "flutter": 0.5, "output": 0.5, "mix": 1.0},  # 0.5 is 0 dB
    # A tape echo. Its speed is 1 + 25 times the 4th power of time; see production.echo. Regen is squared, and the
    # tone is a band around a frequency that is cubic. Mix 0.5 is all of the dry and all of the wet sound.
    "TapeDelay2": {"time": 1.0, "regen": 0.0, "frequency": 0.5, "resonance": 0.0, "flutter": 0.0, "mix": 1.0},
    "Pockey": {"rate": 0.0, "bits": 0.0, "mix": 1.0},  # an old sampler: higher is rougher
    "ADClip8": {"boost": 0.0, "ceiling": 0.883, "mode": 0.0},  # boost covers 0 to 18 dB
}


def effect_state(name: str, settings: dict[str, float] | None = None) -> bytes:
    known = {n.lower(): n for n in EFFECTS}
    if name.lower() not in known:
        raise DawError("effect_unknown", f"'{name}' is not an Airwindows effect this program knows.",
                       f"Choose from: {', '.join(EFFECTS)}.")
    name = known[name.lower()]
    values = dict(EFFECTS[name])
    for key, value in (settings or {}).items():
        if key not in values:
            raise DawError("parameter_unknown", f"{name} has no setting called '{key}'.",
                           f"Choose from: {', '.join(values)}.")
        if not 0 <= value <= 1:
            raise DawError("parameter_invalid", f"{name} {key} must be between 0 and 1.")
        values[key] = value
    slots = [*values.values(), *[0.0] * (SLOTS - len(values))]
    controls = " ".join(f'awp_{i}="{v:.6f}"' for i, v in enumerate(slots))
    xml = (f'<?xml version="1.0" encoding="UTF-8"?> <awconsolidated streamingVersion="8524" '
           f'currentProcessorName="{name}" {controls} inlev="{UNITY}" outlev="{UNITY}" monoBehaviour="0"/>').encode()
    return struct.pack("<II", 0x21324356, len(xml)) + xml + b"\0"


def settings_of(state: bytes) -> list[float]:
    """The control values inside a state this module made."""
    return [float(v) for _, v in sorted((int(i), v) for i, v in re.findall(r'awp_(\d+)="([\d.]+)"', state[8:-1].decode()))]

"""Write src/cli_daw/packs/measured.json: what was measured of the free sounds, so that a new user need not measure them again.

    python scripts/measured.py SOUNDS.json

Only sounds that the music setup installs are kept, and of those only CC0 sounds and our own instruments. Their files are written from the folder they are in, without the computer they were measured on.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# where a file lies, as found in its path, and the name of that place
PLACES = {"OB-Xf": ("Surge Synth Team/OB-Xf/Patches/", "ob-xf-patches"), "VCSE": ("cli_daw/instruments/", "instruments")}

sys.path.insert(0, str(ROOT / "src"))
from cli_daw import recorded, sounds  # noqa: E402

found = sounds.cc0(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
kept, reviewed = {}, {s["id"] for s in recorded.pack()["sources"]}
for digest, sound in found["sounds"].items():
    file = sound["file"].replace("\\", "/")
    if "recorded" in sound:
        if sound["recorded"].partition("/")[0] in reviewed:
            kept[digest] = {**sound, "file": f"recorded:{sound['recorded']}"}
    elif sound["synth"] in PLACES:
        mark, place = PLACES[sound["synth"]]
        if mark in file:
            kept[digest] = {**sound, "file": f"{place}:{file[file.index(mark):] if place != 'instruments' else Path(file).name}"}
text = json.dumps({"version": found["version"], "sounds": kept}, ensure_ascii=False, separators=(",", ":"))
assert ":\\\\" not in text and "Users" not in text
(ROOT / "src/cli_daw/packs/measured.json").write_text(text, encoding="utf-8", newline="\n")
print(len(kept), "of", len(found["sounds"]), f"{len(text) / 1e6:.1f} MB")

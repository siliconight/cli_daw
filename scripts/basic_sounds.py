"""Make the 200 basic sounds as small OGG files, for the package that users download.

    python scripts/basic_sounds.py [FOLDER]

They come from the tables in src/cli_daw/fx/basics.py and from nothing else. Pressor makes them small, which needs FFmpeg on this computer.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from dev import ROOT, WORK

sys.path.insert(0, str(ROOT / "src"))
from cli_daw import starter  # noqa: E402


def main() -> None:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else WORK / "basic-sounds"
    if target.exists():
        if not (target / starter.INDEX).is_file():
            sys.exit(f"{target} holds something else")
        shutil.rmtree(target)
    index = starter.build(target, WORK / "basic-sounds-pressed", say=lambda text: print(text, flush=True))
    size = sum(p.stat().st_size for p in target.rglob("*") if p.is_file())
    print(f"{len(index['sounds'])} sounds in {sum(len(s['files']) for s in index['sounds'])} files, {size / 1e6:.1f} MB: {target}")


if __name__ == "__main__":
    main()

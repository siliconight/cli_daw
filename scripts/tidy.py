"""Find work that nobody needs any more, and remove it when asked.

    python scripts/tidy.py            list what is stale; changes nothing
    python scripts/tidy.py --remove   delete the scratch folders and files in that list

Two places are looked at. The repository: files that nothing uses. The work folder (its place is written in `.workdir`): what tests and
trials left in `tmp`. Only things that are made by machine and can be made again are ever removed, and only when nobody touched them for
a day. Listening files in `renders` are only listed, with their size, because a person may still want to hear them.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# what tempfile, pytest and our own programs call their scratch folders, and what a trial leaves behind
MADE = re.compile(r"tmp[a-z0-9_]{8}(\.\w+)?|tmp[0-9a-z]{6}_\w+|pytest-of-.+|cli-daw-[a-z]+-[a-z0-9_]{8}|.+\.(log|mid|wav)")
SCRATCH = re.compile(r".*\.(wav|flac|ogg|mid|log|tmp|bak|orig|rej|zip|html|pkl)$|(^|/)(tmp|temp|scratch|old|backup)(/|$)", re.I)
ALLOWED = ("tests/fixtures/", "examples/")


def tracked(root: Path = ROOT) -> list[str]:
    out = subprocess.run(["git", "-C", str(root), "ls-files"], capture_output=True, text=True, encoding="utf-8", check=True).stdout
    return out.splitlines()


def leftovers(root: Path = ROOT, files: list[str] | None = None) -> list[str]:
    """Files in the repository that look like scratch work, or that nothing refers to."""
    files = files if files is not None else tracked(root)
    found = [f"{f}: looks like scratch work" for f in files if SCRATCH.match(f) and not f.startswith(ALLOWED)]
    texts = {f: (root / f).read_text(encoding="utf-8", errors="replace") for f in files
             if f.endswith((".py", ".md", ".toml", ".yml", ".cmd", ".json", ".txt")) and (root / f).is_file() and (root / f).stat().st_size < 2_000_000}
    for f in files:
        name = Path(f)
        if f.startswith("docs/") and name.suffix == ".md":
            used = any(name.name in t for other, t in texts.items() if other != f and other.endswith(".md"))
        elif f.startswith("src/cli_daw/pressor/"):  # another program, kept whole
            continue
        elif f.startswith("src/cli_daw/") and name.suffix == ".py" and not name.stem.startswith("__"):
            used = any(re.search(rf"\b{name.stem}\b", t) for other, t in texts.items() if other != f and other.endswith((".py", ".toml", ".cmd")))
        elif f.startswith("src/cli_daw/packs/"):
            used = any(re.search(rf"\b{re.escape(name.stem)}\b", t) for other, t in texts.items() if other != f and other.endswith(".py"))
        elif f.startswith("scripts/"):
            used = any(name.name in t for other, t in texts.items() if other != f)
        else:
            continue
        if not used:
            found.append(f"{f}: nothing refers to it")
    return found


def size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file() and not p.is_symlink())


def stale(work: Path, days: float, now: float | None = None) -> list[Path]:
    """Scratch that is old enough. A folder is as young as the youngest thing in it, and links are never followed."""
    limit = (now or time.time()) - days * 86400
    found = []
    for path in sorted((work / "tmp").glob("*")):
        if path.is_symlink() or path.is_junction() or not MADE.fullmatch(path.name):
            continue
        times = [path.stat().st_mtime] + ([p.lstat().st_mtime for p in path.rglob("*")] if path.is_dir() else [])
        if max(times) < limit:
            found.append(path)
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--remove", action="store_true", help="delete the stale scratch that is listed")
    parser.add_argument("--days", type=float, default=1, help="how long nobody may have touched it (default: 1)")
    args = parser.parse_args()
    found = leftovers()
    print("In the repository:", *(found or ["nothing is left over"]), sep="\n  ")
    place = ROOT / ".workdir"
    if place.is_file() and (work := Path(place.read_text(encoding="utf-8").strip())).is_dir():
        old = stale(work, args.days)
        print(f"Scratch in the work folder: {len(old)} things, {sum(map(size, old)) / 1e9:.1f} GB")
        for path in old if args.remove else ():
            shutil.rmtree(path, ignore_errors=True) if path.is_dir() else path.unlink(missing_ok=True)
        if args.remove:
            print(f"  removed {sum(not p.exists() for p in old)} of them")
    renders = [p for p in (ROOT / "renders").rglob("*") if p.is_file()] if (ROOT / "renders").is_dir() else []
    if renders:
        print(f"Listening files: {len(renders)}, {sum(p.stat().st_size for p in renders) / 1e9:.1f} GB. Delete what you have heard; none is needed by the program.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())

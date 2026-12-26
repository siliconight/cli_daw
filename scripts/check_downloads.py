"""Before a release: is every file that CLI DAW can download on a user's computer the reviewed one, and clean?

    python scripts/check_downloads.py ZIPS RECORDINGS

ZIPS holds the ZIP files of the packs, and RECORDINGS an installed library of recorded instruments. It downloads nothing. Each file must have
its SHA-256 and be what its name says, and then Microsoft Defender and, where it is installed, AVG scan all of them. Only when nothing is found,
the record is written that tests/test_downloads.py asks for. So a changed or added download cannot be released before it was scanned.
"""

from __future__ import annotations

import hashlib
import json
import re
import struct
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parents[1]
RECORD = ROOT / "docs" / "evidence" / "downloads.json"
PACKS = ROOT / "src" / "cli_daw"
DEFENDER, AVG = Path("C:/ProgramData/Microsoft/Windows Defender/Platform"), Path("C:/Program Files/AVG/Antivirus/ashCmd.exe")


def wanted() -> dict[str, tuple[str, int]]:
    """Every address that a user's computer can download from, with the SHA-256 and size of what must come back."""
    found = {}
    for path in sorted((PACKS / "packs").glob("*.json")):
        pack = json.loads(path.read_text(encoding="utf-8"))
        for entry in pack.get("entries", []) if isinstance(pack, dict) else []:
            found[entry["artifact"]["url"]] = (entry["artifact"]["sha256"], entry["artifact"]["size"])
    for source in json.loads((PACKS / "recorded" / "pack.json").read_text(encoding="utf-8"))["sources"]:
        for name, size, digest in source["files"]:
            found[f"{source['repo']}/{source['commit']}/{source['id']}/{name}"] = (digest, size)
    return found


def summary(files: dict[str, tuple[str, int]]) -> str:
    return hashlib.sha256(json.dumps(sorted(files.items())).encode()).hexdigest()


def odd(name: str, data: bytes) -> str | None:
    """Why a recording or a text is not what its name says."""
    kind = Path(name).suffix.lower()
    if b"This program cannot be run in DOS mode" in data:
        return "holds a program"
    if kind == ".wav":
        if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
            return "is no WAV file"
        return "goes on after its end" if len(data) - 8 - struct.unpack("<I", data[4:8])[0] > 1 else None
    if kind == ".flac":
        return None if data[:4] == b"fLaC" else "is no FLAC file"
    return "is no text" if b"\0" in data else None


def scan(folder: Path) -> list[str]:
    """What scanned the folder. Ends the program if anything was found. Nothing is removed."""
    used = []
    programs = sorted(DEFENDER.glob("[0-9]*/MpCmdRun.exe"), key=lambda p: [int(n) for n in re.findall(r"\d+", p.parent.name)])
    if programs:
        done = subprocess.run([programs[-1], "-Scan", "-ScanType", "3", "-File", folder, "-DisableRemediation"], capture_output=True, text=True)
        if done.returncode or "found no threats" not in done.stdout:
            sys.exit(f"Microsoft Defender on {folder}:\n{done.stdout}{done.stderr}")
        used.append("Microsoft Defender")
    if AVG.is_file():
        text = subprocess.run([AVG, folder, "/a", "/c", "/t=A", "/_"], capture_output=True, text=True, errors="replace").stdout
        if not re.search(r"infected files: 0\b", text) or not re.search(r"scanned files: [1-9]", text):
            sys.exit(f"AVG on {folder}:\n" + "\n".join(line for line in text.splitlines() if not line.endswith("OK")))
        used.append("AVG, database " + re.search(r"Virus database: (\S+?),", text)[1])  # type: ignore[index]
    return used or sys.exit("There is no virus scanner to use.")


def main() -> None:
    zips, recordings = Path(sys.argv[1]), Path(sys.argv[2])
    files = wanted()

    def problem(item: tuple[str, tuple[str, int]]) -> str | None:
        name, (digest, size) = item
        path = zips / name.rsplit("/", 1)[-1] if name.startswith("https:") else recordings / name.split("/", 3)[3]
        if not path.is_file():
            return f"{path} is missing"
        data = path.read_bytes()
        if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
            return f"{path} is not the reviewed file"
        why = None if name.startswith("https:") else odd(name, data)
        return f"{path} {why}" if why else None
    with ThreadPoolExecutor(4) as pool:
        problems = [p for p in pool.map(problem, files.items()) if p]
    if problems:
        sys.exit("\n".join(problems[:20]))
    with ThreadPoolExecutor(2) as pool:
        used = list(pool.map(scan, (zips, recordings)))
    record = {"checked": date.today().isoformat(), "files": len(files), "bytes": sum(size for _, size in files.values()), "scanned_with": used[0],
              "found": "nothing", "list_sha256": summary(files)}
    RECORD.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(record, indent=1))


if __name__ == "__main__":
    main()

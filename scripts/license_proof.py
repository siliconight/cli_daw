"""Keep a dated copy of every license page that the default sounds rely on, and notice when one changes.

    python scripts/license_proof.py FOLDER

Run it before each release. FOLDER gets a new subfolder for today, with every page and a list of fingerprints. The copies hold other
people's words, so they stay with the project's owner and are not part of the package or the repository.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from cli_daw import bootstrap, recorded, rights  # noqa: E402


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html,application/vnd.github.raw+json,*/*"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read(5_000_000)


def wanted() -> list[tuple[str, str, str]]:
    """Name, address, and what the text must still say."""
    pages = []
    for page in rights.proof()["pages"]:
        name = page.rstrip("/").rpartition("/")[2]
        if "freesound.org" in page:
            pages.append((f"effects {name}", page, "all cc0 license"))
        elif "github.com" in page:
            pages.append((f"effects {name}", page.replace("github.com", "api.github.com/repos") + "/license", "CC0 1.0"))
        else:
            pages.append((f"effects {name}", page, r"License\(s\):.{0,400}?CC0"))
    says = {"CC0-1.0": "CC0|Creative Commons Zero|publicdomain/zero", "Unlicense": "public domain|unlicense"}
    for s in recorded.pack()["sources"]:  # VCSL states its license in its introduction
        if s["id"] == "discord-gm-steel":  # the bank mixes licenses, and each instrument states its own
            text = next(f[0] for f in s["files"] if f[0].endswith(".sfz"))
            pages.append((f"songs {s['id']}", f"{recorded.HOST}/{s['repo']}/{s['commit']}/{urllib.parse.quote(text)}", "CC0"))
            continue
        pages.append((f"songs {s['id']}", f"https://api.github.com/repos/{s['repo']}/{'readme' if s['id'] == 'VCSL' else 'license'}?ref={s['commit']}", says.get(s["license"].partition(" (")[0], "CC0|Attribution")))
    for e in bootstrap.load_pack("music")["entries"]:
        raw = e["license"]["url"].replace("github.com", "raw.githubusercontent.com").replace("/blob/", "/")
        pages.append((f"songs {e['id']}", raw, "GNU GENERAL PUBLIC LICENSE"))
        pages.append((f"songs {e['id']} output", e["license"]["output_evidence"], "."))
    return pages


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1].startswith("-") or Path(sys.argv[1]).resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        sys.exit(f"{__doc__}\nFOLDER must be outside this repository.")
    folder = Path(sys.argv[1]) / f"{date.today():%Y-%m-%d}"
    folder.mkdir(parents=True)
    listed, bad = {}, []
    for name, url, says in wanted():
        try:
            data = fetch(url)
        except OSError as e:
            bad.append(f"{name}: {url} could not be read ({e})")
            continue
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", data.decode("utf-8", "replace")))
        if not re.search(says, text, re.I | re.S):
            bad.append(f"{name}: {url} no longer says {says}")
        file = re.sub(r"[^\w. -]", "_", name) + (".html" if data.lstrip()[:1] == b"<" else ".txt")
        (folder / file).write_bytes(data)
        listed[name] = {"url": url, "file": file, "sha256": hashlib.sha256(data).hexdigest()}
        time.sleep(0.5)  # be a polite visitor
    (folder / "list.json").write_text(json.dumps(listed, indent=1), encoding="utf-8")
    print(f"Saved {len(listed)} pages in {folder}")
    print("\n".join(bad) or "Every page still says what we rely on.")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()

"""Installs reviewed plugins: plan first, then apply exactly that plan with consent."""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile

import urllib.request
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

from . import archive
from .catalog import Catalog, fingerprint
from .errors import BLOCKED, IO, DawError
from .files import app_home, check_new_output, patiently, save_own_json, sha256

RECEIPT = "cli-daw-receipt.json"


def load_pack(name: str) -> dict[str, Any]:
    source = resources.files("cli_daw") / "packs" / f"{name}.json"
    if not name.replace("-", "").isalnum() or not source.is_file():
        raise DawError("pack_unknown", f"There is no pack called {name}.", "Try studio-free.", BLOCKED)
    return json.loads(source.read_text(encoding="utf-8"))


def make_plan(pack_name: str, dest: Path | None = None) -> dict[str, Any]:
    """Describe exactly what would happen. Downloads and changes nothing."""
    pack = load_pack(pack_name)
    dest = (dest or app_home() / "plugins").absolute()
    if dest == Path(dest.anchor):
        raise DawError("unsafe_folder", "A whole drive cannot be the install folder.",
                       "Choose a folder on it.", BLOCKED)
    items = []
    for entry in pack["entries"]:
        if entry["acquisition_state"] != "approved" or not entry["artifact"]["sha256"]:
            continue
        folder = dest / f"{entry['id']}-{entry['version']}"
        items.append({
            "id": entry["id"], "name": entry["name"], "version": entry["version"],
            "publisher": entry["publisher"], "roles": entry["roles"],
            "license": entry["license"]["code"], "license_url": entry["license"]["url"],
            "license_summary": entry["license"]["summary"],
            "download": entry["artifact"]["url"], "sha256": entry["artifact"]["sha256"],
            "sha256_origin": entry["artifact"]["sha256_origin"],
            "download_bytes": entry["artifact"]["size"],
            "installed_bytes": entry["artifact"]["unpacked_size"],
            "folder": str(folder), "installed": (folder / RECEIPT).is_file(),
            "needs_account": entry["needs_account"], "needs_admin": entry["needs_admin"],
        })
    return {"schema_version": 1, "pack": pack_name, "revision": pack["revision"],
            "signature": pack["signature"], "dest": str(dest), "items": items}


def save_plan(plan: dict[str, Any], out: Path) -> None:
    check_new_output(out.absolute())
    with out.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(plan, f, indent=2, ensure_ascii=False)


def read_plan(path: Path) -> dict[str, Any]:
    """Accept a plan only if this version would still produce the same one."""
    try:
        plan = json.loads(path.read_text(encoding="utf-8"))
        current = make_plan(plan["pack"], Path(plan["dest"]))
        same = _frozen(plan) == _frozen(current)
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise DawError("plan_invalid", "The plan file cannot be read.",
                       "Create a new one with 'daw bootstrap plan'.", BLOCKED) from e
    if not same:
        raise DawError("plan_changed", "The plan no longer matches the reviewed pack.",
                       "Create a new one with 'daw bootstrap plan' and review it.", BLOCKED)
    return current


def _frozen(plan: dict[str, Any]) -> dict[str, Any]:
    return {**plan, "items": [{k: v for k, v in i.items() if k != "installed"} for i in plan["items"]]}


class _Redirects(urllib.request.HTTPRedirectHandler):
    def __init__(self, hosts: list[str]):
        self.hosts = hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl, self.hosts)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def check_url(url: str, hosts: list[str]) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in hosts:
        raise DawError("origin_mismatch", f"The download led to an unapproved address ({parts.hostname}).",
                       "Nothing was downloaded. The pack needs a new review.", BLOCKED)


def _open(artifact: dict[str, Any]):
    hosts = [urlsplit(artifact["url"]).hostname, *artifact["redirect_hosts"]]
    check_url(artifact["url"], hosts)
    opener = urllib.request.build_opener(_Redirects(hosts))
    return opener.open(urllib.request.Request(artifact["url"], headers={"User-Agent": "cli-daw"}), timeout=30)


def download(artifact: dict[str, Any], target: Path, progress: Callable[[int, int], None]) -> None:
    patiently(lambda: _download(artifact, target, progress))


def _download(artifact: dict[str, Any], target: Path, progress: Callable[[int, int], None]) -> None:
    digest, done = hashlib.sha256(), 0
    with _open(artifact) as response, target.open("wb") as out:
        while chunk := response.read(1 << 20):
            done += len(chunk)
            if done > artifact["size"]:
                break
            digest.update(chunk)
            out.write(chunk)
            progress(done, artifact["size"])
        if done < int(response.headers.get("Content-Length") or 0):
            raise ConnectionError("The connection ended early.")
    if done != artifact["size"] or digest.hexdigest() != artifact["sha256"]:
        raise DawError("hash_mismatch", "The download is not the file that was reviewed.",
                       "Nothing was installed. The publisher may have changed it.", BLOCKED)


def apply(plan: dict[str, Any], accepted: list[str],
          progress: Callable[[int, int], None] = lambda done, total: None) -> list[dict[str, Any]]:
    entries = {e["id"]: e for e in load_pack(plan["pack"])["entries"]}
    missing = [i for i in plan["items"] if i["id"] not in accepted and not i["installed"]]
    if missing:
        names = ", ".join(i["id"] for i in missing)
        raise DawError("license_not_accepted", f"The license was not accepted for: {names}.",
                       "Read it at the address in the plan, then add --accept-license ID.", BLOCKED)
    dest = Path(plan["dest"])
    dest.mkdir(parents=True, exist_ok=True)
    return [_install(entries[item["id"]], item, dest, progress) for item in plan["items"]]


def _install(entry: dict[str, Any], item: dict[str, Any], dest: Path,
             progress: Callable[[int, int], None]) -> dict[str, Any]:
    folder, artifact = Path(item["folder"]), entry["artifact"]
    if folder.exists():
        if not (folder / RECEIPT).is_file():
            raise DawError("folder_in_use", f"{folder} already exists but was not made by this program.",
                           "Move it away, or choose another folder with --dest.", BLOCKED)
        _check_plugins(entry, folder)
        return _approve(entry, folder, "already_installed")

    needed = artifact["size"] + artifact["unpacked_size"]
    if shutil.disk_usage(dest).free < needed * 1.1:
        raise DawError("disk_full", f"Installing {entry['name']} needs {needed * 1.1 / 1e9:.1f} GB free.",
                       "Free some space, or choose another drive with --dest.", IO)
    # Staging is on the same drive, so the final step is a single rename.
    with tempfile.TemporaryDirectory(prefix=".staging-", dir=dest) as staging:
        cached = dest / f".download-{artifact['sha256']}.zip"
        if not (cached.is_file() and sha256(cached) == artifact["sha256"]):
            fresh = Path(staging) / "download.zip"
            download(artifact, fresh, progress)
            fresh.replace(cached)  # kept until installed, so a retry can resume here
        unpacked = Path(staging) / "files"
        unpacked.mkdir()
        archive.extract(cached, unpacked, max_bytes=artifact["unpacked_size"], skip=entry["skip"])
        for name in entry["create_folders"]:
            unpacked.joinpath(*archive.safe_parts(name)).mkdir(parents=True, exist_ok=True)
        _check_plugins(entry, unpacked)
        save_own_json(unpacked / RECEIPT, {
            "schema_version": 1, "id": entry["id"], "version": entry["version"],
            "sha256": artifact["sha256"], "license_accepted": entry["license"]["code"],
            "installed_at": datetime.now(UTC).isoformat(timespec="seconds"),
        })
        unpacked.rename(folder)
        cached.unlink()
    return _approve(entry, folder, "installed")


def _check_plugins(entry: dict[str, Any], folder: Path) -> None:
    for plugin in entry["plugins"]:
        path = folder / plugin["path"]
        if not path.exists() or fingerprint(path) != plugin["sha256"]:
            raise DawError("hash_mismatch", f"{path.name} is not the version that was reviewed.",
                           "Remove its folder and install it again.", BLOCKED)
    for program in entry.get("programs", {}).values():
        path = folder / program["path"]
        if not path.is_file() or sha256(path) != program["sha256"]:
            raise DawError("hash_mismatch", f"{path.name} is not the version that was reviewed.", "Remove its folder and install it again.", BLOCKED)


def _approve(entry: dict[str, Any], folder: Path, action: str) -> dict[str, Any]:
    catalog = Catalog() if entry["plugins"] else None
    plugins = []
    for plugin in entry["plugins"]:
        path = folder / plugin["path"]
        known = catalog.plugins.get(str(path.resolve()), {})
        if known.get("status") != "ready" or known.get("fingerprint") != plugin["sha256"]:
            known = catalog.approve(path)
        plugins.append({"name": known["name"], "status": known["status"], "reason": known.get("reason", "")})
    return {"id": entry["id"], "action": action, "folder": str(folder), "plugins": plugins,
            "ready": all(p["status"] == "ready" for p in plugins)}

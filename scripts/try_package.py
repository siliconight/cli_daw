"""Install a built package as a new user would, use it through its MCP server, and remove it again.

    python scripts/try_package.py PACKAGE.zip WORK_FOLDER [--container]

Everything happens under WORK_FOLDER, with an empty user profile and a bare PATH, so nothing on this computer helps or is changed.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

# Walks through the installer's window as a person would, with the window itself out of sight.
GUIDED = """
import sys, time
from cli_daw import install, setup_window as s
w = s.Setup(install.package(), install.target()); w.withdraw()
def parts(x): return [p for c in x.winfo_children() for p in [c, *parts(c)]]
def press(text): next(p for p in parts(w) if p.winfo_class() in ("TButton", "TCheckbutton") and p.cget("text") == text).invoke()
def shown(): return " ".join(str(p.cget("text")) for p in parts(w) if p.winfo_class() == "TLabel")
assert "Update CLI DAW" in shown(), shown()
press("Next"); end = time.monotonic() + 60
while "What your computer has" not in shown():
    assert time.monotonic() < end and "solved first" not in shown(), shown()
    w.update(); time.sleep(0.02)
press("Next"); press("I accept the license"); press("Next"); assert "Your choices" in shown(), shown()
press("Install"); end = time.monotonic() + 200
while "CLI DAW is ready" not in shown():
    assert time.monotonic() < end and "did not work" not in shown(), shown()
    w.update(); time.sleep(0.02)
print("the guided window installed the update"); press("Finish")
"""


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    package, work = Path(sys.argv[1]).absolute(), Path(sys.argv[2]).absolute()
    if work.exists():
        sys.exit(f"{work} must be a new folder")
    user = work / "User Name é"  # spaces and accents are common, and break careless programs
    local, roaming, sounds = user / "AppData/Local", user / "AppData/Roaming", user / "Documents/CLI DAW"
    for folder in (local, roaming / "Claude"):
        folder.mkdir(parents=True)
    settings = roaming / "Claude" / "claude_desktop_config.json"
    before = {"theme": "dark", "mcpServers": {"other": {"command": "x.exe", "args": []}}}
    settings.write_text(json.dumps(before), encoding="utf-8")
    system = os.environ["SYSTEMROOT"]
    env = {"SYSTEMROOT": system, "SYSTEMDRIVE": os.environ["SYSTEMDRIVE"], "COMSPEC": os.environ["COMSPEC"], "PATH": f"{system}\\System32;{system}", "TEMP": str(work), "TMP": str(work),
           "USERPROFILE": str(user), "LOCALAPPDATA": str(local), "APPDATA": str(roaming), "CLI_DAW_LIBRARY": str(sounds), "PYTHONPATH": "Z:\\wrong", "PYTHONHOME": "Z:\\wrong"}
    with zipfile.ZipFile(package) as z:
        z.extractall(work / "unpacked")
    top = next((work / "unpacked").iterdir())

    def run(*command: object, ok: bool | None = True) -> str:
        done = subprocess.run([str(c) for c in command], env=env, cwd=work, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, stdin=subprocess.DEVNULL)
        if ok is not None and (done.returncode == 0) != ok:
            sys.exit(f"{command} ended with {done.returncode}\n{done.stdout}\n{done.stderr}")
        return done.stdout

    start = time.monotonic()
    print(run(top / "Install CLI DAW.cmd", "--quiet", "--connect"))
    app = local / "Programs" / "CLI DAW"
    entry = json.loads(settings.read_text(encoding="utf-8"))
    assert entry["theme"] == "dark" and "other" in entry["mcpServers"], "the app's own settings must stay"
    server = entry["mcpServers"]["cli-daw"]
    assert Path(server["command"]) == app / "python" / "python.exe"
    menu = roaming / "Microsoft/Windows/Start Menu/Programs/CLI DAW"
    assert len(list(menu.glob("*.lnk"))) == 7 and (sounds / "START HERE.txt").is_file()
    run(app / "python" / "python.exe", "-m", "cli_daw.window", "--check")
    print("the window opens")
    print(f"installed in {time.monotonic() - start:.0f} s")
    checks = json.loads(run(app / "daw.cmd", "doctor", "--json", ok=None))["result"]["checks"]
    print("\n".join(f"[{c['state']}] {c['check']}: {c['detail']}" for c in checks))
    # A server container has no desktop, so a confined program cannot start there. Sound effects do not need the engine.
    allowed = {"Audio engine"} if "--container" in sys.argv else set()
    assert not [c for c in checks if c["state"] == "problem" and c["check"] not in allowed]

    talk = subprocess.Popen([server["command"], *server["args"]], env=env, cwd=work, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")

    def ask(number: int, method: str, **params: object) -> dict:
        talk.stdin.write(json.dumps({"jsonrpc": "2.0", "id": number, "method": method, "params": params}) + "\n")
        talk.stdin.flush()
        answer = json.loads(talk.stdout.readline())
        assert answer["id"] == number and "result" in answer, answer
        return answer["result"]

    begun = time.monotonic()
    ask(1, "initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name": "try", "version": "1"})
    names = [t["name"] for t in ask(2, "tools/list")["tools"]]
    print(f"server answered in {time.monotonic() - begun:.1f} s with {', '.join(names)}")
    begun = time.monotonic()
    made = ask(3, "tools/call", name="make_sound_effects", arguments={"request": "sword clashes and footsteps on stone in a cave", "project": "First Try", "count": 3})
    assert not made["isError"], made
    facts = made["structuredContent"]
    folder = Path(facts["folder"])
    assert folder == sounds / "Effects" / "First Try" / "Version 1" and len(list(folder.glob("*.wav"))) == 6, facts
    assert facts["rights"]["clear_for_commercial_games"] and "YES" in (folder / "RIGHTS.txt").read_text(encoding="utf-8")
    print(f"6 sounds from {facts['rights']['recordings_used']} recordings in {time.monotonic() - begun:.0f} s")
    if facts["rights"]["recordings_used"]:
        for number, words in enumerate(("rain and a river", "kitchen sounds and crow calls", "forest ambience"), 10):
            more = ask(number, "tools/call", name="make_sound_effects", arguments={"request": words, "project": f"Try {number}", "count": 1})
            assert not more["isError"] and more["structuredContent"]["rights"]["recordings_used"], more
        print("real backgrounds and everyday things were made as well")
    changed = ask(4, "tools/call", name="change_sound_effects", arguments={"project": "First Try", "sound": "sword", "request": "heavier"})
    assert not changed["isError"] and (sounds / "Effects/First Try/Version 2").is_dir(), changed
    talk.stdin.close()
    assert talk.wait(20) == 0

    mended = json.loads(run(app / "daw.cmd", "fix", "--json"))["result"]
    assert mended == {"mended": [], "needs_you": [], "ok": True}, mended
    run(app / "daw.cmd", "report")
    report = (sounds / "Problem report.txt").read_text(encoding="utf-8")
    assert "Version:" in report and user.name not in report and "First Try" not in report, report
    print("repair found nothing to mend, and the report names nobody")

    if "--container" in sys.argv:
        print(run(top / "Install CLI DAW.cmd", "--quiet"))  # an update over the old copy
    else:
        print(run(top / "app" / "python" / "python.exe", "-c", GUIDED))
    subprocess.run([str(app / "Uninstall CLI DAW.cmd"), "--quiet"], env=env, cwd=work, timeout=120, stdin=subprocess.DEVNULL)
    for _ in range(50):
        if not app.exists():
            break
        time.sleep(0.2)
    assert not app.exists() and not menu.exists(), "the program must be gone"
    assert json.loads(settings.read_text(encoding="utf-8")) == before, "the app's settings must be as they were"
    assert len(list(folder.glob("*.wav"))) == 6, "the user's sounds must stay"
    print("removed; the sounds stayed\nEverything passed.")


if __name__ == "__main__":
    main()

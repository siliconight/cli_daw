"""The windows that a new user sees: a guided installation, and "Add music". Every step says what it does before it does it.

The work itself is done by `install` and `music_setup`. It runs beside the window, which only shows how far it is.
"""

from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from collections.abc import Callable
from pathlib import Path
from tkinter import ttk
from typing import Any

from . import __version__, connect, install, library, music_setup, problems
from .errors import DawError


WIDTH, HEIGHT = 720, 560
INK, SOFT, PAPER, ACCENT = "#1c1c1c", "#5c5c5c", "#ffffff", "#b4491f"
TRY = "Use CLI DAW to make sword clashes and bow shots for a fight in a cave."


class Cancelled(Exception):
    pass


def music_lines(plan: dict[str, Any]) -> list[tuple[str, str]]:
    """What the music download holds: a line for each source, and where its license can be read."""
    return [(f"{i['name']} {i['version']} by {i['publisher']}: {i['license']}. {i['license_summary']}", i["license_url"]) for i in plan["plugins"]["items"]] + \
        [(f"{s['title']} by {s['maker']}: {s['license']}, {s['bytes'] / 1e6:.0f} MB", "") for s in plan["recorded"]["sources"]]


def music_worker() -> int:
    """Runs as a program of its own, and tells its progress as lines of JSON. Ending it is safe: the next run goes on from there."""
    def tell(**facts: Any) -> None:
        print(json.dumps(facts), flush=True)
    try:
        music_setup.install(say=lambda text: tell(say=text), progress=lambda done, total: tell(done=done, total=total))
        tell(ready=True)
    except (DawError, OSError) as e:
        problems.note(e, "music")
        tell(error=getattr(e, "message", "") or str(e), hint=getattr(e, "hint", ""))
        return 1
    return 0


class Window(tk.Tk):
    """Pages with a heading, a text and buttons at the bottom."""

    def __init__(self, title: str):
        super().__init__()
        self.title(title)
        self.configure(bg=PAPER)
        self.scale = max(1.0, self.winfo_fpixels("1i") / 96)  # 1.5 on a screen that Windows shows at 150%
        width, height = self.px(WIDTH), min(self.px(HEIGHT), self.winfo_screenheight() - self.px(80))
        self.minsize(width, height)
        self.geometry(f"{width}x{height}+{max(0, (self.winfo_screenwidth() - width) // 2)}+{max(0, (self.winfo_screenheight() - height) // 3)}")
        style = ttk.Style(self)
        for name in ("TFrame", "TLabel", "TCheckbutton"):
            style.configure(name, background=PAPER, foreground=INK, font=("Segoe UI", 10))
        style.configure("Big.TLabel", font=("Segoe UI Semibold", 18))
        style.configure("Soft.TLabel", foreground=SOFT, font=("Segoe UI", 9))
        style.configure("Mark.TLabel", foreground=ACCENT, font=("Segoe UI Semibold", 9))
        style.configure("TButton", font=("Segoe UI", 10), padding=(self.px(14), self.px(5)))
        self.body = ttk.Frame(self, padding=tuple(map(self.px, (36, 28, 36, 8))))
        self.body.pack(fill="both", expand=True)
        self.foot = ttk.Frame(self, padding=(self.px(36), self.px(14)))
        self.foot.pack(side="bottom", fill="x", before=self.body)  # the buttons keep their place however long a page is
        ttk.Separator(self).pack(side="bottom", fill="x", before=self.body)
        self.news: queue.Queue[Callable[[], None]] = queue.Queue()
        self.busy, self.cancelled = False, threading.Event()
        self.child: subprocess.Popen[str] | None = None
        self.protocol("WM_DELETE_WINDOW", self.leave)
        self._next = ""
        self._poll()

    def px(self, size: float) -> int:
        return round(size * self.scale)

    def destroy(self) -> None:
        if self._next:
            self.after_cancel(self._next)
            self._next = ""
        super().destroy()

    # What pages are made of

    def page(self, heading: str, text: str = "", mark: str = "") -> ttk.Frame:
        for part in (self.body, self.foot):
            for child in part.winfo_children():
                child.destroy()
        if mark:
            ttk.Label(self.body, text=mark, style="Mark.TLabel").pack(anchor="w")
        ttk.Label(self.body, text=heading, style="Big.TLabel").pack(anchor="w", pady=(0, 10))
        if text:
            self.text(text)
        return self.body

    def text(self, text: str, style: str = "TLabel") -> ttk.Label:
        label = ttk.Label(self.body, text=text, style=style, wraplength=self.px(WIDTH - 90), justify="left")
        label.pack(anchor="w", pady=(0, 10))
        return label

    def buttons(self, *shown: tuple[str, Callable[[], None]]) -> list[ttk.Button]:
        """From right to left. The first is the one that the Enter key presses."""
        made = []
        for text, action in shown:
            button = ttk.Button(self.foot, text=text, command=action)
            button.pack(side="right", padx=(8, 0))
            made.append(button)
        made[0].focus_set()
        made[0].bind("<Return>", lambda _: made[0].invoke())
        return made

    def reader(self, text: str, height: int) -> tk.Text:
        frame = ttk.Frame(self.body)
        frame.pack(fill="both", expand=True, pady=(0, 10))
        box = tk.Text(frame, height=height, wrap="word", font=("Segoe UI", 9), relief="solid", borderwidth=1, padx=10, pady=8, bg="#fafafa", fg=INK)
        bar = ttk.Scrollbar(frame, command=box.yview)
        box.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        box.pack(side="left", fill="both", expand=True)
        box.insert("1.0", text)
        box.configure(state="disabled")
        return box

    def tick(self, text: str, variable: tk.BooleanVar, command: Callable[[], None] = lambda: None) -> ttk.Checkbutton:
        box = ttk.Checkbutton(self.body, text=text, variable=variable, command=command)
        box.pack(anchor="w", pady=2)
        return box

    # Work beside the window

    def _poll(self) -> None:
        self._next = self.after(60, self._poll)
        while self._next and not self.news.empty():
            self.news.get()()

    def tell(self, action: Callable[[], None]) -> None:
        """Windows may only be touched by the thread that made them."""
        self.news.put(action)

    def work(self, job: Callable[[], None], done: Callable[[], None], failed: Callable[[str, str], None]) -> None:
        self.busy = True
        self.cancelled.clear()

        def run() -> None:
            try:
                job()
                after = done
            except Cancelled:
                after = self.destroy
            except Exception as e:  # noqa: BLE001 (shown to the user, whatever it is)
                problems.note(e, "setup")
                message, hint = getattr(e, "message", "") or str(e) or type(e).__name__, getattr(e, "hint", "")
                after = lambda: failed(message, hint)  # noqa: E731

            def finish() -> None:
                self.busy = False
                after()
            self.tell(finish)
        threading.Thread(target=run, daemon=True).start()

    def progress(self) -> tuple[Callable[[int, int], None], Callable[[str], None]]:
        """A bar and a line of text. Moving the bar is also where a job notices that the user has cancelled."""
        bar = ttk.Progressbar(self.body, maximum=1000)
        bar.pack(fill="x", pady=(8, 6))
        label = self.text("", "Soft.TLabel")

        def step(done: int, total: int) -> None:
            if self.cancelled.is_set():
                raise Cancelled
            self.tell(lambda: bar.winfo_exists() and bar.configure(value=1000 * done / max(1, total)))
        return step, lambda text: self.tell(lambda: label.winfo_exists() and label.configure(text=text))

    def leave(self) -> None:
        """Closing the window during work stops the work first. Nothing half made is left in the way."""
        if not self.busy:
            self.destroy()
            return
        self.cancelled.set()
        if self.child and self.child.poll() is None:
            self.child.terminate()

    # Music, which both windows offer

    def music_choice(self, plan: dict[str, Any]) -> str:
        size = plan["download_bytes"] / 1e9
        return f"Add music now: free instruments, {size:.1f} GB to download"

    def download_music(self, python: Path, step: Callable[[int, int], None], say: Callable[[str], None]) -> None:
        self.child = subprocess.Popen([str(python), "-m", "cli_daw.setup_window", "--music-worker"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                                      text=True, encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW)
        said, last = "", {}
        assert self.child.stdout
        try:
            for line in self.child.stdout:
                try:
                    last = json.loads(line)
                except ValueError:
                    continue
                if not str(last.get("say", "Downloaded")).startswith("Downloaded"):
                    said = last["say"]
                if "total" in last:
                    step(last["done"], last["total"])
                    say(f"{said}  {last['done'] / 1e9:.2f} of {last['total'] / 1e9:.2f} GB")
                elif "say" in last:
                    say(said)
        finally:
            if self.cancelled.is_set():
                self.child.terminate()
            self.child.wait()
        if self.cancelled.is_set():
            raise Cancelled
        if not last.get("ready"):
            raise DawError("music_incomplete", last.get("error") or "The download stopped.", last.get("hint") or "Open 'Add music' in the Start menu to go on where it stopped.")


class Setup(Window):
    """Welcome, license, choices, progress, done."""

    def __init__(self, source: Path, dest: Path):
        super().__init__("Install CLI DAW")
        self.source, self.dest = source, dest
        self.update_of = install.is_app(dest)
        connect.entry = lambda: install._entry(dest)
        self.apps = connect.apps()
        self.accepted, self.music, self.music_ok = (tk.BooleanVar(self) for _ in range(3))
        self.wanted = {key: tk.BooleanVar(self, True) for key in self.apps}
        self.music_ready = music_setup.ready()
        self.plan = None if self.music_ready else music_setup.plan()
        self.notes: list[str] = []
        self.welcome()

    def welcome(self) -> None:
        self.page("Update CLI DAW" if self.update_of else "Welcome to CLI DAW",
                  "CLI DAW makes sound effects and music for your games from plain sentences. You can write to it yourself, or through an AI app such as Claude.",
                  f"VERSION {__version__}")
        self.text("What this installer does")
        self.text(f"•  Copies the program to  {self.dest}\n•  Makes a folder for your sounds:  {library.root()}\n•  Adds “CLI DAW” to your Start menu\n"
                  "•  Connects the AI apps that you choose on a later page")
        self.text("What it does not do")
        self.text("•  No account, no fees, no advertising, no tracking\n•  No administrator rights, and no changes to other programs\n•  Nothing goes online unless you choose “Add music”")
        self.text("Your earlier sounds stay as they are." if self.update_of else "You can remove it at any time from the Start menu. Your sounds stay.", "Soft.TLabel")
        self.buttons(("Next", self.license), ("Cancel", self.leave))

    def license(self) -> None:
        self.page("License", "CLI DAW is free, under the Apache License 2.0. In short: use it for anything, also in games you sell, and it comes without a warranty. What you make with it is yours.", "STEP 1 OF 3")
        path = self.source / "LICENSE"
        self.reader(path.read_text(encoding="utf-8") if path.is_file() else "Apache License 2.0: https://www.apache.org/licenses/LICENSE-2.0", 12)
        self.text("The licenses of the parts it is built from are in THIRD_PARTY_NOTICES.md and LIBRARIES.txt, next to the program.", "Soft.TLabel")
        box = self.tick("I accept the license", self.accepted, lambda: next_.configure(state="normal" if self.accepted.get() else "disabled"))
        next_ = self.buttons(("Next", self.choices), ("Back", self.welcome), ("Cancel", self.leave))[0]
        next_.configure(state="normal" if self.accepted.get() else "disabled")
        box.focus_set()

    def choices(self) -> None:
        self.page("Your choices", mark="STEP 2 OF 3")
        if self.apps:
            self.text("Connect these AI apps, so that you can ask them for sounds. This adds one entry to the app's settings and keeps a copy of the old file.")
            for key, app in self.apps.items():
                self.tick(app["name"], self.wanted[key])
        else:
            self.text("No AI app was found. You can connect one later with “daw connect”. CLI DAW also works without one.")
        ttk.Frame(self.body, height=self.px(12)).pack()
        go = None

        def check() -> None:
            if go:
                go.configure(state="normal" if self.music_ok.get() or not self.music.get() else "disabled")
        if self.plan:
            self.text("Sound effects work right away. Songs need more instruments, which come straight from their makers. You can also add them later from the Start menu.")
            self.tick(self.music_choice(self.plan), self.music, check)
            self.reader("\n".join(line + (f"\n    {url}" if url else "") for line, url in music_lines(self.plan)), 6)
            self.tick("I accept these licenses for the instruments", self.music_ok, check)
        else:
            self.text("The instruments for songs are already installed.")
        go = self.buttons(("Install", self.run), ("Back", self.license), ("Cancel", self.leave))[0]
        check()

    def run(self) -> None:
        apps, music = [k for k, v in self.wanted.items() if v.get()], self.music.get()
        self.page("Installing", mark="STEP 3 OF 3")
        names = ["Check and copy the program", "Make your sound folder and Start menu entries", *(["Connect your AI apps"] if apps else []), *(["Download the instruments for songs"] if music else [])]
        labels = [self.text(f"○  {n}") for n in names]
        step, say = self.progress()
        self.buttons(("Cancel", self.leave))
        at = iter(range(len(names)))

        def begin() -> None:
            n = next(at)
            self.tell(lambda: [label.configure(text=f"{'✓' if i < n else '●' if i == n else '○'}  {names[i]}") for i, label in enumerate(labels) if label.winfo_exists()] and None)
            say("")

        def job() -> None:
            begin()
            step(0, 1)
            install.install(self.source, self.dest, step)  # from here on the program is there, so the short steps are finished even after "Cancel"
            begin()
            library.prepare()
            try:
                install.shortcuts(self.dest, install.start_menu())
            except (OSError, subprocess.SubprocessError):
                self.notes.append("The Start menu entries could not be made. Everything else works.")
            if apps:
                begin()
                for key in apps:
                    try:
                        connect.add(key)
                    except DawError as e:
                        self.notes.append(f"{self.apps[key]['name']}: {e.message} {e.hint}")
            if music:
                begin()
                try:
                    step(0, 1)
                    self.download_music(self.dest / "python" / "python.exe", step, say)
                except Cancelled:
                    self.notes.append("The instruments for songs are not complete. “Add music” in the Start menu goes on where it stopped.")
                except DawError as e:
                    self.notes.append(f"Songs: {e.message} {e.hint}")
        self.work(job, lambda: self.done(apps), self.failed)

    def failed(self, message: str, hint: str) -> None:
        self.page("That did not work", message)
        if hint:
            self.text(hint)
        self.text("Nothing was changed that stands in the way of trying again.", "Soft.TLabel")
        self.buttons(("Try again", self.choices), ("Close", self.destroy))

    def done(self, apps: list[str]) -> None:
        self.page("CLI DAW is ready")
        names = " and ".join(self.apps[k]["name"] for k in apps)
        if apps:
            self.text(f"1.  Close {names} completely, also in the corner next to the clock, and open it again.\n2.  Write this to it:")
            line = ttk.Entry(self.body, font=("Segoe UI", 10))
            line.insert(0, TRY)
            line.configure(state="readonly")
            line.pack(fill="x", pady=(0, 6))

            def copy() -> None:
                self.clipboard_clear()
                self.clipboard_append(TRY)
                button.configure(text="Copied")
            button = ttk.Button(self.body, text="Copy", command=copy)
            button.pack(anchor="w", pady=(0, 14))
        else:
            self.text('Open “CLI DAW” in the Start menu, and write:\n\n    daw make "heavy footsteps on gravel"')
        self.text(f"Everything you make is saved in  {library.root()}")
        for note in self.notes:
            self.text(note)
        self.buttons(("Finish", self.destroy), ("Open my sounds", lambda: os.startfile(library.root())))  # noqa: S606


class Music(Window):
    """The same download, for later."""

    def __init__(self) -> None:
        super().__init__("CLI DAW: Add music")
        self.accepted = tk.BooleanVar(self)
        if music_setup.ready() and not music_setup.plan()["download_bytes"]:
            self.page("Songs are ready", 'All instruments are installed. Ask your AI app for a song, or write:\n\n    daw song "tense battle music in a snowy fortress"')
            self.buttons(("Close", self.destroy))
        else:
            self.offer()

    def offer(self) -> None:
        plan = music_setup.plan()
        self.page("Add music", f"To make songs, CLI DAW needs these free instruments, {plan['download_bytes'] / 1e9:.1f} GB in all. They are downloaded from their makers, and each file is checked. "
                               "You can stop at any time, and go on later.")
        self.reader("\n".join(line + (f"\n    {url}" if url else "") for line, url in music_lines(plan)), 13)
        self.tick("I accept these licenses", self.accepted, lambda: go.configure(state="normal" if self.accepted.get() else "disabled"))
        go = self.buttons(("Download", self.run), ("Cancel", self.leave), ("Read about the licenses", lambda: webbrowser.open("https://github.com/siliconight/cli_daw/blob/main/docs/rights.md")))[0]
        go.configure(state="normal" if self.accepted.get() else "disabled")

    def run(self) -> None:
        self.page("Adding music", "You can go on using your computer. Closing this window stops the download, and “Add music” goes on from there.")
        step, say = self.progress()
        self.buttons(("Stop", self.leave))

        def done() -> None:
            self.page("Songs are ready", 'Ask your AI app for a song, or write:\n\n    daw song "tense battle music in a snowy fortress"')
            self.buttons(("Close", self.destroy))

        def failed(message: str, hint: str) -> None:
            self.page("The download stopped", f"{message}\n\n{hint}")
            self.buttons(("Try again", self.offer), ("Close", self.destroy))
        self.work(lambda: self.download_music(Path(sys.executable).with_name("python.exe"), step, say), done, failed)


def main() -> int:
    if "--music-worker" in sys.argv:
        return music_worker()
    try:
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)  # sharp text on large screens
    except (ImportError, AttributeError, OSError):
        pass
    try:
        tk.Tk().destroy()
    except tk.TclError:
        from ctypes import windll
        windll.user32.MessageBoxW(None, "Windows could not open the installer's window.\n\nTo install without it, open a terminal in this folder and run:\n\"Install CLI DAW.cmd\" --quiet", "CLI DAW", 0x10)
        return 1
    try:
        if "--music" in sys.argv:
            window: Window = Music()
        else:
            source, dest = install.package(), install.target()
            if source.resolve() == dest.resolve():
                raise DawError("already_installed", "This copy is already installed.", "To update, run the installer from the newly unpacked folder.")
            window = Setup(source, dest)
    except (DawError, OSError) as e:
        problems.note(e, "setup")
        window = Window("CLI DAW")
        window.page("This cannot start", f"{getattr(e, 'message', '') or e}\n\n{getattr(e, 'hint', '')}")
        window.buttons(("Close", window.destroy))
    window.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())

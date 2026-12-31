"""The windows that a new user sees: a guided installation, and "Add more sounds". Every step says what it does before it does it.

The work itself is done by `install` and `music_setup`. It runs beside the window, which only shows how far it is.
"""

from __future__ import annotations

import gc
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

from . import __version__, computer, connect, delivery, install, library, music_setup, problems, small_files
from .errors import DawError


WIDTH, HEIGHT = 720, 600
INK, SOFT, PAPER, ACCENT, GOOD = "#1c1c1c", "#5c5c5c", "#ffffff", "#b4491f", "#2e7d32"
TRY = "Use CLI DAW to make sword clashes and bow shots for a fight in a cave."


class Cancelled(Exception):
    pass


CC0 = "https://creativecommons.org/publicdomain/zero/1.0/"
FREE = "Every sound is CC0: its maker gave up all rights to it. Use it in anything you make or sell. No fees, no credit, no permission to ask."


def programs(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """The programs that play the sounds. Their own license is not CC0, and a user should know that it does not reach the music."""
    return [i for i in plan["plugins"]["items"] if i["id"] != "ob-xf-patches"]


def proof_lines(plan: dict[str, Any]) -> list[tuple[str, str]]:
    """Text, and the address that it opens, if any. A line that starts with "# " is a heading."""
    count, makers = music_setup.presets()
    return [
        ("# What CC0 means", ""),
        ("CC0 is a public statement by the maker of a sound: “I give up all my rights to this.” You may use the sound, change it, and sell what you make with it. "
         "You owe nobody money, credit or a message.", ""), ("Read CC0 at Creative Commons", CC0),
        ("# What we checked", ""),
        ("Each maker below states CC0 for these sounds. We read every statement, and left out every sound whose license was different or unclear. "
         "Each file has a fingerprint, and a download that does not match the file we checked is refused. Before a release, we scan every one of these files for viruses.", ""),
        ("# Real instruments", ""), *((f"{s['title']}, by {s['maker']}", f"https://{s['from']}/tree/{s['commit']}") for s in plan["recorded"]["sources"]),
        ("# Synth sounds", ""), (f"{count} sounds for OB-Xf, by {makers} makers. Each sound's own file names its maker and says CC0", "https://github.com/surge-synthesizer/OB-Xf"),
        ("The sounds of our own synth were made for CLI DAW, and are free to use in the same way.", ""),
        ("# The programs that play them", ""),
        ("These are free and open source under the GPL. That license is about copying the programs. It does not reach the music you make with them.", ""),
        *((f"{i['name']} {i['version']}, by {i['publisher']}: {i['license']}", i["license_url"]) for i in programs(plan)),
        ("# What this cannot promise", ""),
        ("Nobody can prove for certain that a maker told the truth. If a sound ever has to go, the rights sheet of each song shows whether that song uses it.", "")]


def worker(small: bool = False) -> int:
    """Runs as a program of its own, and tells its progress as lines of JSON. Ending it is safe: the next run goes on from there."""
    def tell(**facts: Any) -> None:
        print(json.dumps(facts), flush=True)
    try:
        if small:
            small_files.install(lambda done, total: tell(done=done, total=total))
        else:
            music_setup.install(say=lambda text: tell(say=text), progress=lambda done, total: tell(done=done, total=total))
        tell(ready=True)
    except (DawError, OSError) as e:
        problems.note(e, "small files" if small else "music")
        tell(error=getattr(e, "message", "") or str(e), hint=getattr(e, "hint", ""))
        return 1
    return 0


class Window(tk.Tk):
    """Pages with a heading, a text and buttons at the bottom."""

    def __init__(self, title: str, size: tuple[int, int] = (WIDTH, HEIGHT)):
        super().__init__()
        self.title(title)
        self.configure(bg=PAPER)
        self.scale = max(1.0, self.winfo_fpixels("1i") / 96)  # 1.5 on a screen that Windows shows at 150%
        width, height = self.px(size[0]), min(self.px(size[1]), self.winfo_screenheight() - self.px(80))
        self.minsize(width, height)
        self.geometry(f"{width}x{height}+{max(0, (self.winfo_screenwidth() - width) // 2)}+{max(0, (self.winfo_screenheight() - height) // 3)}")
        style = ttk.Style(self)
        for name in ("TFrame", "TLabel", "TCheckbutton"):
            style.configure(name, background=PAPER, foreground=INK, font=("Segoe UI", 10))
        style.configure("Big.TLabel", font=("Segoe UI Semibold", 18))
        style.configure("Soft.TLabel", foreground=SOFT, font=("Segoe UI", 9))
        style.configure("Tick.TLabel", foreground=GOOD, font=("Segoe UI Semibold", 14))
        style.configure("Plus.TLabel", foreground=ACCENT, font=("Segoe UI Semibold", 14))
        style.configure("Cross.TLabel", foreground="#b3261e", font=("Segoe UI Semibold", 14))
        style.configure("Link.TLabel", foreground=ACCENT, font=("Segoe UI", 10, "underline"))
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
        gc.collect()  # what is left of closed windows may only go in this thread. In the other one, each piece would wait a second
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
        return f"Add more sounds now ({size:.1f} GB to download)"

    def small_terms(self) -> str:
        item = small_files.plan()
        return (f"{item['name']} {item['version']} is free and open source, made by {item['publisher']}. Adding it means that you accept its license, the GPL. "
                "It does not reach the sounds you make.")

    def terms(self, plan: dict[str, Any]) -> str:
        names = " and ".join(i["name"] for i in programs(plan))
        return f"Two free, open source programs play the sounds: {names}. Adding them means that you accept their license, the GPL. It does not reach the music you make."

    def promise(self, heading: str, text: str) -> None:
        row = ttk.Frame(self.body)
        row.pack(fill="x", pady=(0, 12))
        ttk.Label(row, text="✓", style="Tick.TLabel").pack(side="left", anchor="n", padx=(0, 12))
        words = ttk.Frame(row)
        words.pack(side="left", fill="x", expand=True)
        ttk.Label(words, text=heading, font=("Segoe UI Semibold", 11)).pack(anchor="w")
        ttk.Label(words, text=text, wraplength=self.px(WIDTH - 130), justify="left").pack(anchor="w")

    def proof(self, plan: dict[str, Any], back: Callable[[], None]) -> None:
        self.page("The proof", "Every source, with a link to the maker's own page.")
        box = self.reader("", 16)
        box.configure(state="normal", borderwidth=0, font=("Segoe UI", 10), bg=PAPER, padx=0, cursor="arrow")
        box.tag_configure("head", font=("Segoe UI Semibold", 11), spacing1=self.px(10), spacing3=self.px(3))
        box.tag_configure("link", foreground=ACCENT, underline=True, spacing3=self.px(2))
        for n, (text, url) in enumerate(proof_lines(plan)):
            box.insert("end", text.removeprefix("# ") + "\n", ("head",) if text.startswith("# ") else ("link", f"link{n}") if url else ())
            if url:
                box.tag_bind(f"link{n}", "<Button-1>", lambda _, url=url: webbrowser.open(url))
        box.tag_bind("link", "<Enter>", lambda _: box.configure(cursor="hand2"))
        box.tag_bind("link", "<Leave>", lambda _: box.configure(cursor="arrow"))
        box.configure(state="disabled")
        self.buttons(("Back", back))

    def download(self, python: Path, step: Callable[[int, int], None], say: Callable[[str], None], small: bool = False) -> None:
        self.child = subprocess.Popen([str(python), "-m", "cli_daw.setup_window", "--small-worker" if small else "--music-worker"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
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
                    say(f"{last['done'] / 1e6:.0f} of {last['total'] / 1e6:.0f} MB" if small else f"{said}  {last['done'] / 1e9:.2f} of {last['total'] / 1e9:.2f} GB")
                elif "say" in last:
                    say(said)
        finally:
            if self.cancelled.is_set():
                self.child.terminate()
            self.child.wait()
        if self.cancelled.is_set():
            raise Cancelled
        if not last.get("ready"):
            raise DawError("download_incomplete", last.get("error") or "The download stopped.", last.get("hint") or "Open 'Add more sounds' in the Start menu to go on.")


class Setup(Window):
    """Welcome, a look at the computer, license, choices, progress, done."""

    def __init__(self, source: Path, dest: Path):
        super().__init__("Install CLI DAW")
        self.source, self.dest = source, dest
        self.update_of = install.is_app(dest)
        connect.entry = lambda: install._entry(dest)
        self.apps = connect.apps()
        self.accepted, self.music, self.small = tk.BooleanVar(self), tk.BooleanVar(self), tk.BooleanVar(self)
        self.wanted = {key: tk.BooleanVar(self, True) for key in self.apps}
        self.music_ready = music_setup.complete()
        self.plan = None if self.music_ready else music_setup.plan()
        self.notes: list[str] = []
        self.found: list[dict[str, str]] | None = None
        self.welcome()

    def welcome(self) -> None:
        self.page("Update CLI DAW" if self.update_of else "Welcome to CLI DAW",
                  "CLI DAW makes sound effects and music for your games from plain sentences. You can write to it yourself, or through an AI app such as Claude.",
                  f"VERSION {__version__}")
        self.text("What this installer does")
        self.text(f"•  Copies the program to  {self.dest}\n•  Makes a folder for your sounds:  {library.root()}\n•  Adds “CLI DAW” to your Start menu\n"
                  "•  Connects the AI apps that you choose on a later page")
        self.text("What it does not do")
        self.text("•  No account, no fees, no advertising, no tracking\n•  No administrator rights, and no changes to other programs\n•  Goes online only for what you choose on a later page: “Add more sounds” (clean downloads\n    of additional instruments), and FFmpeg for small game files")
        self.text("Your earlier sounds stay as they are." if self.update_of else "You can remove it at any time from the Start menu. Your sounds stay.", "Soft.TLabel")
        self.buttons(("Next", self.computer), ("Cancel", self.leave))

    def computer(self, again: bool = False) -> None:
        """What is here already comes first, and only what is missing is brought."""
        if self.found is None or again:
            self.page("Looking at your computer", "This only reads. It starts none of your programs, and nothing is sent anywhere.", "STEP 1 OF 4")
            _, say = self.progress()
            say("One moment...")
            self.buttons(("Cancel", self.leave))

            def job() -> None:
                self.found = computer.look(self.dest)
                if self.cancelled.is_set():
                    raise Cancelled
            self.work(job, self.computer, self.failed)
            return
        wrong = computer.blocked(self.found)
        self.page("This has to be solved first" if wrong else "What your computer has", mark="STEP 1 OF 4")
        table = ttk.Frame(self.body)
        table.pack(fill="x")
        for n, line in enumerate(self.found):
            style = "Tick.TLabel" if line["state"] == "ok" else "Cross.TLabel" if line["state"] == "problem" else "Plus.TLabel"
            ttk.Label(table, text=computer.MARKS[line["state"]], style=style, width=2).grid(row=n, column=0, sticky="nw", pady=(0, self.px(7)))
            ttk.Label(table, text=line["name"], font=("Segoe UI Semibold", 10)).grid(row=n, column=1, sticky="nw", padx=(0, self.px(14)), pady=(self.px(3), self.px(7)))
            words = ttk.Frame(table)
            words.grid(row=n, column=2, sticky="nw", pady=(self.px(3), self.px(7)))
            ttk.Label(words, text=line["text"] + ".", wraplength=self.px(WIDTH - 300), justify="left").pack(anchor="w")
            if line["url"]:
                link = ttk.Label(words, text="Get it from its maker", style="Link.TLabel", cursor="hand2")
                link.bind("<Button-1>", lambda _, url=line["url"]: webbrowser.open(url))
                link.pack(anchor="w")
        self.text("✓ is here    + comes now    ○ is up to you", "Soft.TLabel").pack_configure(pady=(self.px(8), 0))
        look_again = ("Look again", lambda: self.computer(again=True))
        if wrong:
            self.buttons(look_again, ("Close", self.leave))
        else:
            self.buttons(("Next", self.license), ("Back", self.welcome), look_again, ("Cancel", self.leave))

    def license(self) -> None:
        self.page("License", "CLI DAW is free, under the Apache License 2.0. In short: use it for anything, also in games you sell, and it comes without a warranty. What you make with it is yours.", "STEP 2 OF 4")
        path = self.source / "LICENSE"
        self.reader(path.read_text(encoding="utf-8") if path.is_file() else "Apache License 2.0: https://www.apache.org/licenses/LICENSE-2.0", 12)
        self.text("The licenses of the parts it is built from are in THIRD_PARTY_NOTICES.md and LIBRARIES.txt, next to the program.", "Soft.TLabel")
        box = self.tick("I accept the license", self.accepted, lambda: next_.configure(state="normal" if self.accepted.get() else "disabled"))
        next_ = self.buttons(("Next", self.choices), ("Back", self.computer), ("Cancel", self.leave))[0]
        next_.configure(state="normal" if self.accepted.get() else "disabled")
        box.focus_set()

    def choices(self) -> None:
        self.page("Your choices", mark="STEP 3 OF 4")
        if self.apps:
            self.text("Connect these AI apps, so that you can ask them for sounds. This adds one entry to the app's settings and keeps a copy of the old file.")
            for key, app in self.apps.items():
                self.tick(app["name"], self.wanted[key])
        else:
            self.text("No AI app was found. You can connect one later with “daw connect”. CLI DAW also works without one.")
        ttk.Frame(self.body, height=self.px(12)).pack()
        if plan := self.plan:
            self.text("Sound effects work right away. Songs need this one download: clean, free-to-use instruments and synth sounds that add variety to your CLI DAW library. You can also get it later from the Start menu.")
            self.tick(self.music_choice(plan), self.music)
            ttk.Frame(self.body, height=self.px(6)).pack()
            self.text(FREE)
            ttk.Button(self.body, text="See the proof", command=lambda: self.proof(plan, self.choices)).pack(anchor="w", pady=(0, 10))
            self.text(self.terms(plan), "Soft.TLabel")
        else:
            self.text("The instruments for songs are already installed.")
        if not delivery.available():
            self.tick(f"Add FFmpeg, for small OGG files in games ({small_files.plan()['download_bytes'] / 1e6:.0f} MB to download)", self.small)
            self.text(self.small_terms(), "Soft.TLabel")
        self.buttons(("Install", self.run), ("Back", self.license), ("Cancel", self.leave))

    def run(self) -> None:
        apps, music, small = [k for k, v in self.wanted.items() if v.get()], self.music.get(), self.small.get()
        self.page("Installing", mark="STEP 4 OF 4")
        names = ["Check and copy the program", "Make your sound folder and Start menu entries", *(["Connect your AI apps"] if apps else []), *(["Download FFmpeg for small game files"] if small else []), *(["Download the instruments for songs"] if music else [])]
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
            install.basics()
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
            if small:
                begin()
                try:
                    step(0, 1)
                    self.download(self.dest / "python" / "python.exe", step, say, small=True)
                except Cancelled:
                    self.notes.append("FFmpeg was not added. “Add more sounds” in the Start menu offers it again.")
                    return
                except DawError as e:
                    self.notes.append(f"FFmpeg: {e.message} {e.hint}")
            if music:
                begin()
                try:
                    step(0, 1)
                    self.download(self.dest / "python" / "python.exe", step, say)
                except Cancelled:
                    self.notes.append("The instruments for songs are not complete. “Add more sounds” in the Start menu goes on where it stopped.")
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
        godot = next((line["text"] for line in self.found or [] if line["name"] == "Godot" and line["state"] == "ok"), "")
        if godot:
            self.text(f"For your game: Godot {godot.partition(' is here')[0]} is ready. Ask for “all the sounds and music” of your game, and copy the finished folder into your project.")
        self.text(f"Everything you make is saved in  {library.root()}")
        for note in self.notes:
            self.text(note)
        self.buttons(("Finish", self.destroy), ("Open my sounds", lambda: os.startfile(library.root())))  # noqa: S606


class Music(Window):
    """The same download, for later."""

    def __init__(self) -> None:
        super().__init__("CLI DAW: Add more sounds")
        if music_setup.ready() and not music_setup.plan()["download_bytes"]:
            self.ready()
        else:
            self.offer()

    def ready(self) -> None:
        self.page("Songs are ready", 'All instruments are installed. Ask your AI app for a song, or write:\n\n    daw song "tense battle music in a snowy fortress"')
        self.buttons(("Close", self.destroy), *([] if delivery.available() else [("Small game files", self.ffmpeg)]))

    def ffmpeg(self) -> None:
        self.page("Small files for games", f"With FFmpeg, CLI DAW can also make OGG files, which are much smaller than WAV files. It is one download of {small_files.plan()['download_bytes'] / 1e6:.0f} MB.")
        self.text(self.small_terms())
        self.buttons(("Download", lambda: self.run(small=True)), ("Not now", self.leave))

    def offer(self) -> None:
        plan = music_setup.plan()
        count, _ = music_setup.presets()
        self.page("Add more sounds", f"Clean downloads of additional sounds, to add variety to your CLI DAW library. Songs are played with them. One free download of {plan['download_bytes'] / 1e9:.1f} GB. You can stop it at any time, and go on later.")
        ttk.Frame(self.body, height=self.px(8)).pack()
        head, _, rest = FREE.partition(": ")
        self.promise(head, rest[0].upper() + rest[1:])
        self.promise("Every source was checked", f"{len(plan['recorded']['sources'])} collections of real instruments and {count} synth sounds, each marked CC0 by its maker. "
                                                 "Anything unclear was left out, and a file that differs from the one we checked is refused.")
        self.promise("Your songs carry the proof", "Each finished song comes with a rights sheet: which sounds are in it, who made them, and what you may do.")
        self.text(self.terms(plan), "Soft.TLabel")
        self.buttons(("Download", self.run), ("Not now", self.leave), ("See the proof", lambda: self.proof(plan, self.offer)),
                     *([] if delivery.available() else [("Only FFmpeg", self.ffmpeg)]))

    def run(self, small: bool = False) -> None:
        self.page("Adding FFmpeg" if small else "Adding sounds", "You can go on using your computer. Closing this window stops the download, and “Add more sounds” goes on from there.")
        step, say = self.progress()
        self.buttons(("Stop", self.leave))

        def added() -> None:
            self.page("FFmpeg is added", "Games now get small OGG files, and you can export any song or sound as OGG.")
            self.buttons(("Close", self.destroy))

        def failed(message: str, hint: str) -> None:
            self.page("The download stopped", f"{message}\n\n{hint}")
            self.buttons(("Try again", self.ready if music_setup.complete() else self.offer), ("Close", self.destroy))
        self.work(lambda: self.download(Path(sys.executable).with_name("python.exe"), step, say, small), added if small else self.ready, failed)


def main() -> int:
    if "--music-worker" in sys.argv or "--small-worker" in sys.argv:
        return worker(small="--small-worker" in sys.argv)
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

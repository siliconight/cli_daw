"""The window of CLI DAW: everything that it can do, for a person, without an AI app and without a terminal.

Nothing here decides how something sounds. A sentence, a button or a choice goes to the same functions that a command or an AI app calls,
and written rules do the rest. This is also the only place that may use the shelf "No AI" of My Samples, see by_hand.py.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tkinter as tk
from collections.abc import Callable
from contextlib import nullcontext
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any

from . import by_hand, exports, game, library, music_setup, own_sounds, progress, sandbox, settings, starter, studio, taste
from .errors import DawError
from .fx import invent, samples
from .setup_window import Window

SIZE = (900, 720)
ANY = "any"
EFFECTS = {"Swords": "8 sword clashes", "Bows": "6 bow shots", "Doors": "4 doors kicked in", "Monsters": "4 monster roars", "Footsteps": "8 footsteps on gravel",
           "Guns": "6 gunshots", "Explosions": "4 explosions", "Magic": "6 magic spells", "Glass": "6 glass breaking", "Water": "4 water splashes"}
SONGS = {"Battle": "tense battle music in a medieval castle", "Camp": "quiet folk music at a campfire", "Dungeon": "dark and slow music in a cave", "Night city": "late night music with a trip-hop beat",
         "Theme": "a hopeful theme for an adventure"}
GAMES = {"Medieval": "everything for a medieval war game", "Horror": "everything for a horror game", "Futuristic": "everything for a futuristic war game"}
SONG_TYPES = {"mp3": "MP3", "ogg": "OGG", "flac": "FLAC", "midi": "MIDI", "stems": "Stems"}
CHANGES = {"music": "such as “softer drums”, “brighter melody”, “faster” or “less reverb”", "effects": "such as “heavier”, “darker and longer” or “in a cave”"}


def play(path: Path | None) -> None:
    """Through the computer's usual speakers, without waiting for the end. Nothing stops what is playing."""
    import winsound
    if path:
        winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    else:
        winsound.PlaySound(None, 0)


def keep(chosen: list[Path], target: Path) -> list[Path]:
    """Copy files to a folder of the user's, with the sheet that says whose they are. Nothing there is ever replaced."""
    done: list[Path] = []
    versions = {p.parent if (p.parent / "RIGHTS.txt").is_file() else p.parent.parent for p in chosen}  # other file types have a folder of their own
    sheets = {v / "RIGHTS.txt": f"RIGHTS {v.parent.name if v.name.startswith('Version') else v.name}.txt" for v in versions}
    for source, name in [*((p, p.name) for p in chosen), *((s, n) for s, n in sheets.items() if s.is_file())]:
        stem, end = Path(name).stem, Path(name).suffix
        free = next(p for n in range(1, 10000) if not (p := target / (name if n == 1 else f"{stem} {n}{end}")).exists())
        shutil.copyfile(source, free)
        done.append(free)
    return done


def by(private: bool) -> Any:
    """Where a request belongs: with the sounds that no AI may use, or with everything else."""
    return by_hand.working() if private else nullcontext()


def make_effects(text: str, bought: bool, **more: Any) -> dict[str, Any]:
    """One request. With `bought`, it may use every sound of the user's, and what it makes is kept away from AI apps."""
    if not bought:
        return studio.make_effects(text, **more)
    trouble = own_sounds.quietly()  # the shelves that everything shares are read first, in the usual way
    plain, _ = samples.asks_mine(text)
    with by(True):
        done = studio.make_effects((plain or text) + ", using my sounds", **more)
    return {**done, "notes": [*([trouble] if trouble else []), *done["notes"]]}


def work() -> list[dict[str, Any]]:
    """Everything made so far, also what an AI app is not told about."""
    with by(True):
        private = [{**p, "private": True} for p in library.listing("effects")]
    return [*({**p, "private": False} for p in studio.projects()["projects"]), *private]


def files(folder: Path) -> list[Path]:
    """The sounds and songs of a finished version, without its stems."""
    places = [folder, *(folder / name for name in exports.NAMES.values())]
    return [p for place in places if place.is_dir() for p in sorted(place.iterdir()) if p.suffix.lower() in (".wav", ".mp3", ".ogg", ".flac", ".mid")]


class Files(ttk.Frame):
    """A list to listen to and to choose from."""

    def __init__(self, parent: ttk.Frame, window: Studio, height: int = 6):
        super().__init__(parent)
        self.window, self.paths = window, dict[str, Path]()
        row = ttk.Frame(self)
        row.pack(side="bottom", fill="x", pady=(window.px(6), 0))
        self.actions = [ttk.Button(row, text=text, command=action) for text, action in
                        (("Play", self.listen), ("Stop playing", lambda: play(None)), ("Save chosen...", self.save), ("Open folder", self.open))]
        for button in self.actions:
            button.pack(side="left", padx=(0, window.px(6)))
        self.list = ttk.Treeview(self, height=height, selectmode="extended", show="tree")
        bar = ttk.Scrollbar(self, command=self.list.yview)
        self.list.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.list.pack(side="left", fill="both", expand=True)
        for key in ("<Double-1>", "<Return>", "<space>"):
            self.list.bind(key, lambda _: self.listen())
        self.show([])

    def show(self, paths: list[Path]) -> None:
        self.list.delete(*self.list.get_children())
        self.paths = {self.list.insert("", "end", text=p.name if p.suffix.lower() != ".wav" else p.stem.replace("_", " ")): p for p in paths}
        if self.paths:
            self.list.selection_set(first := next(iter(self.paths)))
            self.list.focus(first)
        for button in self.actions:
            button.configure(state="normal" if self.paths else "disabled")

    def chosen(self) -> list[Path]:
        return [self.paths[i] for i in self.list.selection() if i in self.paths]

    def listen(self) -> None:
        for path in self.chosen()[:1]:
            if path.suffix.lower() == ".wav":
                play(path)
            else:
                os.startfile(path)  # the user's own player

    def save(self) -> None:
        if not (picked := self.chosen()):
            self.window.say("Choose something in the list first. Hold Ctrl to choose several.")
        elif target := filedialog.askdirectory(parent=self.window, title="Where should it go?"):
            try:
                keep(picked, Path(target))
            except OSError:
                self.window.say("It could not be saved there. Choose another folder.")
            else:
                self.window.say(f"Saved {len(picked)} to {target}, with a sheet that says where the sounds came from.")

    def open(self) -> None:
        if self.paths:
            os.startfile(next(iter(self.paths.values())).parent)


class Tab(ttk.Frame):
    title = ""

    def __init__(self, window: Studio):
        super().__init__(window.tabs, padding=window.px(18))
        self.window = window
        window.tabs.add(self, text=self.title)
        self.build()

    def build(self) -> None: ...

    def seen(self) -> None:
        """Called each time the tab comes to the front."""

    def label(self, text: str, style: str = "TLabel") -> ttk.Label:
        label = ttk.Label(self, text=text, style=style, wraplength=self.window.px(SIZE[0] - 80), justify="left")
        label.pack(anchor="w", pady=(0, self.window.px(6)))
        return label

    def row(self, parent: ttk.Frame | None = None) -> ttk.Frame:
        row = ttk.Frame(parent or self)
        row.pack(fill="x", pady=(0, self.window.px(8)))
        return row

    def ideas(self, known: dict[str, str], wish: tk.StringVar) -> None:
        box = self.row()
        for n, (name, words) in enumerate(known.items()):
            ttk.Button(box, text=name, command=lambda words=words: wish.set(words)).grid(row=n // 5, column=n % 5, sticky="ew", padx=(0, self.window.px(6)), pady=(0, self.window.px(4)))
            box.columnconfigure(n % 5, weight=1, uniform="idea")

    def sentence(self, wish: tk.StringVar, action: Callable[[], None], button: str) -> None:
        row = self.row()
        ttk.Button(row, text=button, command=action).pack(side="right", padx=(self.window.px(6), 0))
        field = ttk.Entry(row, textvariable=wish, font=("Segoe UI", 12))
        field.pack(side="left", fill="x", expand=True)
        field.bind("<Return>", lambda _: action())

    def choices(self, schema: dict[str, Any], leave: tuple[str, ...] = ()) -> dict[str, tk.StringVar]:
        """A small list for every choice with fixed answers. "any" leaves it open."""
        box, found = self.row(), {}
        named = {k: v for k, v in schema["properties"].items() if k not in leave}
        for n, (name, about) in enumerate(named.items()):
            options = [ANY, "yes", "no"] if about["type"] == "boolean" else [ANY, *(about.get("enum") or about["items"]["enum"])]
            found[name] = tk.StringVar(self, ANY)
            cell = ttk.Frame(box)
            cell.grid(row=n // 5, column=n % 5, sticky="ew", padx=(0, self.window.px(6)), pady=(0, self.window.px(4)))
            ttk.Label(cell, text=name.capitalize(), style="Soft.TLabel").pack(anchor="w")
            ttk.Combobox(cell, textvariable=found[name], values=options, state="readonly", width=12).pack(fill="x")
            box.columnconfigure(n % 5, weight=1, uniform="choice")
        return found


def picked(found: dict[str, tk.StringVar]) -> dict[str, Any]:
    """The choices that somebody made, as the program knows them."""
    given = {k: v.get() for k, v in found.items() if v.get() != ANY}
    return {k: [v] if k == "mood" else v == "yes" if k in ("drums", "loop") else v for k, v in given.items()}


class Effects(Tab):
    title = "Sound effects"

    def build(self) -> None:
        self.wish, self.bought = tk.StringVar(self), tk.BooleanVar(self, False)
        self.label("Say what you want to hear, press an idea, or pick from the lists below.")
        self.ideas(EFFECTS, self.wish)
        self.sentence(self.wish, self.make, "Make")
        self.chosen = self.choices(settings.effect_schema())
        row = self.row()
        ttk.Checkbutton(row, text="Use my bought sounds. What comes out is kept away from AI apps", variable=self.bought).pack(side="left")
        for text, action in (("My Samples...", self.mine), ("Build from parts...", lambda: Parts(self.window, self)), ("Basic sounds", self.basics)):
            ttk.Button(row, text=text, command=action).pack(side="right", padx=(self.window.px(6), 0))
        self.files = Files(self, self.window)
        self.files.pack(fill="both", expand=True)

    def make(self) -> None:
        text, choices, bought = " ".join(self.wish.get().split()), picked(self.chosen), self.bought.get()
        if not text and "kind" not in choices:
            self.window.say("Say what it should sound like first, such as “heavy footsteps on gravel”, or choose a kind.")
            return
        self.window.do(lambda: make_effects(text, bought, choices=choices or None), self.show)

    def basics(self) -> None:
        """The 200 simple sounds that are here already, or those that fit the sentence."""
        words = self.wish.get().strip()

        def show(found: dict[str, Any]) -> None:
            names = found["sounds"] if isinstance(found["sounds"], list) else []
            here = [p for p in sorted(Path(found["folder"]).rglob("*")) if p.suffix.lower() in (".wav", ".ogg")]
            wanted = {Path(f).name for s in names for f in s["files"]}
            self.files.show([p for p in here if not wanted or p.name in wanted])
            self.window.say(f"{found['count']} basic sounds. They are simple and synthesized, to fall back on. Free to use and sell.")
        self.window.do(lambda: starter.basic_sounds(words), show)  # they are made here when the program came without them

    def mine(self) -> None:
        def job() -> dict[str, Any]:
            with by(True):
                own_sounds.sync()
                private = [k for k, v in samples.load().items() if v["origin"].get("said") == by_hand.SHELF]
            return {**studio.my_samples(), "private": private}

        def show(found: dict[str, Any]) -> None:
            lines = [f"{shelf}: {count} sounds" for shelf, count in {**found["shelves"], by_hand.SHELF: len(found["private"])}.items()]
            lines += ["", f"Instruments: {', '.join(found['instruments']) or 'none'}", "", "Say one of these words, and the sound is found:"]
            lines += [f"  {s['name'].replace('_', ' ')}" for s in found["sounds"]] + [f"  {n.replace('_', ' ')}  ({by_hand.SHELF})" for n in found["private"][:200]]
            lines += ["", "Left out:", *(f"  {x['file']}: {x['reason']}" for x in found["left_out"])] if found["left_out"] else []
            Reader(self.window, "My Samples", "\n".join([*lines, "", found["notice"]]), ("Open folder", lambda: os.startfile(own_sounds.folder())))
            self.window.say("Put your files into the folder that is true for them, and open this list again.")
        self.window.do(job, show)

    def show(self, result: dict[str, Any]) -> None:
        self.files.show([Path(result["folder"]) / s["file"] for made in result["sounds"].values() for s in made if s["file"]])
        self.window.say(" ".join([f"{len(self.files.paths)} made. Double-click one to hear it.", clear(result), *missed(result), *result["notes"]]))


class Songs(Tab):
    title = "Songs"

    def build(self) -> None:
        self.wish, self.minutes = tk.StringVar(self), tk.StringVar(self, "1.5")
        self.label("Describe the scene and the mood, press an idea, or pick from the lists below. A song takes several minutes, and you can go on with other things on your computer.")
        self.ideas(SONGS, self.wish)
        self.sentence(self.wish, self.make, "Make")
        self.chosen = self.choices(settings.SONG, ("bpm", "minutes"))
        row = self.row()
        ttk.Label(row, text="Minutes").pack(side="left")
        ttk.Spinbox(row, textvariable=self.minutes, from_=0.25, to=6, increment=0.25, width=6).pack(side="left", padx=self.window.px(8))
        ttk.Label(row, text="Also as").pack(side="left", padx=(self.window.px(14), 0))
        self.types = {k: tk.BooleanVar(self, k == "stems") for k in SONG_TYPES}
        for k, name in SONG_TYPES.items():
            ttk.Checkbutton(row, text=name, variable=self.types[k]).pack(side="left", padx=(self.window.px(8), 0))
        self.more = ttk.Button(row, text="Add more sounds...", command=add_sounds)
        self.files = Files(self, self.window)
        self.files.pack(fill="both", expand=True)

    def seen(self) -> None:
        if music_setup.ready():
            self.more.pack_forget()
        else:
            self.more.pack(side="right")
            self.window.say("Songs need free instruments that are downloaded once, about 5.4 GB. Press “Add more sounds...”.")

    def make(self) -> None:
        text, choices = " ".join(self.wish.get().split()), picked(self.chosen)
        try:
            minutes = float(self.minutes.get().replace(",", "."))
        except ValueError:
            minutes = 0
        if not text and not choices:
            self.window.say("Describe the music first, such as “calm music for a village at dawn”, or choose a mood.")
        elif not 0.25 <= minutes <= 6:
            self.window.say("A song can be 0.25 to 6 minutes long.")
        else:
            types = ["wav", *(k for k, v in self.types.items() if v.get())]
            self.window.do(lambda: studio.make_song(text, minutes=minutes, choices=choices or None, export=types), self.show)

    def show(self, result: dict[str, Any]) -> None:
        songs = result["songs"]
        self.files.show([p for s in songs for p in files(Path(s["folder"]))])
        left = [w for s in songs for w in s["checked"].get("left", [])]
        self.window.say(" ".join([f"{'Your song is' if len(songs) == 1 else f'{len(songs)} songs are'} ready.", clear(songs[0]), *missed(result), *result.get("notes", []), *left[:2],
                                  "To change it, go to “My work”."]))


class Games(Tab):
    title = "Whole game"

    def build(self) -> None:
        self.wish, self.name, self.small = tk.StringVar(self), tk.StringVar(self), tk.BooleanVar(self, True)
        self.label("One sentence about the game gives a list of all the music and sounds that it needs. Making them can take an hour or more. You can stop at any time, and it goes on where it was.")
        self.ideas(GAMES, self.wish)
        self.sentence(self.wish, self.plan, "Plan")
        row = self.row()
        ttk.Label(row, text="Game").pack(side="left")
        self.known = ttk.Combobox(row, textvariable=self.name, state="readonly", width=34)
        self.known.pack(side="left", padx=self.window.px(8))
        self.known.bind("<<ComboboxSelected>>", lambda _: self.look())
        ttk.Checkbutton(row, text="Small files (OGG, needs FFmpeg)", variable=self.small).pack(side="left", padx=self.window.px(8))
        row = ttk.Frame(self)
        row.pack(side="bottom", fill="x", pady=(self.window.px(8), 0))
        for text, action in (("Make what is missing", self.make), ("Leave out chosen", self.leave_out), ("Open folder", self.open)):
            ttk.Button(row, text=text, command=action).pack(side="left", padx=(0, self.window.px(6)))
        self.facts: dict[str, Any] = {}
        self.list = ttk.Treeview(self, columns=("asked", "state"), selectmode="extended", height=12)
        for column, text, wide in (("#0", "Piece", 210), ("asked", "What is asked for", 480), ("state", "", 90)):
            self.list.heading(column, text=text, anchor="w")
            self.list.column(column, width=self.window.px(wide), stretch=column == "asked")
        self.list.pack(fill="both", expand=True)

    def seen(self) -> None:
        self.known.configure(values=[p["name"] for p in library.listing(game.KIND)])

    def show(self, facts: dict[str, Any]) -> None:
        self.facts = facts
        self.name.set(facts["game"])
        self.small.set(facts["files"] == "small")
        self.list.delete(*self.list.get_children())
        for p in facts["pieces"]:
            self.list.insert("", "end", iid=p["id"], text=p["id"].replace("_", " "), values=(p["request"], "done" if p["done"] else "to make"))
        self.seen()
        need = " It has songs, which need “Add more sounds” first." if facts["needs_music_setup"] else ""
        self.window.say(f"{len(facts['pieces'])} pieces, {facts['left']} still to make: about {facts['minutes_left']} minutes.{need}" if facts["left"] else "Everything is made.")

    def look(self) -> None:
        self.window.quick(lambda: self.show(game.show(self.name.get())))

    def plan(self) -> None:
        self.window.quick(lambda: self.show(game.plan(self.wish.get())))

    def leave_out(self) -> None:
        """A shorter list is a new plan, because nothing of the old one may get lost."""
        gone = set(self.list.selection())
        if not gone or not self.facts:
            self.window.say("Choose the pieces that you do not need first. Hold Ctrl to choose several.")
        elif any(p["done"] for p in self.facts["pieces"]):
            self.window.say("Some pieces are made already. Leave pieces out before you make the first one, or plan a new game.")
        else:
            left = [i["id"] for i in game._items(self.facts["request"]) if i["id"] in gone or i["id"] not in {p["id"] for p in self.facts["pieces"]}]
            self.window.quick(lambda: self.show(game.plan(self.facts["request"], leave_out=left)))

    def make(self) -> None:
        name = self.name.get()
        if not name:
            self.window.say("Plan a game first, or choose one from the list.")
            return
        size = "small" if self.small.get() else "wav"

        def done(result: dict[str, Any]) -> None:
            self.show(game.show(name))
            if result["failed"]:
                self.window.say(f"{len(result['failed'])} pieces could not be made: {result['failed'][0]['piece'].replace('_', ' ')}: {result['failed'][0]['reason']}")
        self.window.do(lambda: game.make(name, files=size), done, lambda: self.window.quick(lambda: self.show(game.show(name))))

    def open(self) -> None:
        if self.name.get():
            self.window.quick(lambda: os.startfile(library.find(game.KIND, self.name.get())))


class Work(Tab):
    title = "My work"

    def build(self) -> None:
        self.projects: dict[str, dict[str, Any]] = {}
        self.wish, self.sound, self.kind = tk.StringVar(self), tk.StringVar(self), tk.StringVar(self, "mp3")
        halves = ttk.Frame(self)
        halves.pack(fill="both", expand=True)
        left = ttk.Frame(halves)
        left.pack(side="left", fill="y", padx=(0, self.window.px(12)))
        self.list = ttk.Treeview(left, columns=("kind",), selectmode="browse", height=12)
        self.list.heading("#0", text="Project", anchor="w")
        self.list.heading("kind", text="", anchor="w")
        self.list.column("#0", width=self.window.px(225))
        self.list.column("kind", width=self.window.px(95), stretch=False)
        bar = ttk.Scrollbar(left, command=self.list.yview)
        self.list.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.list.pack(fill="both", expand=True)
        self.list.bind("<<TreeviewSelect>>", lambda _: self.look())
        self.files = Files(halves, self.window)
        self.files.pack(side="left", fill="both", expand=True)
        self.about = self.label("", "Soft.TLabel")
        row = self.row()
        ttk.Label(row, text="Change").pack(side="left")
        self.sounds = ttk.Combobox(row, textvariable=self.sound, state="readonly", width=22)
        ttk.Button(row, text="Undo last change", command=self.undo).pack(side="right", padx=(self.window.px(6), 0))
        ttk.Button(row, text="Change", command=self.change).pack(side="right", padx=(self.window.px(6), 0))
        self.field = ttk.Entry(row, textvariable=self.wish, font=("Segoe UI", 11))
        self.field.pack(side="left", fill="x", expand=True, padx=(self.window.px(8), 0))
        self.field.bind("<Return>", lambda _: self.change())
        row = self.row()
        ttk.Label(row, text="Export as").pack(side="left")
        self.kinds = ttk.Combobox(row, textvariable=self.kind, state="readonly", width=10)
        self.kinds.pack(side="left", padx=self.window.px(8))
        ttk.Button(row, text="Export", command=self.export).pack(side="left")
        self.numbers = ttk.Button(row, text="Measure...", command=self.measure)
        self.numbers.pack(side="right")

    def seen(self) -> None:
        if self.window.busy:
            return
        chosen = self.project()
        self.list.delete(*self.list.get_children())
        self.projects = {}
        for p in work():
            what = "kept from AI" if p["private"] else "song" if p["kind"] == "music" else "effects"
            self.projects[self.list.insert("", "end", text=p["name"], values=(what,))] = p
        again = next((i for i, p in self.projects.items() if chosen and (p["name"], p["private"]) == (chosen["name"], chosen["private"])), next(iter(self.projects), ""))
        if again:
            self.list.selection_set(again)
        else:
            self.files.show([])
            self.about.configure(text="Nothing has been made yet.")

    def project(self) -> dict[str, Any] | None:
        return next((self.projects[i] for i in self.list.selection() if i in self.projects), None)

    def look(self) -> None:
        if self.window.busy or not (p := self.project()):
            return
        self.files.show(files(Path(p["folder"])))
        self.kinds.configure(values=[k for k in exports.KINDS if k != "wav" and (p["kind"] == "music" or k not in exports.SONGS_ONLY)])
        self.about.configure(text=f"{p['name']}: version {p['versions']}. Say what should change, {CHANGES[p['kind']]}.")
        self.sounds.pack_forget()
        self.numbers.configure(state="normal" if p["kind"] == "music" else "disabled")
        if p["kind"] == "effects":
            with by(p["private"]):
                known = [*studio.show_effects(p["name"])["sounds"]]
            self.sounds.configure(values=known)
            self.sound.set(known[0] if known else "")
            self.sounds.pack(side="left", padx=(self.window.px(8), 0), before=self.field)

    def run(self, action: Callable[[str], dict[str, Any]], said: Callable[[dict[str, Any]], str]) -> None:
        if not (p := self.project()):
            self.window.say("Choose a project first.")
            return

        def job() -> dict[str, Any]:
            with by(p["private"]):
                return action(p["name"])

        def done(result: dict[str, Any]) -> None:
            self.seen()
            self.window.say(said(result))
        self.window.do(job, done)

    def change(self) -> None:
        text, sound, p = " ".join(self.wish.get().split()), self.sound.get(), self.project()
        if not text or not p:
            self.window.say(f"Choose a project and say what should change, {CHANGES[p['kind'] if p else 'music']}.")
            return
        self.run((lambda name: studio.change_song(name, text)) if p["kind"] == "music" else (lambda name: studio.change_effects(name, sound, text)),
                 lambda r: " ".join(["Changed, as a new version. The earlier one is still there.", *missed(r), *r.get("notes", []), *map(str, r.get("learned") or [])]))

    def measure(self) -> None:
        """What is in a song, in numbers, to find where something is off."""
        if p := self.project():
            self.window.do(lambda: studio.measure(p["name"]), lambda found: Reader(self.window, f"{p['name']} in numbers", outline(found)))

    def undo(self) -> None:
        self.run(studio.undo, lambda r: "Undone, as a new version.")

    def export(self) -> None:
        kind = self.kind.get()
        self.run(lambda name: studio.export(name, kind), lambda r: " ".join([f"Added: {', '.join(r['files'])}." if r["files"] else "It is there already.", *r["notes"]]))


class Taste(Tab):
    title = "My taste"

    def build(self) -> None:
        self.wish, self.kind, self.only = tk.StringVar(self), tk.StringVar(self, "songs"), tk.StringVar(self)
        self.label("Rules that every new song or sound follows, such as “softer drums” for songs or “darker, crunchy” for effects. What you ask for in a sentence still counts more. Updates never change this list.")
        self.sentence(self.wish, self.add, "Add")
        row = self.row()
        for kind in ("songs", "effects"):
            ttk.Radiobutton(row, text=f"For {kind}", value=kind, variable=self.kind).pack(side="left", padx=(0, self.window.px(10)))
        ttk.Label(row, text="Only for (leave empty for all)").pack(side="left", padx=(self.window.px(14), self.window.px(6)))
        ttk.Entry(row, textvariable=self.only, width=20).pack(side="left")
        ttk.Button(row, text="Forget everything", command=self.forget_all).pack(side="right", padx=(self.window.px(6), 0))
        ttk.Button(row, text="Forget chosen", command=self.forget).pack(side="right")
        self.list = ttk.Treeview(self, columns=("kind", "how"), height=12)
        for column, text, wide in (("#0", "Rule", 480), ("kind", "For", 90), ("how", "", 200)):
            self.list.heading(column, text=text, anchor="w")
            self.list.column(column, width=self.window.px(wide), stretch=column == "#0")
        self.list.pack(fill="both", expand=True)

    def seen(self) -> None:
        def fill() -> None:
            self.list.delete(*self.list.get_children())
            for r in taste.show()["rules"]:
                self.list.insert("", "end", iid=str(r["number"]), text=r["rule"], values=(r["kind"], r["how"]))
        self.window.quick(fill)

    def add(self) -> None:
        def go() -> None:
            done = taste.remember(self.wish.get(), self.kind.get(), self.only.get())
            self.wish.set("")
            self.seen()
            self.window.say(f"From now on: {done['remembered']}." + (f" This took the place of: {', '.join(done['replaced'])}." if done["replaced"] else ""))
        self.window.quick(go)

    def forget(self) -> None:
        def go() -> None:
            for number in self.list.selection():
                taste.forget(int(number))
            self.seen()
        self.window.quick(go)

    def forget_all(self) -> None:
        if self.list.get_children() and messagebox.askyesno("My taste", "Forget every rule? The old list is kept in a file.", parent=self.window):
            self.window.quick(lambda: (taste.forget(everything=True), self.seen()))


class Reader(tk.Toplevel):
    """A text to read in a window of its own."""

    def __init__(self, window: Studio, title: str, text: str, *actions: tuple[str, Callable[[], object]]):
        super().__init__(window)
        self.title(title)
        self.transient(window)
        frame = ttk.Frame(self, padding=window.px(14))
        frame.pack(fill="both", expand=True)
        row = ttk.Frame(frame)
        row.pack(side="bottom", fill="x", pady=(window.px(8), 0))
        for name, action in (("Close", self.destroy), *actions):
            ttk.Button(row, text=name, command=action).pack(side="right", padx=(window.px(6), 0))
        self.text = tk.Text(frame, wrap="word", width=92, height=28, font=("Segoe UI", 10), relief="flat", padx=8, pady=6)
        bar = ttk.Scrollbar(frame, command=self.text.yview)
        self.text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.insert("1.0", text)
        self.text.configure(state="disabled")


class Parts(tk.Toplevel):
    """A sound that nobody wrote a recipe for, put together from what happens in it."""

    ROWS = 5

    def __init__(self, window: Studio, tab: Effects):
        super().__init__(window)
        self.window, self.tab = window, tab
        self.title("Build from parts")
        self.transient(window)
        px, body = window.px, ttk.Frame(self, padding=window.px(18))
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="What happens, in what material, and when. Parts may overlap. Leave a row empty if you do not need it.").grid(row=0, column=0, columnspan=5, sticky="w", pady=(0, px(8)))
        for n, text in enumerate(("What it does", "Material", "Size", "Begins at (s)", "Lasts (s)")):
            ttk.Label(body, text=text, style="Soft.TLabel").grid(row=1, column=n, sticky="w")
        self.rows = []
        for n in range(self.ROWS):
            row = [tk.StringVar(self, v) for v in ("", "", "medium", "0", "")]
            for c, (var, values) in enumerate(zip(row, (["", *invent.ACTS], ["", *invent.STUFF], [*invent.SIZES], None, None))):
                cell = ttk.Combobox(body, textvariable=var, values=values, state="readonly", width=14) if values else ttk.Entry(body, textvariable=var, width=8)
                cell.grid(row=n + 2, column=c, sticky="ew", padx=(0, px(6)), pady=(0, px(5)))
            self.rows.append(row)
        self.name, self.how = tk.StringVar(self), tk.StringVar(self)
        for n, (text, var) in enumerate((("Name", self.name), ("Character and place, such as “heavy, dark, in a cave”", self.how))):
            ttk.Label(body, text=text).grid(row=8 + n, column=0, columnspan=2, sticky="w", pady=(px(6), 0))
            ttk.Entry(body, textvariable=var).grid(row=8 + n, column=2, columnspan=3, sticky="ew", pady=(px(6), 0))
        self.said = ttk.Label(body, style="Soft.TLabel", wraplength=px(560))
        self.said.grid(row=10, column=0, columnspan=4, sticky="w", pady=(px(8), 0))
        ttk.Button(body, text="Make", command=self.make).grid(row=10, column=4, sticky="e", pady=(px(8), 0))

    def parts(self) -> list[dict[str, Any]]:
        made = []
        for does, of, size, at, lasts in ([v.get().strip() for v in row] for row in self.rows):
            if does or of:
                made.append({"does": does, "of": of, "size": size, "at": float(at.replace(",", ".") or 0), **({"seconds": float(lasts.replace(",", "."))} if lasts else {})})
        return made

    def make(self) -> None:
        name, how = self.name.get().strip(), self.how.get().strip()
        try:
            parts = self.parts()
            invent.from_parts(parts)
            if not name:
                raise DawError("invalid_input", "Give the sound a name.")
        except ValueError:
            self.said.configure(text="The times have to be numbers, such as 0.3.")
        except DawError as e:
            self.said.configure(text=e.message)
        else:
            self.destroy()
            self.window.do(lambda: studio.design_effect(name, parts, how, count=3), self.tab.show)


def outline(value: Any, deep: int = 0) -> str:
    """Facts that a program reads, as lines for a person."""
    space = "    " * deep
    if isinstance(value, dict):
        return "\n".join(f"{space}{str(k).replace('_', ' ')}: {v}" if not isinstance(v, (dict, list)) else f"{space}{str(k).replace('_', ' ')}\n{outline(v, deep + 1)}" for k, v in value.items() if v not in ({}, [], None))
    if isinstance(value, list) and not any(isinstance(v, (dict, list)) for v in value):
        return space + ", ".join(map(str, value))
    if isinstance(value, list):
        return "\n".join(outline(v, deep) if isinstance(v, (dict, list)) else f"{space}{v}" for v in value)
    return f"{space}{value}"


def clear(result: dict[str, Any]) -> str:
    """In a few words, what may be done with it."""
    return "Free to use and sell." if result["rights"]["clear_for_commercial_games"] else "Not clear to sell: read RIGHTS.txt in its folder first."


def missed(result: dict[str, Any]) -> list[str]:
    return [f"Not understood: {', '.join(map(str, words))}."] if (words := result.get("not_understood")) else []


def add_sounds() -> None:
    subprocess.Popen([sys.executable, "-m", "cli_daw.setup_window", "--music"])


class Studio(Window):
    def __init__(self) -> None:
        super().__init__("CLI DAW", SIZE)
        library.prepare()
        ttk.Style(self).configure("TRadiobutton", background=self["bg"], font=("Segoe UI", 10))
        self.body.configure(padding=self.px(10))
        self.tabs = ttk.Notebook(self.body)
        self.tabs.pack(fill="both", expand=True)
        self.stop_ = ttk.Button(self.foot, text="Stop", command=self.stop, state="disabled")
        self.stop_.pack(side="right", anchor="n")
        ttk.Button(self.foot, text="What can it make?", command=lambda: Reader(self, "What CLI DAW can make", outline(studio.help_effects()))).pack(side="right", anchor="n", padx=(0, self.px(6)))
        self.bar = ttk.Progressbar(self.foot, maximum=100)
        self.bar.pack(fill="x", padx=(0, self.px(12)))
        self.said = ttk.Label(self.foot, text="No AI is used here: written rules choose recordings, layer them and mix them.", wraplength=self.px(SIZE[0] - 380), justify="left")
        self.said.pack(anchor="w", pady=(self.px(6), 0))
        self.pages = [kind(self) for kind in (Effects, Songs, Games, Work, Taste)]
        self.tabs.bind("<<NotebookTabChanged>>", lambda _: self.front().seen())
        self.closing = False

    def front(self) -> Tab:
        return self.pages[self.tabs.index("current")]

    def say(self, text: str) -> None:
        self.said.configure(text=text if len(text) < 420 else text[:417] + "...")

    def quick(self, action: Callable[[], object]) -> None:
        """Something that takes a moment. What goes wrong is said in plain words."""
        try:
            action()
        except DawError as e:
            self.say(f"{e.message} {plain(e.hint)}".strip())
        except OSError:
            self.say("A file or folder could not be used. Another program may have it open.")

    def do(self, job: Callable[[], dict[str, Any]], done: Callable[[dict[str, Any]], None], stopped: Callable[[], None] = lambda: None) -> None:
        """One long job at a time, beside the window."""
        if self.busy:
            self.say("One thing at a time: wait until this is done, or press Stop.")
            return
        found: dict[str, Any] = {}
        sandbox.STOP.clear()

        def run() -> None:
            try:
                found.update(job())
            except sandbox.Stopped:
                found["stopped"] = True

        def after() -> None:
            self.rest()
            if self.closing:
                self.destroy()
            elif found.get("stopped"):
                stopped()
                self.say("Stopped. What was half made is gone. Everything that was finished before is still there.")
            else:
                self.say("Done.")
                self.quick(lambda: done(found))
            if not self.closing and isinstance(self.front(), Work):
                self.front().seen()  # it was not looked at while the work went on

        def failed(message: str, hint: str) -> None:
            self.rest()
            if self.closing:
                self.destroy()
            else:
                self.say(f"{message} {plain(hint)}".strip())
        self.say("Getting ready.")
        self.stop_.configure(state="normal")
        self.work(run, after, failed)
        self.watch()

    def rest(self) -> None:
        sandbox.STOP.clear()
        self.bar.configure(value=0)
        self.stop_.configure(state="disabled")

    def watch(self) -> None:
        """Show how far the work is, twice a second."""
        if not self.busy or not self._next:
            return
        if (now := progress.facts()) and not sandbox.STOP.is_set():
            self.bar.configure(value=now["percent"])
            self.say(f"{progress._piece(now)}{now['now']} {progress.left(now['seconds_left']).capitalize()}.")
        self.after(500, self.watch)

    def stop(self) -> None:
        if self.busy:
            sandbox.STOP.set()
            self.say("Stopping...")

    def leave(self) -> None:
        """Closing during work ends the work first, so that nothing half made is left behind."""
        play(None)
        if self.busy:
            self.closing = True
            self.stop()
        else:
            self.destroy()


def plain(hint: str) -> str:
    """Advice without the parts that are for a terminal or an AI app."""
    return " ".join(s for s in re.split(r"(?<=[.!?])\s+", hint) if not re.search(r"'daw |--\w|\b[a-z]+_[a-z_]+\b", s))


def main() -> int:
    by_hand.begin()
    window = Studio()
    if "--check" in sys.argv:  # for the trial of a package: everything is there and can be drawn
        window.update()
        window.destroy()
        return 0
    window.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())

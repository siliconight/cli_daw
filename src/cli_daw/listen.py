"""Judges a finished export by its audio, against what each part of the song was meant to do.

It only reports what can be measured, with the time and the evidence. It cannot hear: mood, feel and
taste are listed as not assessed, together with the places where a person should listen.
"""

from __future__ import annotations

import json
import random
import wave
from pathlib import Path
from typing import Any

import numpy as np

from . import bounce, meter
from .errors import DawError
from .project import Project
from .song import Song
from .timeline import Timeline
from .wavefile import decode

POKES = 6.0  # dB above everything else. Our own mixes aim for 2
WINDOW = 4  # seconds in each step of the spectrum over time
DRUMS = ("kick", "snare", "hat", "perc")
NOT_ASSESSED = {"vibe": "Whether it feels the way you asked", "feel": "Whether the playing moves you",
                "groove": "Whether the rhythm makes you nod", "sound": "Whether the instruments sound real and suit each other"}


def _export(project: Project) -> Path:
    """The newest export of this revision that has its parts, or a new one."""
    for folder in sorted((project.root / "renders").glob("*"), key=lambda p: p.name, reverse=True):
        manifest = folder / "render_manifest.json"
        if manifest.is_file() and any((folder / "stems").glob("*.wav")):
            made = json.loads(manifest.read_text(encoding="utf-8"))
            if made.get("revision") == project.head["revision"] and made.get("kind") == "bounce":
                return folder
    return Path(bounce.run(project, stems=True)["folder"])


def _clock(seconds: float) -> str:
    return f"{int(seconds // 60)}:{int(seconds % 60):02}"


def _shares(parts: dict[str, np.ndarray], span: tuple[float, float], rate: int) -> list[dict[str, float]]:
    """For each frequency band at the high point: how much of its energy each part brings, in percent.

    Sharing a band is not a fault. It shows where to listen when something is hard to hear.
    """
    heard = {p: x[int(span[0] * rate):int(span[1] * rate)] for p, x in parts.items()}
    result = []
    levels = {p: [10 ** (b / 10) * float((x**2).mean() + 1e-12) for b in meter.bands(x, rate)] for p, x in heard.items()}
    for i in range(len(meter.BANDS)):
        power = {p: v[i] for p, v in levels.items()}
        whole = sum(power.values())
        result.append({p: round(100 * v / whole) for p, v in sorted(power.items(), key=lambda i: -i[1]) if v / whole >= 0.05})
    return result


def _written(song: Song, clock: Timeline, begin: float, end: float, rate: int) -> bool:
    """Whether a note was meant to start between two moments."""
    for track in song["tracks"]:
        for clip in track.get("clips", []):
            for n in song["patterns"].get(clip.get("pattern", ""), {}).get("notes", []) if not track.get("mute") else []:
                if n["tick"] < clip["length_ticks"] and begin < clock.sample(clip["start_tick"] + n["tick"]) / rate < end:
                    return True
    return False


def judge(song: Song, master: np.ndarray, parts: dict[str, np.ndarray], rate: int) -> dict[str, Any]:
    """Findings from the audio. `parts` holds each stem by its part's name."""
    made = song.get("composition")
    if not made:
        raise DawError("not_composed", "This project was not written by the composer, so its aims are not known.",
                       "Start one with 'daw compose'.")
    clock, plan = Timeline(song), made["plan"]["sections"]
    findings: list[dict[str, Any]] = []

    def find(kind: str, a: float, b: float, what: str, matters: str, test: str, **more: Any) -> None:
        findings.append({"kind": kind, "start_seconds": round(a, 1), "end_seconds": round(b, 1), "observation": what,
                         "why_it_matters": matters, "try": test, "evidence": "measured from the audio", **more})

    def cut(audio: np.ndarray, a: float, b: float) -> np.ndarray:
        return audio[int(a * rate):max(int(a * rate) + rate // 2, int(b * rate))]

    times = [tuple(clock.sample(clock.tick(s["start_bar"] + n)) / rate for n in (0, s["bars"])) for s in plan]
    end = times[-1][1]
    # Is the file whole?
    top = np.abs(master).max(1)
    flat = np.convolve(top >= 0.999, np.ones(4), "valid") >= 4
    if flat.any():
        at = float(np.argmax(flat)) / rate
        find("technical", at, at, "Several samples in a row sit at full scale.", "This can be heard as crackling.", "Lower the master by 2 dB.")
    bar = (clock.sample(clock.tick(2)) - clock.sample(clock.tick(1))) / rate  # seconds
    blocks = top[:int(end * rate) // (rate // 2) * (rate // 2)].reshape(-1, rate // 2).max(1)
    quiet = blocks < 10 ** (-55 / 20)
    for i in range(2, len(quiet) - 2):
        if quiet[i:i + 3].all() and not quiet[i - 1]:
            stop = i + int(np.argmin(np.append(quiet[i:], False)))
            if stop / 2 - i / 2 <= bar + 0.5 and not _written(song, clock, i / 2 + 0.6, stop / 2 - 0.6, rate):
                continue  # the players hold their breath, as it was written
            find("technical", i / 2, i / 2 + 1.5, "The music stops for more than a second.", "It may sound like a mistake.", "Check which parts play here.")
    # Does it travel as planned?
    levels = [round(meter.loudness(cut(master, a, b), rate), 1) for a, b in times]
    tones = [meter.bands(cut(master, a, b), rate) for a, b in times]
    playing = [{p for p, x in parts.items() if p not in ("space", "far", "echo") and meter.db((cut(x, a, b) ** 2).mean()) > -55} for a, b in times]
    peak = max(range(len(plan)), key=lambda i: plan[i]["energy"])
    calm = min(range(len(plan)), key=lambda i: plan[i]["energy"])
    if levels[peak] < max(levels) - 1:
        loud = levels.index(max(levels))
        find("journey", *times[peak], f"The high point is {max(levels) - levels[peak]:.1f} dB quieter than {plan[loud]['name']}.",
             "The song does not arrive where it was meant to.", f"Play {plan[loud]['name']} softer, or with fewer parts.")
    if plan[peak]["energy"] - plan[calm]["energy"] >= 0.4 and levels[peak] - levels[calm] < 3:
        find("journey", *times[calm], f"{plan[calm]['name']} is only {levels[peak] - levels[calm]:.1f} dB quieter than the high point.",
             "It was meant to be calm, so the rise has little effect.", "Play it softer, or take a part out.")
    for i in range(len(plan) - 1):
        change = max(abs(x - y) for x, y in zip(tones[i], tones[i + 1]))
        if abs(levels[i] - levels[i + 1]) < 1 and change < 2 and playing[i] == playing[i + 1]:
            find("contrast", times[i][1] - 4, times[i][1] + 4, f"{plan[i]['name']} and {plan[i + 1]['name']} have the same level, tone and players.",
                 "The new section may go unnoticed.", "Change who plays, the register or the density.")
    # Can the melody be followed?
    leads = []
    if "lead" in parts:
        for i, (a, b) in enumerate(times):
            if "lead" not in playing[i] or plan[i].get("bars") == 1:  # in the last bar everything rings out together, and nothing leads
                continue
            margin = meter.margin(cut(parts["lead"], a, b), sum(cut(x, a, b) for p, x in parts.items() if p != "lead"), rate)
            leads.append(margin)
            if margin < -4:
                rivals = {p: meter.presence(cut(x, a, b), 250, 4000, rate) for p, x in parts.items() if p not in ("lead", "space", "far", "echo", "break", *DRUMS)}
                rival = max(rivals, key=rivals.__getitem__) if rivals else "loudest part"
                find("focus", a, b, f"The melody is {-margin:.1f} dB under everything else in its range.",
                     "It is meant to lead here.", f"Lower the {rival} by 2 dB, and compare.")
    # Does it read as one thing? Nobody should stand far above all the others while they play together.
    ground = {p: x for p, x in parts.items() if p not in ("space", "far", "echo", "plate", "break", *DRUMS)}
    sits = [meter.apart({p: cut(x, a, b) for p, x in ground.items()}, rate) for a, b in times]
    for (a, b), here in zip(times, sits):
        for part, s in here.items():
            if s["most"] > (most := POKES + 3 if part == "keys" else POKES):  # one who plays with both hands may carry a song
                find("apart", a, b, f"The {part} stands up to {s['most']:.0f} dB above all other parts together.",
                     "It may sound like a separate thing on top of the music.", f"Lower the {part} by 2 dB here, or give it more of the shared room.",
                     part=part, by=round(s["most"] - most, 1))
    # What is left when both speakers become one?
    for part, audio in {**parts, "whole mix": master}.items():
        both, middle = float((audio**2).mean()), float((audio.mean(1) ** 2).mean())
        if part not in ("space", "far", "echo") and both > 1e-7 and (loss := meter.db(both) - meter.db(middle)) > 4.5:  # unrelated sides lose 3 dB, which is harmless
            find("mono", 0, end, f"The {part} loses {loss:.1f} dB in mono.", "Phones and many small speakers play one channel.",
                 "Listen in mono first. If the part matters there, use less width.")
    return {"schema_version": 1, "seconds": round(len(master) / rate, 1), "sections": [
        {"name": s["name"], "start_seconds": round(a, 1), "energy": s["energy"], "lufs": level, "tone": tone, "playing": sorted(p)}
        for s, (a, _), level, tone, p in zip(plan, times, levels, tones, playing)],
        "melody_margin_db": leads, "sits": sits, "bands_hz": [list(b) for b in meter.BANDS],
        "spectrum": [{"seconds": i * WINDOW, "level_db": round(meter.db((x**2).mean()), 1), "tone": meter.bands(x, rate)}
                     for i in range(int(len(master) / rate // WINDOW)) if (x := master[i * WINDOW * rate:(i + 1) * WINDOW * rate]).any()],
        "parts_share": _shares(parts, times[peak], rate), "findings": findings, "not_assessed": NOT_ASSESSED,
        "listen_at": [{"seconds": round(times[peak][0], 1), "for": f"does {plan[peak]['name']} feel like the high point?"},
                      {"seconds": round(times[calm][0], 1), "for": f"does {plan[calm]['name']} sound like a person playing?"}]}


def run(project: Project) -> dict[str, Any]:
    folder = _export(project)
    sound = decode((folder / "master.wav").read_bytes())
    parts = {p.stem.split("-", 1)[1].removesuffix("-bus"): meter.read_float(p) for p in sorted((folder / "stems").glob("*.wav"))}
    report = {"export": folder.name, "revision": project.head["revision"], **judge(project.song, sound.samples.astype(np.float64), parts, project.song["sample_rate"])}
    (folder / "listening.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    return report


def compare(new: Project, old: Project, folder: Path) -> dict[str, Any]:
    """Two versions at the same loudness, as clips named A and B in a random order. The louder one gets no advantage."""
    sounds = {}
    for name, project in (("new", new), ("old", old)):
        audio = decode((_export(project) / "master.wav").read_bytes()).samples.astype(np.float64)
        sounds[name] = (audio, meter.loudness(audio, project.song["sample_rate"]), project.song["sample_rate"])
    # Only gain, so nothing is squeezed. If a peak would not fit, both are lowered.
    goal = min(-16.0, *(level - meter.db(np.abs(audio).max() ** 2) - 1 for audio, level, _ in sounds.values()))
    order = ["new", "old"]
    random.shuffle(order)
    folder.mkdir(parents=True, exist_ok=True)
    for letter, name in zip("AB", order):
        audio, level, rate = sounds[name]
        with wave.open(str(folder / f"{letter}.wav"), "wb") as f:
            f.setnchannels(2)
            f.setsampwidth(2)
            f.setframerate(rate)
            f.writeframes(np.rint(audio * 10 ** ((goal - level) / 20) * 32767).astype("<i2").tobytes())
    key = {"matched_lufs": round(goal, 1), "A": order[0], "B": order[1]}
    (folder / "answer.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    return {"folder": str(folder), "matched_lufs": key["matched_lufs"], "answer_file": str(folder / "answer.json")}


def lines(report: dict[str, Any]) -> list[str]:
    result = [f"{_clock(s['start_seconds'])} {s['name']}: {s['lufs']:.1f} LUFS, planned energy {s['energy']:g}, {', '.join(s['playing'])}"
              for s in report["sections"]]
    result += [f"{_clock(f['start_seconds'])}-{_clock(f['end_seconds'])} {f['kind']}: {f['observation']} {f['why_it_matters']} Try: {f['try']}"
               for f in report["findings"]] or ["Nothing measurable stands out."]
    result.append("Not assessed, because this program cannot hear: " + ", ".join(report["not_assessed"]) + ".")
    return result + [f"Listen at {_clock(x['seconds'])}: {x['for']}" for x in report["listen_at"]]

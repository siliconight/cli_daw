"""Writes our own SFZ maps for recorded guitars and old folk instruments: every string in tune, and no note louder than its neighbors.

    python scripts/instrument_maps.py FOLDER

FOLDER holds the sources as their makers publish them: shiny, martin, nylon and ganjo, or lyre and bagpipe, or zither, or pastabass and growlybass. Only what is there is written. Only text comes out of this. The recordings
are measured and never changed, and setup still downloads them from their makers.
"""

from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

from cli_daw import wavefile
from cli_daw.fx import flac

OUT = Path(__file__).parents[1] / "src/cli_daw/recorded/maps"
NOTES = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}
HEAD = """// {title}
// Recorded by {maker}: {url} (CC0-1.0)
// This map is ours: tuning and volume of each note were measured, and are evened out here. The recordings are as published.
"""


def midi(name: str) -> int:
    letter, sign, octave = re.fullmatch(r"([a-gA-G])([#b]?)(\d)", name).groups()  # type: ignore[union-attr]
    return NOTES[letter.lower()] + {"#": 1, "b": -1, "": 0}[sign] + 12 * (int(octave) + 1)


def load(path: Path) -> tuple[np.ndarray, int]:
    audio = (flac if path.suffix == ".flac" else wavefile).decode(path.read_bytes())
    return np.asarray(audio.samples, float).reshape(len(audio.samples), -1).mean(1), audio.rate


def cents(x: np.ndarray, rate: int, note: int) -> float:
    """How far the string is from its note, after the pluck has settled. The first two partials vote with their strength."""
    x = x[int(0.12 * rate):int(0.9 * rate)]
    power = np.abs(np.fft.rfft(x * np.hanning(len(x)), 1 << 19)) ** 2
    freq, wanted, votes = np.arange(len(power)) * rate / (1 << 19), 440 * 2 ** ((note - 69) / 12), []
    for partial in (1, 2):
        near = np.flatnonzero(np.abs(np.log2(np.maximum(freq, 1) / wanted / partial)) < 0.9 / 12)
        peak = near[np.argmax(power[near])]
        votes.append((power[peak], 1200 * np.log2(freq[peak] / wanted / partial)))
    return float(sum(p * c for p, c in votes) / sum(p for p, _ in votes))


def loud(x: np.ndarray, rate: int) -> float:
    """The level of the first half second. Lows count less, as they do for the ear."""
    x = x[:rate // 2]
    power, freq = np.abs(np.fft.rfft(x)) ** 2, np.fft.rfftfreq(len(x), 1 / rate)
    return float(10 * np.log10((power * freq ** 2 / (freq ** 2 + 180 ** 2)).sum() / len(x) ** 2 + 1e-12))


def begins(x: np.ndarray, rate: int) -> int:
    """Where the pluck starts, less 2 ms: recordings that wait would make a strum ragged."""
    e = np.abs(x)
    return max(0, int(np.argmax(e > 0.06 * e.max()) - 0.002 * rate))


def evened(levels: dict[int, float], wanted: float) -> dict[int, float]:
    """The gain for each note, so that levels follow a straight line over the neck."""
    found = np.array(sorted(levels))
    line = np.polyval(np.polyfit(found, [levels[k] for k in found], 1), found) if len(found) > 3 else np.full(len(found), np.mean(list(levels.values())))
    middle = float(np.mean(line))
    return {int(k): round(float(np.clip(wanted + 0.5 * (at - middle) - levels[k], -18, 24)), 1) for k, at in zip(found, line)}


def zones(notes: list[int], low: int, high: int) -> dict[int, tuple[int, int]]:
    notes = sorted(notes)
    edges = [low, *((a + b) // 2 + 1 for a, b in zip(notes, notes[1:])), high + 1]
    return {n: (edges[i], edges[i + 1] - 1) for i, n in enumerate(notes)}


def region(path: str, **settings: object) -> str:
    return "<region> " + " ".join(f"{k}={v}" for k, v in settings.items() if v != "") + f" sample={path}\n"


def shiny(folder: Path) -> str:
    root = next(folder.iterdir())
    takes: dict[tuple[int, int], list[Path]] = defaultdict(list)
    for f in sorted((root / "Samples/acoustic").glob("*_vl*")):
        name, strength = re.match(r"([a-g]b?\d)_vl(\d)", f.name).groups()  # type: ignore[union-attr]
        takes[midi(name), int(strength)].append(f)
    text = HEAD.format(title="Archtop guitar, by its microphone", maker="D. Smolken, Karoryfer Samples", url="https://github.com/sfzinstruments/karoryfer.shinyguitar")
    text += "<global> ampeg_attack=0.0005 ampeg_release=0.18 amp_veltrack=62 pitch_random=2 amp_random=1\n"
    notes = sorted({n for n, _ in takes})
    where, cuts, highest = zones(notes, 36, 88), (0, 44, 72, 100, 127), {}
    for strength in (1, 2, 3, 4):
        heard = {n: [load(f) for f in takes[n, strength]] for n in notes}
        gain = evened({n: float(np.mean([loud(*h) for h in hs])) for n, hs in heard.items()}, -27)
        highest = gain
        text += f"<group> lovel={cuts[strength - 1] + 1} hivel={cuts[strength]} seq_length=4\n"
        for n in notes:
            for i, (f, h) in enumerate(zip(takes[n, strength], heard[n])):
                text += region(f.relative_to(root).as_posix(), seq_position=i + 1, lokey=where[n][0], hikey=where[n][1], pitch_keycenter=n,
                               tune=round(-cents(*h, n)), volume=gain[n], offset=begins(*h) or "")
    text += "<group> trigger=release rt_decay=5 seq_length=5 amp_veltrack=40\n"
    for f in sorted((root / "Samples/acoustic").glob("*_release_*")):
        n, turn = midi(f.name.split("_")[0]), int(re.search(r"rr(\d)", f.name)[1])  # type: ignore[index]
        text += region(f.relative_to(root).as_posix(), seq_position=turn, lokey=where[n][0], hikey=where[n][1], pitch_keycenter=n, volume=round(highest[n] - 3, 1))
    text += "// The hand lies on the strings: 18 to 21 are strokes over all of them. 24 to 27 are knocks on the body.\n"
    for kind, first, turns in (("mute_strings", 18, 5), ("perc_", 24, 4)):
        for i in range(4):
            files = sorted((root / "Samples/acoustic").glob(f"{kind}{i + 1}_rr*"))
            level = np.mean([loud(*load(f)) for f in files])
            text += f"<group> key={first + i} seq_length={turns} amp_veltrack=85 volume={float(np.clip(-29 - level, -18, 20)):.1f}\n"
            text += "".join(region(f.relative_to(root).as_posix(), seq_position=j + 1) for j, f in enumerate(files))
    return text


def single(root: Path, files: dict[int, list[Path]], low: int, high: int, title: str, maker: str, url: str, extra: str) -> str:
    """One strength for each note. The filter opens with force, because a hard pluck is brighter and not only louder."""
    where = zones(list(files), low, high)
    middle = float(np.median([cents(*load(f), n) for n, fs in files.items() for f in fs]))
    kept = {n: [f for f in fs if len(fs) < 2 or abs(cents(*load(f), n) - middle) < 22] or fs for n, fs in files.items()}  # a take that was bent
    files, heard = kept, {n: [load(f) for f in fs] for n, fs in kept.items()}
    gain = evened({n: float(np.mean([loud(*h) for h in hs])) for n, hs in heard.items()}, -27)
    text = HEAD.format(title=title, maker=maker, url=url)
    text += f"<global> ampeg_attack=0.0005 amp_veltrack=75 fil_type=lpf_2p cutoff=1100 fil_veltrack=5200 fil_keytrack=40 pitch_random=3 amp_random=1.5 {extra}\n"
    for n in sorted(files):
        for i, (f, h) in enumerate(zip(files[n], heard[n])):
            turn = {"seq_length": len(files[n]), "seq_position": i + 1} if len(files[n]) > 1 else {}
            text += region(f.relative_to(root).as_posix(), **turn, lokey=where[n][0], hikey=where[n][1], pitch_keycenter=n,
                           tune=round(-cents(*h, n)), volume=gain[n], offset=begins(*h) or "")
    return text


def layered(root: Path, layers: list[tuple[int, dict[int, list[Path]]]], low: int, high: int, title: str, maker: str, url: str, extra: str) -> str:
    """Several ways of touching the string, softest first, each up to a force. They meet at nearly the same level, and force does the rest."""
    text = HEAD.format(title=title, maker=maker, url=url) + f"<global> ampeg_attack=0.0005 pitch_random=3 amp_random=1.5 {extra}\n"
    begin = 1
    for step, (end, files) in enumerate(layers):
        where, heard = zones(list(files), low, high), {n: [load(f) for f in fs] for n, fs in files.items()}
        gain = evened({n: float(np.mean([loud(*h) for h in hs])) for n, hs in heard.items()}, -27 - 2 * (len(layers) - 1 - step))
        for n in sorted(files):
            off = [cents(*h, n) for h in heard[n]]
            off = [c if abs(c - np.median(off)) < 25 else float(np.median(off)) for c in off]  # a take of the same string cannot be that far away: it was misread
            for i, (f, h) in enumerate(zip(files[n], heard[n])):
                text += region(f.relative_to(root).as_posix(), lovel=begin, hivel=end, seq_length=len(files[n]), seq_position=i + 1, lokey=where[n][0], hikey=where[n][1],
                               pitch_keycenter=n, tune=round(-off[i]), volume=gain[n], offset=begins(*h) or "")
        begin = end + 1
    return text


def folk(folder: Path) -> dict[str, str]:
    lyre, pipe = (next((folder / n).iterdir()) for n in ("lyre", "bagpipe"))

    def takes(place: Path, name: str) -> dict[int, list[Path]]:
        found: dict[int, list[Path]] = defaultdict(list)
        for f in sorted(place.glob("*.wav")):
            found[midi(re.search(name, f.name)[1])].append(f)  # type: ignore[index]
        return dict(found)

    def strings(kind: str) -> dict[int, list[Path]]:
        found = takes(lyre / "Samples" / kind, r"cithara_([a-g]b?\d)_")
        return {81 if n == 83 else n: fs for n, fs in found.items()}  # the highest string is called B, and sounds as A
    source = (pipe / next(f.name for f in pipe.glob("Bagpipe 2*.sfz"))).read_text(encoding="utf-8")
    source = source.partition("<global>")[2].replace("lokey=48 hikey=59", "lokey=48 hikey=63")  # up to where the melody pipe begins
    head, *parts = re.split(r"(?=<group>)", source)
    ours = "The makers' own map, split in two so that the drones can be played by themselves."
    about = {"maker": "Gilles Sadowski for FreePats", "url": "https://github.com/freepats/bagpipe"}

    def pipes(title: str, drone: bool) -> str:
        begin = HEAD.format(title=title, **about).splitlines()[:2]
        return "\n".join([*begin, f"// {ours}", "<global>" + head]) + "".join(g for g in parts if ("drone_" in g) == drone)
    return {
        "lyre.sfz": layered(lyre, [(92, strings("finger")), (127, strings("nail"))], 60, 86, "Medieval lyre with metal strings", "D. Smolken, Karoryfer Samples",
                            "https://github.com/sfzinstruments/cithara-barbarica", "ampeg_release=0.6 amp_veltrack=75"),
        "bagpipe-chanter.sfz": pipes("Bagpipe in G, the melody pipe", False),
        "bagpipe-drone.sfz": pipes("Bagpipe in G, the two drones", True)}


def zither(folder: Path) -> dict[str, str]:
    """The makers' map plays the strings two octaves below where they sound, and as flat as they were on the day: 9 to 38 cents."""
    root = next((folder / "zither").iterdir())
    files: dict[int, list[Path]] = defaultdict(list)
    for f in sorted((root / "Samples/mel").glob("*.flac")):
        files[midi(re.search(r"zither_([a-g]b?\d)_", f.name)[1])].append(f)  # type: ignore[index]
    del files[96]  # its first take is mostly noise
    return {"hungarian-zither.sfz": layered(root, [(127, dict(files))], 62, 95, "Hungarian zither, the melody strings", "D. Smolken",
                                            "https://github.com/sfzinstruments/hungarian_zither", "ampeg_release=0.4 amp_veltrack=85")}


def guitars(folder: Path) -> dict[str, str]:
    root = folder / "martin"
    martin = {int(f.stem.split("_")[1]): [f] for f in root.rglob("MartinGM2_*.wav")}
    nylon_root, ganjo_root = next((folder / "nylon").iterdir()), next((folder / "ganjo").iterdir())
    nylon = {midi(f.stem): [f] for f in (nylon_root / "samples").glob("*.flac")}
    banjo: dict[int, list[Path]] = defaultdict(list)
    for f in sorted(ganjo_root.rglob("*.wav")):
        banjo[midi(re.search(r"- ([A-G]#?\d)", f.stem)[1])].append(f)  # type: ignore[index]
    return {
        "archtop-guitar.sfz": shiny(folder / "shiny"),
        "steel-guitar.sfz": single(root, martin, 38, 86, "Steel-string guitar, a Martin HD28", "Jeff Learman", "https://github.com/sfzinstruments/Discord-SFZ-GM-Bank", "ampeg_release=0.22"),
        "nylon-guitar.sfz": single(nylon_root, nylon, 38, 86, "Nylon-string guitar", "roberto@zenvoid.org for FreePats", "https://github.com/freepats/spanish-classical-guitar", "ampeg_release=0.25"),
        "guitar-banjo.sfz": single(ganjo_root, dict(banjo), 38, 86, "Guitar banjo", "itsclipping", "https://github.com/sfzinstruments/ganjo", "ampeg_release=0.12")}


def basses(folder: Path) -> dict[str, str]:
    """Two bass guitars. Their makers name each note an octave above where it sounds. Up to a force of 40 a hand lies on the string.

    On the roundwound bass the strings rattle on the frets as soon as they are plucked hard, and most of all in the staccato notes. So
    only its two softest plucks are used, and a filter takes the rest of the buzz.
    """
    def takes(place: Path, strength: str) -> dict[int, list[Path]]:
        found: dict[int, list[Path]] = defaultdict(list)
        for f in sorted(place.glob(f"*_{strength}_rr*.wav") if strength else place.glob("*.wav")):
            found[midi(f.name.split("_")[0]) - 12].append(f)
        return {n: fs for n, fs in found.items() if n <= 58}
    result = {}
    about = "Force 1 to 40 is a damped string."
    for name, root, place, kinds, cuts, levels_at, tone, title, maker, url in (
            ("electric-bass-flatwound.sfz", folder / "pastabass", "samples/fetuccine", ("vl1", "vl2", "vl3", "vl4"), (40, 60, 82, 104, 127), (-31, -31, -29, -28, -27), "", "Electric bass, flatwound strings, played with fingers",
             "spacecoyote and D. Smolken, Karoryfer Samples", "https://github.com/sfzinstruments/karoryfer.pastabass"),
            ("electric-bass-roundwound.sfz", folder / "growlybass", "sustain", ("pp", "p"), (40, 92, 127), (-31, -30, -28.5), " fil_type=lpf_2p cutoff=650 resonance=0", "Electric bass, roundwound strings",
             "Karoryfer Samples", "https://github.com/sfzinstruments/karoryfer.growlybass")):
        text = HEAD.format(title=title, maker=maker, url=url) + f"// {about}\n<global> ampeg_attack=0.0005 pitch_random=2 amp_random=1 amp_veltrack=45{tone}\n"
        damped = takes(root / place, kinds[0])
        for step, files in enumerate((damped, *(takes(root / place, k) for k in kinds))):
            heard, where = {n: [load(f) for f in fs] for n, fs in files.items()}, zones(list(files), 24, 60)
            levels = {n: float(np.mean([loud(*h) for h in hs])) for n, hs in heard.items()}
            gain = evened(levels, levels_at[step])
            low, high = (1, *(c + 1 for c in cuts))[step], cuts[step]
            text += f"<group> lovel={low} hivel={high} " + ("ampeg_hold=0.02 ampeg_decay=0.09 ampeg_sustain=0 ampeg_release=0.04" if not step else "ampeg_release=0.09") + "\n"
            for n in sorted(files):
                for i, (f, h) in enumerate(zip(files[n], heard[n])):
                    off = cents(*h, n) if step else 0.0
                    text += region(f.relative_to(root).as_posix(), seq_length=len(files[n]), seq_position=i + 1, lokey=where[n][0], hikey=where[n][1],
                                   pitch_keycenter=n, tune=round(-off) if abs(off) < 40 else "", volume=gain[n], offset=begins(*h) or "")
        result[name] = text
    return result


def main(folder: Path) -> None:
    maps = {**(basses(folder) if (folder / "pastabass").is_dir() else {}), **(guitars(folder) if (folder / "shiny").is_dir() else {}), **(folk(folder) if (folder / "lyre").is_dir() else {}), **(zither(folder) if (folder / "zither").is_dir() else {})}
    OUT.mkdir(exist_ok=True)
    for name, text in maps.items():
        (OUT / name).write_text(text, encoding="utf-8", newline="\n")
        tuned = [int(t) for t in re.findall(r"tune=(-?\d+)", text)]
        gains = [float(t) for t in re.findall(r"volume=(-?[\d.]+)", text)]
        print(f"{name}: {len(tuned)} notes, tuned by {min(tuned, default=0)} to {max(tuned, default=0)} cents, gains {min(gains, default=0)} to {max(gains, default=0)} dB")


if __name__ == "__main__":
    main(Path(sys.argv[1]))

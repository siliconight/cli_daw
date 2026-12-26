"""Reports about finished renders, and what one render has that another does not.

A report belongs to the exact files that it measured, named by their fingerprints. It only reads: the project, its history and its renders stay
as they are. The numbers say what is in the audio. Whether that is good is for people to say, so there is no score.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

import numpy as np

from . import analysis, meter, progress, sandbox
from .errors import IO, DawError
from .files import promote, sha256, staging_name
from .paths import managed
from .project import Project
from .timeline import Timeline
from .wavefile import decode

VERSION = 1  # of the way it measures. A change makes older reports old
PROFILES = {"quick": ("general",), "standard": tuple(analysis.BRANCHES)}
FOLDER = "analysis"
CAREFUL = "Loudness and true peak follow ITU-R BS.1770 but were never compared with an independent meter, so they are not certified."
UNITS = {"_dbfs": "dB below full scale", "_lufs": "loudness units", "_db": "dB", "_dbtp": "dB, also between the samples", "_hz": "Hz", "samples": "samples from the start of the file",
         "share": "part of the power from 20 Hz to 20 kHz", "side": "part of the power that is lost in mono", "correlation": "-1 opposite, 0 unrelated, 1 alike"}
SHORTEST = 0.4  # seconds that a statement about loudness needs


def _fail(code: str, message: str, hint: str = "") -> DawError:
    return DawError(code, message, hint, IO)


def find_render(project: Project, name: str = "latest") -> tuple[Path, dict[str, Any]]:
    """A finished render of this project and its own description of itself."""
    folder = managed(project.root, "renders")
    names = sorted((p.name for p in folder.glob("*") if (p / "render_manifest.json").is_file() and not p.name.startswith(".")), reverse=True) if folder.is_dir() else []
    if name == "latest":
        names = [n for n in names if "-preview-" not in n]
    elif name in names:
        names = [name]
    else:
        raise _fail("render_missing", f"This project has no render called '{name[:80]}'.", f"It has: {', '.join(names[:8])}." if names else "Make one with 'daw bounce PROJECT --stems'.")
    if not names:
        raise _fail("render_missing", "This project has no finished render yet.", "Make one with 'daw bounce PROJECT --stems'.")
    try:
        manifest = json.loads((managed(project.root, f"renders/{names[0]}") / "render_manifest.json").read_text(encoding="utf-8"))
        if manifest["project_id"] != project.song["project_id"] or not isinstance(manifest["files"], list):
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError):
        raise _fail("render_damaged", f"The description of the render {names[0]} cannot be used.", "Render it again.") from None
    return managed(project.root, f"renders/{names[0]}"), manifest


def sources(manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """What can be measured in a render, by name: the master, the mix before the master's effects, and every stem."""
    audio = [f for f in manifest["files"] if f.get("role") in ("master", "mix", "stem")]
    return {f["node"] if f["role"] == "stem" else f["role"]: f for f in audio}


def _sections(project: Project, manifest: dict[str, Any], frames: int) -> list[dict[str, Any]]:
    """The sections as they were in the version that was rendered."""
    song = project.record(manifest["snapshot"])["project"]
    clock, begin = Timeline(song), manifest.get("start_frame", 0)
    if manifest.get("tail", {}).get("policy") == "loop" and begin:
        begin = 0
    found = []
    for s in song.get("sections", []):
        a, b = (clock.sample(clock.tick(bar)) - begin for bar in (s["start_bar"], s["start_bar"] + s["bars"]))
        a, b = max(0, a), min(frames, b)
        if b > a:
            found.append({"id": s["id"], "name": s["name"], "samples": [a, b]})
    return found


def _loud(audio: np.ndarray, rate: int) -> dict[str, Any]:
    """Loudness of a stretch, or an honest nothing when it is too short or too quiet."""
    if len(audio) < SHORTEST * rate:
        return {"status": analysis.WEAK, "integrated_lufs": None, "average_lufs": None, "loudest_lufs": None}
    whole, top = meter.loudness(audio, rate), meter.momentary(audio, rate)
    heard = whole > meter.SILENCE
    return {"status": analysis.VALID if heard else analysis.WEAK, "integrated_lufs": round(whole, 2) if heard else None,
            "average_lufs": round(meter.average(audio, rate), 2) if heard else None, "loudest_lufs": round(top, 2) if top > -70 else None}


def _shape(frames: analysis.Frames, begin: int, end: int) -> dict[str, Any]:
    """How bright it is, and how much its tone moves. Windows near silence are left out, or quiet tails would decide."""
    inside = frames.full & (frames.start >= begin) & (frames.start + frames.window <= end)
    level = frames.total[inside].mean(1)
    active = level > max(analysis.FLOOR, float(level.max(initial=0)) * 1e-4)
    if active.sum() < 4:
        return {"status": analysis.WEAK, "brightness_hz": None, "brightness_low_hz": None, "brightness_high_hz": None, "active_windows": int(active.sum())}
    low, middle, high = np.nanpercentile(frames.centroid[inside][active], [10, 50, 90])
    return {"status": analysis.VALID, "brightness_hz": round(float(middle)), "brightness_low_hz": round(float(low)), "brightness_high_hz": round(float(high)), "active_windows": int(active.sum())}


def _tidy(value: Any) -> Any:
    """Plain numbers with as many digits as they mean."""
    if isinstance(value, dict):
        return {k: _tidy(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_tidy(v) for v in value]
    if isinstance(value, (float, np.floating)):
        return float(f"{value:.5g}") if np.isfinite(value) else None
    return value.item() if isinstance(value, np.generic) else value


def unchanged(path: Path, item: dict[str, Any]) -> None:
    if not path.is_file() or sha256(path) != item["sha256"]:
        raise _fail("file_changed", f"{item['file']} changed since it was rendered, so it proves nothing about this render.", "Render the project again.")


def _measure(path: Path, item: dict[str, Any], branches: tuple[str, ...], stretches: list[dict[str, Any]], span: tuple[int, int] | None) -> dict[str, Any]:
    """Everything about one file. It must be the file that the render wrote, before and after."""
    unchanged(path, item)
    audio = decode(path.read_bytes())
    samples, rate = audio.samples[:, :audio.channels], audio.rate
    if span and not 0 <= span[0] < span[1] <= len(samples):
        raise DawError("invalid_input", "That stretch lies outside the render.", f"It is {len(samples) / rate:.2f} seconds long.")
    begin, end = span or (0, len(samples))
    analyzer = analysis.Analyzer(rate, audio.channels, branches)
    for piece in analysis.pieces(samples, rate):
        sandbox.check_stop()
        analyzer.feed(piece)
    facts, frames = analyzer.finish()
    if span:  # the windows keep their places, so a stretch gives the numbers that the whole file has there
        waveform = analysis.Waveform(rate, audio.channels)
        waveform.feed(samples[begin:end].astype(np.float64))
        facts = waveform.finish()
    unchanged(path, item)
    general, both = frames["general"], audio.samples.astype(np.float64)
    result = {"file": item["file"], "sha256": item["sha256"], "sample_rate": rate, "channel_count": audio.channels, "samples": [begin, end],
              "waveform": facts, "loudness": {**_loud(both[begin:end], rate), "true_peak_dbtp": meter.true_peak(both[begin:end]) if not facts["digital_silence"] else None},
              "bands": analysis.band_levels(general, begin, end), "tone": _shape(general, begin, end), "sections": []}
    if "detailed" in frames:  # the lowest octaves need the longest windows
        exact = analysis.band_levels(frames["detailed"], begin, end)
        if exact["mid"]["windows"] >= 8:
            result["bands"]["sub"], result["bands"]["bass"] = exact["sub"], exact["bass"]
    if "fast" in frames:
        fast = frames["fast"]
        inside = fast.full & (fast.start >= begin) & (fast.start + fast.window <= end)
        hits = fast.flux[inside]
        result["tone"]["change_median"], result["tone"]["change_top"] = (float(np.median(hits)), float(np.percentile(hits, 99))) if len(hits) >= 8 else (None, None)
    for s in stretches if not span else ():
        a, b = s["samples"]
        result["sections"].append({**s, "loudness": _loud(both[a:b], rate), "bands": {k: v["level_db"] for k, v in analysis.band_levels(general, a, b).items()}, "tone": _shape(general, a, b)})
    return _tidy(result)


def _warnings(name: str, facts: dict[str, Any], stem: bool) -> list[str]:
    """Technical faults that can be measured. Nothing about taste."""
    found, waveform = [], facts["waveform"]
    if waveform["digital_silence"]:
        return [f"{name} is completely silent."]
    if bad := sum(c["invalid_samples"] for c in waveform["channels"]):
        found.append(f"{name} has {bad} invalid samples.")
    if not stem and (over := sum(c["over_full_scale"] for c in waveform["channels"])):
        found.append(f"{name} goes over full scale in {over} samples.")
    if not stem and (facts["loudness"]["true_peak_dbtp"] or -99) > -0.5:
        found.append(f"{name} peaks at {facts['loudness']['true_peak_dbtp']:g} dBTP between its samples, which some players distort.")
    if any(abs(c["dc"]) > 0.003 for c in waveform["channels"]):
        found.append(f"{name} has an offset from zero.")
    if (low := facts["bands"]["sub"])["correlation"] is not None and low["correlation"] < -0.3 and (low["share"] or 0) > 0.05:
        found.append(f"The lowest octaves of {name} partly cancel in mono.")
    return found


def analyze(project: Project, render: str = "latest", wanted: list[str] | None = None, profile: str = "standard", section: str = "",
            span: tuple[float, float] | None = None) -> dict[str, Any]:
    """Measure a render and keep the report beside it. The same question about the same files is answered from the report that exists."""
    if profile not in PROFILES:
        raise DawError("invalid_input", f"There is no profile called '{profile}'.", f"Choose from: {', '.join(PROFILES)}.")
    folder, manifest = find_render(project, render)
    known = sources(manifest)
    names = list(known) if wanted == ["all"] else wanted or ["master"]
    if missing := [n for n in names if n not in known]:
        raise DawError("not_found", f"This render has no '{missing[0][:60]}'.", f"It has: {', '.join(known)}." + ("" if len(known) > 2 else " Render with --stems for the single parts."))
    rate, stretches = manifest["sample_rate"], _sections(project, manifest, manifest["frames"])
    samples = None
    if section:
        fits = [s for s in stretches if section.lower() in (s["id"].lower(), s["name"].lower())]
        if not fits:
            raise DawError("not_found", f"This song has no section called '{section[:60]}'.", f"It has: {', '.join(s['name'] for s in stretches)}.")
        samples = tuple(fits[0]["samples"])
    elif span:
        samples = (round(span[0] * rate), round(span[1] * rate))
    question = {"version": VERSION, "render": folder.name, "profile": profile, "range": samples, "files": {n: known[n]["sha256"] for n in names}}
    key = hashlib.sha256(json.dumps(question, sort_keys=True).encode()).hexdigest()[:24]
    target = managed(project.root, f"{FOLDER}/{key}")
    if (earlier := _read(target)) and earlier["question"] == json.loads(json.dumps(question)):
        return {**earlier, "reused": True, "folder": str(target)}
    measured = {}
    for n in names:
        progress.step(f"Measuring {n}.")
        measured[n] = _measure(managed(folder, known[n]["file"]), known[n], PROFILES[profile], stretches, samples)
    warnings = [w for n, facts in measured.items() for w in _warnings(n, facts, known[n]["role"] == "stem")]
    report = {"schema_version": VERSION, "analysis_id": key, "status": "complete", "question": question, "project_id": manifest["project_id"], "revision": manifest["revision"],
              "snapshot": manifest["snapshot"], "sources": measured, "warnings": warnings, "units": UNITS, "limits": [CAREFUL]}
    staged = staging_name(target)
    try:
        staged.mkdir(parents=True)
        (staged / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        if target.exists():  # damaged or made by an older version
            shutil.rmtree(target)
        promote(staged, target)
    finally:
        if staged.exists():
            shutil.rmtree(staged)
    return {**report, "reused": False, "folder": str(target)}


def _read(folder: Path) -> dict[str, Any] | None:
    try:
        found = json.loads((folder / "report.json").read_text(encoding="utf-8"))
        return found if found["status"] == "complete" and found["schema_version"] == VERSION and isinstance(found["sources"], dict) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def kept(project: Project) -> dict[str, Any] | None:
    """The report about the song as it is now, if one was made: every part of it, from start to end. The audio itself may be gone by now."""
    now = project.head["snapshot"]
    same = {now, project.record(now).get("restores")}
    folder = managed(project.root, FOLDER)
    for path in sorted(folder.glob("*"), key=lambda q: q.name) if folder.is_dir() else ():
        found = _read(path)
        if found and found["snapshot"] in same and found["question"]["range"] is None and len(found["sources"]) > 1:
            return {**found, "reused": True, "folder": str(path)}
    return None


def brief(report: dict[str, Any], part: str = "", section: str = "") -> dict[str, Any]:
    """The facts that matter most, short enough for an AI to read. It never grows with the length of the song."""
    names = {n.removesuffix("-bus"): n for n in report["sources"]}
    if part and part.lower() not in names:
        raise DawError("not_found", f"This song has no part called '{part[:60]}'.", f"It has: {', '.join(names)}.")
    name = names[part.lower()] if part else "master"
    s = report["sources"][name]
    if section and not any(section.lower() in (x["id"].lower(), x["name"].lower()) for x in s["sections"]):
        raise DawError("not_found", f"This song has no section called '{section[:60]}'.", f"It has: {', '.join(x['name'][:40] for x in s['sections'][:24])}.")
    peaks = [c["peak_dbfs"] for c in s["waveform"]["channels"] if c["peak_dbfs"] is not None]
    result: dict[str, Any] = {"part": name.removesuffix("-bus"), "seconds": round((s["samples"][1] - s["samples"][0]) / s["sample_rate"], 1)}
    if section:
        x = next(x for x in s["sections"] if section.lower() in (x["id"].lower(), x["name"].lower()))
        result |= {"section": x["name"][:40], "loudness_lufs": x["loudness"]["integrated_lufs"], "bands_db": x["bands"], "brightness_hz": x["tone"]["brightness_hz"]}
    else:
        result |= {"loudness_lufs": s["loudness"]["integrated_lufs"], "peak_dbfs": max(peaks, default=None), "true_peak_dbtp": s["loudness"]["true_peak_dbtp"],
                   "bands_db": {k: v["level_db"] for k, v in s["bands"].items()}, "lost_in_mono": {k: v["side"] for k, v in s["bands"].items()},
                   "brightness_hz": s["tone"]["brightness_hz"], "loudness_of_sections": {x["name"][:40]: x["loudness"]["integrated_lufs"] for x in s["sections"][:24]}}
        if not part:
            result["loudness_of_parts"] = {short: report["sources"][n]["loudness"]["integrated_lufs"] for short, n in list(names.items())[:24] if n not in ("master", "mix")}
    return {**result, "warnings": report["warnings"][:8], "limits": ["These numbers say what is in the audio, not whether it sounds good. Only the user can hear that.", *report["limits"]]}


# What counts as a change. Smaller differences also come from synths that start at another phase each time.
HEARD = {"loudness": 0.5, "band": 1.0, "side": 0.05, "crest": 1.0, "brightness": 0.06}


def compare(before: dict[str, Any], after: dict[str, Any], name: str = "master") -> dict[str, Any]:
    """What one report has that the other does not. Levels are compared as they are, and tone at equal loudness.

    Faults stand in a list of their own, so nothing that got better can hide them.
    """
    if name not in before["sources"] or name not in after["sources"]:
        raise DawError("not_found", f"'{name[:60]}' is not in both reports.", "Measure the same part of both renders.")
    a, b = before["sources"][name], after["sources"][name]
    if before["project_id"] != after["project_id"] or a["sample_rate"] != b["sample_rate"]:
        raise DawError("not_comparable", "These two renders cannot be compared.", "They must come from one project and have the same sample rate.")
    changed: list[dict[str, Any]] = []
    worse = [w for w in after["warnings"] if w not in before["warnings"] and name in w]

    def note(what: str, old: float | None, new: float | None, unit: str, least: float, value: float | None = None) -> None:
        if old is None or new is None:
            if old is not new:
                changed.append({"what": what, "before": old, "after": new, "unit": unit, "change": None})
            return
        change = new - old if value is None else value
        if abs(change) >= least:
            changed.append({"what": what, "before": old, "after": new, "unit": unit, "change": round(change, 3)})
    old, new = a["loudness"]["average_lufs"], b["loudness"]["average_lufs"]
    note("loudness", old, new, "LUFS, quiet passages included", HEARD["loudness"])
    gain = old - new if old is not None and new is not None else None
    for band, x in a["bands"].items():
        y = b["bands"][band]
        both = gain is not None and x["level_db"] is not None and y["level_db"] is not None
        if both and max(x["share"], y["share"]) > 3e-4:
            note(f"bands.{band}.level_db", x["level_db"], y["level_db"], "dB at equal loudness", HEARD["band"], y["level_db"] + gain - x["level_db"])
        elif not both and max(x["share"] or 0, y["share"] or 0) > 3e-4:
            note(f"bands.{band}.level_db", x["level_db"], y["level_db"], "dB", HEARD["band"])
        if x["side"] is not None and y["side"] is not None and min(x["share"], y["share"]) > 1e-3:
            note(f"bands.{band}.side", x["side"], y["side"], "part lost in mono", HEARD["side"])
    tones = [s["tone"]["brightness_hz"] for s in (a, b)]
    note("tone.brightness_hz", *tones, "Hz", HEARD["brightness"], tones[1] / tones[0] - 1 if all(tones) else None)
    crests = [max((c["crest_db"] or 0 for c in s["waveform"]["channels"]), default=0) for s in (a, b)]
    note("waveform.crest_db", *crests, "dB", HEARD["crest"])
    lengths = [s["samples"][1] - s["samples"][0] for s in (a, b)]
    if lengths[0] != lengths[1]:
        worse.append(f"The length changed from {lengths[0] / a['sample_rate']:.2f} to {lengths[1] / a['sample_rate']:.2f} seconds, so averages over the whole cover different music.")
    sections = []
    for x in a["sections"]:
        y = next((s for s in b["sections"] if s["id"] == x["id"]), None)
        if y and None not in (x["loudness"]["average_lufs"], y["loudness"]["average_lufs"]) and abs(d := y["loudness"]["average_lufs"] - x["loudness"]["average_lufs"]) >= HEARD["loudness"]:
            sections.append({"section": x["name"], "loudness_change": round(d, 2)})
    return {"source": name, "before": before["question"]["render"], "after": after["question"]["render"], "same_audio": a["sha256"] == b["sha256"],
            "gain_for_equal_loudness_db": None if gain is None else round(gain, 2), "changed": changed, "sections": sections, "worse": worse,
            "limits": [*after["limits"], "A difference below 1 dB in a band can also come from synths that start at another phase each time."]}


def lines(report: dict[str, Any]) -> list[str]:
    """The report for a person."""
    result = [f"Render {report['question']['render']}, version {report['revision']}" + (", measured before" if report.get("reused") else "")]

    def said(value: float | None, unit: str) -> str:
        return "too quiet to say" if value is None else f"{value:.1f} {unit}"
    for name, s in report["sources"].items():
        peak = max((c["peak_dbfs"] for c in s["waveform"]["channels"] if c["peak_dbfs"] is not None), default=None)
        result += ["", f"{name}: {(s['samples'][1] - s['samples'][0]) / s['sample_rate']:.1f} s, {said(s['loudness']['integrated_lufs'], 'LUFS')}, peak {said(peak, 'dBFS')}",
                   "  " + "  ".join(f"{b} {v['level_db']:.0f}" if v["level_db"] is not None else f"{b} -" for b, v in s["bands"].items()) + "  (dB in each band)"]
        result += [f"  {x['name']:<16}{said(x['loudness']['integrated_lufs'], 'LUFS')}" for x in s["sections"]]
    result += [f"Warning: {w}" for w in report["warnings"]]
    return [*result, f"Saved {report['folder']}"]


def compared(result: dict[str, Any]) -> list[str]:
    text = [f"{result['source']}: {result['before']} against {result['after']}"]
    if result["same_audio"]:
        return [*text, "  They are the same audio."]
    for c in result["changed"]:
        size = "" if c["change"] is None else f"  ({c['change']:+.0%})" if c["what"].endswith("_hz") else f"  ({c['change']:+.2g})"
        text.append(f"  {c['what']}: {c['before']} to {c['after']} {c['unit']}{size}")
    text += [f"  {s['section']}: {s['loudness_change']:+.1f} LU" for s in result["sections"]]
    return [*text, *([] if result["changed"] else ["  No difference that is large enough to name."]), *(f"  Worse: {w}" for w in result["worse"])]

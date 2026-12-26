"""One page that shows a finished render: where it is loud, and which frequencies it has at each moment.

It is drawn from the numbers of `analysis`, always with the same scale, so two pages can be compared by eye. The numbers decide. The picture
only helps to find the place.
"""

from __future__ import annotations

import base64
import html
import json
import struct
import zlib
from pathlib import Path
from typing import Any

import numpy as np

from . import analysis, evidence, meter, sandbox
from .paths import managed
from .project import Project
from .wavefile import decode

WIDE, HIGH = 1200, 240  # points of the picture: moments and frequencies
LOW, TOP = 20.0, 20000.0
QUIET, LOUD = -110.0, -30.0  # dB FS² per Hz, the same for every song
SCALE = ("#ffffff", "#dcebfc", "#a9cdf6", "#6ba9ec", "#257de0", "#175aa8", "#0d3a70", "#061d3a")


def _png(levels: np.ndarray) -> bytes:
    """A picture of values from 0 to 255 in one hue, from white to dark blue."""
    stops = np.array([[int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in SCALE], float)
    at = np.linspace(0, len(SCALE) - 1, 256)
    colors = np.stack([np.interp(at, range(len(SCALE)), stops[:, i]) for i in range(3)], 1).round().astype(np.uint8)
    rows = np.hstack([np.zeros((len(levels), 1), np.uint8), levels]).tobytes()

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    size = struct.pack(">IIBBBBB", levels.shape[1], levels.shape[0], 8, 3, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", size) + chunk(b"PLTE", colors.tobytes()) + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b"")


def spectrogram(samples: np.ndarray, rate: int) -> np.ndarray:
    """Power density in dB, frequencies from low to high by moments. Power is averaged before it becomes dB, so nothing loud disappears."""
    spectra = analysis.Spectra(rate, samples.shape[1], *analysis.sizes("detailed", rate))
    edges = np.geomspace(LOW, min(TOP, rate / 2), HIGH + 1)
    share = analysis.shares(spectra.window, rate, list(zip(edges, edges[1:])))
    share /= share.sum(1, keepdims=True)
    total, count = np.zeros((HIGH, WIDE)), np.zeros(WIDE)

    def see(start: np.ndarray, density: np.ndarray) -> None:
        columns = np.minimum(WIDE - 1, ((start + spectra.window / 2) * WIDE / max(1, len(samples))).astype(int))
        np.add.at(total.T, columns, density.mean(2) @ share.T)
        np.add.at(count, columns, 1)
    spectra.watch = see
    for piece in analysis.pieces(samples, rate):
        sandbox.check_stop()
        spectra.feed(np.asarray(piece, np.float64))
    known = np.flatnonzero(count)
    if not len(known):
        return np.full((HIGH, WIDE), -np.inf)
    nearest = known[np.abs(np.arange(WIDE)[:, None] - known).argmin(1)]  # a short sound has fewer moments than the picture
    with np.errstate(divide="ignore"):
        return 10 * np.log10(total[:, nearest] / count[nearest])


def draw(project: Project, report: dict[str, Any], name: str = "master") -> Path:
    """The page for one part of a report, saved beside it."""
    facts = report["sources"][name]
    folder, manifest = evidence.find_render(project, report["question"]["render"])
    path = managed(folder, facts["file"])
    evidence.unchanged(path, facts)
    audio = decode(path.read_bytes())
    begin, end = facts["samples"]
    samples, rate = audio.samples[begin:end], audio.rate
    power = spectrogram(samples, rate)
    levels = np.clip((power - QUIET) / (LOUD - QUIET) * 255, 0, 255).round().astype(np.uint8)[::-1]
    seconds = len(samples) / rate
    loud = meter.short_term(samples.astype(np.float64), rate) if seconds >= 3 else np.zeros(0)
    curve = [[round(1.5 + i * 0.1, 1), round(float(v), 1) if v > -70 else None] for i, v in enumerate(loud)]
    step = max(1, len(curve) // WIDE + 1)
    title = f"{project.song['name']}: {name}"
    data = {"seconds": seconds, "low": LOW, "top": min(TOP, rate / 2), "loud": curve[::step],
            "sections": [{"name": s["name"], "from": s["samples"][0] / rate, "to": s["samples"][1] / rate, "loud": s["loudness"]["average_lufs"], "bright": s["tone"]["brightness_hz"]} for s in facts["sections"]]}
    rows = "".join(f"<tr><td>{html.escape(k.replace('_', ' '))}<td>{v['hz'][0]:g} to {v['hz'][1]:g}" + "".join(f"<td>{'too quiet' if x is None else f}" for x, f in (
        (v["level_db"], f"{v['level_db'] or 0:.1f}"), (v["side"], f"{(v['side'] or 0) * 100:.0f} %"))) for k, v in facts["bands"].items())
    whole = facts["loudness"]["integrated_lufs"]
    text = (PAGE.replace("@TITLE", html.escape(title)).replace("@ABOUT", html.escape(f"Render {folder.name}, version {report['revision']}. " + (f"{whole:.1f} LUFS, " if whole is not None else "") + f"{seconds:.1f} seconds."))
            .replace("@ROWS", rows).replace("@STOPS", ", ".join(SCALE)).replace("@QUIET", f"{QUIET:g}").replace("@LOUD", f"{LOUD:g}")
            .replace("@OVER", f"{float((power > LOUD).mean()) * 100:.1f}").replace("@IMAGE", base64.b64encode(_png(levels)).decode())
            .replace("@DATA", json.dumps(data).replace("<", "\\u003c")))
    target = managed(project.root, f"{evidence.FOLDER}/{report['analysis_id']}") / f"{name}.html"
    target.write_text(text, encoding="utf-8")
    return target


PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>@TITLE</title>
<style>
body{font:15px/1.5 system-ui,sans-serif;color:#191919;background:#fff;max-width:1100px;margin:28px auto;padding:0 20px}
h1{font-size:22px;margin:0}h2{font-size:15px;margin:26px 0 4px}p{color:#666;margin:2px 0 8px}svg{display:block;width:100%;height:auto;overflow:visible}
svg text{font:12px system-ui,sans-serif;fill:#666}svg .name{fill:#191919}table{border-collapse:collapse;margin-top:8px}td,th{padding:3px 18px 3px 0;text-align:left;border-bottom:1px solid #e6e6e6}th{color:#666;font-weight:500}
#tip{position:fixed;display:none;background:#fff;border:1px solid #ccc;border-radius:6px;padding:5px 9px;font-size:13px;pointer-events:none;box-shadow:0 2px 8px #0002}
.scale{height:10px;width:220px;border:1px solid #ddd;background:linear-gradient(90deg,@STOPS);display:inline-block;margin:0 8px;vertical-align:middle}
</style><h1>@TITLE</h1><p>@ABOUT</p>
<svg id="all" viewBox="0 0 1100 610" role="img" aria-label="Loudness and frequencies over time"></svg>
<p>Power per Hz: @QUIET dB<span class="scale"></span>@LOUD dB and more (@OVER % of the picture). The scale is the same for every song.</p>
<h2>Bands of the whole</h2><table><tr><th>Band<th>Hz<th>Level, dB<th>Lost in mono</tr>@ROWS</table>
<h2>Sections</h2><table id="parts"><tr><th>Section<th>From<th>Loudness, LUFS<th>Brightness, Hz</tr></table>
<div id="tip"></div>
<script>
const d=@DATA,L=56,W=1034,T1=34,H1=130,T2=214,H2=350,svg=document.getElementById("all"),NS="http://www.w3.org/2000/svg";
const put=(k,a,t)=>{const e=document.createElementNS(NS,k);for(const n in a)e.setAttribute(n,a[n]);if(t!=null)e.textContent=t;svg.append(e);return e};
const x=s=>L+W*s/d.seconds,y=v=>T1+H1*(1-(Math.max(-50,Math.min(0,v))+50)/50),f=h=>T2+H2*(1-Math.log(h/d.low)/Math.log(d.top/d.low));
const time=s=>Math.floor(s/60)+":"+String(Math.floor(s%60)).padStart(2,"0");
put("text",{x:L,y:12,class:"name"},"Loudness, LUFS (3 seconds)");put("text",{x:L,y:T2-10,class:"name"},"Frequency, Hz");
for(const v of[0,-10,-20,-30,-40,-50]){put("line",{x1:L,x2:L+W,y1:y(v),y2:y(v),stroke:"#e6e6e6"});put("text",{x:L-8,y:y(v)+4,"text-anchor":"end"},v)}
put("image",{href:"data:image/png;base64,@IMAGE",x:L,y:T2,width:W,height:H2,preserveAspectRatio:"none"});
for(const h of[20,60,150,400,1000,2500,6000,20000])if(h<=d.top)put("text",{x:L-8,y:f(h)+4,"text-anchor":"end"},h<1000?h:h/1000+"k");
const every=[.1,.5,1,2,5,10,20,30,60,120].find(s=>d.seconds/s<=12)||300;
for(let s=0;s<=d.seconds;s+=every)put("text",{x:x(s),y:T2+H2+18,"text-anchor":"middle"},every<1?s.toFixed(1):time(s));
let last=-99;for(const s of d.sections){put("line",{x1:x(s.from),x2:x(s.from),y1:T1-8,y2:T2+H2,stroke:"#999","stroke-dasharray":"2 4"});
 if(x(s.from)-last>s.name.length*3.5&&x(s.to)-x(s.from)>s.name.length*6.5){put("text",{x:x(s.from)+4,y:T1-3},s.name);last=x(s.from)}
 const r=document.getElementById("parts").insertRow();for(const v of[s.name,time(s.from),s.loud==null?"too quiet":s.loud.toFixed(1),s.bright??"too quiet"])r.insertCell().textContent=v}
if(!d.sections.length)document.getElementById("parts").previousElementSibling.remove(),document.getElementById("parts").remove();
let path="",on=false;for(const[s,v]of d.loud){if(v==null){on=false;continue}path+=(on?"L":"M")+x(s).toFixed(1)+" "+y(v).toFixed(1);on=true}
put("path",{d:path,fill:"none",stroke:"#257de0","stroke-width":2,"stroke-linejoin":"round"});
if(!d.loud.length)put("text",{x:L+8,y:T1+H1/2},"Too short for this measurement");
const cross=put("line",{y1:T1,y2:T2+H2,stroke:"#191919",visibility:"hidden"}),tip=document.getElementById("tip");
svg.onmousemove=e=>{const b=svg.getBoundingClientRect(),px=(e.clientX-b.left)*1100/b.width,py=(e.clientY-b.top)*1100/b.width,s=(px-L)/W*d.seconds;
 if(s<0||s>d.seconds)return svg.onmouseleave();cross.setAttribute("x1",px);cross.setAttribute("x2",px);cross.setAttribute("visibility","visible");
 const near=d.loud.length?d.loud.reduce((a,c)=>Math.abs(c[0]-s)<Math.abs(a[0]-s)?c:a):null,part=d.sections.find(q=>s>=q.from&&s<q.to);
 tip.textContent=[time(s),part&&part.name,near&&near[1]!=null&&near[1]+" LUFS",py>=T2&&py<=T2+H2&&Math.round(d.low*Math.pow(d.top/d.low,1-(py-T2)/H2))+" Hz"].filter(Boolean).join(" · ");
 tip.style.display="block";tip.style.left=Math.min(e.clientX+14,innerWidth-tip.offsetWidth-8)+"px";tip.style.top=e.clientY+14+"px"};
svg.onmouseleave=()=>{cross.setAttribute("visibility","hidden");tip.style.display="none"};
</script></html>
"""

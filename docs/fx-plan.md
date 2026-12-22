# FX: sound effects for games and film

**Status:** proposal for the project owner to review. Nothing here is built yet. The Technical
Design Document covers music only, so this adds a second product route beside it.

## Two routes, one studio

| | Music | FX |
|---|---|---|
| You ask for | A song | A sound, or a family of variations |
| Time is measured in | Bars and beats | Seconds, samples and video frames |
| You get | Master, stems, MIDI | Named one-shots, loops and layers |
| Judged by | Does it hold together as a piece? | Does it read instantly, fit the picture and survive repetition? |

Both use the same engine, synths, layering, driven strip, EQ, project history, undo, safety
rules and origin records. FX is new commands and recipes on top, not a second engine.

```powershell
daw fx new "heavy stone door" --kind impact --variations 6
daw fx export doors --for unity
```

## What a sound is made of

Every effect is built from up to four layers, as sound designers do:

| Layer | Job | Example in an explosion |
|---|---|---|
| Attack | The first few milliseconds that make it read | Sharp crack |
| Body | Size and material | Low thump and mid crunch |
| Texture | Detail and movement | Debris, fizz |
| Tail | The space it happens in | Rumble and echo |

## Two sources: recordings and synthesis

Real things need real recordings, so **CC0 samples are a main source, not a fallback**. CC0
means free for any use, with no credit required. Synthesis covers what nobody can record, and
adds weight, movement and tails to recordings. Most finished sounds will use both.

| Kind of sound | Main source |
|---|---|
| **Foley:** footsteps by surface, cloth, doors, props, crunches, pops | Recordings |
| **Weapons:** gunshots, reloads, distant shots, impacts | Recordings, plus synthesized punch and tail |
| **Weather and water:** wind, rain, thunder, streams, splashes | Recordings for detail; synthesis for wind and long loops |
| **Vehicles and city:** engines, passing cars, traffic, crowds, streets | Recordings, layered into loops |
| **Creatures and nature** | Recordings, pitched and layered |
| **Movement and trailer:** whooshes, risers, booms | Synthesis, plus recordings for texture |
| **Interface, sci-fi, magic** | Synthesis |

## 100 gunshots from a few recordings

`daw fx vary` builds a family from a small set of recordings:

```powershell
daw fx vary gunshot --from pistols --count 100
```

Each result picks a different mix of attack, body, texture and tail. It then changes pitch,
timing, layer levels, EQ, drive, length, distance and stereo width within limits for that kind of
sound. The same seed always gives the same family. Results that sound too alike are dropped
and replaced, and loudness is matched. Ten attacks, ten bodies and ten tails already give 1,000
combinations before any other change. The same tool gives footsteps, crunches and drops.

## Where sounds can come from

Checked 2026-12-22. Nothing has been downloaded, and each download needs the owner's OK.

| Source | License | Use |
|---|---|---|
| [The Free Firearm Sound Library](https://opengameart.org/content/the-free-firearm-sound-library) | CC0 on its page | Best start for gunshots |
| [Freesound](https://freesound.org/help/faq/), CC0 files only | Differs per file; some forbid commercial use | Widest range: foley, weather, cars, city |
| [OpenGameArt](https://opengameart.org/content/cc0-sounds-library), CC0 files only | Differs per page | Hits, splashes, creatures |
| [Kenney](https://kenney.nl/assets) audio packs | Reported as CC0; not confirmed, the site refused my check | Footsteps, impacts, interface |
| Sonniss game audio bundles | Royalty-free, **not** CC0; reported limits on resale and AI use | Not by default; read the license first |
| Your own recordings | Yours | Always welcome |
| [Vendaval](https://caiojmini.itch.io/vendaval) wind synth, VST3 | Free, commercial use allowed, not for resale; needs Csound | Optional, for wind |

No free footstep or general foley synth turned up in a first search, another reason to lead
with recordings.

Every imported sample keeps its origin: page, author, license, date and SHA-256 fingerprint. A
sample with an unknown or noncommercial license cannot go into an export. A page can also be
wrong about who made a file, so sources with a clear author are preferred. Samples stay on
your computer and are never committed to this repository.

## Milestones

| # | Milestone | Done when |
|---|---|---|
| F1 | FX projects: a timeline in seconds, layers, and one sound per slot | A sound exports with exact length, no silence at the start and no click at the end |
| F2 | Sample library: import, license record, tags, search, automatic splitting of long recordings | A recording of 20 shots becomes 20 clean samples; unlicensed files are refused at export |
| F3 | Sample shaping: pitch, speed, reverse, trim, fades, envelopes, filter sweeps, panning | Changes land on exact samples and do not depend on block size |
| F4 | Variations: `daw fx vary`, proven with 100 gunshots and 50 footsteps | No near-duplicates by measurement; loudness matched; a listener accepts at least 9 of 10 |
| F5 | Foley, weapon, weather, vehicle and city recipes | A listener names the sound without being told, for at least 8 of 10 |
| F6 | Seamless loops and ambiences: rain, wind, water, city, engines | No audible seam over 10 repeats; the loop point is stored in the file |
| F7 | Built-in noise, sweep and impact generators; movement, interface, sci-fi and magic recipes | Same seed gives the same audio; same naming test as F5 |
| F8 | Game export: mono or stereo WAV, naming rules, peak and loudness targets, a list of files | Files import into one game engine without edits |
| F9 | Film: place effects against picture by timecode at 23.976 to 30 fps | A hit lands within one sample of its intended time after 10 minutes |
| F10 | Gate: a 100-gunshot pack, a 30-sound foley pack and a 30-second film scene | Listening scores recorded |

F1 to F7 build on what exists today; audio clips already play in the engine. F8's loudness
targets need the meters from 4.2. Plain-language requests arrive with Phase 5; until then, you
choose a kind and settings. OGG export needs an encoder, a separate license review.

## Where it fits

Recommended: build F1 to F4 **before** the Phase 3 composer. They reuse what works now, and
they are quick to judge, because a sound takes seconds to hear. The pitch and filter
tools also give music its risers, drops and impacts. The cost is that the composer starts later.

## Decisions for the project owner

1. **Order:** FX first (F1 to F4), or finish the Phase 3 composer first?
2. **First customer:** games or film? Games need variations and small files. Film needs timecode.
3. **Game engine for F8:** Unity, Unreal, Godot or another.

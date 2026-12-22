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

## Kinds of sound, in build order

1. **Impacts and hits:** punches, doors, explosions, trailer booms
2. **Movement:** whooshes, risers, drops, passes from left to right
3. **Interface:** clicks, confirms, errors, pickups, level-ups
4. **Sci-fi and magic:** lasers, shields, spells, power-ups, robots
5. **Ambiences and loops:** wind, rain, engines, room tones, drones
6. **Creatures and nature,** as far as synthesis goes

Synthesis is strong at 1 to 5. Realistic footsteps, cloth, voices and animals need recordings.
Those would come from your own recordings or a library whose license allows it, never from
audio of unknown origin.

## Milestones

| # | Milestone | Done when |
|---|---|---|
| F1 | FX projects: a timeline in seconds, layers, and one sound per slot | A sound exports with exact length, no silence at the start and no click at the end |
| F2 | Movement: pitch sweeps, filter sweeps, envelopes and panning over time | Curves land on exact samples and do not depend on block size |
| F3 | Built-in noise, sweep and impact generators, beside the synths | Same seed gives the same audio |
| F4 | Recipes for kinds 1 to 4 | A listener names the kind without being told, for at least 8 of 10 sounds |
| F5 | Variations: one command makes a family | All members clearly differ, still sound like one source, and match in loudness |
| F6 | Seamless loops and ambiences | No audible seam over 10 repeats; the loop point is stored in the file |
| F7 | Game export: mono or stereo WAV, naming rules, peak and loudness targets, a list of files | Files import into one game engine without edits |
| F8 | Film: place effects against picture by timecode at 23.976 to 30 fps | A hit lands within one sample of its intended time after 10 minutes |
| F9 | Gate: a 30-sound game pack and a 30-second film scene | Listening scores recorded |

F1 to F5 need only what exists today. F7's loudness targets need the meters from 4.2.
Plain-language requests (`daw fx new "..."`) arrive with Phase 5; until then, you choose a
kind and settings. OGG export needs an encoder, which would be a separate license review.

## Where it fits

Recommended: build F1 to F5 **before** the Phase 3 composer. They reuse what works now, and
they are quick to judge, because a sound takes seconds to hear. The pitch, filter and noise
tools also give music its risers, drops and impacts. The cost is that the composer starts later.

## Decisions for the project owner

1. **Order:** FX first (F1 to F5), or finish the Phase 3 composer first?
2. **First customer:** games or film? Games need variations and small files. Film needs timecode.
3. **Game engine for F7:** Unity, Unreal, Godot or another.

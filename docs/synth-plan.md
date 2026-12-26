# Synth: our own instruments, made from virtual circuits

**Status, 2026-12-23:** S1 is built and measured, as a real VST3 plugin. Nobody has judged it by ear yet, so gate S1.8 is
open and no new song uses it by itself. [What exists](#what-exists-now) lists the details.

The project owner's design, *Virtual Circuit Synthesis Engine (VCSE) TDD v0.3*, describes a native synthesis engine: original
instruments built from sources, gain stages, resonances and memory, played from MIDI and exported as reproducible audio. That
document is the authority on requirements (§ and R numbers point to it). This file is the authority on order, on how it fits
this codebase, and on status. Its principle decides every trade-off below: make the raw source worth hearing first, and
only then make the circuit clever.

Two companion documents by the owner are worked in as well: the *Product and Implementation Guide*, which says how to judge an
instrument, and the *Component-Level Virtual Schematics* of four instruments. The TDD wins where they differ, because the guide was written for an
earlier version. It also fits version 1.3 of the DAW design, whose
new chapter on expressive playing (§8.3.1 to 8.3.4) sets the rules for S3: our synth ships with a tested profile of its own controls.

## Why it belongs here

It answers problems this project has already run into:

| Problem found so far | What our own synth changes |
|---|---|
| Songs shared a synthetic flavor, because the same few vendor synths kept playing | A new palette, and families of related sounds that nobody else has |
| Vendor presets need license checks, and some cannot be used for sound effects at all | Our own recipes: free to release in songs, games and effects, with no credit |
| Recordings cannot swell, so volume curves stand in for breath | Sounds that change *tone* with effort, not only level |
| It is often unclear whether a preset is mono or poly, how fast it speaks or what the mod wheel does | Every instrument declares it, and tests prove it |
| Copies of one plugin share hidden state, so they run one after another in a fixed order | No shared state between tracks, so they can run side by side |
| Special presets are rare, and tags do not find them ([the wildcard goal](PLAN.md#a-wildcard-for-the-endgame-sounds-with-character)) | An offline lab makes candidates, and the owner's ear picks |
| The [FX route](fx-plan.md) needs impacts, risers and textures (F7) | The same engine, triggered by a note |

It tests the project's [hypothesis](PLAN.md#the-hypothesis) at the source: a sound that is strong when completely dry.

## Rules that hold in every phase

1. **It never blocks the DAW.** Songs keep working with today's sounds. An instrument joins the library when it has passed, not before.
2. **Dry first.** No reverb, chorus, widening or mastering in a gate. An effect must not hide a weak source.
3. **Simple first.** Every circuit is compared with the simplest thing that could do the job, at equal loudness. If nobody hears
   the difference, the simple one ships.
4. **Two kinds of proof.** Measurements find defects. Only listening says that a sound is good. The tool cannot hear, so every
   sound gate waits for people.
5. **No claim without its test.** "As good as hardware" stays unproven until it is compared with hardware. No instrument copies a
   brand, preset or recording.
6. **Nothing clever while playing.** No AI, search, file access, memory allocation or open-ended solving in the audio callback.
7. **A failed idea is a result.** Each experiment ends as keep, iterate or drop, with its evidence.
8. **A sound card before a circuit.** One page for each instrument: purpose, what is heard in the first second, how it changes in time, range,
   controls, place in a mix, and what would make us reject it.
9. **Few and excellent.** Clearly different instruments beat a hundred presets. The bank holds five for each of seven families, and
   one that sounds like its neighbor is changed or dropped.
10. **The project owner owns the sound.** Sounds are heard during the work, not only at a gate. Without an ear on it, a sound is
    called a preview, never premium.

## How it fits the code

What exists, and what has to change:

| Piece | Today | For the synth |
|---|---|---|
| Notes and time | `engine/src/timeline`: exact ticks to samples, note IDs, no stuck notes | Used as it is. Controllers already carry pitch bend and aftertouch |
| Instruments in the renderer | Each track holds one VST3 plugin | Nothing. Ours is a VST3 plugin as well, so other DAWs can load it too |
| The core | None | `engine/synth/`: portable C++20 that knows nothing of VST3, Windows, files or JSON, so that games or a plugin can use it later |
| Recipes | None | `src/cli_daw/instruments/*.vcse`, which are JSON, not the YAML of the TDD's example, because the project already validates JSON and YAML would add a dependency |
| Checking recipes | `jsonschema` in Python | The plugin refuses unknown names and values out of range. The limits live in one place, `engine/synth/patch.cpp` |
| Finding sounds | `sounds.py` measures and ranks every preset | Ours enter the same library, with true facts: mono or poly, range, attack, controls, cost |
| Playing | `players.py` sets force, timing and swells | Mapped to meaning: force changes tone, a swell changes effort. Later the [character of a telling](composing.md) can too |
| Commands | `daw ...` | `daw instruments list` and `daw instruments play`. More only when a step needs it |
| Real time | Offline rendering only. Live playback is milestone 4.1 | The core is built for it from the start. Live gates wait for 4.1 |

## Findings to settle before building

Checked by calculation against the design and the schematics. None of this says how anything sounds:

- **The electrical figures are right.** Filter frequencies (2.34 kHz, 482 Hz, 1.06 kHz), the bell's three modes (440, 660 and
  1,034 Hz ringing 557, 171 and 47 ms) and the two brass resonances (750 and 1,401 Hz) follow from the listed parts. They can serve as test values.
- **The partial budget is too small for bass.** 64 partials on a low E (41 Hz) end at 2.6 kHz; reaching 16 kHz takes about 390. The
  gain stages add highs, but the source itself would be dull. **Plan:** a band-limited classic oscillator for low and bright notes,
  and partials where each one needs a life of its own: bells, glass, pads. S1.2 compares both.
- **The clean target needs a fixed meaning.** "Below -80 dBc" is tested on listed notes, with a stated window. Driven sounds are compared
  with a heavily oversampled version of themselves instead.
- **Live figures cannot be measured yet.** Until 4.1 exists, a test program times each block against its deadline. The 10-minute live test comes later.
- **Iron Floor's two paths blend safely.** Main path and protected low path drift apart by 41 degrees at most, at 1.06 kHz. In the linear
  case that costs 0.5 dB, so nothing cancels. The gain stages can change this, so S1.4 still tests it.
- **Copper Bloom's split is exact.** Low and high path add up to the untouched signal before color is added.
- **The bell's equal mixing makes it harsh.** A short strike starts mode 2 at 10 dB and mode 3 at 21 dB above the fundamental. The mixer has to
  make up for that, by ear.
- **The bell cannot be tuned by its coil alone.** One octave up, its ring falls from 557 to 139 ms and the strike gets 12 dB louder; two octaves
  down it rings for 9 seconds. The resistance has to follow the coil, and how long high notes ring becomes a choice.
- **The suggested coupling of 0.1 can hardly be heard.** The bell's modes are so narrow that they barely touch: under 1 dB, and only in the
  gap between them. Liquid Brass changes by 0.3 dB at its main resonance. Interaction needs modes that lie close together, or a much stronger coupling.
- **The coupling is stable, with room.** Each resonator passes at most what it gets, so the loop cannot grow while the two couplings multiplied stay
  below 1. This holds for fixed values. Moving resonances (Liquid Brass) need a proof of their own.
- **Three reviewers are asked for.** With only the owner, results are marked "limited confidence", as the design allows.

## What exists now

`VCSE.vst3` and the guitar amplifiers `Woodgrain.vst3` and `Iron Current.vst3` (`engine/amp`) are built together with the engine. They need no approval, because they come with the program, and they run confined
like every other plugin. A recipe is also the plugin's saved state, so a new sound never needs a new build.

- **Voice:** two band-limited sources that go from a soft to a hard form with effort, a sine that anchors the low end, breath
  noise, and a strike that rings up to six modes. Phase modulation, a late layer and pitch sweeps are described under [the bank](#the-bank-35-presets). Then low cut, gain, filter, gain, up to three body peaks, and level.
  Two noise layers, `contact` (the touch) and `residue` (dust, splinters, seeds), go around all of that. Each has a filter and a
  shape of its own, white or pink noise, and loose grains, and plays to its own end even when the note is let go.
- **Playing:** mono with legato and glide, or up to 32 notes; pitch bend, vibrato wheel, expression as *effort*, brightness (CC 74),
  sustain and pressure. Any single note can also have its own expression, vibrato, brightness, tuning and pressure, sent as VST3 note expression
  and polyphonic pressure. Seven knobs work on every recipe: Tone, Drive, Weight, Attack, Release, Motion, Level. On Air Grain,
  Weight and Release can hardly be heard, because a tick has no lows and ends before its note does.
- **Everything runs at four times the sample rate** and comes down once, through one steep filter. The plugin reports the delay
  of 24 samples, and the renderer makes up for it.

| Milestone | State | Evidence |
|---|---|---|
| S1.1 | Done | Blocks of 1, 64, 128 and 997 samples give the same audio, sample for sample |
| S1.2 | Built, ear open | Tuned within 0.1 cent. Stray tones under -80 dB from 55 Hz to 3.1 kHz. Only one method for each source was built; comparing others by ear waits for the listening round |
| S1.3 | Done | Harder notes are brighter at every step; starts, repeats and stolen notes have no corners |
| S1.4 | Done | Bias adds the octave and leaves no offset; the anchor never weakens the main path from E1 to C4 |
| S1.5 | Partly | Dry clips at equal loudness exist beside sounds the owner kept. Clips with one stage removed do not |
| S1.6 | Built, ear open | All four are in tune, unclipped and pass the checks of the sound library |
| S1.7 | Done | In a song, all other parts stay identical, sample for sample |
| S1.8 | **Open** | Waits for ears. `daw presets rate "Iron Floor" 4` lets an instrument into new songs |

Cost: 32 notes with every feature on take about 90% of one core at 48 kHz. That is fine offline and too much for live playing (S3.6).
The Steinberg validator passes all 47 tests.

**Found on the way.** Surge XT gives a burst of up to +8 dB when a note arrives in the first moment after loading. It
happened in 13 of 20 renders of one patch. Every instrument now runs for 4,096 samples in silence before a song starts, and it is gone.
Sounds measured with a burst were measured again: one had been taken for 15 dB louder than it is.

## The bank: 35 presets

Built on 2026-12-23 from the owner's *Synth Preset Design and Authoring Guide*. Every preset is dry, with one job, and none has been
approved by ear yet, so new songs do not use them by themselves. The four instruments of S1 take four of the places.

| Family | Presets |
|---|---|
| Bass | Pure Sub, **Iron Floor**, Percussive Groove, Driven Bass, Evolving Cinematic Bass |
| Lead | **Velvet Current**, Cutting Lead, Lyrical Lead, Heroic Lead, Evolving Lead |
| Keys | Soft Electric Keys, Bright Performance Keys, Organ Keys, Hammered Keys, Cinematic Hybrid Keys |
| Pluck | Warm Analog Pluck, **Glass Ember**, Organic String Pluck, Metallic Pluck, Spatial Pluck |
| Pad | Warm Ensemble, Airy Pad, Dark Drone, Evolving Texture, Dramatic Swell |
| Percussion | Low Punch, Snap, **Air Grain**, Organic Resonance, Hybrid Percussion |
| Effects | Impact, Riser, Transition, Environmental Texture, Signal |

- **Three abilities were added**, because presets needed them: a second layer that arrives late or leaves early, a phase shaken
  by a sine (glass, metal, reeds), and a pitch that falls or climbs to its note. The four older instruments still give the same
  audio, sample for sample.
- **Each recipe says what it is for:** intent words, scenes, what to avoid, what you should hear and what would make us reject it. When someone
  asks for "mysterious" or "triumphant", those words are matched as well as the measured tone. They are what we *meant*. A listener may correct them.
- **Measured:** in tune, no clipping, answers to force, stops when it should, across the range. Within a family, tone and shape over time
  differ by at least 6 dB on average between any two presets.
- **Effects are not parts of a song.** They wait for the [FX route](fx-plan.md). The length of the note sets the length of the event.

Not taken over from the guide yet: effects saved inside a preset (songs add their own channel strip, echo and room), the macros Width, Space
and Character, tempo-synced movement, a moving pulse width, a rotary speaker, and the 0-to-1 scores for warmth, tension and so on, because made-up
numbers would look like measurements. Presets have been tried alone, not yet in a full mix.

## Four circuits, second version: 20 presets

Built on 2026-12-24 from the owner's *Four Virtual Synthesizer Circuit Designs V2*. The five variants of each design are recipes of their
own, and none plays in a song until somebody has rated it. The document's rule is that every part must earn its place, so each new part
was taken away again from every preset that uses it, and the two versions compared at equal loudness.

| Circuit | Presets | What carries it |
|---|---|---|
| Iron Floor V2 | Grounded, Warm Transit, Pressure, Low Ember, Clean Utility | A sine that no gain stage touches, under a body that does get driven |
| Copper Bloom V2 | Copper Keys, Hearth, Sun Through Glass, Soft Iron, Quiet Room | Color only above 1.06 kHz, separately for each note |
| Obsidian Bell V2 | Black Glass, Hollow Timber, Foundry, Obsidian Drop, Distant Shrine | One strike into up to six modes; a repeated key strikes the bell that still rings |
| Liquid Brass V2 | Velvet Current II, Molten Brass, Tension Tide, Mercury, Quiet Signal | Two broad peaks that travel with pressure, then one gain stage for the whole body |

| New part | Mean change when it is taken away | Verdict |
|---|---|---|
| Protected sine (`anchor`, not new) | 1.5 to 8.1 dB | Keep |
| Drive above a split (`split`) | 0.4 to 2.9 dB | Keep. Without drive, both halves add up to the original within 0.1 dB |
| Peaks that travel (`peakMove`), peaks before the last stage (`bodyFirst`) | 0.5 to 2.8 dB, 0.3 to 4.6 dB | Keep |
| The second source steps forward with force (`bForce`) | 0 to 2 dB | Keep. It matters most in Pressure |
| Slow memory (`give`, `giveTone`) | 0.8 to 3.4 dB | Keep in five presets, where pushing back is the point. Left out elsewhere |
| Peaks that feed each other (`cross`) | 0.8 to 1.6 dB | Keep in three presets. Each peak passes at most what it gets and the feed stays below 1, so the loop dies away |
| Small differences between notes (`vary`) | 0.1 to 0.3 dB | Keep, subtle on purpose |
| Slow motion shared by all notes | Up to 0.2 dB | Dropped |
| Two bell modes that feed each other | Under 1 dB by calculation | Not built. Foundry and Distant Shrine beat through two close modes instead |

Every older preset still gives the same audio, bit for bit. The figures say that
a part *changes* the sound, not that it makes it better. Not built: the overshooting follower for the peaks, the octave-down bass
layer, and the macros of the document. Most presets lie as far from their nearest neighbor as the older ones do; Grounded comes
closest, to Clean Foundation Bass.

## Phase S1: a raw sound worth hearing

A test of whether this is worth doing at all. Fixed circuits, no general framework.

| # | Milestone | Done when |
|---|---|---|
| S1.1 | Core and test bench: `engine/synth/`, block renderer, seeded randomness, reference PC written down | The same note rendered in blocks of 1, 64, 128 and 512 gives the same audio |
| S1.2 | Sources: sine, band-limited saw and pulse, partials, shaped noise, impulse, and one struck resonator | Tuning within ±1 cent; stray tones under -80 dBc on the listed notes; no click when partials come and go. For bass, lead and pluck, two or three simple methods play the same phrase, and the owner picks the winner by ear |
| S1.3 | Voice: envelopes, pitch, velocity that changes tone apart from level, note on and off | A velocity ladder at *equal loudness* still sounds different; releases do not click |
| S1.4 | Tone path: conditioning, gain stage A1, tone filter, gain stage A2, a protected low path | RC and gain curves match their formulas; the low path never cancels the main one across the range; no added DC |
| S1.5 | Honest comparisons: `daw synth compare` with aligned time and equal loudness, one stage removed at a time | Each stage has a clip with it and a clip without it, and its cost |
| S1.6 | Three flagship voices, **Iron Floor** (bass), **Velvet Current** (lead) and **Glass Ember** (pluck), and **Air Grain**, a small noise tick to test attacks | Each fits its card below and plays its fixtures dry, in its full range, without NaN, clipping or clicks. Iron Floor starts stiff, without headroom memory |
| S1.7 | First use in a song: one part is ours | The rest of the song is identical, sample for sample |
| S1.8 | **Gate: go or no-go** | Blind and equally loud: the three pitched voices are told apart by ear, and bass and lead hold their own against good software synths. If not, S1 continues or the workstream stops |

The three flagships stay the same through S2 and get better there. New sounds do not replace them.

| Card | What you should hear | Rejected if |
|---|---|---|
| **Iron Floor** | Authority from the center. Warm but not dull, and its notes can be followed on a small speaker | It is a loud sine, beats without control, is muddy, or buzzes |
| **Velvet Current** | A close, smooth lead that you recognize again. Soft and expressive | It is a plain oscillator, drifts at random, is harsh on top, or needs reverb |
| **Glass Ember** | A crystal pluck you can almost touch: a careful attack, then a ringing body | It is a click followed by a tone, scrapes, smears, or whistles in high notes |

## Phase S2: circuits that respond

| # | Milestone | Done when |
|---|---|---|
| S2.1 | Better gain cells: bias, drive, headroom, conditioning between stages, protection against aliasing | Two-tone and chord tests; compared with a finer reference |
| S2.2 | Memory: a virtual supply that gives way under load, stiff by default (EE-02), and a slow state that remembers recent playing (EE-06) | Same result at any block size; full recovery after silence; heard as better than the stiff one, or dropped |
| S2.3 | Resonators, first alone, then coupled | Modes match the calculated pitch and decay on every note, with strike levels balanced; the coupled system is proven stable as a whole, with a margin; coupling is heard, or dropped |
| S2.4 | Movement: separate envelopes for partials and bands, one shared body for many voices | Motion follows the playing and repeats with the seed |
| S2.5 | Component registry and compiler: typed connections, limits, no illegal loops | A bad recipe is refused before any sound, with a reason. Built only now, from cells that have proven themselves |
| S2.6 | Four voices: **Copper Bloom** (chords), **Molten Choir** (pad), **Obsidian Bell** (struck), **Voltage Fracture** (driven lead and impact) | Chords stay clear at 1, 4, 8, 16 and 32 voices, and in mono |
| S2.7 | **Gate: premium when dry** | Bass, lead, chords and pad compared with quality instruments. Without hardware the result says "hardware not tested". Nothing exotic starts before this passes |

## Phase S3: instruments you can play

| # | Milestone | Done when |
|---|---|---|
| S3.1 | The full MIDI contract (§5.2): sustain, bend, pressure, CC 1, 7, 11 and 74, legato, overlapping notes, panic | One test for each row; no stuck note under random input |
| S3.2 | Voices: pool, stealing without clicks, mono, poly and legato | The most voices allowed, plus fast controllers, without a click |
| S3.3 | Three to six controls with meaning for each instrument, such as warmth, motion and expression | Useful at 0, 25, 50, 75 and 100%, alone and in pairs, also while notes ring. A control that is not mapped is reported, never silently ignored |
| S3.4 | Library: instruments enter `daw presets`, stable IDs, saved versions, migration, missing instrument handled | An old project reopens and sounds the same, or says why not |
| S3.5 | The composer plays them: force, swells and the character of a telling drive tone | Songs choose them by fit, among all others. No song uses only ours unless asked |
| S3.6 | Speed: vector code with a plain fallback, block timing, no allocation while playing | Goal: 32 moderate voices at 48 kHz and 128 samples; 99% of blocks in under a quarter of their time |
| S3.7 | Four voices: **Midnight Pressure** (dark bass), **Aurora Body** (pad), **Threadlight** (singing lead), **Foundry Keys** (keyboard) | The same phrase at five levels of effort differs in tone, not only in level |
| S3.8 | Live playing, after 4.1: keyboard input, seek, loop | 10 minutes on the reference PC without a dropout |
| S3.9 | **Gate: it plays music** | Solo, chords, fast runs and a full song are judged by ear, dry and in context |

## Phase S4: sounds nobody has heard, and effects

| # | Milestone | Done when |
|---|---|---|
| S4.1 | Lab: bounded variations with seeds, measured, filtered, sent to a person, then frozen | Unstable and near-identical candidates never reach the listener. Every pick keeps its recipe, seed and notes |
| S4.2 | Three experiments from the backlog below, one at a time, each for a sound with a purpose | Each has an experiment record and ends as keep, iterate or drop. At least three kinds of behavior survive |
| S4.3 | Effects triggered by a note: exact length, tails, loops, risers in tempo | A riser ends on the exact sample; a loop has no audible seam over 10 repeats |
| S4.4 | Seven sounds: **Living Crystal**, **Liquid Brass**, **Stellar Dust**, **Gravity Rise**, **Rift Opening**, **Signal Decay**, **Pulseveil** | They differ in behavior, not only in EQ |
| S4.5 | Feeds F7 of the FX route | `daw fx` recipes use them as attack, body, texture or tail |
| S4.6 | **Gate: new and useful** | People choose them in a real cue over a conventional sound |

## Phase S5: a library to rely on

| # | Milestone | Done when |
|---|---|---|
| S5.1 | Hardening: long runs, damaged files, reproducible builds, checksums, license list | All pass on a clean machine, together with 5.6 |
| S5.2 | Release pack: at least one approved instrument for bass, lead, chords or keys, pad, pluck or mallet, texture, rhythm and effects | Each has a range, controls, cost and a dry clip. Failed ideas are left out or labeled |
| S5.3 | Proof of growth: one new instrument from existing parts, and one new part | Neither changes the DAW or an old project |
| S5.4 | Five original mini cues and a set of one-shots for games | Quiet wonder, industrial urgency, uncanny exploration, cinematic escalation, intimate resolution |
| S5.5 | **Gate: release** | Every promise has evidence, or is listed as not reached |

Mac, CLAP and game engine versions would each need a gate of their own.

## The experiment backlog

Ideas borrowed from other fields of electronics. Only the first two and the steady engineering are part of the foundation. The rest wait for S4.

| ID | Borrowed from | Musical aim | When |
|---|---|---|---|
| EE-02 | Power supplies | Accents that push back, chords that breathe | S2.2 |
| EE-06 | Heat and memory in parts | Tone that remembers how you just played | S2.2, more in S4 |
| EE-10 | Chip design | More voices for the same sound | Always |
| EE-01 | Robot motion | Filters and expression with weight and a natural overshoot | Simple form in S1, full form first in S4 |
| EE-03 or EE-05 | Radio mixing, or reflections in cables | Tuned metal, or strings and cavities | Second in S4 |
| EE-04 or EE-07 | Oscillators that lock, or switches with two thresholds | Disorder that finds its chord, or a sudden change of temper | Third in S4 |
| EE-08, EE-09 | Clocked charge, self-regulation | Rhythmic color, clarity in dense chords | Only for a sound that needs it. EE-09 stays off by default |

EE-04 is worth an early look: two voices that beat against each other and then lock is tension and release inside one sound, which is what the composer already
writes with notes.

## Proof

- **Fixtures:** the fixtures of §7.1 and §7.6 (MIDI, FX, DSP, TONE and EE) become files in `tests/synth/`. A small set runs on every push. Long renders run on the reference PC.
- **Listening:** 1 to 5 for core, body, character, expression, life, clarity, fit and artifacts. A gate needs a median of 4 for core, character and fit, and
  no unresolved fault. Also in mono, at low level and on a small speaker.
- **Three questions, three kinds of evidence:** Is it correct? Is the fast version true to the careful one? Would someone choose to play it? Passing the
  first two says nothing about the third.
- **Verdicts:** technical failure, product failure, inconclusive, different on purpose, or pass. "Inconclusive" is tested again and never counted as a pass.
- **Records:** `docs/evidence/synth-N.md` holds results, limits and decisions. Our own clips may be published. Clips of other synths stay on the owner's PC.

## Order

| When | Synth | Beside it |
|---|---|---|
| Now | S1, as a VST3 plugin from the first day | The open parts of Phase 3. Judging songs waits until both have moved on |
| Then | S2 | F1 to F4, the first FX steps |
| With Phase 4 | S3, because live playing needs 4.1 | F5 to F8; S4.3 helps F7 |
| After S3 | S4 | Phase 5 |
| Before release | S5 | 5.9 and the one-button setup |

The owner decided on 2026-12-23 to build first and to come back to judging songs later.

## What needs a person

| Needed | For |
|---|---|
| The reference PC, named, and two or three synths to compare with | S1.1, S1.5 |
| The owner's ear, during the work and at every gate, and if possible two more listeners, one of them a musician | Every phase |
| Access to a good analog synth, if a hardware claim is wanted | S2.7 |
| Yes to each new dependency. None is planned for the core | Any phase |

## Risks

| Risk | Early sign | Response |
|---|---|---|
| Months of circuits, and nothing worth hearing | S1.8 | Stop or simplify there. That is the purpose of S1 |
| It becomes a circuit simulator | A general solver before S2.5 | Fixed cells until two real instruments need more |
| Feedback runs away | S2.3 | Prove stability on paper, then stress it. A limiter is not proof |
| Too slow for many voices | S2.6 | Measure each cell's cost; oversample only the part that needs it |
| Our sounds become the new single flavor | The library count for each song | The same limit that holds for every other synth |
| It takes time from the composer | Gate 3.9 slips | 3.9 comes first |

## Coverage of the design's requirements

| Requirement | Where | Requirement | Where |
|---|---|---|---|
| R01 clean sources | S1.2 | R10 extension | S2.5, S5.3 |
| R02 harmonics, resonance, feedback | S1.4, S2.1 to S2.3 | R11 safety | S2.5, S5.1 |
| R03 recipes, IDs, migration | S1.6, S2.5, S3.4 | R12 original, no purchases | All, S5.2 |
| R04 MIDI, live and offline | S1.3, S3.1, S3.8 | R13 tone engine | S1.4, S2.1, S2.2 |
| R05 real-time core | S1.1, S3.6, S3.8 | R14 early comparison | S1.8, S2.7 |
| R06 reference and fast rendering | S1.5, S2.1, S3.6 | R15 four circuits | S1.6, S2.6, S4.4 |
| R07 dry, context, technical gates | Every gate | R16 component rules | S1.4, S2.3, S2.5 |
| R08 DAW adapter, no AI needed | S1.7, S3.4, S3.5 | R17 expression | S1.3, S3.3, S3.7 |
| R09 lab and provenance | S4.1 | R18 bounded experiments | S2.2, S4.2 |

# CLI DAW: execution plan

How the five phases in the Technical Design Document (TDD v1.3) get built, in what
order, and what evidence closes each one. Section references (§) point to the TDD.
The TDD stays the authority on requirements; this file is the authority on sequence
and status.

**Status:** Phase 1 is done, provisionally: it still needs a check on a clean Windows
machine. Phase 2 is done. The owner closed Phase 3 on 2026-12-23: [`daw compose`](composing.md) writes, builds and
mixes whole songs. Listening scores and a blind comparison were [skipped](evidence/phase-3.md). Under way is the
[FX route](fx-plan.md) for games: F1 to F8 are built and wait for a listener. Phase 4 comes after it. A third workstream has begun:
[our own synth](synth-plan.md), a VST3 plugin with 86 presets. The owner has heard 78 of them and picked 36 for songs. The nine newest play only in the cyberpunk style. The owner has approved two of them, Friction Saws as its techno lead and Squelch Pulse Bass for songs that drive; the others wait to be judged. Its notes can now behave like living ones ([sound rules](sound-rules.md)), and the owner compared and chose the new versions of 21 of them.

## Not trained on anyone's art

A core rule of the owner, 2026-12-26: the composer and the taste are never trained on existing human art. Only technique and style that are free to all go in, as rules, with
guardrails that are tested. See [principles.md](principles.md). It outranks every feature below.

**The personal taste** is built (2026-12-26): defaults, then the user's own rules in `My Taste.json`, then the request. It learns only from what a user says and changes in CLI DAW. 

**The check of everything new** is built (2026-12-26, `quality.py`). A new song is judged after its mix: a covered melody, clipping and parts that stand apart are corrected if a second export
proves it, and the rest is reported. A take of a sound effect with a fault is replaced while it is made. Over 31 finished songs it found something in 4, and over 77 new effects in 1. Next: measuring single notes.

## The hypothesis

**Most AI-made music and sound is flat, dull and all one flavor.** Fixing that is the reason for
this project, in both routes: Music and [FX](fx-plan.md). It is the project owner's hypothesis,
so it gets tested, not assumed.

| Problem | What we do about it | How we check |
|---|---|---|
| Flat | Drive, layers, width, movement, expressive playing | Preferred to the plain version at equal loudness |
| Dull | Rich source sounds; bold EQ so each part has its own space | Same, plus tone and dynamics measured for each part |
| One flavor | Different palettes, forms and settings each time; families of variations | No two songs share the same palette; no near-duplicates in an FX family; listeners can tell pieces apart |

The third row also applies to us. The standard sound for each role is a **starting point**:
composed songs must vary it to suit the brief, or it becomes our own single flavor.

Evidence so far: one listener, the project owner, preferred the driven "Undertow" in a comparison
that was not blind. Stronger evidence needs blind tests, more listeners, and comparisons against
output from other AI tools. The first of these belong to gates 3.9 and F10.

## Requirement: songs are free to release

Set by the project owner, 2026-12-22:

> Users can commercially release music created with CLI DAW in games, films, and other products without royalties
> or required credit to CLI DAW. The default instruments, samples, and models must support that workflow without
> adding attribution requirements to exported music.

How it is kept: every default source is listed with its evidence in [rights.md](rights.md). A test refuses a default
recording that asks for credit. The composer leaves out a sound whose terms are unclear, and an export warns when a
song uses one. Any AI model or new sound source has to pass the same check before it becomes a default.

## Approach

1. **Build a thin working path first, then widen it.** Every milestone ends with
   something that runs from the command line.
2. **Settle the riskiest unknowns in Phase 1.** Three questions could change the
   design, so they are answered before anything is built on top of them:
   - Can we load a chosen factory sound without opening the plugin's window?
   - Can a real plugin run inside a restricted Windows process?
   - Is offline rendering of the chosen plugins repeatable enough to test?
3. **One engine, one project model.** Playback, preview, stems and final export all
   go through the same C++ block renderer. Stems are tapped in the same pass as the
   mix, because plugins with random modulation would not add up across separate passes.
4. **Python decides, C++ performs.** Python owns the CLI, composition, Pulse, sound
   selection and mix decisions. C++ owns plugins, timing, audio, metering and devices.
5. **The security and rights rules arrive with the feature they protect**, not at
   the end (§8.9, §10.6).
6. **A gate closes on recorded evidence.** Code existing, or a command exiting 0,
   does not close a phase.

## Technical decisions

| Area | Choice | Why |
|---|---|---|
| Plugin hosting | Steinberg VST3 SDK 3.8.1, pinned by commit | MIT licensed; includes hosting helpers |
| Engine | C++20, CMake, MSVC 2022 x64 | First certification target is Windows x64 |
| Audio device | miniaudio (WASAPI) | Public domain or MIT-0; one file; confirmed in 4.1 |
| Loudness | libebur128, checked against EBU vectors | MIT; avoids a homemade meter |
| CLI and music logic | Python 3.12+, `jsonschema`, `mido`, `numpy` | Small, permissively licensed set |
| MIDI files | `mido` for import/export only | The native scheduler stays authoritative |
| CLI to engine | Versioned JSON over stdin/stdout, logs on stderr | §4.3; named pipe added in Phase 4 for live sessions |
| Tests | CTest, pytest, GitHub Actions on Windows | Our own fixture plugins run in CI; vendor plugins run on the reference PC |
| Large files | SDK, build tree, sample content and caches live outside the repo in a configurable folder | Keeps the repo small and allows another drive |

**One change from §11:** Python modules live in one package, `src/cli_daw/`
(`composition`, `pulse`, `performance`, `security`, and so on), instead of as
top-level folders. Generic top-level names would collide with other packages once
installed. The module boundaries stay the same.

## Phase 1: a real plugin makes real audio

| # | Milestone | Done when |
|---|---|---|
| 1.1 | Skeleton: CMake, Python CLI, JSON worker protocol, CI, dependency and license inventory | `daw doctor` runs locally and CI is green |
| 1.2 | Fixture plugins: deterministic synth, gain effect, fixed-latency effect, and deliberate crash and hang plugins | They build and pass the SDK validator (the crash/hang pair excepted) |
| 1.3 | Host and offline renderer: load, buses, events, state, streaming WAV writer | 10 s at 48 kHz is exactly 480,000 frames; note onsets within 1 sample; no NaN/Inf |
| 1.4 | Scanner and catalog: approval, fingerprint, separate process, timeout, quarantine | A crash or hang is quarantined and the CLI survives; a changed binary is blocked |
| 1.5 | Bootstrap: plan/apply, pinned SHA-256, consent, safe extraction, resume | Bad hash, declined license and path-escape tests all stop cleanly |
| 1.6 | **Spike: loading sounds without a window** | Three Surge XT factory patches and one sfizz SFZ load by state, sound different, and survive reload |
| 1.7 | **Spike: process confinement** (AppContainer, job limits) | Written decision with exactly what is enforced and what access remains |
| 1.8 | Gate: real instrument, real effect, recorded evidence | You hear a real synth through a real effect; all §7 Phase 1 checks recorded |

**Finding on 1.6.** Surge XT patches and sfizz SFZ instruments both load by state alone,
confirmed by test. The fallback, a guided setup per sound, is not needed for either.

**First plugin pair:** Surge XT 1.3.4, with Surge XT Effects from the same download as
the first effect. The Surge XT and sfizz releases checked carry no GitHub-provided digest, so
we record and pin our own SHA-256 after review.

## Phase 2: a working multitrack studio

| # | Milestone | Done when |
|---|---|---|
| 2.1 | File safety layer: scoped paths, staged writes, locks, recovery | Kill-during-save, full-disk and path-escape tests keep the last good revision |
| 2.2 | Project schema v1, stable IDs, revisions, migrations, safe-open | Save, reopen and edit one clip; everything else has identical hashes |
| 2.3 | Timeline: tempo/meter maps, MIDI and audio clips, automation | No drift over 48 bars; stable ordering of simultaneous events |
| 2.4 | Mixer graph: inserts, faders, pan, sends, returns, buses, latency compensation | Impulse test aligned within 1 sample, including through a return |
| 2.5 | Export: master, mix, stems, MIDI, manifest | Float stems sum to the premaster with residual at or below -90 dBFS |
| 2.6 | CLI editing, undo, section preview, backup/recover | Transpose one clip, preview it and undo it with no side effects |
| 2.7 | Pulse contracts (ArrangementSpec, LoopSpec) and origin ledger | Repeated clip lands on exact samples; unknown-source assets are refused |
| 2.8 | Gate: hand-written 48-bar piece at 64 BPM | Exactly 8,640,000 frames; at least 3 instruments and a shared effect return |

2.1 comes first because every later feature writes files through it.

**Two simplifications of the TDD's example project.** There is no separate premaster bus:
the premaster is what arrives at the master bus, before its effects. Notes live in named
patterns that clips refer to, so repeats share one source and edits stay local.

## Phase 3: composer, arranger, performer

| # | Milestone | Done when |
|---|---|---|
| 3.1 | CompositionSpec and PerformanceSpec schemas; seed and lock rules | Same spec, seed and catalog gives the same project; locks hold |
| 3.2 | Harmony, voice leading, motif, bass, drums, long-range form | Structure checks pass in 4/4 and in one of 6/8 or 7/8 |
| 3.3 | Pulse arranger: sections, repeats, variation, loops | Rearranging a section leaves its motif and locked parts untouched |
| 3.4 | Performance: phrasing, velocity, groove, controllers by instrument family | Expressive version preferred to rigid at matched loudness |
| 3.4a | Playing that knows its instrument (new in TDD v1.3, §8.3.1 to 8.3.4) | Every control we claim is proven by a render; steps 1 to 6 below are done; a musician hears the direction of each phrase |
| 3.5 | Free studio pack: every mandatory role certified | Each role has a patch rated 4/5 or better; synth roles have 3 or more patches |
| 3.5a | Channel strip on every synth track: smooth compressor, tube preamp, broad EQ, then a de-esser or limiter where needed, with starting settings for each role; light color on the master | Preferred to the dry version at matched loudness; no added clipping; each stage can be turned off |
| 3.5b | Standard production: two or three layered synths per main part, a separate EQ space for each role, width and movement on pads and leads; optional pumping | Preferred at matched loudness; bass and kick stay centered; still works in mono |
| 3.6 | Sound search: tags, measured features, ranking, negative traits | Stable ranking; no invented sounds; missing roles reported honestly |
| 3.7 | Symbolic originality check | Transposed and tempo-changed copies caught; shared generic chords not flagged |
| 3.8 | Ambient and one contrasting template; schema-only planner fixture | Guided `daw compose` works with no AI model |
| 3.9 | Gate: 3-minute atmospheric track, contrasting piece, odd-meter piece | Listening scores recorded on the §9.4 rubric; no shared palette between pieces; blind preference over plain versions |

3.2 to 3.4 need only Phase 2. 3.5 needs only Phase 1, so pack certification can
start early; it includes license review and listening, which cannot be hurried.

**What TDD v1.3 adds (3.4a).** Compared line by line with v1.2, the change is one new chapter on expressive playing, a
line in Phase 3 that points to it, and its sources. No phase is added. In short: first decide how a phrase should be played, then
use only controls that are proven to work on that instrument.

| Asked for | Today |
|---|---|
| Phrases with a direction, touch by instrument family, seeded variation | Built |
| Slow sounds play early, so that they are heard on time | Built |
| A control that does nothing is reported | Built, as a warning after rendering |
| Growing louder also changes the tone | Built for the orchestra, waits for ears. A treble shelf follows each swell, most on brass and least on winds. In a test song the horns moved from -2.8 to +2.9 dB, and the whole mix by 0.6 dB |
| Notes joined into one breath or bow (legato, slurs) | Built. Melodies carry slurs. 199 synth sounds really join them; the others play the notes touching, without a gap or an overlap. No recorded instrument here has joined notes |
| A tested profile of controls for each instrument | Built for what songs use: joined or stacked notes, the mod wheel, the pedal (`abilities.py`). Each sound plays a trial. What gives no clear answer is unknown and is not used. Bend, aftertouch and expression were not tried |
| Starting in the middle restores pedals and controls | Built. A section is always rendered from bar 1, so it is right by itself. Seamless loops were not: they now begin with pedals and wheels where the song has them, and leave none over |
| MIDI export lists what it cannot carry | Built. `daw bounce --midi` shows the list and keeps it in the manifest |

Order of work:

1. A profile for each instrument: which controls it has, what each does, and whether that is unknown, documented or proven by a render.
2. Measure the recorded instruments we use: does a control change the tone, or only the volume? Do overlapping notes join? *Answered from
   their files: no recorded string, brass or woodwind instrument has any control for tone, and none has joined notes.*
3. Swells use the tone control where one is proven. *None is, so the channel does it instead.*
4. Slurs are written into the phrase, then played only by instruments that can. Sliding and forced legato are never turned on for a whole track. *Done.*
5. Starting, stopping and looping restore the state. MIDI export lists what it cannot carry. *Done.*
6. Stiff and expressive versions of one phrase, same instrument, same loudness, for the owner's ear. *The clip is made; waits for ears.*

Special techniques of single libraries stay optional.

**Channel strip (3.5a), requested by the project owner.** The TDD treats saturation as an
optional color. Here a full strip is a standard part of the sound, so synths do not come
out thin. The order is that of a classic tube channel strip, which compresses gently *before* its preamp,
then applies a broad passive EQ, then a de-esser or limiter. First candidate: several
instances of Airwindows Consolidated (free), one per stage. The aim is that kind of sound,
not an exact copy. Settings differ by instrument: drive that helps a bass can blur a pad.

Measured on "Undertow" (six u-he synths, every part at equal loudness): driving the parts
lowered the mix's peaks by 3.8 dB relative to its average level, so a loud master needs less
limiting. The overall tone moved only about 2 dB in any band. Choosing sounds with more
harmonics changed the tone more than the strip did, so both matter.

**Decision, 2026-12-22:** the project owner compared both at equal loudness and preferred the
driven version (one listener, not blind). They also asked for layering, bolder EQ, width and
movement on every song (3.5b). Recipes for each role are in `src/cli_daw/production.py`. Pumping
is optional and must be gentle and follow the feel of the song: on slow songs the bass rises in a
straight line across each bar instead of ducking on every kick. `daw pump` picks by tempo, and
`daw lfo` offers six shapes. Both use volume automation, so they need no plugin. The strip settings in `examples/undertow.py` are
the starting point for each role in 3.5a, and composed songs use a driven strip by default.

**Status, 2026-12-22.** 3.1 to 3.4 and 3.6 to 3.8 are built and tested, except for the listening
comparison in 3.4. Recorded instruments now play in projects (3.5). Still open: pack certification (3.5),
and the gate (3.9).

**Pack certification, 2026-12-23.** The machine's half is built: every sound is now played across its whole part, not only on one
note. Of about 2,000 sounds that had passed, 103 failed: 46 never stopped, 29 went out of tune somewhere in their range, 23 got
quieter when played harder, and 5 nearly vanished on some notes. They are out of new songs. The other half is ears: `daw presets audition` makes
clips of five sounds, `daw presets rate` records 1 to 5, and `daw presets status` shows what is missing. Approved ratings can ship
with the program (`src/cli_daw/ratings.json`), so a new user starts with sounds that someone has liked. No sound is rated yet, so 3.5
stays open.

**Second blind test, rules set 2026-12-22, before any vote.** Twelve pairs of clips from six new songs, at equal
loudness, in random order. The listener picks A, B or no preference.

- Six pairs compare a new lineup with the old stacked layers, from the same brief, seed, tempo, key and form.
  The new way passes with at least 5 of 6. By guessing, that happens about 1 time in 9.
- Six pairs compare the new playing with stiff playing, with the same sounds. 3.4 passes with at least 5 of 6.
- "No preference" does not count for the new version.
- Each pair also asks which clip feels meant, with a real emotion. The owner defines slop as an emotionless jumble of
  notes that only pretends to be intentional. If two or more of the six new lineups feel like "neither", the next
  work goes into the writing itself, whatever the preferences say.
- One listener is a check, not proof.

**Results.** Neither comparison passed.

- New lineups: 1 win, 4 losses, 1 tie. All four losses were lineups thinned to mostly single sounds. The win and
  the tie were the machine lineup, which still had two or three layers. So depth was lost, and layers came back to
  every lineup. That this was the cause is likely, but not proven.
- New playing: 4 wins, 1 loss, 1 tie, against no preference last time. 3.4 stays open.
- "Neither feels meant" was chosen twice: once for the synthwave lineup pair, once for the electric playing pair.
- Two notes on the bass: one stopped dead between notes, one had too much tone. In slow styles the bass is now
  mostly a sub, the layer above it is softened, and held notes are tied together.

**Decision, 2026-12-22:** the owner doubts that blind tests are the way to better music. They can choose between
two versions, but they cannot say how to write something moving. From here, finished songs go out for plain notes,
each note is traced to its cause in the tool, and the work goes into the writing. Blind tests are kept for gates.

**What the melodies looked like, 2026-12-22:** note by note, the old ideas were random steps picked by a score. Repeats
were bent to fit the chords until they could not be recognized, and in the short test songs the tune was often first heard at
the peak. The writing now starts from what the song says (see "What a song says" in composing.md). In 180 test songs,
every return of the idea keeps its line, and every song has at least two. Whether it moves anyone is for the
owner to say.

**The owner's way of building a song, 2026-12-22:** the idea has to work with a piano, a voice and a clap. It is first told in a
small, focused view; then the picture opens in highs, lows, width and players around the same core. Something is changed only
to challenge or strengthen the idea. The composer now checks the bare tune before it orchestrates, and starts from the core.
Measuring finished songs also found faults that the notes alone did not show: one song began with eight silent seconds,
intros were 17 dB under what followed, and builds hardly grew. All three are fixed in the tool.

**Verdict, 2026-12-22:** the owner heard the battle theme with only a piano and a backbeat, and said it works. This is the first
theme from the new writing to be judged. The full battle and spy pieces
keep what the piano version has, by the same ears. Next: very different sentences, to see that this was not luck.

**Next for the composer: write like an orchestrator, 2026-12-22.** The owner asks for more from classical orchestral writing,
also when synths play. Today most parts put layers on one chord. To build, in this order:

1. **Voicing across instruments:** the chord is spread over the parts, wide at the bottom and close at the top, with a role for
   each register, and no two parts in the same place by accident.
2. **Inner voices that move:** suspensions, passing notes and lines in contrary motion to the bass, instead of held blocks.
3. **Doublings chosen for color:** unison, octave, thirds and sixths, and which sounds blend or stand apart.
4. **The tune passed around:** another instrument takes the idea, in another register, with a countermelody under it.
5. **Harmony with more direction:** secondary dominants, borrowed chords, sixth chords, pedal points, and cadences that are
   delayed or avoided. The guards against wandering chords stay.
6. **Texture as form:** solo, chorale, pulse, tutti, and the silence before a tutti.

Romantic music is the first model, because its aims match the owner's: feeling, story and long arcs. Traits to build
([overview](https://en.wikipedia.org/wiki/Romantic_music)):

- Longer, more defined themes. A quiet melody over broken chords, with an agitated middle and a changed return.
- A theme belongs to a person or an idea, and is transformed as the story changes. In `daw soundtrack`, pieces share a theme
  today. Later the hero's theme should return broken in defeat and broad in victory.
- Harmony that goes to the subdominant side and to distant keys, with more chromatic notes.
- A wide range from very soft to very loud, and the full range of the piano.
- Orchestra in blocks, like changing the stops of an organ.

Those are traits the overview names. The table is our own: general theory turned into something to try and judge by ear, with no
promise about what a listener feels.

| Purpose | What changes | How it unfolds | State |
| --- | --- | --- | --- |
| Longing | A note is held into a chord it does not belong to | It gives way by step, later than expected | The melody leans at phrase ends. Not yet in inner voices |
| Swell | Pitch, loudness and texture rise together | The theme returns higher with strings; the fullest sound waits for the peak | Level, highs and width open together. The theme does not climb with them yet |
| Intimacy | One exposed instrument, few notes, rests | Before and after the big moments | The first telling stands alone |
| Restlessness | The expected ending is redirected | The phrase goes on into another harmony | Missing |
| Transformation | A known theme gets other chords, rhythm, register or players | After it has been heard whole, when the story turns | Done in the composer: chords, rhythm, and players in the orchestra. One song preferred by ear |
| Phrasing | Timing, touch and loudness follow the direction of the phrase | It eases into the arrival and relaxes after it, with the pulse intact | Loudness and touch: done. Timing: missing |

The owner's second guide, on voice leading, filled the gap the overview left. It cites its theory sources, and keeps theory apart
from its own suggestions. Built from it on 2026-12-22, for every lineup and not only for orchestras:

- Four voices are led through the whole song at once. Shared notes stay, leading notes rise, sevenths fall. In 120 songs with
  4,807 chords there are no parallel fifths or octaves, no crossed voices and no leaps beyond six half steps.
- Inner voices move for a reason: a held note that gives way, a passing note, a neighbor. They listen to the tune and stay clear of it.
- `romantic` chords: phrases that borrow from the other mode, are led astray once and come home. The bars before the peak hold
  the dominant. This settles "restlessness" in the table, and "longing" in the inner voices.
- An `orchestra` lineup: every voice has its own section, winds breathe where the tune is silent, and the tune passes from
  a soloist to the strings and then to everybody. Volume curves give the recorded instruments the swell they lack.
- Everybody leans back into the end of a phrase, which settles "phrasing". The pulse returns on the next bar.
- A mono synth plays one note at a time. It now gets a single line, or is recorded once for each voice of a chord. Before,
  the piano lineups gave octaves to mono synths, which played only one of the two notes.

- The owner's third guide, on motifs, gave the theme a story: a glimpse, the whole idea, an argument that presses it into short
  notes and cuts it off, and a complete, slower return at the peak. Its end is held back until then.

- Each telling has a character: hesitant, determined or fulfilled. It decides how the tune lands, how it is played, who plays it
  and whether a second voice stands beside it. Built 2026-12-23, not judged by ear yet.

Still missing: changes of key by a shared note.

First verdict, 2026-12-23: of two dragon fights from the same sentence, the owner chose the new orchestra over the earlier layered
version as the better story. That is one song. Whether the theme is recognized at the peak, and whether the strings and horns
sound alive, is still open.

Techniques are learned as traits. No piece is copied. Each step is checked on synth lineups and recorded ones.

**Goal for the end user:** one plain sentence in, a fitting soundtrack out. `daw soundtrack` is the first version. It knows more than 2,000 words
for scenes, places, styles and instruments ([vocabulary.py](../src/cli_daw/vocabulary.py)); the Phase 5 planner should understand free text.

**First listening, 2026-12-22** (one listener, the project owner; no scores given yet):

- The three composed songs "sound great", but share a synthetic flavor.
- That matches the data: TyrellN6 played 7 to 9 of the 12 to 14 melodic layers in each song. Layers of a
  part now come from different synths, and each further use of the same synth counts against it.
- Blind comparison of stiff and expressive playing: no preference. **3.4 has not passed.** Next try:
  wider dynamics, tone that opens and closes with the phrase, and sounds that respond to touch.
- More synths can only go so far, so 81 recorded instruments were added: strings, brass, winds, pianos,
  mallets, plucked, keys and drums, played by sfizz. The verdict: better. `daw recorded install` fetches the
  exact files that were reviewed. Each template says how likely each layer is to be real.
- Standing rules from the owner: every song mixes real and synth sounds, pianos are earthy and not too
  bright, and the reverb's wet signal gets a low cut and a little predelay. No instrument may need a credit.
- Chord changes were "all over the place", so songs now use four-chord loops, and guardrails check every
  song before it is saved. A synth bass gets a high cut when only a low sub is wanted.
- "We need more arrangement styles than just 4 chord songs": there are now seven chord styles and six song
  shapes, chosen by seed and mood or by words, and any song can be exported as a seamless loop for games.

**From the owner's composition guide.** Added: named drum grooves, the signature chord of each mode, different
groupings for 5/8 and 7/8, a second instrument that answers the melody, and a rest before the
peak. Now possible with recorded instruments, but not built: orchestral roles and scoring to picture. The guide's
layered cues that react to game events belong with the [FX route](fx-plan.md).

**Repeatable parallel rendering.** The engine plays different plugins at the same time, but
copies of one plugin always run one after another in a fixed order. Copies of TyrellN6 share hidden state,
so running them side by side changed the audio from one export to the next.

## Phase 4: production quality

| # | Milestone | Done when |
|---|---|---|
| 4.1 | Device playback: real-time callback, ramped start, safe stop | 3 minutes at 512 frames with zero underruns on the reference PC |
| 4.2 | Metering: peak, true peak, RMS, LUFS, spectrum, stereo | Matches reference vectors within tolerance |
| 4.3 | Advanced routing: sidechain, parallel, multi-output, smoothing | A kick measurably ducks a bass through a certified compressor |
| 4.4 | Automatic mix and master with bounded corrections | Fixes a seeded clipping/masking fault without touching the arrangement |
| 4.5 | Session: loop, seek, A/B, audition, undo | Three sounds auditioned on one part with no stuck notes |
| 4.6 | Cache and freeze | Cached output matches an uncached render; correct invalidation |
| 4.7 | Pulse audio: analyze, cut, smooth, release, loop export | Exact loop length and clean seam after repeats |
| 4.8 | Critique reports, reference traits, rendered-audio originality check | Measured facts kept separate from opinion; a reused sample is caught |
| 4.9 | Gate | §7 Phase 4 checks recorded, including before/after listening |

4.2 comes before 4.4: automatic mixing is only as good as its meters.

**Known gap to resolve:** no no-account plugin has been confirmed to offer a working
sidechain input. If none passes in 4.3, the feature is reported as unavailable in the
default pack and offered only through an optional account-based pack.

## Phase 5: plain language, then release

| # | Milestone | Done when |
|---|---|---|
| 5.1 | Planner interface and first provider, typed output, cost limits | Malformed output, outage and timeout leave the project unchanged |
| 5.2 | `daw compose "..."` from start to finish | One command gives a mixed, mastered, checked preview |
| 5.3 | `daw revise`, preview, apply, compare, undo | "Softer drums" changes only drums |
| 5.4 | Hostile prompt and metadata tests; artist and song abstraction | No unauthorized file, network, install or lock change |
| 5.5 | Minimal StudioProfile | Explicit requests always override the profile |
| 5.6 | Guided setup, repair, offline mode, update and rollback | Clean Windows machine to first sound |
| 5.7 | Full benchmark: 12 briefs, 3 seeds each | At least 29 of 36 pass, and at least 2 of 3 seeds for every brief |
| 5.8 | Optional: Pressor export (built, see [evidence](evidence/phase-5.md)), cue families | Ships only if its own tests pass; never blocks release |
| 5.9 | Signed release and novice test | At least 4 of 5 novices finish unaided |

### Later: Linux

A version for Linux that is proven, not only built. No date yet. Today CLI DAW runs on Windows only. The composer and the sound rules are plain Python and should move easily. These parts are tied to Windows:

| Part | What it needs |
|---|---|
| Audio engine and our own plugins (VCSE, Woodgrain, Iron Current) | Built and tested for Linux. Files, processes and plugin loading use Windows calls today |
| Limits on plugins and on how much of the computer is used | The same protection with what Linux offers |
| MP3 and FLAC | Another encoder: today they come from Windows itself |
| Surge XT, OB-Xf, sfizz, Airwindows, FFmpeg | A Linux version of each that is checked for origin, license and viruses like the present ones |
| Installer, menu entries, repair and uninstall | Their own way on Linux |

**Done when** the same request with the same seed gives the same notes and nearly the same sound as on Windows, every test passes on Linux for each change, and a person on a fresh Linux computer
installs it, makes a song and an effect, and removes it again without help.

### Next: feedback on a finished song

Someone exports a song, listens, says what they would like different, and only that changes. What `daw change` did with such
sentences on 2026-12-26:

| They say | What happens | What should happen |
|---|---|---|
| "make the bass louder" | Works: only the bass goes up | |
| "try a different lead sound" | Writes a new melody | The same notes on another sound, picked for the style |
| "replace the lead with a piano" | Not understood | The same notes on that instrument |
| "add more drums to this song" | Turns the drums up | More drum parts and busier patterns, at the same balance |
| "make the bass louder in the chorus" | Louder in the whole song, and it reports that "chorus" was not understood | Louder in the chorus only. Until then, nothing changes |
| "take out the drums in the intro" | Not understood | Drums silent there only |

Each needs a before and after clip at matched loudness, one step of undo, and a test that every other track stays the same.

The benchmark harness starts in Phase 3 with a few briefs, so 5.7 confirms quality
instead of discovering it.

## What the listening showed, 2026-12-22

The project owner heard four songs with new structures: "still too similar" and "sounds like 90s midi slop". The
goal is a tool whose every song is better, not a few polished songs. Causes found in the code, and what changed:

| Cause | Change |
|---|---|
| 18 to 20 stacked tracks in every song, all at similar levels | A lineup of a few players, picked for each song |
| Random timing for every note | The group drifts together, and each player has a place in the beat |
| Piano played one note at a time, without a pedal | Two hands, voicing and pedal |
| Exposed solo recordings that cannot swell | Not cast for melodies |
| A snare recorded without its wires | Refused by the sound check |
| Slow attacks heard late | Played early by the measured attack |

A check for programmed playing now runs on every song, and tests run it over a batch of styles, shapes and meters.
It was built from two guides by the owner on humanizing MIDI. Whether songs now sound right needs listening.
Not built yet: a recorded instrument that can swell, and controls checked by ear for each instrument.

## Later in composing: classical eras

Requested by the project owner, 2026-12-22, "without copying". An era is a way of writing, so each one is
built from general traits as its own set of rules, never from a composer's pieces. Names of composers stay
ignored, and every melody passes the originality check.

| Era | What the composer must learn | Sounds |
|---|---|---|
| Medieval | One unaccompanied line in free rhythm, then a second line in open fifths; modes instead of chords | Have: recorders, folk harp, bells. Missing: voices |
| Renaissance | Four or more equal, smooth voices that enter one after another | Have: recorders, Renaissance organ. Missing: choir |
| Baroque | Steady motor rhythm, imitation between voices, a walking bass with chords above it, ornaments | Have: harpsichord, organ, strings, oboe, trumpet |
| Classical | Balanced four-bar questions and answers, light accompaniment figures, contrast between two themes | Have: piano, strings, winds, horns. Missing: a bright early piano |
| Romantic | Long melodies, rich and shifting harmony, tempo that breathes, big swells | Have: orchestra sections, harp, piano. Missing: a large string section |
| Modernist | Harmony without a key, shifting meters, scales of equal steps, repeating cells | Have most instruments |
| Contemporary | Slow change, patterns drifting out of step, acoustic and electronic sounds together | Have most instruments |

Baroque, Classical and Contemporary come first, because their sounds are here. All of them need one new
ability: several independent melodies at once. The scoring styles for picture need it too. Medieval and
Renaissance wait for a free choir that needs no credit.

## A wildcard for the endgame: sounds with character

Some presets carry a song and others do not, and the difference is not in their tags. Sounds are now chosen by mood, tone, level
and touch, which says nothing about whether one is special. Great records share something here that is worth chasing at some
point: learn which voices have range, character and use from what the owner keeps and rejects, without ending up with one flavor.

The [synth workstream](synth-plan.md) gives this a tool: a lab that makes candidates, and the owner's ear to pick (S4.1).

## Our own synth: virtual circuits

Requested by the project owner, 2026-12-23, with a design of its own (VCSE TDD v0.3). A native engine for original
instruments and effects: strong when dry, alive under the fingers, and free to release. It never blocks the DAW.
[The full plan](synth-plan.md) has milestones, tests, risks and the coverage of every requirement.

| Phase | Outcome | Gate |
|---|---|---|
| S1 | Four raw voices, and one of them in a song | Go or no-go: bass and lead hold their own, dry and equally loud |
| S2 | Circuits that respond to playing | Premium when dry, also in chords |
| S3 | Playable instruments that the composer uses by itself | It plays music. The live part waits for 4.1 |
| S4 | New behaviors, and effects for the FX route | People choose them in a real cue |
| S5 | A library to rely on | Every promise has evidence |

S1 is built as a VST3 plugin and waits for a listening round. The owner chose on 2026-12-23 to build first and judge songs later.

## Rock drums: a kit of its own

Built on 2026-12-26. The owner agreed to the download of Big Rusty Drums (CC0), and `kit.py` plays it.

- Rock and metal songs open their cymbals in the big sections, begin new ones with a crash, and walk down the toms in a long fill.
- The groove `floor-tom` has no cymbals at all: straight, half-time and a rolling 6/8. A heavy song may turn it around, with the snare on 1 and 3.
- Later: brushes and mallets from the same kit, for quiet songs.

## Two hundred basic sounds

Asked for by the owner on 2026-12-26 and built the same day: sounds that come with the program, made by our own synthesizer and pressed with Pressor.

- `fx/patch.py` plays a patch: oscillators, struck partials, noise, moving filters, FM, grains, repeats, vowels, and loops without a seam.
- `fx/basics.py` lists 20 groups of ten. Steps, hits and shots come in 3 to 6 versions. Checks: start, end, seam, level, and enough above 200 Hz for small speakers.
- `daw fx basics` and the tool `basic_sounds` hand over the finished files. `make_sound_effects` falls back to them, and "a basic laser, darker" changes one.
- They wait for the owner's ears. A machine can measure a sound, but not say whether it is recognized.

## Audio analysis

A calibrated way to say what is in a render, and what a change did to it. It comes in seven steps, and correct numbers come first:
see [the analysis plan](analysis-plan.md).

## A high-gain amplifier, and two guitars at once

Wanted by the owner on 2026-12-26, after the audio analysis. Heavy rock and metal need a thicker wall than one amplifier gives.

Built on 2026-12-26 as **Iron Current** (`engine/amp/heavy.cpp`), with the plugin base we already had, so no other toolkit and no new license came in.

- Five gain stages with a low cut before each, which lean for a moment after a hard stroke. Bass, middle and treble are one network, solved as a whole. Presence and
  resonance act through the correction of the power section. A gate listens to the clean guitar. The closed cabinet is computed by us, with three microphone places.
- Tests prove that a palm mute hits and stops, that the sixth mute hits as hard as the first, that soft playing is clean in the rhythm channel, that every corner of
  the knobs is stable, and that nothing folds back above -90 dB. Ten seconds take 0.7 seconds to compute.
- A metal song sends one guitar through it and the other through Woodgrain, left and right. Rock keeps Woodgrain on both sides.
- Left out for now: loading cabinet recordings of your own, 8 and 16 times oversampling, separate knobs for each channel, and a window with knobs.
- Not proven: whether it sounds good. That is for ears. There are no claims about any brand or about matching a real amplifier.

## After the phases: one-button setup

Requested by the project owner, 2026-12-22. Once every phase is done and the tool feels good to use,
a dedicated pass makes installation as close as possible to **press one button, and everything is
ready**. It builds on the guided setup in 5.6.

| # | Milestone | Done when |
|---|---|---|
| B1 | One installer with the engine, the command line and everything they need | No Python, compiler or terminal needed first |
| B2 | Free plugins, sounds and samples fetched from their official sources, checked by fingerprint and approved | One screen lists every item, its size and its license; one click starts all of them |
| B3 | Plugins with their own installers, such as the u-he synths | Each opens in turn, and setup continues by itself afterwards |
| B4 | Recovery: resume after a lost connection, repair, update, clean removal | Interrupted setups finish without starting over |
| B5 | Gate: clean Windows machines | One click to first sound, with every other click counted and justified; at least 4 of 5 new users finish unaided |

**Status, 2026-12-24.** The owner made this the goal now, for a small group of friends first, without a signing certificate.
B1 and B2 work: [the package](package.md) installs with one double-click, connects Claude Desktop and similar apps, and "Add music" fetches the
instruments after one yes. A window leads through the license, the choices and the progress. B4 is done: updates, clean removal, resumed downloads and repair work. B3 is not
needed, because no u-he synth is included. B5 is open: no other person has installed it yet.

One limit: licenses are never accepted on someone's behalf, and we only bundle what its license
lets us redistribute. The goal is one button plus as few approvals as possible. Songs must also
work with only the freely fetched sounds, so a skipped plugin never blocks the first sound.

## What needs a person

Software alone cannot close these. The related gate stays open, or is marked
provisional, until they happen.

| Needed | For | By |
|---|---|---|
| ~~Choose the project license~~ Apache-2.0, chosen 2026-12-24 | Anyone else's right to use the code | Done |
| Accept each plugin's license and approve its install | Bootstrap; never accepted automatically | 1.5 |
| Listen and rate | Every phase gate | 1.8 onward |
| Ratify quality thresholds before measuring | Honest benchmark | 3.9 |
| Choose the first AI provider and a spending limit | Natural-language mode | 5.1 |
| Second musician or producer reviewer | Otherwise scores are labeled provisional | 5.7 |
| Code-signing certificate | Signed release | 5.9 |
| Five novice testers and a clean Windows machine | Novice gate | 5.9 |

## Biggest risks

| Risk | Early signal | Response |
|---|---|---|
| Sounds cannot be chosen without a window | 1.6 | Captured states; smaller curated library |
| Restricted process breaks real plugins | 1.7 | Document remaining access and ask for explicit trust; make no strict-isolation claim |
| Music is correct but dull | 3.4, 3.9 | Reopen composition or performance work before adding features |
| Free pack leaves a role uncovered | 3.5 | Report the gap; certify another candidate |
| Automatic mixing makes things worse | 4.4 | Matched-level comparison with bypass; prefer doing less |
| Scope growth | Any | Optional items (5.8) are cut first. The synth can stop at its first gate without harm to the rest |

## Version control

- `main` always builds and passes its tests. Each milestone is pushed when it is
  done, in small commits.
- A closed gate is tagged `phase-1` to `phase-5`, with evidence in
  `docs/evidence/phase-N.md`: commands, expected and actual results, versions, hashes,
  listening notes and open defects.
- This file's status line and the table below are updated in the same push.
- Never committed: vendor plugins, sample libraries, vendor presets, credentials,
  personal paths, or audio whose rights do not allow it.

| Phase | Status | Evidence |
|---|---|---|
| 1. Real instrument proof | Done, provisional (clean machine check left) | [phase-1.md](evidence/phase-1.md) |
| 2. Multitrack foundation | Done | [phase-2.md](evidence/phase-2.md) |
| 3. Composition and sounds | Closed by the owner on 2026-12-23, without listening scores | [phase-3.md](evidence/phase-3.md) |
| 4. Production quality | 4.1, 4.2, 4.4, 4.6, 4.7 and 4.8 built; live session, sidechain and listening left | [phase-4.md](evidence/phase-4.md) |
| 5. Plain language and release | 5.2 and 5.3 work from known words, without an AI service; the rest is not started | [phase-5.md](evidence/phase-5.md) |
| FX route: games first, then film | F1 to F8 built and opened in Godot, waiting for a listener | [fx-plan.md](fx-plan.md) |
| Own synth, S1 to S5 | S1 built, its listening gate is open | [synth-plan.md](synth-plan.md) |
| Classical eras | Planned, after the Phase 3 gate | |
| One-button setup | Planned, after all phases | |

# Composing

Describe a song in plain words and get a finished project: notes, sounds, mix and arrangement.
No AI model is involved. The full settings are saved in the project, and the same settings with the
same installed sounds always give the same notes, instruments and mix. Many Surge XT presets play
slightly differently each time by design, so two exports of a song that uses one are not identical.

```powershell
daw presets scan "C:\ProgramData\Surge XT\patches_factory"
daw compose slow-harbor "slow, melancholic trip-hop in D minor, 3 minutes" --seed 21
daw bounce slow-harbor --stems --midi
```

The first command plays and measures your installed sounds. It is needed once, and again when you
add more. u-he presets are in the `Presets` folder of each synth. Approve the synths first
(`daw plugins approve`). For the full sound, also approve Airwindows Consolidated and Surge XT
Effects. Without them the song is still made, with a warning.

## What the words can say

| | Examples |
|---|---|
| Style | trip-hop, synthwave, ambient |
| Mood | melancholic, nostalgic, hopeful, serene, unsettling, tense, dark, warm, dreamy, energetic |
| Time | `3 minutes`, `92 bpm`, slow, fast, `7/8` |
| Key | `D minor`, `F# dorian` |
| Shape | verse and chorus, slow build, aaba, through-composed, game loop, `key change` |
| Chords | two-chord vamp, held bass note, 12-bar blues, descending bass, eight-chord progression |
| Drum feel | boom-bap, half-time, one-drop, funk, two-step, backbeat, four on the floor (4/4 only) |
| Instruments | `with real instruments`, acoustic, orchestral, electronic |
| Keys | piano, `earthy piano`, electric piano, rhodes (wurly gives the Rhodes too) |
| Bass | `sub bass`, `deep bass`, 808 |
| Leave out | `no drums`, `without bass`, `not aggressive` |

Words that were not used are listed in the result. Names of artists are never imitated.
`--spec FILE` takes a CompositionSpec as JSON for full control, including your own chord
progression, motif, sections and seeds. `--plan` shows the plan and saves nothing.

## Change one thing

```powershell
daw vary slow-harbor drums
daw vary slow-harbor melody --seed 5
```

Only that layer is written again. The other parts, the sounds, the mix and locked tracks stay as
they are. `daw undo` brings the old one back.

## Sounds

```powershell
daw presets search --role lead --mood melancholic,warm --avoid aggressive
```

Each sound is ranked by mood, fit for the role, style, contrast with the sounds already chosen,
velocity response and level. Its tags come from its maker and from measurements. If nothing fits,
the command says so and never substitutes something else. New songs leave out the sounds of your
last three, so songs do not all share one palette.

## Recorded instruments

Synths alone give every song a synthetic flavor. Recordings of real instruments fix that: strings,
brass, winds, harps, pianos, electric pianos, mallets, hand percussion and drums, 81 instruments in all.

```powershell
daw recorded plan
daw recorded install
daw track add my-song harp --recorded "Folk harp"
```

`plan` shows the source, license and size, and downloads nothing. `install` fetches 3 GB from
GitHub, checks each file against the reviewed fingerprint, and measures how each instrument
sounds. If it is interrupted, run it again and it continues. Most recordings are from the
[VSCO 2 Community Edition](https://github.com/sgossner/VSCO-2-CE) and the
[Versilian Community Sample Library](https://github.com/sgossner/VCSL) by Versilian Studios. Both
are CC0, so you may use them in anything, without credit. The living room piano is from
[FreePats](https://github.com/freepats/upright-piano-KW) (CC0), and the Rhodes from
[Jeff Learman](https://github.com/sfzinstruments/jlearman.jRhodes3d) (no conditions when used in
music). So no song needs a credit. [sfizz](https://sfz.tools/sfizz/) plays
them. Install and approve it like any other plugin.

Every composed song then mixes recordings with synths, with at least three recorded layers besides
the drums. Each template has its own balance, and the seed decides which layers are real. Say `with real instruments` for as many as possible, or `electronic`
for none. An instrument is only chosen if it can play all the notes of its part.

**Pianos.** An earthy upright often plays the keys. It is played an octave lower than other keys, with a
warm channel strip that keeps the body and does not add brightness. The Rhodes can add soft, warm chords
inside the pads, under the piano. It plays the keys only if you ask for it. A piano you name is mixed a
little louder.

A project stores the name and fingerprint of each recorded instrument, not the recordings. On
another computer, install them there first.

## Song shapes

The seed and the mood choose a shape and a chord style, or you name them in words, with `--shape` and
`--chords`, or in a spec file (`shape`, `chords`, `key_change`).

| Shape | Ask for | What happens |
|---|---|---|
| `journey` | | The style's own order of sections |
| `verse-chorus` | verse and chorus | The chorus keeps its melody and grows each time |
| `aaba` | aaba | One theme three times, with a different middle |
| `build` | slow build, trailer | Parts are added until one peak |
| `through` | through-composed | Every scene has its own idea and chords |
| `seamless` | game loop, seamless loop | No start or end. Chosen only when you ask |

`key change` raises the last big section by a half or whole step.

A `seamless` song is exported so that its end leads into its start. Reverb and ringing notes carry over, and
nothing clicks. In Godot, turn looping on when you import the file. Any project of your own can do this with
`daw set PROJECT --loop`.

## Harmony

| Chords | Ask for | What happens |
|---|---|---|
| `loop` | four-chord loop | Two related loops of four chords |
| `vamp` | two-chord vamp | Two chords, with one new one in the other part |
| `pedal` | held bass note | The bass stays on the key note while the chords move |
| `drone` | one chord | One chord, with one shadow of it in the other part |
| `long` | eight-chord progression | Eight chords that do not repeat halfway |
| `blues` | 12-bar blues | Twelve-bar form. Not in phrygian or lydian |
| `descent` | descending bass | The bass walks down under the chords |

Every song must pass these checks before it is saved:

- Each chord has one form in the whole song, so G9 and Gm9 never meet.
- All sections change chords at the same pace.
- The number of different chords is limited: two for a drone, five for a loop, six for a long progression,
  seven for a through-composed song.
- At most one chord comes from outside the key. The blues in a major key may bend three.
- Parts share most of their chords with the main part. A through-composed song may travel further.
- The song starts and ends on the key note, and a seamless loop never stops there.
- A held bass note never moves, a descending bass always steps down, and the blues keeps its 12 bars.

Chords that you give with `progression` are played as written, without these checks. A chord such as
`C/E` puts another note in the bass.

## Sub bass

A steep high cut turns a synth bass into a low sub. The composer decides when:

| Bass | When |
|---|---|
| Only a sub | You ask for it, or long bass notes sit under a piano that already fills the range above |
| One sub layer, the others cut below 90 Hz | The bass has two or three layers. Quiet sections play only the sub, and a driving synthwave riff keeps its tone first |
| No cut | A single layer that must also be heard on small speakers, or a song with only real instruments |

The cut follows the notes, between 80 and 130 Hz. In a spec file, `"sounds": {"bass": "sub"}` or `"open"`
decides it yourself.

## Reverb

All parts share one reverb, and it stays out of the way of the dry sound. Its wet signal has the lows
cut below 280 Hz. A predelay of a 1/64 note, 20 to 60 ms, lets each attack be heard first.

## Originality

Every melody is compared, in any key and at any speed, with a short list of public domain tunes
and with your own earlier songs. If it resembles one of the tunes, a new melody is written.
A likeness to your own songs is only reported. Other music is not compared, so this is
not a legal clearance. `daw originality PROJECT` runs the check again.

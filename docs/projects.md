# Projects

A project is a folder. `project.json` holds the current song and `history/` holds every
earlier version. Commands save a new version each time, so any change can be undone.

```powershell
daw init midnight --bpm 64 --bars 48 --key "D minor"
daw track add midnight pad --plugin "Surge XT" --patch "Warm Pad.fxp"
daw clip midnight pad chords.mid --bar 1 --origin user-authored
daw bus add midnight space
daw effect midnight space --plugin "Surge XT Effects" --param 887087884=0.3666667 --param 720135347=1
daw send midnight pad space --level -10
daw preview midnight --bars 1:4
daw bounce midnight --stems --midi
```

| To | Use |
|---|---|
| See what is in it | `inspect`, `history`, `provenance` |
| Edit notes | `note transpose`, `quantize`, `set`, `add`, `delete` |
| Mix | `track set`, `bus set`, `send`, `effect`, `automate` |
| Arrange sections and loops | `arrange --spec FILE`, `loop define` |
| Protect or go back | `lock`, `unlock`, `undo`, `redo`, `recover`, `backup` |
| Change a song with plain words | `revise midnight "softer drums, brighter melody"` |
| Fix clipping or a covered melody | `repair`, or `repair --dry-run` to look first |
| Export faster while you work | `freeze`, `unfreeze` |
| Hear it | `play`, or `play --bars 9:16` |
| Edit the song as text | Copy `project.json`, edit the copy, then `apply` |

An export of a song that has not changed is found and used again. Add `--fresh` to render it anyway.
`freeze` records an instrument and plays the recording until its notes or its sound change. Faders and effects still work.

## Hearing a song

```powershell
daw play midnight
daw play midnight --bars 9:16
daw play loop.wav --times 8
daw play midnight --check
```

Press Ctrl+C to stop; the sound fades out quickly. `play` uses the last export if nothing changed since. Otherwise it plays the instruments themselves,
and `--live` always does. A later bar takes a moment to begin, because the song is made from its start. `--volume -12` turns it down.
`--check` plays in silence and reports whether the computer keeps up.

## Changes in plain words

```powershell
daw compose midnight "slow, melancholic trip-hop, 3 minutes" --export
daw revise midnight "a little softer drums, less reverb on the keys" --compare
daw undo midnight
```

`compose --export` writes the song, checks the mix and saves the finished audio. `revise` knows:

| Wish | Words |
|---|---|
| Level | louder, softer, too loud, more, less |
| Tone | brighter, darker, deeper, thinner, less muddy |
| Space | wider, narrower, more or less reverb, more or less echo |
| Parts | remove the snare, a new melody, different drums |
| Speed of the whole song | faster, slower |

Name a part (drums, kick, bass, melody, keys, pads) or an instrument in the song (piano, trombone). "A little" and "much" change the size.
Nothing else is touched. Words it does not know are listed and never guessed at. `--compare` saves the same bars before and after.

## Finished files

These work on any WAV or FLAC file. None of them changes the file.

```powershell
daw measure song.wav
daw cut drums.wav loop.wav --bars 4
daw reused song.wav --in my-samples
```

`measure` shows loudness, peaks, tone, width and tempo. Use it on a track you like to get broad targets: it keeps nothing of the music.
`cut` makes an exact loop that repeats without a gap. It finds the tempo when the pulse is clear; otherwise give `--bpm`.
`reused` looks for known recordings inside a finished file, even under other sounds. It cannot find copies at another speed or pitch.

### What is in the audio

```powershell
daw analyze midnight --picture
daw analyze midnight --source all --section "Chorus 1"
daw analyze midnight --render NEW --against OLD
daw revise midnight "louder bass" --check
```

`analyze` measures a finished export: level, loudness, seven bands, brightness, and what is lost in mono, for the whole song and for each section. It only reads.
The report lies in the project's `analysis` folder and names the fingerprint of every file it measured, so a changed file is refused. Where a signal is too quiet
or too short to say something, the report says that and gives no number. `--source all` needs an export with `--stems`.
`--picture` adds a page that shows loudness and frequencies over time, with the same scale for every song.

`--against` says what changed since an earlier export: levels as they are, and tone at equal loudness. New faults, such as samples over full scale, stand in a list
of their own, so nothing that got better hides them.

`revise --check` exports the song before and after, and measures whether the change is really there. If it is not, it goes further, at most twice, and only in the
parts that you named. AI apps get the same check with every `change_song`. Numbers say what is in the audio. Whether it sounds good is for you to hear.

Loudness and true peak follow ITU-R BS.1770, but were never compared with a certified meter.

### Smaller copies

```powershell
daw bounce midnight --optimize --max-size 4MB
daw fx export my-game --for godot --optimize
```

`--optimize` also writes much smaller OGG copies into a folder called `small`, next to the WAV files, which stay as they are. Each copy is decoded and
compared with its WAV: length, level, tone and, for a loop, the seam. One that differs too much is not kept. If the size you ask for cannot be reached without
losing more quality, the command says so. For Godot, loops keep looping and families keep varying.

Pressor 3.13.5 makes the copies. It comes with CLI DAW, unchanged, and is checked against its own list of checksums each time it runs. It needs one other
program, [FFmpeg](https://ffmpeg.org). The installer offers it, and so does `daw small-files`: 109 MB from its maker, checked against a fingerprint. An FFmpeg that is
already on your computer works too. Everything else works without it.

## Sounds

`--patch` starts from a sound file: `.fxp` for Surge XT or OB-Xf, or `.h2p` for the free u-he synths
Podolski, TripleCheese, BazilleCM, ZebraCM, TyrellN6 and Zebralette3. Each preset works only
in the synth it was made for. Install and approve the synths yourself first.

```powershell
daw track add midnight lead --plugin TyrellN6 --patch "PWM Lead.h2p" --origin approved-library
```

[undertow.py](../examples/undertow.py) builds a whole song from these six synths.

## A channel strip

If you have approved Airwindows Consolidated, choose its effects by name. This is a smooth
compressor, a tube preamp and a broad EQ, in the order a classic vocal strip uses:

```powershell
daw effect midnight pad --airwindows VariMu:intensity=0.1
daw effect midnight pad --airwindows Tube2:input=1,tube=1
daw effect midnight pad --airwindows Baxandall2:treble=0.58
daw track set midnight pad --trim 8 --gain -20
```

Or add the standard drive, EQ and width for a role in one step. The best results come from
two or three layered tracks that share one bus:

```powershell
daw bus add midnight pads
daw track set midnight pad --output pads
daw channel midnight pads --role pad
```

Roles are `pad`, `lead`, `keys`, `bass`, `texture`, `kick`, `snare`, `hats`, and for recorded
instruments `played` and `played-lead`. They are
starting points: adjust them to suit each song.

### Pumping and movement

```powershell
daw pump midnight bass
daw lfo midnight pads --shape sine --every 2 --depth 2
daw lfo midnight strings --shape triangle --control pan --every 8
```

`pump` is gentle and follows the song. Below 100 BPM the part starts each bar 5 dB lower and
rises in a straight line. At 100 BPM and above it dips 4 dB on every beat. `--style`, `--depth`
and `--follow kick` override that, and `--off` removes it.

`lfo` moves volume or panning in a repeating shape, locked to the bars. Pick the shape by feel:

| Shape | What it does | Where to use it |
|---|---|---|
| `ramp` | Rises in a line, then resets | Slow pumping, basses, builds |
| `saw` | Starts high, then falls | Plucky pulses, echoes |
| `sine` | Smooth and natural | Breathing pads, gentle swells |
| `triangle` | Even back and forth | Slow panning, evolving textures |
| `square` | On and off | Gates, stutters |
| `random` | Smooth wandering | Ambiences and textures that should never repeat exactly |

`--curve-up` and `--curve-down` bend the lines of `ramp`, `saw` and `triangle`: 0 is straight,
1 moves late and -1 moves early. `--mix` blends the movement with the steady sound, for `pump`
too. Together these cover what a plugin such as SimpleSide does.

Slow cycles feel like drift, and fast ones become texture. The idea of matching shapes to uses
comes from [Pheek's guide to LFO shapes](https://audioservices.studio/sound-design/lfo-shapes-a-guide-to-modulating-sound-with-different-waveforms).

### More about effect settings

Settings run from 0 to 1. The preamps stay clean until they are driven, so raise `--trim`,
then lower `--gain` to bring the level back. Compare at equal loudness, because louder
always seems better.

## Rules worth knowing

- Audio flows from tracks to buses to `master`. `mix.wav` is what reaches the master bus
  before its effects and fader. Each stem is one track or bus feeding the master, taken
  from the same render, so stems add up to `mix.wav`.
- Panning turns the far side down. It never boosts the near side.
- Gain automation is added to the fader. Pan automation replaces the pan setting.
- Muting a track also silences its sends.
- A song ends exactly on its last bar. `daw set midnight --tail 4` adds four seconds.
- Exports go to a new folder in `renders/` and never replace earlier ones.
- Imported material needs an `--origin`. Material you may only listen to cannot be used.

The full format is in [project.schema.json](../src/cli_daw/schemas/project.schema.json).
Try the [example piece](../examples/midnight.py).

# Evidence: sound effects

Measured on the reference PC on 2026-12-24. **No listener has judged any of these sounds.** Every gate that asks for one is open.

| Milestone | What was measured | Open |
|---|---|---|
| F1 to F3 | Exact length, instant start, silent end, exact samples, refusal of licenses with conditions: automated tests | Nothing |
| F2 | 56 real gun recordings: each separate shot is one sample, an echo stays with its shot, and automatic fire is cut into single shots. A few very late echoes needed a wider rule | Nothing |
| F4 | 100 gunshots and 50 footsteps made with one command each. The two most alike differ by 3.5 and 3.6 dB. Loudest moments match within 0.3 dB in tests | A listener accepts 9 of 10 |
| F5 | One command makes finished files, with no source chosen by the user | A listener names the sound without being told, for 8 of 10 |
| F6 | Ten looping kinds: the step in level at the seam is no larger than what is usual inside the loop. The loop is marked in the file | Ten repeats by ear |
| F7 | The same settings and seed give the same samples | The naming test of F5 |
| F8 | Opened in Godot 4.8, see below | Hearing them in a game |

## How different is different enough

Two sounds are compared in 16 bands over eight stretches of time, after matching their level. Real recordings set the scale:

| Pair | Typical difference |
|---|---|
| Two shots of one gun at one microphone | 2.2 dB |
| Shots from different recordings | 10 dB |
| Two footsteps of one walk | 9.7 dB |

A family may not hold a pair closer than 3.5 dB. That is wider than repeats of one gun, but it is our own choice and not a listening result.

## Tone, compared with real recordings

Energy between 2 and 6 kHz relative to the whole, median: real gunshots recorded close by have -11 dB. The first version of our gunshots had -21 dB, and
most of their energy was below 120 Hz, so they were dull and boomy. They now have -14 dB. Footsteps have -12 dB, and real ones -14 dB. Each kind now has a
limit for both ends of the spectrum, which corrects a sound that comes out dull or boomy, unless the words asked for that.

## Changes after the first listening notes

The project owner found the footsteps a little heavy in the lows and wanted more highs in the gunshots. Median of eight sounds, energy relative to the whole:

| Gunshots | Before | After |
|---|---|---|
| Below 120 Hz | -8.4 dB | -6.6 dB |
| 2 to 6 kHz | -13.5 dB | -9.7 dB |
| Above 6 kHz | -27.0 dB | -14.2 dB |
| Loudest 0.4 seconds | -20.2 LUFS | -16.3 LUFS |

The highs are recordings pushed into saturation, as a real shot overloads the ear. The result still stays below -1 dBTP, and all sounds of a family are
equally loud. Lows of footsteps on gravel went down by 7 dB.

Recordings with two microphones lost highs when a sound was made mono, because the microphones cancel each other. One of them is used now.

## Smaller files with Pressor

[Pressor](https://github.com/siliconight/pressor) 3.13.5 was tried on 15 effects and one song, to OGG Vorbis. It is not connected to `daw` yet.

| Measured | Result |
|---|---|
| Size | 29.8 MB became 1.8 MB, 94% smaller, with no failures |
| Length | Loops and the song exact. Footsteps and one pickup sound lost 128 samples (2.7 ms) of their silent end |
| Average level | Within 0.1 dB; rain 0.7 dB lower |
| Tone in five bands | Within 0.7 dB |
| Peaks | Up to 0.4 dB higher in the song |

Not checked: how it sounds, and its loops inside Godot. OGG files do not carry the loop points of our WAV files.

## Known limits

- The gun recordings reach full scale, so some of their peaks may have been flattened before we got them.
- Footsteps on wood, metal and stone are made without recordings. So are all sounds when the library is empty; the command says so.
- Impact, boom and thunder have less upper range than gunshots do. Whether they are too dark is a question for ears.

## In Godot

Two exported folders were copied into an empty Godot 4.8 project on 2026-12-24 and imported without edits, errors or warnings.

| Checked by a script inside Godot | Result |
|---|---|
| 15 sounds: length, sample rate, mono or stereo | As exported |
| Rain, fire and engine | Imported as loops. Rain was still playing 2.5 seconds after its end |
| Two families, of 5 and 6 sounds | Every sound found, and set to play at random without repeating the last one |

- Godot leaves out the last sample of a loop, because the WAV standard counts the end differently. That is 0.02 ms, and the file follows the standard.
- Godot compresses imported WAV files by default. The guide in the folder says how to keep the exact sound.
- Godot ran without sound, so nobody has heard the effects in a game yet.

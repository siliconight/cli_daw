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
| F8 | The files, names and references are checked by a test | Opening the folder in Godot 4 |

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

## Known limits

- The gun recordings reach full scale, so some of their peaks may have been flattened before we got them.
- Footsteps on wood, metal and stone are made without recordings. So are all sounds when the library is empty; the command says so.
- Impact, boom and thunder have less upper range than gunshots do. Whether they are too dark is a question for ears.

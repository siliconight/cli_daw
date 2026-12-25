# Sound rules

What we have learned about sound that feels alive, in our own words, and what checks it. A rule that can be measured has a test.
A rule that cannot be measured waits for a person's ears, and says so. Passing every test makes a sound free of known faults. It does
not make it beautiful.

## The goal for our own synth

A note is not a table that is read out. It wakes a current that is already there, and the player shapes that current. Changes have a
cause: one firmer touch is quicker, brighter, denser and louder at the same time. A sound keeps moving and stays the same instrument.

## Rules with a check

| Rule | What gives a machine away | Checked by |
|---|---|---|
| Two equal notes are never copies | The same attack, stamped again and again | `alike` in `living.py`: at most 0.97, and 0.99 for a bass, whose low end has to be steady |
| A held note keeps developing | A block of sound, like an organ | `moves`: its bands change by at least 0.45 dB on average |
| Playing harder changes the tone | Harder is only louder | `force`: the center of the sound rises by at least 0.12 octaves |
| A sound has two sides that belong together | A dot between the speakers, or two strangers | `sides`: likeness of left and right between -0.2 and 0.985 |
| Low sound stays in the middle | A wide bass that vanishes in mono | `synth_tests`: the lowest tone of a wide note is at least 9 dB stronger in the middle |
| A sound that rings ends | A tail that never stops | `synth_tests`: silence after the last note |
| A drum gives a hit, not a note of the scale | A kick that plays a tune | `sings` in `sounds.py` |
| Effects do not add stray tones | A metallic edge that wanders with the pitch | `synth_tests`: at least 75 dB below the note |

The limits are ours. They were set by measuring our own presets on 2026-12-24, when almost every one of them played exact copies.
They are not standards, and they may move when listeners disagree with them.

## How the synth does it

| Setting of a recipe | What it does | Where it stops being good |
|---|---|---|
| `drift` | Each source wanders in pitch by itself, slowly | More than about 8 cents sounds out of tune, and less than that in a bass |
| `loose` | One hidden touch per note moves attack, brightness, drive and length together | It must stay the same instrument |
| `settle` | The wave starts hard and relaxes | A lead that settles too far answers less to force |
| `growl` | The tone filter gives way when it is pushed | Too much takes away the brightness that force should add |
| `wide`, `wideCents` | Two copies, one per side, go through the same stages as the middle | A hollow middle |
| `room`, `roomSize` | First reflections and a short dark tail | A room cannot repair a weak attack |

## Rules for ears

- Say in one sentence what the sound should do before changing it.
- Mend the source first, then the shape of the note, then the answer to force, then movement, layers, dirt and space.
- Every layer has a job: weight, body, edge, movement or air. Mute it. If nothing is missed, it goes.
- Random is not human. Vary inside the instrument, and let changes that share a cause move together.
- More voices, more detuning and longer reverb do not repair a sound that stands still.
- Compare at the same loudness, alone and in the music, also in mono.
- Not every sound has to be wide, dirty and moving. Contrast is what makes those words mean something.

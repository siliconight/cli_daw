# Sound rules

What we know about sound that feels alive, in our own words, and what checks it. It is technique that is free to all, and nothing here was trained on anyone's work ([principles](principles.md)). A rule that can be measured has a test.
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

## Rules for playing

How hard a note is struck says more than any other part of a performance. In our songs it is never only volume.

| Rule | What gives a machine away | Checked by |
|---|---|---|
| Force follows the phrase: it grows toward a goal and lets go | One value for all notes, or random ones | `stiffness` in `players.py` |
| Whoever accompanies the melody grows and falls with it | A bass with a wave of its own | `test_expression.py`: bass and chords go with the melody, bar by bar |
| A chord leans on its top note, and the middle steps back | A block struck by one finger | `test_expression.py` |
| Parts that strike together land together, but not exactly | Everyone late in a different way, or everyone on the grid | `test_expression.py`: 95 of 100 shared strokes within 25 ms |
| A hand goes on shaping a held note | A pad that is struck and then left alone | `test_expression.py`: expression moves within every long note |
| A stream of expression has no steps | Zipper noise, or a tone that leaps as a section begins | `test_expression.py`: small steps, and the same value at both ends of a section |
| The voices of a held chord take turns: one opens while another steps back, and a voice that has just moved speaks first | One fader for the whole chord | `test_expression.py`: every voice has its own moment, and the top one never steps far back. Only on our synth, whose notes can be shaped one by one |
| Expression goes only to instruments that are known to answer | Notes that vanish on an instrument that reads it as volume | `expression` in a track's `playing` |
| A light touch is softer and darker, and still clearly there | A quiet note without any tone | `velocity` in `sounds.py`, and `force` in `living.py` |

### The note that carries the message

A great aria, or a piece that seems to reach for something past itself, puts everything it has into a few long notes. Such a note
quivers and nearly breaks, and then it carries through, because there is something it has to say.

- It begins plain and a little fragile. The quiver comes later, and it is never quite even.
- It grows while it trembles, and is handed on at its strongest. A big note that blooms early and fades has said nothing.
- There is a breath before it: it arrives a few hundredths of a second late.
- A song has one greatest moment. Other long goals stay below it, and ordinary long notes quiver only a little.
- `test_expression.py` checks the growth, the late quiver and that there is a single greatest note. Whether it moves anyone is for
  people to say.

### Play what is not there

An old saying among players: don't play what's there, play what's not there. A tune that was heard once goes on in the
listener's head. Filling every bar with it leaves nobody any room.

| Rule | What gives a machine away | Checked by |
|---|---|---|
| The whole song is written first, and then the tune is taken out where nothing would miss it | A lead that never stops | `test_restraint.py`: it is heard in less than half of the bars |
| What says something again goes first. The first telling, the peak's opening and its last word stay | A song that loses its story | `test_restraint.py`, with `problems` in `tune.py` |
| After that nobody fills the silence, but somebody always holds it | A second voice in every gap, or a hole | `test_restraint.py` |
| A piano with both hands is a whole song already. A tune on top of it speaks less, and stands inside the music | Decoration on top of something that was good | `guest` in `players.py`, `GUEST_MARGIN` in `assemble.py` |
| A bare synth never stands dry over players in a room | A lead in front of the music, as if it came from somewhere else | `test_assemble.py`: it gets its full echo and a longer space, and the piano a little of the same |

### Smaller things

- A singer who is sure presses a little ahead of the beat, and one who doubts stays a little behind it.
- In our own synth a firm touch speaks sooner and a soft one blooms, as well as being louder and brighter.
- The fingers of a chord arrive a few milliseconds apart, lowest first, and wider apart in quiet, open places.
- Timing is drawn toward the grid and never set on it. Only machines are exact, and then on purpose.
- A roll or a fill rises into the stroke that it leads to.
- Instruments do not agree on what force means. Roger Dannenberg measured seven synthesizers in 2006 ("The Interpretation of MIDI
  Velocity"): level mostly followed the square of velocity, but the distance from softest to hardest ran from 11 to 89 dB. So we measure
  each sound's own answer to force and never assume it.

## Rules for ears

- Say in one sentence what the sound should do before changing it.
- Mend the source first, then the shape of the note, then the answer to force, then movement, layers, dirt and space.
- Every layer has a job: weight, body, edge, movement or air. Mute it. If nothing is missed, it goes.
- Random is not human. Vary inside the instrument, and let changes that share a cause move together.
- More voices, more detuning and longer reverb do not repair a sound that stands still.
- Compare at the same loudness, alone and in the music, also in mono.
- Not every sound has to be wide, dirty and moving. Contrast is what makes those words mean something.

## A guitarist, not a guitar patch

`guitar.py` writes what a person with six strings and four fingers would play. `test_guitar.py` holds each rule.

| Rule | What it prevents |
|---|---|
| Every chord is a shape that a hand can hold: at most four fingers, within four frets | Piano chords with a guitar sound |
| A capo goes where the most open strings ring in the whole song | Stiff shapes in keys that no folk player would choose |
| A strum crosses the strings one after another: low to high going down, high to low coming up, and fewer strings on the way up | Block chords |
| A string sounds until it is plucked again, or until the finger on it moves | Six strings that hold ten notes |
| Open strings ring on into the next chord if they belong to it | Holes between chords |
| The right hand keeps one pattern and changes it where a phrase ends | A loop, or a new idea in every bar |
| The thumb moves between two bass strings while the fingers answer | Arpeggios up and down like a synth |
| Muted strokes are recordings of a hand on the strings, and they stop what was ringing | Rhythm without air |
| Songs stand on plain major and minor chords | Jazz ninths by the campfire |
| A dance, a campfire and open country each have a player, a pulse and company of their own | One acoustic style for every scene |

## Older than guitars

| Rule | What it prevents |
|---|---|
| A lyre has ten open strings, tuned to the song before it begins. It never plays a note between them | A harp that can do everything |
| The free hand lies on the strings that do not belong to the chord, and a stroke lets the others ring | Block chords |
| The drone holds one note through the whole piece, whatever the chords do | Pads that follow every change |
| The bass repeats the root like a heartbeat, and moves only where a phrase ends | A bass line from another style |
| An instrument that cannot hold its pitch within a note stays out, even when its sound is lovely | A song that sounds like a mistake |
| Every recorded instrument is measured against its keys. One that is more than 22 cents flat or sharp as a whole, or sounds octaves away, gets a corrected map or stays out | A zither that was a quarter of a semitone flat, and a listener who heard it at once |

## The mix is a forest floor

The target for every mix: a wall of sound, but a humble one. A forest floor is earth, roots, leaves, insects, decay and new life, and it
reads as one thing. Only up close, with headphones, do you find what it is made of. Nothing pokes out on its own, because
everything is connected.

| Rule | What it prevents | Where |
|---|---|---|
| In every section, a part that stands more than 2 dB above all others together is eased back, by 4 dB at most | A lead that sits on top of the music instead of in it | `_weave` in `assemble.py` |
| The one who carries the song, such as a pianist or guitarist, may stand 3 dB higher | A band without a middle | `_weave` |
| A melody is never eased below 2.5 dB under everything else in its range | Weaving so well that the tune is gone | `_weave` |
| Two players are left alone. They may take turns | A duet with the life pressed out of it | `meter.apart` |
| A finished song is measured again, and a part 6 dB above the others is reported with its time | A fault that only a listener finds | `daw listen` |

The numbers come from measuring about 30 of our own mixes, where most parts sit 1 to 5 dB below the sum of the others. Whether a mix truly
reads as one living thing is still a question for ears.

## Strings from a distance

The beginning of every sampled note is what gives recorded strings away. Far back in a hall, nobody hears a bow touch a string. So held
strings, bowed or trembling, reach the mix as 75 % room and 25 % player (`distant` in `production.py`). Measured on a cello section, each new
chord then rises half as steeply. Plucked and short strings, and a solo violin with the tune, stay close.

No song gives its tune to a steel-string guitar unless somebody asks for one by name: it got better, but never good. By the campfire an upright
piano has it, and in open country the nylon guitar. A steel guitar that is asked for is played a quarter softer, through an old amplifier with a spring reverb (`spring`), and sits
5 dB further back than a tune usually does. More room around it did not help: the sharp edge was in the stroke. The guitar that strums the chords stays close.

## Cyberpunk: the rhythm moves, the harmony is trapped

From a listener's guide to driving, ominous electronic music. `machine.py` writes it, and `tests/test_machine.py` holds it to these rules.

| Rule | How |
| --- | --- |
| Pressure without cymbals | One kick, no snare, no hats. The motor is a low root note in eighths, accented 3 + 3 + 2 |
| One chord that never leaves | A drone holds the root and the fifth from the first bar to the last. Phrygian, unless another key is asked for |
| Few pitches | The figure has three or four attacks in two bars, on the root and one color. Tension stays above the bass |
| Two oscillators in the figure | Detuned saws, a saw with its octave below, or a quiet second pitch a semitone up. That last one only stands on the key note. The pulse in the middle is a square with a thin edge |
| The figure rings | Soft attacks and long tails, like keys: each note is held for up to a quarter. A hard, short pluck was too much |
| Notes slide where the figure leaves the root | One voice, two sources a few cents apart, 70 ms of glide. The note before the step is held a moment into it. All other notes start cleanly |
| A little folding | `fold` in our synth bends the wave back where it is strongest. It opens with the touch and closes as the note fades |
| Or the figure rubs | Friction Saws holds its notes into each other: two saws a quarter of a semitone apart, slow to start, dark |
| The bass is heard, not only felt | The layer that leads has its body an octave up, at 100 to 500 Hz, and folds a little. The sub is the second layer. Half of the songs have a softer bass that swells in, open and wide from 120 Hz up, with its depth in the center |
| The echo completes the rhythm | A dotted eighth, dark, on the figure only. Every figure ends in a rest that belongs to it |
| The floor leans with the kick | 4.5 dB on the bass, 2 dB on the drone. It goes on where the kick is gone |
| One change at a time | The filters open and close, the kick leaves, the figure rests, the echo reaches further before a change. Only the peak lifts the figure an octave |

## A rock bassist

A rock song needs a bass that people would miss when it stops. `bassist.py` writes it, and `tests/test_bassist.py` holds it to these rules.

| Rule | How |
| --- | --- |
| The rhythm comes first | One figure of two bars for the whole song. It lands with at least half of the kicks, begins every phrase, and holds through some of the others |
| Silence is part of the figure | Rests are written, and the hole before a strong note stays open |
| Every note has a reason | The root where a chord begins. One other note that the song keeps returning to: the fifth, the octave or the seventh. Now and then the third, because the guitar may leave it open |
| New chords are approached | The last eighth is one fret beside the next root, or the next note of the scale. A note outside the scale always resolves |
| The end of a phrase says something else | Bar 4 changes, and then the figure returns |
| The jobs change | Long roots in quiet sections, the figure in verses, eighths in choruses, one repeated note under changing chords in a bridge. A verse that holds back makes a chorus big |
| It answers once | Where the tune rests for a bar, the bass has a line of its own, higher up |
| Damped strings are strokes of their own | Our maps play a damped note up to a force of 40. A real note is never that soft |
| A growling bass stays low | Roundwound strings speak best on the lowest six frets of the E string. On average three quarters of its notes are there, and the bassist asks for a key in which the chords allow it. Higher notes are rare |
| Palm mutes against open chords | A muted stroke is dark and short, but the string fades by itself. Cut off, it sounds like a machine. It is low, chunky and earthy: its body at 115 Hz is lifted before the amplifier. An open one rings. Two bars of a riff have both, and a gap where nobody plays |
| The amplifier answers the hand | Its gain stays moderate, so that soft strokes are cleaner than hard ones. More gain makes every stroke alike |
| The bass drum backs a riff, it does not copy it | At most three strokes in a bar. Doubling every guitar note crowds the low end and leaves nothing to lean on |
| Choruses open their cymbals | Loose hats, the ride or the crash carry the big sections, and a crash marks what is new. A hand on a cymbal is not on the hats (`kit.py`, held by `tests/test_kit.py`) |
| A floor tom can keep the time | Then no cymbal is struck anywhere, fills and endings included. Strong and light strokes tell the beat, the bass drum takes at most two steps in a bar, and a chorus grows by force and a snare |
| A drum sounds by itself | Toms and cymbals ring out as they were recorded, near and from above together. No gates, which cut tails off in a way that no drum does |
| Two guitars are two performances | Another guitar, other timing, another microphone. A copied track is not wide, it is only louder |
| A growling bass does not rattle | Hard plucks and staccato notes on roundwound strings buzz on the frets. The map uses only the two softest plucks, also for fast notes, with a filter at 650 Hz, and its mix strip leaves the top alone |

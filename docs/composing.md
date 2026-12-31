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

## A soundtrack from one sentence

```powershell
daw soundtrack my-game "a great battle soundtrack for my game about spaceships, with noir spy themes while talking to pilots"
```

This makes one project for each scene it finds, here `battle` and `spy`. All pieces share one idea and one home note, so
they belong to the same world, while tempo, players and chords fit each scene. When people talk in a scene, its music stays
under the voices. Without a scene, the place decides, and without a place, the mood words. Horror and spy color what happens: "a horror chase" is
one frightening chase. Orchestral, medieval and fantasy pieces are played by recorded instruments. There is no expressive solo
string or brass sound yet. Another sentence gives another theme, and `--seed` gives another version of the same one. Say "looping" for pieces that repeat without a gap. Words that were not understood are listed.

When a sentence piles up ideas, the scene that dominates leads, and the rest only colors it. One sentence gives three pieces
at most. When two scenes in one breath weigh the same and pull apart, such as "a funeral battle", you get both as a choice.

## Scenes and places

All of these words are in [`vocabulary.py`](../src/cli_daw/vocabulary.py), more than 2,000 with their plurals and other forms, as plain rules written by hand. `daw words` lists the names.

| | |
|---|---|
| **What happens** | battle, chase, countdown, storm, victory, hero, reward, march, sport, flight, party, villain, heist, lounge, spy, stealth, horror, exploring, love, ending, loss, rite, tavern, frontier, road, rest, daily life, puzzle, focus, report, sleep, dream, menu |
| **Where or when** | space, city, neon, machines, clockwork, past, stronghold, empire, court, East Asia, dunes, jungle, island, Latin, circus, toy box, cartoon, yuletide, church, pirates, café, Eastern Europe, highlands, fairyland, nature, depths, hell, lava, wasteland, snow, sea |

A place does more than set a mood. **Many places bring players of their own**, so that a circus sounds like one:

| Place | Who plays |
|---|---|
| Circus | Transistor organ, bass and chord in three, with a xylophone |
| Church | Renaissance organ and choir, tubular bells, harp |
| Court | Harpsichord, with plucked violins or a harp |
| Jungle | Marimba and kalimba, conga or slit drum |
| Dunes | Harp and zither, darbuka and frame drum, in the phrygian mode |
| Pirates | Accordion and banjo, in 6/8 |
| Toy box | Glockenspiel and hand chimes, in three |
| Clockwork | Harpsichord, xylophone and woodblock |

In a quiet scene these people play the whole piece. In a big one, such as "a battle in the jungle", an orchestra plays, and their drum and strings join it.
A place is played by the nearest free recordings there are, and claims no more than that: the plucked zither for East Asia is a Vietnamese one.

**Styles** that are named win over the scene: jazz, ragtime, gospel, soul, hip-hop, disco, club music, drum and bass, dubstep, arcade, punk, classical, opera, polka, waltz, epic.

**Flavors and periods** are in [`thesaurus.py`](../src/cli_daw/thesaurus.py), about 700 words. A flavor such as smoky, velvety or rusty has a mood and a density for the composer, small turns of the finished mix
(tone, depth, width, reverb, echo), and words of character for sound effects. What was said plainly wins, and three flavors count at most. A period such as the 1920s says who plays, how fast, and in
which kind of key: general traits of the time, never one artist or work. The spec keeps the names in `flavors`.

A fight in a jungle, or between tribes, is told by low voices: cellos, bassoon, trombone and horn. A didgeridoo growls and barks with the drums. It has one note, C sharp, so the song is
written around that.

**Instruments** that are named get a seat: harpsichord, harp, marimba, xylophone, vibraphone, glockenspiel, chimes, kalimba, balafon, zither, accordion, clavinet, organ, choir, strings, brass,
banjo, saxophone, flute, ocarina, clarinet, trumpet, violin, upright bass, bongos, congas, darbuka, tambourine, shaker, cowbell, woodblock, claves, anvil, claps. A part written for one of them stays on the keys it has.
The oboe, recorder and harmonica are not on the list, because their recordings speak too late for a tune. An instrument that is not here is reported as not understood.

In a CompositionSpec the same wish is `sounds.cast`, such as `{"keys": ["Harpsichord"], "perc": ["Darbuka"]}`. `guitar: "roll"` writes for lively fingers or mallets, and `"oompah"` for a bass note and then its chord.

## What the words can say

| | Examples |
|---|---|
| Style | trip-hop, synthwave, ambient, folk, cyberpunk (also futuristic, dystopian, neon city) |
| Guitar | `acoustic guitar`, campfire, fingerpicked, strummed, a jig, western |
| Rock band | rock, alternative rock, indie, garage, grunge, electric guitar, electric bass |
| Heavy band | metal song, heavy metal, doom, hard rock, drop D, heavy riff, distorted guitar |
| Old rites | pagan, slavic, viking, tribal, a ritual, lyre, bagpipes |
| Mood | melancholic, nostalgic, hopeful, serene, unsettling, tense, dark, warm, dreamy, energetic |
| Time | `3 minutes`, `92 bpm`, slow, fast, `7/8` |
| Key | `D minor`, `F# dorian` |
| Shape | verse and chorus, slow build, aaba, through-composed, game loop, `key change` |
| Chords | two-chord vamp, held bass note, 12-bar blues, descending bass, eight-chord progression |
| Drum feel | boom-bap, half-time, one-drop, funk, two-step, backbeat, four on the floor (4/4 only), `breakbeat`, `big beat`, `jungle beats`, `drum and bass`, `trip-hop beat` or `dusty drums` (4/4 only, see [Breakbeats](#breakbeats)), `floor tom beat` (4/4 or 6/8), `no cymbals` |
| Instruments | `with real instruments`, acoustic, orchestral, electronic |
| Keys | piano, `earthy piano`, electric piano, rhodes, wurly (all three give the nearest electric piano that is CC0) |
| Bass | `sub bass`, `deep bass` |
| Room | `less is more`, `minimal`, `room to breathe`, or the other way: `melody-driven`, `lots of melody` |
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

**Checked across the whole part.** The scan first plays one note. A sound that suits its part then plays its range in octaves, one
note at three strengths, and silence. It is left out if it goes out of tune, falls silent or drops far in level somewhere, gets
quieter when played harder, or does not stop after the last note.

**Tried, not guessed.** Each synth and instrument also plays a short trial: do overlapping notes join or stack, what does the mod
wheel do, does the pedal work? Of 1,325 sounds, 292 have a wheel that adds vibrato and 130 one that opens the tone. Before, only the
38 whose makers say so were used. The wheel is turned less on sounds that sway too far. Steps inside a melody's phrase are slurred,
while leaps, repeated notes and strong landings begin anew. A synth that joins notes plays the slur in one breath.

**Hi-hats** keep time closed. In fuller sections one may open on the last eighth before a new phrase, and the foot shuts it. That is a choice, not
a rule of music, so the seed decides which phrases get one. Synth hats stay closed throughout.

**The snare** has a strong backbeat that stays put, and far softer strokes around it: a light figure that repeats, two quick strokes that lean into a
backbeat, and rolls that grow toward a new phrase. In calm sections a live drummer often lays the stick across the rim, and saves the open sound for
later. Only one of our recorded snares has that stroke. The others play a soft hit instead. Rolls are made of single light strokes, because the recorded
rolls cannot be stopped in time.

**Seven eighths** is played in one of two ways. Either kick and snare share the first strokes of its groups (2+2+3, 3+2+2 or 2+3+2), or an even
pulse of quarters runs over two bars, so that the ear does not trip at every bar line. Slow songs never get only one backbeat in a bar. Fills follow the groups.

**Your ear decides.** Measurements find faults. They cannot say whether a sound is good.

```powershell
daw presets audition --role lead --out leads.wav
daw presets rate "Velvet Current" 4 --role lead --note "warm, sings"
daw presets status
```

The clip holds five sounds that you have not rated yet, playing the same phrase equally loud, with a light echo on melodies and
chords. Ratings go from 1 to 5. New songs prefer 4 and 5, and never use 1 and 2 by themselves. Our own synth's instruments join
new songs only with a 4 or 5. `status` shows how far each part is: synth parts want three approved sounds, drums one.

## Recorded instruments

Synths alone give every song a synthetic flavor. Recordings of real instruments fix that: strings,
brass, winds, harps, pianos, electric pianos, mallets, hand percussion and drums, 118 instruments in all.

```powershell
daw recorded plan
daw recorded install
daw track add my-song harp --recorded "Folk harp"
```

`plan` shows the source, license and size, and downloads nothing. `install` fetches 4 GB from
GitHub, checks each file against the reviewed fingerprint, and measures how each instrument
sounds. If it is interrupted, run it again and it continues. Most recordings are from the
[VSCO 2 Community Edition](https://github.com/sgossner/VSCO-2-CE) and the
[Versilian Community Sample Library](https://github.com/sgossner/VCSL) by Versilian Studios. Both
are CC0, so you may use them in anything, without credit. The living room piano is from
[FreePats](https://github.com/freepats/upright-piano-KW) (CC0).
Smaller libraries, all CC0, add a zither, an organ, voices and more; [rights.md](rights.md) lists them. So no song needs a credit. [sfizz](https://sfz.tools/sfizz/) plays
them. Install and approve it like any other plugin.

Every composed song then mixes recordings with synths, with at least three recorded layers besides
the drums. Each template has its own balance, and the seed decides which layers are real. Say `with real instruments` for as many as possible, or `electronic`
for none. An instrument is only chosen if it can play all the notes of its part.

**Quality.** Every sound gets a grade for how much life it holds. A recording scores for the levels of force and the takes
that were recorded, and for how little each note is stretched. A synth scores for a tone that moves while a note is
held, and for answering to how hard it is played. The grade counts most for melodies and chords. It cannot say
whether a sound is beautiful: that takes ears. In the orchestra, only instruments recorded at several levels play alone.

**Never bare.** Every part except the kick gets drive, tone shaping and some room. Melodies, answers, keys
and pads also feed a tape echo that keeps time with the song: three sixteenths, or two in a song under 78 BPM. Each repeat is
darker and about 9 dB softer, and the repeats wander from side to side. The echoes keep only 350 Hz to 4 kHz, so they add no mud; the dry
sound is not touched. A live band gets less echo, and an orchestra only a trace. Light short notes are let go early, so
bass and keys breathe. A song warns you if a part would still reach the mix dry.

**Pianos.** An earthy upright often plays the keys. It is played an octave lower than other keys, with a
warm channel strip that keeps the body and does not add brightness. The Rhodes can add soft, warm chords
inside the pads, under the piano. It plays the keys only if you ask for it. A piano you name is mixed a
little louder.

A project stores the name and fingerprint of each recorded instrument, not the recordings. On
another computer, install them there first.

### Libraries you downloaded

```powershell
daw recorded add "Church Bells.zip" --role keys --family Bells --tag dark --license "Any music, no credit. No samples alone"
daw recorded remove "Church Bells"
```

This takes a folder, `.zip` or `.dslibrary` with Decent Sampler or SFZ instruments, copies it beside the others, measures
it, and offers it to new songs. Decent Sampler's own player is not needed. Kontakt files cannot be read.

A Decent Sampler library sounds as recorded: its own reverb and other effects are left out, because the song has its own.
The command says what else it left out. Samples it would pick at random take turns, so a song sounds the same each time.
Read the maker's terms first: what you write after `--license` is kept with every song that uses the library.

## Players

Every song has a lineup: a few instruments with a clear job each, and softer layers around them. The seed picks one that suits the style, or you
ask in words or with `--band`.

| Lineup | Who plays | Used in |
|---|---|---|
| `trio` | Piano with both hands, upright bass, drummer, with pads and strings behind them | Trip-hop |
| `electric` | Rhodes, synth bass, drummer, with synths and strings behind them | Trip-hop |
| `machines` | Layered synths and a drum machine | Synthwave, trip-hop |
| `folk` | A guitarist who strums, picks or plays wide open chords, a second plucked instrument, upright bass and hand drums. For rock: two electric guitars, a melody on Rhodes or piano, electric bass and a drum kit. For metal: the same guitars on one low string, with the bass in the riff. For old rites: a lyre, bagpipes, a drone, bass and frame drum | Folk |
| `cyberpunk` | One kick, a low pulse (squelching from 112 BPM on, soft and swelling below that), a drone that never leaves, and a short dark figure with its echoes. No cymbals | Cyberpunk |
| `chamber` | Piano, with string sections and synths around it | Ambient |
| `drift` | Slow synth pads around one plucked instrument | Ambient |
| `orchestra` | String sections, winds, horns, low brass and drums, with a quiet synth behind them | When you ask: "orchestral", "symphonic" |
| `layered` | Recordings and synths stacked on every part, as in earlier versions | Only when you ask |

Early lineups had mostly single sounds, and lost a blind test to the stacked version in four songs out of four.
That is why every lineup now has two or three layers on its main parts.

How they play:

- **Together.** The whole group drifts by a few milliseconds, and each player keeps a place in the beat. There is no
  random timing for each note. A drum machine stays exact.
- **With direction.** A melody grows toward the goal of each phrase, then lets go. Quiet sections are played softly.
- **Like the instrument.** The piano has two hands that can reach their notes, a louder top note, and a pedal that
  changes with the harmony. It makes room when the melody plays.
- **With room to breathe.** Everybody leans back a little into the end of a phrase, and is on time again in the next bar.
- **On time.** A slow sound is played early, by its measured attack, so that it is heard on the beat.
- **Honestly.** In the smaller lineups, recorded solo strings, winds and brass do not carry a melody alone. Their recordings
  cannot swell, and that gives a song away. In the orchestra they do: volume and brightness rise and fall with the phrase, because real players get brighter as they get louder. A snare recorded without its wires is not used.

Each song is then checked for playing that sounds programmed: equal force, full force, exact timing or equal lengths
from a person, bars that repeat unchanged, a pedal held too long, chords too wide for a hand, and parts that never
rest. A fault is shown as a warning. The check covers the notes. It cannot tell whether a song is good.

## Voices

A chord is four melodies that happen at once. The whole song is searched for lines that keep shared notes, move by step, lead
active notes where they want to go, and do not run in parallel. Then a voice may hold its note into the next chord and give way,
pass between two chords, or leave a long chord and come back. The plan lists each of these under `inner_voices`. The top voice climbs as the song opens.

In the `orchestra` lineup every voice has its own section, and the tune is passed around. The character of each telling decides who has it. The plan says who under `tune_told_by`.

Some synth sounds are mono: they play one note at a time. They get single lines, and a chord on one is recorded once for each voice.
A sound whose maker does not say is treated as mono.

## Drive without crackle

The preamp in each strip clips once peaks pass about -10 dBFS. Real instruments have attacks far above their average
loudness, so setting them by loudness alone crushed every note of a piano. The mixer now measures the tallest peak
that reaches each strip and turns it down first. Synths may still lean into the preamp, which gives them weight.
The last limiter may cut the tallest peaks by 1 dB in played lineups and 3 dB in machine ones. A song that cannot
reach its loudness goal within that stays quieter.

## Checking the result

`daw listen PROJECT` measures the exported audio against the plan and saves `listening.json` beside it:

- the loudness, tone and players of each section, compared with its planned energy
- whether the melody stands out in its own range, and which part competes with it
- neighboring sections that are too alike, gaps, clipping, and parts that vanish in mono
- the spectrum every four seconds, and which parts share each frequency range at the high point

Each finding has a time and one small change to try. The program cannot hear. It lists mood, feel, groove and
sound as not assessed, and says where a person should listen.

`daw listen NEW --against OLD` saves both songs as `A.wav` and `B.wav` at the same loudness, in a random order.
Choose first, then open `answer.json`.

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
| `sting` | jingle, fanfare, stinger | One phrase, then everybody lands on the home chord and lets it ring. Any piece shorter than 14 bars gets this shape |

`key change` raises the last big section by a half or whole step.

A `seamless` song is exported so that its end leads into its start. Reverb and ringing notes carry over, and
nothing clicks. In Godot, turn looping on when you import the file. Any project of your own can do this with
`daw set PROJECT --loop`.

## What a song says

Before any note is written, the plan answers four questions, and `--plan` shows the answers:

- **What does it say, and what should you feel?** Taken from the mood words. It decides whether the melody
  sinks, climbs, circles or stays open.
- **What is it for?** `listen`, `dance` or `background`. Say "to dance to", "for studying" or "under dialogue", or
  use `--purpose`. Dance music gets a pulse that feet can find. Background music sings less and has no big turn.
- **Where does it hold, and where does it let go?** Before the peak, the chords stop moving for two to four bars and
  the tune falls silent. Then a few high notes fall, and the last one steps into the peak. Blues, falling bass
  lines, game loops and chords of your own keep their own shape.
- **How does it open up?** The first telling is only the tune and one instrument with the chords. The others join around it,
  and as the song grows, the mix opens in level, highs and width. Bridges bring an idea that argues with the first one.
- **What is the one idea?** A gesture of one bar with a held note to land on. It is heard early, and it comes back.

The motif is chosen from a few drafts. It needs a rhythm you could recognize if it were only tapped, a leap that the next
steps explain, or a repeated note that insists, and a place to land. A clear draft is kept. The composer does not always take the
highest score, because then all songs would sound alike.

Then something happens to it, and `motif_changes` in the plan lists every step:

| Change | Where | What it does |
|---|---|---|
| `glimpse` | The opening, in some songs | Only the head of the idea, as a promise |
| `statement`, `same`, `sequence` | The tellings | The idea whole, held over new chords, or moved up or down |
| `urgent` | A development or bridge that fights | The first idea in half the time |
| `interrupted` | The end of that section | It starts to come down, and is cut off |
| `broad` | The peak, in many songs made for listening | The complete idea in notes twice as long |
| `cadence` | Ends of phrases | Comes to rest. At the peak it ends on the key note of its chord |

In music made for listening, each telling also has a character, listed under `told_as`. The rhythm and line of the idea stay, so
that you know it again:

| Character | When | The tune | Who, in an orchestra |
|---|---|---|---|
| `hesitant` | The first telling, and the pause before the peak | Waits before the note it lands on, and ends open | One soloist |
| `determined` | Big sections and arguments, unless the mood is calm | Short and firm. It strikes its landing three times and does not sigh | Muted trumpet and horn, or cellos and bassoon |
| `fulfilled` | The peak | One long breath, home at the end, with a second voice a third or a sixth below | Violins, horn and flute, and trumpet in a fight |

A chorus that repeats keeps its notes, and only its playing changes.

The melody is made of phrases, in two old forms. One says the idea, says it again higher or lower, climbs, and comes to rest.
The other asks a question and answers it. Often the tune is repeated note for note while the chords move under it: it stays the
same, but feels different. A phrase often ends with a sigh: a note one step too high, which then gives way.
When a chord changes under the idea, its notes adapt but its line stays the same: what rose still rises.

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
| `romantic` | rich harmony, romantic chords | Phrases that borrow darker or brighter chords, are led astray once, and come home |

Every song must pass these checks before it is saved:

- Each chord has one form in the whole song, so G9 and Gm9 never meet. Only `romantic` songs may have two, because
  a major chord that turns minor is one of their strongest gestures.
- All sections change chords at the same pace.
- The number of different chords is limited: two for a drone, five for a loop, six for a long progression,
  seven for a through-composed song.
- At most one chord comes from outside the key. The blues in a major key may bend three.
- Parts share most of their chords with the main part. A through-composed song may travel further.
- The song starts and ends on the key note, and a seamless loop never stops there.
- A held bass note never moves, a descending bass always steps down, and the blues keeps its 12 bars.

Chords that you give with `progression` are played as written, without these checks. A chord such as
`C/E` puts another note in the bass.

## Bass lines

- **Room for the kick.** A held note ends a moment before the next kick. Every second bar, the first note stays, for weight.
- **Quiet sections sing higher.** The bass moves up an octave there, so the low end is something to arrive at. A sub that you asked for stays low.
- **Held notes live.** In drones the layers above the deepest one rise and fall slowly. In the orchestra the basses swell with each phrase.
- **Real basses fit the notes.** A double bass is bowed under held notes and plucked in a groove. Calm orchestras can have both.
- **A rock bass has a figure.** Two bars that the song would miss: with the kick where a phrase begins, silent where a stronger note comes, and driving
  eighths in the chorus. A roundwound bass stays on the lowest six frets, and unless you name a key, the song gets one that suits it.
- **A heavy song has no tune on top.** The riff is what you remember.
- **A heavy riff is one instrument.** In the metal style, the bass plays the guitar's riff. The bass drum backs only its two or three heaviest strokes. Under the open chords of a chorus it keeps the beat instead.
- **Slow basses wait for slow music.** A bass that needs more than 150 ms to speak plays only where its notes are held.

## Electric guitars play riffs

- **A guitar is not a piano.** It plays power chords of three strings, single low strings, or a held shape that is picked. Never thick chords down low.
- **Every section has a job.** In rock: palm mutes, stabs or picking in a verse, open chords in a chorus, and quiet picking in calm places.
- **The groove stays, the ending changes.** A heavy riff is two bars: a low hit, a short push, a big answer, and a hole. Each phrase of four bars ends in a new way.
- **The lowest string is home.** A metal song is in D unless you name a key. Frets 3 and 5 give the movement. Frets 1 and 6 are tense, so only endings use them.
- **Two players, never a copy.** The second guitar is another performance, on the other guitar, through its own amplifier, on the other side.

The amplifiers are ours and come with the program. Woodgrain is a small combo: soft strokes stay clean and hard ones growl, so how a part is played decides
how much it is driven. Iron Current has much more gain, for low riffs that hit and stop. In a metal song one guitar plays through each, one on the left and one
on the right, because two different amplifiers make a thicker wall than the same one twice.

The recordings have no palm mutes of their own: ours are plucked notes that fade fast and lose their top, with several takes in turn.

## Rock drums

- **The snare is the backbone.** It falls on 2 and 4, or on 3 in half-time, and stays there.
- **The bass drum has one short figure.** Plain, a shove into the second backbeat, a pull across the middle, a stomp on every beat, or a wide half-time.
- **A chorus gets louder, not busier.** It keeps the figure of the verse. Quiet sections play the plain one.
- **Fills are rare.** They come after eight bars or at the end of a section, with a last kick that leads into the next. A long one leaves the snare and walks down the toms.
- **Choruses open up.** The hats are closed in a verse. In the big sections they hang loose, or the hand moves to the ride or the crash. Each song has its own way.
- **A crash marks a beginning.** It falls on the first beat of something new, and the hand that strikes it cannot play the hats at the same time.

The drums are a real rock kit, recorded close and from above, with four takes of each stroke and up to 16 levels of force.

### Beats without cymbals

Ask for a `floor tom beat`, or for a rock song with `no cymbals`. Then the floor tom keeps the time, and nothing made of metal is struck, not even at the end.

- **Strong and light strokes tell the beat.** The light ones only connect the strong ones.
- **The bass drum chooses.** It takes one or two heavy steps in a bar and leaves the rest to the tom.
- **Three figures for a song.** One for calm places, one for verses and one with a snare for the big sections. They stay, so you can feel them.
- **Bigger means harder.** A chorus gets stronger strokes and a snare, and hardly ever more notes.
- **Short turns.** A phrase ends with a few strokes on the same drums, or with a rest that everybody hears. The song ends on one low stroke.

## Drums give a hit, not a note

A kick that settles on one low tone, or a knock that rings like a marimba bar, plays a note of its own against the bass and
the chords. So every drum in the library is measured: after the first 20 ms, how much of it lies within one semitone of its
strongest tone. Drums that sing are taken only when nothing drier is left, or when you ask for one by name. The
orchestra keeps to the dry hits of its bass and frame drums. Drums of our own that people picked by ear also play beside recorded
ones. The drums of our own synth use a falling pitch, short clashing resonances and low noise for their body.

## Sub bass

A steep high cut turns a synth bass into a low sub. The composer decides when:

| Bass | When |
|---|---|
| Only a sub | You ask for it, or long bass notes sit under a piano that already fills the range above |
| One sub layer, the others cut below 90 Hz | The bass has two or three layers. In slow styles the sub is the loudest layer, and the others are also cut above 420 Hz. Quiet sections play only the sub, and a driving synthwave riff keeps its tone first |
| No cut | A single layer that must also be heard on small speakers, or a song with only real instruments |

The cut follows the notes, between 80 and 130 Hz. In a spec file, `"sounds": {"bass": "sub"}` or `"open"`
decides it yourself.

## Reverb

All parts share one reverb, and it stays out of the way of the dry sound. Its wet signal has the lows
cut below 280 Hz. A predelay of a 1/64 note, 20 to 60 ms, lets each attack be heard first.

An `orchestra` also shares one plate. The whole mix goes through it, the reverb included, and every part goes in at the same
level. The reverb gives each section its own depth; the plate puts them all in one place. It sits 14 dB under the mix, starts
after 28 ms, dies away in about 1.3 seconds, and has the same low cut, so basses and drums stay firm. The tape, compressor and limiter on
the master then hear the players and the room together. To change the amount: `daw bus set PROJECT plate --gain -6`.

The plate is Airwindows kPlateB. Of the six plates in that package it dies away most evenly from low to high notes.

## Recorded players

A synth gets a bold EQ, so that it has a space of its own. Recorded players do not: with that EQ a melody sounded harsh and
apart from the strings around it. They get small moves that are alike, and the melody leads by its level. Its highest
notes are also made a little softer.

## The master

Every composed song ends in the same chain. It is gentle on purpose: if a master needs more than 3 dB somewhere, one of the parts is wrong.

| Step | What it does |
|---|---|
| Low cut at 25 Hz | Removes what nobody hears, but what takes up headroom |
| Tape | A little warmth |
| Compressor, 2:1, 20 ms | Holds the mix together. About 1 dB in loud moments of an orchestral battle, and attacks pass through |
| Broad EQ | Weight at 80 Hz, presence at 3.5 kHz, air at 11 kHz. It is set by measuring the mix, never more than 3 dB |
| Dynamic EQ around 2.9 kHz | Turns 2 to 4 kHz down by up to 3 dB, only in moments that jump out. It hears the song in advance |
| Clipper | Catches the last peaks. The result stays under -1 dBTP |

Quiet sections are also darker and narrower on purpose, so that the song can open up. That is part of the arrangement and not limited to 3 dB.

**Quiet and loud playback.** Ears hear less bass and treble at low volume. These curves (ISO 226) are never used as an EQ, because they
change with the volume. Instead, `daw bounce` checks the finished master as heard at a very low and at a high volume. It warns when the
music disappears without its bass, when the bass takes over, when the highs get sharp, or when the true peak is above -1 dBTP. The
numbers are in the manifest under `listening`. Whether it sounds good is still for ears to decide.

## Originality

Every melody is compared, in any key and at any speed, with a short list of public domain tunes
and with your own earlier songs. If it resembles one of the tunes, a new melody is written.
A likeness to your own songs is only reported. Other music is not compared, so this is
not a legal clearance. `daw originality PROJECT` runs the check again.

## Breakbeats

Five drum feels of the late 1990s, each with its own tempo unless you give one:

| Say | Tempo | What the drums do |
|---|---|---|
| `breakbeat` | 125 | Syncopated kicks around a clear backbeat |
| `big beat` | 115 | Few strokes, heavy and repeated, with a tambourine |
| `jungle beats` | 162 | Chopped phrases with restless quiet strokes. "A jungle" alone is still a place with trees |
| `drum and bass` | 170 | A firm two-step with a rolling break below it |
| `trip-hop beat`, `dusty drums` | 82 | Slow, heavy and dragging |

The strong strokes on two and four stay where they are. The kicks, the quiet strokes and the ends of phrases move around them, and what is hard or soft is
written, not random.

Below the clean kit plays a second layer, `break-1`. CLI DAW lets the song's own kit play two bars, presses and roughens them as a whole, plays them at another speed
like an old record, cuts them at every stroke and puts them together again. So the sample comes from your song and from nobody's record. It needs no rights, and its
origin in the project is `generated`. It is muffled at the start and in calm sections, and it is silent wherever the drummer is.
`daw revise SONG "softer break"` or "darker break" changes this layer alone, and "louder drums" the whole kit with it. New drums from `daw vary` make a new sample too.

The patterns and the sound of each beat are in [`breaks.py`](../src/cli_daw/breaks.py).

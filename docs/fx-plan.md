# FX: sound effects for games and film

**Status:** F1 to F8 are built and tested by measurement, as of 2026-12-24. **Nobody has judged the sounds yet,** so F4, F5 and F7 are
not closed: their gates ask a listener. F8 was opened in Godot 4.8 and works. What was measured is in
[evidence/fx.md](evidence/fx.md). The Technical Design Document covers music only, so this adds a second product route beside it.

Both routes test one [hypothesis](PLAN.md#the-hypothesis): most AI-made sound is flat, dull and
all one flavor.

## Two routes, one studio

| | Music | FX |
|---|---|---|
| You ask for | A song | A sound, or a family of variations |
| Time is measured in | Bars and beats | Seconds, samples and video frames |
| You get | Master, stems, MIDI | Named one-shots, loops and layers |
| Judged by | Does it hold together as a piece? | Does it read instantly, fit the picture and survive repetition? |

Both use the same engine, synths, layering, driven strip, EQ, project history, undo, safety
rules and origin records. FX is new commands and recipes on top, not a second engine.

## Two chains, never one

Music and effects are finished differently (project owner's decision, 2026-12-24).

| | Music | Effects |
|---|---|---|
| Goal | One song that holds together | Each sound reads at once, and can be repeated and combined by a game |
| Dynamics | Compressor and glue on the master | Saturation inside the sound; no compressor on the result, so nothing pumps |
| Space | Shared reverb and echo | The place that was asked for |
| Loudness | The whole song | The loudest 0.4 seconds, equal within a family |
| Peaks | A limiter | A ceiling of -1 dBTP, reached by turning the sound down |

A test keeps the music chain out of the code for effects.

## Acoustic realism first

Effects are built from recordings and from models of real things: struck bars and strings, stone dragged over wood, a throat, a mechanical siren.
Only water drops are plain tones, because a real drop is one. A blade is dozens of high tones that do not belong together: a few that do would
be a bell. Two recipes follow known film techniques: a creature is an everyday scrape slowed far
down with voices, close and nearly dry unless a place is asked for (owner's note, 2026-12-24), and a laser is a long spring that is struck, where high tones run ahead of low ones.

**Steps are grit and click, not a drum** (owner's notes, 2026-12-24). Gravel is the reference. Recordings that are hollow, with their energy between 120 and
400 Hz, are passed over. The low part of a step is made at the foot, far from the ears, so only a step that is "close up" has weight.

## The core rule: describe it, export it

You say what you need and get finished files. **You never have to choose a synth, a sample or an
effect.** The tool picks the sources, layers them, shapes them and checks the result.

```powershell
daw fx new my-game "heavy footsteps on gravel" --count 12
daw fx change my-game footstep_gravel "heavier, further away"
daw fx export my-game footstep_gravel --for godot
```

The first word after the command is the project folder, which is created when it does not exist yet. Known kinds: gunshot (also bursts), sword,
bow (also crossbows and arrow hits), armor (also shields and mail), creature, cloth, voice, explosion, laser, footstep, door, impact, shatter, rain, wind, thunder, stream, sea, drop, fire, engine, passing, city, ship, whoosh, riser, boom,
click, confirm, error, pickup, spell, shield and alarm. Words such as heavy, distant, dark, echoing, gritty and slow change any of them.
Voices are efforts, pain, breaths and laughs, not words, and need recordings to sound like people.

**Several sounds in one sentence.** "Give me sword and bow shooting sound effects" makes two families. A place or a trait that is said once
belongs to all of them. A scene without named sounds, such as "medieval fighting sounds", gets the sounds that it needs. Medieval fights,
firefights, space battles and menus are known.

**Places.** Any sound can be put in a car, small room, bathroom, corridor, hall, cathedral, warehouse, cave, tunnel, field, forest, street or
canyon: "a gunshot in a small room", "swords outside". The size and the surfaces of the place decide when each echo arrives and how dark it is.
What comes back always stays under the sound itself and leaves out the lows, so that the first moment is clear and nothing turns to mud.

**Echoes.** "With slapback", "a tape echo", "an oil can echo" (or watery) and "a reverse echo" add repeats with a character. Each repeat is made from the one
before, so it is darker, softer and more worn. Only the echoes lose their lows and highs, and they stay under the sound. A loop cannot have them.

**Distance.** A distant shot, blast or thunder is smeared over time. The straight path brings a thin crack first. The rest comes by way of the ground,
hills and layers of air, a little later each time, and the air takes the highs. So the lows swell in behind the crack and go on.

**Other names.** [`words.py`](../src/cli_daw/fx/words.py) leads everyday names to a sound that fits: "zombie groan" to a creature, "a car skidding" to a basic sound. What needs a
recording that is missing, such as a dog, a horse, a baby or a crowd, is refused with a reason (`no_recording`), and nothing is faked.

**Layers with a role.** [`layered.py`](../src/cli_daw/fx/layered.py) holds what no recipe covers: bones, claws, zippers, keys and boxes, and everything wet, sticky and
alive, from a slime slap to a flesh door. Each layer has one job: contact, weight, texture, release, or what drips afterwards. A recording leads
where one fits, and the synthesized layer that did the same job steps back for it. For the wet ones, thick, sticky, bubbly, wet and bouncy are
separate qualities: "stickier" strengthens the pull and the release, not the whole sound. `daw make "an alien egg hatching, stickier"`.

**Bones in a fight.** `daw make "bone breaks for a medieval hack and slash"` gives ten kinds, from a snap of a tenth of a second to a finishing blow of two seconds: snap, axe,
mace, skull, splinter, spine, severed limb, grinding blade, smear and finisher. The long ones are a break followed by many overlapping, softer ones and by wet weight that is dragged along.

**Ranged weapons.** `daw make "bow and arrow sounds"` or "medieval ranged weapon sounds" gives twenty kinds: drawing, loosing and nocking, a crossbow that is wound and one that shoots, arrows
that pass, fly in a volley or rain down, hits on flesh, wood, shield, armor and ground, a ballista, a catapult, thrown blades and a sling. Since 2026-12-30 real bows and crossbows lead:
the string that is drawn, nocked and let go, and arrows that fly past. Without those recordings, wood, cloth and metal stand in, and the string is synthesized. A plain "bow shot" is the new release too, also in a fight scene and in the sounds of a whole game.

**Around a gun fight.** `daw make "bullet impact sounds"`, "reload sounds", "weapon handling sounds" or "fps sound effects" gives a whole set, and one thing at a time works too: "a bullet hits concrete", "racking the slide",
"a flashbang", "kicking a door in". [`shooter_sounds.py`](../src/cli_daw/fx/shooter_sounds.py) has 46 sounds: where a bullet lands, what hands do with a weapon, gas and steam, blasts, doors and breaking things, and the player's own body and gear.
The shots, the grenade and the steps on gravel and concrete keep their own recipes, which are led by recordings. [`shooter.py`](../src/cli_daw/fx/shooter.py) reads the words.

**Many ways to say it.** [`bones.py`](../src/cli_daw/fx/bones.py) and [`ranged.py`](../src/cli_daw/fx/ranged.py) read a sentence in parts: what it is about, what happens to it, and with what. "Chop his arm off" and "a sword
takes off an arm" are then the same. Their tests hold hundreds of phrases, also ones that only look alike, such as a violin bow or a table leg.

**Things without a recipe.** Nobody can write a recipe for everything, so [`invent.py`](../src/cli_daw/fx/invent.py) designs a sound on the spot: `daw make "a giant stone golem waking up"`. It reads what the thing
is made of, what it does, how large it is and how long that takes, and turns it into one to six parts: a rumble, cracks, a grind and a heavy hit, all of stone. There are 26 events and 26 materials. Each part becomes
layers with a role, and a recording of that material leads where the library has one. Its rules:

- A tested recipe goes first. A design takes over only when nothing fits, or when the recipe would have to leave out what happens: "a coin spinning" is not a coin that is picked up.
- The result says "newly designed", with its parts, because nobody has judged it.
- Voices, animals and instruments are never built from parts. They are refused, as before.
- The parts are kept in the project, so "longer", "bigger" and "darker" change a design like any other sound.
- Struck metal has recordings for its size: small pieces and tools, then anvils and brake drums for heavy things. Designs that were judged good keep the recordings they had.
- An AI app that pictures the thing better than the words do can tell the parts itself with `design_sound`, or `daw design "vault lock" --part "metal ratchet for 0.8" --part "huge metal hit at 0.85"`. `daw design --list` shows the words.

**Taste.** Crunchy, alive, juicy, wet and scary are words too. "Wet" means liquid and flesh for things that hit and for the wet sounds above, and echo for the rest. Blows,
steps and doors always get a little crunch and movement.

What makes this different from a sample library:

- **Nothing leaves as a raw sample.** Every sound combines several sources and is reshaped, so
  your files are not the same ones found in other games.
- **Recordings and synthesis together.** Recordings bring realism; synths and drive bring weight,
  movement and endless variation.
- **Families, not single files.** Ask for 12 or 100, all different and all from the same world.
- **Easy to change.** "Heavier", "further away" or "wetter" changes the sound you have.
- **Clear rights.** Every export lists what went into it, with licenses.

`daw fx show` explains how a sound was made, for anyone who wants to look or take over by hand.
Free wording is understood from Phase 5. Until then, it matches a list of known sounds and words,
and says so when it has no good match.

## What a sound is made of

Every effect is built from up to four layers, as sound designers do:

| Layer | Job | Example in an explosion |
|---|---|---|
| Attack | The first few milliseconds that make it read | Sharp crack |
| Body | Size and material | Low thump and mid crunch |
| Texture | Detail and movement | Debris, fizz |
| Tail | The space it happens in | Rumble and echo |

## Two sources: recordings and synthesis

Real things need real recordings, so **CC0 samples are a main source, not a fallback**. CC0
means free for any use, with no credit required. Synthesis covers what nobody can record, and
adds weight, movement and tails to recordings. Most finished sounds will use both.

| Kind of sound | Main source |
|---|---|
| **Foley:** footsteps by surface, cloth, doors, props, crunches, pops | Recordings |
| **Weapons:** gunshots, reloads, distant shots, impacts | Recordings, plus synthesized punch and tail |
| **Weather and water:** wind, rain, thunder, streams, splashes | Recordings for detail; synthesis for wind and long loops. Since 2026-12-24 real rain, rivers, ocean, forest air and a crackling wick lead, and what the program makes lies underneath |
| **Everyday things:** kitchen, dryer, twigs, undergrowth, logs, wood chips, loose rocks, crows | Recordings, nearly as they are |
| **Vehicles and city:** engines, passing cars, traffic, crowds, streets | Recordings, layered into loops |
| **Creatures and nature** | Recordings, pitched and layered |
| **Movement and trailer:** whooshes, risers, booms | Synthesis, plus recordings for texture |
| **Interface, sci-fi, magic** | Synthesis |

## 100 gunshots from a few recordings

Behind `--count` is a variation maker, which can also be used directly. `daw fx vary` builds a family from a small set of recordings:

```powershell
daw fx vary my-game gunshot --from pistol --count 100
```

Each result picks a different mix of attack, body, texture and tail. It then changes pitch,
timing, layer levels, EQ, drive, length, distance and stereo width within limits for that kind of
sound. The same seed always gives the same family. Results that sound too alike are dropped
and replaced, and loudness is matched. Ten attacks, ten bodies and ten tails already give 1,000
combinations before any other change. The same tool gives footsteps, crunches and drops.

## Where sounds can come from

Checked 2026-12-22. Two packs were downloaded on 2026-12-24 with the owner's OK: the firearm library, and
[42 Snow and Gravel Footsteps](https://opengameart.org/content/42-snow-and-gravel-footsteps) by Corsica_S (CC0 on its page and in its own text
file). The owner then approved 19 more, all CC0 on their pages when downloaded; they are listed in
[evidence/fx.md](evidence/fx.md#recordings). On 2026-12-30 eleven more followed, with bows, blades, steel, doors and stone. [`takes.py`](../src/cli_daw/fx/takes.py)
says which sounds they lead, which stand-ins leave, and how far the synthesized layers step back. Each further download needs the owner's OK.

| Source | License | Use |
|---|---|---|
| [The Free Firearm Sound Library](https://opengameart.org/content/the-free-firearm-sound-library) | CC0 on its page | Best start for gunshots |
| [Freesound](https://freesound.org/help/faq/), CC0 files only | Differs per file; some forbid commercial use | Widest range: foley, weather, cars, city |
| [OpenGameArt](https://opengameart.org/content/cc0-sounds-library), CC0 files only | Differs per page | Hits, splashes, creatures |
| [Kenney](https://kenney.nl/assets) audio packs | Reported as CC0; not confirmed, the site refused my check | Footsteps, impacts, interface |
| Sonniss game audio bundles | Royalty-free, **not** CC0; reported limits on resale and AI use | Not by default; read the license first |
| Your own recordings | Yours, by your word: the folder `My Samples` | Always welcome; the sheet says that nobody checked |
| [Vendaval](https://caiojmini.itch.io/vendaval) wind synth, VST3 | Free, commercial use allowed, not for resale; needs Csound | Optional, for wind |

No free footstep or general foley synth turned up in a first search, another reason to lead
with recordings.

Every imported sample keeps its origin: page, author, license, date and SHA-256 fingerprint. A
sample with an unknown or noncommercial license cannot go into an export. A page can also be
wrong about who made a file, so sources with a clear author are preferred. Samples stay on
your computer and are never committed to this repository.

## Milestones

| # | Milestone | Done when |
|---|---|---|
| F1 | FX projects: a timeline in seconds, layers, and one sound per slot | A sound exports with exact length, no silence at the start and no click at the end |
| F2 | Sample library: import, license record, tags, search, automatic splitting of long recordings | A recording of 20 shots becomes 20 clean samples; unlicensed files are refused at export |
| F3 | Sample shaping: pitch, speed, reverse, trim, fades, envelopes, filter sweeps, panning | Changes land on exact samples and do not depend on block size |
| F4 | Variations: `daw fx vary`, proven with 100 gunshots and 50 footsteps | No near-duplicates by measurement; loudness matched; a listener accepts at least 9 of 10 |
| F5 | `daw fx new` with foley, weapon, weather, vehicle and city recipes | One command gives finished files with no source chosen by the user; a listener names the sound without being told, for at least 8 of 10 |
| F6 | Seamless loops and ambiences: rain, wind, water, city, engines | No audible seam over 10 repeats; the loop point is stored in the file |
| F7 | Built-in noise, sweep and impact generators; movement, interface, sci-fi and magic recipes | Same seed gives the same audio; same naming test as F5. [Our own synth](synth-plan.md) can supply these from S4.3 |
| F8 | Godot export: a folder to drop into a project, as described below | A new Godot 4 project imports it without edits or warnings; loops loop and families vary, checked by running Godot |
| F9 | Film: place effects against picture by timecode at 23.976 to 30 fps | A hit lands within one sample of its intended time after 10 minutes |
| F10 | Gate: a 100-gunshot pack, a 30-sound foley pack and a 30-second film scene | Listening scores recorded; blind preference over the raw source sounds |
| F11, later | A whole game's sound list, worked through family by family: see [below](#later-a-whole-games-sound-list) | Every family on the list is made, marked as not needed, or named as a gap; a listener accepts the first six signature sounds before the rest are made |

F1 to F7 build on what exists today; audio clips already play in the engine. F8's loudness
targets need the meters from 4.2. OGG export needs an encoder, a separate license review.

## Later: a whole game's sound list

On the roadmap since 2026-12-31, not started. A game needs a few hundred kinds of sound that belong together, not
single effects. The owner's written brief for a shooter lists 200 of them. What it asks of the tool:

1. **Compare the list with what exists.** For each family: a recipe is there, a recipe is close, or nothing fits.
   Voices need actors and stay outside.
2. **Signature sounds first.** Six sounds set the palette: a heavy shotgun, a body hit through clothing, a boot on
   concrete, a steel door, a drill under load, and a small explosion. The rest follows once a listener accepts them.
3. **Separate events stay separate.** A shot, its pump and its falling case are files of their own, so animation can trigger each.
4. **Machines with states.** Start, idle, load, jam and stop as files that join without a seam.
5. **Near and far.** The player's own weapon with close detail, everyone else's with a place in the world.
6. **Checks by measurement:** weight without deep bass, body that survives mono, comparison at matched loudness, and no
   take that repeats at once.
7. **A coverage list with the export:** family, trigger, material, variations, loop states, source and license.

Order: one complete fight, then one complete mission, then more materials and characters, then rare events.

## Godot first

Godot is the default game engine (project owner's decision, 2026-12-22). Unity and Unreal can
follow as extra export options. `daw fx export NAME --for godot` writes:

- **WAV files with snake_case names,** such as `footstep_gravel_01.wav`. Mono by default for
  sounds placed in the world, stereo for ambiences and interface sounds.
- **Loop points inside the WAV.** Godot's import setting "Detect from WAV" follows them.
- **One `AudioStreamRandomizer` resource per family.** Assign it to a player node and Godot picks a
  different variation each time, avoiding the same one twice in a row.
- **A list of files** with loudness, peak, length and the origin of every source.

Based on Godot's documentation for
[importing audio](https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_audio_samples.html) and
[AudioStreamRandomizer](https://docs.godotengine.org/en/stable/classes/class_audiostreamrandomizer.html); checked in
Godot 4.8 on 2026-12-24.

## Where it fits

FX starts after the Phase 3 composer is finished. Some Phase 3 work carries straight over: sample
certification and license records (3.5), sound search (3.6) and the variety checks (3.9).

## Decisions by the project owner, 2026-12-22

- **Order:** finish the Phase 3 composer first, then F1 to F4.
- **First customer:** games. Film (F9) comes later.
- **First game engine:** Godot.

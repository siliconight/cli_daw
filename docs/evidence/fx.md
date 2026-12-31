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

## Steps, blades and arrows, second round

The owner heard the new steps on wood as "a wooden conga hit". The share of the energy that one tone holds shows why. Median of six sounds:

| Sound | One tone holds, before | After | 120 to 400 Hz, before | After |
|---|---|---|---|---|
| Steps on wood | 47% | 23% | -1.0 dB | -21.3 dB |
| Steps on stone | 40% | 19% | -5.4 dB | -25.0 dB |
| Arrow hit | 25% | 16% | -2.9 dB | -16.0 dB |
| Recorded steps on gravel and snow, to compare | 19% | | -10.6 dB | |

Recorded steps on wood are hollow too: seven recordings had between -0.3 and -14.9 dB in that range. So wood is only a hint now, and stone and sand lead.

## Recordings

Downloaded on 2026-12-24. Every page named CC0; "Male Grunt/Yelling" offers it as one of two licenses. They stay on the owner's computer and are not in this
repository. The first 16 characters of each file's SHA-256 are listed.

| Pack | By | Size | SHA-256 |
|---|---|---|---|
| [100 CC0 SFX #2](https://opengameart.org/content/100-cc0-sfx-2) | rubberduck | 2.4 MB | `0fc61b4494e2e893` |
| [100 CC0 SFX](https://opengameart.org/content/100-cc0-sfx) | rubberduck | 2.9 MB | `a5c135878c132f1c` |
| [15 vocal male strain/hurt/pain/jump sounds](https://opengameart.org/content/15-vocal-male-strainhurtpainjump-sounds) | qubodup | 1.4 MB | `3220b234efed1730` |
| [80 CC0 creature SFX](https://opengameart.org/content/80-cc0-creature-sfx) | rubberduck | 1.9 MB | `5d4002eea42f278e` |
| [80 CC0 creture SFX #2](https://opengameart.org/content/80-cc0-creture-sfx-2) | rubberduck | 1.9 MB | `6d251aeaaaa9c2ff` |
| [Animal or beast sounds](https://opengameart.org/content/animal-or-beast-sounds) | pauliuw | 0.8 MB | `5b7a47df7c02e2ce` |
| [Bear Growls](https://opengameart.org/content/bear-growls) | AntumDeluge | 0.1 MB | `7fbcc09b29201992` |
| [Different steps on wood, stone, leaves, gravel and mud](https://opengameart.org/content/different-steps-on-wood-stone-leaves-gravel-and-mud) | TinyWorlds | 0.1 MB | `987d072b7deaa651` |
| [Donkey Bray](https://opengameart.org/content/donkey-bray) | StarNinjas | 0.0 MB | `c8f7a17364cf7bdc` |
| [Fantozzi's Footsteps (Grass/Sand & Stone)](https://opengameart.org/content/fantozzis-footsteps-grasssand-stone) | Fantozzi | 0.5 MB | `415d360e0911c1c1` |
| [grunts of male death and pain](https://opengameart.org/content/grunts-male-death-and-pain) | thebardofblasphemy | 4.4 MB | `3f00fba827f20ff9` |
| [Male Grunt/Yelling sounds](https://opengameart.org/content/male-gruntyelling-sounds) | HaelDB | 9.7 MB | `e9100a4e3b9dcd14` |
| [Metal footsteps on concrete](https://opengameart.org/content/metal-footsteps-on-concrete) | Thimras | 0.7 MB | `3df6f81f669dd2f5` |
| [Monster or beast sounds](https://opengameart.org/content/monster-or-beast-sounds) | pauliuw | 4.9 MB | `b032a255a22e32e0` |
| [Monster Sound Effects 2](https://opengameart.org/content/monster-sound-effects-2) | Ogrebane | 2.0 MB | `8d9831e5596446eb` |
| [Monster Sound Effects Pack](https://opengameart.org/content/monster-sound-effects-pack) | Ogrebane | 1.4 MB | `f39c5ae356b1fc01` |
| [Monster Sound Pack, Volume 1](https://opengameart.org/content/monster-sound-pack-volume-1) | Ogrebane | 2.0 MB | `f23b5691ac502cf0` |
| [RPG Sound Pack](https://opengameart.org/content/rpg-sound-pack) | artisticdude | 12.5 MB | `f80754a9c04854e3` |
| [Sound Effects Pack](https://opengameart.org/content/sound-effects-pack) | OwlishMedia | 142.4 MB | `57d7059fe2c0ea5f` |

### Bows, blades, steel, doors and stone

Downloaded on 2026-12-30, with the owner's OK. Nineteen packs were fetched, and all stated CC0 that day. Two virus scanners found nothing in the archives or in what was
in them. Of each original file at most six takes were kept, and three were dropped for noise. That gives 917 recordings.

| Pack | By | Kept | Size | SHA-256 |
|---|---|---|---|---|
| [100 CC0 metal and wood SFX](https://opengameart.org/content/100-cc0-metal-and-wood-sfx) | rubberduck | 81 | 2.0 MB | `be6eba63b03409ac` |
| [27 Metal Audio Samples](https://opengameart.org/content/27-metal-audio-samples-sfx) | blacklodgegames | 27 | 2.8 MB | `479e85403898c2ff` |
| [75 CC0 breaking, falling and hit SFX](https://opengameart.org/content/75-cc0-breaking-falling-hit-sfx) | rubberduck | 54 | 1.6 MB | `e6ee04d91c5f4d30` |
| [Creaky door hinge](https://opengameart.org/content/creaky-door-hinge-spooky) | w.forster | 5 | 0.8 MB | `8322ae01dd97c6cb` |
| [Door open, door close set](https://opengameart.org/content/door-open-door-close-set) | qubodup | 22 | 3.3 MB | `88502c82451a646f` |
| [Fantasy sound effects](https://opengameart.org/content/fantasy-sound-effects-tinysized-sfx) | Vehicle | 91 | 13.2 MB | `7f00e2b1dae15e68` |
| [Fantasy weapons and apparel](https://opengameart.org/content/fantasy-weapons-and-apparel-sfx-library) | Vehicle | 117 | 12.6 MB | `81cc6317f21b68f8` |
| [Medieval weapon impacts](https://opengameart.org/content/medieval-sound-effects-weapon-impacts) | Ben Jaszczak and Brian Nelson | 287 | 155.9 MB | `27a854442ecfc511`, `cdc209e2edd45110` |
| [Medieval weapon textures](https://opengameart.org/content/medieval-sound-effects-weapon-textures) | Ben Jaszczak and Brian Nelson | 208 | 176.0 MB | `b5e2b2c86d811d98`, `5181e1ea63714cd9` |
| [Metal interactions](https://opengameart.org/content/metal-interactions) | qubodup | 6 | 0.2 MB | `f9443ead6d1346d8` |
| [Scrapes](https://opengameart.org/content/scrapes) | AntumDeluge | 19 | 1.0 MB | `9598070ddd77ed99` |

Eight of the nineteen are not used. The maker of the chain winch sounds says that they are synthesized. For seven others (two of breaking bones, two of fire, steam, ice and
mechanical sounds) the page states CC0 but gives us too little about who recorded them.

## Reverb and distance

The owner sent a guide to reverb on 2026-12-24. Normal sounds already had 8 to 18 dB less reverb than sound, except those that are meant to ring, such as
thunder and spells. Places did not. Reverb over the dry sound, for steps on stone:

| Place | Before | After |
|---|---|---|
| Bathroom | +5.2 dB | -0.8 dB |
| Tunnel | +4.9 dB | -2.1 dB |
| Cave | +4.1 dB | -2.9 dB |
| Cathedral | +1.5 dB | -2.5 dB |

The low cut of what comes back moved from 90 to 180 Hz. For a creature in a cave, the share of the reverb below 250 Hz fell from 82% to 37%.

Distance spreads a blast over time. When 10% and 90% of each range has arrived, in ms:

| Sound | 40 to 160 Hz | 1.8 to 8 kHz |
|---|---|---|
| Thunder | 62 to 1750 | 61 to 765 |
| Distant thunder | 282 to 2162 | 148 to 1169 |
| Explosion | 56 to 680 | 39 to 497 |
| Distant explosion | 156 to 1636 | 99 to 682 |

## Does every kind give a full family?

Every kind was asked for eight sounds, or for three when it loops. Sounds closer than 3.5 dB are thrown away, and new ones are tried.

| Kind | Before | After |
|---|---|---|
| Alarm | 1 of 8 after 64 tries | 8 of 8 after 20: two notes, a wail, a pulsing horn or beeps |
| Explosion | More than a minute for 6, because most were thrown away | 8 of 8 after 10 |
| Thunder | 8 of 8 after 39 tries | 8 of 8 after 14: from a close crack to a distant roll |
| All other kinds | | All gave a full family |

The same check found alarms with 99.6% of their energy below 20 Hz, where nobody hears it: fast engine pulses piled up into a constant push. Now it is below 0.5%,
and alarms are 3 dB louder at the same peak limit. Slowed animal recordings had 17% there, and now have their rumble removed.

Breaking glass, punches, stone, splashes and coins are now led by recordings too, when the library has them.

Rain, fire, gravel and bubbles were made with dozens of long transforms. Adding their ticks one by one gives the same sound, within -130 dB, and takes 0.02 to 0.15 s
instead of 1.1 to 1.9 s for 13 seconds of sound. Working on six fire loops at once instead of one by one saves only about a third of the time.

## Smaller files with Pressor

[Pressor](https://github.com/siliconight/pressor) 3.13.5 was tried on 15 effects and one song, to OGG Vorbis. Since then, `daw fx export --optimize` does this.

| Measured | Result |
|---|---|
| Size | 29.8 MB became 1.8 MB, 94% smaller, with no failures |
| Length | Loops and the song exact. Footsteps and one pickup sound lost 128 samples (2.7 ms) of their silent end |
| Average level | Within 0.1 dB; rain 0.7 dB lower |
| Tone in five bands | Within 0.7 dB |
| Peaks | Up to 0.4 dB higher in the song |

Not checked: how it sounds. OGG files do not carry the loop points of our WAV files, so the folder for Godot has a setting beside each loop. In Godot 4.8 those
loops kept playing past their end, with exact lengths.

## Known limits

- The gun recordings reach full scale, so some of their peaks may have been flattened before we got them.
- All sounds are made without recordings when the library is empty; the command says so. Voices are then not convincing.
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
- Since 2026-12-27 a whole game has been played and recorded in Godot: [Godot at runtime](godot-runtime.md). It was measured, and one person compared both kinds of files by ear.

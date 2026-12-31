# CLI DAW

### Command Line Interface Digital Audio Workstation

*Invented to be used by anyone, and by any AI, through plain commands: a whole recording studio with no window to learn.*

**All of the music and sound effects for your video game, from a sentence.** CLI DAW is a small recording studio that runs on your
own Windows computer. You say what you need, in plain words, to an AI app such as Claude Desktop or in a terminal. It writes the music, plays it on
real instruments, mixes it and hands you finished files, ready for Godot.

> Make all of the sounds and music for a game about war in medieval, modern and futuristic worlds.

[![Watch the demo: one kicked door, built from 14 layers](docs/media/cli-daw-demo.jpg)](https://github.com/siliconight/cli_daw/blob/main/docs/media/cli-daw-demo.mp4)

*Click to watch: 83 seconds, with sound. CLI DAW made all of the music and sounds in it, from the sentences you see. ([Download the video](https://github.com/siliconight/cli_daw/raw/main/docs/media/cli-daw-demo.mp4))*

There is no account, key or fee. It costs nothing, and once it is set up, it works without the internet. Only your AI app may need that.

**Are you an AI, or setting one up?** Start with [Using CLI DAW as an AI](docs/for-ai.md): every tool and command, sorted by what you want to do.

**[Download the newest version](https://github.com/siliconight/cli_daw/releases/latest)** for Windows 10 or 11: `CLI-DAW-0.8.0-windows.zip`, about 413 MB.

## What it is

It is not a model that generates audio. It works the way a studio does, and every step stays visible:

- **It writes notes.** A composer built from written rules decides form, harmony, melody, bass and drums, and also where to leave
  things out. The [rules](docs/sound-rules.md) are in this repository, most of them with a test beside them.
- **Real instruments play them.** Recorded pianos, strings, drums and more, and real VST3 plugins: OB-Xf, sfizz, and our own synth, VCSE.
- **It mixes them.** Levels, EQ, compression, reverb and echo on real tracks and buses, with Surge XT and Airwindows among the effects.
- **You get a project, not only a file.** A song comes as a finished master with separate stems, and as MP3, FLAC or MIDI if you like. "Softer drums, brighter melody"
  changes that and leaves the rest alone. It then measures the new audio, and tells you if a change is not really there. Every change can be undone.

Sound effects have a route of their own: footsteps, weapons, explosions, creatures, slime and gore, water, weather, engines, magic and menu sounds, in families of
variations, so that a game does not repeat the same step a hundred times. They are layered from recordings and placed in a room.

Two hundred basic game sounds come along as a fallback: clicks, coins, steps, doors, lasers, explosions, rain, magic and more. They are simple, and made by
CLI DAW's own synthesizer. They fill the gaps of a prototype, or stand in when the recordings are missing. For anything that matters, ask for the sound: recordings are better.

## What makes it different

You can already type a sentence into a website and get an AI-generated song. CLI DAW also starts from a sentence, but what happens after that is
different. The sites are not all alike, so the middle column says what is common, not what is true of each one.

| | Websites that generate music | CLI DAW | What that brings you |
|---|---|---|---|
| **How the music is made** | An AI model generates the audio | It writes notes, and recorded instruments and synths play them. Recordings come first | You can see and change every part of the song |
| **Changing something** | Often by generating again, or by splitting the finished audio into parts | "Softer drums" changes the drums and leaves the notes and the other parts alone | You keep what you liked, and any change can be undone |
| **What you get** | A song. Stems and MIDI often depend on the plan | A master, separate stems and a project you can edit, and MIDI when you ask. Nothing is held back for a paid plan | You, or a musician you hire, can go on in any DAW |
| **What it learned from** | A lot of existing music, and there are lawsuits about it | [Nobody's art](#not-trained-on-anyones-art). It works by written rules, without machine learning | Nobody's songs were used to make yours |
| **Rights** | Commercial use often needs a paid plan | [Yours to sell](#rights-what-you-make-is-yours-to-release), without royalties or credit. A sheet lists every recording used | You can show where each sound came from |
| **Cost and place** | An account, credits or a subscription, on their servers | Free, on your own computer, without an account | Nothing to run out of, and it keeps working if a service shuts down |
| **For a game** | Songs, one at a time | Music, effects and backgrounds from one sentence, with loops, variations, studio file names and a Godot player | A complete first set that belongs together, [played in Godot](docs/evidence/godot-runtime.md) to prove it |
| **Your taste** | Mostly described again in each request | [Remembered as rules](#make-it-your-own) that you can read, change and delete | New work starts closer to what you like |

It also measures its own work: clipping, covered melodies, holes and clicks in a loop. What can be put right safely is, and the rest is told to you.

**Pick a website instead** if you want a song with sung words, or a finished track within a minute. CLI DAW does not sing, a song takes several minutes,
and quality still varies: see [where it stands](#where-it-stands).

## Make it your own

CLI DAW arrives with a taste of its own: that of the person who built it, turned into rules. Yours goes on top. Say once what you like, and everything new follows it:

```powershell
daw taste "softer drums, less reverb"
daw taste "wider guitars" --for metal
daw taste "darker, crunchy" --effects --for footsteps
daw taste --set instruments=recorded --set speed=slow
daw taste
```

The last line shows your rules. With an AI app, just say it: *"I always want softer drums."*

- **Three layers, in this order:** the defaults of CLI DAW, then your taste, then what you ask for right now. A request for loud drums gets loud drums.
- **It learns from what you do.** Change three different songs the same way, and it becomes a habit, at half strength. You are told each time. Change two the other way, and
  the habit goes. A change that you take back does not count, and what you said yourself is never overruled.
- **It stays yours.** Your taste is one readable file, `My Taste.json`, in the folder with your songs. Updates and uninstalling leave it alone. Copy it to another computer to bring it along.
- **You can always go back.** `daw taste --forget drums` drops one part, `daw taste --back-to-default` drops everything. The old file is kept beside the new one.

### Bring your own sounds

Your songs and effects can use your own files. Put them into **My Samples**, in the folder with your songs (`Documents\CLI DAW\My Samples`), under what is true for them:

| Folder | For | What the rights sheet says |
|---|---|---|
| `Made by me` | What you recorded or made | Yours, because you said so |
| `Free for everyone (CC0)` | What its maker gave to everybody | CC0, because you said so |
| `Bought or not sure` | Everything else, such as a sample pack you bought | NOT CLEAR, because only its terms can tell |
| `No AI` (from the next version on) | Bought sounds that no AI app may use. Only the window below uses them | NOT CLEAR, and that no AI took part |

- **Name them plainly**, such as `dog bark.wav`, and ask as always: *"a dog barking in a cave"*. Your recordings are picked first where the words fit. Those from `Bought or not sure` wait until you say *"using my sounds"*.
- **Effects** can be WAV or FLAC. **Instruments for songs** can be SFZ or Decent Sampler libraries, or a folder of single notes such as `Kalimba C4.wav`.
- `daw samples` shows what was found, and why a file was left out.

**Your files are your responsibility.** CLI DAW cannot control which files you add. It cannot know who owns them or whether you may use them, and it does not scan for viruses. What it does: it
never uploads them, only reads the originals, never runs anything in them, refuses damaged files, and lists each one on the rights sheet with what you said about it. An AI app that you connect can see their names,
but CLI DAW never sends it the sound.

**Bought sounds and AI training.** Many makers forbid training AI on their sounds. CLI DAW trains nothing, but it cannot control your AI app: do not upload bought files to a chat, and
switch off training in the app's privacy settings. CLI DAW reminds you when bought sounds are used.

No AI model is trained, no music by others is used, and nothing leaves your computer. These are rules that you can read, change and delete.

### Without an AI app

CLI DAW has no AI in it: written rules choose the notes and the recordings, layer them and mix them. An AI app is only one way to tell it what you want, and you never need one.
From the next version on, **CLI DAW** in the Start menu opens a window that does everything an AI app can ask for:

<img src="docs/media/window.png" width="620" alt="The window of CLI DAW with eight finished sword sounds">

| Tab | What you do there |
|---|---|
| **Sound effects** | Type `4 doors kicked in`, press a button such as *Swords*, or pick from lists. Or build a sound from parts |
| **Songs** | Describe the scene, or choose mood, speed and instruments. Get WAV, MP3, OGG, FLAC, MIDI or stems |
| **Whole game** | One sentence gives a list of all music and sounds. Leave out what you do not need, and let it work. You can stop at any time |
| **My work** | Listen, change something in plain words, undo, export |
| **My taste** | Rules that everything new follows, such as *softer drums* |

It works without the internet, once the instruments for songs are there.

**Bought sounds that no AI may use** go on the shelf `No AI`. Only this window uses them, when you tick *Use my bought sounds*. CLI DAW never offers those files, or what was made with them, to an AI app: the
results are in a folder of their own, `Made by Hand`. It cannot stop an AI app that you allow to read any file on your computer, so do not give one access to your CLI DAW folder. Whether a maker's terms allow what
you do is still between you and them.

## A studio without a window

A digital audio workstation (DAW) is the program that music is made in. Most are built around a window: you draw notes, turn knobs, and
someone has to sit in front of it. CLI DAW is *headless*. It has the same things inside (tracks, instruments, buses, effects, automation,
undo), but everything is done with commands. That opens up work that is slow or awkward by hand:

- **Ask for a result, not a hundred clicks.** One sentence writes, plays, mixes and exports a song. Name a place, such as a circus or a jungle, and its own instruments play. "Softer drums" is one command.
- **Make many things at once.** A game's whole soundtrack and its effects are one job. It can be stopped, and goes on where it was.
- **Let an AI do the work.** An AI app cannot easily use a window full of knobs, but it can use commands with plain words and clear answers.
- **Put it in a script.** Make ten versions overnight, or build a game's audio together with the game. `--json` gives any answer in a form that programs can read.
- **Nothing gets lost.** Every change is saved as a version, and you can compare and go back.

What it does not replace: playing an instrument live, recording a singer, or shaping one detail by ear with your hand on a fader. For that, export the
stems and MIDI, and open them in the DAW you like.

### Four ways to use it

**1. With an AI app.** The installer connects it to Claude Desktop, or run `daw connect`. Then talk: *"Make a sad piano theme for the
ending. Now slower, with less reverb. Send me an MP3."* The AI picks the commands and tells you how far they are. It cannot hear, so you
stay the judge.

**2. In its own window, without any AI.** From the next version on, see [Without an AI app](#without-an-ai-app).

**3. In a terminal, without any AI.** Open **CLI DAW in a terminal** in the Start menu (up to 0.8.0 it is called **CLI DAW**) and type. No AI model is involved: the words are read by rules on your own computer.

```powershell
daw song "a tavern dance" --project "Tavern"
daw change "Tavern" "softer drums, brighter melody"
daw take-back "Tavern"
```

**4. Without writing a sentence.** `daw settings` lists every choice, for people who would rather pick:

```powershell
daw song --set mood=sad --set speed=slow --set tone=dark
daw make --set kind=footsteps --set material=gravel --set weight=heavy
```

### What it can do

[The full list](docs/capabilities.md) has every scene, place, style, period, instrument and kind of effect, and is written from the program itself. You can also describe a
sound with other senses: *smoky*, *velvety*, *rusty*, *golden*, or with a time: *the 1920s*.

### Which command for which job

| You want | Command |
|---|---|
| A song | `daw song "tense battle music in a snowy fortress"` |
| Sound effects | `daw make "8 heavy footsteps on gravel"` |
| Every new song and sound to follow your taste | `daw taste "softer drums"` |
| 200 simple sounds to fall back on | `daw fx basics` |
| All audio of a game | `daw game "a war game in medieval, modern and futuristic worlds" --name "My Game"` shows the plan, then `daw game "My Game" --go-on` makes it |
| Something different about it | `daw change "Tavern" "faster, less reverb"` |
| The last change undone | `daw take-back "Tavern"` |
| Another file type | `daw export "Tavern" mp3` |
| To know how far it is | `daw progress --watch` |
| To see what you have | `daw library` |
| To build a song by hand | `daw init`, `daw track`, `daw note`, `daw effect` and more: [Projects](docs/projects.md) |

Many at once, as a script:

```powershell
foreach ($place in "forest", "cave", "harbor") { daw song "calm music in a $place" --project "Calm $place" --export mp3 }
```

### See how far it is

A song takes minutes, so the terminal shows a bar that moves with the real work, and the time that is left:

```
[##############----------]  58%  Balancing the levels. 1:02 so far, about 1 minute left
```

For a game it also says which piece it is at. `daw progress` shows the same in a second window, also for what an AI app is making. The time is an
estimate that learns from earlier runs on your computer.

### Choose the file type

Everything is saved as a 24-bit WAV. Add `--export` for more, and join several with commas:

| Type | Good for |
|---|---|
| `wav` | Games and everything else. Always made |
| `mp3` | Sending a song to someone. Not for loops: MP3 adds a short silence |
| `flac` | Keeping or selling it: the same sound as the WAV, in a smaller file |
| `wav16` | CDs and older programs |
| `ogg` | Small files for games that loop cleanly. Pressor, which makes them, is built in. It needs [FFmpeg](https://ffmpeg.org), which the installer can add for you (109 MB) |
| `stems` | Mixing it yourself: each group of instruments as its own WAV |
| `midi` | Opening the notes in another music program |

```powershell
daw song "a tavern dance" --export mp3,midi
daw export "Tavern" flac
daw export --usual wav,mp3
```

The last one sets what you get from then on. A whole game has its own fixed set of files, sorted for Godot.

### Smaller files for your game, if you want them

Audio is often one of the largest parts of a game. A minute of stereo WAV, as CLI DAW saves it, is about 17 MB, so an hour of music is about 1 GB
before the first texture. That is a longer download, more storage on the player's device, and slower builds and uploads for you.

[Pressor](https://github.com/siliconight/pressor) comes with CLI DAW and turns finished files into small OGG files. We measured:

| | WAV | With Pressor |
|---|---|---|
| A song of 72 seconds | 20.7 MB | 1.1 MB |
| Ten sound effects | 10.8 MB | 0.7 MB |
| A whole game, 12 songs and 103 sounds: the files | 274 MB | 18 MB |
| The same audio inside the finished Godot game | 37 MB | 19 MB |

Godot makes WAV files smaller itself when it builds a game, so there the player's download shrinks by half, not to a fifteenth. We played that whole game
in two versions of Godot and recorded it: every loop, song and sound worked with the small files ([the proof](docs/evidence/godot-runtime.md)).

The song's level stayed within 0.03 dB and its length is exact, so loops still fit. OGG does leave something out to get this small. In a blind comparison of 15 clips, one listener heard no difference in 11 and preferred the WAV in 4, three of them music. So listen before you ship.

| Pick it when | Skip it when |
|---|---|
| The game is to be downloaded, or runs on a phone or in a browser | You are still working on the sound, or will edit it further |
| It has a lot of music, or many variations of its effects | Your engine compresses audio itself when it builds the game. Give it the WAV: compressing twice sounds worse. Godot does not compress OGG files again |

**It is your choice each time, and nothing is lost.** Pressor writes copies, and your projects always keep the WAV files.

| | With small files | Without |
|---|---|---|
| A song or sounds | `daw export "Tavern" ogg` | Do nothing: WAV is what you get |
| Everything new | `daw export --usual wav,ogg` | `daw export --usual wav,stems` |
| A whole game | Usual, once FFmpeg is there | `daw game "My Game" --go-on --files wav` |

For a game you can change your mind with `--files small` or `--files wav`: the folder is made again, and the songs are not. With an AI app, just say
*"make the files small"* or *"keep them as WAV"*. Pressor needs FFmpeg: tick it in the installer, or run `daw small-files` later.

### How the files of a game are named

Every file says what it is, even without its folder:

> `Category_Source_Action_Details_World_Variation`, such as `SFX_Sword_Swing_Medieval_01`

| Starts with | What it is | Example |
|---|---|---|
| `SFX` | An effect | `SFX_Gun_Fire_Distant_Modern_02` |
| `FOL` | Footsteps, clothing, handling | `FOL_Footstep_Walk_Gravel_Modern_04` |
| `AMB` | A background | `AMB_Medieval_Wind_Loop_01` |
| `MUS` | Music | `MUS_Medieval_Combat_Loop_01` |
| `UI` | Menus and messages | `UI_Menu_Confirm_01` |
| `VO` | Voices | `VO_Person_Shout_Horror_01` |

- `01`, `02` and so on are variations of the same sound, so that a repeated step or shot does not wear out.
- `Loop` is only on files that repeat.
- Each game folder has an `assets.json` that lists every file, how to play it and where its rights are written down.

This is for new games. An older one keeps its names until you ask, so nothing in it breaks. **[All the rules, and how to change an older game](docs/package.md#how-the-files-are-named)**

## Where it stands

**This is not a mature app.** It is young, and it will get better with more rounds of listening and fixing. What that means today:

- Quality varies. Some songs and effects are ready to use, others are a good sketch. Ask for another version, or change a part.
- So far, one person has judged most of the sound. Tests can measure loudness, tuning and timing, but not whether music moves anyone.
- It needs 64-bit Windows, and the installer is not signed yet, so Windows may warn about an unknown publisher.
- Some things are thin or missing, such as recordings of certain animals and voices.
- A song takes several minutes to make.

What it already is: **a great starting point** that gives your game a full set of music and sounds, played by real instruments and
properly mixed, today. If something sounds wrong, [tell us](https://github.com/siliconight/cli_daw/issues). A note about one song usually becomes a rule for all of them.

## Not trained on anyone's art

The composer, the sound effects and the taste are **not trained on existing human art**. There is no machine learning in CLI DAW, and no songs for it to learn from. It works by rules:
technique and style that belong to everyone, such as how a chord leads to the next or how a drummer leaves space, written down so that anyone can read them.

- No artist, song, film or game is a model for it, and a request to sound like somebody is not followed.
- New melodies are compared with a few old tunes, only to stay away from them.
- What you make is never collected or used to teach anything to anybody.

[The principle in full](docs/principles.md), with its guardrails, the tests that watch over it, and what we cannot promise.

## Rights: what you make is yours to release

You may use what you make in games, films and other products, also commercially, **without royalties and without credit** to us or to anyone else.

- **CC0 or our own, nothing else.** Songs and effects use only recordings and presets whose makers put them under
  [CC0](https://creativecommons.org/publicdomain/zero/1.0/), and sounds that we made ourselves. CC0 means that the maker gives up their
  rights as far as the law allows. What was not plainly CC0 was left out.
- **A rights sheet with every version.** `RIGHTS.txt` lists each recording in it, who made it, its license and where it came from.
- **Proof is kept.** For each source of the effects, [proof.json](src/cli_daw/packs/proof.json) holds what its page says and who made the
  recordings. We keep dated copies of the license pages, and a script reports any page that changed.
- **We say what we do not know.** For some recordings the page states CC0, but not who recorded each file. [The rights page](docs/rights.md)
  gives the numbers.
- **Melodies are new, and are compared** with your own earlier songs and a small set of known tunes. No such check can promise that a melody
  resembles nothing in the world.

If you add plugins, presets or recordings of your own, their terms apply to what you make with them. The program itself is under
[Apache-2.0](LICENSE); parts by others are in [third-party notices](THIRD_PARTY_NOTICES.md). This is our reading of the licenses, not legal advice.

## Start

1. [Download the ZIP file](https://github.com/siliconight/cli_daw/releases/latest) and unpack it. The download page shows how to check your copy.
2. Double-click **Install CLI DAW**. It first shows what your computer already has, such as Godot, and then leads through the license and your choices.
   Sound effects work right away. Songs need one more download, "Add more sounds": clean, free-to-use instruments and synth
   sounds that add variety to your CLI DAW library (about 5.4 GB). For small OGG files in games, tick FFmpeg as well (109 MB). CLI DAW only goes online for these two downloads, and only if you choose them.
3. Ask your AI app:

> Use CLI DAW to make sword clashes and bow shots for a fight in a cave.

> Use CLI DAW to make a quiet village theme that feels like home, with piano.

Everything it makes is in `Documents\CLI DAW`, one folder for each project. More: [what it can and cannot do](docs/package.md), and
[the guide for AI apps](docs/for-ai.md), for any app that speaks MCP.

## What is where

| Folder | Holds |
|---|---|
| `src/cli_daw` | The program. `fx/` makes sound effects, `studio.py` and `mcp.py` are what users and AI apps reach |
| `engine` | The audio engine and our synth, in C++ |
| `packaging`, `scripts` | What goes into the ZIP file, and the tools that build and try it |
| `tests` | Tests; `tests/integration` needs real plugins |
| `docs` | Plans, guides and evidence |
| `examples` | Small songs written as code |

No generated audio, plugins or recordings are kept here.

## Build it yourself

You need 64-bit Windows, Git, Python 3.12+, CMake 3.25+ and the Visual Studio 2022
C++ build tools.

```powershell
python -m pip install -e ".[dev]"
python scripts/dev.py all
$env:CLI_DAW_BIN = "$PWD\.work\build\bin"
```

This downloads the pinned VST3 SDK, builds the engine and runs every test. To keep
large files on another drive, set `CLI_DAW_WORK` to a folder there first; the `bin`
folder is then under that folder's `build`.

`python scripts/tidy.py` lists scratch work that nobody needs any more, and `--remove` deletes what tests and trials left in the work folder.
A test keeps leftovers out of the repository.

## Use while developing

```powershell
daw setup
daw doctor
daw plugins inspect "Surge XT"
daw render-test --plugin "Surge XT" --midi examples/chords.mid --out chords.wav
```

`daw setup` shows what it will download and asks you to accept each license. Add
`--patch FILE.fxp` to `render-test` to choose a Surge XT sound, or use `--plugin sfizz --sfz FILE.sfz`
to play a sampled instrument if you have installed sfizz. Add `--json` to any command
for machine-readable output. To use a plugin you installed yourself, run
`daw plugins scan`, then `daw plugins approve PATH`.

To have a song written for you, see [Composing](docs/composing.md). To build one yourself, see
[Projects](docs/projects.md).

For sound effects, see [the FX route](docs/fx-plan.md):

```powershell
daw fx new my-game "heavy footsteps on gravel" --count 12
```

**Plugins are programs.** Scanning only lists them. A plugin runs after you approve it,
and only while its files still match what you approved. By default it cannot reach your
files, the network or other programs.
[What this does and does not protect against](docs/plugin-confinement.md).

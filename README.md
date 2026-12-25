# CLI DAW

**All of the music and sound effects for your video game, from a sentence.** CLI DAW is a small recording studio that runs on your
own Windows computer. You say what you need, in plain words, to an AI app such as Claude Desktop or in a terminal. It writes the music, plays it on
real instruments, mixes it and hands you finished files, ready for Godot.

> Make all of the sounds and music for a game about war in medieval, modern and futuristic worlds.

There is no account, key or fee. It costs nothing, and once it is set up, it works without the internet. Only your AI app may need that.

**[Download the newest version](https://github.com/siliconight/cli_daw/releases/latest)** for Windows 10 or 11: `CLI-DAW-0.3.0-windows.zip`, about 338 MB.

## What it is

It is not a model that generates audio. It works the way a studio does, and every step stays visible:

- **It writes notes.** A composer built from written rules decides form, harmony, melody, bass and drums, and also where to leave
  things out. The [rules](docs/sound-rules.md) are in this repository, most of them with a test beside them.
- **Real instruments play them.** Recorded pianos, strings, drums and more, and real VST3 plugins: OB-Xf, sfizz, and our own synth, VCSE.
- **It mixes them.** Levels, EQ, compression, reverb and echo on real tracks and buses, with Surge XT and Airwindows among the effects.
- **You get a project, not only a file.** A song comes as a master, a mix, separate stems and MIDI. "Softer drums, brighter melody"
  changes that and leaves the rest alone. Every change can be undone.

Sound effects have a route of their own: footsteps, weapons, explosions, creatures, water, weather, engines, magic and menu sounds, in families of
variations, so that a game does not repeat the same step a hundred times. They are layered from recordings and placed in a room.

## Why we think it is worth having

- **Sound is what small games run out of time for.** A whole game's audio needs a composer, a sound designer and a mixer. This gives
  you a complete first set that belongs together: the songs of a world share a melody idea and a home note, and the levels match.
- **Much AI-made audio is flat, dull and all one flavor.** That is our starting belief, and working against it is the reason for this project. Real
  recordings, layers, playing with dynamics, space and different palettes are how we go about it.
- **You can keep working on it.** Stems, MIDI and an editable project mean that you, or a musician you hire, can take over at any point.
- **You know where every sound came from.** See [rights](#rights-what-you-make-is-yours-to-release).

## Where it stands

**This is not a mature app.** It is young, and it will get better with more rounds of listening and fixing. What that means today:

- Quality varies. Some songs and effects are ready to use, others are a good sketch. Ask for another version, or change a part.
- So far, one person has judged most of the sound. Tests can measure loudness, tuning and timing, but not whether music moves anyone.
- It needs 64-bit Windows, and the installer is not signed yet, so Windows may warn about an unknown publisher.
- Some things are thin or missing, such as recordings of certain animals and voices.
- A song takes several minutes to make.

What it already is: **a great starting point** that gives your game a full set of music and sounds, played by real instruments and
properly mixed, today. If something sounds wrong, [tell us](https://github.com/siliconight/cli_daw/issues). A note about one song usually becomes a rule for all of them.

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
   sounds that add variety to your CLI DAW library (about 4.6 GB). That is the only time CLI DAW goes online, and only if you choose it.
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

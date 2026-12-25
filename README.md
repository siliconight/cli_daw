# CLI DAW

A command-line recording studio for Windows. The goal: describe a piece of music in
plain language and get a real, editable multitrack project, performed by real VST3
instruments and exported as a master, mix, stems and MIDI.

**Status: in development.** It makes sound effects and songs. It comes as one ZIP file with a double-click installer, and
any AI app that speaks MCP can use it, such as Claude Desktop. Songs need one more download, "Add music". See the
[execution plan](docs/PLAN.md) for progress.

It runs on your own computer. There is no account, key or fee. What you make with it is yours.

## For users

**[Download the newest version](https://github.com/siliconight/cli_daw/releases/latest)** for Windows 10 or 11: the file `CLI-DAW-0.3.0-windows.zip`, about 338 MB.

Unpack the ZIP file and double-click **Install CLI DAW**. It is not signed yet, so Windows may warn about an unknown publisher; the
download page shows how to check your copy. A window shows what your computer already has, such as Godot, and leads
through the license, your choices and the installation. Then ask your AI app:

> Use CLI DAW to make sword clashes and bow shots for a fight in a cave.

or for a whole game at once:

> Make all of the sounds and music for a game about war in medieval, modern and futuristic worlds.

Everything it makes is in `Documents\CLI DAW`, one folder for each project, and every version comes with a `RIGHTS.txt` that
lists each recording in it, who made it, its license and where it came from. [What it can and cannot do](docs/package.md),
[the guide for AI apps](docs/for-ai.md).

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

## Build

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

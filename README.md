# CLI DAW

A command-line recording studio for Windows. The goal: describe a piece of music in
plain language and get a real, editable multitrack project, performed by real VST3
instruments and exported as a master, mix, stems and MIDI.

**Status: in development.** Sound effects for games are packaged: one ZIP file, one double-click, and any AI app
that speaks MCP can use it, such as Claude Desktop. Songs work too, but still need the setup under "Use while developing". See the
[execution plan](docs/PLAN.md) for progress.

It runs on your own computer. There is no account, key or fee. What you make with it is yours.

## For users

Unpack the ZIP file, double-click **Install CLI DAW**, and say yes when it offers to connect your AI app. Then ask the app:

> Use CLI DAW to make sword clashes and bow shots for a fight in a cave.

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

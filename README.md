# CLI DAW

A command-line recording studio for Windows. The goal: describe a piece of music in
plain language and get a real, editable multitrack project, performed by real VST3
instruments and exported as a master, mix, stems and MIDI.

**Status: Phase 3 of 5 done, in development.** Today it can write, perform and mix whole songs, and make
sound effects for games. There is no installer yet. See the [execution plan](docs/PLAN.md) for progress.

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

## Use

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

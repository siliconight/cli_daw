# CLI DAW

A command-line recording studio for Windows. The goal: describe a piece of music in
plain language and get a real, editable multitrack project, performed by real VST3
instruments and exported as a master, mix, stems and MIDI.

**Status: Phase 1 of 5, in development.** Today it can find VST3 plugins, inspect the
ones you approve, and render a MIDI file through an instrument and effects to a WAV.
There is no installer yet. See the [execution plan](docs/PLAN.md) for progress.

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
daw doctor
daw plugins scan
daw plugins approve "C:\Program Files\Common Files\VST3\Example.vst3"
daw plugins inspect "Example"
daw render-test --plugin "Example" --midi song.mid --out song.wav
```

Add `--json` to any command for machine-readable output.

**Plugins are programs.** Scanning only lists them. A plugin runs after you approve it,
in a separate process, and only while its files still match what you approved. That
process has your normal user access; it is not a security sandbox. Approve only
plugins you trust.

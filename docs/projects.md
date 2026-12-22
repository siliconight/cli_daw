# Projects

A project is a folder. `project.json` holds the current song and `history/` holds every
earlier version. Commands save a new version each time, so any change can be undone.

```powershell
daw init midnight --bpm 64 --bars 48 --key "D minor"
daw track add midnight pad --plugin "Surge XT" --patch "Warm Pad.fxp"
daw clip midnight pad chords.mid --bar 1 --origin user-authored
daw bus add midnight space
daw effect midnight space --plugin "Surge XT Effects" --param 887087884=0.3666667 --param 720135347=1
daw send midnight pad space --level -10
daw preview midnight --bars 1:4
daw bounce midnight --stems --midi
```

| To | Use |
|---|---|
| See what is in it | `inspect`, `history`, `provenance` |
| Edit notes | `note transpose`, `quantize`, `set`, `add`, `delete` |
| Mix | `track set`, `bus set`, `send`, `effect`, `automate` |
| Arrange sections and loops | `arrange --spec FILE`, `loop define` |
| Protect or go back | `lock`, `unlock`, `undo`, `redo`, `recover`, `backup` |
| Edit the song as text | Copy `project.json`, edit the copy, then `apply` |

## Sounds

`--patch` starts from a sound file: `.fxp` for Surge XT, or `.h2p` for the free u-he synths
Podolski, TripleCheese, BazilleCM, ZebraCM, TyrellN6 and Zebralette3. Each preset works only
in the synth it was made for. Install and approve the synths yourself first.

```powershell
daw track add midnight lead --plugin TyrellN6 --patch "PWM Lead.h2p" --origin approved-library
```

[undertow.py](../examples/undertow.py) builds a whole song from these six synths.

## A channel strip

If you have approved Airwindows Consolidated, choose its effects by name. This is a smooth
compressor, a tube preamp and a broad EQ, in the order a classic vocal strip uses:

```powershell
daw effect midnight pad --airwindows VariMu:intensity=0.1
daw effect midnight pad --airwindows Tube2:input=1,tube=1
daw effect midnight pad --airwindows Baxandall2:treble=0.58
daw track set midnight pad --trim 8 --gain -20
```

Or add the standard drive, EQ and width for a role in one step. The best results come from
two or three layered tracks that share one bus:

```powershell
daw bus add midnight pads
daw track set midnight pad --output pads
daw channel midnight pads --role pad
daw pump midnight pads --follow kick --depth 8
```

Roles are `pad`, `lead`, `keys`, `bass`, `texture`, `kick`, `snare` and `hats`. `pump` ducks
the volume on every kick, or on every beat without `--follow`. Remove it with `--off`.

Settings run from 0 to 1. The preamps stay clean until they are driven, so raise `--trim`,
then lower `--gain` to bring the level back. Compare at equal loudness, because louder
always seems better.

## Rules worth knowing

- Audio flows from tracks to buses to `master`. `mix.wav` is what reaches the master bus
  before its effects and fader. Each stem is one track or bus feeding the master, taken
  from the same render, so stems add up to `mix.wav`.
- Panning turns the far side down. It never boosts the near side.
- Gain automation is added to the fader. Pan automation replaces the pan setting.
- Muting a track also silences its sends.
- A song ends exactly on its last bar. `daw set midnight --tail 4` adds four seconds.
- Exports go to a new folder in `renders/` and never replace earlier ones.
- Imported material needs an `--origin`. Material you may only listen to cannot be used.

The full format is in [project.schema.json](../src/cli_daw/schemas/project.schema.json).
Try the [example piece](../examples/midnight.py).

# Performance

Measured on 2026-12-24 with `python scripts/footprint.py -- COMMAND` on one Windows 10 computer with 16 logical processors and 16 GB of memory.
One run each, so read small differences as noise.

## The same battle song, before and after

| | Before, whole processor | After, light mode (default) |
|---|---|---|
| Whole command | 134 s | 78 s |
| In the audio engine | 115 s | 49 s |
| One render of the full song | 20.9 s | 10.1 s |

## Memory

| | Before | After |
|---|---|---|
| `daw words`, a command that only prints | 561 MB | 56 MB |
| A set of battle effects | 923 MB | 335 MB |
| The server while it waits for a request | not measured | 51 MB, no processor time in 8 s |

## What changed

- **Light by default.** `daw power` chooses between light (half of the processors, below-normal priority) and full. Windows hands both limits on to the
  confined programs that hold the plugins, so they count for everything.
- **The engine counts the processors it may use**, not those that exist, and gives each thread a fixed share of the tracks.
- **Plugins that share nothing play side by side.** sfizz stays in one line, because its copies share their random choices.
- **The math library starts one thread instead of sixteen.** The rest only reserved memory.
- **Working folders of killed programs** are removed after a day.

## What this does to the sound

Airwindows played side by side differs from one after the other by at most -105 dB, which nobody can hear. OB-Xf starts its oscillators at random
places, so two renders of it never match exactly, with or without these changes.

## What is left

Loading plugins takes 0.3 s and is not worth more work. About 29 s of a song is Python: balancing, repair and measuring. Wind and other
moving noise takes about a second for each second of sound, nearly all of it in Fourier transforms. Pressor is the slowest step of a whole game.

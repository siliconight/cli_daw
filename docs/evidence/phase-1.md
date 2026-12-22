# Phase 1 evidence

**Gate: open.** Only the sfizz part of milestone 1.6 is left.

Recorded 2026-12-22 on Windows 10 Pro 10.0.19045, Ryzen 7 3700X, 16 GB RAM, with
VST3 SDK 3.8.1. Reproduce with `python scripts/dev.py all`. Tests marked "real" also need
Surge XT, installed with `daw bootstrap` into the work folder's `studio` folder; CI skips them.

## Results

| Requirement | Result | Test |
|---|---|---|
| Install an approved free instrument and effect, no paid license | Pass: Surge XT and Surge XT Effects 1.3.4 | `daw bootstrap plan`, `apply` |
| Changed hash, declined license, failed install leave existing files alone | Pass | `tests/test_bootstrap.py` |
| Unsafe archive paths, links and zip bombs are refused | Pass, 16 path variants | `tests/test_bootstrap.py` |
| 10 s at 48 kHz is exactly 480,000 stereo frames | Pass, fixture and real | `test_ten_seconds_is_exact`, `test_surge.py` |
| Note start and end within 1 sample | Pass, exact at 4 block sizes | `test_notes_start_and_stop_on_exact_samples` |
| Velocity and pitch respond correctly | Pass | `test_velocity_and_pitch` |
| NaN is refused, leaving no file | Pass | `test_failed_render_leaves_nothing_behind` |
| A reference effect makes a measurable, expected change | Pass: fixture gain, real reverb tail | `test_effect_changes...`, `test_reverb_adds_a_tail` |
| Effect delay is compensated | Pass, bit-identical | `test_effect_latency_is_compensated` |
| Settings survive save and reload | Pass: fixture bit-identical, real within 3 dB per band on average | `test_settings_survive...`, `test_surge.py` |
| Crash or hang is quarantined; the CLI survives | Pass | `test_crash_and_hang_are_quarantined` |
| A changed plugin is blocked | Pass | `test_changed_plugin_is_blocked_until_approved_again` |
| Malformed and oversized MIDI is refused | Pass, including 1,500 corrupted variants | `tests/test_midi.py` |
| Existing files are never replaced | Pass | `test_existing_files_are_never_replaced` |
| Confined plugin cannot reach files, network or programs | Pass | [plugin-confinement.md](../plugin-confinement.md) |
| Synth, gain and delay fixtures pass Steinberg's validator | Pass | `ctest` |
| A person confirms a valid instrument and effect sound | Pass, one listener | Listening check below |

## Listening check

On 2026-12-22 the project owner listened to both clips and reported that they sound right.
One listener, no scores, not blind.

| Clip | Sound | SHA-256 (first 16) |
|---|---|---|
| Dry | Surge XT, MKS-70 Warm Pad, `examples/chords.mid` | `3efdf51e8334d4ce` |
| With effect | The same, through Surge XT Effects, Reverb 1 | `dc63775e1829faa5` |

## Spike 1.6: loading sounds without a window

**Surge XT: works.** A `.fxp` patch is Surge's own state behind a 60-byte header, so the
engine loads it directly. Average difference over 25 frequency bands:

| Compared | Difference |
|---|---|
| Same patch rendered twice | 0.2 to 1.3 dB |
| Patch against its saved and reloaded settings | 0.3 to 1.0 dB |
| Different patches (warm pad, bright pad, bass, pluck) | 14.8 to 46.3 dB |

**Surge is not repeatable sample by sample.** Its oscillators start at random phases. So:

- Regression tests of real plugins compare the character of the sound, not exact samples.
- Stems must be captured in the same pass as the mix, as planned.
- Cached or frozen audio must be reused, never assumed to be reproducible.

**Watch the level.** The bass patch tested peaked at +1.2 dBFS on a five-note chord, so
gain staging has to measure each patch.

**sfizz: not tested yet.**

## Known limits

- The transport always reports 4/4 to plugins until meter maps arrive in 2.3.
- MIDI program changes, polyphonic aftertouch and SysEx are ignored with a warning.
- Plugins need a stereo main input and output.
- 24-bit output is rounded, not dithered.
- The publisher's digital signature is not checked at approval.
- The pack manifest is an unsigned development version. The publisher lists no checksum
  for Surge XT, so the pinned one is ours. It detects later changes; it does not prove
  the first download was genuine.
- Tested on the development PC, not on a freshly installed Windows.

# Phase 1 evidence

**Gate: open.** Milestones 1.1 to 1.4 are done. No third-party plugin has been tested yet.

Recorded 2026-12-22 on Windows 10 Pro 10.0.19045, Ryzen 7 3700X, 16 GB RAM, with
VST3 SDK 3.8.1. Everything here uses our own fixture plugins. Reproduce it with
`python scripts/dev.py all`.

| Requirement | Result | Test |
|---|---|---|
| 10 s at 48 kHz is exactly 480,000 stereo frames | Pass | `test_ten_seconds_is_exact` |
| Note start and end within 1 sample | Pass, exact at 4 block sizes | `test_notes_start_and_stop_on_exact_samples` |
| Velocity and pitch respond correctly | Pass | `test_velocity_and_pitch` |
| NaN is refused, leaving no file | Pass | `test_failed_render_leaves_nothing_behind` |
| An effect changes the signal by the expected amount | Pass | `test_effect_changes_the_sound_by_the_expected_amount` |
| Effect delay is compensated | Pass, bit-identical | `test_effect_latency_is_compensated` |
| Settings survive save and reload | Pass, bit-identical | `test_settings_survive_save_and_reload` |
| Crash or hang is quarantined; the CLI survives | Pass | `test_crash_and_hang_are_quarantined` |
| A changed plugin is blocked | Pass | `test_changed_plugin_is_blocked_until_approved_again` |
| Malformed and oversized MIDI is refused | Pass, including 1,500 corrupted variants | `tests/test_midi.py` |
| Existing files are never replaced | Pass | `test_existing_files_are_never_replaced` |
| Synth, gain and delay fixtures pass Steinberg's validator | Pass | `ctest` |

## Still open

- Bootstrap: hash mismatch, declined license, unsafe archive (1.5)
- Loading sounds without a window (1.6)
- Process confinement (1.7). The worker has a timeout and a cleaned environment, but
  keeps the user's normal file and network access.
- Real instrument and effect, state reload with a real plugin, and human listening (1.8)

## Known limits

- The transport always reports 4/4 to plugins until meter maps arrive in 2.3.
- MIDI program changes, polyphonic aftertouch and SysEx are ignored with a warning.
- Plugins need a stereo main input and output.
- 24-bit output is rounded, not dithered.
- The publisher's digital signature is not checked at approval yet.

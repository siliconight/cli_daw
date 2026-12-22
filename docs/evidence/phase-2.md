# Phase 2 evidence

**Gate: closed.** Every automated check passes, and the project owner listened to "Midnight"
on 2026-12-22 and said that it holds together. One listener, no scores, not blind. The
file was `midnight-phase-2.wav`, SHA-256 starting `fd9c3e27a712a7ae`.

Recorded 2026-12-22 on Windows 10 Pro 10.0.19045, Ryzen 7 3700X, 16 GB RAM. Reproduce with
`python scripts/dev.py all`. Tests in `tests/integration` need Surge XT and sfizz; CI skips them.

## The gate piece

"Midnight" is an original 48-bar piece in D minor at 64 BPM. `examples/midnight.py` holds
every note. Six Surge XT instruments and one audio track share a Surge reverb.

| Requirement | Result |
|---|---|
| 48 bars at 64 BPM is exactly 180 s | Pass, 8,640,000 frames at 48 kHz |
| At least 3 instruments and a shared effect return | Pass, 6 instruments and one audio track; 5 tracks feed one return |
| Stems add up to the mix, residual at or below -90 dBFS | Pass, -167 dBFS |
| Peak level of the master | -5.6 dBFS, nothing clipped |
| Export time with 8 stems | About 25 s for 3 minutes of audio |
| A person finds it musically valid | Pass, one listener |

## Results

| Requirement | Result | Test |
|---|---|---|
| Killed while saving, at each of 4 steps, keeps the last version | Pass | `test_killed_while_saving...` |
| Full disk keeps the last version | Pass, simulated error | `test_full_disk...` |
| Paths and links cannot leave the project | Pass, 9 path variants and a junction | `test_paths_cannot_leave...`, `test_links_inside...` |
| Stale and simultaneous saves are refused | Pass | `test_stale_and_concurrent...` |
| Damaged project or history is detected; older versions can be restored | Pass | `test_damaged_...` |
| A backup is complete and independent | Pass | `test_backup_...` |
| Editing one clip leaves everything else identical, and undo restores it | Pass | `test_editing_one_clip...` |
| Invalid songs and circular routing are refused before rendering | Pass, 14 variants, checked again in the engine | `test_invalid_songs...`, `test_audio_cannot_run...` |
| No drift over 48 bars, or 1,000 tempo changes | Pass, exact | `test_no_drift...`, `engine_tests` |
| Parallel paths line up through inserts, returns and nested buses | Pass, same sample | `test_parallel_paths...` |
| Fader, pan, mute, solo and sends act as expected | Pass | `test_faders...`, `test_pre_fader...` |
| Automation does not depend on block size and follows delayed audio | Pass, bit-identical at 3 block sizes | `test_automation_follows...` |
| A section preview equals the same bars of the full song | Pass, bit-identical with fixtures | `test_preview_matches...` |
| Arranged clips and loops land on exact samples | Pass | `test_arrangement_lands...`, `test_loop_range...` |
| Material of unknown or reference-only origin is refused | Pass | `test_material_without_rights...` |
| A failed export leaves nothing behind and earlier ones untouched | Pass | `test_failed_export...` |
| MIDI export keeps tempo, meter, section names, notes and controllers | Pass | `test_midi_export` |

## Found along the way

Choosing a reverb type in Surge XT Effects resets its other settings, so a "fully wet" value
sent together with the type was lost. The engine now applies starting settings one at a
time, in the order written, before the song begins.

## Known limits

- A preview renders from the start of the song and keeps only the chosen bars. That is exact
  but not faster for late bars. Caching comes in Phase 4.
- Projects cannot use sfizz yet, because sampled instruments need an approved library
  folder. That comes with the sound pack in 3.5.
- Fades between notes and clips use straight lines, and imported audio must already match
  the project's sample rate.
- Levels in "Midnight" were set by hand from measurements. Automatic mixing is Phase 4.
- Undo can step past a lock, because a lock is itself part of the history.
- Peak level is sample peak, not true peak. Loudness metering is Phase 4.

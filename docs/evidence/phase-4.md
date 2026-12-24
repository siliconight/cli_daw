# Evidence: Phase 4, production quality

Measured on the reference PC on 2026-12-24. **The phase is not finished**, and nobody has listened to a repaired mix yet.

| Milestone | Status | What was measured | Open |
|---|---|---|---|
| 4.1 Playback | Built | 3 minutes and 15 seconds of live instruments without a gap, see below | Hearing it. It ran in silence |
| 4.2 Meters | Built | The generated test signals below | Nothing |
| 4.3 Sidechain | Not started | | No plugin without an account is known to support it |
| 4.4 Mix repair | Built | A seeded song that clips and hides its melody is fixed with faders only: notes, sounds, effects and arrangement stay equal, locked parts stay put, and one undo brings the old mix back. A finished song without these faults is left alone | Before and after, by ear |
| 4.5 Live session | Not started | Playing some bars works | Looping live, jumping, comparing and trying sounds |
| 4.6 Cache and freeze | Built | See below | Freezing a song that loops without a gap is refused |
| 4.7 Loop cutting | Built | Exact sample count, no step at the seam, and the right tempo after ten repeats, on made drum patterns | Real recordings, and ten repeats by ear |
| 4.8 Reports and reuse | Built | See below | Tempo is checked on made patterns only |
| 4.9 Gate | Open | | Listening |

## Playback

Sound goes to the device through miniaudio 0.11.26 and Windows' own audio. The worker that hosts the plugins plays it, inside the same confinement as an
export. It works a little ahead: two seconds by default.

| Check | Result |
|---|---|
| A 3:15 song with 8 plugins, played live to a real headset at zero volume, 512 frames at a time | No gaps |
| The same song as a finished file, with only 0.1 seconds ready | No gaps |
| A file, compared with what the device was given | Equal to every sample after a 10 ms soft start, also from one repeat to the next |
| A song played live, compared with its export | Equal |
| Stopping | Fades out in 30 ms and ends by itself. Ctrl+C does this too |

The headset paused for 0.17 seconds just after it started, twice out of two. So playing now begins with 0.3 seconds of silence, and the music starts after that.

These tests run in CI with a device that makes no sound but keeps real time. A device that is unplugged while playing ends with a message; that has not been
tried with a real one.

## Meters

Signals are generated from the descriptions in EBU Tech 3341 and 3342. The official recorded programmes in those sets are not used.

| Meter | Cases | Allowed error |
|---|---|---|
| Average loudness | A tone at 44.1, 48 and 96 kHz, and four with quiet passages | 0.1 LU |
| Short-term and momentary loudness | One each | 0.1 LU |
| Loudness range | Four | 1 LU |
| True peak | Twelve at -6 dBTP and four at +3 dBTP | +0.2 and -0.4 dB |

## Export time

One 130 second song with 13 instruments:

| Export | Time |
|---|---|
| First | 82 s |
| Again, nothing changed | 1.5 s |
| Seven instruments frozen | 43 s |

An export is used again only when the song, its files, the plugins, the engine and the options are the same, and every exported file still has its
checksum. A test damages a file and sees it rendered again.

**A frozen instrument matches the live one**, compared part by part. There is one exception, and it is not a fault of freezing. Some recorded
instruments hold several takes of a note and pick one by chance. All of them in a song appear to draw from the same row of random numbers, so freezing one
can change which takes the others get. The double bass did this; alone in a song, its frozen and live versions are identical.

## Finding a reused recording

A gunshot was hidden at half level in ten finished pieces of our own, and 28 recordings were looked for.

- It was found in all ten, at the right moment. The weakest case had 27 matching points.
- Recordings that were not there reached 18 points at most. The limit is 22.
- The limit was chosen from these same ten pieces, so expect some mistakes on other material.

A copy at another speed or pitch is not found, and a clean result is not proof that a song is original.

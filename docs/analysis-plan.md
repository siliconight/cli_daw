# Audio analysis: evidence for changes

Requested by the project owner, 2026-12-26, with a design document of its own. The composer and the AI that drives it cannot hear. So far that gap
is filled by averages over a whole song and by scripts that are written once and thrown away. This gives CLI DAW one calibrated way to say what is in
a render, where, and what a change did to it.

Three rules carry the design. Numbers are the authority, and pictures only help to look. What a number means to a listener stays a guess until people
confirm it. There is no single score for quality: a brighter attack never hides a new overload.

## What exists

| Asked for | Today | Gap |
|---|---|---|
| Loudness, true peak | `meter.py`, checked against EBU test signals that we generate ourselves | Not compared with an independent meter, so reports must not call it certified |
| Band energy, width | `meter.py`: five bands over a whole file | No time axis, no calibrated units, no levels per channel |
| Onsets, tempo | `measure.py` | Enough for a start |
| Renders with stems | `bounce` keeps each one in a folder of its own, tied to a revision | Reports have to name the render, the tap and the hash of each file |
| Before and after | `revise`, with undo | The two versions are never compared |

## Where it stands

A1 to A6 are built (2026-12-26): `analysis.py` measures, `evidence.py` writes and compares reports, `revise.prove` uses them, and `picture.py` draws an overview.
Pictures of single attacks belong to A7, which is open. Three choices differ from the
design document:

- The second implementation in A1 is the transform written out as a plain sum, in the tests. SciPy turned out not to be needed for that.
- Comparing is `daw analyze PROJECT --render NEW --against OLD`, so one command holds everything.
- Two versions are compared by loudness **without** the gate of the standard. The gate leaves quiet passages out. A quiet verse that gets a little louder then
  starts to count, and the louder version seems to be 2 dB softer. A test with a known answer showed it. The loudness for delivery keeps the gate.

**It is also used while creating** (2026-12-26): `quality.py` runs on every new song and every take of a sound effect. It only looks for faults that can be measured. A rest that was written is
told apart from a part that fails to sound, so a heavy riff with holes in it passes. The 200 basic sounds are left alone, because a person has judged each of them.

## Steps

Each step ends with something usable. The order puts correct numbers first and pictures later.

| # | Builds | Done when |
|---|---|---|
| A1 | Calibrated samples and spectra: peak, RMS, DC, silence, overload, power per Hz in three resolutions, level and stereo values per band | Generated signals with known answers pass: sines, DC, Nyquist, noise, impulse, L = R and L = −R, silence, invalid values. Whole files and chunks agree. A second implementation agrees |
| A2 | `daw analyze PROJECT`: a report for the master, a stem, a section or a range, bound to one render. Values have units, a range and a status, and may say "not enough signal" | The report never changes the project. A changed file, a cancel or a full disk never leaves a report that looks complete |
| A3 | `daw analyze compare`: two renders, raw and at equal loudness, with a list of what changed and what got worse | A louder copy shows no change of tone. A new overload is reported even if everything else got better |
| A4 | Evidence for the AI over MCP: a short summary with the measured facts, then details on request | It stays under a fixed size, and each statement names the values behind it |
| A5 | `revise` checks its own work: did the bass get louder, and did anything else break? At most two corrections, inside the locks | Tested on songs with a known fault |
| A6 | Pictures: overview, attack, tone, stereo | Drawn from the same numbers, with fixed scales |
| A7 | Single notes: rise time, decay, pitch, harmonics, slow movement | It declines when notes overlap or are too short |
| Later | Live meters, listening tests with several people, models that name what they hear | After the offline numbers are trusted |

## Choices

- **In the program we have.** NumPy does all of it. SciPy serves only as the second opinion in tests, so the package does not grow.
- **Light by default.** One worker. Details are only computed for the range that was asked for. The targets of the design (10 seconds for a quick look at a song
  of three minutes, 30 for the standard one) are goals until they are measured.
- **Small on disk.** Summaries are kept and full spectra are not, because they can be made again from the render.
- **First users are ourselves.** The checks for a new sound, such as the buzz of a bass or the gaps in a guitar riff, move from single scripts into A1 to A3.

## Needs a person

- Whether a described change is what a listener hears. The design asks for at least 100 pairs and three listeners before such a claim is made.
- An independent loudness meter, if the values are ever to be called certified.

# Third-party components

Exact versions and hashes are pinned in `deps.json` and `pyproject.toml`.

| Component | Version | License | Used for | Distributed |
|---|---|---|---|---|
| Steinberg VST3 SDK | 3.8.1 | MIT | Plugin hosting, test plugins | Compiled into the engine |
| nlohmann/json | 3.12.0 | MIT | Engine messages | Compiled into the engine |
| miniaudio | 0.11.26 | Public domain (Unlicense) or MIT-0 | Playing sound | Compiled into the engine |
| Mido | 1.3.3 | MIT | Reading and writing MIDI files | Python dependency |
| pytest, pytest-xdist | 9.2.0, 3.8.0 | MIT | Tests | No |
| jsonschema | 4.26.0 | MIT | Checking projects | Python dependency |
| NumPy | 2.5.5 | BSD-3-Clause | Audio import and stem checks | Python dependency |
| Pressor | 3.13.5 | MIT, in `src/cli_daw/pressor/LICENSE` | Small OGG files | In this repository, unchanged: the files it needs to run |

Downloaded only when the user ticks it in the installer, or with `daw small-files`. It is a program of its own, and is not part of CLI DAW:

| Program | Version | License | Used for | Distributed |
|---|---|---|---|---|
| FFmpeg, built by gyan.dev | 8.1.1 essentials | GPL-3.0-or-later | Small OGG files | No |

Downloaded only when the user asks, with `daw recorded install`:

| Content | Version | License | Used for | Distributed |
|---|---|---|---|---|
| VSCO 2 Community Edition, Versilian Studios | commit 6dd651d | CC0-1.0 | Recorded instruments | No |
| Versilian Community Sample Library, Versilian Studios | commit dfcf4a4 | CC0-1.0 | Recorded instruments | No |
| Upright Piano KW, FreePats | commit 570f6c6 | CC0-1.0 | Recorded instruments | No |
| Shinyguitar, D. Smolken, Karoryfer Samples | commit 57243cc | CC0-1.0 | Archtop guitar | No |
| Steel guitar of the Discord SFZ GM Bank, Jeff Learman | commit 7a9c478 | CC0-1.0, stated in the instrument's own file | Steel guitar | No |
| Spanish classical guitar, FreePats | commit 6f4eb1b | CC0-1.0 | Nylon guitar | No |
| Ganjo, itsclipping | commit ccff5cd | CC0-1.0 | Guitar banjo | No |
| Pastabass, spacecoyote and D. Smolken, Karoryfer Samples | commit 90135cd | CC0-1.0 | Electric bass, flatwound | No |
| Growlybass, Karoryfer Samples | commit 4f48326 | CC0-1.0 | Electric bass, roundwound | No |
| Emilyguitar, D. Smolken, Karoryfer Samples | commit b4920dc | CC0-1.0 | Electric guitar, solid body | No |
| Black And Green Guitars, Brian Wood and Karoryfer Samples | commit b3b3249 | CC0-1.0 | Electric guitar, hollow body | No |
| Big Rusty Drums, Karoryfer Samples | commit f07ce00 | CC0-1.0 | Rock kick, snare, hi-hat, toms and cymbals | No |
| Cithara Barbarica, D. Smolken, Karoryfer Samples | commit a47c10d | CC0-1.0 | Medieval lyre | No |
| Bagpipe in G, Gilles Sadowski, FreePats | commit 496f2f6 | CC0-1.0 | Bagpipe and its drones | No |

The other recorded instruments, all CC0-1.0, are listed with their makers and commits in `src/cli_daw/recorded/pack.json`. The six guitars, the two basses, the lyre, the bagpipe and the zither play from
SFZ maps of our own (`src/cli_daw/recorded/maps`), which hold tuning and volume but no recordings.

VST is a trademark of Steinberg Media Technologies GmbH.

No third-party plugins, presets or samples are included in this repository.

The package for users also carries two unchanged plugins of other makers, as separate files with their licenses beside them:

| Plugin | Version | License | Source |
|---|---|---|---|
| Airwindows Consolidated | 2026-12-20 | GPL-3.0 | [complete source of this build](https://github.com/baconpaul/airwin2rack/tree/5f121f31dff3d8a47d3def65b463ca46ff270e3e) |
| sfizz | 1.2.3 | BSD-2-Clause | [release 1.2.3](https://github.com/sfztools/sfizz-ui/releases/tag/1.2.3) |

The package for users also contains Python (PSF-2.0, with the licenses in its `LICENSE.txt`), the libraries that NumPy and
jsonschema need (listed in the package's `LIBRARIES.txt`, each with its license), and CC0-1.0 recordings (listed with their makers
in `recordings/RIGHTS.txt`).

# Rights to the default sounds

Songs made with CLI DAW must be free to sell, without royalties and without credit. This page records why each
default source allows that. It is our reading of the licenses, not legal advice.

| Source | Songs | Effects inside a game or film | Sold as a sound pack | Evidence |
|---|---|---|---|---|
| VSCO 2 CE, VCSL, Upright Piano KW | Yes | Yes | Yes | CC0-1.0 |
| Surge XT | Yes | Yes | Yes, by our reading | [Its FAQ](https://surge-synthesizer.github.io/faq): what you make may be sold and licensed. The license of the factory wavetables is not stated separately |
| OB-Xf | Yes | Yes | Yes | Open source synth. Each patch names its own license; only those marked CC0 are used (620 of the 621 it comes with) |
| TyrellN6 | Yes | Likely, to be confirmed | **No** | Its license allows profit from "the music you create with it", and forbids "any sort of sample libraries or the likes" made from its sounds |
| Podolski, ZebraCM | Yes, by our reading | To be confirmed | To be confirmed | Their license allows use "for any purposes" that its rules do not exclude. Music is not named |
| Zebralette 3 | **Held back** | Held back | Held back | Its license file speaks of purchase and registration, although the synth is free |
| Airwindows, sfizz | Yes | Yes | Yes | Open source effects and player. They add no sounds of their own |

The TyrellN6 rule is most likely aimed at people who record the synth and sell the notes as their own one-shots.
An effect that plays inside a finished game is a different thing. The wording is broad, though, and an exported
effect can end up in a pack, so the FX route waits for the maker's answer.

To do: ask u-he to confirm Zebralette 3, Podolski and ZebraCM, for music and for game sound effects. Until
then, the FX route uses none of the u-he synths.

## Songs from the package are CC0 only

`daw song` and the AI tools choose only sounds with a CC0 license, and our own instruments once they are approved. That leaves out Surge XT's
presets, whose makers allow commercial music but do not call them CC0. The download and its list of sounds hold nothing else, and a test keeps it so.
`daw compose` can also use other synths and presets that a user has added.

On 2026-12-24 we dropped what was not plainly CC0: the jRhodes3d (CC-BY for its samples), the steel drum (Unlicense), and 57 recordings for effects from
five pages that say CC0 but not who made the recordings.

## Proof

[proof.json](../src/cli_daw/packs/proof.json) says, for each source of the effects, who made it and what its page says about that. Of the 2,008
recordings, 1,426 have the maker's own statement or permission behind them. For 361 more, the page states CC0 and does not say in so many words who recorded
them; `proof.json` says for each what we do know. The other 221 are foley and nature by deadrobotmusic, cut from 128 files whose Freesound pages all state CC0; the maker
writes "all cc0 license" on their profile, but does not say of each file who recorded it. We left out their loops, voices, and everything named as sampled. We looked at that maker's public record on 2026-12-24: years of published work, thousands of downloads, and we found no dispute. The rights
sheets repeat this. `python scripts/license_proof.py FOLDER` keeps dated copies of every license page and reports any that changed. Run it
before each release. On 2026-12-24, every page said what we rely on.

## The 200 basic sounds

They hold no recording at all. `fx/patch.py`, a synthesizer of our own, plays them from the numbers in `fx/basics.py`, so nobody else has a say in them.
Their ideas are common sound design practice: a click is a short tone with a little noise, a step is a thud with grit. Users may use, change and sell them
with their work, without credit.

## Considered, not used yet

| Source | What we know | Still open |
|---|---|---|
| BBC Symphony Orchestra Discover (Spitfire) | Free with an account, VST3. [Spitfire says](https://support.spitfireaudio.com/en/articles/11815239-are-spitfire-audio-sample-libraries-royalty-free-and-can-i-use-them-on-commercial-recordings) recordings made with its libraries are royalty free, also commercially | Its [license](https://www.spitfireaudio.com/en-us/pages/spitfire-audio-end-user-license-agreement), read 2026-12-22: your own original music, mixed with other sounds, is allowed, and no credit is asked for. Games are not named. Training AI on the sounds is forbidden; music written by software is not mentioned. It forbids sharing the instruments, any use outside a piece of music, so no sound effects, and use "in relation to" competing products that are sold. One person, two computers. **An extra that a user may install, never a default** |
| LABS (Splice INSTRUMENT) | Original packs are free with an account. [The terms](https://splice.com/terms) allow commercial music, games and film | They forbid passing presets on alone as sound effects or samples, so it does not suit the FX route. The license lasts as long as the account |
| Water Sounds (99Sounds) | Free, and royalty free in songs, games and films, as far as search results show. Its pages do not open for our tools | Passing the sounds on inside another library is not allowed, by the same results. Our package does exactly that, so it cannot come with them |
| Chosic | A site that collects free audio | Its pages do not open for our tools, so license and maker are unknown to us |
| Vital | Free version, VST3. [Its license](https://vital.audio/eula) allows commercial music without asking, and also samples for commercial packs | Its presets and wavetables may not be passed on. The download seems to need an account |
| Nils' K1v | Free, VST3, plays the sounds of a 1988 Kawai K1 | It contains the original factory sounds, and who may license those is unclear. Not for defaults |
| SlickEQ, Kolin (master effects) | Free downloads. Kolin was compared with our own bus compressor at the same loudness | Neither states terms for commercial use, as far as we found. Optional only |
| Decent Samples free libraries | [Its license](https://www.decentsamples.com/decent-samples-end-user-license-agreement/) allows any music, commercial too, and asks for no credit | Samples may not be passed on alone, and must be combined with another sound, so a train or a wave may not be used alone as an effect. Each download asks for an email address. Some are by other makers, who may add terms inside the download. `daw recorded add` reads them |
| PaulXStretch (Sonosaurus) | Free, open source (GPL-3.0), VST3. Stretches a sound into a long texture | Whether its plugin works in offline rendering. The method is also simple to write ourselves |
| Hysteresis (Glitchmachines) | Free glitch delay, VST3 | No terms on its page. The download goes through a shop cart |
| MH Thump (Metric Halo) | Free, VST3. Adds a low tone under drums | No terms on its page. The download needs a mailing list sign-up |

"Free to release" covers the sounds. Whether a melody resembles another work is a separate question, and the
originality check answers only part of it.

## Added flavors

All are CC0, checked in each project's own license file. `daw recorded install`
fetches them without an account. Each one was played through sfizz and measured.

| Wanted | What was added |
|---|---|
| Bells, metal, deep hits, odd effects | More of VCSL: tubular bells, gong, anvil, brake drum, cowbells, bell tree, cymbals, a third bass drum, didgeridoo, loud organ, and others |
| Broken or old piano | freepats/old-piano-FB, a honky-tonk player piano |
| Marxophone | sfzinstruments/hungarian_zither |
| Chord organ | sfzinstruments/karoryfer.caveman-cosmonaut, a transistor organ |
| Dark drums | sfzinstruments/karoryfer.gogodze-phu-vol-i, bobobo drums from Ghana |
| Voices | sfzinstruments/legato_vocal_tutorial (one sung vowel), karoryfer.272-merry-orks (growls), freepats/synth-pad-choir |
| Vintage drum machine | freepats/synthesizer-percussion, an imitation |
| Warm small colors | freepats/hang-D-minor, freepats/button-accordion-HN |
| Acoustic guitars | sfzinstruments/karoryfer.shinyguitar (an archtop, its microphone recordings only), the steel guitar of sfzinstruments/Discord-SFZ-GM-Bank, freepats/spanish-classical-guitar, sfzinstruments/ganjo (a guitar banjo) |
| Electric basses | sfzinstruments/karoryfer.pastabass (a Squier Bass VI with flatwound strings, played with fingers), sfzinstruments/karoryfer.growlybass (a Squier Jazz Bass with roundwound strings) |
| Electric guitars | sfzinstruments/karoryfer.emilyguitar (a solid body with flatwound strings), sfzinstruments/karoryfer.black-and-green-guitars (the hollow one of its two guitars) |
| Rock drums | sfzinstruments/karoryfer.big-rusty-drums (a full kit; we use its stick strokes, not its brushes and mallets) |
| Old folk instruments | sfzinstruments/cithara-barbarica (a medieval lyre), freepats/bagpipe (melody pipe and two drones) |

The maps that say which recording sounds for which key are ours where the maker's own did not fit. `python scripts/instrument_maps.py FOLDER`
measures the recordings of the acoustic and electric guitars, the basses, the lyre, the bagpipe and the zither, and writes those maps. It never changes a recording.

The Discord bank mixes licenses, so only this one instrument is taken from it. Its file names the maker, Jeff Learman, and CC0.

Left out: the psaltery (its files are in the wrong place in that version of VCSL) and the small gong (partly MP3).
Also left out: a plucked tagelharpa (CC0, sfzinstruments/Karoryfer.HorsePulse). Its pitch drifts by more than half a semitone within a note.
Not found with terms that allow sharing: real church bells, a marxophone, a tape piano, recordings of the classic drum machines.
The G-Town Church project states no license in its repository, so it is left out.

[Signature Sounds](https://signaturesounds.org) offers about 150 free packs. Its license file says CC0, and that the files may
be redistributed without credit. The packs go through a shop, so setup cannot fetch them directly: we would have to
host a copy. Packs with recognizable speech, prayer or broadcasts need care, because other people may hold rights in them. Nothing from it is used yet.

## Files that a user adds

What a user puts into `My Samples` is outside everything above. CLI DAW cannot know who owns such a file, and does not guess: the folder it lies in is the user's own statement, and the rights sheet repeats it as that.

| Folder | Written down as | Used | On the sheet |
|---|---|---|---|
| `Made by me` | Yours | Where the words fit | Clear, with "You said so" and "Nobody has checked it" |
| `Free for everyone (CC0)` | CC0-1.0 | Where the words fit | The same |
| `Bought or not sure`, or loose in `My Samples` | Terms of its maker | Only when the request says "using my sounds" | NOT CLEAR |
| `No AI` | Terms of its maker | Only by a person in the window of CLI DAW, when they tick it. No command and no AI app can use it or see its names, see `by_hand.py` | NOT CLEAR, and that no AI took part |

- The files stay on the computer, the originals are only read, and no link is followed. Only sound is read, never a program.
- They are never part of a CLI DAW download: `scripts/package.py` leaves them out.
- When a file is taken out, new sounds no longer use it. What was made with it keeps working and keeps its entry on the sheet.
- The same notice is in the folder's `READ ME FIRST.txt` and in `daw samples`. It is a plain notice, not legal advice.

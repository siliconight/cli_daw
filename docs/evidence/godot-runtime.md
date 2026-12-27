# Do the small files work in a running Godot game?

Measured on 2026-12-27, on one Windows PC. Yes, after the two repairs below. Version 0.7.1 has them, and 0.7.0 does not.

One whole game (three worlds, 12 songs, 103 sounds) was packed twice: as small files made by Pressor, and as WAV files. Each became a Godot game that played
everything through `game_audio.gd`, as a developer would. A script inside the game recorded what Godot put out, and that was compared with the original WAV files.
The game ran in Godot 4.8 as a packed game, and in Godot 4.6.2 as a finished Windows program (`game.exe`, release template).

| Largest difference from the original | Small files | WAV files |
|---|---|---|
| Files that play | 115 of 115 | 115 of 115 |
| Loops that go on, and sounds that stop | 21 of 21, 94 of 94 | 21 of 21, 94 of 94 |
| Length | 0.004 ms | 0 ms |
| Start | 0.11 ms late | 0.11 ms late |
| Level, songs | 0.05 dB | 0.01 dB |
| Level, sounds | 0.7 dB | 0.7 dB |
| Tone in five bands, songs and sounds over a second | 0.9 dB | 1.3 dB |
| Dip where a song repeats | 0.8 dB, for 5 ms | 0.1 dB |
| Click where a song repeats | None | None |
| From battle to calm music | After 1.791 s; a bar is 1.791 s | At once, not on the bar |
| Errors and warnings while it was built and played | 0 | 0 |

| Cost | Small files | WAV files |
|---|---|---|
| The files | 18.1 MB | 274.4 MB |
| Inside the finished game | 18.7 MB | 37.1 MB |
| Work for one sound, at most | 0.4% of one processor core | 0.7% |

Godot compresses WAV files itself when it builds a game, so the finished game shrinks by half. The big saving is in the project and its uploads.
The work was timed while other programs ran, so it is rough. In the quieter of the two runs a small file cost up to 0.33%, and a WAV file up to 0.15%.

## What the proof found in 0.7.0

- **Alarms and shields played once instead of going on**, as small files. The game took one loop setting for a whole set of sounds. Now each file says it for itself.
- **A song could stop at its end**, as a WAV file, when its level needed no change. Here it was the medieval battle. Finished songs that loop now say so in the file.
- **WAV music does not change on the bar.** Such a file cannot tell Godot its tempo. The guide in the folder says so now.

The same script, run on the folders of 0.7.0, reports the first two. A game made with 0.7.0 is repaired by packing it again with a newer version: `daw game "My Game" --go-on`.

One alarm of the 115 stays a WAV file: its small copy was 128 samples too long for a loop, so the check refused it. Both kinds work side by side.

## How it sounds

One person compared 15 clips on 2026-12-27 without knowing which was which: the small file as it came out of the finished game, and the original WAV.
They could switch between the two while a clip played.

| Pick | Clips |
|---|---|
| No difference | 11: two songs, two places where a loop repeats, and seven of the eight effects |
| The WAV sounds better | 4: modern battle, menu music, the place where the medieval battle repeats, menu sounds |
| The small file sounds better | 0 |

Their verdict: acceptable. All four picks went to the WAV and three of them are music, so a careful listener can hear a small loss there. It is one person and one try for each clip.
Who wants the last bit of quality in the music can keep it as WAV: `daw game "My Game" --go-on --files wav`.

## Not proven

- How it sounds to more people, and on other speakers.
- Phones, browsers, Linux and Mac, and other versions of Godot.
- A real sound card. Godot ran without one, at 44,100 Hz.
- Places in a 2D or 3D world. All sounds were played without a position.

## Again with studio names

Later that day the same game was packed with its [new file names](../package.md#how-the-files-are-named), and the whole proof was run again in both versions, with the same result.

## Do it again

```powershell
python scripts/prove_godot.py SMALL_FOLDER WAV_FOLDER GODOT.exe NEW_FOLDER --templates TEMPLATES
```

The folders are those that `daw game "My Game" --go-on --files small` and `--files wav` make. It takes about three minutes, plays nothing aloud,
leaves Godot's own settings alone, and ends with an error if anything is wrong.

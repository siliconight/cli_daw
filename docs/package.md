# The package for users

`python scripts/package.py --recordings FOLDER --plugins FOLDER` builds one ZIP file with the program, its own Python, the audio engine, two small
free plugins and the CC0 recordings. It downloads nothing. The 200 basic sounds come from `python scripts/basic_sounds.py`, which makes them from the program's own tables and presses them with
Pressor; run it again after a change to `fx/basics.py`. `python scripts/try_package.py PACKAGE.zip NEW_FOLDER` installs it in an empty user profile, uses it
through its MCP server, updates it and removes it. CI does the same on every push, without recordings, in a bare Windows
container with no Python or developer tools. That container cannot start the audio engine, so songs are only tested on normal Windows.

## Installing

Double-click **Install CLI DAW**. A window leads through it, on Windows 10 and 11:

1. **Welcome**: what the installer changes, where, and what it does not do.
2. **What your computer has**: Windows, disk space, an older CLI DAW, instruments, AI apps, and which versions of Godot are here. Only what is
   missing is brought. If something stands in the way, it says so before anything is changed.
3. **License**: the full text, and a box to accept it.
4. **Your choices**: which AI apps to connect, whether to download more sounds now, and whether to add FFmpeg for small game files. Both downloads are off
   until you choose them, and show their source and license.
5. **Installing**: each step, a progress bar and, for music, how many gigabytes are done. Cancel works at any time; a stopped download goes on later.
6. **Ready**: the first sentence to try, with a button to copy it.

In a terminal, `"Install CLI DAW.cmd" --quiet` installs without a window and without questions, and `--check` only
looks at the computer and changes nothing. Later, `daw doctor` gives the same answers.

The look reads names of files, the version that a program carries inside it, and a few of Windows' own lists. It starts no program that it
finds, sends nothing, and may miss a Godot in an unusual folder. Godot itself is never downloaded or changed: the page links to its maker.

## What the installer changes

| Place | What |
|---|---|
| `%LOCALAPPDATA%\Programs\CLI DAW` | The program. An update replaces it whole; a failed one leaves the old copy |
| `Documents\CLI DAW` | Your sounds. Never removed or replaced |
| Start menu, "CLI DAW" | Seven shortcuts. "CLI DAW" opens the window, see `window.py` |
| Settings of AI apps | One entry, `cli-daw`, only when you agree. A copy of the old file is kept beside it |

It needs no administrator rights. Every file is compared with a list made when the package was built. That finds damage; it does
not prove who built the package. The ZIP is not signed yet, so compare its SHA-256 with the one you were given.

## What an AI app can do with it

Make, change, export, undo and stop sounds and songs, see how far they are, list projects, and read what words are understood. That is all. A request is only ever read as the
description of a sound, so text that is hidden in a web page or file cannot make it do anything else. The tests try this: with
hostile requests, no program is started, no connection is opened, and nothing is written outside the library and the settings folder.

- No tool takes a path, a command or an address, and none can delete or replace a finished file.
- A project name becomes one plain folder name. Links to other places are refused.
- One request makes at most 60 sounds and 15 minutes.
- The server is a local program that the AI app starts. It opens no port.

It cannot protect you from other tools that you give to the same AI app.

## How much of your computer it uses

By default, little: at most half of the processor, and only what other programs leave over, so a game or a browser stays quick. If you want
the fastest results, allow it with `daw power full`; `daw power light` goes back. While it waits for a request, it uses no processor time and about 50 MB
of memory. [Measurements](evidence/performance.md).

## A whole game at once

> Make me all of the sounds and music for a video game where you are at war in a medieval, modern and futuristic environment.

`daw game` or an AI app turns this into a plan first: menu, victory and defeat music, and for each world battle, exploring and faction
music, a set of effects and background sounds. Victory and defeat are one phrase with a landing, 12 to 25 seconds long. You can leave pieces out. Songs take a few minutes each. It can be stopped, and goes on where it was.

The result is one folder, `Documents\CLI DAW\Games\<name>`, made for Godot 4: copy the newest version's folder into your project, and
`game_audio.gd` plays everything by name. Battle and exploring music of a world share a melody idea and a home note, and change at the next bar. With
[FFmpeg](https://ffmpeg.org), which the installer or `daw small-files` can add, the files are small `.ogg` files; otherwise they are WAV files. `--files wav` keeps them at full size, and
`daw game "My Game" --go-on --files small` changes that later, without making anything again.

### How the files are named

New games use names that tell what a file is without its folder, as studios do:

| File | What it is |
|---|---|
| `SFX_Sword_Swing_Medieval_01` | An effect: the source, what happens, the world, the variation |
| `FOL_Footstep_Walk_Gravel_Modern_04` | Footsteps, clothing and handling, with the material |
| `AMB_Medieval_Wind_Loop_01` | A background. `Loop` is only on files that repeat |
| `MUS_Medieval_Combat_Loop_01`, `MUS_Victory_Stinger_01` | Music that repeats, and music that ends |
| `UI_Menu_Confirm_02` | Menu sounds |
| `VO_Person_Shout_Horror_01` | Voices without words |

Optional parts stand in this order: material, details, intensity, distance, world, `Loop`. Every finished name is checked, and no two may be the same.
`assets.json` in the folder lists each file with an id that stays when the file is made again or renamed, its parts, its tempo, how to play it, its SHA-256 and its rights sheet.

**Your code does not change.** `GameAudio.sound("medieval", "whoosh_sword")` works with both sorts of names. Games planned before there was a choice keep their old names
(`medieval_whoosh_sword_01`), so that nothing in your scenes breaks. To change one, run `daw game "My Game" --go-on --names standard`, replace the whole folder, and
point any scene that uses a single file at its new name; `simpleName` in `assets.json` is the old one. `--names simple` goes back.

Two limits: a door is called `Door_Use`, because our door sounds do not say whether it opens or closes, and a sound that no table knows keeps its own words.
Sound projects outside a game keep their short names, which you use to change them.

## Picking instead of writing

Nobody has to write a prompt. `daw settings` lists every choice, and `--json` gives the same list as a JSON schema for a form or a script:

```
daw song --set mood=sad --set speed=slow --set tone=dark
daw make --set kind=footsteps --set material=gravel --set weight=heavy
```

## When something goes wrong

- **All or nothing.** Every request ends in a finished version, or the project is as it was before, also when the program is killed or the disk is full.
  A note in the settings folder says what was being done; the next start cleans up after it.
- **Repair CLI DAW** (`daw fix`) checks the program's files, every project and every downloaded instrument. A damaged project goes back to its
  newest readable state. Finished files are never touched. What must be downloaded again is left to you.
- **Report a problem** (`daw report`) writes a text file into your CLI DAW folder, without names, project names or requests. It is sent to nobody.
- Downloads wait and try again when the connection drops. Files that an antivirus or backup program holds open are waited for.

## Projects from other people

A shared project can claim anything about itself, so the program remembers on your computer which projects it saved here. For all others:

- The rights sheet of a song says NOT CHECKED. Recordings in an effects project count as clear only when your own library knows exactly the same ones.
- A plugin that you allowed to run without protection refuses such a project, until you run `daw trust PROJECT`.
- Its texts are shortened and marked as a stranger's words before an AI app sees them.
- Its size is checked before anything is played, so that a small file cannot fill the memory.

## Songs

"Add more sounds" in the installer or the Start menu (`daw music` in a terminal) downloads Surge XT, OB-Xf and the recorded instruments from their makers, about 5.4 GB, after showing
what CC0 means, every source and its license. Each file is compared with a SHA-256 from our review, and every file on the list was virus-scanned (see [the record](evidence/downloads.json), made by `scripts/check_downloads.py` before a release). It can be stopped and continued. The plugins run confined, without
access to your files or the network ([details](plugin-confinement.md)). An AI app cannot start this download.

Songs made this way use only sounds that are CC0: the recordings, and the presets for OB-Xf that their makers marked CC0. Surge XT's own presets are left
out; Surge XT only adds reverb and echo. No u-he synth is included.

## What it costs

Nothing. The AI app has its own plan and limits. Claude Desktop can start local MCP servers. The regular ChatGPT connectors are
documented for online servers only, so they cannot use this one directly.

# Not trained on anyone's art

This is a core rule of CLI DAW, and no feature may break it: **the composer, the sound effects and the taste are not trained on existing human art.**
They are made of technique and style that belong to everyone, written down as rules that anyone can read.

## What is inside

| Part | What it is | What it is not |
|---|---|---|
| The composer | Rules and dice: scales, chords, rhythms, how a hand lies on a string, when a drummer leaves space | A model trained on songs. No song, score or recording was fed to it |
| The sound effects | Recipes that layer recordings and our own synthesis | A model trained on sounds |
| The default taste | Choices of the project owner by ear, turned into rules | A copy of an artist, a band or a hit |
| Your taste | A short list of your own wishes and of changes you made, in `My Taste.json` | Something learned from music that others made |
| Recorded instruments and sounds | Notes and noises that their makers gave to the public under CC0. They are played as instruments | Training material |

## The guardrails

1. **Nothing here learns from music.** The program has no machine learning in it, and no songs to learn from.
2. **Technique yes, works no.** How a palm mute works, what a half-time beat is, or how a fugue answers itself is common knowledge, free for all. A particular melody, riff, recording
   or sound of somebody is not, and does not go in.
3. **No names as models.** No artist, song, film, game or brand of gear is a target, in the code or in the documents. A request for "like" somebody is not followed: describe the feeling instead.
4. **New melodies are checked.** Each one is compared with eight old tunes in the public domain, and with your own earlier songs. If it is too close to an old tune, it is written again. That list is
   there only to be avoided. The composer never takes notes from it.
5. **Your work stays yours.** What you make is not collected, sent or used to teach anything to anybody.
6. **Tests watch over it.** [test_principles.py](../tests/test_principles.py) fails if a learning library, a music file of somebody else, or another use of that list ever comes in.

## What we cannot promise

- A check against eight tunes and your own songs cannot show that a melody resembles nothing in the world.
- CLI DAW was written with the help of an AI model, and you may drive it with one. Such models were trained by their makers, on material we do not control. In CLI DAW they
  write program code and pass on your wishes. What ends up in a song comes from the rules above. If your AI writes notes by itself into a project, those notes are its own.

## For whoever works on CLI DAW

Before adding something, ask: would every musician be free to teach this to a student? If yes, write it as a rule, in your own words. If it needs somebody's recording, score or name, leave it out.

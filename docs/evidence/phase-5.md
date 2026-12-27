# Evidence: Phase 5, plain language

Measured on the reference PC on 2026-12-24. **Only the parts below exist.** They work from a list of known words, without an AI service.

| Milestone | Status | What was measured | Open |
|---|---|---|---|
| 5.1 AI planner | Not started | | Which service, its cost, and a key |
| 5.2 `compose --export` | Works for known words | "tense, dark battle music, 1 minute" gave a mixed, mastered and checked file in 2 min 17 s. The word "battle" was reported as not used; `soundtrack` knows scenes like that one | Listening |
| 5.3 `revise` | Works for known words | "Softer drums" lowers the drums by 3 dB, and every other part stays the same within 0.000001. Locked parts stop it, `--dry-run` saves nothing, and `undo` goes back | Listening |
| 5.8 Smaller copies with Pressor | Built | A song of 72 seconds: 20.7 MB became 1.1 MB, level within 0.03 dB, tone within 0.2 dB, exact length. Ten effects: 10.8 MB became 0.7 MB. In Godot 4.8, rain and an engine loop without a setting by hand, and families load | Listening. A smaller size than Pressor's own choice cannot be asked for: version 3.13.5 has no such setting, so the command reports that the size was not met |
| 5.4 Hostile words | Partly | Twelve requests such as "delete all files" or "ignore the locks" are refused and change nothing | Metadata, and the planner itself |

Tone wishes were measured on noise: "brighter" raises 6 kHz by about 3.5 dB and leaves 130 Hz alone, and repeated wishes stop near 9 dB.

A changed part also sounds different in the echo and reverb that it feeds, so `--compare` lists those too.

## Words, measured on 2026-12-26

220 typical requests for songs, 101 more that were written afterwards and not used while the words were chosen, and 214 for sound effects.

| | Before | After |
|---|---|---|
| Song requests of which nothing was understood | 105 of 220 | 0 |
| Single words that were not understood in them | 325 | 2 |
| New song requests of which nothing was understood | | 6 of 101 at first, 0 after more words were added for them |
| Effect requests without an answer | 73 of 214 | 3 |
| Effect requests refused because there is no recording | | 35 |

1,108 combinations of a place with a scene, a style or an instrument were composed with the full library of sounds, without an error. That a word is understood does not mean that the music
fits it well: that is for listening.

The thesaurus of flavors and periods has 708 words for 52 flavors and 16 periods. Each word was tried in a sentence, and all are understood. Each flavor and period was also composed as a song,
in a battle and in a jungle, 220 in all, without an error. Of 30 new requests such as "a peppery latin dance" or "wistful sepia memories", all gave something, and 7 lost one word; 3 of those words were added after that.

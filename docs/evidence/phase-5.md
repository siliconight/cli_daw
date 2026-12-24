# Evidence: Phase 5, plain language

Measured on the reference PC on 2026-12-24. **Only the parts below exist.** They work from a list of known words, without an AI service.

| Milestone | Status | What was measured | Open |
|---|---|---|---|
| 5.1 AI planner | Not started | | Which service, its cost, and a key |
| 5.2 `compose --export` | Works for known words | "tense, dark battle music, 1 minute" gave a mixed, mastered and checked file in 2 min 17 s. The word "battle" was reported as not used; `soundtrack` knows scenes like that one | Listening |
| 5.3 `revise` | Works for known words | "Softer drums" lowers the drums by 3 dB, and every other part stays the same within 0.000001. Locked parts stop it, `--dry-run` saves nothing, and `undo` goes back | Listening |
| 5.4 Hostile words | Partly | Twelve requests such as "delete all files" or "ignore the locks" are refused and change nothing | Metadata, and the planner itself |

Tone wishes were measured on noise: "brighter" raises 6 kHz by about 3.5 dB and leaves 130 Hz alone, and repeated wishes stop near 9 dB.

A changed part also sounds different in the echo and reverb that it feeds, so `--compare` lists those too.

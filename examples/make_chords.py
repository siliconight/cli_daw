"""Writes chords.mid: two original pad chords at 64 BPM, with room for the tail in 10 seconds."""

from pathlib import Path

import mido

BAR = 4 * 960
CHORDS = [(0, [50, 53, 57, 60, 64]), (BAR, [46, 53, 57, 60, 62])]  # Dm9, Bbmaj9

track = mido.MidiTrack([mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(64)),
                        mido.MetaMessage("time_signature", numerator=4, denominator=4)])
events = []
for start, pitches in CHORDS:
    for i, pitch in enumerate(pitches):
        events.append((start + i * 12, "note_on", pitch, 78 - 4 * i))
        events.append((start + BAR - 60, "note_off", pitch, 0))
now = 0
for tick, kind, pitch, velocity in sorted(events):
    track.append(mido.Message(kind, note=pitch, velocity=velocity, time=tick - now))
    now = tick
song = mido.MidiFile(ticks_per_beat=960)
song.tracks.append(track)
song.save(Path(__file__).with_name("chords.mid"))

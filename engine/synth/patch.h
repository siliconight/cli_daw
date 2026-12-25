// An instrument as numbers. This core knows nothing of VST3, Windows, files or JSON.
#pragma once
#include <cstddef>

namespace vcse {

constexpr int kModes = 6;
constexpr int kPeaks = 3;
constexpr int kGrit = 2; // noise beside the body: what touches it, and what is left over

// Noise with a filter and a shape of its own. It does not pass through the body's stages.
struct Grit {
    double level = 0, tone = 3000, wide = 1, pink = 0; // wide is the width of its band, in octaves
    double attack = 0.001, decay = 0.05, dark = 0;     // octaves that its tone falls while it fades
    double spread = 0;                                 // octaves between three bands that move apart
    double grain = 0, grainHz = 90;                    // how loose its particles are, and how many come in a second
};

struct Patch {
    // Two sources. Each has a soft and a hard form, and effort moves between them.
    double aLevel = 1, aSlope = 1, aEven = 1, aPluck = 0, aSoft = 12, aHard = 60;
    double bLevel = 0, bSlope = 1, bEven = 1, bPluck = 0, bSoft = 12, bHard = 60;
    double bRatio = 1, bCents = 0;
    // The second source can arrive later than the first, or leave earlier. No attack: it is there at once.
    double bAttack = 0, bDecay = 0.3, bSustain = 1;
    // A sine that shakes the phase of the first source: glass, metal and reeds, depending on ratio and decay.
    double fm = 0, fmRatio = 1, fmDecay = 0.3, fmSustain = 1, fmMotion = 0;
    // Where the pitch starts, in semitones from the note, and how long it takes to arrive.
    double pitchFrom = 0, pitchTime = 0.05;
    double anchor = 0; // a sine on the note itself, which no stage can thin out
    double breath = 0, breathTone = 2000;
    // What strikes: a short push whose length sets how bright it is, with some noise in it.
    double strike = 0, strikeTone = 2000, strikeNoise = 0, strikeDecay = 0.004;
    Grit contact, residue;
    double modes = 0, modeTrack = 0.5;
    double modeRatio[kModes] = {1, 2, 3, 4, 5, 6};
    double modeLevel[kModes] = {};
    double modeDecay[kModes] = {1, 1, 1, 1, 1, 1}; // seconds to fall by 60 dB at A4
    // Conditioning, first gain stage, tone filter, second gain stage.
    double lowCut = 20;
    double driveA = 0, biasA = 0, driveEffort = 0;
    double fold = 0; // the wave bends back where it is strongest: new overtones that come and go with the touch
    double cutoff = 8000, cutTrack = 0.5, cutEffort = 1, cutEnv = 0, resonance = 0.1, steep = 0;
    double driveB = 0, biasB = 0;
    double peakHz[kPeaks] = {500, 1000, 2000}, peakDb[kPeaks] = {}, peakQ[kPeaks] = {2, 2, 2};
    // Shapes over time, in seconds.
    double attack = 0.005, decay = 0.3, sustain = 0.8, release = 0.15;
    double toneAttack = 0.001, toneDecay = 0.3, toneSustain = 0.4;
    double softness = 14; // dB between the softest and the hardest note
    double vibratoHz = 5.2, vibratoCents = 0, vibratoDelay = 0.4;
    double motionHz = 0.15, motionOctaves = 0;
    double mono = 0, glide = 0, spread = 0;
    double bForce = 0; // dB that the second source steps back when a note is played softly
    // Above this frequency the second gain stage works, below it the sound stays clean. 0 sends everything through it.
    double split = 0;
    // What the instrument remembers of recent playing: its headroom shrinks and its brightness shifts, and both recover.
    double give = 0, giveTone = 0, giveRise = 0.1, giveFall = 0.3;
    double vary = 0; // small fixed differences from note to note
    // The body peaks as a moving throat: octaves they travel with pressure, how slowly, how far they follow the key,
    // how much of the direct sound passes beside them, and how strongly the first two feed each other.
    double peakMove[kPeaks] = {}, moveTime = 0.22, peakTrack = 0, dry = 1, cross = 0;
    double bodyFirst = 0; // the peaks come before the second gain stage, not after it
    double restrike = 0;  // a repeated key strikes the note that still rings, not a new one
    // What makes a note behave like a thing instead of a table that is read out.
    double drift = 0;    // cents that each source wanders by itself, slowly
    double loose = 0;    // how much one hidden touch per note changes attack, brightness, drive and length together
    double settle = 0;   // how far the wave relaxes from its hard form to its soft one as the note goes on
    double growl = 0;    // how much the tone filter gives way when it is pushed
    double wide = 0;     // two copies of the main source, one per side, that share the stages with the middle
    double wideCents = 7;
    double room = 0, roomSize = 0.35; // a small space around the instrument, and its decay in seconds
    double level = 0; // dB
};

struct Field {
    const char* name;
    double Patch::* value;
    double low, high;
};
struct GritField {
    const char* name;
    Grit Patch::* layer;
    double Grit::* value;
    double low, high;
};
struct ListField {
    const char* name;
    size_t offset;
    int count;
    double low, high;
};
extern const Field kFields[];
extern const int kFieldCount;
extern const GritField kGrits[];
extern const int kGritCount;
extern const ListField kLists[];
extern const int kListCount;

/// Brings every value into its range. NaN becomes the default.
Patch bounded(const Patch& patch);

} // namespace vcse

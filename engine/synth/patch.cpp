#include "patch.h"
#include <algorithm>
#include <cmath>
#include <cstddef>

namespace vcse {

#define F(name, low, high) {#name, &Patch::name, low, high}
const Field kFields[] = {
    F(aLevel, 0, 2), F(aSlope, 0.3, 4), F(aEven, 0, 1), F(aPluck, 0, 0.5), F(aSoft, 1, 1000), F(aHard, 1, 1000),
    F(bLevel, 0, 2), F(bSlope, 0.3, 4), F(bEven, 0, 1), F(bPluck, 0, 0.5), F(bSoft, 1, 1000), F(bHard, 1, 1000),
    F(bAttack, 0, 10), F(bDecay, 0.005, 20), F(bSustain, 0, 1),
    F(fm, 0, 6), F(fmRatio, 0.25, 12), F(fmDecay, 0.005, 20), F(fmSustain, 0, 1), F(fmMotion, 0, 1),
    F(pitchFrom, -48, 72), F(pitchTime, 0.002, 20),
    F(bRatio, 0.25, 8), F(bCents, -50, 50), F(anchor, 0, 2), F(breath, 0, 1), F(breathTone, 100, 12000),
    F(strike, 0, 4), F(strikeTone, 80, 12000), F(strikeNoise, 0, 1), F(strikeDecay, 0.0005, 0.5),
    F(modes, 0, 4), F(modeTrack, 0, 1.5), F(lowCut, 5, 1000), F(driveA, -24, 36), F(biasA, -0.9, 0.9),
    F(driveEffort, 0, 24), F(fold, 0, 1), F(cutoff, 40, 18000), F(cutTrack, 0, 1), F(cutEffort, 0, 5), F(cutEnv, -4, 6),
    F(resonance, 0, 0.95), F(steep, 0, 1), F(driveB, -24, 36), F(biasB, -0.9, 0.9), F(attack, 0.0005, 10),
    F(decay, 0.005, 20), F(sustain, 0, 1), F(release, 0.005, 10), F(toneAttack, 0.0005, 10), F(toneDecay, 0.005, 20),
    F(toneSustain, 0, 1), F(softness, 0, 40), F(vibratoHz, 0.1, 9), F(vibratoCents, 0, 60), F(vibratoDelay, 0, 4),
    F(motionHz, 0.01, 8), F(motionOctaves, 0, 2), F(mono, 0, 1), F(glide, 0, 2), F(spread, 0, 1), F(level, -40, 24),
    F(bForce, 0, 30), F(split, 0, 8000), F(give, 0, 0.8), F(giveTone, -2, 2), F(giveRise, 0.005, 5), F(giveFall, 0.02, 30),
    F(vary, 0, 1), F(moveTime, 0.01, 5), F(peakTrack, 0, 1), F(dry, 0, 1), F(cross, -0.9, 0.9),
    F(bodyFirst, 0, 1), F(restrike, 0, 1),
    F(drift, 0, 15), F(loose, 0, 1), F(settle, 0, 1), F(growl, 0, 1), F(wide, 0, 1), F(wideCents, 0, 30), F(room, 0, 1), F(roomSize, 0.1, 1.5),
};
#undef F
const int kFieldCount = int(sizeof kFields / sizeof kFields[0]);

#define G(layer) \
    {#layer, &Patch::layer, &Grit::level, 0, 4}, {#layer "Tone", &Patch::layer, &Grit::tone, 60, 14000}, \
        {#layer "Wide", &Patch::layer, &Grit::wide, 0.1, 4}, {#layer "Pink", &Patch::layer, &Grit::pink, 0, 1}, \
        {#layer "Attack", &Patch::layer, &Grit::attack, 0.0002, 1}, {#layer "Decay", &Patch::layer, &Grit::decay, 0.002, 4}, \
        {#layer "Dark", &Patch::layer, &Grit::dark, 0, 5}, {#layer "Spread", &Patch::layer, &Grit::spread, 0, 3}, \
        {#layer "Grain", &Patch::layer, &Grit::grain, 0, 1}, {#layer "GrainHz", &Patch::layer, &Grit::grainHz, 5, 1000}
const GritField kGrits[] = {G(contact), G(residue)};
#undef G
const int kGritCount = int(sizeof kGrits / sizeof kGrits[0]);

#define L(name, count, low, high) {#name, offsetof(Patch, name), count, low, high}
const ListField kLists[] = {
    L(modeRatio, kModes, 0.25, 24), L(modeLevel, kModes, 0, 2), L(modeDecay, kModes, 0.01, 12),
    L(peakHz, kPeaks, 60, 9000), L(peakDb, kPeaks, -18, 18), L(peakQ, kPeaks, 0.3, 12), L(peakMove, kPeaks, -2, 2),
};
#undef L
const int kListCount = int(sizeof kLists / sizeof kLists[0]);

Patch bounded(const Patch& patch) {
    Patch out = patch;
    const Patch usual;
    auto fix = [](double v, double low, double high, double otherwise) {
        return std::isfinite(v) ? std::clamp(v, low, high) : otherwise;
    };
    for (int i = 0; i < kFieldCount; ++i)
        out.*kFields[i].value = fix(patch.*kFields[i].value, kFields[i].low, kFields[i].high, usual.*kFields[i].value);
    for (int i = 0; i < kGritCount; ++i) {
        const auto& f = kGrits[i];
        out.*f.layer.*f.value = fix(patch.*f.layer.*f.value, f.low, f.high, usual.*f.layer.*f.value);
    }
    for (int i = 0; i < kListCount; ++i) {
        auto* to = reinterpret_cast<double*>(reinterpret_cast<char*>(&out) + kLists[i].offset);
        auto* from = reinterpret_cast<const double*>(reinterpret_cast<const char*>(&usual) + kLists[i].offset);
        for (int n = 0; n < kLists[i].count; ++n)
            to[n] = fix(to[n], kLists[i].low, kLists[i].high, from[n]);
    }
    return out;
}

} // namespace vcse

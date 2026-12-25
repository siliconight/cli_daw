// Proves that the synth is correct. Whether it sounds good is for ears to say.
#include "synth.h"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <complex>
#include <cstdio>
#include <limits>
#include <random>

using namespace vcse;

namespace {
int failures = 0;
void check(bool ok, const char* what, double value = 0) {
    if (!ok) {
        ++failures;
        std::printf("FAIL: %s (%g)\n", what, value);
    }
}
using Audio = std::vector<float>;
constexpr double kPi = 3.14159265358979323846;

struct Event {
    int frame, pitch;
    double velocity; // 0 lets the note go
};

Audio play(const Sound& sound, const std::vector<Event>& events, int frames, int block = 512, double rate = 48000) {
    Synth synth;
    synth.prepare(rate);
    synth.play(&sound);
    Audio left(size_t(frames), 0.0f), right(size_t(frames), 0.0f);
    size_t next = 0;
    for (int at = 0; at < frames;) {
        int until = std::min(frames, (at / block + 1) * block);
        for (; next < events.size() && events[next].frame <= at; ++next)
            if (events[next].velocity > 0)
                synth.noteOn(-1, 0, events[next].pitch, events[next].velocity);
            else
                synth.noteOff(-1, 0, events[next].pitch);
        if (next < events.size())
            until = std::min(until, events[next].frame);
        synth.render(left.data() + at, right.data() + at, until - at);
        at = until;
    }
    left.insert(left.end(), right.begin(), right.end());
    return left;
}

/// Power at one frequency, seen through a window with side lobes below -110 dB.
double level(const float* x, int n, double hz, double rate = 48000) {
    std::complex<double> sum = 0, turn = std::polar(1.0, -2 * kPi * hz / rate), at = 1;
    double weight = 0;
    for (int i = 0; i < n; ++i) {
        const double t = 2 * kPi * i / n;
        const double w = 0.27105140069342 - 0.43329793923448 * std::cos(t) + 0.21812299954311 * std::cos(2 * t) -
                         0.06592544638803 * std::cos(3 * t) + 0.01081174209837 * std::cos(4 * t) -
                         0.00077658482522 * std::cos(5 * t) + 0.00001388721735 * std::cos(6 * t);
        sum += double(x[i]) * w * at;
        weight += w;
        at *= turn;
    }
    return 20 * std::log10(2 * std::abs(sum) / weight + 1e-15);
}

/// The whole spectrum at once, with the same window. Bins are rate / 32768 apart.
std::vector<double> spectrum(const float* x) {
    constexpr int n = 32768;
    static const double c[] = {0.27105140069342, 0.43329793923448, 0.21812299954311, 0.06592544638803,
                               0.01081174209837, 0.00077658482522, 0.00001388721735};
    std::vector<std::complex<double>> a(n);
    for (int i = 0; i < n; ++i) {
        double w = 0;
        for (int k = 0; k < 7; ++k)
            w += (k % 2 ? -c[k] : c[k]) * std::cos(2 * kPi * k * i / n);
        int to = 0;
        for (int bit = 1, from = i; bit < n; bit <<= 1, from >>= 1)
            to = to << 1 | (from & 1);
        a[size_t(to)] = x[i] * w;
    }
    for (int size = 2; size <= n; size <<= 1)
        for (int k = 0; k < size / 2; ++k) {
            const auto turn = std::polar(1.0, -2 * kPi * k / size);
            for (int i = k; i < n; i += size) {
                const auto odd = a[size_t(i + size / 2)] * turn;
                a[size_t(i + size / 2)] = a[size_t(i)] - odd;
                a[size_t(i)] += odd;
            }
        }
    std::vector<double> out(n / 2);
    for (int i = 0; i < n / 2; ++i)
        out[size_t(i)] = 20 * std::log10(2 * std::abs(a[size_t(i)]) / (c[0] * n) + 1e-15);
    return out;
}

Patch plain() { // a steady bright source with every stage out of the way
    Patch p;
    p.aSoft = p.aHard = 1000;
    p.cutoff = 18000, p.cutTrack = 0, p.cutEffort = 0;
    p.driveA = p.driveB = -24;
    p.sustain = 1, p.softness = 0, p.toneSustain = 1, p.lowCut = 5;
    return p;
}

Patch busy() { // uses everything
    Patch p;
    p.bLevel = 0.6, p.bCents = 7, p.anchor = 0.4, p.breath = 0.1, p.strike = 0.6, p.strikeNoise = 0.4, p.modes = 0.5;
    p.modeLevel[0] = 1, p.modeLevel[1] = 0.5, p.modeRatio[1] = 2.76;
    p.driveA = 12, p.biasA = 0.3, p.driveB = 6, p.driveEffort = 6, p.cutEnv = 2, p.resonance = 0.4, p.steep = 1;
    p.fm = 1.5, p.fmRatio = 2, p.fmSustain = 0.3, p.fmMotion = 0.5, p.bAttack = 0.1, p.bSustain = 0.5, p.pitchFrom = 12;
    p.contact = {.level = 0.3, .pink = 0.5}, p.residue = {.level = 0.2, .decay = 0.2, .dark = 1, .spread = 0.8, .grain = 0.6};
    p.give = 0.4, p.giveTone = -0.4, p.vary = 0.6, p.bForce = 9, p.cross = 0.6, p.bodyFirst = 1;
    p.peakDb[1] = 5, p.peakMove[0] = 0.7, p.peakMove[1] = 0.9, p.peakTrack = 0.3, p.dry = 0.6;
    p.peakDb[0] = 6, p.motionOctaves = 0.4, p.vibratoCents = 12, p.spread = 0.6;
    return p;
}

Patch living() { // a note that behaves like a thing
    Patch p;
    p.bLevel = 0.5, p.bCents = 4, p.driveA = 4, p.driveEffort = 8, p.cutoff = 1800, p.cutEnv = 1.5, p.resonance = 0.3, p.sustain = 0.9;
    p.release = 0.05, p.drift = 4, p.loose = 0.6, p.settle = 0.7, p.growl = 0.6, p.wide = 0.7, p.room = 0.3;
    return p;
}

double peakOf(const Audio& a) {
    double peak = 0;
    for (float x : a)
        peak = std::max(peak, std::isfinite(x) ? std::abs(double(x)) : 1e9);
    return peak;
}
} // namespace

int main() {
    const std::vector<Event> tune{{0, 60, 0.9}, {5001, 64, 0.5}, {9000, 60, 0}, {12345, 67, 0.7}, {20000, 64, 0}, {30000, 67, 0}};
    for (double mono : {0.0, 1.0}) {
        Patch p = busy();
        p.mono = mono, p.glide = mono * 0.1;
        const Sound sound(p);
        const Audio whole = play(sound, tune, 48000);
        check(peakOf(whole) > 0.05 && peakOf(whole) < 4, "a normal level", peakOf(whole));
        for (int block : {1, 64, 128, 997})
            check(play(sound, tune, 48000, block) == whole, "the same audio at any block size", block);
        check(std::all_of(whole.begin() + 47000, whole.begin() + 48000, [](float x) { return x == 0; }), "silence after the last note");
    }
    { // Tuning: the phase of the fundamental over one second tells the pitch to a fraction of a cent.
        const Sound sound(plain());
        for (int pitch : {28, 45, 69, 88, 100}) {
            const double hz = 440 * std::pow(2.0, (pitch - 69) / 12.0);
            const Audio a = play(sound, {{0, pitch, 1}}, 96000);
            auto phase = [&](int from) {
                std::complex<double> sum = 0;
                for (int i = 0; i < 24000; ++i)
                    sum += double(a[size_t(from + i)]) * (1 - std::cos(2 * kPi * i / 24000)) *
                           std::polar(1.0, -2 * kPi * std::fmod(hz * (from + i) / 48000.0, 1.0));
                return std::arg(sum);
            };
            const double off = std::remainder(phase(60000) - phase(12000), 2 * kPi) / (2 * kPi); // cycles in a second
            check(std::abs(1200 * std::log2(1 + off / hz)) < 0.1, "tuning", pitch);
        }
    }
    { // Stray tones: nothing between the harmonics of a bright, clean note.
        const Sound sound(plain());
        for (int pitch : {33, 57, 69, 81, 93, 103}) {
            const double hz = 440 * std::pow(2.0, (pitch - 69) / 12.0);
            const Audio a = play(sound, {{0, pitch, 1}}, 48000 + 32768);
            const double base = level(a.data() + 48000, 32768, hz);
            double worst = -200;
            const auto bins = spectrum(a.data() + 48000);
            for (size_t i = 20; i * 48000.0 / 32768 < 20000; ++i)
                if (std::abs(std::remainder(double(i) * 48000 / 32768, hz)) > 16)
                    worst = std::max(worst, bins[i] - base);
            check(worst < -80, "stray tones below -80 dB", worst);
            check(level(a.data() + 48000, 32768, hz * std::floor(18000 / hz)) - base > -20 * std::log10(18000 / hz) - 6, "highs are all there", pitch);
        }
    }
    { // The gain stage follows its formula, and an even wave stays free of offset.
        Patch p = plain();
        p.aSoft = p.aHard = 1, p.aSlope = 4, p.driveA = 18, p.biasA = 0.6;
        const Audio a = play(Sound(p), {{0, 57, 1}}, 96000);
        double sum = 0;
        for (int i = 48000; i < 96000; ++i)
            sum += a[size_t(i)];
        check(std::abs(sum / 48000) < 1e-3, "no constant offset", sum / 48000);
        check(level(a.data() + 48000, 32768, 440) - level(a.data() + 48000, 32768, 220) > -30, "bias adds the octave");
        p.biasA = 0;
        const Audio b = play(Sound(p), {{0, 57, 1}}, 96000);
        check(level(b.data() + 48000, 32768, 440) - level(b.data() + 48000, 32768, 220) < -45, "without bias it does not",
              level(b.data() + 48000, 32768, 440) - level(b.data() + 48000, 32768, 220));
    }
    { // Folding adds overtones, more of them for a firm touch, and lets go as the tone closes. No stray tones, no jumps in level.
        Patch p = plain();
        p.aSoft = p.aHard = 1, p.aSlope = 4, p.driveA = 6;
        auto third = [&](double fold, double force) {
            p.fold = fold;
            const Audio a = play(Sound(p), {{0, 57, force}}, 96000);
            return level(a.data() + 48000, 32768, 660) - level(a.data() + 48000, 32768, 220);
        };
        check(third(0.5, 1) > third(0, 1) + 6, "folding adds overtones", third(0.5, 1) - third(0, 1));
        check(third(0.5, 1) > third(0.5, 0.2), "a firm touch folds more", third(0.5, 1) - third(0.5, 0.2));
        p.fold = 1;
        const double hz = 440 * std::pow(2.0, 15 / 12.0);
        const Audio a = play(Sound(p), {{0, 84, 1}}, 48000 + 32768);
        const auto bins = spectrum(a.data() + 48000);
        const double base = level(a.data() + 48000, 32768, hz);
        double worst = -200;
        for (size_t i = 20; i * 48000.0 / 32768 < 20000; ++i)
            if (std::abs(std::remainder(double(i) * 48000 / 32768, hz)) > 16)
                worst = std::max(worst, bins[i] - base);
        check(worst < -70, "a folded wave has no stray tones", worst);
        p.toneSustain = 0, p.toneDecay = 0.2, p.fold = 0.5;
        const Audio b = play(Sound(p), {{0, 57, 1}}, 96000);
        const double early = level(b.data() + 480, 4096, 660) - level(b.data() + 480, 4096, 220), late = level(b.data() + 90000, 4096, 660) - level(b.data() + 90000, 4096, 220);
        check(early > late + 2, "it lets go as the note goes on", early - late);
    }
    { // Force changes the tone, not only the level.
        Patch p = plain();
        p.aSoft = 4, p.aHard = 80, p.cutoff = 3000, p.cutEffort = 2, p.driveEffort = 10, p.driveA = 6;
        const Sound sound(p);
        double last = -200;
        for (double force : {0.2, 0.5, 0.8, 1.0}) {
            const Audio a = play(sound, {{0, 57, force}}, 96000);
            const double tone = level(a.data() + 48000, 32768, 220 * 21) - level(a.data() + 48000, 32768, 220);
            check(tone > last + 0.5, "harder is brighter", tone - last);
            last = tone;
        }
    }
    { // The anchor never cancels the main path.
        Patch p = plain();
        p.driveA = 6, p.cutoff = 500, p.cutTrack = 0.5, p.driveB = 3;
        Patch q = p;
        q.anchor = 0.5;
        for (int pitch = 28; pitch <= 60; pitch += 4) {
            const double hz = 440 * std::pow(2.0, (pitch - 69) / 12.0);
            const double without = level(play(Sound(p), {{0, pitch, 1}}, 96000).data() + 48000, 32768, hz);
            const double with = level(play(Sound(q), {{0, pitch, 1}}, 96000).data() + 48000, 32768, hz);
            check(with > without - 0.5, "the anchor adds weight", with - without);
        }
    }
    { // Clicks: a gentle low note may not contain anything high when it starts, stops, repeats or is taken away.
        Patch p = plain();
        p.aSoft = p.aHard = 1, p.aSlope = 4, p.attack = 0.02, p.release = 0.05, p.spread = 0;
        for (double mono : {0.0, 1.0}) {
            p.mono = mono;
            std::vector<Event> notes;
            for (int i = 0; i < 60; ++i)
                notes.push_back({i * 700, 40 + i % 12, 0.8});
            for (int i = 0; i < 12; ++i)
                notes.push_back({60 * 700, 40 + i, 0});
            const Audio a = play(Sound(p), notes, 60000);
            double worst = 0;
            for (size_t i = 3; i < 60000; ++i) // the third difference hears corners, not slow waves
                worst = std::max(worst, std::abs(double(a[i]) - 3.0 * a[i - 1] + 3.0 * a[i - 2] - a[i - 3]));
            check(worst < 2e-3, "no clicks", worst);
        }
    }
    { // Shaking the phase adds overtones and leaves the pitch alone; what is in between stays clean.
        Patch p = plain();
        p.aSoft = p.aHard = 1, p.aSlope = 4, p.fm = 2, p.fmRatio = 3;
        const Audio a = play(Sound(p), {{0, 57, 1}}, 48000 + 32768);
        const double base = level(a.data() + 48000, 32768, 220);
        check(level(a.data() + 48000, 32768, 220 * 4) - base > -12, "overtones appear");
        check(level(a.data() + 48000, 32768, 220 * 2.5) - base < -80, "nothing in between", level(a.data() + 48000, 32768, 550) - base);
        p.fmSustain = 0, p.fmDecay = 0.2;
        const Audio b = play(Sound(p), {{0, 57, 1}}, 48000 + 32768);
        check(level(b.data() + 48000, 32768, 220 * 4) - level(b.data() + 48000, 32768, 220) < -60, "and they fade when asked");
    }
    { // The second source arrives late, and the pitch arrives where it belongs.
        Patch p = plain();
        p.aSoft = p.aHard = p.bSoft = p.bHard = 1, p.aSlope = p.bSlope = 4, p.bLevel = 1, p.bRatio = 2, p.bAttack = 1;
        const Audio a = play(Sound(p), {{0, 57, 1}}, 96000);
        check(level(a.data() + 60000, 9600, 440) - level(a.data() + 2400, 9600, 440) > 9, "a late layer grows");
        p.bLevel = 0, p.pitchFrom = 24, p.pitchTime = 0.2;
        const Audio b = play(Sound(p), {{0, 57, 1}}, 96000);
        check(level(b.data() + 24000, 24000, 220) > level(b.data(), 2400, 220) + 6, "a drop lands on the note");
    }
    { // Modes ring at their pitch and die away in their time.
        Patch p = plain();
        p.aLevel = 0, p.modes = 1, p.modeLevel[0] = 1, p.modeDecay[0] = 1, p.modeTrack = 0, p.strikeTone = 4000;
        const Audio a = play(Sound(p), {{0, 69, 1}}, 48000);
        const double fall = level(a.data() + 4800, 4800, 440) - level(a.data() + 28800, 4800, 440);
        check(std::abs(fall - 30) < 1, "a mode falls 60 dB in its time", fall);
    }
    { // The noise beside the body: white is even per Hz, pink falls by 3 dB per octave, and neither waits for the body.
        for (double pink : {0.0, 1.0}) {
            Patch p = plain();
            p.aLevel = 0, p.decay = 0.01, p.sustain = 0;
            p.residue = {.level = 0.5, .tone = 1000, .wide = 4, .pink = pink, .decay = 4};
            const Audio a = play(Sound(p), {{0, 60, 1}, {2000, 60, 0}}, 48000);
            auto band = [&](double hz) { // the mean power around a frequency
                double sum = 0;
                for (int i = 0; i < 40; ++i)
                    sum += std::pow(10, level(a.data() + 2400, 24000, hz * (0.94 + 0.003 * i)) / 10);
                return 10 * std::log10(sum / 40);
            };
            const double tilt = band(1414) - band(707); // the filter is even on both sides of 1 kHz
            check(std::abs(tilt + 3 * pink) < 1.6, "the color of noise", tilt);
            check(peakOf(Audio(a.begin() + 24000, a.begin() + 30000)) > 0.01, "what is left over outlives the body");
        }
    }
    { // The split adds up to what came in, and then drives only what lies above it.
        Patch p = plain();
        p.driveB = 0, p.aLevel = 0.1; // quiet enough for the stage to stay straight
        const Audio whole = play(Sound(p), {{0, 45, 1}}, 96000);
        p.split = 1061;
        const Audio halves = play(Sound(p), {{0, 45, 1}}, 96000);
        p.driveB = 24;
        const Audio driven = play(Sound(p), {{0, 45, 1}}, 96000);
        auto at = [](const Audio& a, int k) { return level(a.data() + 48000, 32768, 110 * k); };
        for (int k : {1, 4, 10, 40, 120})
            check(std::abs(at(halves, k) - at(whole, k)) < 0.1, "two halves make a whole", at(halves, k) - at(whole, k));
        check(std::abs(at(driven, 1) - at(whole, 1)) < 0.6 && std::abs(at(driven, 40) - at(whole, 40)) > 1, "only highs are driven", at(driven, 1) - at(whole, 1));
    }
    { // Memory: an accent after steady playing meets less headroom than one after silence, and a rest brings it all back.
        Patch p = plain();
        p.driveA = 6, p.driveB = 18, p.give = 0.6, p.giveRise = 0.1, p.giveFall = 0.3, p.mono = 1, p.release = 0.02;
        std::vector<Event> notes;
        for (int i = 0; i < 8; ++i)
            notes.push_back({i * 9600, 45, 1}), notes.push_back({i * 9600 + 7000, 45, 0});
        notes.push_back({5 * 48000, 45, 1});
        const Audio a = play(Sound(p), notes, 6 * 48000);
        auto loud = [&](int from) { return level(a.data() + from + 480, 4800, 110); };
        check(loud(0) - loud(7 * 9600) > 1, "steady playing takes headroom", loud(0) - loud(7 * 9600));
        check(std::abs(loud(5 * 48000) - loud(0)) < 0.1, "a rest gives it back", loud(5 * 48000) - loud(0));
    }
    { // No two notes are quite alike, within bounds, and the same tune is always the same.
        Patch p = plain();
        p.vary = 1, p.release = 0.02;
        const std::vector<Event> notes{{0, 57, 1}, {24000, 57, 0}, {48000, 57, 1}, {72000, 57, 0}};
        const Audio a = play(Sound(p), notes, 96000);
        const double apart = std::abs(level(a.data() + 9600, 9600, 220) - level(a.data() + 57600, 9600, 220));
        check(apart > 0.01 && apart < 2 && a == play(Sound(p), notes, 96000), "notes differ a little, and repeat", apart);
    }
    { // The body travels upward while a note swells, and two peaks that feed each other die away with the note.
        Patch p = plain();
        p.peakHz[0] = 750, p.peakHz[1] = 1401, p.peakDb[0] = p.peakDb[1] = 18, p.dry = 0.1, p.attack = 1, p.moveTime = 0.2;
        p.peakQ[0] = p.peakQ[1] = 4, p.peakMove[0] = p.peakMove[1] = 1.2, p.release = 0.05;
        auto high = [](const Audio& a, int from) { return level(a.data() + from, 9600, 110 * 26) - level(a.data() + from, 9600, 110 * 7); };
        const Audio a = play(Sound(p), {{0, 45, 1}}, 96000);
        check(high(a, 72000) - high(a, 2400) > 6, "the body moves with pressure", high(a, 72000) - high(a, 2400));
        p.cross = 0.9;
        const Audio b = play(Sound(p), {{0, 45, 1}, {48000, 45, 0}}, 96000);
        check(peakOf(b) < 12 && b[90000] == 0, "a coupled body stays within bounds and ends", peakOf(b));
    }
    { // A repeated key strikes the bell that still rings.
        Patch p = plain();
        p.aLevel = 0, p.modes = 1, p.modeLevel[0] = 1, p.modeDecay[0] = 8, p.release = 5, p.restrike = 1;
        const Sound sound(p);
        Synth synth;
        synth.prepare(48000);
        synth.play(&sound);
        float l[480], r[480];
        double peak = 0;
        for (int i = 0; i < 400; ++i) {
            if (i % 10 == 0)
                synth.noteOn(i, 0, 69, 1), synth.noteOff(i, 0, 69);
            synth.render(l, r, 480);
            for (float x : l)
                peak = std::max(peak, std::abs(double(x)));
        }
        check(synth.active() == 1 && peak < 20, "one bell, struck again", peak);
    }
    { // Living notes
        const Sound sound(living());
        const std::vector<Event> twice{{0, 57, 0.7}, {24000, 57, 0}, {96000, 57, 0.7}, {120000, 57, 0}};
        const Audio a = play(sound, twice, 192000);
        check(a == play(sound, twice, 192000, 997), "a living note is the same at any block size");
        check(std::all_of(a.begin() + 170000, a.begin() + 192000, [](float x) { return x == 0; }), "the room ends");
        double same = 0, one = 0, two = 0, across = 0, l2 = 0, r2 = 0;
        for (int i = 0; i < 24000; ++i) {
            const double x = a[size_t(i)], y = a[size_t(96000 + i)], r = a[size_t(192000 + i)];
            same += x * y, one += x * x, two += y * y, across += x * r, l2 += x * x, r2 += r * r;
        }
        check(same / std::sqrt(one * two) < 0.98, "two equal notes are not copies", same / std::sqrt(one * two));
        check(across / std::sqrt(l2 * r2) < 0.95 && across / std::sqrt(l2 * r2) > 0, "a living note has two sides that belong together", across / std::sqrt(l2 * r2));
        check(std::abs(10 * std::log10(one / two)) < 3, "but they are the same instrument", 10 * std::log10(one / two));
    }
    { // A firm touch speaks sooner than a soft one, in a sound that answers to touch.
        auto speaks = [](double force, double loose) {
            Patch p = living();
            p.attack = 0.12, p.toneAttack = 0, p.room = 0, p.loose = loose;
            const Audio a = play(Sound(p), {{0, 57, force}}, 48000);
            double most = 0;
            std::vector<double> rises;
            for (size_t at = 0; at + 480 <= 38400; at += 480) {
                double sum = 0;
                for (size_t i = 0; i < 480; ++i)
                    sum += a[at + i] * a[at + i];
                most = std::max(most, sum);
                rises.push_back(sum);
            }
            return double(std::find_if(rises.begin(), rises.end(), [&](double x) { return x > most / 4; }) - rises.begin()) * 0.01;
        };
        const double soft = speaks(0.25, 1), firm = speaks(1, 1);
        check(soft > 1.8 * firm, "a firm touch speaks sooner", soft / firm);
        check(std::abs(speaks(0.25, 0) - speaks(1, 0)) < 0.021, "without 'loose' it does not", speaks(0.25, 0) - speaks(1, 0));
    }
    { // Low sound stays in the middle, however wide the note is.
        Patch p = living();
        p.room = 0, p.wide = 1, p.wideCents = 12;
        const Audio a = play(Sound(p), {{0, 33, 0.8}}, 96000);
        std::vector<float> apart(48000), middle(48000);
        for (size_t i = 0; i < 48000; ++i)
            apart[i] = (a[48000 + i] - a[96000 + 48000 + i]) / 2, middle[i] = (a[48000 + i] + a[96000 + 48000 + i]) / 2;
        const double gap = level(middle.data(), 48000, 55) - level(apart.data(), 48000, 55);
        check(gap > 9, "the lowest tone stays in the middle", gap);
    }
    { // A note that settles is brightest at its start; a filter that is pushed resonates less.
        auto brightness = [](const Audio& a, int from) { return level(a.data() + from, 8192, 220 * 9) - level(a.data() + from, 8192, 220); };
        Patch p = plain();
        p.aSoft = 2, p.toneDecay = 0.5, p.toneSustain = 0, p.settle = 1;
        const Audio a = play(Sound(p), {{0, 57, 1}}, 96000);
        check(brightness(a, 1000) - brightness(a, 80000) > 12, "a note settles", brightness(a, 1000) - brightness(a, 80000));
        Patch q = plain();
        q.cutoff = 1980, q.resonance = 0.9;
        const double free = brightness(play(Sound(q), {{0, 57, 1}}, 60000), 40000);
        q.growl = 1;
        const double pushed = brightness(play(Sound(q), {{0, 57, 1}}, 60000), 40000);
        check(free - pushed > 3, "a pushed filter gives way", free - pushed);
    }
    { // The new stages add no stray tones to a high note that stands still.
        Patch p = plain();
        p.growl = 1, p.settle = 1, p.cutoff = 6000, p.resonance = 0.5;
        const double hz = 440 * std::pow(2.0, 20 / 12.0);
        const Audio a = play(Sound(p), {{0, 89, 1}}, 48000 + 32768);
        const double base = level(a.data() + 48000, 32768, hz);
        double worst = -200;
        const auto bins = spectrum(a.data() + 48000);
        for (size_t i = 20; i * 48000.0 / 32768 < 18000; ++i)
            if (std::abs(std::remainder(double(i) * 48000 / 32768, hz)) > 16)
                worst = std::max(worst, bins[i] - base);
        check(worst < -75, "a pushed filter stays clean", worst);
    }
    { // One note of a chord can be shaped by itself. The others stay exactly as they are.
        Patch p = plain();
        p.softness = 12;
        const Sound sound(p);
        auto chord = [&](auto&& change) {
            Synth synth;
            synth.prepare(48000);
            synth.play(&sound);
            synth.noteOn(1, 0, 57, 0.8), synth.noteOn(2, 0, 64, 0.8);
            change(synth);
            Audio l(48000), r(48000);
            synth.render(l.data(), r.data(), 48000);
            return l;
        };
        const double low = 220, high = 440 * std::pow(2.0, -5 / 12.0);
        const Audio as = chord([](Synth&) {});
        check(as == chord([](Synth& s) { s.shape(2, 0, 0, &Own::expression, 1), s.shape(9, 0, 0, &Own::expression, 0); }), "a note that rests, or is not there, changes nothing");
        const Audio less = chord([](Synth& s) { s.shape(2, 0, 0, &Own::expression, 0.3); });
        auto at = [](const Audio& a, double hz) { return level(a.data() + 14000, 32768, hz); };
        check(at(as, high) - at(less, high) > 2, "one note steps back", at(as, high) - at(less, high));
        check(std::abs(at(as, low) - at(less, low)) < 0.05, "the other note stays", at(as, low) - at(less, low));
        const Audio bent = chord([](Synth& s) { s.shape(-1, 0, 64, &Own::bend, 2); });
        check(at(bent, high * std::pow(2.0, 2 / 12.0)) - at(bent, high) > 40 && std::abs(at(as, low) - at(bent, low)) < 0.05, "one note bends");
    }
    { // A key that is held below another keeps its own shape until it sounds again.
        Patch p = plain();
        p.mono = 1, p.softness = 12;
        const Sound sound(p);
        auto back = [&](double own) {
            Synth synth;
            synth.prepare(48000);
            synth.play(&sound);
            synth.noteOn(1, 0, 57, 0.8);
            synth.shape(1, 0, 0, &Own::expression, own);
            synth.noteOn(2, 0, 64, 0.8);
            Audio l(48000), r(48000);
            synth.render(l.data(), r.data(), 9600);
            synth.noteOff(2, 0, 64);
            synth.render(l.data(), r.data(), 48000);
            return level(l.data() + 14000, 32768, 220);
        };
        check(back(1) - back(0.3) > 2, "a held key keeps its shape", back(1) - back(0.3));
    }
    { // Random settings and random playing: always finite, always within bounds, always silent in the end.
        std::mt19937 dice(7);
        auto any = [&](double low, double high) { return low + (high - low) * std::uniform_real_distribution<>(0, 1)(dice); };
        for (int round = 0; round < 24; ++round) {
            Patch p;
            for (int i = 0; i < kFieldCount; ++i)
                p.*kFields[i].value = any(kFields[i].low, kFields[i].high);
            for (int i = 0; i < kListCount; ++i)
                for (int n = 0; n < kLists[i].count; ++n)
                    reinterpret_cast<double*>(reinterpret_cast<char*>(&p) + kLists[i].offset)[n] = any(kLists[i].low, kLists[i].high);
            for (int i = 0; i < kGritCount; ++i)
                p.*kGrits[i].layer.*kGrits[i].value = any(kGrits[i].low, kGrits[i].high);
            p.contact.decay = std::min(p.contact.decay, 0.2), p.residue.decay = std::min(p.residue.decay, 0.2);
            p.contact.attack = std::min(p.contact.attack, 0.1), p.residue.attack = std::min(p.residue.attack, 0.1);
            p.release = std::min(p.release, 0.2), p.level = 0;
            const Sound sound(p);
            Synth synth;
            synth.prepare(round % 3 ? 48000 : 44100);
            synth.play(&sound);
            float l[256], r[256];
            double peak = 0;
            for (int b = 0; b < 60; ++b) {
                for (int n = 0; n < 2; ++n)
                    synth.noteOn(b * 2 + n, 0, int(any(0, 128)), any(0, 1)), synth.noteOff(int(any(0, b * 2.0)), 0, 0);
                synth.controls.bend = any(-12, 12), synth.controls.expression = any(0, 1), synth.controls.pressure = any(0, 1);
                synth.shape(int(any(0, b * 2.0)), 0, 0, &Own::expression, any(0, 1)), synth.shape(b * 2, 0, 0, &Own::bend, any(-120, 120));
                synth.shape(b * 2 + 1, 0, 0, &Own::tone, any(-2, 2)), synth.shape(b * 2, 0, 0, &Own::vibrato, any(0, 1));
                synth.controls.wheel = any(0, 1), synth.controls.tone = any(-2, 2), synth.controls.drive = any(-12, 12);
                if (b % 7 == 0)
                    synth.pedal(b % 2 == 0);
                synth.render(l, r, 256);
                for (int i = 0; i < 256; ++i)
                    peak = std::max(peak, std::isfinite(l[i]) && std::isfinite(r[i]) ? std::abs(double(l[i])) : 1e9);
            }
            check(peak < 1000, "stable with random settings", peak);
            synth.release();
            for (int b = 0; b < 1000 && !synth.quiet(); ++b) // the room may ring for three seconds
                synth.render(l, r, 256);
            check(synth.quiet(), "no stuck notes", synth.active());
        }
    }
    {
        Patch p;
        p.cutoff = std::numeric_limits<double>::quiet_NaN(), p.attack = -5, p.modeRatio[2] = 1e9;
        const Patch b = bounded(p);
        check(b.cutoff == Patch{}.cutoff && b.attack == 0.0005 && b.modeRatio[2] == 24, "settings are brought into range");
    }
    for (const Patch& heavy : {busy(), living()}) {
        const Sound sound(heavy);
        Synth synth;
        synth.prepare(48000);
        synth.play(&sound);
        for (int i = 0; i < 32; ++i)
            synth.noteOn(i, 0, 40 + i, 0.8);
        Audio l(48000), r(48000);
        const auto begin = std::chrono::steady_clock::now();
        synth.render(l.data(), r.data(), 48000);
        const double took = std::chrono::duration<double>(std::chrono::steady_clock::now() - begin).count();
        std::printf("32 voices with everything on: %.0f%% of one core\n", took * 100);
        check(synth.active() == 32, "32 voices");
    }
    std::printf(failures ? "%d synth checks failed\n" : "synth checks passed\n", failures);
    return failures != 0;
}

// The voices. Same notes and patch give the same audio, whatever the block size.
#pragma once
#include "patch.h"
#include <array>
#include <cstdint>
#include <memory>
#include <vector>

namespace vcse {

constexpr int kTableSize = 4096;
constexpr int kOctaves = 11;
constexpr int kMaxVoices = 32;

/// One wave at every size it may be played at, so that no harmonic is ever above what can be heard cleanly.
struct Wave {
    std::array<std::vector<float>, kOctaves> octave;
};

/// A patch made ready to play. Building one takes memory and time, so never do it while playing.
struct Sound {
    explicit Sound(const Patch& patch);
    Patch patch;
    Wave aSoft, aHard, bSoft, bHard;
};

/// What the player and the knobs do on top of the patch.
struct Controls {
    double tone = 0;    // octaves of brightness
    double drive = 0;   // dB into the first gain stage
    double weight = 0;  // dB on the anchor, and half of that on everything low
    double attack = 1, release = 1, motion = 1; // factors
    double level = 0;   // dB
    double bend = 0;    // semitones
    double wheel = 0, expression = 1, pressure = 0;
};

/// What one note does by itself, on top of what the controls do to all of them.
struct Own {
    double expression = 1, pressure = 0, vibrato = 0;
    double tone = 0; // octaves of brightness
    double bend = 0; // semitones
};

/// A second-order filter that stays stable while it moves.
struct Filter {
    double g = 0, k = 1, a1 = 0, a2 = 0, a3 = 0, s1 = 0, s2 = 0, band = 0;
    void set(double hz, double damping, double rate);
    double low(double x);
    double pushed(double x, double growl); // the same filter, whose resonance is squeezed by loud sound
};

class Synth {
public:
    void prepare(double sampleRate);
    void play(const Sound* sound); // stops all notes
    void noteOn(int32_t id, int channel, int pitch, double velocity);
    void noteOff(int32_t id, int channel, int pitch);
    /// Changes one setting of a note that sounds, or of a key that is still held below it. An ID of -1 goes by the pitch.
    void shape(int32_t id, int channel, int pitch, double Own::*what, double value);
    void pedal(bool down);
    void release();  // all notes, as if the keys were let go
    void silence();  // all notes, now
    void render(float* left, float* right, int frames);
    bool quiet() const;
    int active() const;
    int latency() const { return int(taps_.size() - 1) / 2 / factor_; }
    Controls controls;

private:
    struct Held {
        int32_t id;
        int channel, pitch;
        double velocity;
        Own own{};
    };
    /// The stages a sound passes. A wide note has one set for each side.
    struct Chain {
        double cutState = 0, below = 0, lows = 0, dcX = 0, dcY = 0, crossed[2]{};
        Filter first, second, peak[kPeaks];
    };
    /// A smooth path between random places.
    struct Wander {
        double phase = 0, from = 0, to = 0;
    };
    struct Voice {
        Held note{};
        bool on = false, held = false, down = false, killed = false;
        uint64_t born = 0;
        uint32_t age = 0; // steps since the note began
        double pitch = 0, aim = 0, effort = 0, force = 0;
        double phaseA = 0, phaseB = 0, stepA = 0, stepB = 0, mixEffort = 0;
        double amp = 0, tone = 0, kill = 1;
        double layer = 0, layerUp = 0, layerFall = 0;
        double phaseF = 0, stepF = 0, shake = 0, shakeAim = 0, shakePace = 0;
        bool rising = true, toneRising = true, layerRising = true;
        uint32_t random = 1;
        double motionPhase = 0, wander = 0, wanderAim = 0;
        double push = 0, pushStep = 0, noiseEnv = 0;
        double modeRe[kModes]{}, modeIm[kModes]{}, modeCos[kModes]{}, modeSin[kModes]{};
        Chain chain[2];
        struct Grit {
            double env = 0, up = 0, fall = 0, vary = 1, clock = 0, clockStep = 0;
            double loose[3]{1, 1, 1}, aim[3]{1, 1, 1}, gain[3]{}, pink[6]{};
            Filter band[3];
            bool on = false, rising = false;
        } grit[kGrit];
        Filter breath, strike;
        double left = 0.7071, right = 0.7071;
        double ownGain = 1, ownCut = 0, ownDrive = 0; // what makes this note a little different
        double press = 0;
        Wander path[4][2]; // sources A and B and the two sides, each slowly and a little faster
        double side[2]{}, sideStep[2]{}, sideLow = 0; // phases of the two copies
        double ownPitch = 0, ownTime = 1, ownUp = 1, snap = 0;
        double driveA = 1, driveB = 1, volume = 0, anchor = 0;
        int octaveA = 0, octaveB = 0;
        // Worked out once per tick, because they need slow functions
        double up = 0, fall = 0, end = 0, toneUp = 0, toneFall = 0, noiseFall = 0, cut = 0;
        double foldBy = 1, foldIn = 0, unbendA = 1, unbendB = 1, peakGain[kPeaks]{}, shelf = 0, backB = 1;
    };
    void start(Voice& v, const Held& note, bool legato);
    void tick(Voice& v);
    void step(Voice& v, double& left, double& right);
    double stages(Voice& v, Chain& c, double x);
    double wander(Voice& v, Wander& w, double hz, double dt);
    void space(double& left, double& right);
    double headroom(const Voice& v, double x);
    double noise(Voice& v);
    double grit(Voice& v);
    void letGo(Voice& v);

    const Sound* sound_ = nullptr;
    std::array<Voice, kMaxVoices + 8> voices_;
    std::array<Held, 128> stack_{};
    int stacked_ = 0;
    bool pedal_ = false;
    uint64_t count_ = 0;
    double load_ = 0, demand_ = 0;    // what recent playing left behind, and what is asked for right now
    double loadRise_ = 0, loadFall_ = 0, splitPace_ = 0;
    double sampleRate_ = 48000, rate_ = 192000;
    double lowPace_ = 0;
    std::array<double, 6> pinkPace_{};
    int factor_ = 4;
    std::vector<double> taps_;
    std::vector<double> pastL_, pastR_;
    size_t at_ = 0;
    int resting_ = 1 << 20;
    std::array<std::vector<double>, 4> hall_; // the lines of the small room
    double hallDark_[4]{}, hallLow_ = 0, hallTurn_ = 0;
    double hallHigh_ = 0, hallSoft_ = 0, hallBack_[4]{}, hallKeep_[4]{};
    size_t hallAt_ = 0;
    int hallRest_ = 1 << 30;
    double smoothLevel_ = 1;
};

} // namespace vcse

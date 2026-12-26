// A high-gain guitar amplifier: five gain stages with filters between them, a tone stack solved as one network, and a firm power section.
//
// Made for low palm mutes that hit and stop, and for chords that stay readable. The stages are designs of ours that behave like tube stages.
// They are no copy of a circuit, and nothing here was measured on an amplifier. The cabinet is a design as well, not a recording.
#pragma once
#include "common.h"
#include <array>

namespace amp {

enum class Channel { rhythm, crunch, lead };
enum class Microphone { off, dark, balanced, bright }; // off leaves the cabinet out

struct HeavySettings {
    double input = 0;      // dB. At 0, a sine of -18 dBFS RMS is a guitar signal of 0.1 V
    Channel channel = Channel::lead;
    bool lively = false;   // more treble before the first gain of the rhythm channel, most of all at low gain
    double pre = 0.4, post = 0.3, bass = 0.5, mid = 0.5, treble = 0.5, presence = 0.4, resonance = 0.4; // 0 to 1, as on the knobs
    double sag = 0.33;     // 0 to 1
    double gate = 0;       // 0 is off, 1 closes below -30 dBFS. It listens to the clean guitar
    Microphone cabinet = Microphone::balanced;
    double output = 0;     // dB
};

class HeavyAmp {
public:
    HeavySettings settings;
    void prepare(double sampleRate); // takes memory. Starts silent
    void reset();
    void process(const float* in, float* out, int frames);
    int latency() const { return over_.latency(); }
    double inputPeak() const { return peak_; } // volts, falling slowly

private:
    static constexpr int kStages = 5;
    struct Stage {
        double low = 0, high = 0, memory = 0; // what its two filters hold, and how far it was overloaded lately
    };
    struct State {
        std::array<Stage, kStages> stage{};
        double early = 0, held[3]{};                // the treble before the first stage, and the three capacitors of the tone stack
        double couple = 0, last = 0, top = 0, bottomLow = 0, bottomHigh = 0, supply = 1, dc = 0;
        double heard = 0, open = 0;                 // the gate
        int hold = 0;
        bool passing = false;
    };
    void aim(bool now);
    void stack(double bass, double mid, double treble);
    double step(double volts);

    double rate_ = 0, fast_ = 0;
    // where the knobs are, on their smooth way to where they were put
    double knobs_[11]{};
    double drive_[kStages]{}, trim_[kStages]{}, lively_ = 0, post_ = 1, gain_ = 1, level_ = 1;
    double solved_[4][4]{};                         // the tone stack: output and three capacitors from input and the same three
    double stackAt_[3]{-1, -1, -1};
    int shape_ = -1, until_ = 0;
    std::array<Biquad, 11> box_{};
    State state_;
    Oversampler over_;
    double peak_ = 0;
};

} // namespace amp

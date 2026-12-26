// A guitar amplifier in the manner of small combos of the early 1960s. Same input and settings give the same audio, whatever the block size.
//
// The circuit is modeled stage by stage: tube current curves, load lines, coupling and cathode capacitors, grids that conduct, a push-pull
// pair into a reactive speaker load, and a supply that sinks when the power tubes ask for much. The component values are typical of the kind.
// They were not measured on an original, and the cabinet is a design of ours, not a recording.
#pragma once
#include <array>
#include <vector>

namespace amp {

enum class Cabinet { off, warm, balanced, bright };

struct Settings {
    double input = 0;       // dB. At 0, full scale is a guitar signal of 1.4 V
    bool bright = false;    // the other channel: less bass before the volume, more treble around it
    double volume = 0.4;    // 0 to 1, as the numbers on the knob
    double tone = 0.5;      // 0 to 1
    double speed = 0.4;     // tremolo, 0 to 1: 2 to 10 Hz
    double intensity = 0;   // tremolo, 0 to 1
    Cabinet cabinet = Cabinet::balanced;
    double output = 0;      // dB, after everything
    double sag = 0.5;       // 0 to 1
    double bias = 0.5;      // 0 is cold, 1 is hot
    int variation = 0;      // 0 to 7: another amplifier from the same shelf
};
constexpr int kVariations = 8;

/// A curve that is worked out once and then only looked up.
struct Curve {
    double low = 0, scale = 1;
    std::vector<double> at;
    double operator()(double x) const {
        const double p = (x - low) * scale;
        if (!(p > 0))
            return at.front();
        const auto i = size_t(p);
        return i + 1 >= at.size() ? at.back() : at[i] + (p - double(i)) * (at[i + 1] - at[i]);
    }
};

struct Biquad {
    double b0 = 1, b1 = 0, b2 = 0, a1 = 0, a2 = 0, s1 = 0, s2 = 0;
    double operator()(double x) {
        const double y = b0 * x + s1;
        s1 = b1 * x - a1 * y + s2;
        s2 = b2 * x - a2 * y;
        return y;
    }
};

class Amp {
public:
    Settings settings;
    void prepare(double sampleRate); // takes memory and time. Starts warmed up and silent
    void reset();                    // back to that silence, without taking memory
    void process(const float* in, float* out, int frames);
    int latency() const { return latency_; }
    double inputPeak() const { return peak_; } // volts at the first grid, falling slowly
    double supply() const { return state_.supply; } // volts

private:
    /// Everything that remembers. Copying it is how the amplifier is reset.
    struct State {
        double inputDc = 0, inputHigh = 0;
        double cathode1 = 0, couple1 = 0, bright = 0, brightFlow = 0, dark = 0, darkFlow = 0, grid2 = 0, grid2Flow = 0;
        double cathode2 = 0, couple2 = 0, couplePlus = 0, coupleMinus = 0, highPlus = 0, highMinus = 0;
        double supply = 0, screen = 0, flow = 0, speaker = 0;
        double coneCap = 0, coneCapFlow = 0, coneCoil = 0, coneCoilVolts = 0, voice = 0, voiceVolts = 0, tremolo = 0;
        double outDc = 0;
    };
    void build();
    void aim(bool now);
    void network();
    double step(double volts);
    double cabinet(double x);

    double rate_ = 0, fast_ = 0, dt_ = 0;
    int factor_ = 4, latency_ = 0, variation_ = -1;
    double part_[12]{}; // how far each component is from its printed value
    Curve plate1_, plate2_, grid_, invertPlus_, invertMinus_, power_, powerGrid_;
    double rest1_ = 0, rest2_ = 0, restPlus_ = 0, restMinus_ = 0;
    // where the knobs are, on their smooth way to where they were put
    double gain_ = 1, volume_ = 0, tone_ = 0, depth_ = 0, level_ = 1, sag_ = 0, bias_ = 0, brightMix_ = 0, pace_ = 0;
    double n_[8]{}; // the solved volume and tone network
    int shape_ = -1;
    std::array<Biquad, 8> box_{};
    State state_, warm_;
    double peak_ = 0;
    std::vector<double> taps_, up_, down_;
    size_t upAt_ = 0, downAt_ = 0;
    int until_ = 0;
};

} // namespace amp

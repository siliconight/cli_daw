#include "heavy.h"

namespace amp {
namespace {

constexpr double kTau = 2 * std::numbers::pi;
constexpr int kKnobStep = 16;                    // fast samples between two looks at the knobs
constexpr double kVolts = 0.1 / 0.12589254117941673; // of a full-scale sample: -18 dBFS RMS is 0.1 V

struct Design {
    double drive, below, above, plus, minus; // gain for small signals, Hz of its two filters, and how far it can go up and down
};
// Bass is taken out between the stages and not at the end. What the low strings do not overload stays tight.
constexpr Design kDesign[5] = {{2.0, 25, 14e3, 1.4, 1.3}, {4.0, 100, 10e3, 1.1, 0.9}, {5.0, 160, 8e3, 0.9, 0.55}, {2.5, 70, 9e3, 1.1, 0.85}, {1.2, 35, 12e3, 1.8, 1.7}};

double saturate(double x, double plus, double minus) { return x >= 0 ? plus * std::tanh(x / plus) : minus * std::tanh(x / minus); }

/// The part of the way that a one-pole filter goes in one sample.
double pace(double hz, double rate) { return 1 - std::exp(-kTau * hz / rate); }

} // namespace

/// Three knobs in one passive network, as guitar amplifiers have it: a small capacitor for the treble, a resistor to two larger ones for bass and
/// middle, and three pots that load each other. It is solved as a whole with the trapezoidal rule, so it is stable at every setting.
void HeavyAmp::stack(double bass, double mid, double treble) {
    const double r1 = 250e3, r2 = 1e6, r3 = 25e3, slope = 39e3, source = 1.3e3;
    const double c[3] = {250e-12, 22e-9, 22e-9};
    const double l = std::pow(bass, 2.2) * r2 + 100, up = (1 - mid) * r3 + 50, down = mid * r3 + 50;
    // Nodes: 0 after the source, 1 top of treble, 2 between slope and capacitors, 3 bottom of treble, 4 top of middle, 5 its slider
    double g[6][7 + 3]{};
    const auto wire = [&](int a, int b, double siemens) {
        g[a][a] += siemens;
        if (b >= 0)
            g[b][b] += siemens, g[a][b] -= siemens, g[b][a] -= siemens;
    };
    double cap[3];
    const int from[3] = {0, 2, 2}, to[3] = {1, 3, 5};
    for (int i = 0; i < 3; ++i)
        wire(from[i], to[i], cap[i] = 2 * c[i] * fast_);
    wire(0, -1, 1 / source), wire(0, 2, 1 / slope), wire(1, 3, 1 / r1), wire(3, 4, 1 / l), wire(4, 5, 1 / up), wire(5, -1, 1 / down);
    g[0][6] = 1 / source; // what the input feeds, then what each capacitor remembers
    for (int i = 0; i < 3; ++i)
        g[from[i]][7 + i] += 1, g[to[i]][7 + i] -= 1;
    for (int p = 0; p < 6; ++p) { // every pivot is positive, because each node leads to ground
        const double d = 1 / g[p][p];
        for (double& x : g[p])
            x *= d;
        for (int row = 0; row < 6; ++row)
            if (const double f = g[row][p]; row != p && f != 0)
                for (int k = p; k < 10; ++k)
                    g[row][k] -= f * g[p][k];
    }
    for (int k = 0; k < 4; ++k) {
        solved_[0][k] = treble * g[1][6 + k] + (1 - treble) * g[3][6 + k];
        for (int i = 0; i < 3; ++i)
            solved_[1 + i][k] = 2 * cap[i] * (g[from[i]][6 + k] - g[to[i]][6 + k]) - (k == 1 + i ? 1 : 0);
    }
}

void HeavyAmp::prepare(double sampleRate) {
    rate_ = sampleRate;
    over_.prepare(rate_);
    fast_ = rate_ * over_.factor();
    shape_ = -1;
    reset();
}

void HeavyAmp::reset() {
    state_ = {};
    for (auto& b : box_)
        b.s1 = b.s2 = 0;
    over_.reset();
    until_ = 0;
    peak_ = 0;
    aim(true);
}

/// Moves every knob a little toward where it was put, or all the way.
void HeavyAmp::aim(bool now) {
    const auto& s = settings;
    const double go = now ? 1 : 1 - std::exp(-kKnobStep / fast_ / 0.02);
    const double goals[11] = {s.pre, s.post, s.bass, s.mid, s.treble, s.presence, s.resonance, s.sag, s.lively && s.channel != Channel::lead ? 1.0 : 0.0,
                              s.channel == Channel::rhythm ? 0.0 : s.channel == Channel::crunch ? 0.5 : 1.0, s.gate};
    for (int i = 0; i < 11; ++i)
        knobs_[i] += go * (std::clamp(goals[i], 0.0, 1.0) - knobs_[i]);
    gain_ += go * (kVolts * std::pow(10, s.input / 20) - gain_);
    level_ += go * (std::pow(10, s.output / 20) - level_);

    // The gain knob turns two places at once, so no stage has to do everything. The channels differ in how hard the middle stages work.
    const double turn = std::pow(10, (knobs_[0] - 0.4) * 1.5), hot = knobs_[9];
    for (int i = 0; i < kStages; ++i)
        drive_[i] = kDesign[i].drive, trim_[i] = 1;
    drive_[1] *= turn;
    drive_[2] *= std::pow(turn, 0.5) * (hot < 0.5 ? 0.42 + 0.06 * hot : 0.45 + 1.1 * (hot - 0.5));
    drive_[3] *= 0.65 + 0.35 * hot;
    trim_[1] = 0.62, trim_[2] = 0.72, trim_[3] = 0.8;
    lively_ = knobs_[8] * (2.2 - 1.6 * knobs_[0]);
    post_ = 14 * std::pow(10, (knobs_[1] - 0.3) * 1.6);

    if (std::abs(knobs_[2] - stackAt_[0]) + std::abs(knobs_[3] - stackAt_[1]) + std::abs(knobs_[4] - stackAt_[2]) > 1e-5 || now) {
        for (int i = 0; i < 3; ++i)
            stackAt_[i] = knobs_[2 + i];
        stack(knobs_[2], knobs_[3], knobs_[4]);
    }
    if (shape_ != int(s.cabinet)) {
        shape_ = int(s.cabinet);
        // A closed box with four twelve-inch speakers and a microphone close to one of them.
        const double side = s.cabinet == Microphone::dark ? -1 : s.cabinet == Microphone::bright ? 1 : 0;
        const Biquad wanted[11] = {
            filter(Shape::below, 75, 0.71, 0, rate_),
            filter(Shape::peak, 115, 0.9, 5.0 - 0.8 * side, rate_),        // the closed box
            filter(Shape::peak, 500, 0.7, -3.0 - 0.7 * side, rate_),
            filter(Shape::peak, 215, 5, 1.6, rate_),                       // short resonances of wood and cone
            filter(Shape::peak, 860, 6, 1.8, rate_), filter(Shape::peak, 1480, 7, -2.0, rate_),
            filter(Shape::peak, 2300 + 250 * side, 0.9, 5.5 + 1.3 * side, rate_), // the cone breaks up
            filter(Shape::peak, 3150, 5, 2.2, rate_),
            filter(Shape::peak, 4300, 2.5, -2.5, rate_),
            filter(Shape::above, 6000 + 700 * side, 0.54, 0, rate_), filter(Shape::above, 6000 + 700 * side, 1.31, 0, rate_)};
        for (size_t i = 0; i < box_.size(); ++i) {
            const double s1 = box_[i].s1, s2 = box_[i].s2;
            box_[i] = wanted[i];
            box_[i].s1 = s1, box_[i].s2 = s2;
        }
    }
}

double HeavyAmp::step(double x) {
    State& s = state_;
    s.early += pace(1400, fast_) * (x - s.early);
    x += lively_ * (x - s.early);
    for (int i = 0; i < kStages; ++i) {
        const Design& d = kDesign[i];
        Stage& now = s.stage[size_t(i)];
        now.low += pace(d.below, fast_) * (x - now.low);
        // A stage that was driven too far leans to one side until it has recovered. That is the bloom after a hard stroke.
        const double u = drive_[i] * (x - now.low), bias = -0.22 * d.minus * now.memory / (now.memory + 1.5);
        const double over = std::min(8.0, std::max(0.0, std::abs(u) - 1.5 * d.plus));
        now.memory += (1 - std::exp(-1 / ((over > now.memory ? 0.003 : 0.07) * fast_))) * (over - now.memory);
        const double y = saturate(u + bias, d.plus, d.minus) - saturate(bias, d.plus, d.minus);
        now.high += pace(d.above, fast_) * (y - now.high);
        x = -now.high * trim_[i]; // each stage turns the signal over, so the lean of one is not the lean of all
    }

    const double in[4] = {x, s.held[0], s.held[1], s.held[2]};
    double out[4];
    for (int i = 0; i < 4; ++i)
        out[i] = solved_[i][0] * in[0] + solved_[i][1] * in[1] + solved_[i][2] * in[2] + solved_[i][3] * in[3];
    for (int i = 0; i < 3; ++i)
        s.held[i] = out[1 + i];

    // The power section corrects itself with its own output. Presence and resonance take the highs and the lows out of that correction.
    // The way back is one fast sample long. Its gain stays below 0.62, and each part of the section has a slope of at most 1, so it cannot run away.
    s.couple += pace(30, fast_) * (out[0] - s.couple);
    s.top += pace(2600, fast_) * (s.last - s.top);
    s.bottomHigh += pace(140, fast_) * (s.last - s.bottomHigh);
    s.bottomLow += pace(70, fast_) * (s.bottomHigh - s.bottomLow);
    const double back = 0.62 * (s.last - 0.9 * knobs_[5] * (s.last - s.top) - 1.6 * knobs_[6] * (s.bottomHigh - s.bottomLow));
    const double error = saturate(post_ * (out[0] - s.couple), 2.6, 2.4) - back;
    const double y = s.supply * saturate(error / s.supply, 1.0, 0.97);
    const double asked = std::min(1.0, std::abs(y));
    const double goal = std::max(0.85, 1 - 0.12 * knobs_[7] * asked);
    s.supply += (1 - std::exp(-1 / ((goal < s.supply ? 0.010 : 0.100) * fast_))) * (goal - s.supply);
    s.last = y;
    s.dc += pace(12, fast_) * (y - s.dc);
    return y - s.dc;
}

void HeavyAmp::process(const float* in, float* out, int frames) {
    const double fall = std::exp(-1 / (0.4 * rate_)), rise = 1 - std::exp(-1 / (0.0005 * rate_)), release = std::exp(-1 / (0.1 * rate_)), sink = std::exp(-1 / (0.02 * rate_));
    for (int n = 0; n < frames; ++n) {
        double x = std::isfinite(in[n]) ? std::clamp(double(in[n]), -64.0, 64.0) : 0;
        State& s = state_;
        s.heard = std::max(std::abs(x) * gain_ / kVolts, s.heard * sink);
        if (knobs_[10] > 0.001) {
            const double shut = std::pow(10, (-90 + 60 * knobs_[10]) / 20);
            if (s.heard > (s.passing ? shut * 0.5 : shut))
                s.passing = true, s.hold = int(0.02 * rate_);
            else if (s.passing && --s.hold <= 0)
                s.passing = false;
            s.open = s.passing ? s.open + rise * (1 - s.open) : s.open * release;
            x *= std::max(1e-4, s.open);
        }
        const double y = over_(x, [this](double raised) {
            if (--until_ <= 0) {
                aim(false);
                until_ = kKnobStep;
            }
            const double volts = raised * gain_;
            peak_ = std::max(std::abs(volts), peak_);
            return step(volts);
        });
        peak_ *= fall;
        double heard = y;
        if (settings.cabinet != Microphone::off)
            for (auto& b : box_)
                heard = b(heard);
        out[n] = float(heard * level_ * 0.5);
    }
}

} // namespace amp

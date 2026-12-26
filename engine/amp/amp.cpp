#include "amp.h"
#include <algorithm>
#include <cmath>
#include <numbers>

namespace amp {
namespace {

constexpr double kPi = std::numbers::pi;
constexpr double kFullScale = 1.4; // volts
constexpr int kKnobStep = 16;      // fast samples between two looks at the knobs

double softplus(double x) { return x > 40 ? x : std::log1p(std::exp(x)); }

/// Current through a small-signal triode (Koren's equation for a 12AX7), in amperes.
double triode(double grid, double plate) {
    if (plate <= 0)
        return 0;
    const double e = plate / 600 * softplus(600 * (1.0 / 100 + grid / std::sqrt(300 + plate * plate)));
    return 2 * std::pow(e, 1.4) / 1060;
}

/// Current that a power tube of the 6V6 kind would pass with plenty of plate voltage.
double beam(double grid, double screen) {
    const double e = screen / 41.16 * softplus(41.16 * (1 / 12.67 + grid / screen));
    return std::pow(e, 1.31) / 1060 * kPi;
}

/// Current that a grid takes once it is no longer negative.
double conducts(double grid, double ohms) { return 0.12 * softplus((grid + 0.1) / 0.12) / ohms; }

template <typename F> Curve curve(double low, double high, int count, F f) {
    Curve c;
    c.low = low;
    c.scale = (count - 1) / (high - low);
    c.at.resize(size_t(count));
    for (int i = 0; i < count; ++i)
        c.at[size_t(i)] = f(low + i / c.scale);
    return c;
}

/// The x between low and high where a rising function passes zero.
template <typename F> double zero(double low, double high, F f) {
    for (int i = 0; i < 36; ++i) {
        const double middle = (low + high) / 2;
        (f(middle) > 0 ? high : low) = middle;
    }
    return (low + high) / 2;
}

/// Plate voltage of a triode with a resistor to the supply, for each voltage between grid and cathode.
Curve loaded(double supply, double ohms) {
    return curve(-9, 3, 3001, [=](double grid) {
        return zero(0, supply, [=](double plate) { return plate - supply + ohms * triode(grid, plate); });
    });
}

/// The grid's voltage behind a source with some resistance: it stops rising where the grid begins to conduct.
Curve clamped(double low, double high, double source, double ohms) {
    return curve(low, high, 4001, [=](double open) {
        return zero(low - 1, high, [=](double grid) { return grid - open + source * conducts(grid, ohms); });
    });
}

enum class Shape { peak, below, above }; // a bell, a cut below, a cut above
Biquad filter(Shape shape, double hz, double q, double db, double rate) {
    const double w = 2 * kPi * std::min(hz, 0.45 * rate) / rate, c = std::cos(w), alpha = std::sin(w) / (2 * q), a = std::pow(10, db / 40);
    Biquad f;
    double a0 = 1 + alpha;
    if (shape == Shape::peak) {
        a0 = 1 + alpha / a;
        f.b0 = (1 + alpha * a) / a0, f.b1 = -2 * c / a0, f.b2 = (1 - alpha * a) / a0, f.a2 = (1 - alpha / a) / a0;
    } else {
        const double s = shape == Shape::below ? 1 + c : 1 - c;
        f.b0 = f.b2 = s / 2 / a0, f.b1 = (shape == Shape::below ? -s : s) / a0, f.a2 = (1 - alpha) / a0;
    }
    f.a1 = -2 * c / a0;
    return f;
}

// Component values. Typical of the kind, in ohms and farads.
constexpr double kPlate = 100e3, kCathode = 1500, kBypass = 25e-6, kStop = 68e3, kPot = 1e6;
constexpr double kPreamp = 250, kSupply = 345, kPlateOut = 38e3;
constexpr double kLoad = 2000;       // what each power tube sees of the speaker, at middle frequencies
constexpr double kBiasVolts = -25.5;
constexpr double kPowerLeak = 220e3, kPowerSource = 47e3;
constexpr double kFeedback = 0.002; // of the speaker's voltage, back to the inverter, which turns it over

} // namespace

void Amp::build() {
    // Eight amplifiers of the same model. Their parts differ within what is printed on them, and stay that way.
    unsigned seed = 0x9E37u + unsigned(variation_) * 7919u;
    for (double& p : part_) {
        seed = seed * 1664525u + 1013904223u;
        p = variation_ ? 1 + 0.07 * (2 * double(seed >> 8) / double(1u << 24) - 1) : 1;
    }
    plate1_ = loaded(kPreamp * part_[0], kPlate * part_[1]);
    plate2_ = loaded(kPreamp * 1.08 * part_[2], kPlate * part_[3]);
    grid_ = clamped(-60, 60, 90e3, 2700);
    power_ = curve(-140, 12, 8001, [](double grid) { return beam(grid, 325); });
    powerGrid_ = clamped(-260, 160, 1 / (1 / kPowerSource + 1 / kPowerLeak), 1100);

    // The phase inverter: two triodes on one long tail. When one takes more current, the other gets less.
    const double tail = 7.3e3, own = 470, ohmsPlus = 82e3 * part_[4], ohmsMinus = 100e3 * part_[5], volts = 285;
    const auto passes = [=](double grid, double ohms, double cathode) {
        const double plate = zero(0, volts - cathode, [=](double v) { return v - (volts - cathode) + ohms * triode(grid, v); });
        return triode(grid, plate);
    };
    const double resting = zero(0, 5e-3, [&](double i) { return i - passes(-i * own, ohmsPlus, i * (own + tail)) - passes(-i * own, ohmsMinus, i * (own + tail)); });
    const double held = resting * tail;
    const auto cathode = [&](double in) {
        return zero(0, 200, [&](double k) { return k - (own + tail) * (passes(held + in - k, ohmsPlus, k) + passes(held - k, ohmsMinus, k)); });
    };
    invertPlus_ = invertMinus_ = curve(-40, 40, 801, cathode);
    for (size_t i = 0; i < invertPlus_.at.size(); ++i) {
        const double in = -40 + double(i) / invertPlus_.scale, k = invertPlus_.at[i];
        invertPlus_.at[i] = volts - ohmsPlus * passes(held + in - k, ohmsPlus, k);
        invertMinus_.at[i] = volts - ohmsMinus * passes(held - k, ohmsMinus, k);
    }
}

void Amp::prepare(double sampleRate) {
    rate_ = sampleRate;
    factor_ = sampleRate < 80e3 ? 4 : sampleRate < 170e3 ? 2 : 1;
    fast_ = rate_ * factor_;
    dt_ = 1 / fast_;
    // One steep filter on the way up and one on the way down. Together they delay by a whole number of samples.
    const int half = 32 * factor_ / 2, count = 2 * half + 1;
    taps_.assign(factor_ > 1 ? size_t(count) : 1, 1);
    if (factor_ > 1) {
        const double edge = 0.5 * 0.92 / factor_;
        double sum = 0;
        for (int i = 0; i < count; ++i) {
            const double x = i - half, w = 0.42 + 0.5 * std::cos(kPi * x / (half + 1)) + 0.08 * std::cos(2 * kPi * x / (half + 1));
            sum += taps_[size_t(i)] = w * (x == 0 ? 2 * edge : std::sin(2 * kPi * edge * x) / (kPi * x));
        }
        for (double& t : taps_)
            t /= sum;
    }
    latency_ = factor_ > 1 ? 32 : 0;
    up_.assign(taps_.size() * 2, 0);
    down_.assign(taps_.size() * 2, 0);
    variation_ = std::clamp(settings.variation, 0, kVariations - 1);
    build();

    // Switch it on and wait until every capacitor is charged.
    state_ = {};
    state_.supply = kSupply, state_.screen = kSupply;
    state_.cathode1 = state_.cathode2 = 1.2;
    state_.couple1 = plate1_(-1.2), state_.couple2 = plate2_(-1.2);
    state_.couplePlus = invertPlus_(0) - kBiasVolts, state_.coupleMinus = invertMinus_(0) - kBiasVolts;
    state_.highPlus = state_.highMinus = kBiasVolts;
    aim(true);
    const double wanted = depth_;
    depth_ = 0;
    for (int i = 0; i < int(1.2 * fast_); ++i)
        step(0);
    depth_ = wanted;
    state_.tremolo = 0;
    warm_ = state_;
    reset();
}

void Amp::reset() {
    state_ = warm_;
    aim(true);
    for (auto& b : box_)
        b.s1 = b.s2 = 0;
    std::fill(up_.begin(), up_.end(), 0.0);
    std::fill(down_.begin(), down_.end(), 0.0);
    upAt_ = downAt_ = 0;
    until_ = 0;
    peak_ = 0;
}

/// Moves every knob a little toward where it was put, or all the way.
void Amp::aim(bool now) {
    const double go = now ? 1 : 1 - std::exp(-kKnobStep * dt_ / 0.015);
    const auto to = [go](double& x, double goal) { x += go * (goal - x); };
    to(gain_, kFullScale * std::pow(10, settings.input / 20));
    to(volume_, std::clamp(settings.volume, 0.0, 1.0));
    to(tone_, std::clamp(settings.tone, 0.0, 1.0));
    to(depth_, std::clamp(settings.intensity, 0.0, 1.0));
    to(level_, std::pow(10, settings.output / 20));
    to(sag_, std::clamp(settings.sag, 0.0, 1.0));
    to(bias_, 7 * (std::clamp(settings.bias, 0.0, 1.0) - 0.5));
    to(brightMix_, settings.bright ? 1 : 0);
    to(pace_, 2 * std::pow(5.0, std::clamp(settings.speed, 0.0, 1.0)));
    network();
    if (shape_ != int(settings.cabinet)) {
        shape_ = int(settings.cabinet);
        // An open-back box with one twelve-inch speaker, and a microphone close to it: at the edge of the cone, between, or near the middle.
        const double side = shape_ == int(Cabinet::warm) ? -1 : shape_ == int(Cabinet::bright) ? 1 : 0;
        const Biquad wanted[8] = {
            filter(Shape::below, 72, 0.8, 0, rate_),
            filter(Shape::peak, 118, 1.1, 3.0 - side, rate_),       // the box
            filter(Shape::peak, 430, 0.9, -3.5 - 0.5 * side, rate_), // the back of the cone cancels the front
            filter(Shape::peak, 1250, 1.6, 1.5, rate_),
            filter(Shape::peak, 2350 + 250 * side, 1.5, 5.0 + 1.5 * side, rate_), // the cone breaks up
            filter(Shape::peak, 3500, 4, -3.0, rate_),
            filter(Shape::above, 4600 + 900 * side, 1.05, 0, rate_),
            filter(Shape::above, 5600 + 900 * side, 0.6, 0, rate_)};
        for (size_t i = 0; i < 8; ++i) {
            const double s1 = box_[i].s1, s2 = box_[i].s2;
            box_[i] = wanted[i];
            box_[i].s1 = s1, box_[i].s2 = s2;
        }
    }
}

/// Volume and tone are one network: a pot, a small capacitor around it for treble, and a larger one to ground that takes treble away.
/// The tone pot sits between those two. It is solved as a whole, so each knob changes what the other does.
void Amp::network() {
    const double turn = std::pow(volume_, 2.4) * 0.985 + 0.0004 * volume_; // an audio taper
    const double top = kPot * part_[6] * (1 - turn) + 100, bottom = kPot * part_[6] * turn + 10;
    const double treble = (420e-12 + 180e-12 * brightMix_) * part_[7], dark = 4.7e-9 * part_[8], miller = 120e-12;
    n_[0] = 1 / top;
    n_[1] = 1 / (kPot * (1 - tone_) * (1 - 0.5 * brightMix_) + 2e3 + dt_ / (2 * treble));
    n_[2] = 1 / (kPot * tone_ * tone_ + 15e3 + dt_ / (2 * dark));
    n_[3] = 1 / bottom;
    n_[4] = 2 * miller / dt_;
    n_[5] = dt_ / (2 * treble);
    n_[6] = dt_ / (2 * dark);
    n_[7] = dt_ / ((22e-9 - 17.3e-9 * brightMix_) * part_[9]);
}

double Amp::step(double volts) {
    State& s = state_;
    // First stage. Its cathode capacitor follows the average current, and shifts the bias when the playing is loud.
    s.inputDc += dt_ * 2 * kPi * 12 * (volts - s.inputDc);
    s.inputHigh += std::min(1.0, dt_ * 2 * kPi * 16e3) * (volts - s.inputDc - s.inputHigh);
    const double sunk = s.screen / kSupply;
    const double plate1 = plate1_(grid_(s.inputHigh - s.cathode1));
    s.cathode1 += dt_ * ((kPreamp * part_[0] - plate1) / (kPlate * part_[1]) - s.cathode1 / kCathode) / kBypass;

    // Volume and tone
    const double from = plate1 * sunk - s.couple1, gs = 1 / kPlateOut;
    const double e1 = s.bright + n_[5] * s.brightFlow, e2 = s.dark + n_[6] * s.darkFlow;
    const double g3 = s.grid2 * n_[4] + s.grid2Flow;
    const double a11 = gs + n_[0] + n_[1], a12 = -(n_[0] + n_[1]), a22 = n_[0] + n_[1] + n_[2] + n_[3] + n_[4];
    const double b1 = from * gs + n_[1] * e1, b2 = -n_[1] * e1 + n_[2] * e2 + g3;
    const double det = a11 * a22 - a12 * a12;
    const double head = (b1 * a22 - a12 * b2) / det, wiper = (a11 * b2 - a12 * b1) / det;
    const double i1 = n_[1] * (head - wiper - e1), i2 = n_[2] * (wiper - e2), i3 = n_[4] * wiper - g3;
    s.bright += n_[5] * (i1 + s.brightFlow), s.brightFlow = i1;
    s.dark += n_[6] * (i2 + s.darkFlow), s.darkFlow = i2;
    s.grid2 = wiper, s.grid2Flow = i3;
    s.couple1 += n_[7] * (from - head) * gs;

    // Second stage
    const double plate2 = plate2_(grid_(wiper - s.cathode2));
    s.cathode2 += dt_ * ((kPreamp * 1.08 * part_[2] - plate2) / (kPlate * part_[3]) - s.cathode2 / (kCathode * part_[10])) / kBypass;
    // The way to the inverter holds the lows back, and gives it a part of what the second stage can do.
    const double next = plate2 * sunk - s.couple2;
    s.couple2 += dt_ * next / (1.2e6 * 4.7e-9);
    const double in = (0.055 * next + kFeedback * s.speaker) / sunk;

    // The inverter turns one signal into two. Behind each capacitor, a power tube's grid conducts when it is driven hard. That charges
    // the capacitor, and the tube stays a little colder until it has recovered.
    const double swing = depth_ > 1e-6 ? depth_ * (1 - std::cos(2 * kPi * s.tremolo)) * 0.5 : 0;
    s.tremolo += pace_ * dt_;
    if (s.tremolo >= 1)
        s.tremolo -= 1;
    const double bias = kBiasVolts + bias_ - 17 * swing;
    const auto drive = [&](const Curve& inverter, double& couple, double& high) {
        const double open = inverter(in) * sunk - couple;
        const double thevenin = (open / kPowerSource + bias / kPowerLeak) / (1 / kPowerSource + 1 / kPowerLeak);
        const double grid = powerGrid_(thevenin);
        couple += dt_ * (open - grid) / kPowerSource / 0.047e-6;
        high += std::min(1.0, dt_ * 2 * kPi * 11e3) * (grid - high);
        return high;
    };
    const double strong = std::pow(s.screen / kSupply, 1.31);
    const double plus = strong * power_(drive(invertPlus_, s.couplePlus, s.highPlus) / sunk);
    const double minus = strong * power_(drive(invertMinus_, s.coupleMinus, s.highMinus) * part_[11] / sunk);

    // The load: a voice coil, its inductance, and the resonance of the cone. What it asks for depends on where it is already moving.
    const double coilG = dt_ / (2 * 0.17) + 1 / (1.9 * kLoad);            // inductance, bridged by losses
    const double coneC = 2 * 0.95e-6 / dt_, coneL = dt_ / (2 * 2.65), coneG = coneC + coneL + 1 / (1.7 * kLoad); // resonance near 100 Hz
    const double coilE = s.voice + dt_ / (2 * 0.17) * s.voiceVolts;
    const double coneE = s.coneCap * coneC + s.coneCapFlow - (s.coneCoil + coneL * s.coneCoilVolts);
    const double z = 0.8 * kLoad + 1 / coilG + 1 / coneG, v0 = coneE / coneG - coilE / coilG;
    const auto knee = [](double v, double& slope) {
        const double r = 1 / std::sqrt(v * v + 35.0 * 35.0);
        slope = 35.0 * 35.0 * r * r * r;
        return v * r;
    };
    // Newton's method, kept between two bounds that close in. The function always rises, so there is one answer.
    double low = -plus - minus, high = plus + minus, i = std::clamp(s.flow, low, high);
    for (int n = 0; n < 40; ++n) {
        const double v = z * i + v0;
        double da, db;
        const double ka = knee(s.supply - v, da), kb = knee(s.supply + v, db);
        const double error = i - plus * ka + minus * kb;
        (error > 0 ? high : low) = i;
        double better = i - error / (1 + z * (plus * da + minus * db));
        if (!(better > low && better < high))
            better = (low + high) / 2;
        const double moved = better - i;
        i = better;
        if (std::abs(moved) < 1e-9)
            break;
    }
    s.flow = i;
    const double cone = (i + coneE) / coneG, coil = (i - coilE) / coilG;
    const double capFlow = coneC * (cone - s.coneCap) - s.coneCapFlow;
    s.coneCap = cone, s.coneCapFlow = capFlow;
    s.coneCoil += coneL * (cone + s.coneCoilVolts), s.coneCoilVolts = cone;
    s.voice += dt_ / (2 * 0.17) * (coil + s.voiceVolts), s.voiceVolts = coil;
    const double v = 0.8 * kLoad * i + cone + coil;
    s.speaker = v;

    // The supply sinks when the tubes ask for current, and takes longer to come back than to go.
    const double asked = plus + minus, ohms = 60 + 700 * sag_;
    const double goal = kSupply + 0.052 * ohms - ohms * asked;
    s.supply += dt_ / (goal < s.supply ? 0.018 : 0.075) * (std::max(120.0, goal) - s.supply);
    s.screen += dt_ / 0.022 * (s.supply - s.screen);
    s.outDc += dt_ * 2 * kPi * 18 * (v - s.outDc);
    return (v - s.outDc) / 400;
}

double Amp::cabinet(double x) {
    if (shape_ == int(Cabinet::off))
        return x;
    for (auto& b : box_)
        x = b(x);
    return x;
}

void Amp::process(const float* in, float* out, int frames) {
    const size_t count = taps_.size();
    const double fall = std::exp(-1 / (0.4 * rate_));
    for (int n = 0; n < frames; ++n) {
        const double x = std::isfinite(in[n]) ? std::clamp(double(in[n]), -64.0, 64.0) : 0;
        double y = 0;
        for (int f = 0; f < factor_; ++f) {
            if (--until_ <= 0) {
                aim(false);
                until_ = kKnobStep;
            }
            double raised = x;
            if (factor_ > 1) { // the samples between are zeros, so only every fourth tap has work
                upAt_ = upAt_ ? upAt_ - 1 : count - 1;
                up_[upAt_] = up_[upAt_ + count] = f ? 0 : x * factor_;
                raised = 0;
                for (size_t t = size_t(f); t < count; t += size_t(factor_))
                    raised += taps_[t] * up_[upAt_ + t];
            }
            const double volts = raised * gain_;
            peak_ = std::max(std::abs(volts), peak_);
            y = step(volts);
            if (factor_ > 1) {
                downAt_ = downAt_ ? downAt_ - 1 : count - 1;
                down_[downAt_] = down_[downAt_ + count] = y;
            }
        }
        peak_ *= fall;
        if (factor_ > 1) {
            y = 0;
            for (size_t t = 0; t < count; ++t)
                y += taps_[t] * down_[downAt_ + t];
        }
        out[n] = float(cabinet(y) * level_);
    }
}

} // namespace amp

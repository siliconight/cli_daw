// What our amplifiers share: filters, and a way to work at a higher rate, where distortion does not fold back into the sound.
#pragma once
#include <algorithm>
#include <cmath>
#include <numbers>
#include <vector>

namespace amp {

struct Biquad {
    double b0 = 1, b1 = 0, b2 = 0, a1 = 0, a2 = 0, s1 = 0, s2 = 0;
    double operator()(double x) {
        const double y = b0 * x + s1;
        s1 = b1 * x - a1 * y + s2;
        s2 = b2 * x - a2 * y;
        return y;
    }
};

enum class Shape { peak, below, above }; // a bell, a cut below, a cut above
inline Biquad filter(Shape shape, double hz, double q, double db, double rate) {
    const double w = 2 * std::numbers::pi * std::min(hz, 0.45 * rate) / rate, c = std::cos(w), alpha = std::sin(w) / (2 * q), a = std::pow(10, db / 40);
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

/// One steep filter on the way up and one on the way down. Together they delay by a whole number of samples.
class Oversampler {
public:
    void prepare(double rate) {
        factor_ = rate < 80e3 ? 4 : rate < 170e3 ? 2 : 1;
        const int half = 32 * factor_ / 2, count = 2 * half + 1;
        taps_.assign(factor_ > 1 ? size_t(count) : 1, 1);
        if (factor_ > 1) {
            constexpr double pi = std::numbers::pi;
            const double edge = 0.5 * 0.92 / factor_;
            double sum = 0;
            for (int i = 0; i < count; ++i) {
                const double x = i - half, w = 0.42 + 0.5 * std::cos(pi * x / (half + 1)) + 0.08 * std::cos(2 * pi * x / (half + 1));
                sum += taps_[size_t(i)] = w * (x == 0 ? 2 * edge : std::sin(2 * pi * edge * x) / (pi * x));
            }
            for (double& t : taps_)
                t /= sum;
        }
        up_.assign(taps_.size() * 2, 0);
        down_.assign(taps_.size() * 2, 0);
        reset();
    }
    void reset() {
        std::fill(up_.begin(), up_.end(), 0.0);
        std::fill(down_.begin(), down_.end(), 0.0);
        upAt_ = downAt_ = 0;
    }
    int factor() const { return factor_; }
    int latency() const { return factor_ > 1 ? 32 : 0; }

    /// Plays one sample through `step` at the higher rate.
    template <typename F> double operator()(double x, F step) {
        if (factor_ == 1)
            return step(x);
        const size_t count = taps_.size();
        for (int f = 0; f < factor_; ++f) { // the samples between are zeros, so only every fourth tap has work
            upAt_ = upAt_ ? upAt_ - 1 : count - 1;
            up_[upAt_] = up_[upAt_ + count] = f ? 0 : x * factor_;
            double raised = 0;
            for (size_t t = size_t(f); t < count; t += size_t(factor_))
                raised += taps_[t] * up_[upAt_ + t];
            const double y = step(raised);
            downAt_ = downAt_ ? downAt_ - 1 : count - 1;
            down_[downAt_] = down_[downAt_ + count] = y;
        }
        double y = 0;
        for (size_t t = 0; t < count; ++t)
            y += taps_[t] * down_[downAt_ + t];
        return y;
    }

private:
    int factor_ = 4;
    std::vector<double> taps_, up_, down_;
    size_t upAt_ = 0, downAt_ = 0;
};

} // namespace amp

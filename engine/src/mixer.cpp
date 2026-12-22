#include "mixer.h"
#include "error.h"
#include <algorithm>
#include <cmath>
#include <numbers>

namespace daw {

double linear(double db) { return db <= -144.0 ? 0.0 : std::pow(10.0, db / 20.0); }

void DelayLine::resize(size_t samples) {
    for (auto& channel : ring_)
        channel.assign(samples, 0.0f);
    at_ = 0;
}

void DelayLine::run(float* left, float* right, size_t frames) {
    const size_t size = ring_[0].size();
    if (size == 0)
        return;
    for (size_t i = 0; i < frames; ++i) {
        std::swap(left[i], ring_[0][at_]);
        std::swap(right[i], ring_[1][at_]);
        if (++at_ == size)
            at_ = 0;
    }
}

Curve::Curve(std::vector<AutomationPoint> points) : points_(std::move(points)) {
    for (size_t i = 0; i < points_.size(); ++i)
        if (!std::isfinite(points_[i].value) || (i && points_[i].sample < points_[i - 1].sample))
            throw Error("invalid_automation", "Automation points must be valid and in time order.");
}

double Curve::at(int64_t sample) const {
    auto next = std::upper_bound(points_.begin(), points_.end(), sample,
                                 [](int64_t s, const AutomationPoint& p) { return s < p.sample; });
    if (next == points_.begin())
        return next->value;
    const auto& last = *std::prev(next);
    if (next == points_.end() || last.step)
        return last.value;
    return last.value + (next->value - last.value) * double(sample - last.sample) /
                            double(next->sample - last.sample);
}

std::vector<int64_t> Curve::updates(int64_t from, int64_t to) const {
    std::vector<int64_t> times;
    auto next = std::lower_bound(points_.begin(), points_.end(), from,
                                 [](const AutomationPoint& p, int64_t s) { return p.sample < s; });
    for (auto it = next; it != points_.end() && it->sample < to; ++it)
        times.push_back(it->sample);
    for (int64_t t = (std::max<int64_t>(from, 0) + kControlGrid - 1) / kControlGrid * kControlGrid;
         t < to; t += kControlGrid)
        times.push_back(t);
    std::sort(times.begin(), times.end());
    times.erase(std::unique(times.begin(), times.end()), times.end());
    return times;
}

Fader::Fader(double gainDb, double pan, Curve gainOffset, Curve panCurve)
    : gainDb_(gainDb), pan_(pan), gainOffset_(std::move(gainOffset)), panCurve_(std::move(panCurve)) {}

void Fader::gains(int64_t time, double& left, double& right) const {
    const double gain = linear(gainDb_ + (gainOffset_.empty() ? 0.0 : gainOffset_.at(time)));
    const double pan = std::clamp(panCurve_.empty() ? pan_ : panCurve_.at(time), -1.0, 1.0);
    const double quarter = std::numbers::pi / 2;
    left = pan > 0 ? (pan >= 1 ? 0.0 : gain * std::cos(pan * quarter)) : gain;
    right = pan < 0 ? (pan <= -1 ? 0.0 : gain * std::cos(pan * quarter)) : gain;
}

void Fader::run(int64_t time, float* left, float* right, size_t frames) const {
    double l0, r0;
    if (gainOffset_.empty() && panCurve_.empty()) {
        gains(0, l0, r0);
        for (size_t i = 0; i < frames; ++i) {
            left[i] = float(left[i] * l0);
            right[i] = float(right[i] * r0);
        }
        return;
    }
    // Moving straight between grid points avoids audible steps.
    for (size_t i = 0; i < frames;) {
        const int64_t now = time + int64_t(i);
        const int64_t inCell = ((now % kControlGrid) + kControlGrid) % kControlGrid;
        const int64_t cell = now - inCell;
        double l1, r1;
        gains(cell, l0, r0);
        gains(cell + kControlGrid, l1, r1);
        for (int64_t k = inCell; k < kControlGrid && i < frames; ++k, ++i) {
            const double part = double(k) / double(kControlGrid);
            left[i] = float(left[i] * (l0 + (l1 - l0) * part));
            right[i] = float(right[i] * (r0 + (r1 - r0) * part));
        }
    }
}

} // namespace daw

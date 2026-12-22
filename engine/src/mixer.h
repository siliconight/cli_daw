#pragma once
#include <cstdint>
#include <vector>

namespace daw {

using Stereo = std::vector<float>[2];

/// Decibels to a linear factor. -144 dB and below is silence.
double linear(double db);

/// Holds a stereo signal back by a fixed number of samples.
class DelayLine {
public:
    void resize(size_t samples);
    void run(float* left, float* right, size_t frames);

private:
    std::vector<float> ring_[2];
    size_t at_ = 0;
};

struct AutomationPoint {
    int64_t sample = 0;
    double value = 0.0;
    bool step = false; // hold this value until the next point instead of moving towards it
};

/// Control changes are evaluated on a fixed 32-sample grid of the song's own clock, so the
/// result does not depend on the block size.
constexpr int64_t kControlGrid = 32;

class Curve {
public:
    Curve() = default;
    explicit Curve(std::vector<AutomationPoint> points);
    bool empty() const { return points_.empty(); }
    double at(int64_t sample) const;
    /// Samples in [from, to) where a new value should be sent.
    std::vector<int64_t> updates(int64_t from, int64_t to) const;

private:
    std::vector<AutomationPoint> points_;
};

/// Fader and balance. Panning turns the far side down and never boosts the near side.
class Fader {
public:
    Fader(double gainDb, double pan, Curve gainOffset, Curve panCurve);
    void run(int64_t time, float* left, float* right, size_t frames) const;

private:
    void gains(int64_t time, double& left, double& right) const;
    double gainDb_, pan_;
    Curve gainOffset_, panCurve_;
};

} // namespace daw

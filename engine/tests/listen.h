// Test tones for the amplifiers, and ways to look at what comes out.
#pragma once
#include <algorithm>
#include <chrono>
#include <cmath>
#include <complex>
#include <cstdio>
#include <functional>
#include <limits>
#include <vector>

inline int failures = 0;
inline void check(bool ok, const char* what, double value = 0) {
    if (!ok) {
        ++failures;
        std::printf("FAIL: %s (%g)\n", what, value);
    }
}
using Audio = std::vector<float>;
constexpr double kPi = 3.14159265358979323846;

template <typename A, typename S> Audio play_with(const S& s, const Audio& in, int block = 512, double rate = 48000) {
    A a;
    a.settings = s;
    a.prepare(rate);
    Audio out(in.size());
    for (size_t at = 0; at < in.size(); at += size_t(block))
        a.process(in.data() + at, out.data() + at, int(std::min(size_t(block), in.size() - at)));
    return out;
}
inline Audio tone(double hz, double level, double seconds = 1, double rate = 48000) {
    Audio x(size_t(seconds * rate));
    for (size_t i = 0; i < x.size(); ++i)
        x[i] = float(level * std::sin(2 * kPi * hz * double(i) / rate));
    return x;
}
/// Strength of one frequency in the second half.
inline double at(const Audio& x, double hz, double rate = 48000) {
    const size_t half = x.size() / 2;
    std::complex<double> sum = 0;
    for (size_t i = 0; i < half; ++i) {
        const double w = 0.42 - 0.5 * std::cos(2 * kPi * double(i) / double(half)) + 0.08 * std::cos(4 * kPi * double(i) / double(half));
        sum += double(x[half + i]) * w * std::polar(1.0, -2 * kPi * hz * double(i) / rate);
    }
    return std::abs(sum) / double(half) / 0.21;
}
inline double grit(const Audio& x, double hz) {
    double sum = 0;
    for (int k = 2; k < 12; ++k)
        sum += std::pow(at(x, k * hz), 2);
    return std::sqrt(sum) / at(x, hz);
}
inline double rms(const Audio& x, double from, double to, double rate = 48000) {
    double sum = 0;
    const size_t a = size_t(from * rate), b = size_t(to * rate);
    for (size_t i = a; i < b; ++i)
        sum += double(x[i]) * x[i];
    return std::sqrt(sum / double(b - a));
}

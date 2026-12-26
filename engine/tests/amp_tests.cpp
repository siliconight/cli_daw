// Proves that the amplifier behaves like one. Whether it sounds good is for ears to say.
#include "amp.h"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <complex>
#include <cstdio>
#include <functional>
#include <limits>

using namespace amp;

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

Audio play(const Settings& s, const Audio& in, int block = 512, double rate = 48000) {
    Amp a;
    a.settings = s;
    a.prepare(rate);
    Audio out(in.size());
    for (size_t at = 0; at < in.size(); at += size_t(block))
        a.process(in.data() + at, out.data() + at, int(std::min(size_t(block), in.size() - at)));
    return out;
}
Audio tone(double hz, double level, double seconds = 1, double rate = 48000) {
    Audio x(size_t(seconds * rate));
    for (size_t i = 0; i < x.size(); ++i)
        x[i] = float(level * std::sin(2 * kPi * hz * double(i) / rate));
    return x;
}
/// Strength of one frequency in the second half.
double at(const Audio& x, double hz, double rate = 48000) {
    const size_t half = x.size() / 2;
    std::complex<double> sum = 0;
    for (size_t i = 0; i < half; ++i) {
        const double w = 0.42 - 0.5 * std::cos(2 * kPi * double(i) / double(half)) + 0.08 * std::cos(4 * kPi * double(i) / double(half));
        sum += double(x[half + i]) * w * std::polar(1.0, -2 * kPi * hz * double(i) / rate);
    }
    return std::abs(sum) / double(half) / 0.21;
}
double grit(const Audio& x, double hz) {
    double sum = 0;
    for (int k = 2; k < 12; ++k)
        sum += std::pow(at(x, k * hz), 2);
    return std::sqrt(sum) / at(x, hz);
}
double rms(const Audio& x, double from, double to, double rate = 48000) {
    double sum = 0;
    const size_t a = size_t(from * rate), b = size_t(to * rate);
    for (size_t i = a; i < b; ++i)
        sum += double(x[i]) * x[i];
    return std::sqrt(sum / double(b - a));
}
} // namespace

int main() {
    Settings plain;
    plain.cabinet = Cabinet::off;
    plain.volume = 0.5;

    { // Silence stays silent, even wide open
        Settings loud = plain;
        loud.volume = loud.tone = 1, loud.bright = true;
        const Audio out = play(loud, Audio(48000, 0.0f));
        const double most = std::abs(*std::max_element(out.begin(), out.end(), [](float a, float b) { return std::abs(a) < std::abs(b); }));
        check(most < 1e-6, "silence", most);
    }
    { // Soft playing is clean, hard playing breaks up, and it does so gradually
        double before = 0;
        for (double level : {0.01, 0.03, 0.1, 0.3}) {
            const double g = grit(play(plain, tone(220, level)), 220);
            check(g > before, "more force gives more grit", g);
            before = g;
        }
        check(grit(play(plain, tone(220, 0.01)), 220) < 0.02, "soft playing is clean", grit(play(plain, tone(220, 0.01)), 220));
        check(before > 0.2, "hard playing breaks up", before);
        const double soft = at(play(plain, tone(220, 0.01)), 220), hard = at(play(plain, tone(220, 0.3)), 220);
        check(hard / soft < 12, "it compresses: thirty times the input is far from thirty times the output", hard / soft);
    }
    { // The guitar's own volume cleans it up again
        Settings up = plain;
        up.volume = 0.8;
        check(grit(play(up, tone(220, 0.15)), 220) > 5 * grit(play(up, tone(220, 0.01)), 220), "turning the guitar down restores clarity");
    }
    { // The supply sinks under a burst, and the sag knob decides how far
        const auto sinks = [&](double sag) {
            Amp a;
            a.settings = plain;
            a.settings.volume = 0.8, a.settings.sag = sag;
            a.prepare(48000);
            const double rest = a.supply();
            Audio x = tone(110, 0.4, 0.4), y(x.size());
            a.process(x.data(), y.data(), int(x.size()));
            const double sunk = rest - a.supply();
            Audio quiet(24000, 0.0f), z(24000);
            a.process(quiet.data(), z.data(), 24000);
            check(std::abs(a.supply() - rest) < 3, "the supply recovers", a.supply() - rest);
            return sunk;
        };
        const double little = sinks(0), much = sinks(1);
        check(little < 12 && much > 25 && much < 90, "sag", much);
    }
    { // Tremolo moves the level, and less of it is left when the power tubes are driven
        Settings t = plain;
        t.intensity = 0.8, t.speed = 0.5;
        const auto moves = [&](double level) {
            const Audio x = play(t, tone(330, level, 2));
            double low = 1e9, high = 0;
            for (double s = 1; s < 1.95; s += 0.02) {
                const double r = rms(x, s, s + 0.02);
                low = std::min(low, r), high = std::max(high, r);
            }
            return high / low;
        };
        const double quiet = moves(0.01), loud = moves(0.4);
        check(quiet > 1.5 && quiet < 12, "tremolo is heard", quiet);
        check(loud > 1.01 && loud < quiet, "tremolo goes with the drive", loud);
    }
    { // The tone knob, the channels and the microphone all do what they say
        const auto treble = [&](const Settings& s) { return at(play(s, tone(3000, 0.004)), 3000) / at(play(s, tone(200, 0.004)), 200); };
        Settings dark = plain, clear = plain, bright = plain, warm = plain, near = plain;
        dark.tone = 0, clear.tone = 1, bright.bright = true;
        warm.cabinet = Cabinet::warm, near.cabinet = Cabinet::bright;
        check(treble(dark) < 0.5 * treble(plain) && treble(plain) < treble(clear), "tone", treble(dark) / treble(clear));
        check(treble(bright) > 1.2 * treble(plain), "bright channel", treble(bright) / treble(plain));
        check(treble(near) > 1.3 * treble(warm), "microphone", treble(near) / treble(warm));
        Settings balanced = plain;
        balanced.cabinet = Cabinet::balanced;
        check(at(play(balanced, tone(10000, 0.05)), 10000) < 0.05 * at(play(plain, tone(10000, 0.05)), 10000), "a speaker has no top");
    }
    { // No tones that were never played: neither folded back nor made by an unfinished calculation
        const Audio y = play(plain, tone(3010, 0.3, 1.5));
        const double main = at(y, 3010);
        for (double hz = 45; hz < 20000; hz += 7)
            if (const double off = std::fmod(hz, 3010.0); std::min(off, 3010 - off) > 60 && at(y, hz) > main * 0.004) {
                check(false, "a strange tone", hz);
                break;
            }
    }
    { // The block size changes nothing, and neither does a second run. Odd input does no lasting harm
        Settings s = plain;
        s.volume = 0.7, s.intensity = 0.4, s.cabinet = Cabinet::balanced, s.variation = 3;
        Audio x = tone(147, 0.3, 0.3);
        check(play(s, x, 512) == play(s, x, 37), "block size");
        s.variation = 4;
        check(play(s, x) != play(plain, x), "another amplifier from the shelf");
        x.assign(48000, 0.0f);
        x[10] = std::numeric_limits<float>::quiet_NaN(), x[11] = std::numeric_limits<float>::infinity(), x[12] = 1e30f;
        const Audio y = play(s, x);
        check(std::all_of(y.begin(), y.end(), [](float v) { return std::isfinite(v) && std::abs(v) < 8; }), "odd input");
        check(rms(y, 0.9, 1) < 1e-3, "it calms down", rms(y, 0.9, 1));
    }
    for (double rate : {44100.0, 96000.0, 192000.0}) { // the same amplifier at other rates
        const double here = grit(play(plain, tone(220, 0.1)), 220);
        const Audio y = play(plain, tone(220, 0.1, 1, rate), 512, rate);
        double sum = 0;
        for (int k = 2; k < 12; ++k)
            sum += std::pow(at(y, k * 220, rate), 2);
        check(std::abs(std::sqrt(sum) / at(y, 220, rate) / here - 1) < 0.05, "sample rate", rate);
    }
    { // The delay is what it says
        Amp a;
        a.settings = plain;
        a.prepare(48000);
        Audio x(400, 0.0f), y(400);
        x[100] = 0.02f;
        a.process(x.data(), y.data(), 400);
        const auto most = std::max_element(y.begin(), y.end(), [](float p, float q) { return std::abs(p) < std::abs(q); }) - y.begin();
        check(std::abs(double(most) - 100 - a.latency()) <= 4, "latency", double(most));
    }
    { // Light enough
        const Audio x = tone(110, 0.3, 10);
        Settings s = plain;
        const auto from = std::chrono::steady_clock::now();
        play(s, x);
        const double took = std::chrono::duration<double>(std::chrono::steady_clock::now() - from).count();
        std::printf("10 seconds took %.2f s\n", took);
        check(took < 5, "speed", took);
    }
    std::printf(failures ? "%d amp checks failed\n" : "All amp checks passed\n", failures);
    return failures ? 1 : 0;
}

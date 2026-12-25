#include "error.h"
#include "mixer.h"
#include "timeline.h"
#include "wav_writer.h"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <limits>

using namespace daw;

namespace {
int failures = 0;
void check(bool ok, const char* what) {
    if (!ok) {
        ++failures;
        std::printf("FAIL: %s\n", what);
    }
}
template <typename F> bool throwsCode(const char* code, F&& f) {
    try {
        f();
    } catch (const Error& e) {
        return e.code == code;
    }
    return false;
}
} // namespace

int main() {
    using Kind = ScheduledEvent::Kind;
    {
        // 1,001 tempo changes over an hour never drift from exact arithmetic.
        std::vector<TempoPoint> points;
        int64_t micros = 0;
        for (int i = 0; i <= 1000; ++i)
            points.push_back({i * 960 * 7, 500000 + i * 37});
        TempoMap map(960, 48000, points);
        for (int i = 0; i < 1000; ++i)
            micros += 7 * (500000 + i * 37);
        check(map.toSample(1000 * 960 * 7) == (micros * 48000 + 500000) / 1000000, "many tempo changes");
    }
    {
        DelayLine line;
        line.resize(3);
        float left[] = {1, 2, 3, 4, 5}, right[] = {6, 7, 8, 9, 10};
        line.run(left, right, 2);
        line.run(left + 2, right + 2, 3);
        check(left[2] == 0 && left[3] == 1 && left[4] == 2 && right[4] == 7, "delay line across blocks");
    }
    {
        Curve curve({{100, 0.0}, {200, 1.0, true}, {300, 0.5}});
        check(curve.at(0) == 0.0 && curve.at(150) == 0.5 && curve.at(299) == 1.0 && curve.at(999) == 0.5,
              "automation shape");
        check(throwsCode("invalid_automation", [] { Curve({{5, 0.0}, {4, 0.0}}); }), "automation order");
    }
    {
        float left[64], right[64];
        std::fill_n(left, 64, 1.0f);
        std::fill_n(right, 64, 1.0f);
        Fader(-6.0, 1.0, {}, {}).run(0, left, right, 64);
        check(left[0] == 0.0f && std::abs(right[0] - 0.501187f) < 1e-6f, "pan and gain");
        check(linear(0.0) == 1.0 && linear(-144.0) == 0.0, "decibels");
    }
    {
        // 48 bars of 4/4 at 64 BPM is exactly three minutes.
        TempoMap map(960, 48000, {{0, 937500}});
        check(map.toSample(960) == 45000, "one beat at 64 BPM");
        check(map.toSample(184320) == 8640000, "48 bars at 64 BPM");
        check(map.bpmAtSample(0) == 64.0, "tempo readback");
    }
    {
        TempoMap map(960, 48000, {{0, 500000}, {960, 1000000}});
        check(map.toSample(960) == 24000, "tempo change position");
        check(map.toSample(1920) == 72000, "after tempo change");
        check(std::abs(map.quartersAtSample(72000) - 2.0) < 1e-12, "beats after tempo change");
        check(throwsCode("too_long", [&] { map.toSample(std::numeric_limits<int64_t>::max()); }),
              "overflow is rejected");
        check(throwsCode("invalid_event", [&] { map.toSample(-1); }), "negative tick is rejected");
    }
    check(throwsCode("invalid_tempo", [] { TempoMap(960, 48000, {{0, 0}}); }), "zero tempo");
    {
        TempoMap map(960, 48000, {{0, 500000}});
        auto e = schedule(map, {{0, 0, 0, 60, 100}}, {});
        check(e.size() == 2 && e[1].sample == 1, "zero-length note still ends");
        // The same pitch retriggered: the old note ends first, at the same sample.
        e = schedule(map, {{0, 960, 0, 60, 100}, {480, 960, 0, 60, 100}}, {});
        check(e.size() == 4 && e[1].kind == Kind::NoteOff && e[1].noteId == 0 &&
                  e[2].kind == Kind::NoteOn && e[1].sample == e[2].sample,
              "retrigger order");
        e = schedule(map, {{0, 10, 0, 60, 1}, {0, 99, 0, 60, 2}}, {});
        check(e.size() == 2, "duplicate notes collapse to one");
        // A value for one note finds the note that sounds then, comes after its start, and is dropped where nothing sounds.
        e = schedule(map, {{0, 480, 0, 60, 100}, {480, 480, 0, 60, 100}, {0, 960, 0, 64, 100}},
                     {{0, 0, 11, 0.5, 60}, {480, 0, 11, 0.6, 60}, {480, 0, 11, 0.7, 64}, {960, 0, 11, 0.8, 60}, {10, 1, 11, 0.9, 60}});
        std::vector<std::pair<int32_t, double>> own;
        for (size_t i = 0; i < e.size(); ++i)
            if (e[i].kind == Kind::NoteValue) {
                own.push_back({e[i].noteId, e[i].value});
                check(std::any_of(e.begin(), e.begin() + long(i), [&](const auto& x) { return x.kind == Kind::NoteOn && x.noteId == e[i].noteId; }),
                      "a note begins before it is shaped");
            }
        check(own.size() == 3 && own[0].second == 0.5 && own[1].second == 0.6 && own[2].second == 0.7 && own[0].first != own[1].first &&
                  own[2].first != own[0].first && own[2].first != own[1].first,
              "each value reaches its own note");
        check(throwsCode("invalid_event", [&] { schedule(map, {}, {{0, 0, 11, 0.5, 128}}); }), "value for a pitch out of range");
        check(throwsCode("invalid_event", [&] { schedule(map, {{0, 1, 0, 128, 1}}, {}); }),
              "pitch out of range");
    }
    {
        const auto path = std::filesystem::temp_directory_path() / "daw_engine_test.wav";
        std::filesystem::remove(path);
        const float good[2] = {0.5f, 2.0f};
        const float bad[2] = {0.0f, std::numeric_limits<float>::quiet_NaN()};
        {
            WavWriter wav(path, 48000, SampleFormat::Pcm24, 2);
            wav.write(good, good, 2);
            check(wav.clippedSamples() == 2, "clipping is counted");
            wav.finish();
        }
        check(std::filesystem::file_size(path) == 44 + 12, "24-bit file size");
        check(throwsCode("output_exists", [&] { WavWriter(path, 48000, SampleFormat::Pcm24, 2); }),
              "existing files are never overwritten");
        check(std::filesystem::exists(path), "existing file survives");
        std::filesystem::remove(path);
        check(throwsCode("invalid_audio",
                         [&] {
                             WavWriter wav(path, 48000, SampleFormat::Float32, 2);
                             wav.write(bad, bad, 2);
                         }),
              "NaN is rejected");
        check(!std::filesystem::exists(path), "failed file is removed");
    }
    std::printf(failures ? "%d failed\n" : "all passed\n", failures);
    return failures != 0;
}

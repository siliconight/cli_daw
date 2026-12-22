#include "error.h"
#include "timeline.h"
#include "wav_writer.h"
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

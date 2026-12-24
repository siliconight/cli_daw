#include "playback.h"
#include "error.h"
#include "miniaudio_config.h"
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <string>
#include <thread>
#include <vector>

using nlohmann::json;

namespace daw {
namespace {
using Clock = std::chrono::steady_clock;
constexpr auto kPoll = std::chrono::milliseconds(2);
} // namespace

struct Playback::State {
    ma_context context{};
    ma_device device{};
    bool hasContext = false, hasDevice = false, running = false;
    int64_t rate = 48000;
    std::filesystem::path stopFile;
    std::string record;
    Clock::time_point nextLook{};
    bool stopped = false;

    // Frames written and read since the start. The ring holds the difference.
    std::vector<float> ring;
    size_t capacity = 0;
    std::atomic<uint64_t> written{0}, read{0};
    std::atomic<bool> ending{false}, fadeOut{false}, quiet{false}, lost{false};

    // Only the device's thread uses these until it has ended.
    int64_t waking = 0; // frames of silence left before the sound: some headsets stall briefly as they wake
    std::vector<float> taken; // for tests: what the device was given, in space reserved beforehand
    float gain = 1.0f, ramp = 0.0f, rampUp = 0.0f, rampDown = 0.0f;
    Clock::time_point last{};
    std::atomic<uint64_t> underruns{0}, missing{0}, late{0}, calls{0}, largest{0};
    std::atomic<int64_t> longestGap{0}; // microseconds
    std::atomic<int64_t> firstLate{-1}; // how many frames had been given

    static void onAudio(ma_device* device, void* out, const void*, ma_uint32 frames) {
        static_cast<State*>(device->pUserData)->give(static_cast<float*>(out), frames);
    }
    static void onChange(const ma_device_notification* note) {
        auto* self = static_cast<State*>(note->pDevice->pUserData);
        if (self && note->type == ma_device_notification_type_stopped && !self->quiet)
            self->lost = true;
    }

    int64_t deviceFrames() const {
        return int64_t(device.playback.internalPeriodSizeInFrames) * device.playback.internalPeriods;
    }

    void give(float* out, size_t frames) {
        if (waking > 0) {
            waking -= int64_t(frames);
            std::fill(out, out + frames * 2, 0.0f);
            if (fadeOut)
                quiet = true;
            return;
        }
        const auto now = Clock::now();
        if (calls++ > 0) {
            const int64_t gap = std::chrono::duration_cast<std::chrono::microseconds>(now - last).count();
            longestGap = std::max(longestGap.load(), gap);
            if (gap * int64_t(device.playback.internalSampleRate) > deviceFrames() * 1000000)
                if (late++ == 0)
                    firstLate = int64_t(read.load(std::memory_order_relaxed));
        }
        last = now;
        largest = std::max<uint64_t>(largest, frames);
        const uint64_t at = read.load(std::memory_order_relaxed);
        const bool complete = ending.load(std::memory_order_acquire); // asked before counting, so nothing is missed
        const size_t ready = size_t(std::min<uint64_t>(written.load(std::memory_order_acquire) - at, frames));
        const bool down = fadeOut.load(std::memory_order_relaxed);
        for (size_t i = 0; i < ready; ++i) {
            ramp = down ? std::max(0.0f, ramp - rampDown) : std::min(1.0f, ramp + rampUp);
            const float* frame = &ring[size_t((at + i) % capacity) * 2];
            for (int c = 0; c < 2; ++c)
                out[i * 2 + size_t(c)] = std::clamp(frame[c] * gain * ramp, -1.0f, 1.0f);
        }
        std::fill(out + ready * 2, out + frames * 2, 0.0f);
        taken.insert(taken.end(), out, out + std::min(frames * 2, taken.capacity() - taken.size()));
        read.store(at + ready, std::memory_order_release);
        if (down && (ramp <= 0.0f || ready < frames))
            quiet = true;
        else if (ready < frames) {
            if (complete) {
                quiet = true;
            } else {
                ++underruns;
                missing += frames - ready;
                ramp = 0.0f; // come back softly
            }
        }
    }

    void start() {
        if (ma_device_start(&device) != MA_SUCCESS)
            throw Error("no_audio_device", "The sound device could not be started.");
        running = true;
    }

    /// Ends in silence, and gives the device time to play what it already took.
    void end() {
        if (!running)
            return;
        const auto limit = Clock::now() + std::chrono::seconds(1);
        while (!quiet && !lost && Clock::now() < limit)
            std::this_thread::sleep_for(kPoll);
        std::this_thread::sleep_for(std::chrono::microseconds(deviceFrames() * 1000000 / device.playback.internalSampleRate));
        quiet = true; // from here a stop is expected
        ma_device_stop(&device);
        running = false;
    }

    bool shouldStop() {
        if (!stopped && !stopFile.empty() && Clock::now() >= nextLook) {
            nextLook = Clock::now() + std::chrono::milliseconds(20);
            std::error_code ignored;
            stopped = std::filesystem::exists(stopFile, ignored);
        }
        return stopped;
    }

    ~State() {
        fadeOut = true;
        end();
        if (hasDevice)
            ma_device_uninit(&device);
        if (hasContext)
            ma_context_uninit(&context);
    }
};

Playback::Playback(const json& settings, int64_t sampleRate) : state_(std::make_unique<State>()) {
    auto& s = *state_;
    const int period = settings.value("period", 512);
    const int64_t buffer = settings.value("buffer", sampleRate * 2);
    const double volume = settings.value("volume_db", 0.0);
    if (sampleRate < 8000 || sampleRate > 384000 || period < 64 || period > 8192 || buffer < period * 2 ||
        buffer > sampleRate * 30 || !(volume <= 0.0))
        throw Error("invalid_request", "The playback settings are out of range.");
    s.rate = sampleRate;
    s.capacity = size_t(buffer);
    s.ring.assign(s.capacity * 2, 0.0f);
    s.gain = settings.value("silent", false) ? 0.0f : float(std::pow(10.0, volume / 20));
    s.waking = sampleRate * 3 / 10;
    s.rampUp = 1.0f / (0.010f * float(sampleRate));
    s.rampDown = 1.0f / (0.030f * float(sampleRate));
    if (settings.contains("stop_file")) {
        const std::string path = settings["stop_file"];
        s.stopFile = std::filesystem::path(std::u8string(path.begin(), path.end()));
    }

    s.record = settings.value("record", "");
    if (!s.record.empty())
        s.taken.reserve(size_t(sampleRate) * 60 * 2);

    const ma_backend backend = settings.value("device", "default") == "none" ? ma_backend_null : ma_backend_wasapi;
    if (ma_context_init(&backend, 1, nullptr, &s.context) != MA_SUCCESS)
        throw Error("no_audio_device", "Windows audio is not available.");
    s.hasContext = true;
    ma_device_config config = ma_device_config_init(ma_device_type_playback);
    config.playback.format = ma_format_f32;
    config.playback.channels = 2;
    config.sampleRate = ma_uint32(sampleRate);
    config.periodSizeInFrames = ma_uint32(period);
    config.periods = 3;
    config.wasapi.usage = ma_wasapi_usage_pro_audio; // Windows gives this thread priority over ordinary work
    config.noClip = MA_TRUE;
    config.noPreSilencedOutputBuffer = MA_TRUE;
    config.dataCallback = State::onAudio;
    config.notificationCallback = State::onChange;
    config.pUserData = &s;
    if (ma_device_init(&s.context, &config, &s.device) != MA_SUCCESS)
        throw Error("no_audio_device", "No sound device could be opened.");
    s.hasDevice = true;
}

Playback::~Playback() = default;

bool Playback::push(const float* left, const float* right, size_t frames) {
    auto& s = *state_;
    while (frames > 0) {
        if (s.lost)
            throw Error("audio_device_lost", "The sound device stopped.");
        if (s.shouldStop())
            return false;
        const uint64_t at = s.written.load(std::memory_order_relaxed);
        const size_t room = s.capacity - size_t(at - s.read.load(std::memory_order_acquire));
        const size_t n = std::min(room, frames);
        for (size_t i = 0; i < n; ++i) {
            float* frame = &s.ring[size_t((at + i) % s.capacity) * 2];
            frame[0] = left[i];
            frame[1] = right[i];
        }
        s.written.store(at + n, std::memory_order_release);
        left += n, right += n, frames -= n;
        if (n == room && !s.running)
            s.start(); // the ring is full, so there is a head start
        else if (n == 0)
            std::this_thread::sleep_for(kPoll);
    }
    return true;
}

void Playback::finish() {
    auto& s = *state_;
    if (!s.stopped) {
        s.ending.store(true, std::memory_order_release);
        if (!s.running)
            s.start(); // shorter than the ring
        while (!s.quiet && !s.lost && !s.shouldStop())
            std::this_thread::sleep_for(kPoll);
    }
    if (s.lost)
        throw Error("audio_device_lost", "The sound device stopped.");
    if (s.stopped)
        s.fadeOut = true;
    s.end();
    if (!s.record.empty())
        std::ofstream(std::filesystem::path(std::u8string(s.record.begin(), s.record.end())), std::ios::binary)
            .write(reinterpret_cast<const char*>(s.taken.data()), std::streamsize(s.taken.size() * sizeof(float)));
}

json Playback::report() const {
    const auto& s = *state_;
    return {{"device", s.device.playback.name}, {"device_rate", s.device.playback.internalSampleRate},
            {"device_buffer_frames", s.deviceFrames()}, {"largest_request", s.largest.load()},
            {"buffer_frames", s.capacity}, {"frames_played", s.read.load()}, {"stopped", s.stopped},
            {"underruns", s.underruns.load()}, {"missing_frames", s.missing.load()},
            {"late_calls", s.late.load()}, {"first_late_frame", s.firstLate.load()}, {"longest_gap_ms", double(s.longestGap.load()) / 1000}};
}

} // namespace daw

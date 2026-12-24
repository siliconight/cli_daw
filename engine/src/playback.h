#pragma once
#include <cstddef>
#include <cstdint>
#include <json.hpp>
#include <memory>

namespace daw {

/// Plays audio on a sound device while it is being made. One thread pushes, and the device's own
/// thread takes. That thread never waits, allocates or locks. Sound starts and stops with a short ramp.
class Playback {
public:
    Playback(const nlohmann::json& settings, int64_t sampleRate);
    ~Playback();
    Playback(const Playback&) = delete;
    Playback& operator=(const Playback&) = delete;

    /// Waits for room. Returns false once someone asked to stop.
    bool push(const float* left, const float* right, size_t frames);
    /// Plays what is left, then ends.
    void finish();
    nlohmann::json report() const;

private:
    struct State;
    std::unique_ptr<State> state_;
};

} // namespace daw

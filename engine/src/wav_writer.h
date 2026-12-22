#pragma once
#include <cstdint>
#include <filesystem>
#include <vector>

namespace daw {

enum class SampleFormat { Pcm24, Float32 };

/// Streams stereo audio to a new file. Never overwrites, and refuses NaN or Inf.
/// The file is only valid after finish(); an abandoned file is deleted.
class WavWriter {
public:
    WavWriter(const std::filesystem::path& path, uint32_t sampleRate, SampleFormat format,
              uint64_t frames);
    ~WavWriter();
    WavWriter(const WavWriter&) = delete;
    WavWriter& operator=(const WavWriter&) = delete;

    void write(const float* left, const float* right, size_t frames);
    void finish();
    uint64_t clippedSamples() const { return clipped_; }

private:
    void put(const void* data, size_t bytes);
    std::filesystem::path path_;
    void* file_;
    SampleFormat format_;
    uint64_t expected_;
    uint64_t written_ = 0;
    uint64_t clipped_ = 0;
    bool finished_ = false;
    std::vector<uint8_t> buffer_;
};

} // namespace daw

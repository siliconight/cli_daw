#include "wav_writer.h"
#include "error.h"
#include <cmath>
#include <cstring>
#include <limits>
#include <windows.h>

namespace daw {
namespace {

void append(std::vector<uint8_t>& out, const char* tag) { out.insert(out.end(), tag, tag + 4); }
void append(std::vector<uint8_t>& out, uint64_t value, int bytes) {
    for (int i = 0; i < bytes; ++i)
        out.push_back(static_cast<uint8_t>(value >> (8 * i)));
}

} // namespace

WavWriter::WavWriter(const std::filesystem::path& path, uint32_t sampleRate, SampleFormat format,
                     uint64_t frames)
    : path_(path), file_(INVALID_HANDLE_VALUE), format_(format), expected_(frames) {
    const uint32_t bytesPerSample = format == SampleFormat::Pcm24 ? 3 : 4;
    const uint32_t frameBytes = bytesPerSample * 2;
    if (frames > (std::numeric_limits<uint32_t>::max() - 64) / frameBytes)
        throw Error("too_long", "The audio would exceed the 4 GB WAV limit.");
    const uint32_t dataBytes = static_cast<uint32_t>(frames) * frameBytes;
    file_ = CreateFileW(path.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL,
                        nullptr);
    if (file_ == INVALID_HANDLE_VALUE) {
        const bool exists = GetLastError() == ERROR_FILE_EXISTS;
        throw Error(exists ? "output_exists" : "output_unwritable",
                    exists ? "The output file already exists." : "The output file cannot be created.");
    }
    const bool isFloat = format == SampleFormat::Float32;
    std::vector<uint8_t> header;
    append(header, "RIFF");
    append(header, (isFloat ? 50u : 36u) + dataBytes, 4);
    append(header, "WAVE");
    append(header, "fmt ");
    append(header, isFloat ? 18 : 16, 4);
    append(header, isFloat ? 3 : 1, 2);
    append(header, 2, 2);
    append(header, sampleRate, 4);
    append(header, uint64_t{sampleRate} * frameBytes, 4);
    append(header, frameBytes, 2);
    append(header, bytesPerSample * 8, 2);
    if (isFloat) {
        append(header, 0, 2);
        append(header, "fact");
        append(header, 4, 4);
        append(header, frames, 4);
    }
    append(header, "data");
    append(header, dataBytes, 4);
    try {
        put(header.data(), header.size());
    } catch (...) {
        CloseHandle(file_);
        DeleteFileW(path_.c_str());
        throw;
    }
}

WavWriter::~WavWriter() {
    if (file_ != INVALID_HANDLE_VALUE)
        CloseHandle(file_);
    if (!finished_)
        DeleteFileW(path_.c_str());
}

void WavWriter::put(const void* data, size_t bytes) {
    DWORD done = 0;
    if (!WriteFile(file_, data, static_cast<DWORD>(bytes), &done, nullptr) || done != bytes)
        throw Error("write_failed", GetLastError() == ERROR_DISK_FULL
                                        ? "The disk is full."
                                        : "Writing the audio file failed.");
}

void WavWriter::write(const float* left, const float* right, size_t frames) {
    if (written_ + frames > expected_)
        throw Error("internal", "More audio than expected was rendered.");
    buffer_.clear();
    for (size_t i = 0; i < frames; ++i) {
        for (const float sample : {left[i], right[i]}) {
            if (!std::isfinite(sample))
                throw Error("invalid_audio", "A plugin produced invalid audio (NaN or infinity).");
            if (format_ == SampleFormat::Float32) {
                uint32_t bits;
                std::memcpy(&bits, &sample, 4);
                append(buffer_, bits, 4);
            } else {
                double scaled = std::nearbyint(double{sample} * 8388608.0);
                if (scaled > 8388607.0 || scaled < -8388608.0) {
                    ++clipped_;
                    scaled = scaled > 0 ? 8388607.0 : -8388608.0;
                }
                append(buffer_, static_cast<uint32_t>(static_cast<int32_t>(scaled)), 3);
            }
        }
    }
    put(buffer_.data(), buffer_.size());
    written_ += frames;
}

void WavWriter::finish() {
    if (written_ != expected_)
        throw Error("internal", "The rendered audio has the wrong length.");
    if (!FlushFileBuffers(file_))
        throw Error("write_failed", "Writing the audio file failed.");
    CloseHandle(file_);
    file_ = INVALID_HANDLE_VALUE;
    finished_ = true;
}

} // namespace daw

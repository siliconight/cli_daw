#pragma once
#include <cstdint>
#include <vector>

namespace daw {

struct TempoPoint {
    int64_t tick = 0;
    int64_t microsPerQuarter = 500000;
};

/// Converts ticks to samples with integer arithmetic, so long pieces never drift.
class TempoMap {
public:
    TempoMap(int64_t ppq, int64_t sampleRate, std::vector<TempoPoint> points);
    int64_t toSample(int64_t tick) const;
    double bpmAtSample(int64_t sample) const;
    double quartersAtSample(int64_t sample) const;

private:
    struct Segment {
        TempoPoint point;
        int64_t scaledMicros; // elapsed microseconds * ppq at the segment start
        int64_t sample;
    };
    const Segment& segmentAtSample(int64_t sample) const;
    int64_t round(int64_t scaledMicros) const;
    int64_t ppq_;
    int64_t sampleRate_;
    std::vector<Segment> segments_;
};

struct Note {
    int64_t tick = 0;
    int64_t duration = 0;
    int channel = 0; // 0-15
    int pitch = 0;
    int velocity = 0;
};

struct Controller {
    int64_t tick = 0;
    int channel = 0;
    int number = 0;     // 0-127, or VST3's 128 (aftertouch) and 129 (pitch bend)
    double value = 0.0; // normalized
};

struct ScheduledEvent {
    enum class Kind { NoteOff = 0, Controller = 1, NoteOn = 2 }; // order at the same sample
    int64_t sample = 0;
    Kind kind = Kind::NoteOn;
    int32_t noteId = -1;
    int channel = 0;
    int number = 0; // pitch or controller number
    double value = 0.0;
};

/// Sorted events. Every note lasts at least one sample, and a retriggered pitch
/// ends the previous note first, so nothing can stick.
std::vector<ScheduledEvent> schedule(const TempoMap& tempo, const std::vector<Note>& notes,
                                     const std::vector<Controller>& controllers);

} // namespace daw

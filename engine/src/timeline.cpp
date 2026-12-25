#include "timeline.h"
#include "error.h"
#include <algorithm>
#include <limits>
#include <map>

namespace daw {

TempoMap::TempoMap(int64_t ppq, int64_t sampleRate, std::vector<TempoPoint> points)
    : ppq_(ppq), sampleRate_(sampleRate) {
    if (ppq < 1 || ppq > 32767 || sampleRate < 8000 || sampleRate > 384000)
        throw Error("invalid_timebase", "Unsupported ticks-per-beat or sample rate.");
    if (points.empty() || points.front().tick != 0)
        points.insert(points.begin(), TempoPoint{});
    for (const auto& point : points) {
        if (point.microsPerQuarter < 1 || point.microsPerQuarter > 0xFFFFFF)
            throw Error("invalid_tempo", "Tempo is out of range.");
        int64_t scaled = 0;
        if (!segments_.empty()) {
            const auto& last = segments_.back();
            if (point.tick < last.point.tick)
                throw Error("invalid_tempo", "Tempo changes must be in time order.");
            const int64_t ticks = point.tick - last.point.tick;
            if (ticks > (std::numeric_limits<int64_t>::max() - last.scaledMicros) /
                            last.point.microsPerQuarter)
                throw Error("too_long", "The timeline is too long.");
            scaled = last.scaledMicros + ticks * last.point.microsPerQuarter;
        }
        segments_.push_back({point, scaled, round(scaled)});
    }
}

int64_t TempoMap::round(int64_t scaledMicros) const {
    const int64_t divisor = ppq_ * 1000000;
    // Split the product so it cannot overflow.
    const int64_t whole = scaledMicros / divisor;
    const int64_t rest = scaledMicros % divisor;
    if (whole > std::numeric_limits<int64_t>::max() / sampleRate_ - 1)
        throw Error("too_long", "The timeline is too long.");
    return whole * sampleRate_ + (rest * sampleRate_ + divisor / 2) / divisor;
}

int64_t TempoMap::toSample(int64_t tick) const {
    if (tick < 0)
        throw Error("invalid_event", "An event starts before the beginning.");
    auto it = std::upper_bound(segments_.begin(), segments_.end(), tick,
                               [](int64_t t, const Segment& s) { return t < s.point.tick; });
    const auto& segment = *std::prev(it);
    const int64_t ticks = tick - segment.point.tick;
    if (ticks > (std::numeric_limits<int64_t>::max() - segment.scaledMicros) /
                    segment.point.microsPerQuarter)
        throw Error("too_long", "The timeline is too long.");
    return round(segment.scaledMicros + ticks * segment.point.microsPerQuarter);
}

const TempoMap::Segment& TempoMap::segmentAtSample(int64_t sample) const {
    auto it = std::upper_bound(segments_.begin(), segments_.end(), sample,
                               [](int64_t s, const Segment& seg) { return s < seg.sample; });
    return it == segments_.begin() ? segments_.front() : *std::prev(it);
}

double TempoMap::bpmAtSample(int64_t sample) const {
    return 60e6 / static_cast<double>(segmentAtSample(sample).point.microsPerQuarter);
}

double TempoMap::quartersAtSample(int64_t sample) const {
    const auto& segment = segmentAtSample(sample);
    const double seconds =
        static_cast<double>(sample - segment.sample) / static_cast<double>(sampleRate_);
    return static_cast<double>(segment.point.tick) / static_cast<double>(ppq_) +
           seconds * 1e6 / static_cast<double>(segment.point.microsPerQuarter);
}

std::vector<ScheduledEvent> schedule(const TempoMap& tempo, const std::vector<Note>& notes,
                                     const std::vector<Controller>& controllers) {
    struct Span {
        Note note;
        int64_t start, end;
    };
    std::vector<Span> spans;
    spans.reserve(notes.size());
    for (const auto& note : notes) {
        if (note.duration < 0 || note.channel < 0 || note.channel > 15 || note.pitch < 0 ||
            note.pitch > 127 || note.velocity < 1 || note.velocity > 127)
            throw Error("invalid_event", "A note has a value outside the MIDI range.");
        if (note.tick > std::numeric_limits<int64_t>::max() - note.duration)
            throw Error("too_long", "The timeline is too long.");
        const int64_t start = tempo.toSample(note.tick);
        spans.push_back({note, start, std::max(start + 1, tempo.toSample(note.tick + note.duration))});
    }
    std::stable_sort(spans.begin(), spans.end(),
                     [](const Span& a, const Span& b) { return a.start < b.start; });
    std::map<std::pair<int, int>, size_t> sounding;
    std::vector<bool> dropped(spans.size(), false);
    for (size_t i = 0; i < spans.size(); ++i) {
        const auto key = std::pair{spans[i].note.channel, spans[i].note.pitch};
        if (auto it = sounding.find(key); it != sounding.end()) {
            auto& previous = spans[it->second];
            if (previous.start == spans[i].start)
                dropped[it->second] = true; // exact duplicate start: keep one
            else
                previous.end = std::min(previous.end, spans[i].start);
        }
        sounding[key] = i;
    }

    std::vector<ScheduledEvent> events;
    events.reserve(spans.size() * 2 + controllers.size());
    int32_t id = 0;
    std::map<std::pair<int, int>, std::vector<std::pair<int32_t, const Span*>>> played; // by channel and pitch, in time order
    for (size_t i = 0; i < spans.size(); ++i) {
        if (dropped[i])
            continue;
        const auto& s = spans[i];
        played[{s.note.channel, s.note.pitch}].push_back({id, &s});
        events.push_back({s.start, ScheduledEvent::Kind::NoteOn, id, s.note.channel, s.note.pitch,
                          s.note.velocity / 127.0});
        events.push_back({s.end, ScheduledEvent::Kind::NoteOff, id, s.note.channel, s.note.pitch, 0.0});
        ++id;
    }
    for (const auto& c : controllers) {
        if (c.channel < 0 || c.channel > 15 || c.number < 0 || c.number > 129 || c.pitch < -1 || c.pitch > 127 ||
            !(c.value >= 0.0 && c.value <= 1.0))
            throw Error("invalid_event", "A controller event is out of range.");
        if (c.pitch >= 0) {
            const int64_t at = tempo.toSample(c.tick);
            const auto& notesHere = played[{c.channel, c.pitch}];
            auto next = std::upper_bound(notesHere.begin(), notesHere.end(), at,
                                         [](int64_t t, const auto& n) { return t < n.second->start; });
            if (next != notesHere.begin() && at < std::prev(next)->second->end)
                events.push_back({at, ScheduledEvent::Kind::NoteValue, std::prev(next)->first, c.channel, c.number, c.value, c.pitch});
            continue;
        }
        events.push_back({tempo.toSample(c.tick), ScheduledEvent::Kind::Controller, -1, c.channel,
                          c.number, c.value});
    }
    std::stable_sort(events.begin(), events.end(), [](const auto& a, const auto& b) {
        return a.sample != b.sample ? a.sample < b.sample : a.kind < b.kind;
    });
    return events;
}

} // namespace daw

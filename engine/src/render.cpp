#include "render.h"
#include "error.h"
#include "plugin_host.h"
#include "timeline.h"
#include "wav_writer.h"
#include <algorithm>
#include <cmath>
#include <fstream>
#include <map>
#include <set>

#include "public.sdk/source/vst/hosting/eventlist.h"
#include "public.sdk/source/vst/hosting/parameterchanges.h"
#include "public.sdk/source/vst/hosting/processdata.h"

using namespace Steinberg;
using namespace Steinberg::Vst;
using nlohmann::json;

namespace daw {
namespace {

constexpr int64_t kMaxStateBytes = 64 * 1024 * 1024;
constexpr size_t kMaxEvents = 1000000;
constexpr uint32_t kMaxLatency = 10 * 48000;

std::filesystem::path toPath(const std::string& utf8) {
    return std::filesystem::path(std::u8string(utf8.begin(), utf8.end()));
}

std::vector<char> readState(const std::string& path) {
    std::ifstream in(toPath(path), std::ios::binary | std::ios::ate);
    const int64_t size = in ? int64_t(in.tellg()) : -1;
    if (size < 0)
        throw Error("state_missing", "A saved plugin settings file cannot be read.");
    if (size > kMaxStateBytes)
        throw Error("state_failed", "A saved plugin settings file is too large.");
    std::vector<char> data(static_cast<size_t>(size));
    in.seekg(0);
    if (!in.read(data.data(), size))
        throw Error("state_missing", "A saved plugin settings file cannot be read.");
    return data;
}

void writeNew(const std::string& path, const std::vector<char>& data) {
    const auto target = toPath(path);
    FILE* file = nullptr;
    if (_wfopen_s(&file, target.c_str(), L"wbx") != 0 || !file) // x: fail if it exists
        throw Error("output_unwritable", "The plugin settings cannot be saved.");
    const bool ok = fwrite(data.data(), 1, data.size(), file) == data.size();
    if (fclose(file) != 0 || !ok)
        throw Error("write_failed", "Writing the plugin settings failed.");
}

/// A plugin plus the buffers and queues used to call it.
class Slot {
public:
    Slot(const json& spec, double sampleRate, int32_t blockSize, bool asEffect)
        : plugin(spec.at("path"), spec.at("class_id")), events(4096), isEffect_(asEffect) {
        plugin.configure(sampleRate, blockSize, asEffect);
        if (spec.contains("state"))
            plugin.loadState(readState(spec["state"]));
        if (spec.contains("component_state"))
            plugin.loadComponentState(readState(spec["component_state"]));
        for (const auto& p : spec.value("parameters", json::array())) {
            const uint32_t id = p.at("id");
            const double value = p.at("value");
            settings.push_back(plugin.setParameter(id, value));
            pending_.emplace_back(id, value);
        }
        plugin.start();
        if (!data.prepare(plugin.component(), blockSize, kSample32) || data.numOutputs < 1 ||
            data.outputs[0].numChannels != 2 ||
            (asEffect && (data.numInputs < 1 || data.inputs[0].numChannels != 2)))
            throw Error("unsupported_buses", plugin.name() + " does not offer stereo audio.");
        data.inputEvents = &events;
        data.inputParameterChanges = &changes;
        data.outputEvents = &outEvents_;
        data.outputParameterChanges = &outChanges_;
        blockSize_ = blockSize;
    }

    void parameter(uint32_t id, double value, int32_t offset) {
        int32 index = 0;
        if (auto* queue = changes.addParameterData(id, index))
            queue->addPoint(offset, value, index);
    }

    void run(ProcessContext& context, int32_t frames, const float* left, const float* right) {
        for (auto [id, value] : pending_)
            parameter(id, value, 0);
        pending_.clear();
        for (int32 bus = 0; bus < data.numInputs; ++bus) {
            for (int32 c = 0; c < data.inputs[bus].numChannels; ++c)
                std::fill_n(data.inputs[bus].channelBuffers32[c], blockSize_, 0.0f);
            data.inputs[bus].silenceFlags = ~uint64{0};
        }
        if (isEffect_) {
            std::copy_n(left, frames, data.inputs[0].channelBuffers32[0]);
            std::copy_n(right, frames, data.inputs[0].channelBuffers32[1]);
            data.inputs[0].silenceFlags = 0;
        }
        for (int32 bus = 0; bus < data.numOutputs; ++bus) {
            for (int32 c = 0; c < data.outputs[bus].numChannels; ++c)
                std::fill_n(data.outputs[bus].channelBuffers32[c], blockSize_, 0.0f);
            data.outputs[bus].silenceFlags = 0;
        }
        data.numSamples = frames;
        data.processMode = kOffline;
        data.processContext = &context;
        if (plugin.processor().process(data) != kResultOk)
            throw Error("plugin_failed", plugin.name() + " stopped processing audio.");
        events.clear();
        changes.clearQueue();
        outEvents_.clear();
        outChanges_.clearQueue();
    }

    const float* left() const { return data.outputs[0].channelBuffers32[0]; }
    const float* right() const { return data.outputs[0].channelBuffers32[1]; }

    PluginInstance plugin;
    HostProcessData data;
    EventList events;
    ParameterChanges changes;
    json settings = json::array();

private:
    EventList outEvents_{4096};
    ParameterChanges outChanges_;
    std::vector<std::pair<uint32_t, double>> pending_;
    int32_t blockSize_ = 0;
    bool isEffect_;
};

struct Meter {
    double peak = 0, sumSquares = 0;
    uint64_t count = 0;
    void add(const float* samples, size_t n) {
        for (size_t i = 0; i < n; ++i) {
            peak = std::max(peak, std::abs(double{samples[i]}));
            sumSquares += double{samples[i]} * samples[i];
        }
        count += n;
    }
    json report() const {
        const double rms = count ? std::sqrt(sumSquares / double(count)) : 0.0;
        auto db = [](double v) { return v > 0 ? json(20 * std::log10(v)) : json(nullptr); };
        return {{"peak_dbfs", db(peak)}, {"rms_dbfs", db(rms)}, {"silent", peak == 0.0}};
    }
};

} // namespace

json render(const json& request) {
    const int64_t sampleRate = request.at("sample_rate");
    const int64_t frames = request.at("frames");
    const int32_t blockSize = request.value("block_size", 512);
    if (frames < 1 || blockSize < 16 || blockSize > 8192)
        throw Error("invalid_request", "The render length or block size is out of range.");

    std::vector<TempoPoint> points;
    for (const auto& t : request.at("tempo"))
        points.push_back({t.at("tick"), t.at("micros_per_quarter")});
    const TempoMap tempo(request.at("ppq"), sampleRate, points);

    if (request.at("notes").size() + request.at("controllers").size() > kMaxEvents)
        throw Error("too_long", "There are too many musical events.");
    std::vector<Note> notes;
    for (const auto& n : request["notes"])
        notes.push_back({n.at("tick"), n.at("duration"), n.at("channel"), n.at("pitch"), n.at("velocity")});
    std::vector<Controller> controllers;
    for (const auto& c : request["controllers"])
        controllers.push_back({c.at("tick"), c.at("channel"), c.at("number"), c.at("value")});
    const auto events = schedule(tempo, notes, controllers);

    Slot instrument(request.at("instrument"), double(sampleRate), blockSize, false);
    if (instrument.plugin.component().getBusCount(kEvent, kInput) < 1)
        throw Error("unsupported_buses", instrument.plugin.name() + " does not accept notes.");
    std::vector<std::unique_ptr<Slot>> effects;
    for (const auto& spec : request.value("effects", json::array()))
        effects.push_back(std::make_unique<Slot>(spec, double(sampleRate), blockSize, true));

    // Render past the end by the chain's latency and drop the same amount at the start.
    int64_t latency = instrument.plugin.latency();
    for (auto& effect : effects)
        latency += effect->plugin.latency();
    if (latency > kMaxLatency)
        throw Error("unsupported_latency", "The plugins report an unreasonable delay.");

    const auto format = request.value("format", "pcm24") == "float32" ? SampleFormat::Float32
                                                                       : SampleFormat::Pcm24;
    WavWriter wav(toPath(request.at("output")), uint32_t(sampleRate), format, uint64_t(frames));
    Meter meter;
    std::map<std::pair<int, int>, std::pair<bool, uint32_t>> mapping;
    std::set<int> unmapped;
    size_t next = 0;
    size_t notesPlayed = 0;

    for (int64_t position = 0; position < frames + latency; position += blockSize) {
        const int32_t count = int32_t(std::min<int64_t>(blockSize, frames + latency - position));
        for (; next < events.size() && events[next].sample < position + count; ++next) {
            const auto& e = events[next];
            const int32_t offset = int32_t(e.sample - position);
            if (e.kind == ScheduledEvent::Kind::Controller) {
                const auto key = std::pair{e.channel, e.number};
                auto it = mapping.find(key);
                if (it == mapping.end()) {
                    uint32_t id = 0;
                    const bool ok = instrument.plugin.controllerParameter(e.channel, e.number, id);
                    it = mapping.emplace(key, std::pair{ok, id}).first;
                }
                if (it->second.first)
                    instrument.parameter(it->second.second, e.value, offset);
                else
                    unmapped.insert(e.number);
                continue;
            }
            Event event{};
            event.sampleOffset = offset;
            event.ppqPosition = tempo.quartersAtSample(e.sample);
            if (e.kind == ScheduledEvent::Kind::NoteOn) {
                event.type = Event::kNoteOnEvent;
                event.noteOn = {int16(e.channel), int16(e.number), 0.0f, float(e.value), 0, e.noteId};
                ++notesPlayed;
            } else {
                event.type = Event::kNoteOffEvent;
                event.noteOff = {int16(e.channel), int16(e.number), 0.0f, e.noteId, 0.0f};
            }
            if (instrument.events.addEvent(event) != kResultOk)
                throw Error("too_many_events", "Too many notes happen at the same moment.");
        }

        ProcessContext context{};
        context.state = ProcessContext::kPlaying | ProcessContext::kTempoValid |
                        ProcessContext::kTimeSigValid | ProcessContext::kProjectTimeMusicValid |
                        ProcessContext::kContTimeValid;
        context.sampleRate = double(sampleRate);
        context.projectTimeSamples = position;
        context.continousTimeSamples = position;
        context.projectTimeMusic = tempo.quartersAtSample(position);
        context.tempo = tempo.bpmAtSample(position);
        context.timeSigNumerator = 4;
        context.timeSigDenominator = 4;

        instrument.run(context, count, nullptr, nullptr);
        const Slot* last = &instrument;
        for (auto& effect : effects) {
            effect->run(context, count, last->left(), last->right());
            last = effect.get();
        }
        const int64_t skip = std::clamp<int64_t>(latency - position, 0, count);
        if (skip < count) {
            const size_t n = size_t(count - skip);
            wav.write(last->left() + skip, last->right() + skip, n);
            meter.add(last->left() + skip, n);
            meter.add(last->right() + skip, n);
        }
        if ((position / blockSize) % 64 == 0)
            pumpMessages();
    }

    // Written before the audio is finalized, so a failure leaves no finished WAV.
    const auto save = [](Slot& slot, const json& spec) {
        slot.plugin.stop();
        if (spec.contains("save_state"))
            writeNew(spec["save_state"], slot.plugin.saveState());
    };
    save(instrument, request["instrument"]);
    for (size_t i = 0; i < effects.size(); ++i)
        save(*effects[i], request["effects"][i]);
    wav.finish();

    json result = meter.report();
    result["settings"] = instrument.settings;
    for (const auto& effect : effects)
        for (const auto& setting : effect->settings)
            result["settings"].push_back(setting);
    result["frames"] = frames;
    result["sample_rate"] = sampleRate;
    result["channels"] = 2;
    result["latency_samples"] = latency;
    result["clipped_samples"] = wav.clippedSamples();
    result["notes_played"] = notesPlayed;
    result["unmapped_controllers"] = unmapped;
    return result;
}

} // namespace daw

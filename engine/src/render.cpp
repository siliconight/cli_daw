#include "render.h"
#include "error.h"
#include "mixer.h"
#include "playback.h"
#include "plugin_host.h"
#include "timeline.h"
#include "wav_writer.h"
#include "workers.h"
#include <algorithm>
#include <bit>
#include <chrono>
#include <cmath>
#include <fstream>
#include <map>
#include <set>
#include <windows.h>
#include <xmmintrin.h>

#include "pluginterfaces/vst/ivstmidicontrollers.h"
#include "public.sdk/source/vst/hosting/eventlist.h"
#include "public.sdk/source/vst/hosting/parameterchanges.h"
#include "public.sdk/source/vst/hosting/processdata.h"

using namespace Steinberg;
using namespace Steinberg::Vst;
using nlohmann::json;

namespace daw {
namespace {

constexpr int64_t kMaxStateBytes = 64 * 1024 * 1024;
constexpr int64_t kMaxAudioBytes = 2LL * 1024 * 1024 * 1024;
constexpr int64_t kMaxFrames = int64_t{1} << 40;
constexpr size_t kMaxNodes = 256;
constexpr size_t kMaxEvents = 1000000;
constexpr uint32_t kMaxLatency = 10 * 48000;

std::filesystem::path toPath(const std::string& utf8) {
    return std::filesystem::path(std::u8string(utf8.begin(), utf8.end()));
}

std::vector<char> readFile(const std::string& path, int64_t limit) {
    std::ifstream in(toPath(path), std::ios::binary | std::ios::ate);
    const int64_t size = in ? int64_t(in.tellg()) : -1;
    if (size < 0)
        throw Error("state_missing", "A file needed for the render cannot be read.");
    if (size > limit)
        throw Error("state_failed", "A file needed for the render is too large.");
    std::vector<char> data(static_cast<size_t>(size));
    in.seekg(0);
    if (!in.read(data.data(), size))
        throw Error("state_missing", "A file needed for the render cannot be read.");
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

Curve readCurve(const json& points, const TempoMap& tempo) {
    std::vector<AutomationPoint> result;
    for (const auto& p : points)
        result.push_back({tempo.toSample(p.at("tick")), p.at("value"), p.value("step", false)});
    return Curve(std::move(result));
}

/// A plugin plus the buffers and queues used to call it.
class Slot {
public:
    Slot(const json& spec, double sampleRate, int32_t blockSize, bool asEffect, const TempoMap& tempo)
        : plugin(spec.at("path"), spec.at("class_id")), events(4096), isEffect_(asEffect) {
        plugin.configure(sampleRate, blockSize, asEffect);
        if (spec.contains("state"))
            plugin.loadState(readFile(spec["state"], kMaxStateBytes));
        if (spec.contains("component_state"))
            plugin.loadComponentState(readFile(spec["component_state"], kMaxStateBytes));
        std::vector<std::pair<uint32_t, double>> initial;
        for (const auto& p : spec.value("parameters", json::array())) {
            initial.emplace_back(p.at("id"), p.at("value"));
            plugin.setParameter(initial.back().first, initial.back().second); // also checks it
        }
        std::vector<Lane> lanes; // only start once the song does
        for (const auto& a : spec.value("automation", json::array())) {
            const uint32_t id = a.at("id");
            Lane lane{id, readCurve(a.at("points"), tempo)};
            if (lane.curve.empty())
                continue;
            plugin.setParameter(id, lane.curve.at(0)); // also checks that it exists
            lanes.push_back(std::move(lane));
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
        // Changing a mode often resets a plugin's other settings. Applying them one at a
        // time, in the order given, lets each one settle before the next.
        for (const auto [id, value] : initial) {
            ProcessContext context{};
            context.sampleRate = sampleRate;
            context.state = ProcessContext::kTempoValid;
            context.tempo = 120.0;
            parameter(id, value, 0);
            const std::vector<float> silence(size_t(blockSize), 0.0f);
            run(context, 0, blockSize, silence.data(), silence.data());
            for (int i = 0; i < 3; ++i)
                pumpMessages();
            settings.push_back(plugin.setParameter(id, value));
        }
        // Some synths burst if a note arrives in the very first moment after loading. Surge XT reached +8 dB.
        // So an instrument first runs a little in silence. The length does not depend on the block size.
        for (int32_t left = asEffect ? 0 : kSettle; left > 0; left -= blockSize) {
            ProcessContext context{};
            context.sampleRate = sampleRate;
            context.state = ProcessContext::kTempoValid;
            context.tempo = 120.0;
            run(context, 0, std::min(left, blockSize), nullptr, nullptr);
        }
        lanes_ = std::move(lanes);
    }

    void parameter(uint32_t id, double value, int32_t offset) {
        int32 index = 0;
        if (auto* queue = changes.addParameterData(id, index))
            queue->addPoint(offset, value, index);
    }

    /// Processes one block that starts at song time `time`.
    void run(ProcessContext& context, int64_t time, int32_t frames, const float* left, const float* right) {
        for (auto& lane : lanes_) {
            const auto send = [&](int64_t t) {
                const double value = std::clamp(lane.curve.at(t), 0.0, 1.0);
                if (value != lane.sent)
                    parameter(lane.id, value, int32_t(t - time));
                lane.sent = value;
            };
            if (lane.sent < 0)
                send(time);
            for (int64_t t : lane.curve.updates(time, time + frames))
                send(t);
        }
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
    EventList events{4096};
    ParameterChanges changes;
    json settings = json::array();

private:
    static constexpr int32_t kSettle = 4096;
    struct Lane {
        uint32_t id;
        Curve curve;
        double sent = -1.0;
    };
    std::vector<Lane> lanes_;
    EventList outEvents_{4096};
    ParameterChanges outChanges_;
    int32_t blockSize_ = 0;
    bool isEffect_;
};

struct Meter {
    double peak = 0, sumSquares = 0;
    uint64_t count = 0;
    void add(const float* left, const float* right, size_t n, const std::string& source) {
        for (const float* samples : {left, right})
            for (size_t i = 0; i < n; ++i) {
                peak = std::max(peak, std::abs(double{samples[i]}));
                sumSquares += double{samples[i]} * samples[i];
            }
        count += n * 2;
        if (!std::isfinite(sumSquares))
            throw Error("invalid_audio", source + " produced invalid audio (NaN or infinity).");
    }
    json report() const {
        const double rms = count ? std::sqrt(sumSquares / double(count)) : 0.0;
        auto db = [](double v) { return v > 0 ? json(20 * std::log10(v)) : json(nullptr); };
        return {{"peak_dbfs", db(peak)}, {"rms_dbfs", db(rms)}, {"silent", peak == 0.0}};
    }
};

/// Part of an audio file, already converted to stereo float at the project's rate.
struct AudioClip {
    std::shared_ptr<const std::vector<char>> data;
    int64_t start, offset, frames, fadeIn, fadeOut;
    double gain;

    void mix(int64_t position, float* left, float* right, int32_t count) const {
        const auto* samples = reinterpret_cast<const float*>(data->data());
        const int64_t from = std::max(start, position), to = std::min(start + frames, position + count);
        for (int64_t s = from; s < to; ++s) {
            const int64_t i = s - start;
            double g = gain;
            if (i < fadeIn)
                g *= double(i) / double(fadeIn);
            if (frames - i <= fadeOut)
                g *= double(frames - i - 1) / double(fadeOut);
            left[s - position] += float(samples[(offset + i) * 2] * g);
            right[s - position] += float(samples[(offset + i) * 2 + 1] * g);
        }
    }
};

struct MeterChange {
    int64_t tick;
    int numerator, denominator;
};

struct Edge {
    size_t from, to;
    double gain;
    bool preFader;
    DelayLine delay;
    Stereo audio;
};

struct Node {
    std::string id;
    std::unique_ptr<Slot> instrument;
    std::vector<ScheduledEvent> events;
    size_t nextEvent = 0, notesPlayed = 0;
    std::vector<AudioClip> clips;
    double trim = 1.0;
    std::vector<std::unique_ptr<Slot>> inserts;
    std::unique_ptr<Fader> fader;
    bool mute = false;
    std::vector<size_t> in, out; // edges
    int64_t inputLatency = 0, outputLatency = 0;
    Stereo input, pre, post;
    Meter preMeter, postMeter;
    std::chrono::steady_clock::duration busy{}; // how long its plugins took
    std::map<std::pair<int, int>, std::pair<bool, uint32_t>> mapping, shaping; // of the channel, and of single notes
    std::set<int> unmapped;
};

struct Output {
    enum class Tap { Input, Post, Edge } tap;
    size_t index; // node, or edge
    int64_t latency;
    std::unique_ptr<WavWriter> wav;
    Meter meter;
    double endPeak = 0.0;
};

class Graph {
public:
    explicit Graph(const json& request);
    json run(Playback* playback);
    const json& loadTimes() const { return loadTimes_; }

private:
    void addNode(const json& spec);
    void addEdges(const json& spec, size_t from);
    void sort();
    void makeStages();
    void addOutput(const json& spec);
    void process(Node& node, int64_t position, int32_t count);
    void play(Node& node, int64_t position, int32_t count);
    ProcessContext context(int64_t time) const;
    size_t find(const std::string& id) const;
    /// The part of this block that belongs in the result, for a signal running late.
    template <typename F> void window(int64_t position, int32_t count, int64_t latency, F&& use) const {
        const int64_t from = std::clamp<int64_t>(start_ + latency - position, 0, count);
        const int64_t to = std::clamp<int64_t>(start_ + frames_ + latency - position, 0, count);
        if (from < to)
            use(size_t(from), size_t(to - from));
    }

    json loadTimes_ = json::object(); // seconds for each node's plugins
    const json& request_;
    int64_t sampleRate_, start_, frames_;
    int32_t blockSize_;
    TempoMap tempo_;
    int64_t ppq_;
    std::vector<MeterChange> meters_;
    std::map<std::string, std::shared_ptr<const std::vector<char>>> audio_;
    std::vector<Node> nodes_;
    std::vector<Edge> edges_;
    std::vector<size_t> order_;
    /// Stages run one after another. The lanes of a stage may run at the same time, and the
    /// nodes in a lane run in order.
    std::vector<std::vector<std::vector<size_t>>> stages_;
    std::vector<Output> outputs_;
};

std::vector<TempoPoint> readTempo(const json& points) {
    std::vector<TempoPoint> result;
    for (const auto& t : points)
        result.push_back({t.at("tick"), t.at("micros_per_quarter")});
    return result;
}

void resize(Stereo& audio, int32_t frames) {
    for (auto& channel : audio)
        channel.assign(size_t(frames), 0.0f);
}

Graph::Graph(const json& request)
    : request_(request), sampleRate_(request.at("sample_rate")), start_(request.value("start_frame", int64_t{0})),
      frames_(request.at("frames")), blockSize_(request.value("block_size", 512)),
      tempo_(request.at("ppq"), sampleRate_, readTempo(request.at("tempo"))), ppq_(request.at("ppq")) {
    if (start_ < 0 || frames_ < 1 || start_ > kMaxFrames || frames_ > kMaxFrames || blockSize_ < 16 ||
        blockSize_ > 8192)
        throw Error("invalid_request", "The render length or block size is out of range.");
    for (const auto& m : request.value("meter", json::array())) {
        meters_.push_back({m.at("tick"), m.at("numerator"), m.at("denominator")});
        if (meters_.back().numerator < 1 || meters_.back().denominator < 1)
            throw Error("invalid_request", "A time signature is not valid.");
    }
    if (meters_.empty() || meters_.front().tick != 0)
        meters_.insert(meters_.begin(), {0, 4, 4});

    if (request.at("nodes").size() > kMaxNodes)
        throw Error("invalid_request", "There are too many tracks.");
    for (const auto& spec : request["nodes"]) {
        const auto begin = std::chrono::steady_clock::now();
        addNode(spec);
        loadTimes_[nodes_.back().id] = std::chrono::duration<double>(std::chrono::steady_clock::now() - begin).count();
    }
    for (size_t i = 0; i < nodes_.size(); ++i)
        addEdges(request["nodes"][i], i);
    sort();
    for (const auto& spec : request.at("outputs"))
        addOutput(spec);
}

size_t Graph::find(const std::string& id) const {
    for (size_t i = 0; i < nodes_.size(); ++i)
        if (nodes_[i].id == id)
            return i;
    throw Error("invalid_graph", "Audio is routed to something that does not exist.");
}

void Graph::addNode(const json& spec) {
    Node node;
    node.id = spec.at("id");
    for (const auto& other : nodes_)
        if (other.id == node.id)
            throw Error("invalid_graph", "Two tracks have the same ID.");
    if (spec.contains("instrument")) {
        node.instrument = std::make_unique<Slot>(spec["instrument"], double(sampleRate_), blockSize_, false, tempo_);
        if (node.instrument->plugin.component().getBusCount(kEvent, kInput) < 1)
            throw Error("unsupported_buses", node.instrument->plugin.name() + " does not accept notes.");
    }
    const json noteList = spec.value("notes", json::array());
    const json controllerList = spec.value("controllers", json::array());
    if (noteList.size() + controllerList.size() > kMaxEvents)
        throw Error("too_long", "There are too many musical events.");
    std::vector<Note> notes;
    for (const auto& n : noteList)
        notes.push_back({n.at("tick"), n.at("duration"), n.at("channel"), n.at("pitch"), n.at("velocity")});
    std::vector<Controller> controllers;
    for (const auto& c : controllerList)
        controllers.push_back({c.at("tick"), c.at("channel"), c.at("number"), c.at("value"), c.value("pitch", -1)});
    node.events = schedule(tempo_, notes, controllers);
    // Plugins expect this question on the main thread, so it is asked before rendering starts.
    for (const auto& c : controllers) {
        uint32_t id = 0;
        auto& known = c.pitch < 0 ? node.mapping : node.shaping;
        if (node.instrument && !known.contains({c.channel, c.number})) {
            const auto& plugin = node.instrument->plugin;
            const bool ok = c.pitch < 0 ? plugin.controllerParameter(c.channel, c.number, id)
                                        : c.number == kAfterTouch || plugin.noteExpression(c.channel, c.number, id);
            known[{c.channel, c.number}] = {ok, id};
        }
    }
    for (const auto& c : spec.value("clips", json::array())) {
        const std::string path = c.at("path");
        auto& data = audio_[path];
        if (!data)
            data = std::make_shared<const std::vector<char>>(readFile(path, kMaxAudioBytes));
        AudioClip clip{data, tempo_.toSample(c.at("tick")), c.at("offset"), c.at("frames"),
                       c.value("fade_in", int64_t{0}), c.value("fade_out", int64_t{0}), linear(c.value("gain_db", 0.0))};
        const int64_t available = int64_t(data->size() / (2 * sizeof(float)));
        if (clip.offset < 0 || clip.frames < 0 || clip.frames > available || clip.offset > available - clip.frames ||
            clip.fadeIn < 0 || clip.fadeOut < 0)
            throw Error("invalid_request", "An audio clip reaches past the end of its file.");
        node.clips.push_back(std::move(clip));
    }
    node.trim = linear(spec.value("trim_db", 0.0));
    for (const auto& insert : spec.value("inserts", json::array()))
        node.inserts.push_back(std::make_unique<Slot>(insert, double(sampleRate_), blockSize_, true, tempo_));
    node.fader = std::make_unique<Fader>(spec.value("gain_db", 0.0), spec.value("pan", 0.0),
                                         readCurve(spec.value("gain_automation", json::array()), tempo_),
                                         readCurve(spec.value("pan_automation", json::array()), tempo_));
    node.mute = spec.value("mute", false);
    for (auto* audio : {&node.input, &node.pre, &node.post})
        resize(*audio, blockSize_);
    nodes_.push_back(std::move(node));
}

void Graph::addEdges(const json& spec, size_t from) {
    const auto add = [&](const std::string& to, double gain, bool pre) {
        const size_t target = find(to);
        if (nodes_[target].instrument || !nodes_[target].clips.empty())
            throw Error("invalid_graph", "Audio can only be routed to a bus.");
        Edge edge{from, target, gain, pre, {}, {}};
        resize(edge.audio, blockSize_);
        nodes_[from].out.push_back(edges_.size());
        nodes_[target].in.push_back(edges_.size());
        edges_.push_back(std::move(edge));
    };
    if (spec.contains("output"))
        add(spec["output"], 1.0, false);
    for (const auto& send : spec.value("sends", json::array()))
        add(send.at("to"), linear(send.at("level_db")), send.value("pre_fader", false));
}

/// Orders nodes so each runs after everything feeding it, and works out how much every
/// path must be delayed for all of them to line up again where they meet.
void Graph::sort() {
    std::vector<size_t> waiting;
    for (const auto& node : nodes_)
        waiting.push_back(node.in.size());
    for (size_t i = 0; i < nodes_.size(); ++i)
        if (waiting[i] == 0)
            order_.push_back(i);
    for (size_t next = 0; next < order_.size(); ++next) {
        auto& node = nodes_[order_[next]];
        node.inputLatency = node.instrument ? node.instrument->plugin.latency() : 0;
        for (size_t e : node.in)
            node.inputLatency = std::max(node.inputLatency, nodes_[edges_[e].from].outputLatency);
        for (size_t e : node.in)
            edges_[e].delay.resize(size_t(node.inputLatency - nodes_[edges_[e].from].outputLatency));
        node.outputLatency = node.inputLatency;
        for (const auto& insert : node.inserts)
            node.outputLatency += insert->plugin.latency();
        if (node.outputLatency > kMaxLatency)
            throw Error("unsupported_latency", "The plugins report an unreasonable delay.");
        for (size_t e : node.out)
            if (--waiting[edges_[e].to] == 0)
                order_.push_back(edges_[e].to);
    }
    if (order_.size() != nodes_.size())
        throw Error("graph_cycle", "Audio is routed in a circle.");
    makeStages();
}

/// Copies of one plugin can share hidden state, such as a random number generator. Nodes that
/// use the same plugin file therefore share a lane, so the result never depends on timing.
/// The request can name plugins that were shown to keep everything to themselves.
void Graph::makeStages() {
    std::vector<size_t> stage(nodes_.size(), 0);
    std::set<std::string> alone;
    for (const auto& path : request_.value("independent", json::array()))
        alone.insert(path.get<std::string>());
    for (size_t i : order_) {
        for (size_t e : nodes_[i].in)
            stage[i] = std::max(stage[i], stage[edges_[e].from] + 1);
        stages_.resize(std::max(stages_.size(), stage[i] + 1));
    }
    for (size_t level = 0; level < stages_.size(); ++level) {
        std::vector<std::set<std::string>> files; // the plugins each lane uses
        for (size_t i : order_) {
            if (stage[i] != level)
                continue;
            const json& spec = request_["nodes"][i];
            std::set<std::string> used;
            if (spec.contains("instrument"))
                used.insert(spec["instrument"].at("path"));
            for (const auto& insert : spec.value("inserts", json::array()))
                used.insert(insert.at("path"));
            std::erase_if(used, [&](const auto& f) { return alone.contains(f); });
            // Join every lane that shares a plugin with this node.
            std::vector<size_t> joined{i};
            for (size_t lane = files.size(); lane-- > 0;) {
                if (std::none_of(used.begin(), used.end(), [&](const auto& f) { return files[lane].contains(f); }))
                    continue;
                used.insert(files[lane].begin(), files[lane].end());
                joined.insert(joined.end(), stages_[level][lane].begin(), stages_[level][lane].end());
                files.erase(files.begin() + std::ptrdiff_t(lane));
                stages_[level].erase(stages_[level].begin() + std::ptrdiff_t(lane));
            }
            std::sort(joined.begin(), joined.end());
            files.push_back(std::move(used));
            stages_[level].push_back(std::move(joined));
        }
    }
}

void Graph::addOutput(const json& spec) {
    const size_t node = find(spec.at("node"));
    const std::string tap = spec.value("tap", "output");
    Output output{Output::Tap::Post, node, nodes_[node].outputLatency, nullptr, {}};
    if (tap == "input") {
        output.tap = Output::Tap::Input;
        output.latency = nodes_[node].inputLatency;
    } else if (tap == "edge") {
        // The main route comes first, before any sends.
        const size_t to = find(spec.at("to"));
        const auto& out = nodes_[node].out;
        const auto edge = std::find_if(out.begin(), out.end(), [&](size_t e) { return edges_[e].to == to; });
        if (edge == out.end())
            throw Error("invalid_graph", "There is no such route to export.");
        output = {Output::Tap::Edge, *edge, nodes_[to].inputLatency, nullptr, {}};
    } else if (tap != "output") {
        throw Error("invalid_request", "Unknown export point.");
    }
    if (spec.contains("path"))
        output.wav = std::make_unique<WavWriter>(
            toPath(spec["path"]), uint32_t(sampleRate_),
            spec.value("format", "pcm24") == "float32" ? SampleFormat::Float32 : SampleFormat::Pcm24,
            uint64_t(frames_));
    outputs_.push_back(std::move(output));
}

ProcessContext Graph::context(int64_t time) const {
    // Delayed effects start before the song does; they see it standing at the beginning.
    time = std::max<int64_t>(time, 0);
    ProcessContext context{};
    context.state = ProcessContext::kPlaying | ProcessContext::kTempoValid | ProcessContext::kTimeSigValid |
                    ProcessContext::kProjectTimeMusicValid | ProcessContext::kBarPositionValid |
                    ProcessContext::kContTimeValid;
    context.sampleRate = double(sampleRate_);
    context.projectTimeSamples = time;
    context.continousTimeSamples = time;
    context.projectTimeMusic = tempo_.quartersAtSample(time);
    context.tempo = tempo_.bpmAtSample(time);
    const MeterChange* meter = &meters_.front();
    for (const auto& m : meters_)
        if (tempo_.toSample(m.tick) <= time)
            meter = &m;
    context.timeSigNumerator = meter->numerator;
    context.timeSigDenominator = meter->denominator;
    const double begin = double(meter->tick) / double(ppq_), bar = 4.0 * meter->numerator / meter->denominator;
    context.barPositionMusic = begin + std::floor((context.projectTimeMusic - begin) / bar + 1e-9) * bar;
    return context;
}

/// Queues this block's notes and controllers, then runs the instrument.
void Graph::play(Node& node, int64_t position, int32_t count) {
    auto& slot = *node.instrument;
    for (; node.nextEvent < node.events.size() && node.events[node.nextEvent].sample < position + count;
         ++node.nextEvent) {
        const auto& e = node.events[node.nextEvent];
        const int32_t offset = int32_t(e.sample - position);
        if (e.kind == ScheduledEvent::Kind::Controller) {
            const auto [known, id] = node.mapping.at({e.channel, e.number});
            if (known)
                slot.parameter(id, e.value, offset);
            else
                node.unmapped.insert(e.number);
            continue;
        }
        Event event{};
        event.sampleOffset = offset;
        event.ppqPosition = tempo_.quartersAtSample(e.sample);
        if (e.kind == ScheduledEvent::Kind::NoteValue) {
            const auto [known, type] = node.shaping.at({e.channel, e.number});
            if (!known) {
                node.unmapped.insert(e.number);
                continue;
            }
            if (e.number == kAfterTouch) {
                event.type = Event::kPolyPressureEvent;
                event.polyPressure = {int16(e.channel), int16(e.pitch), float(e.value), e.noteId};
            } else {
                event.type = Event::kNoteExpressionValueEvent;
                // A wheel bends by two semitones. Tuning reaches 120 to each side.
                event.noteExpressionValue = {type, e.noteId, e.number == kPitchBend ? 0.5 + (2 * e.value - 1) * 2 / 240 : e.value};
            }
        } else if (e.kind == ScheduledEvent::Kind::NoteOn) {
            event.type = Event::kNoteOnEvent;
            event.noteOn = {int16(e.channel), int16(e.number), 0.0f, float(e.value), 0, e.noteId};
            ++node.notesPlayed;
        } else {
            event.type = Event::kNoteOffEvent;
            event.noteOff = {int16(e.channel), int16(e.number), 0.0f, e.noteId, 0.0f};
        }
        if (slot.events.addEvent(event) != kResultOk)
            throw Error("too_many_events", "Too many notes happen at the same moment.");
    }
    auto now = context(position);
    slot.run(now, position, count, nullptr, nullptr);
}

void Graph::process(Node& node, int64_t position, int32_t count) {
    const size_t n = size_t(count);
    for (int c = 0; c < 2; ++c) {
        auto& input = node.input[c];
        std::fill(input.begin(), input.end(), 0.0f);
        for (size_t e : node.in)
            for (size_t i = 0; i < n; ++i)
                input[i] += edges_[e].audio[c][i];
    }
    for (const auto& clip : node.clips)
        clip.mix(position, node.input[0].data(), node.input[1].data(), count);
    if (node.instrument) {
        play(node, position, count);
        std::copy_n(node.instrument->left(), n, node.input[0].data());
        std::copy_n(node.instrument->right(), n, node.input[1].data());
    }

    int64_t latency = node.inputLatency;
    for (int c = 0; c < 2; ++c)
        for (size_t i = 0; i < n; ++i)
            node.pre[c][i] = float(node.input[c][i] * node.trim);
    for (auto& insert : node.inserts) {
        auto now = context(position - latency);
        insert->run(now, position - latency, count, node.pre[0].data(), node.pre[1].data());
        std::copy_n(insert->left(), n, node.pre[0].data());
        std::copy_n(insert->right(), n, node.pre[1].data());
        latency += insert->plugin.latency();
    }
    for (int c = 0; c < 2; ++c) {
        if (node.mute)
            std::fill_n(node.pre[c].data(), n, 0.0f);
        std::copy_n(node.pre[c].data(), n, node.post[c].data());
    }
    node.fader->run(position - latency, node.post[0].data(), node.post[1].data(), n);

    window(position, count, latency, [&](size_t at, size_t size) {
        node.preMeter.add(node.pre[0].data() + at, node.pre[1].data() + at, size, node.id);
        node.postMeter.add(node.post[0].data() + at, node.post[1].data() + at, size, node.id);
    });
    for (size_t e : node.out) {
        auto& edge = edges_[e];
        const auto& source = edge.preFader ? node.pre : node.post;
        for (int c = 0; c < 2; ++c)
            for (size_t i = 0; i < n; ++i)
                edge.audio[c][i] = float(source[c][i] * edge.gain);
        edge.delay.run(edge.audio[0].data(), edge.audio[1].data(), n);
    }
}

/// The processors that this program may use, which can be fewer than there are.
size_t allowedProcessors() {
    DWORD_PTR mine = 0, all = 0;
    if (GetProcessAffinityMask(GetCurrentProcess(), &mine, &all) && mine)
        return size_t(std::popcount(uint64_t{mine}));
    return std::thread::hardware_concurrency();
}

json Graph::run(Playback* playback) {
    int64_t end = 0;
    for (const auto& output : outputs_)
        end = std::max(end, start_ + frames_ + output.latency);
    size_t widest = 1;
    for (const auto& stage : stages_)
        widest = std::max(widest, stage.size());
    const size_t wanted = request_.value("threads", size_t{0});
    const size_t available = std::clamp<size_t>(allowedProcessors(), 1, 12);
    Workers workers(std::min(widest, wanted ? std::min<size_t>(wanted, 64) : available));
    const int64_t lastPart = std::max<int64_t>(frames_ - sampleRate_ / 100, 0);
    bool stopped = false;
    for (int64_t position = 0; position < end && !stopped; position += blockSize_) {
        const int32_t count = int32_t(std::min<int64_t>(blockSize_, end - position));
        for (const auto& stage : stages_)
            workers.run(stage.size(), [&](size_t lane) {
                for (size_t i : stage[lane]) {
                    const auto begin = std::chrono::steady_clock::now();
                    process(nodes_[i], position, count);
                    nodes_[i].busy += std::chrono::steady_clock::now() - begin;
                }
            });
        for (auto& output : outputs_) {
            const Stereo& audio = output.tap == Output::Tap::Edge    ? edges_[output.index].audio
                                  : output.tap == Output::Tap::Input ? nodes_[output.index].input
                                                                     : nodes_[output.index].post;
            window(position, count, output.latency, [&](size_t at, size_t size) {
                const float *left = audio[0].data() + at, *right = audio[1].data() + at;
                output.meter.add(left, right, size, "The mix");
                if (output.wav)
                    output.wav->write(left, right, size);
                if (playback && &output == &outputs_.front())
                    stopped = !playback->push(left, right, size);
                const int64_t first = position + int64_t(at) - output.latency - start_;
                for (size_t i = size_t(std::clamp<int64_t>(lastPart - first, 0, int64_t(size))); i < size; ++i)
                    output.endPeak = std::max({output.endPeak, std::abs(double{left[i]}), std::abs(double{right[i]})});
            });
        }
        if ((position / blockSize_) % 64 == 0)
            pumpMessages();
    }

    if (playback)
        playback->finish();

    // Settings are saved before the audio is finalized, so a failure leaves no finished WAV.
    json nodes = json::object();
    json busy = json::object();
    for (size_t i = 0; i < nodes_.size(); ++i) {
        auto& node = nodes_[i];
        const json& spec = request_["nodes"][i];
        json settings = json::array();
        const auto close = [&](Slot& slot, const json& plugin) {
            slot.plugin.stop();
            if (plugin.contains("save_state"))
                writeNew(plugin["save_state"], slot.plugin.saveState());
            for (const auto& setting : slot.settings)
                settings.push_back(setting);
        };
        if (node.instrument)
            close(*node.instrument, spec["instrument"]);
        for (size_t k = 0; k < node.inserts.size(); ++k)
            close(*node.inserts[k], spec["inserts"][k]);
        busy[node.id] = std::chrono::duration<double>(node.busy).count();
        nodes[node.id] = {{"pre_fader", node.preMeter.report()},
                          {"post_fader", node.postMeter.report()},
                          {"latency_samples", node.outputLatency},
                          {"notes_played", node.notesPlayed},
                          {"unmapped_controllers", node.unmapped},
                          {"settings", std::move(settings)}};
    }
    json outputs = json::array();
    for (auto& output : outputs_) {
        json report = output.meter.report();
        report["latency_samples"] = output.latency;
        report["end_peak_dbfs"] = output.endPeak > 0 ? json(20 * std::log10(output.endPeak)) : json(nullptr);
        if (output.wav) {
            output.wav->finish();
            report["clipped_samples"] = output.wav->clippedSamples();
        }
        outputs.push_back(std::move(report));
    }
    return {{"frames", frames_}, {"sample_rate", sampleRate_}, {"channels", 2},
            {"nodes", std::move(nodes)}, {"outputs", std::move(outputs)}, {"timing", {{"render_each", std::move(busy)}}}};
}

} // namespace

json render(const json& request, Playback* playback) {
    _MM_SET_FLUSH_ZERO_MODE(_MM_FLUSH_ZERO_ON); // fading tails would otherwise run very slowly
    const auto begin = std::chrono::steady_clock::now();
    const auto since = [](auto from) { return std::chrono::duration<double>(std::chrono::steady_clock::now() - from).count(); };
    Graph graph(request);
    const double loaded = since(begin);
    json result = graph.run(playback);
    result["timing"].update({{"load_seconds", loaded}, {"render_seconds", since(begin) - loaded}, {"load_each", graph.loadTimes()}});
    return result;
}

} // namespace daw

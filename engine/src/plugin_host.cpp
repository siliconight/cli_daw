#include "plugin_host.h"
#include "error.h"
#include <algorithm>
#include <cmath>
#include <windows.h>

#include "pluginterfaces/base/funknownimpl.h"
#include "pluginterfaces/vst/ivstmidicontrollers.h"
#include "pluginterfaces/vst/ivstnoteexpression.h"
#include "pluginterfaces/vst/ivstunits.h"
#include "public.sdk/source/common/memorystream.h"
#include "public.sdk/source/vst/hosting/hostclasses.h"
#include "public.sdk/source/vst/utility/stringconvert.h"
#include "public.sdk/source/vst/vstpresetfile.h"

using namespace Steinberg;
using namespace Steinberg::Vst;
using nlohmann::json;

namespace daw {
namespace {

constexpr int32 kMaxParameters = 20000;

FUnknown* hostContext() {
    static HostApplication host;
    return &host;
}

/// Accepts the notifications a plugin may send while being controlled offline.
class QuietHandler : public U::ImplementsNonDestroyable<U::Directly<IComponentHandler>> {
public:
    tresult PLUGIN_API beginEdit(ParamID) override { return kResultOk; }
    tresult PLUGIN_API performEdit(ParamID, ParamValue) override { return kResultOk; }
    tresult PLUGIN_API endEdit(ParamID) override { return kResultOk; }
    tresult PLUGIN_API restartComponent(int32) override { return kResultOk; }
};

std::string text(const TChar* value) { return StringConvert::convert(value); }

VST3::Hosting::Module::Ptr openModule(const std::string& path) {
    std::string error;
    auto module = VST3::Hosting::Module::create(path, error);
    if (!module)
        throw Error("plugin_load_failed", "The plugin could not be loaded: " + error);
    module->getFactory().setHostContext(hostContext());
    return module;
}

json describeBuses(IComponent& component, IAudioProcessor* processor, MediaType type,
                   BusDirection direction) {
    json buses = json::array();
    const int32 count = std::min(component.getBusCount(type, direction), 256);
    for (int32 i = 0; i < count; ++i) {
        BusInfo info{};
        if (component.getBusInfo(type, direction, i, info) != kResultOk)
            continue;
        json bus{{"name", text(info.name)},
                 {"channels", info.channelCount},
                 {"aux", info.busType == kAux}};
        SpeakerArrangement arrangement{};
        if (type == kAudio && processor &&
            processor->getBusArrangement(direction, i, arrangement) == kResultOk)
            bus["arrangement"] = arrangement;
        buses.push_back(std::move(bus));
    }
    return buses;
}

} // namespace

void pumpMessages() {
    MSG message;
    for (int i = 0; i < 1000 && PeekMessageW(&message, nullptr, 0, 0, PM_REMOVE); ++i) {
        TranslateMessage(&message);
        DispatchMessageW(&message);
    }
}

PluginInstance::PluginInstance(const std::string& path, const std::string& classId)
    : module_(openModule(path)) {
    auto uid = VST3::UID::fromString(classId);
    if (!uid)
        throw Error("invalid_request", "The plugin class ID is not valid.");
    uid_ = *uid;
    const auto& factory = module_->getFactory();
    for (const auto& info : factory.classInfos())
        if (info.ID() == uid_ && info.category() == kVstAudioEffectClass)
            name_ = info.name();
    if (name_.empty())
        throw Error("plugin_not_found", "The file does not contain the requested plugin.");

    try {
        component_ = factory.createInstance<IComponent>(uid_);
        if (!component_ || component_->initialize(hostContext()) != kResultOk) {
            component_ = nullptr;
            throw Error("plugin_init_failed", name_ + " failed to start.");
        }
        processor_ = U::cast<IAudioProcessor>(component_);
        if (!processor_)
            throw Error("plugin_init_failed", name_ + " does not process audio.");

        controller_ = U::cast<IEditController>(component_);
        if (!controller_) {
            TUID controllerId;
            if (component_->getControllerClassId(controllerId) == kResultOk)
                controller_ = factory.createInstance<IEditController>(VST3::UID(controllerId));
            if (controller_) {
                if (controller_->initialize(hostContext()) != kResultOk) {
                    controller_ = nullptr;
                    throw Error("plugin_init_failed", name_ + "'s controls failed to start.");
                }
                separateController_ = true;
            }
        }
        if (controller_) {
            handler_ = owned(static_cast<IComponentHandler*>(new QuietHandler));
            controller_->setComponentHandler(handler_);
        }
        if (separateController_) {
            auto a = U::cast<IConnectionPoint>(component_);
            auto b = U::cast<IConnectionPoint>(controller_);
            if (a && b) {
                componentLink_ = owned(new ConnectionProxy(a));
                controllerLink_ = owned(new ConnectionProxy(b));
                componentLink_->connect(b);
                controllerLink_->connect(a);
            }
            MemoryStream state;
            if (component_->getState(&state) == kResultOk) {
                state.seek(0, IBStream::kIBSeekSet, nullptr);
                controller_->setComponentState(&state);
            }
        }
    } catch (...) {
        release();
        throw;
    }
    pumpMessages();
}

PluginInstance::~PluginInstance() { release(); }

void PluginInstance::release() noexcept {
    if (running_)
        stop();
    if (componentLink_)
        componentLink_->disconnect();
    if (controllerLink_)
        controllerLink_->disconnect();
    componentLink_ = nullptr;
    controllerLink_ = nullptr;
    if (controller_) {
        controller_->setComponentHandler(nullptr);
        if (separateController_)
            controller_->terminate();
    }
    if (component_)
        component_->terminate();
    controller_ = nullptr;
    processor_ = nullptr;
    component_ = nullptr;
}

void PluginInstance::configure(double sampleRate, int32_t blockSize, bool asEffect) {
    if (processor_->canProcessSampleSize(kSample32) != kResultOk)
        throw Error("unsupported_format", name_ + " does not support 32-bit float audio.");

    std::vector<SpeakerArrangement> arrangements[2];
    for (BusDirection direction : {kInput, kOutput}) {
        const int32 count = component_->getBusCount(kAudio, direction);
        if (count < 0 || count > 256)
            throw Error("unsupported_buses", name_ + " reports an invalid number of buses.");
        for (int32 i = 0; i < count; ++i) {
            SpeakerArrangement current = SpeakerArr::kStereo;
            processor_->getBusArrangement(direction, i, current);
            const bool main = i == 0 && (direction == kOutput || asEffect);
            arrangements[direction].push_back(main ? SpeakerArr::kStereo : current);
        }
    }
    if (arrangements[kOutput].empty() || (asEffect && arrangements[kInput].empty()))
        throw Error("unsupported_buses", name_ + (asEffect ? " cannot be used as an effect."
                                                           : " has no audio output."));
    // A plugin may decline; what counts is the layout it ends up with.
    processor_->setBusArrangements(arrangements[kInput].data(), int32(arrangements[kInput].size()),
                                   arrangements[kOutput].data(), int32(arrangements[kOutput].size()));
    for (BusDirection direction : {kInput, kOutput}) {
        if (direction == kInput && !asEffect)
            continue;
        SpeakerArrangement actual{};
        if (processor_->getBusArrangement(direction, 0, actual) != kResultOk ||
            actual != SpeakerArr::kStereo)
            throw Error("unsupported_buses", name_ + " does not offer stereo audio.");
    }

    ProcessSetup setup{kOffline, kSample32, blockSize, sampleRate};
    if (processor_->setupProcessing(setup) != kResultOk)
        throw Error("unsupported_format", name_ + " does not support this sample rate or block size.");
    for (BusDirection direction : {kInput, kOutput})
        for (int32 i = 0; i < int32(arrangements[direction].size()); ++i)
            component_->activateBus(kAudio, direction, i, i == 0 && (direction == kOutput || asEffect));
    if (!asEffect && component_->getBusCount(kEvent, kInput) > 0)
        component_->activateBus(kEvent, kInput, 0, true);
}

void PluginInstance::start() {
    if (component_->setActive(true) != kResultOk)
        throw Error("plugin_init_failed", name_ + " could not be activated.");
    running_ = true;
    processor_->setProcessing(true); // optional for plugins, so the result is ignored
    pumpMessages();
}

void PluginInstance::stop() {
    if (!running_)
        return;
    running_ = false;
    processor_->setProcessing(false);
    component_->setActive(false);
}

std::vector<char> PluginInstance::saveState() {
    MemoryStream stream;
    if (!PresetFile::savePreset(&stream, FUID::fromTUID(uid_.data()), component_,
                                separateController_ ? controller_.get() : nullptr))
        throw Error("state_failed", name_ + " could not save its settings.");
    return {stream.getData(), stream.getData() + stream.getSize()};
}

void PluginInstance::loadState(std::vector<char> data) {
    MemoryStream stream(data.data(), TSize(data.size()));
    if (!PresetFile::loadPreset(&stream, FUID::fromTUID(uid_.data()), component_,
                                separateController_ ? controller_.get() : nullptr))
        throw Error("state_failed", "The saved settings do not belong to " + name_ + " or are damaged.");
    pumpMessages();
}

void PluginInstance::loadComponentState(std::vector<char> data) {
    MemoryStream stream(data.data(), TSize(data.size()));
    if (component_->setState(&stream) != kResultOk)
        throw Error("state_failed", name_ + " rejected the settings.");
    if (separateController_) {
        stream.seek(0, IBStream::kIBSeekSet, nullptr);
        controller_->setComponentState(&stream);
    }
    pumpMessages();
}

json PluginInstance::setParameter(uint32_t id, double normalized) {
    if (controller_) {
        const int32 count = std::min(controller_->getParameterCount(), kMaxParameters);
        for (int32 i = 0; i < count; ++i) {
            ParameterInfo info{};
            if (controller_->getParameterInfo(i, info) == kResultOk && info.id == id) {
                if (info.flags & ParameterInfo::kIsReadOnly)
                    throw Error("invalid_parameter", name_ + " has a read-only parameter with that ID.");
                if (!(normalized >= 0.0 && normalized <= 1.0))
                    throw Error("invalid_parameter", "Parameter values must be between 0 and 1.");
                controller_->setParamNormalized(id, normalized);
                String128 shown{};
                controller_->getParamStringByValue(id, normalized, shown);
                return {{"id", id}, {"name", text(info.title)}, {"value", normalized}, {"display", text(shown)}};
            }
        }
    }
    throw Error("invalid_parameter", name_ + " has no parameter with ID " + std::to_string(id) + ".");
}

bool PluginInstance::controllerParameter(int channel, int number, uint32_t& id) const {
    auto mapping = U::cast<IMidiMapping>(controller_);
    ParamID mapped{};
    if (!mapping || mapping->getMidiControllerAssignment(0, int16(channel), CtrlNumber(number),
                                                         mapped) != kResultOk)
        return false;
    id = mapped;
    return true;
}

bool PluginInstance::noteExpression(int channel, int number, uint32_t& type) const {
    switch (number) {
    case kCtrlModWheel: type = kVibratoTypeID; break;
    case kCtrlExpression: type = kExpressionTypeID; break;
    case 74: type = kBrightnessTypeID; break;
    case kPitchBend: type = kTuningTypeID; break;
    default: return false;
    }
    auto shapes = U::cast<INoteExpressionController>(controller_);
    const int32 count = shapes ? std::min(shapes->getNoteExpressionCount(0, int16(channel)), 1000) : 0;
    for (int32 i = 0; i < count; ++i) {
        NoteExpressionTypeInfo info{};
        if (shapes->getNoteExpressionInfo(0, int16(channel), i, info) == kResultOk && info.typeId == type)
            return true;
    }
    return false;
}

json PluginInstance::describe() {
    json result{{"audio_inputs", describeBuses(*component_, processor_, kAudio, kInput)},
                {"audio_outputs", describeBuses(*component_, processor_, kAudio, kOutput)},
                {"event_inputs", describeBuses(*component_, nullptr, kEvent, kInput)},
                {"latency_samples", processor_->getLatencySamples()},
                {"parameters", json::array()},
                {"program_lists", json::array()}};
    json rates = json::array();
    for (double rate : {44100.0, 48000.0, 88200.0, 96000.0}) {
        ProcessSetup setup{kOffline, kSample32, 512, rate};
        if (processor_->setupProcessing(setup) == kResultOk)
            rates.push_back(int(rate));
    }
    result["sample_rates"] = rates;
    if (controller_) {
        const int32 count = std::min(controller_->getParameterCount(), kMaxParameters);
        for (int32 i = 0; i < count; ++i) {
            ParameterInfo info{};
            if (controller_->getParameterInfo(i, info) != kResultOk)
                continue;
            const double fallback = info.defaultNormalizedValue;
            result["parameters"].push_back({{"id", info.id},
                                            {"name", text(info.title)},
                                            {"units", text(info.units)},
                                            {"steps", info.stepCount},
                                            {"default", std::isfinite(fallback) ? fallback : 0.0},
                                            {"automatable", (info.flags & ParameterInfo::kCanAutomate) != 0},
                                            {"read_only", (info.flags & ParameterInfo::kIsReadOnly) != 0}});
        }
        if (auto units = U::cast<IUnitInfo>(controller_)) {
            const int32 lists = std::min(units->getProgramListCount(), 256);
            for (int32 i = 0; i < lists; ++i) {
                ProgramListInfo info{};
                if (units->getProgramListInfo(i, info) == kResultOk)
                    result["program_lists"].push_back(
                        {{"name", text(info.name)}, {"programs", info.programCount}});
            }
        }
    }
    return result;
}

json describeModule(const std::string& path) {
    auto module = openModule(path);
    json classes = json::array();
    for (const auto& info : module->getFactory().classInfos()) {
        if (info.category() != kVstAudioEffectClass)
            continue;
        json entry{{"class_id", info.ID().toString()}, {"name", info.name()},
                   {"vendor", info.vendor()},          {"version", info.version()},
                   {"sdk_version", info.sdkVersion()}, {"categories", info.subCategories()}};
        try {
            entry.update(PluginInstance(path, info.ID().toString()).describe());
            entry["status"] = "ok";
        } catch (const Error& error) {
            entry["status"] = "failed";
            entry["reason"] = error.what();
        }
        classes.push_back(std::move(entry));
    }
    return {{"vendor", module->getFactory().info().vendor()}, {"classes", std::move(classes)}};
}

} // namespace daw

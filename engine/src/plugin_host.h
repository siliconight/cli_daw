#pragma once
#include <json.hpp>
#include <memory>
#include <string>
#include <vector>

#include "pluginterfaces/vst/ivstaudioprocessor.h"
#include "pluginterfaces/vst/ivstcomponent.h"
#include "pluginterfaces/vst/ivsteditcontroller.h"
#include "public.sdk/source/vst/hosting/connectionproxy.h"
#include "public.sdk/source/vst/hosting/module.h"

namespace daw {

/// Loads a VST3 module and lists its audio classes, creating each one.
nlohmann::json describeModule(const std::string& path);

/// One live VST3 instance with a stereo main output.
class PluginInstance {
public:
    PluginInstance(const std::string& path, const std::string& classId);
    ~PluginInstance();
    PluginInstance(const PluginInstance&) = delete;
    PluginInstance& operator=(const PluginInstance&) = delete;

    /// Negotiates stereo buses and prepares for offline processing.
    void configure(double sampleRate, int32_t blockSize, bool asEffect);
    void start();
    void stop();

    /// Standard .vstpreset data: component and controller state together.
    std::vector<char> saveState();
    void loadState(std::vector<char> data);
    /// Raw component state, for formats a plugin documents as its own state.
    void loadComponentState(std::vector<char> data);

    /// Checks that a parameter exists and mirrors its value to the controller.
    /// Returns its name and the value as the plugin displays it.
    nlohmann::json setParameter(uint32_t id, double normalized);
    /// Parameter controlled by a MIDI controller, if the plugin maps one.
    bool controllerParameter(int channel, int number, uint32_t& id) const;

    /// The kind of note expression that stands for a controller, if the plugin lets single notes be shaped that way.
    bool noteExpression(int channel, int number, uint32_t& type) const;

    uint32_t latency() const { return processor_->getLatencySamples(); }
    const std::string& name() const { return name_; }
    Steinberg::Vst::IComponent& component() { return *component_; }
    Steinberg::Vst::IAudioProcessor& processor() { return *processor_; }
    nlohmann::json describe();

private:
    void release() noexcept;
    VST3::Hosting::Module::Ptr module_;
    VST3::UID uid_;
    std::string name_;
    Steinberg::IPtr<Steinberg::Vst::IComponent> component_;
    Steinberg::IPtr<Steinberg::Vst::IAudioProcessor> processor_;
    Steinberg::IPtr<Steinberg::Vst::IEditController> controller_;
    Steinberg::IPtr<Steinberg::Vst::ConnectionProxy> componentLink_, controllerLink_;
    Steinberg::IPtr<Steinberg::Vst::IComponentHandler> handler_;
    bool separateController_ = false;
    bool running_ = false;
};

/// Lets plugins that rely on a Windows message loop do their pending work.
void pumpMessages();

} // namespace daw

// The guitar amplifier as a VST3 effect. One guitar goes in, so a stereo input is added up, and both sides hear the same speaker.
#include "amp.h"

#include "public.sdk/source/main/pluginfactory.h"
#include "public.sdk/source/vst/vstsinglecomponenteffect.h"

#include "base/source/fstreamer.h"
#include "pluginterfaces/base/ibstream.h"
#include "pluginterfaces/vst/ivstparameterchanges.h"
#include <algorithm>
#include <atomic>
#include <cmath>
#include <xmmintrin.h>

using namespace Steinberg;
using namespace Steinberg::Vst;

namespace {

enum : ParamID { kInput = 1, kChannel, kVolume, kTone, kSpeed, kIntensity, kCabinet, kOutput, kSag, kBias, kVariation, kKnobEnd, kMeter = 100 };
constexpr int kKnobs = kKnobEnd - kInput;
constexpr double kStart[kKnobs] = {0.5, 0, 0.4, 0.5, 0.4, 0, 2.0 / 3, 0.5, 0.5, 0.5, 0};
constexpr int32 kFormat = 0x57475231; // the first word of a saved state
constexpr int kBlock = 256;

class Plugin : public SingleComponentEffect {
public:
    static FUnknown* create(void*) { return static_cast<IAudioProcessor*>(new Plugin); }

    tresult PLUGIN_API initialize(FUnknown* context) override {
        const tresult result = SingleComponentEffect::initialize(context);
        if (result != kResultOk)
            return result;
        addAudioInput(STR16("Guitar"), SpeakerArr::kStereo);
        addAudioOutput(STR16("Out"), SpeakerArr::kStereo);
        const auto range = [this](const char16* name, ParamID id, double low, double high, const char16* unit) {
            auto* p = new RangeParameter(name, id, unit, low, high, low + (high - low) * kStart[id - kInput]);
            p->setPrecision(1);
            parameters.addParameter(p);
        };
        const auto list = [this](const char16* name, ParamID id, std::initializer_list<const char16*> choices) {
            auto* p = new StringListParameter(name, id);
            for (const auto* c : choices)
                p->appendString(c);
            p->getInfo().defaultNormalizedValue = kStart[id - kInput];
            p->setNormalized(kStart[id - kInput]);
            parameters.addParameter(p);
        };
        range(STR16("Input"), kInput, -24, 24, STR16("dB"));
        list(STR16("Channel"), kChannel, {STR16("Normal"), STR16("Bright")});
        range(STR16("Volume"), kVolume, 0, 10, nullptr);
        range(STR16("Tone"), kTone, 0, 10, nullptr);
        range(STR16("Tremolo speed"), kSpeed, 0, 10, nullptr);
        range(STR16("Tremolo intensity"), kIntensity, 0, 10, nullptr);
        list(STR16("Cabinet"), kCabinet, {STR16("Off"), STR16("Warm"), STR16("Balanced"), STR16("Bright")});
        range(STR16("Output"), kOutput, -24, 24, STR16("dB"));
        range(STR16("Sag"), kSag, 0, 10, nullptr);
        range(STR16("Bias"), kBias, 0, 10, nullptr);
        list(STR16("Variation"), kVariation, {STR16("1"), STR16("2"), STR16("3"), STR16("4"), STR16("5"), STR16("6"), STR16("7"), STR16("8")});
        // Full means that the guitar is louder than any pickup, or that the interface before it has clipped.
        parameters.addParameter(STR16("Input level"), STR16("dB"), 0, 0, ParameterInfo::kIsReadOnly, kMeter);
        for (int i = 0; i < kKnobs; ++i)
            knobs_[i] = kStart[i];
        return kResultOk;
    }

    tresult PLUGIN_API setBusArrangements(SpeakerArrangement* in, int32 ins, SpeakerArrangement* out, int32 outs) override {
        if (ins != 1 || outs != 1 || in[0] != out[0] || (in[0] != SpeakerArr::kStereo && in[0] != SpeakerArr::kMono))
            return kResultFalse;
        return SingleComponentEffect::setBusArrangements(in, ins, out, outs);
    }

    tresult PLUGIN_API setupProcessing(ProcessSetup& setup) override {
        if (!(setup.sampleRate >= 8000 && setup.sampleRate <= 2e6))
            return kResultFalse;
        return SingleComponentEffect::setupProcessing(setup);
    }

    tresult PLUGIN_API setActive(TBool state) override {
        if (state) {
            turnKnobs();
            amp_.prepare(processSetup.sampleRate);
        }
        return SingleComponentEffect::setActive(state);
    }

    uint32 PLUGIN_API getLatencySamples() override { return processSetup.sampleRate < 170e3 ? 32 : 0; }
    uint32 PLUGIN_API getTailSamples() override { return uint32(processSetup.sampleRate / 2); }
    tresult PLUGIN_API canProcessSampleSize(int32 size) override { return size == kSample32 ? kResultTrue : kResultFalse; }

    tresult PLUGIN_API process(ProcessData& data) override {
        const unsigned mode = _mm_getcsr();
        _mm_setcsr(mode | 0x8040); // tiny numbers count as zero
        if (auto* all = data.inputParameterChanges)
            for (int32 i = 0; i < all->getParameterCount(); ++i)
                if (auto* queue = all->getParameterData(i)) {
                    int32 offset;
                    ParamValue value;
                    const ParamID id = queue->getParameterId();
                    if (id >= kInput && id < kKnobEnd && queue->getPointCount() > 0 &&
                        queue->getPoint(queue->getPointCount() - 1, offset, value) == kResultTrue)
                        knobs_[id - kInput] = std::clamp(value, 0.0, 1.0);
                }
        turnKnobs();
        if (data.numSamples > 0 && data.numOutputs > 0 && data.numInputs > 0) {
            const int32 sides = data.inputs[0].numChannels, outs = data.outputs[0].numChannels;
            float in[kBlock], out[kBlock];
            for (int32 at = 0; at < data.numSamples; at += kBlock) {
                const int32 count = std::min<int32>(kBlock, data.numSamples - at);
                for (int32 n = 0; n < count; ++n) {
                    float sum = 0;
                    for (int32 c = 0; c < sides; ++c)
                        sum += data.inputs[0].channelBuffers32[c][at + n];
                    in[n] = sides > 1 ? sum / float(sides) : sum;
                }
                amp_.process(in, out, count);
                for (int32 c = 0; c < outs; ++c)
                    std::copy_n(out, count, data.outputs[0].channelBuffers32[c] + at);
            }
            data.outputs[0].silenceFlags = 0;
            if (auto* changes = data.outputParameterChanges) {
                int32 index;
                if (auto* queue = changes->addParameterData(kMeter, index))
                    queue->addPoint(data.numSamples - 1, std::min(1.0, amp_.inputPeak() / 1.4), index);
            }
        }
        _mm_setcsr(mode);
        return kResultOk;
    }

    tresult PLUGIN_API setState(IBStream* stream) override {
        if (!stream)
            return kResultFalse;
        IBStreamer s(stream, kLittleEndian);
        int32 format = 0, count = 0;
        if (!s.readInt32(format) || format != kFormat || !s.readInt32(count) || count != kKnobs)
            return kResultFalse;
        double read[kKnobs];
        for (double& v : read)
            if (!s.readDouble(v) || !(v >= 0 && v <= 1))
                return kResultFalse;
        for (int i = 0; i < kKnobs; ++i) {
            knobs_[i] = read[i];
            setParamNormalized(ParamID(kInput + i), read[i]);
        }
        return kResultOk;
    }

    tresult PLUGIN_API getState(IBStream* stream) override {
        if (!stream)
            return kResultFalse;
        IBStreamer s(stream, kLittleEndian);
        bool ok = s.writeInt32(kFormat) && s.writeInt32(kKnobs);
        for (const auto& k : knobs_)
            ok = ok && s.writeDouble(k);
        return ok ? kResultOk : kResultFalse;
    }

private:
    void turnKnobs() {
        auto& s = amp_.settings;
        const auto at = [this](ParamID id) { return knobs_[id - kInput].load(std::memory_order_relaxed); };
        s.input = 48 * at(kInput) - 24;
        s.bright = at(kChannel) >= 0.5;
        s.volume = at(kVolume);
        s.tone = at(kTone);
        s.speed = at(kSpeed);
        s.intensity = at(kIntensity);
        s.cabinet = amp::Cabinet(std::min(3, int(at(kCabinet) * 4)));
        s.output = 48 * at(kOutput) - 24;
        s.sag = at(kSag);
        s.bias = at(kBias);
        s.variation = std::min(7, int(at(kVariation) * 8)); // takes effect when the plugin is switched on
    }

    amp::Amp amp_;
    std::atomic<double> knobs_[kKnobs]{};
};

} // namespace

BEGIN_FACTORY_DEF("CLI DAW", "https://github.com/siliconight/cli_daw", "")
DEF_CLASS2(INLINE_UID(0x4B1D7A63, 0x91E24C58, 0xB6073FD1, 0x57475231), PClassInfo::kManyInstances, kVstAudioEffectClass,
           "Woodgrain", 0, Vst::PlugType::kFxDistortion, "0.5.0", kVstVersionString, Plugin::create)
END_FACTORY

// What our amplifiers have in common as VST3 effects. One guitar goes in, so a stereo input is added up, and both sides hear the same speaker.
#pragma once
#include "public.sdk/source/main/pluginfactory.h"
#include "public.sdk/source/vst/vstsinglecomponenteffect.h"

#include "base/source/fstreamer.h"
#include "pluginterfaces/base/ibstream.h"
#include "pluginterfaces/vst/ivstparameterchanges.h"
#include <algorithm>
#include <atomic>
#include <cmath>
#include <xmmintrin.h>

namespace amp {
using namespace Steinberg;
using namespace Steinberg::Vst;

constexpr ParamID kInput = 1, kMeter = 100; // the knobs count up from the first
constexpr int kBlock = 256;

/// `Core` does the work. `kKnobs` is how many knobs there are, and `kFormat` the first word of a saved state.
template <typename Core, int kKnobs, int32 kFormat> class AmpPlugin : public SingleComponentEffect {
public:

    tresult PLUGIN_API initialize(FUnknown* context) override {
        const tresult result = SingleComponentEffect::initialize(context);
        if (result != kResultOk)
            return result;
        addAudioInput(STR16("Guitar"), SpeakerArr::kStereo);
        addAudioOutput(STR16("Out"), SpeakerArr::kStereo);
        next_ = kInput; // a host may close and start it again
        addKnobs();
        // Full means that the guitar is louder than any pickup, or that the interface before it has clipped.
        parameters.addParameter(STR16("Input level"), STR16("dB"), 0, 0, ParameterInfo::kIsReadOnly, kMeter);
        for (int i = 0; i < kKnobs; ++i)
            knobs_[i] = parameters.getParameter(ParamID(kInput + i))->getInfo().defaultNormalizedValue;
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

    uint32 PLUGIN_API getLatencySamples() override { return processSetup.sampleRate < 170e3 ? 32 : 0; } // known before the core is ready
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
                    if (id >= kInput && id < kInput + ParamID(kKnobs) && queue->getPointCount() > 0 &&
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

protected:
    virtual void addKnobs() = 0;  // as many as there are, in order
    virtual void turnKnobs() = 0; // gives them to the core
    void range(const char16* name, double low, double high, double start, const char16* unit = nullptr) {
        auto* p = new RangeParameter(name, next_++, unit, low, high, start);
        p->setPrecision(1);
        parameters.addParameter(p);
    }
    void list(const char16* name, std::initializer_list<const char16*> choices, int start = 0) {
        auto* p = new StringListParameter(name, next_++);
        for (const auto* c : choices)
            p->appendString(c);
        const double at = double(start) / double(choices.size() - 1);
        p->getInfo().defaultNormalizedValue = at;
        p->setNormalized(at);
        parameters.addParameter(p);
    }
    double at(int knob) const { return knobs_[knob].load(std::memory_order_relaxed); }
    int choice(int knob, int count) const { return std::min(count - 1, int(at(knob) * count)); }

    Core amp_;

private:
    std::atomic<double> knobs_[kKnobs]{};
    ParamID next_ = kInput;
};

} // namespace amp

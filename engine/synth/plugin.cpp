// The synth as a VST3 instrument. An instrument is a recipe: JSON text that is also the saved state.
#include "synth.h"

#include "public.sdk/source/main/pluginfactory.h"
#include "public.sdk/source/vst/vstsinglecomponenteffect.h"

#include "base/source/fstreamer.h"
#include "pluginterfaces/base/ibstream.h"
#include "pluginterfaces/base/ustring.h"
#include "pluginterfaces/vst/ivstevents.h"
#include "pluginterfaces/vst/ivstmidicontrollers.h"
#include "pluginterfaces/vst/ivstnoteexpression.h"
#include "pluginterfaces/vst/ivstparameterchanges.h"
#include <algorithm>
#include <atomic>
#include <cmath>
#include <json.hpp>
#include <mutex>
#include <string>
#include <xmmintrin.h>

using namespace Steinberg;
using namespace Steinberg::Vst;
using nlohmann::json;

namespace {

const char* const kRecipes[] = {
#include "recipes.inc"
};
constexpr int kRecipeCount = int(sizeof kRecipes / sizeof kRecipes[0]);
constexpr int32 kLongest = 64 * 1024;

// Knobs run from 0 to 1. In the middle, an instrument sounds as its recipe says.
enum : ParamID { kInstrument = 1, kTone, kDrive, kWeight, kAttack, kRelease, kMotion, kLevel, kKnobEnd,
                 kBend = 100, kWheel, kExpression, kBrightness, kPedal, kPressure };
struct Knob {
    ParamID id;
    const char16* name;
    const char* key;
};
const Knob kKnobs[] = {{kTone, STR16("Tone"), "tone"},          {kDrive, STR16("Drive"), "drive"},
                       {kWeight, STR16("Weight"), "weight"},    {kAttack, STR16("Attack"), "attack"},
                       {kRelease, STR16("Release"), "release"}, {kMotion, STR16("Motion"), "motion"},
                       {kLevel, STR16("Level"), "level"}};

/// What a host may shape for each note by itself, with the standard meaning.
struct Shape {
    NoteExpressionTypeID id;
    const char* name;
    const char* brief;
    const char* units;
    double rest; // where it stands before anybody moves it
    int32 flags;
};
const Shape kShapes[] = {{kExpressionTypeID, "Expression", "Expr", "%", 1, 0},
                         {kVibratoTypeID, "Vibrato", "Vib", "%", 0, 0},
                         {kBrightnessTypeID, "Brightness", "Bright", "%", 0.5, NoteExpressionTypeInfo::kIsBipolar},
                         {kTuningTypeID, "Tuning", "Tune", "semitones", 0.5, NoteExpressionTypeInfo::kIsBipolar}};
const Shape* shapeOf(NoteExpressionTypeID id) {
    for (const auto& s : kShapes)
        if (s.id == id)
            return &s;
    return nullptr;
}

struct Recipe {
    std::string name;
    vcse::Patch patch;
};

/// Refuses anything it does not know, or that is out of range, so a typing error is never silently ignored.
bool parse(const std::string& text, Recipe& out, json* knobs = nullptr) {
    const json root = json::parse(text, nullptr, false);
    if (!root.is_object() || root.value("format", json()) != json("vcse-1") || !root.contains("name") ||
        !root["name"].is_string() || !root.contains("sound") || !root["sound"].is_object())
        return false;
    out.name = root["name"].get<std::string>().substr(0, 60);
    out.patch = {};
    for (const auto& [key, value] : root["sound"].items()) {
        bool known = false;
        for (int i = 0; i < vcse::kGritCount && !known; ++i) {
            const auto& f = vcse::kGrits[i];
            if (key == f.name && value.is_number()) {
                const double v = value;
                if (!(v >= f.low && v <= f.high))
                    return false;
                out.patch.*f.layer.*f.value = v;
                known = true;
            }
        }
        for (int i = 0; i < vcse::kFieldCount && !known; ++i)
            if (key == vcse::kFields[i].name && value.is_number()) {
                const double v = value.get<double>();
                if (!(v >= vcse::kFields[i].low && v <= vcse::kFields[i].high))
                    return false;
                out.patch.*vcse::kFields[i].value = v;
                known = true;
            }
        for (int i = 0; i < vcse::kListCount && !known; ++i) {
            const auto& list = vcse::kLists[i];
            if (key != list.name || !value.is_array() || value.size() > size_t(list.count))
                continue;
            for (size_t n = 0; n < value.size(); ++n) {
                if (!value[n].is_number() || !(value[n].get<double>() >= list.low && value[n].get<double>() <= list.high))
                    return false;
                reinterpret_cast<double*>(reinterpret_cast<char*>(&out.patch) + list.offset)[n] = value[n].get<double>();
            }
            known = true;
        }
        if (!known)
            return false;
    }
    if (knobs)
        *knobs = root.value("knobs", json::object());
    return true;
}

class Plugin : public SingleComponentEffect, public IMidiMapping, public INoteExpressionController {
public:
    static FUnknown* create(void*) { return static_cast<IAudioProcessor*>(new Plugin); }

    tresult PLUGIN_API initialize(FUnknown* context) override {
        const tresult result = SingleComponentEffect::initialize(context);
        if (result != kResultOk)
            return result;
        addEventInput(STR16("Notes"), 16);
        addAudioOutput(STR16("Out"), SpeakerArr::kStereo);
        auto* list = new StringListParameter(STR16("Instrument"), kInstrument, nullptr,
                                             ParameterInfo::kCanAutomate | ParameterInfo::kIsList);
        for (const char* text : kRecipes) {
            Recipe recipe;
            if (!parse(text, recipe))
                return kResultFalse;
            String128 name;
            UString(name, 128).fromAscii(recipe.name.c_str());
            list->appendString(name);
            built_.push_back(std::make_unique<vcse::Sound>(recipe.patch));
            texts_.push_back(text);
        }
        parameters.addParameter(list);
        for (const auto& knob : kKnobs)
            parameters.addParameter(knob.name, nullptr, 0, 0.5, ParameterInfo::kCanAutomate, knob.id);
        parameters.addParameter(STR16("Pitch bend"), nullptr, 0, 0.5, ParameterInfo::kCanAutomate, kBend);
        parameters.addParameter(STR16("Vibrato"), nullptr, 0, 0, ParameterInfo::kCanAutomate, kWheel);
        parameters.addParameter(STR16("Expression"), nullptr, 0, 1, ParameterInfo::kCanAutomate, kExpression);
        parameters.addParameter(STR16("Brightness"), nullptr, 0, 0.5, ParameterInfo::kCanAutomate, kBrightness);
        parameters.addParameter(STR16("Sustain pedal"), nullptr, 1, 0, ParameterInfo::kCanAutomate, kPedal);
        parameters.addParameter(STR16("Pressure"), nullptr, 0, 0, ParameterInfo::kCanAutomate, kPressure);
        text_ = texts_[0];
        wanted_ = built_[0].get();
        return kResultOk;
    }

    tresult PLUGIN_API setBusArrangements(SpeakerArrangement*, int32 ins, SpeakerArrangement* out, int32 outs) override {
        return ins == 0 && outs == 1 && out[0] == SpeakerArr::kStereo ? kResultTrue : kResultFalse;
    }

    tresult PLUGIN_API setupProcessing(ProcessSetup& setup) override {
        if (!(setup.sampleRate >= 1000 && setup.sampleRate <= 2e6))
            return kResultFalse;
        const tresult result = SingleComponentEffect::setupProcessing(setup);
        synth_.prepare(setup.sampleRate);
        return result;
    }

    tresult PLUGIN_API setActive(TBool state) override {
        if (state) {
            synth_.prepare(processSetup.sampleRate);
            turnKnobs();
            playing_ = played_ = wanted_.load();
            synth_.play(played_);
        }
        return SingleComponentEffect::setActive(state);
    }

    uint32 PLUGIN_API getLatencySamples() override { return uint32(synth_.latency()); }
    uint32 PLUGIN_API getTailSamples() override { return kInfiniteTail; }
    tresult PLUGIN_API canProcessSampleSize(int32 size) override { return size == kSample32 ? kResultTrue : kResultFalse; }

    tresult PLUGIN_API process(ProcessData& data) override {
        const unsigned mode = _mm_getcsr();
        _mm_setcsr(mode | 0x8040); // tiny numbers count as zero, which keeps long tails fast
        // Say which sound is in use before looking at it, so that nobody deletes it.
        const vcse::Sound* sound = wanted_;
        do
            playing_ = sound;
        while ((sound = wanted_) != playing_);
        if (sound != played_)
            synth_.play(played_ = sound);

        if (knobsMoved_.exchange(false))
            turnKnobs();

        struct Change {
            int32 at;
            ParamID id;
            double value;
        };
        Change changes[512];
        int count = 0;
        if (auto* all = data.inputParameterChanges)
            for (int32 i = 0; i < all->getParameterCount(); ++i)
                if (auto* queue = all->getParameterData(i))
                    for (int32 p = 0; p < queue->getPointCount(); ++p) {
                        int32 offset;
                        ParamValue value;
                        if (queue->getPoint(p, offset, value) != kResultTrue)
                            continue;
                        if (count == 512) // keep the last word of every control
                            --count;
                        changes[count++] = {offset, queue->getParameterId(), std::clamp(value, 0.0, 1.0)};
                    }
        // A small insertion sort: std::stable_sort may ask for memory.
        for (int i = 1; i < count; ++i)
            for (int j = i; j > 0 && changes[j].at < changes[j - 1].at; --j)
                std::swap(changes[j], changes[j - 1]);

        const bool heard = data.numOutputs > 0 && data.numSamples > 0;
        const int32 events = data.inputEvents ? data.inputEvents->getEventCount() : 0;
        int32 event = 0, at = 0;
        int change = 0;
        Event e{};
        bool ready = false;
        for (;;) {
            for (; change < count && changes[change].at <= at; ++change)
                turn(changes[change].id, changes[change].value);
            for (;;) {
                if (!ready) {
                    if (event >= events)
                        break;
                    ready = data.inputEvents->getEvent(event++, e) == kResultOk;
                    continue;
                }
                if (e.sampleOffset > at)
                    break;
                handle(e);
                ready = false;
            }
            if (at >= data.numSamples)
                break;
            int32 until = data.numSamples;
            if (change < count)
                until = std::min(until, std::max(at + 1, changes[change].at));
            if (ready)
                until = std::min(until, std::max(at + 1, e.sampleOffset));
            if (heard)
                synth_.render(data.outputs[0].channelBuffers32[0] + at, data.outputs[0].channelBuffers32[1] + at, until - at);
            at = until;
        }
        for (; change < count; ++change)
            turn(changes[change].id, changes[change].value);
        if (heard)
            data.outputs[0].silenceFlags = synth_.quiet() ? 3 : 0;
        _mm_setcsr(mode);
        return kResultOk;
    }

    // The state is a recipe, plus where the knobs stand. A recipe file is therefore a state as well.
    tresult PLUGIN_API setState(IBStream* stream) override {
        if (!stream)
            return kResultFalse;
        std::string text(size_t(kLongest) + 1, '\0');
        int32 size = 0;
        if (stream->read(text.data(), kLongest + 1, &size) != kResultOk || size <= 0 || size > kLongest)
            return kResultFalse;
        text.resize(size_t(size));
        Recipe recipe;
        json knobs;
        if (!parse(text, recipe, &knobs) || !knobs.is_object())
            return kResultFalse;
        auto sound = std::make_unique<vcse::Sound>(recipe.patch);
        const std::lock_guard lock(guard_);
        for (const auto& knob : kKnobs) {
            const json value = knobs.value(knob.key, json(0.5));
            setParamNormalized(knob.id, value.is_number() ? std::clamp(value.get<double>(), 0.0, 1.0) : 0.5);
        }
        for (int i = 0; i < kRecipeCount; ++i)
            if (json::parse(texts_[size_t(i)], nullptr, false)["name"] == recipe.name)
                setParamNormalized(kInstrument, kRecipeCount > 1 ? double(i) / (kRecipeCount - 1) : 0);
        text_ = text;
        wanted_ = sound.get();
        for (auto it = loaded_.begin(); it != loaded_.end();)
            it = it->get() != playing_ ? loaded_.erase(it) : it + 1;
        loaded_.push_back(std::move(sound));
        chosen_ = -1;
        knobsMoved_ = true;
        return kResultOk;
    }

    tresult PLUGIN_API getState(IBStream* stream) override {
        if (!stream)
            return kResultFalse;
        const std::lock_guard lock(guard_);
        const int chosen = chosen_;
        json root = json::parse(chosen >= 0 ? std::string(texts_[size_t(chosen)]) : text_, nullptr, false);
        for (const auto& knob : kKnobs)
            root["knobs"][knob.key] = getParamNormalized(knob.id);
        std::string text = root.dump(1);
        int32 written = 0;
        return stream->write(text.data(), int32(text.size()), &written) == kResultOk && written == int32(text.size())
                   ? kResultOk
                   : kResultFalse;
    }

    tresult PLUGIN_API getMidiControllerAssignment(int32 bus, int16, CtrlNumber number, ParamID& id) override {
        if (bus != 0)
            return kResultFalse;
        switch (number) {
        case kPitchBend: id = kBend; break;
        case kCtrlModWheel: id = kWheel; break;
        case kCtrlExpression: id = kExpression; break;
        case 74: id = kBrightness; break; // the SDK calls it resonance, but everyone sends it for brightness
        case kCtrlSustainOnOff: id = kPedal; break;
        case kAfterTouch: id = kPressure; break;
        default: return kResultFalse;
        }
        return kResultTrue;
    }

    int32 PLUGIN_API getNoteExpressionCount(int32 bus, int16) override { return bus == 0 ? int32(std::size(kShapes)) : 0; }
    tresult PLUGIN_API getNoteExpressionInfo(int32 bus, int16, int32 index, NoteExpressionTypeInfo& info) override {
        if (bus != 0 || index < 0 || index >= int32(std::size(kShapes)))
            return kResultFalse;
        const Shape& s = kShapes[index];
        info = {};
        info.typeId = s.id;
        UString(info.title, 128).fromAscii(s.name);
        UString(info.shortTitle, 128).fromAscii(s.brief);
        UString(info.units, 128).fromAscii(s.units);
        info.unitId = -1;
        info.valueDesc = {s.rest, 0, 1, 0};
        info.associatedParameterId = kNoParamId;
        info.flags = s.flags;
        return kResultOk;
    }
    tresult PLUGIN_API getNoteExpressionStringByValue(int32 bus, int16, NoteExpressionTypeID id, NoteExpressionValue value,
                                                      String128 text) override {
        if (bus != 0 || !shapeOf(id))
            return kResultFalse;
        UString(text, 128).printFloat(id == kTuningTypeID ? 240 * (value - 0.5) : 100 * value, 2);
        return kResultOk;
    }
    tresult PLUGIN_API getNoteExpressionValueByString(int32 bus, int16, NoteExpressionTypeID id, const TChar* text,
                                                      NoteExpressionValue& value) override {
        double number = 0;
        if (bus != 0 || !shapeOf(id) || !text || !UString(const_cast<TChar*>(text), 128).scanFloat(number))
            return kResultFalse;
        value = std::clamp(id == kTuningTypeID ? number / 240 + 0.5 : number / 100, 0.0, 1.0);
        return kResultOk;
    }

    OBJ_METHODS(Plugin, SingleComponentEffect)
    tresult PLUGIN_API queryInterface(const TUID _iid, void** obj) override {
        DEF_INTERFACE(IMidiMapping)
        DEF_INTERFACE(INoteExpressionController)
        return SingleComponentEffect::queryInterface(_iid, obj);
    }
    REFCOUNT_METHODS(SingleComponentEffect)

private:
    void handle(const Event& e) {
        if (e.type == Event::kNoteOnEvent) {
            if (e.noteOn.velocity > 0)
                synth_.noteOn(e.noteOn.noteId, e.noteOn.channel, e.noteOn.pitch, e.noteOn.velocity);
            else
                synth_.noteOff(e.noteOn.noteId, e.noteOn.channel, e.noteOn.pitch);
        } else if (e.type == Event::kNoteOffEvent) {
            synth_.noteOff(e.noteOff.noteId, e.noteOff.channel, e.noteOff.pitch);
        } else if (e.type == Event::kPolyPressureEvent) {
            const auto& p = e.polyPressure;
            if (std::isfinite(p.pressure))
                synth_.shape(p.noteId, p.channel, p.pitch, &vcse::Own::pressure, std::clamp(double(p.pressure), 0.0, 1.0));
        } else if (e.type == Event::kNoteExpressionValueEvent) {
            const auto& n = e.noteExpressionValue;
            if (n.noteId == -1 || !std::isfinite(n.value)) // only an ID says which note is meant
                return;
            const double value = std::clamp(n.value, 0.0, 1.0);
            switch (n.typeId) {
            case kExpressionTypeID: synth_.shape(n.noteId, 0, 0, &vcse::Own::expression, value); break;
            case kVibratoTypeID: synth_.shape(n.noteId, 0, 0, &vcse::Own::vibrato, value); break;
            case kBrightnessTypeID: synth_.shape(n.noteId, 0, 0, &vcse::Own::tone, 4 * value - 2); break;
            case kTuningTypeID: synth_.shape(n.noteId, 0, 0, &vcse::Own::bend, 240 * (value - 0.5)); break;
            default: break;
            }
        }
    }

    void turn(ParamID id, double value) {
        auto& c = synth_.controls;
        const double side = 2 * value - 1;
        switch (id) {
        case kInstrument: {
            const int i = std::min(kRecipeCount - 1, int(value * kRecipeCount));
            if (i != chosen_) {
                chosen_ = i;
                wanted_ = built_[size_t(i)].get();
                playing_ = played_ = built_[size_t(i)].get();
                synth_.play(played_);
            }
            break;
        }
        case kTone: tone_ = side * 2; break;
        case kDrive: c.drive = side * 12; break;
        case kWeight: c.weight = side * 12; break;
        case kAttack: c.attack = std::pow(8.0, side); break;
        case kRelease: c.release = std::pow(8.0, side); break;
        case kMotion: c.motion = value * 2; break;
        case kLevel: c.level = side * 24; break;
        case kBend: c.bend = side * 2; break;
        case kWheel: c.wheel = value; break;
        case kExpression: c.expression = value; break;
        case kBrightness: bright_ = side * 2; break;
        case kPedal: synth_.pedal(value >= 0.5); break;
        case kPressure: c.pressure = value; break;
        default: break;
        }
        c.tone = tone_ + bright_;
    }
    void turnKnobs() {
        for (const auto& knob : kKnobs)
            turn(knob.id, getParamNormalized(knob.id));
    }

    vcse::Synth synth_;
    std::vector<std::unique_ptr<vcse::Sound>> built_, loaded_;
    std::vector<const char*> texts_;
    std::string text_;
    std::mutex guard_;
    std::atomic<const vcse::Sound*> wanted_{nullptr}, playing_{nullptr};
    const vcse::Sound* played_ = nullptr;
    std::atomic<bool> knobsMoved_{false};
    std::atomic<int> chosen_{-1}; // which built-in recipe was picked with the knob, or -1 for a loaded one
    double tone_ = 0, bright_ = 0;
};

} // namespace

BEGIN_FACTORY_DEF("CLI DAW", "https://github.com/siliconight/cli_daw", "")
DEF_CLASS2(INLINE_UID(0x7C1E4B52, 0x3D9A4F06, 0xA8E15C20, 0x56435345), PClassInfo::kManyInstances, kVstAudioEffectClass,
           "VCSE", 0, PlugType::kInstrumentSynth, "0.3.0", kVstVersionString, Plugin::create)
END_FACTORY

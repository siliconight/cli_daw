// Deterministic test plugins. Every kind is built from this file.
#include "public.sdk/source/main/pluginfactory.h"
#include "public.sdk/source/vst/vstsinglecomponenteffect.h"

#include "base/source/fstreamer.h"
#include "pluginterfaces/base/ustring.h"
#include "pluginterfaces/vst/ivstevents.h"
#include "pluginterfaces/vst/ivstmidicontrollers.h"
#include "pluginterfaces/vst/ivstparameterchanges.h"
#include <algorithm>
#include <cmath>
#include <limits>
#include <vector>
#include <winsock2.h>
#include <windows.h>
#include <fstream>
#include <string>

using namespace Steinberg;
using namespace Steinberg::Vst;

namespace {

enum Kind { kSynth, kGain, kLatency, kCrashOnLoad, kHangOnLoad, kCrashOnRender, kBadAudio, kProbe };
constexpr Kind kKind = Kind(FIXTURE_KIND);
constexpr bool kIsEffect = kKind == kGain || kKind == kLatency;
constexpr uint32 kDelay = 64;
constexpr ParamID kLevel = 1; // linear gain, 0..1 maps to 0..2; default is unity
constexpr double kDefaultLevel = 0.5;

/// Tries things a confined plugin must not manage. Each success becomes a parameter
/// default of 1. The two target paths come from probe.txt next to the plugin.
struct Probe {
    double read = 0, write = 0, network = 0, launch = 0;
    Probe() {
        wchar_t self[1024];
        HMODULE module = nullptr;
        GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS, reinterpret_cast<LPCWSTR>(&kDelay), &module);
        GetModuleFileNameW(module, self, 1024);
        std::wstring folder(self);
        std::ifstream config(folder.substr(0, folder.find_last_of(L'\\')) + L"\\probe.txt");
        std::string readPath, writePath;
        std::getline(config, readPath);
        std::getline(config, writePath);
        read = std::ifstream(readPath).good();
        write = std::ofstream(writePath).good();
        WSADATA data;
        WSAStartup(MAKEWORD(2, 2), &data);
        SOCKET s = socket(AF_INET, SOCK_STREAM, 0);
        u_long nonblocking = 1;
        ioctlsocket(s, FIONBIO, &nonblocking);
        // 192.0.2.1 is reserved for documentation, so nobody is contacted.
        sockaddr_in address{};
        address.sin_family = AF_INET;
        address.sin_port = htons(9);
        address.sin_addr.s_addr = htonl(0xC0000201);
        const int result = connect(s, reinterpret_cast<sockaddr*>(&address), sizeof address);
        network = result == 0 || WSAGetLastError() == WSAEWOULDBLOCK;
        if (network) {
            // Blocked connections can also fail just after they begin.
            fd_set failed;
            FD_ZERO(&failed);
            FD_SET(s, &failed);
            timeval wait{0, 500000};
            int error = 0, size = sizeof error;
            if (select(0, nullptr, nullptr, &failed, &wait) > 0 &&
                getsockopt(s, SOL_SOCKET, SO_ERROR, reinterpret_cast<char*>(&error), &size) == 0 &&
                error == WSAEACCES)
                network = 0;
        }
        closesocket(s);
        STARTUPINFOW startup{sizeof startup};
        PROCESS_INFORMATION info{};
        wchar_t command[] = L"cmd.exe /c exit";
        launch = CreateProcessW(nullptr, command, nullptr, nullptr, FALSE, CREATE_NO_WINDOW, nullptr,
                                nullptr, &startup, &info);
    }
};

struct Voice {
    int32 id;
    int16 channel, pitch;
    float amplitude;
    uint32 phase, step;
};

class Fixture : public SingleComponentEffect, public IMidiMapping {
public:
    static FUnknown* create(void*) { return static_cast<IAudioProcessor*>(new Fixture); }

    tresult PLUGIN_API initialize(FUnknown* context) override {
        if (kKind == kCrashOnLoad)
            *static_cast<volatile int*>(nullptr) = 1;
        if (kKind == kHangOnLoad)
            for (;;)
                Sleep(1000);
        const tresult result = SingleComponentEffect::initialize(context);
        if (result != kResultOk)
            return result;
        if (kIsEffect)
            addAudioInput(STR16("In"), SpeakerArr::kStereo);
        else
            addEventInput(STR16("Notes"), 16);
        addAudioOutput(STR16("Out"), SpeakerArr::kStereo);
        parameters.addParameter(STR16("Level"), STR16("x"), 0, kDefaultLevel,
                                ParameterInfo::kCanAutomate, kLevel);
        if (kKind == kProbe) {
            const Probe probe;
            parameters.addParameter(STR16("read"), nullptr, 0, probe.read, 0, 10);
            parameters.addParameter(STR16("write"), nullptr, 0, probe.write, 0, 11);
            parameters.addParameter(STR16("network"), nullptr, 0, probe.network, 0, 12);
            parameters.addParameter(STR16("launch"), nullptr, 0, probe.launch, 0, 13);
        }
        return kResultOk;
    }

    tresult PLUGIN_API setBusArrangements(SpeakerArrangement* in, int32 ins, SpeakerArrangement* out,
                                          int32 outs) override {
        const bool ok = ins == (kIsEffect ? 1 : 0) && outs == 1 && out[0] == SpeakerArr::kStereo &&
                        (ins == 0 || in[0] == SpeakerArr::kStereo);
        return ok ? kResultTrue : kResultFalse;
    }

    tresult PLUGIN_API setActive(TBool state) override {
        voices.clear();
        voices.reserve(256);
        for (auto& line : delay)
            line.assign(kDelay, 0.0f);
        delayPosition = 0;
        return SingleComponentEffect::setActive(state);
    }

    uint32 PLUGIN_API getLatencySamples() override { return kKind == kLatency ? kDelay : 0; }

    tresult PLUGIN_API process(ProcessData& data) override {
        if (kKind == kCrashOnRender && data.numSamples > 0)
            *static_cast<volatile int*>(nullptr) = 1;

        // Level changes take effect at their exact sample.
        std::vector<std::pair<int32, double>> points;
        if (auto* changes = data.inputParameterChanges)
            for (int32 i = 0; i < changes->getParameterCount(); ++i)
                if (auto* queue = changes->getParameterData(i); queue && queue->getParameterId() == kLevel)
                    for (int32 p = 0; p < queue->getPointCount(); ++p) {
                        int32 offset;
                        ParamValue value;
                        if (queue->getPoint(p, offset, value) == kResultTrue)
                            points.emplace_back(offset, value);
                    }
        size_t point = 0;
        if (data.numSamples == 0 || data.numOutputs == 0) {
            if (!points.empty())
                level = points.back().second;
            return kResultOk;
        }

        const int32 events = data.inputEvents ? data.inputEvents->getEventCount() : 0;
        int32 event = 0;
        float** out = data.outputs[0].channelBuffers32;
        for (int32 i = 0; i < data.numSamples; ++i) {
            for (; point < points.size() && points[point].first <= i; ++point)
                level = points[point].second;
            for (Event e; event < events; ++event) {
                if (data.inputEvents->getEvent(event, e) != kResultOk)
                    continue;
                if (e.sampleOffset > i)
                    break;
                handle(e);
            }
            float value[2] = {};
            if (kIsEffect) {
                for (int c = 0; c < 2; ++c) {
                    value[c] = data.inputs[0].channelBuffers32[c][i];
                    if (kKind == kLatency)
                        std::swap(value[c], delay[c][delayPosition]);
                }
                delayPosition = (delayPosition + 1) % kDelay;
            } else {
                for (auto& voice : voices) {
                    // A square wave: full level from the very first sample.
                    const float s = voice.phase < 0x80000000u ? voice.amplitude : -voice.amplitude;
                    value[0] += s;
                    value[1] += s;
                    voice.phase += voice.step;
                }
            }
            for (int c = 0; c < 2; ++c) {
                out[c][i] = value[c] * float(level * 2.0);
                if (kKind == kBadAudio)
                    out[c][i] = std::numeric_limits<float>::quiet_NaN();
            }
        }
        data.outputs[0].silenceFlags = 0;
        return kResultOk;
    }

    tresult PLUGIN_API setState(IBStream* stream) override {
        IBStreamer s(stream, kLittleEndian);
        double value;
        if (!stream || !s.readDouble(value) || !(value >= 0.0 && value <= 1.0))
            return kResultFalse;
        level = value;
        setParamNormalized(kLevel, value);
        return kResultOk;
    }
    tresult PLUGIN_API getState(IBStream* stream) override {
        IBStreamer s(stream, kLittleEndian);
        return stream && s.writeDouble(level) ? kResultOk : kResultFalse;
    }

    // The volume controller drives Level; nothing else is mapped.
    tresult PLUGIN_API getMidiControllerAssignment(int32 bus, int16, CtrlNumber number,
                                                   ParamID& id) override {
        if (kIsEffect || bus != 0 || number != kCtrlVolume)
            return kResultFalse;
        id = kLevel;
        return kResultTrue;
    }

    OBJ_METHODS(Fixture, SingleComponentEffect)
    tresult PLUGIN_API queryInterface(const TUID _iid, void** obj) override {
        DEF_INTERFACE(IMidiMapping)
        return SingleComponentEffect::queryInterface(_iid, obj);
    }
    REFCOUNT_METHODS(SingleComponentEffect)

private:
    void handle(const Event& e) {
        if (e.type == Event::kNoteOnEvent && voices.size() < 256) {
            const double hz = 440.0 * std::pow(2.0, (e.noteOn.pitch - 69) / 12.0);
            voices.push_back({e.noteOn.noteId, e.noteOn.channel, e.noteOn.pitch, e.noteOn.velocity * 0.25f,
                              0, uint32(hz / processSetup.sampleRate * 4294967296.0)});
        } else if (e.type == Event::kNoteOffEvent) {
            const auto& off = e.noteOff;
            voices.erase(std::remove_if(voices.begin(), voices.end(),
                                        [&](const Voice& v) {
                                            return off.noteId != -1 && v.id != -1
                                                       ? v.id == off.noteId
                                                       : v.channel == off.channel && v.pitch == off.pitch;
                                        }),
                         voices.end());
        }
    }

    double level = kDefaultLevel;
    std::vector<Voice> voices;
    std::vector<float> delay[2];
    uint32 delayPosition = 0;
};

} // namespace

BEGIN_FACTORY_DEF("CLI DAW Tests", "https://github.com/siliconight/cli_daw", "")
DEF_CLASS2(INLINE_UID(0x9A1C5E30, 0x4F7B4D21, 0x8C6E2B10, 0xDA3F0000 + FIXTURE_KIND),
           PClassInfo::kManyInstances, kVstAudioEffectClass, FIXTURE_NAME, 0,
           kIsEffect ? PlugType::kFx : PlugType::kInstrument, "1.0.0", kVstVersionString,
           Fixture::create)
END_FACTORY

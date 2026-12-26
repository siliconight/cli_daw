// The high-gain amplifier as a VST3 effect.
#include "heavy.h"
#include "plugin.h"

namespace {
using namespace amp;

class Plugin : public AmpPlugin<HeavyAmp, 14, 0x49524331> {
public:
    static FUnknown* create(void*) { return static_cast<IAudioProcessor*>(new Plugin); }

private:
    void addKnobs() override {
        range(STR16("Input"), -24, 24, 0, STR16("dB"));
        list(STR16("Channel"), {STR16("Rhythm"), STR16("Crunch"), STR16("Lead")}, 2);
        list(STR16("Bright"), {STR16("Off"), STR16("On")});
        range(STR16("Pre"), 0, 10, 4);
        range(STR16("Post"), 0, 10, 3);
        range(STR16("Bass"), 0, 10, 5);
        range(STR16("Mid"), 0, 10, 5);
        range(STR16("Treble"), 0, 10, 5);
        range(STR16("Presence"), 0, 10, 4);
        range(STR16("Resonance"), 0, 10, 4);
        range(STR16("Sag"), 0, 10, 3.3);
        range(STR16("Gate"), 0, 10, 0);
        list(STR16("Cabinet"), {STR16("Off"), STR16("Dark"), STR16("Balanced"), STR16("Bright")}, 2);
        range(STR16("Output"), -24, 24, 0, STR16("dB"));
    }
    void turnKnobs() override {
        auto& s = amp_.settings;
        s.input = 48 * at(0) - 24;
        s.channel = Channel(choice(1, 3));
        s.lively = at(2) >= 0.5;
        s.pre = at(3);
        s.post = at(4);
        s.bass = at(5);
        s.mid = at(6);
        s.treble = at(7);
        s.presence = at(8);
        s.resonance = at(9);
        s.sag = at(10);
        s.gate = at(11);
        s.cabinet = Microphone(choice(12, 4));
        s.output = 48 * at(13) - 24;
    }
};

} // namespace

BEGIN_FACTORY_DEF("CLI DAW", "https://github.com/siliconight/cli_daw", "")
DEF_CLASS2(INLINE_UID(0x7E52C19A, 0x3D064FB7, 0xA81B96E4, 0x49524331), PClassInfo::kManyInstances, kVstAudioEffectClass,
           "Iron Current", 0, Vst::PlugType::kFxDistortion, "0.6.0", kVstVersionString, Plugin::create)
END_FACTORY

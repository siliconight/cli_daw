// The small combo amplifier as a VST3 effect.
#include "amp.h"
#include "plugin.h"

namespace {
using namespace amp;

class Plugin : public AmpPlugin<Amp, 11, 0x57475231> {
public:
    static FUnknown* create(void*) { return static_cast<IAudioProcessor*>(new Plugin); }

private:
    void addKnobs() override {
        range(STR16("Input"), -24, 24, 0, STR16("dB"));
        list(STR16("Channel"), {STR16("Normal"), STR16("Bright")});
        range(STR16("Volume"), 0, 10, 4);
        range(STR16("Tone"), 0, 10, 5);
        range(STR16("Tremolo speed"), 0, 10, 4);
        range(STR16("Tremolo intensity"), 0, 10, 0);
        list(STR16("Cabinet"), {STR16("Off"), STR16("Warm"), STR16("Balanced"), STR16("Bright")}, 2);
        range(STR16("Output"), -24, 24, 0, STR16("dB"));
        range(STR16("Sag"), 0, 10, 5);
        range(STR16("Bias"), 0, 10, 5);
        list(STR16("Variation"), {STR16("1"), STR16("2"), STR16("3"), STR16("4"), STR16("5"), STR16("6"), STR16("7"), STR16("8")});
    }
    void turnKnobs() override {
        auto& s = amp_.settings;
        s.input = 48 * at(0) - 24;
        s.bright = at(1) >= 0.5;
        s.volume = at(2);
        s.tone = at(3);
        s.speed = at(4);
        s.intensity = at(5);
        s.cabinet = Cabinet(choice(6, 4));
        s.output = 48 * at(7) - 24;
        s.sag = at(8);
        s.bias = at(9);
        s.variation = choice(10, kVariations); // takes effect when the plugin is switched on
    }
};

} // namespace

BEGIN_FACTORY_DEF("CLI DAW", "https://github.com/siliconight/cli_daw", "")
DEF_CLASS2(INLINE_UID(0x4B1D7A63, 0x91E24C58, 0xB6073FD1, 0x57475231), PClassInfo::kManyInstances, kVstAudioEffectClass,
           "Woodgrain", 0, Vst::PlugType::kFxDistortion, "0.5.0", kVstVersionString, Plugin::create)
END_FACTORY

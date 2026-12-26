// Proves that the high-gain amplifier behaves like one. Whether it sounds good is for ears to say.
#include "heavy.h"
#include "listen.h"

using namespace amp;

namespace {
Audio play(const HeavySettings& s, const Audio& in, int block = 512, double rate = 48000) { return play_with<HeavyAmp>(s, in, block, rate); }
double most(const Audio& x) {
    double top = 0;
    for (float v : x)
        top = std::max(top, std::abs(double(v)));
    return top;
}
/// A low string that is struck and stopped by the palm.
Audio mute(double hz, double level) {
    Audio x(48000, 0.0f);
    for (size_t i = 0; i < 12000; ++i) {
        const double t = double(i) / 48000;
        for (int k = 1; k < 30; ++k)
            x[i] += float(level / k * std::exp(-t * (18 + 6 * k)) * std::sin(2 * kPi * hz * k * t));
    }
    return x;
}
} // namespace

int main() {
    HeavySettings plain;
    plain.cabinet = Microphone::off;
    { // Silence stays silent with everything turned up
        HeavySettings loud = plain;
        loud.pre = loud.post = loud.bass = loud.mid = loud.treble = loud.presence = loud.resonance = 1;
        check(most(play(loud, Audio(48000, 0.0f))) < 1e-9, "silence");
    }
    { // The guitar's own volume cleans it up, and more force gives more grit
        HeavySettings rhythm = plain;
        rhythm.channel = Channel::rhythm, rhythm.pre = 0.3;
        double before = 0;
        for (double level : {0.003, 0.01, 0.03, 0.1, 0.3}) {
            const double g = grit(play(rhythm, tone(220, level)), 220);
            check(g > before, "more force gives more grit", g);
            before = g;
        }
        const double soft = grit(play(rhythm, tone(220, 0.01)), 220);
        std::printf("rhythm grit: soft %.3f, hard %.3f\n", soft, before);
        check(soft < 0.06 && before > 0.2, "cleanup", soft);
    }
    { // Each channel has more gain than the one before, and the gain knob goes up all the way
        const auto grits = [&](Channel c, double pre) {
            HeavySettings s = plain;
            s.channel = c, s.pre = pre;
            return grit(play(s, tone(220, 0.02)), 220);
        };
        std::printf("grit at the same stroke: rhythm %.3f, crunch %.3f, lead %.3f\n", grits(Channel::rhythm, 0.4), grits(Channel::crunch, 0.4), grits(Channel::lead, 0.4));
        check(grits(Channel::rhythm, 0.4) < grits(Channel::crunch, 0.4) && grits(Channel::crunch, 0.4) < grits(Channel::lead, 0.4), "channels");
        const auto gain = [&](double pre) {
            HeavySettings s = plain;
            s.pre = pre;
            return at(play(s, tone(220, 1e-4)), 220);
        };
        for (double pre = 0; pre < 0.95; pre += 0.1)
            check(gain(pre + 0.1) > 1.15 * gain(pre), "the gain knob", pre);
    }
    { // A palm mute hits and stops: the lows are there, and they are gone soon after the hand is down
        HeavySettings s;
        s.pre = 0.35, s.mid = 0.6, s.resonance = 0.3, s.gate = 0.4;
        const Audio y = play(s, mute(73.4, 0.35));
        const double hit = rms(y, 0.005, 0.08), rest = rms(y, 0.30, 0.40);
        std::printf("palm mute: %.1f dB, and %.1f dB after 0.3 s\n", 20 * std::log10(hit), 20 * std::log10(rest / hit + 1e-12));
        check(rest < 0.02 * hit, "the mute stops", rest / hit);
        // The first stroke of a series must not take the next ones down with it.
        Audio many;
        for (int i = 0; i < 6; ++i) {
            const Audio one = mute(73.4, 0.35);
            many.insert(many.end(), one.begin(), one.begin() + 9600);
        }
        const Audio z = play(s, many);
        const double first = rms(z, 0.005, 0.12), last = rms(z, 1.005, 1.12);
        check(std::abs(20 * std::log10(last / first)) < 1.5, "every mute hits as hard as the first", last / first);
    }
    { // Two notes stay two notes: what they make together is weaker than they are
        Audio x = tone(110, 0.1);
        const Audio fifth = tone(165, 0.1);
        for (size_t i = 0; i < x.size(); ++i)
            x[i] += fifth[i];
        HeavySettings s;
        const Audio y = play(s, x);
        check(at(y, 110) > at(y, 275), "a fifth can be read", at(y, 275) / at(y, 110));
    }
    { // Every knob of the tone stack does its work, all corners are stable, and the knobs load each other
        const auto level = [&](double hz, double bass, double mid, double treble) {
            HeavySettings s = plain;
            s.channel = Channel::rhythm, s.pre = 0, s.bass = bass, s.mid = mid, s.treble = treble;
            return at(play(s, tone(hz, 1e-3)), hz);
        };
        check(level(90, 1, .5, .5) > 1.5 * level(90, 0, .5, .5), "bass", level(90, 1, .5, .5) / level(90, 0, .5, .5));
        check(level(500, .5, 1, .5) > 1.3 * level(500, .5, 0, .5), "mid", level(500, .5, 1, .5) / level(500, .5, 0, .5));
        check(level(4000, .5, .5, 1) > 1.8 * level(4000, .5, .5, 0), "treble", level(4000, .5, .5, 1) / level(4000, .5, .5, 0));
        check(std::abs(level(90, 1, 1, .5) / level(90, 1, 0, .5) / (level(90, 0, 1, .5) / level(90, 0, 0, .5)) - 1) > 0.05, "they load each other");
        for (int corner = 0; corner < 64; ++corner) {
            HeavySettings s = plain;
            const auto bit = [&](int n) { return double(corner >> n & 1); };
            s.bass = bit(0), s.mid = bit(1), s.treble = bit(2), s.presence = bit(3), s.resonance = bit(4), s.post = bit(5), s.pre = 1, s.sag = 1;
            Audio x = tone(82, 0.7, 0.2);
            x.resize(72000, 0.0f);
            const Audio y = play(s, x);
            check(most(y) < 2 && rms(y, 1.4, 1.5) < 1e-5, "a corner of the knobs", corner);
        }
    }
    { // Presence and resonance work through the power section
        const auto level = [&](double hz, double presence, double resonance) {
            HeavySettings s = plain;
            s.channel = Channel::rhythm, s.pre = 0, s.presence = presence, s.resonance = resonance;
            return at(play(s, tone(hz, 1e-3)), hz);
        };
        std::printf("presence %.1f dB at 5 kHz, resonance %.1f dB at 100 Hz\n", 20 * std::log10(level(5000, 1, 0) / level(5000, 0, 0)), 20 * std::log10(level(100, 0, 1) / level(100, 0, 0)));
        check(level(5000, 1, 0) > 1.25 * level(5000, 0, 0) && level(400, 1, 0) < 1.1 * level(400, 0, 0), "presence");
        check(level(100, 0, 1) > 1.12 * level(100, 0, 0) && level(3000, 0, 1) < 1.05 * level(3000, 0, 0), "resonance");
    }
    { // No tones that were never played
        for (double hz : {1010.0, 3010.0}) {
            const Audio y = play(plain, tone(hz, 0.1, 1.5));
            const double main = at(y, hz);
            double worst = 0;
            for (double f = 45; f < 20000; f += 7)
                if (const double off = std::fmod(f, hz); std::min(off, hz - off) > 60)
                    worst = std::max(worst, at(y, f) / main);
            std::printf("folded back at %.0f Hz: %.1f dB\n", hz, 20 * std::log10(worst));
            check(worst < 0.0018, "a strange tone", worst);
        }
    }
    { // The gate shuts out hum, lets soft notes in, and does not flutter on a note that fades
        HeavySettings s = plain;
        s.gate = 0.5; // -60 dBFS
        check(rms(play(s, tone(100, 0.0004)), 0.5, 1) < 0.02 * rms(play(plain, tone(100, 0.0004)), 0.5, 1), "hum stays out");
        check(rms(play(s, tone(100, 0.003)), 0.5, 1) > 0.95 * rms(play(plain, tone(100, 0.003)), 0.5, 1), "soft notes come in");
        Audio x = tone(196, 0.05, 3);
        for (size_t i = 0; i < x.size(); ++i)
            x[i] *= float(std::exp(-double(i) / 48000 * 3));
        const Audio y = play(s, x);
        int openings = 0;
        double before = 1;
        for (double t = 0.1; t < 2.9; t += 0.02) {
            const double now = rms(y, t, t + 0.02);
            openings += now > 3 * before && now > 1e-4;
            before = now;
        }
        check(openings == 0, "it does not flutter", openings);
    }
    { // The block size changes nothing. Odd input and wild knobs do no lasting harm
        HeavySettings s;
        s.gate = 0.4;
        const Audio x = tone(82, 0.3, 0.3);
        check(play(s, x, 512) == play(s, x, 37), "block size");
        Audio odd(48000, 0.0f);
        odd[10] = std::numeric_limits<float>::quiet_NaN(), odd[11] = std::numeric_limits<float>::infinity(), odd[12] = 1e30f;
        const Audio y = play(s, odd);
        check(std::all_of(y.begin(), y.end(), [](float v) { return std::isfinite(v) && std::abs(v) < 4; }) && rms(y, 0.9, 1) < 1e-3, "odd input");
        HeavyAmp a;
        a.prepare(48000);
        const Audio in = tone(110, 0.3, 0.01);
        Audio out(in.size());
        double top = 0;
        for (int i = 0; i < 200; ++i) {
            const auto turn = [i](int n) { return double((i * 7919 + n * 104729) % 101) / 100; };
            a.settings = {0, Channel(i % 3), i % 2 == 0, turn(1), turn(2), turn(3), turn(4), turn(5), turn(6), turn(7), turn(8), turn(9) * 0.5, Microphone(i / 3 % 4), 0};
            a.process(in.data(), out.data(), int(in.size()));
            top = std::max(top, most(out));
        }
        check(top < 4, "wild knobs", top);
    }
    for (double rate : {44100.0, 96000.0, 192000.0}) { // the same amplifier at other rates
        const double here = grit(play(plain, tone(220, 0.1)), 220);
        const Audio y = play(plain, tone(220, 0.1, 1, rate), 512, rate);
        double sum = 0;
        for (int k = 2; k < 12; ++k)
            sum += std::pow(at(y, k * 220, rate), 2);
        check(std::abs(std::sqrt(sum) / at(y, 220, rate) / here - 1) < 0.05, "sample rate", std::sqrt(sum) / at(y, 220, rate) / here);
    }
    { // Light enough
        const Audio x = tone(110, 0.3, 10);
        const auto from = std::chrono::steady_clock::now();
        play(HeavySettings{}, x);
        const double took = std::chrono::duration<double>(std::chrono::steady_clock::now() - from).count();
        std::printf("10 seconds took %.2f s\n", took);
        check(took < 5, "speed", took);
    }
    std::printf(failures ? "%d heavy amp checks failed\n" : "All heavy amp checks passed\n", failures);
    return failures ? 1 : 0;
}

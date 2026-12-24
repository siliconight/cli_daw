#include "synth.h"
#include <algorithm>
#include <cmath>
#include <complex>

namespace vcse {
namespace {

constexpr double kPi = 3.14159265358979323846;
constexpr int kTick = 16;          // steps between updates of slow things, counted from the start of each note
constexpr double kAudible = 22000; // every harmonic up to here is always present
constexpr double kEnd = 1e-5;

double gain(double db) { return std::pow(10.0, db / 20.0); }

/// How far a value that approaches its aim moves in one step, if it covers 99.9% of the way in `seconds`.
double pace(double seconds, double rate) { return 1.0 - std::exp(-6.9 / std::max(1.0, seconds * rate)); }

/// A smooth gain stage. Small signals pass at the drive's gain, large ones approach a ceiling of 1.
/// Bias moves the working point, so the two halves of the wave bend differently.
double bend(double x, double bias) {
    const double u = x + bias;
    return u / std::sqrt(1.0 + u * u) - bias / std::sqrt(1.0 + bias * bias);
}
double slopeAt(double bias) { return std::pow(1.0 + bias * bias, -1.5); }

void inverse(std::vector<std::complex<double>>& a) {
    const size_t n = a.size();
    for (size_t i = 1, j = 0; i < n; ++i) {
        size_t bit = n >> 1;
        for (; j & bit; bit >>= 1)
            j ^= bit;
        j ^= bit;
        if (i < j)
            std::swap(a[i], a[j]);
    }
    for (size_t size = 2; size <= n; size <<= 1)
        for (size_t half = size / 2, k = 0; k < half; ++k) {
            const auto turn = std::polar(1.0, 2 * kPi * double(k) / double(size));
            for (size_t i = k; i < n; i += size) {
                const std::complex<double> odd(a[i + half].real() * turn.real() - a[i + half].imag() * turn.imag(),
                                               a[i + half].real() * turn.imag() + a[i + half].imag() * turn.real());
                a[i + half] = a[i] - odd;
                a[i] += odd;
            }
        }
}

/// Harmonics fall by `slope`, soften past `corner`, and vanish where a string is plucked.
void fill(Wave& wave, double slope, double even, double pluck, double corner) {
    std::vector<std::complex<double>> spectrum(kTableSize);
    double loud = 0;
    for (int octave = 0; octave < kOctaves; ++octave) {
        const int top = 1024 >> octave;
        std::fill(spectrum.begin(), spectrum.end(), std::complex<double>{});
        double energy = 0;
        for (int k = 1; k <= top; ++k) {
            double a = std::pow(double(k), -slope) / (1.0 + std::pow(k / corner, 2.0));
            if (k % 2 == 0)
                a *= even;
            if (pluck > 0)
                a *= std::sin(kPi * k * pluck) / std::sin(kPi * std::min(0.5, pluck));
            energy += a * a / 2;
            spectrum[size_t(k)] = {0, -a / 2};
            spectrum[size_t(kTableSize - k)] = {0, a / 2};
        }
        if (octave == 0)
            loud = std::sqrt(energy); // one gain for all octaves, so nothing jumps between them
        inverse(spectrum);
        auto& table = wave.octave[size_t(octave)];
        table.resize(kTableSize + 3);
        for (int i = 0; i < kTableSize + 3; ++i)
            table[size_t(i)] = float(spectrum[size_t((i + kTableSize - 1) % kTableSize)].real() * 0.5 / loud);
    }
}

double read(const Wave& wave, int octave, double phase) {
    const auto* t = wave.octave[size_t(octave)].data();
    const double at = phase * kTableSize;
    const int i = std::min(int(at), kTableSize - 1);
    const double f = at - i, a = t[i], b = t[i + 1], c = t[i + 2], d = t[i + 3];
    return b + 0.5 * f * (c - a + f * (2 * a - 5 * b + 4 * c - d + f * (3 * (b - c) + d - a)));
}

int octaveFor(double hz) {
    int octave = 0;
    while (octave < kOctaves - 1 && (1024 >> (octave + 1)) * hz >= kAudible)
        ++octave;
    return octave;
}

} // namespace

Sound::Sound(const Patch& wanted) : patch(bounded(wanted)) {
    const auto& p = patch;
    if (p.aLevel > 0)
        fill(aSoft, p.aSlope, p.aEven, p.aPluck, p.aSoft);
    if (p.aLevel > 0)
        fill(aHard, p.aSlope, p.aEven, p.aPluck, p.aHard);
    if (p.bLevel > 0)
        fill(bSoft, p.bSlope, p.bEven, p.bPluck, p.bSoft);
    if (p.bLevel > 0)
        fill(bHard, p.bSlope, p.bEven, p.bPluck, p.bHard);
}

void Filter::set(double hz, double damping, double rate) {
    g = std::tan(kPi * std::clamp(hz / rate, 1e-6, 0.45));
    k = damping;
    a1 = 1 / (1 + g * (g + k));
    a2 = g * a1;
    a3 = g * a2;
}

double Filter::low(double x) {
    const double v3 = x - s2, v1 = a1 * s1 + a2 * v3, v2 = s2 + a2 * s1 + a3 * v3;
    s1 = 2 * v1 - s1;
    s2 = 2 * v2 - s2;
    band = v1;
    return v2;
}

namespace {
Grit Patch::* const kLayers[kGrit] = {&Patch::contact, &Patch::residue};
// White noise through six slow followers, each two octaves above the last and half as strong, falls by 3 dB per octave.
double pinkCorner(int i) { return 20.0 * std::pow(4.0, i); }
double pinkSize(double hz) {
    std::complex<double> sum = 0;
    for (int i = 0; i < 6; ++i)
        sum += std::pow(0.5, i) / std::complex<double>(1, hz / pinkCorner(i));
    return std::abs(sum);
}
} // namespace

void Synth::prepare(double sampleRate) {
    sampleRate_ = sampleRate;
    factor_ = sampleRate <= 50000 ? 4 : sampleRate <= 100000 ? 2 : 1;
    rate_ = sampleRate * factor_;
    lowPace_ = 1 - std::exp(-2 * kPi * 250 / rate_);
    for (int i = 0; i < 6; ++i)
        pinkPace_[size_t(i)] = 1 - std::exp(-2 * kPi * pinkCorner(i) / rate_);
    // The low-pass that brings the fast inner rate back down: flat to 20 kHz at 48 kHz, then a steep fall.
    const int half = factor_ == 1 ? 0 : 24 * factor_;
    taps_.assign(size_t(2 * half + 1), 1.0);
    double sum = 0;
    for (int i = -half; i <= half && half; ++i) {
        const double x = double(i) / factor_, r = double(i) / (half + 1);
        const double sinc = i ? std::sin(kPi * x) / (kPi * x) : 1;
        double bessel = 1, top = 1, term = 1, y = 9.5 * std::sqrt(1 - r * r) / 2;
        for (int n = 1; n < 30; ++n)
            bessel += (term *= (y / n) * (y / n));
        term = 1;
        for (int n = 1; n < 30; ++n)
            top += (term *= (4.75 / n) * (4.75 / n));
        sum += taps_[size_t(i + half)] = sinc * bessel / top;
    }
    if (half)
        for (auto& t : taps_)
            t /= sum;
    pastL_.assign(taps_.size() * 2, 0.0);
    pastR_.assign(taps_.size() * 2, 0.0);
    at_ = 0;
    silence();
}

void Synth::play(const Sound* sound) {
    silence();
    sound_ = sound;
    if (sound) {
        splitPace_ = 1 - std::exp(-2 * kPi * sound->patch.split / rate_);
        loadRise_ = 1 - std::exp(-1 / (sound->patch.giveRise * rate_));
        loadFall_ = 1 - std::exp(-1 / (sound->patch.giveFall * rate_));
    }
}

void Synth::silence() {
    for (auto& v : voices_)
        v = {};
    stacked_ = 0;
    pedal_ = false;
    count_ = 0;
    load_ = demand_ = 0;
    std::fill(pastL_.begin(), pastL_.end(), 0.0);
    std::fill(pastR_.begin(), pastR_.end(), 0.0);
    resting_ = 1 << 20;
    smoothLevel_ = gain(controls.level);
}

/// The second gain stage. Its ceiling comes down with the load of the moment before.
double Synth::headroom(const Voice& v, double x) {
    const auto& p = sound_->patch;
    const double h = 1 - p.give * load_, bent = bend(x * v.driveB / h, p.biasB);
    demand_ += 1.5 * std::abs(bent) * v.amp; // how much of the ceiling this note is using
    return h * bent * v.unbendB;
}

double Synth::noise(Voice& v) {
    v.random ^= v.random << 13;
    v.random ^= v.random >> 17;
    v.random ^= v.random << 5;
    return double(v.random) / 2147483648.0 - 1.0;
}

void Synth::start(Voice& v, const Held& note, bool legato) {
    const auto& p = sound_->patch;
    const bool sounding = v.on;
    if (!sounding)
        v = {};
    v.note = note;
    v.on = v.down = true;
    v.held = v.killed = false;
    v.kill = 1;
    v.aim = note.pitch;
    v.force = std::clamp(note.velocity, 0.0, 1.0);
    if (!sounding || p.glide <= 0.0005)
        v.pitch = v.aim;
    if (!sounding) {
        v.effort = v.force;
        v.random = 2463534242u ^ (uint32_t(note.pitch) * 2654435761u) ^ uint32_t(count_ * 40503u);
        if (!v.random)
            v.random = 1;
        for (int i = 0; i < 4; ++i)
            noise(v);
        v.motionPhase = noise(v) * 0.5 + 0.5;
        v.wander = noise(v), v.wanderAim = noise(v); // every note starts a little differently
        const double place = p.mono > 0.5 ? 0 : p.spread * std::clamp((note.pitch - 60) / 24.0 + 0.4 * noise(v), -1.0, 1.0);
        v.left = std::cos((place + 1) * kPi / 4);
        v.right = std::sin((place + 1) * kPi / 4);
        if (p.vary > 0) {
            v.ownGain = gain(0.8 * p.vary * noise(v));
            v.ownCut = 0.2 * p.vary * noise(v);
            v.ownDrive = 1.5 * p.vary * noise(v);
        }
    }
    v.born = ++count_;
    if (legato)
        return;
    v.age = 0;
    v.rising = v.toneRising = v.layerRising = true;
    if (!sounding && p.bAttack <= 0)
        v.layer = 1;
    // A harder strike is a shorter one, so it holds more highs.
    const double tone = p.strikeTone * std::pow(2.0, 2.0 * (v.force - 0.7));
    v.push = p.strike > 0 || p.modes > 0 ? 1e-9 : 0;
    v.pushStep = tone / rate_;
    v.noiseEnv = p.strikeNoise;
    for (int i = 0; i < kGrit; ++i) {
        auto& g = v.grit[i];
        g.on = g.rising = (p.*kLayers[i]).level > 0;
        if (g.on) // no two strikes meet the surface in the same way
            g.vary = std::pow(2.0, 0.12 * noise(v));
    }
    v.strike.set(tone, 1.0, rate_);
    v.breath.set(p.breathTone, 0.9, rate_);
}

void Synth::noteOn(int32_t id, int channel, int pitch, double velocity) {
    if (!sound_ || pitch < 0 || pitch > 127)
        return;
    const Held note{id, channel, pitch, velocity};
    if (sound_->patch.mono > 0.5) {
        const bool legato = voices_[0].on && voices_[0].down && stacked_ > 0;
        if (stacked_ == int(stack_.size())) {
            std::move(stack_.begin() + 1, stack_.end(), stack_.begin());
            --stacked_;
        }
        stack_[size_t(stacked_++)] = note;
        start(voices_[0], note, legato);
        return;
    }
    if (sound_->patch.restrike > 0.5)
        for (auto& v : voices_)
            if (v.on && !v.killed && v.note.pitch == pitch && v.note.channel == channel) {
                start(v, note, false);
                return;
            }
    Voice* free = nullptr;
    int sounding = 0;
    for (auto& v : voices_) {
        if (!v.on && !free)
            free = &v;
        sounding += v.on && !v.killed;
    }
    if (sounding >= kMaxVoices || !free) {
        // Take the quietest note that was let go, or else the oldest. It fades within a few ms.
        Voice* victim = nullptr;
        for (auto& v : voices_)
            if (v.on && !v.killed &&
                (!victim || (v.down != victim->down ? !v.down : v.down ? v.born < victim->born : v.amp < victim->amp)))
                victim = &v;
        if (victim)
            victim->killed = true;
        if (!free) {
            free = &voices_[0];
            for (auto& v : voices_)
                if (v.killed && v.kill < free->kill)
                    free = &v;
            *free = {};
        }
    }
    start(*free, note, false);
}

void Synth::letGo(Voice& v) {
    v.down = false;
    v.held = pedal_;
}

void Synth::noteOff(int32_t id, int channel, int pitch) {
    auto same = [&](const Held& n) {
        return id != -1 && n.id != -1 ? n.id == id : n.channel == channel && n.pitch == pitch;
    };
    if (sound_ && sound_->patch.mono > 0.5) {
        for (int i = stacked_ - 1; i >= 0; --i)
            if (same(stack_[size_t(i)])) {
                std::move(stack_.begin() + i + 1, stack_.begin() + stacked_, stack_.begin() + i);
                --stacked_;
                break;
            }
        if (voices_[0].on && voices_[0].down && same(voices_[0].note)) {
            if (stacked_) // back to the key that is still held
                start(voices_[0], stack_[size_t(stacked_ - 1)], true);
            else
                letGo(voices_[0]);
        }
        return;
    }
    Voice* oldest = nullptr;
    for (auto& v : voices_)
        if (v.on && v.down && !v.killed && same(v.note) && (!oldest || v.born < oldest->born))
            oldest = &v;
    if (oldest)
        letGo(*oldest);
}

void Synth::pedal(bool down) {
    pedal_ = down;
    if (!down)
        for (auto& v : voices_)
            v.held = false;
}

void Synth::release() {
    stacked_ = 0;
    pedal(false);
    for (auto& v : voices_)
        v.down = v.held = false;
}

/// Everything that may move slowly.
void Synth::tick(Voice& v) {
    const auto& p = sound_->patch;
    const auto& c = controls;
    const double seconds = v.age / rate_, dt = kTick / rate_;
    const double wanted = std::clamp(v.force * (0.35 + 0.65 * c.expression) + 0.5 * c.pressure, 0.0, 1.0);
    v.effort += (wanted - v.effort) * (v.age ? pace(0.05, 1 / dt) : 1);
    if (p.glide > 0.0005)
        v.pitch += (v.aim - v.pitch) * pace(p.glide, 1 / dt);
    else
        v.pitch = v.aim;

    // Vibrato grows in after a moment; the wheel adds more.
    const double grown = std::clamp((seconds - p.vibratoDelay) / 0.4, 0.0, 1.0);
    const double depth = p.vibratoCents * grown * c.motion + 35 * c.wheel;
    const double pitch = v.pitch + c.bend + depth / 100 * std::sin(2 * kPi * p.vibratoHz * seconds) +
                         p.pitchFrom * std::exp(-6.9078 * seconds / p.pitchTime);
    const double hz = std::min(440 * std::pow(2.0, (pitch - 69) / 12), rate_ * 0.2);
    const double hzB = std::min(hz * p.bRatio * std::pow(2.0, p.bCents / 1200), rate_ * 0.2);
    v.stepA = hz / rate_;
    v.stepB = hzB / rate_;
    v.octaveA = octaveFor(hz * (1 + p.fm * p.fmRatio)); // shaking adds harmonics above those of the wave
    v.octaveB = octaveFor(hzB);

    v.motionPhase += p.motionHz * dt;
    if (v.motionPhase >= 1) {
        v.motionPhase -= 1;
        v.wander = v.wanderAim;
        v.wanderAim = noise(v);
    }
    const double eased = 0.5 - 0.5 * std::cos(kPi * v.motionPhase);
    const double wandered = v.wander + (v.wanderAim - v.wander) * eased;
    const double moved = wandered * p.motionOctaves * c.motion + v.ownCut + p.giveTone * load_;

    if (p.fm > 0) {
        const double left = p.fmSustain + (1 - p.fmSustain) * std::exp(-6.9078 * seconds / p.fmDecay);
        const double alive = 1 + p.fmMotion * c.motion * (v.wander + (v.wanderAim - v.wander) * eased);
        v.stepF = std::min(hz * p.fmRatio, rate_ * 0.2) / rate_;
        v.shakeAim = p.fm * left * std::max(0.0, alive) * (0.3 + 0.7 * v.effort) / (2 * kPi);
        v.shakePace = pace(0.002, rate_);
        if (!v.age)
            v.shake = v.amp > 0 ? v.shake : v.shakeAim;
    }
    v.layerUp = pace(std::max(0.001, p.bAttack) * 4.3, rate_);
    v.layerFall = pace(p.bDecay, rate_);
    v.mixEffort = v.effort;
    const double octaves = p.cutTrack * (pitch - 60) / 12 + p.cutEffort * (v.effort - 0.7) + p.cutEnv * v.tone + moved + c.tone;
    const double cut = std::clamp(p.cutoff * std::pow(2.0, octaves), 30.0, 20000.0);
    const double damping = 2 * (1 - p.resonance) * (p.steep > 0.5 ? 0.92 : 0.7071);
    v.first.set(cut, std::max(0.05, damping), rate_);
    v.second.set(cut, 1.3, rate_);
    v.press += (v.effort * v.amp - v.press) * pace(p.moveTime * 3, 1 / dt);
    auto travel = [&](int i) {
        const double octaves = p.peakMove[i] * (v.press + 0.3 * wandered * p.motionOctaves * c.motion) + p.peakTrack * (pitch - 60) / 12;
        return octaves != 0 ? std::pow(2.0, octaves) : 1.0;
    };
    for (int i = 0; i < kPeaks; ++i)
        v.peak[i].set(std::clamp(p.peakHz[i] * travel(i), 40.0, 16000.0), 1 / p.peakQ[i], rate_);

    v.up = pace(p.attack * c.attack * 4.3, rate_);
    v.fall = pace(p.decay, rate_);
    v.end = pace(p.release * c.release, rate_);
    v.toneUp = pace(p.toneAttack * 4.3, rate_);
    v.toneFall = pace(p.toneDecay, rate_);
    v.noiseFall = pace(p.strikeDecay, rate_);
    for (int i = 0; i < kGrit; ++i) {
        const auto& q = p.*kLayers[i];
        auto& g = v.grit[i];
        if (!g.on)
            continue;
        g.up = pace(q.attack * 4.3, rate_);
        g.fall = pace(q.decay * g.vary, rate_);
        g.clockStep = q.grainHz / rate_;
        const int bands = q.spread > 0 ? 3 : 1;
        const double open = std::pow(2.0, q.wide / 2) - std::pow(2.0, -q.wide / 2);
        const double fallen = g.rising ? 0 : q.dark * (1 - std::sqrt(g.env));
        for (int b = 0; b < bands; ++b) {
            const double at = std::clamp(q.tone * g.vary * std::pow(2.0, 1.2 * (v.effort - 0.7) - fallen + (bands > 1 ? (b - 1) * q.spread : 0)), 40.0, 18000.0);
            g.band[b].set(at, open, rate_);
            // As loud in a narrow band as in a wide one, and in pink as in white
            const double width = kPi / 2 * open * at / (rate_ / 2) / 3;
            g.gain[b] = q.level * open / std::sqrt(width) / (1 - q.pink + q.pink * pinkSize(at)) * (bands > 1 ? (b == 1 ? 0.7 : 0.5) : 1);
        }
    }
    v.cut = 1 - std::exp(-2 * kPi * p.lowCut / rate_);
    for (int i = 0; i < kPeaks; ++i)
        v.peakGain[i] = (gain(p.peakDb[i]) - 1) / p.peakQ[i];
    v.driveA = gain(p.driveA + p.driveEffort * (v.effort - 0.7) + c.drive + v.ownDrive);
    v.driveB = gain(p.driveB);
    v.unbendA = 1 / (slopeAt(p.biasA) * std::sqrt(v.driveA));
    v.unbendB = 1 / (slopeAt(p.biasB) * std::sqrt(v.driveB));
    v.backB = p.bForce > 0 ? gain(p.bForce * (v.effort - 1)) : 1;
    v.volume = gain(p.level - p.softness * (1 - v.effort)) * v.ownGain;
    v.anchor = p.anchor * gain(c.weight);
    v.shelf = gain(c.weight / 2) - 1;
    if (p.modes > 0) {
        const double fall = std::pow(hz / 440, p.modeTrack);
        for (int i = 0; i < kModes; ++i) {
            const double f = hz * p.modeRatio[i];
            const bool heard = p.modeLevel[i] > 0 && f < 19000;
            const double radius = heard ? std::exp(-6.9078 * fall / (p.modeDecay[i] * rate_)) : 0;
            v.modeCos[i] = radius * std::cos(2 * kPi * f / rate_);
            v.modeSin[i] = radius * std::sin(2 * kPi * f / rate_);
        }
    }
}

/// What touches the body and what is left over, each in its own band and with its own end. A note that is let go does not stop them.
double Synth::grit(Voice& v) {
    double sum = 0;
    for (int i = 0; i < kGrit; ++i) {
        auto& g = v.grit[i];
        if (!g.on)
            continue;
        const auto& q = sound_->patch.*kLayers[i];
        if (g.rising) {
            g.env += (1.25 - g.env) * g.up;
            if (g.env >= 1)
                g.env = 1, g.rising = false;
        } else {
            g.env -= g.env * g.fall;
            g.on = g.env > kEnd;
        }
        double x = noise(v);
        if (q.pink > 0) {
            double pink = 0;
            for (int k = 0; k < 6; ++k) {
                g.pink[k] += (x - g.pink[k]) * pinkPace_[size_t(k)];
                pink += g.pink[k] * std::ldexp(1.0, -k);
            }
            x += (pink - x) * q.pink;
        }
        const int bands = q.spread > 0 ? 3 : 1;
        g.clock += g.clockStep;
        const bool turn = q.grain > 0 && g.clock >= 1;
        if (turn)
            g.clock -= 1;
        for (int b = 0; b < bands; ++b) {
            if (turn) {
                const double r = 0.5 + 0.5 * noise(v);
                g.aim[b] = 1 - q.grain + q.grain * 2.2 * r * r; // mostly a little, sometimes a lot
            }
            g.loose[b] += (g.aim[b] - g.loose[b]) * std::min(1.0, 4 * g.clockStep);
            g.band[b].low(x);
            sum += g.band[b].band * g.gain[b] * g.loose[b] * g.env;
        }
    }
    return sum;
}

double Synth::step(Voice& v) {
    const auto& s = *sound_;
    const auto& p = s.patch;
    if (v.age % kTick == 0)
        tick(v);
    ++v.age;

    // Shapes. The attack aims past the top, which gives it the curve of a charging capacitor.
    if (v.rising) {
        v.amp += (1.25 - v.amp) * v.up;
        if (v.amp >= 1) {
            v.amp = 1;
            v.rising = false;
        }
    }
    if (!v.down && !v.held)
        v.rising = false, v.amp -= v.amp * v.end;
    else if (!v.rising)
        v.amp += (p.sustain - v.amp) * v.fall;
    if (v.toneRising) {
        v.tone += (1.25 - v.tone) * v.toneUp;
        v.toneRising = v.tone < 1;
    } else {
        v.tone += (p.toneSustain - v.tone) * v.toneFall;
    }
    if (v.layerRising) {
        v.layer = std::min(1.0, v.layer + (1.25 - v.layer) * v.layerUp);
        v.layerRising = v.layer < 1;
    } else {
        v.layer += (p.bSustain - v.layer) * v.layerFall;
    }
    if (v.killed)
        v.kill -= 1 / (0.004 * rate_);
    const bool gritty = v.grit[0].on || v.grit[1].on;
    if (v.kill <= 0 || (!v.rising && v.amp < kEnd && !gritty)) {
        v = {};
        return 0;
    }

    // Sources
    double x = 0;
    const double e = v.mixEffort;
    double at = v.phaseA;
    if (p.fm > 0) {
        v.shake += (v.shakeAim - v.shake) * v.shakePace;
        at += v.shake * std::sin(2 * kPi * v.phaseF);
        at -= std::floor(at);
        v.phaseF += v.stepF;
        v.phaseF -= std::floor(v.phaseF);
    }
    if (p.aLevel > 0)
        x += p.aLevel * (read(s.aSoft, v.octaveA, at) * (1 - e) + read(s.aHard, v.octaveA, at) * e);
    if (p.bLevel > 0)
        x += p.bLevel * v.backB * v.layer * (read(s.bSoft, v.octaveB, v.phaseB) * (1 - e) + read(s.bHard, v.octaveB, v.phaseB) * e);
    const double sine = v.anchor > 0 ? std::sin(2 * kPi * v.phaseA) * v.anchor : 0;
    v.phaseA += v.stepA;
    v.phaseA -= std::floor(v.phaseA);
    v.phaseB += v.stepB;
    v.phaseB -= std::floor(v.phaseB);
    if (p.breath > 0) {
        v.breath.low(noise(v));
        x += p.breath * 3 * v.breath.band;
    }

    // The strike: one smooth push, and noise that dies away
    double hit = 0;
    if (v.push > 0) {
        hit = (1 - std::cos(2 * kPi * v.push)) * v.pushStep;
        v.push += v.pushStep;
        if (v.push >= 1)
            v.push = 0;
    }
    if (p.strike > 0 || p.modes > 0) {
        double rough = 0;
        if (v.noiseEnv > 1e-6) {
            v.strike.low(noise(v) * v.noiseEnv);
            rough = v.strike.band;
            v.noiseEnv -= v.noiseEnv * v.noiseFall;
        }
        x += p.strike * (hit / v.pushStep * 0.25 * (1 - p.strikeNoise) + rough * 4);
        if (p.modes > 0) {
            const double into = hit + rough * v.pushStep * 6;
            double ring = 0;
            for (int i = 0; i < kModes; ++i) {
                const double re = v.modeRe[i], im = v.modeIm[i];
                v.modeRe[i] = re * v.modeCos[i] - im * v.modeSin[i] + into * p.modeLevel[i];
                v.modeIm[i] = re * v.modeSin[i] + im * v.modeCos[i];
                ring += v.modeIm[i];
            }
            x += p.modes * ring;
        }
    }

    // Conditioning, gain, tone, gain. Small signals keep their level; only the shape changes with drive.
    v.cutState += (x - v.cutState) * v.cut;
    x -= v.cutState;
    x = bend(x * v.driveA, p.biasA) * v.unbendA;
    double y = v.first.low(x);
    if (p.steep > 0.5)
        y = v.second.low(y);
    auto second = [&](double in) {
        return p.give > 0 ? headroom(v, in) : bend(in * v.driveB, p.biasB) * v.unbendB;
    };
    if (p.split > 0) { // the two halves add up to exactly what came in, until the upper one is driven
        v.below += (y - v.below) * splitPace_;
        y = v.below + second(y - v.below);
    } else if (p.bodyFirst <= 0.5) {
        y = second(y);
    }
    double body = p.dry * y;
    if (p.cross != 0) {
        // Each peak passes at most what it gets, so a loop of two of them, each fed less than the whole, always dies away.
        const double first = y + p.cross * v.crossed[1], other = y + p.cross * v.crossed[0];
        v.peak[0].low(first);
        v.peak[1].low(other);
        v.crossed[0] = v.peak[0].band / p.peakQ[0];
        v.crossed[1] = v.peak[1].band / p.peakQ[1];
        body += v.peakGain[0] * v.peak[0].band + v.peakGain[1] * v.peak[1].band;
    }
    for (int i = p.cross != 0 ? 2 : 0; i < kPeaks; ++i)
        if (p.peakDb[i] != 0) {
            v.peak[i].low(y);
            body += v.peakGain[i] * v.peak[i].band;
        }
    if (p.bodyFirst > 0.5 && p.split <= 0)
        body = second(body);
    v.lows += (body - v.lows) * lowPace_;
    body += v.shelf * v.lows;
    // Uneven bending leaves a constant offset, which this removes.
    v.dcY += body - v.dcX - v.dcY * (2 * kPi * 8 / rate_);
    v.dcX = body;
    const double beside = gritty ? grit(v) : 0;
    return ((v.dcY + sine) * v.amp + beside) * v.volume * std::max(0.0, v.kill);
}

void Synth::render(float* left, float* right, int frames) {
    const size_t size = taps_.size();
    for (int n = 0; n < frames; ++n) {
        for (int k = 0; k < factor_; ++k) {
            double l = 0, r = 0;
            for (auto& v : voices_)
                if (v.on) {
                    const double sideL = v.left, sideR = v.right, y = step(v);
                    l += y * sideL;
                    r += y * sideR;
                    resting_ = 0;
                }
            const double asked = std::min(1.0, demand_);
            load_ += (asked - load_) * (asked > load_ ? loadRise_ : loadFall_);
            demand_ = 0;
            at_ = at_ ? at_ - 1 : size - 1;
            pastL_[at_] = pastL_[at_ + size] = l;
            pastR_[at_] = pastR_[at_ + size] = r;
        }
        double l = 0, r = 0;
        if (resting_ < int(size)) {
            ++resting_;
            for (size_t i = 0; i < size; ++i) {
                l += taps_[i] * pastL_[at_ + i];
                r += taps_[i] * pastR_[at_ + i];
            }
        }
        smoothLevel_ += (gain(controls.level) - smoothLevel_) * pace(0.05, sampleRate_);
        left[n] = float(l * smoothLevel_);
        right[n] = float(r * smoothLevel_);
    }
}

int Synth::active() const {
    return int(std::count_if(voices_.begin(), voices_.end(), [](const Voice& v) { return v.on; }));
}

bool Synth::quiet() const { return active() == 0 && resting_ >= int(taps_.size()); }

} // namespace vcse

#pragma once

#include <array>
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace n3dsp {
constexpr size_t kBands = 31;
enum class Type { Peak, LowShelf, HighShelf, LowPass, HighPass, BandPass, Notch, AllPass };
enum class Width { Q, Octaves, Slope }; // Slope is RBJ S, not dB/octave.
struct Band {
    Type type = Type::Peak;
    double hz = 1000, gainDb = 0, width = 1;
    Width widthKind = Width::Q;
    bool enabled = true, corner = false;
};
struct Channel { double preampDb = 0; std::vector<Band> bands; };
struct Preset {
    std::array<Channel, 2> channels;
    bool bypass = true, autoHeadroom = true;
};
struct Coefficients { double b0 = 1, b1 = 0, b2 = 0, a1 = 0, a2 = 0; };

// Control-thread functions. Invalid input throws std::invalid_argument.
Coefficients coefficients(const Band&, uint32_t rate);
double responseDb(const Coefficients&, double hz, uint32_t rate);
class Prepared {
public:
    uint32_t rate() const { return rate_; }
    double headroomDb() const { return headroom_; }
    uint32_t revision() const { return revision_; }
    double responseDb(size_t channel, double hz) const;
private:
    friend Prepared prepare(const Preset&, uint32_t, uint32_t);
    friend class Engine;
    uint32_t rate_ = 0;
    uint32_t revision_ = 0;
    bool bypass_ = true;
    double headroom_ = 0;
    std::array<double, 2> gain_{{1, 1}};
    std::array<size_t, 2> count_{};
    std::array<std::array<Coefficients, kBands>, 2> filters_{};
};
Prepared prepare(const Preset&, uint32_t rate, uint32_t revision = 0);

// One Engine per physical stereo PCM output. Configure a new Engine at standby
// when the processing rate changes. Never share filter state across outputs.
class Engine {
public:
    explicit Engine(uint32_t rate);
    // Single control producer. Replaces any pending edit; false = wrong rate.
    bool submit(const Prepared&) noexcept;
    // Single audio consumer. Interleaved float stereo, arbitrary frame count.
    // No locks, allocation, destruction, I/O, Binder, or coefficient calculation.
    void process(float* stereo, size_t frames) noexcept;
    uint32_t clipped(size_t channel) const noexcept;
    uint32_t appliedRevision() const noexcept { return applied_.load(std::memory_order_acquire); }
    uint32_t nonFinite() const noexcept { return nonFinite_.load(std::memory_order_relaxed); }
private:
    struct State { double z1 = 0, z2 = 0; };
    struct Bank {
        Prepared config;
        std::array<std::array<State, kBands>, 2> states{};
        void block(const double* input, double* output, size_t frames) noexcept;
        void flushDenormals() noexcept;
    };
    const uint32_t rate_, fadeFrames_;
    // Triple buffer: producer and consumer each own a slot. The atomic middle
    // slot transfers ownership; bit 2 means a newer configuration is pending.
    std::array<Prepared, 3> queue_{};
    uint32_t back_ = 2, front_ = 0;
    std::atomic<uint32_t> middle_{1};
    std::array<Bank, 2> banks_{};
    size_t active_ = 0;
    uint32_t fade_ = 0;
    std::array<std::atomic<uint32_t>, 2> clipped_{};
    std::atomic<uint32_t> nonFinite_{0};
    std::atomic<uint32_t> applied_{0};
};
} // namespace n3dsp

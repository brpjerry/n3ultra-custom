#include "n3dsp/Dsp.h"
#include <algorithm>
#include <cmath>
#include <complex>
#include <limits>
#include <stdexcept>

namespace n3dsp {
namespace {
constexpr double pi = 3.14159265358979323846;
void require(bool condition, const char* message) {
    if (!condition) throw std::invalid_argument(message);
}
bool shelf(Type type) { return type == Type::LowShelf || type == Type::HighShelf; }
void saturate(std::atomic<uint32_t>& counter, uint32_t amount) noexcept {
    auto old = counter.load(std::memory_order_relaxed);
    counter.store(old + std::min(amount, UINT32_MAX - old), std::memory_order_relaxed);
}
}

Coefficients coefficients(const Band& band, uint32_t rate) {
    require(rate >= 8000 && rate <= 192000, "processing rate must be 8000..192000 Hz");
    require(std::isfinite(band.hz) && band.hz > 0 && band.hz < rate / 2., "frequency must be below Nyquist and above zero");
    require(std::isfinite(band.gainDb) && std::abs(band.gainDb) <= 60, "filter gain must be finite and within +/-60 dB");
    require(std::isfinite(band.width) && band.width > 0, "Q/bandwidth/slope must be finite and positive");
    require(band.widthKind == Width::Q || band.widthKind == Width::Octaves || band.widthKind == Width::Slope, "unknown width kind");
    require(band.widthKind != Width::Octaves || !shelf(band.type), "shelves use Q or slope");
    require(band.widthKind != Width::Slope || shelf(band.type), "slope is only valid for shelves");
    require(!band.corner || shelf(band.type), "corner frequency is only valid for shelves");
    require(shelf(band.type) || band.type == Type::Peak || band.gainDb == 0, "gain is not supported by this filter type");
    const double a = std::pow(10., band.gainDb / 40.);
    double freq = band.hz;
    if (band.corner) {
        const double s = band.widthKind == Width::Slope ? band.width :
            1. / ((1. / (band.width * band.width) - 2.) / (a + 1. / a) + 1.);
        require(std::isfinite(s) && s > 0, "invalid corner shelf slope");
        const double factor = std::pow(10., std::abs(band.gainDb) / (80. * s));
        freq = band.type == Type::LowShelf ? freq * factor : freq / factor;
        require(std::isfinite(freq) && freq > 0 && freq < rate / 2., "shelf center is outside the processing bandwidth");
    }
    const double w = 2 * pi * freq / rate, sn = std::sin(w), cs = std::cos(w);
    double alpha = 0;
    switch (band.widthKind) {
    case Width::Q: alpha = sn / (2 * band.width); break;
    case Width::Octaves: alpha = sn * std::sinh(std::log(2.) / 2 * band.width * w / sn); break;
    case Width::Slope: alpha = sn / 2 * std::sqrt((a + 1 / a) * (1 / band.width - 1) + 2); break;
    }
    const double beta = 2 * std::sqrt(a) * alpha;
    double b0 = 0, b1 = 0, b2 = 0, a0 = 1 + alpha, a1 = -2 * cs, a2 = 1 - alpha;
    // Robert Bristow-Johnson's Audio EQ Cookbook, normalized to a0 = 1.
    switch (band.type) {
    case Type::Peak:
        b0 = 1 + alpha * a; b1 = -2 * cs; b2 = 1 - alpha * a;
        a0 = 1 + alpha / a; a2 = 1 - alpha / a; break;
    case Type::LowPass: b0 = b2 = (1 - cs) / 2; b1 = 1 - cs; break;
    case Type::HighPass: b0 = b2 = (1 + cs) / 2; b1 = -1 - cs; break;
    case Type::BandPass: b0 = alpha; b2 = -alpha; break;
    case Type::Notch: b0 = b2 = 1; b1 = -2 * cs; break;
    case Type::AllPass: b0 = 1 - alpha; b1 = -2 * cs; b2 = 1 + alpha; break;
    case Type::LowShelf:
        b0 = a * (a + 1 - (a - 1) * cs + beta);
        b1 = 2 * a * (a - 1 - (a + 1) * cs);
        b2 = a * (a + 1 - (a - 1) * cs - beta);
        a0 = a + 1 + (a - 1) * cs + beta;
        a1 = -2 * (a - 1 + (a + 1) * cs);
        a2 = a + 1 + (a - 1) * cs - beta; break;
    case Type::HighShelf:
        b0 = a * (a + 1 + (a - 1) * cs + beta);
        b1 = -2 * a * (a - 1 + (a + 1) * cs);
        b2 = a * (a + 1 + (a - 1) * cs - beta);
        a0 = a + 1 - (a - 1) * cs + beta;
        a1 = 2 * (a - 1 - (a + 1) * cs);
        a2 = a + 1 - (a - 1) * cs - beta; break;
    default: throw std::invalid_argument("unknown filter type");
    }
    Coefficients c{b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0};
    require(std::isfinite(c.b0) && std::isfinite(c.b1) && std::isfinite(c.b2) &&
            std::isfinite(c.a1) && std::isfinite(c.a2), "non-finite filter coefficients");
    // Strict Schur stability of z^2 + a1*z + a2 (also rejects rounded unit poles).
    require(std::abs(c.a2) < 1 && 1 + c.a1 + c.a2 > 0 && 1 - c.a1 + c.a2 > 0,
            "unstable or numerically degenerate filter");
    return c;
}

double responseDb(const Coefficients& c, double hz, uint32_t rate) {
    const auto z = std::polar(1., -2 * pi * hz / rate);
    const auto h = (c.b0 + c.b1 * z + c.b2 * z * z) / (1. + c.a1 * z + c.a2 * z * z);
    return 20 * std::log10(std::max(std::abs(h), 1e-300));
}
double Prepared::responseDb(size_t ch, double hz) const {
    require(ch < 2 && std::isfinite(hz) && hz >= 0 && hz <= rate_ / 2., "invalid response coordinate");
    double db = 20 * std::log10(gain_[ch]);
    for (size_t i = 0; i < count_[ch]; ++i) db += n3dsp::responseDb(filters_[ch][i], hz, rate_);
    return db;
}

Prepared prepare(const Preset& preset, uint32_t rate, uint32_t revision) {
    require(rate >= 8000 && rate <= 192000, "processing rate must be 8000..192000 Hz");
    Prepared result;
    result.rate_ = rate;
    result.revision_ = revision;
    result.bypass_ = preset.bypass;
    for (size_t ch = 0; ch < 2; ++ch) {
        const auto& channel = preset.channels[ch];
        require(channel.bands.size() <= kBands, "more than 31 bands in a channel");
        require(std::isfinite(channel.preampDb) && std::abs(channel.preampDb) <= 120, "preamp must be finite and within +/-120 dB");
        result.gain_[ch] = std::pow(10., channel.preampDb / 20.);
        for (const auto& band : channel.bands) {
            auto c = coefficients(band, rate); // Validate disabled bands too.
            if (band.enabled) result.filters_[ch][result.count_[ch]++] = c;
        }
    }
    if (preset.autoHeadroom) {
        // Estimate the combined peak on a dense grid, at band centers, and by
        // refining every local maximum. This is headroom, not a peak limiter.
        double peak = -std::numeric_limits<double>::infinity();
        for (size_t ch = 0; ch < 2; ++ch) {
            std::vector<double> grid{0., rate / 2.};
            for (size_t i = 0; i <= 8192; ++i) {
                grid.push_back(rate / 2. * i / 8192.);
                grid.push_back(std::exp(std::log(rate / 2.) * i / 8192.));
            }
            for (const auto& band : preset.channels[ch].bands) {
                grid.push_back(band.hz);
                // Resolve narrow peaks that a fixed grid could straddle.
                for (int i = -8; i <= 8; ++i) {
                    double f = band.hz * std::exp(i / (8. * std::max(1., band.width)));
                    if (f < rate / 2.) grid.push_back(f);
                }
            }
            std::sort(grid.begin(), grid.end());
            double prev = result.responseDb(ch, grid[0]);
            double current = result.responseDb(ch, grid[1]);
            peak = std::max({peak, prev, current});
            for (size_t i = 2; i < grid.size(); ++i) {
                double next = result.responseDb(ch, grid[i]);
                peak = std::max(peak, next);
                if (current >= prev && current >= next && (current > prev || current > next)) {
                    double lo = grid[i - 2], hi = grid[i];
                    for (int step = 0; step < 32; ++step) {
                        double x = lo + (hi - lo) / 3, y = hi - (hi - lo) / 3;
                        if (result.responseDb(ch, x) < result.responseDb(ch, y)) lo = x;
                        else hi = y;
                    }
                    peak = std::max(peak, result.responseDb(ch, (lo + hi) / 2));
                }
                prev = current; current = next;
            }
        }
        require(std::isfinite(peak), "non-finite combined response");
        result.headroom_ = -std::max(0., peak + 1.);
        for (auto& gain : result.gain_) gain *= std::pow(10., result.headroom_ / 20.);
    }
    return result;
}

static_assert(std::atomic<uint32_t>::is_always_lock_free, "audio callback needs lock-free 32-bit atomics");
Engine::Engine(uint32_t rate) : rate_(rate), fadeFrames_((rate + 49) / 50) {
    auto flat = prepare(Preset{}, rate);
    for (auto& bank : banks_) bank.config = flat;
    for (auto& counter : clipped_) counter.store(0);
}
bool Engine::submit(const Prepared& prepared) noexcept {
    if (prepared.rate_ != rate_) return false;
    queue_[back_] = prepared;
    back_ = middle_.exchange(back_ | 4, std::memory_order_acq_rel) & 3;
    return true;
}
void Engine::Bank::block(const double* input, double* output, size_t frames) noexcept {
    if (config.bypass_) {
        std::copy_n(input, frames * 2, output);
        return;
    }
    for (size_t ch = 0; ch < 2; ++ch) {
        for (size_t f = 0; f < frames; ++f) output[2 * f + ch] = input[2 * f + ch] * config.gain_[ch];
        // Keep each section's coefficients and delays in registers for a block.
        // Double scratch preserves precision between sections.
        for (size_t i = 0; i < config.count_[ch]; ++i) {
            const auto c = config.filters_[ch][i];
            auto s = states[ch][i];
            for (size_t f = 0; f < frames; ++f) {
                const double x = output[2 * f + ch];
                const double y = c.b0 * x + s.z1;
                s.z1 = c.b1 * x - c.a1 * y + s.z2;
                s.z2 = c.b2 * x - c.a2 * y;
                output[2 * f + ch] = y;
            }
            states[ch][i] = s;
        }
    }
}
void Engine::Bank::flushDenormals() noexcept {
    for (auto& channel : states) for (auto& state : channel) {
        if (std::abs(state.z1) < 1e-30) state.z1 = 0;
        if (std::abs(state.z2) < 1e-30) state.z2 = 0;
    }
}
void Engine::process(float* stereo, size_t frames) noexcept {
    if (!stereo || frames == 0) return;
    if (fade_ == 0) {
        if (middle_.load(std::memory_order_acquire) & 4) {
            front_ = middle_.exchange(front_, std::memory_order_acq_rel) & 3;
            auto& bank = banks_[1 - active_];
            bank.config = queue_[front_];
            bank.states = {};
            fade_ = 1;
        }
    }
    // True steady bypass does not read, sanitize, multiply or rewrite samples.
    if (fade_ == 0 && banks_[active_].config.bypass_) return;
    uint32_t clips[2]{}, invalid = 0;
    constexpr size_t chunkFrames = 128;
    double input[chunkFrames * 2], first[chunkFrames * 2], second[chunkFrames * 2];
    for (size_t offset = 0; offset < frames;) {
        size_t count = std::min(chunkFrames, frames - offset);
        if (fade_) count = std::min(count, static_cast<size_t>(fadeFrames_ - fade_ + 1));
        for (size_t i = 0; i < count * 2; ++i) {
            input[i] = stereo[2 * offset + i];
            if (!std::isfinite(input[i])) { input[i] = 0; if (invalid != UINT32_MAX) ++invalid; }
        }
        banks_[active_].block(input, first, count);
        if (fade_) banks_[1 - active_].block(input, second, count);
        for (size_t i = 0; i < count * 2; ++i) {
            const size_t ch = i % 2;
            double y = first[i];
            if (fade_) y += (second[i] - y) * (static_cast<double>(fade_ + i / 2) / fadeFrames_);
            if (!std::isfinite(y) || std::abs(y) > std::numeric_limits<float>::max()) {
                y = 0;
                banks_[0].states[ch] = {}; banks_[1].states[ch] = {};
                if (invalid != UINT32_MAX) ++invalid;
            }
            if (std::abs(y) > 1 && clips[ch] != UINT32_MAX) ++clips[ch];
            stereo[2 * offset + i] = static_cast<float>(y);
        }
        offset += count;
        if (fade_) fade_ += count;
        if (fade_ > fadeFrames_) {
            active_ = 1 - active_; fade_ = 0;
            applied_.store(banks_[active_].config.revision_, std::memory_order_release);
            if (banks_[active_].config.bypass_) break; // Leave the remainder untouched.
        }
    }
    for (size_t ch = 0; ch < 2; ++ch) saturate(clipped_[ch], clips[ch]);
    saturate(nonFinite_, invalid);
    for (auto& bank : banks_) bank.flushDenormals();
}
uint32_t Engine::clipped(size_t channel) const noexcept {
    return channel < 2 ? clipped_[channel].load(std::memory_order_relaxed) : 0;
}
} // namespace n3dsp

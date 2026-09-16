#pragma once
#include "n3dsp/Apo.h"
#include <binder/Parcel.h>
#include <memory>
#include <algorithm>
#include <cmath>
#include <mutex>
#include <vector>

namespace android {
constexpr uint32_t kN3DspTransaction = 0x004e3301;
static_assert(std::atomic<float>::is_always_lock_free, "meters require lock-free atomics");
struct N3DspOutput {
    N3DspOutput(int handle, uint32_t sampleRate, uint32_t format)
        : id(handle), rate(sampleRate), halFormat(format), engine(sampleRate) {}
    const int id;
    const uint32_t rate, halFormat;
    n3dsp::Engine engine;
    n3dsp::Prepared requested;
    std::atomic<uint32_t> processedFrames{0};
    // Last-block meters support diagnostics without retaining audio samples.
    std::atomic<float> inputPeak[2]{}, outputPeak[2]{};

    void process(float* samples, size_t frames) noexcept {
        float before[2]{}, after[2]{};
        for (size_t i = 0; i < frames * 2; ++i) before[i % 2] = std::max(before[i % 2], std::abs(samples[i]));
        engine.process(samples, frames);
        for (size_t i = 0; i < frames * 2; ++i) after[i % 2] = std::max(after[i % 2], std::abs(samples[i]));
        for (size_t ch = 0; ch < 2; ++ch) {
            inputPeak[ch].store(std::isfinite(before[ch]) ? before[ch] : 0, std::memory_order_relaxed);
            outputPeak[ch].store(std::isfinite(after[ch]) ? after[ch] : 0, std::memory_order_relaxed);
        }

        processedFrames.fetch_add(static_cast<uint32_t>(frames), std::memory_order_relaxed);
    }
};
class N3DspController {
public:
    static N3DspController& instance();
    static bool managed();
    std::shared_ptr<N3DspOutput> attach(int id, uint32_t rate, uint32_t format);
    status_t transact(const Parcel&, Parcel*);
private:
    std::mutex mutex_;
    n3dsp::Preset preset_;
    std::string text_;
    uint32_t revision_ = 0;
    std::vector<std::weak_ptr<N3DspOutput>> outputs_;
    std::vector<std::shared_ptr<N3DspOutput>> outputs();
    std::string status();
    void apply(const std::string&, bool bypass, bool headroom);
};
}

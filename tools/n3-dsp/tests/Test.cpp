#include "n3dsp/Apo.h"
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <limits>
#include <new>
#include <thread>

using namespace n3dsp;
thread_local bool processing = false;
__attribute__((noinline)) void* operator new(std::size_t n) {
    if (processing) std::abort();
    if (void* p = std::malloc(n ? n : 1)) return p;
    throw std::bad_alloc();
}
__attribute__((noinline)) void operator delete(void* p) noexcept { if (processing) std::abort(); std::free(p); }
__attribute__((noinline)) void operator delete(void* p, std::size_t) noexcept { if (processing) std::abort(); std::free(p); }
__attribute__((noinline)) void* operator new[](std::size_t n) { return ::operator new(n); }
__attribute__((noinline)) void operator delete[](void* p) noexcept { ::operator delete(p); }
__attribute__((noinline)) void operator delete[](void* p, std::size_t) noexcept { ::operator delete(p); }
void check(bool condition, const char* message) { if (!condition) throw std::runtime_error(message); }
void near(double a, double b, double tolerance = 1e-7) { check(std::abs(a - b) <= tolerance, "numerical mismatch"); }
template<class F> void rejects(F f, const std::string& message) {
    try { f(); } catch (const std::exception& e) {
        check(std::string(e.what()).find(message) != std::string::npos, e.what()); return;
    }
    throw std::runtime_error("expected rejection: " + message);
}
void process(Engine& engine, float* data, size_t frames) {
    processing = true; engine.process(data, frames); processing = false;
}
void parser() {
    Documents docs{{"main.txt", "\xef\xbb\xbf# test\r\nPreamp: -2 dB\r\nChannel: L\nInclude: sub/one.txt\nPreamp: -3 dB\nFilter 9: OFF PEQ Fc 1000 Hz Gain 4 dB BW Oct .5\nChannel: all\nFilter: ON LS Fc 300 Hz Gain 5 dB\n"},
        {"sub/one.txt", "Preamp: -1 dB\nChannel: R\nFilter: ON HP Fc 30 Hz\nInclude: ../two.txt\n"},
        {"two.txt", "Preamp: -4 dB\n"}};
    auto preset = importApo(docs, "main.txt", 48000);
    near(preset.channels[0].preampDb, -6);
    near(preset.channels[1].preampDb, -6);
    check(preset.bypass, "imports must start bypassed");
    check(preset.channels[0].bands.size() == 2 && preset.channels[1].bands.size() == 2, "include scope");
    check(!preset.channels[0].bands[0].enabled, "OFF retained");
    check(preset.channels[1].bands[0].type == Type::HighPass, "filter order");
    near(preset.channels[0].bands[1].width, .9);
    check(!preset.channels[0].bands[1].corner, "default shelf uses center");
    auto copy = importApo({{"flat.txt", exportApo(preset)}}, "flat.txt", 48000);
    check(exportApo(copy) == exportApo(preset), "canonical round trip");
    const std::vector<std::string> lines{
        "PK Fc 80 Hz Gain -2 dB Q .7", "PEQ Fc 100 Hz Gain 2 dB BW Oct .3",
        "LS 6dB Fc 50 Hz Gain 7.2 dB", "LS 12dB Fc 2000 Hz Gain -5 dB",
        "HS 6dB Fc 12000 Hz Gain 10 dB", "HS 12dB Fc 500 Hz Gain 5 dB",
        "LSC 10.8 dB Fc 300 Hz Gain 5 dB", "HSC Fc 100 Hz Gain -6 dB Q .4272",
        "LS Fc 300 Hz Gain 5 dB Q .6473", "LP Fc 8000 Hz", "LPQ Fc 10000 Hz Q .4",
        "HP Fc 30 Hz", "HPQ Fc 20 Hz Q .5", "BP Fc 1000 Hz Q .1", "NO Fc 800 Hz", "AP Fc 900 Hz Q .707"};
    for (const auto& line : lines) {
        auto p = importApo({{"f", "Filter: ON " + line}}, "f", 48000);
        auto q = importApo({{"f", exportApo(p)}}, "f", 48000);
        check(exportApo(p) == exportApo(q), "filter form round trip");
    }
    auto parse = [](std::string s) { return importApo({{"preset.txt", s}}, "preset.txt", 48000); };
    rejects([&] { parse("GraphicEQ: 30 4; 60 5"); }, "preset.txt:1: unsupported");
    rejects([&] { parse("Filter: OFF IIR Order 1 Coefficients 1 1 1 1"); }, "preset.txt:1:");
    rejects([&] { parse("Filter: ON PK Fc 24000 Hz Gain 3 dB Q 1"); }, "Nyquist");
    rejects([&] { parse("Filter: ON PK Fc 2000 Hz Gain 3 dB Q 0"); }, "positive");
    rejects([&] { parse("Filter: ON PK Fc 2000 Hz Gain nan dB Q 1"); }, "preset.txt:1:");
    rejects([&] { parse("Filter: ON LP Fc 2000 Hz Gain 3 dB Q 1"); }, "Gain is unsupported");
    rejects([&] { parse("Filter: ON LS Fc 2000 Hz Gain 3 dB BW Oct 1"); }, "shelves use Q");
    rejects([&] { parse("Filter: ON LS 12 dB Fc 20000 Hz Gain 30 dB"); }, "center");
    rejects([&] { parse("Channel: L C"); }, "stereo");
    rejects([&] { parse("Include: ../escape"); }, "escapes");
    rejects([&] { parse("Include: C:\\outside.txt"); }, "relative");
    rejects([&] { parse("Include: missing.txt"); }, "preset.txt:1: missing.txt:0:");
    rejects([&] { parse("Include: preset.txt"); }, "cycle");
    rejects([&] { parse("Preamp: 100 dB\nPreamp: 100 dB"); }, "preset.txt:2:");
    std::string many;
    for (size_t i = 0; i < 32; ++i) many += "Filter: OFF PK Fc 1000 Hz Gain 0 dB Q 1\n";
    rejects([&] { parse(many); }, "preset.txt:32: more than 31");
    auto freq = parse("Filter: ON PK Fc 1.000 Hz Gain 0 dB Q 1");
    near(freq.channels[0].bands[0].hz, 1000);
}
void responses() {
    for (uint32_t rate : {44100, 48000, 88200, 96000, 176400, 192000}) {
        Band b;
        b.hz = 1000; b.gainDb = 6; b.width = .8;
        near(responseDb(coefficients(b, rate), b.hz, rate), 6);
        b.type = Type::LowShelf;
        near(responseDb(coefficients(b, rate), 0, rate), 6);
        near(responseDb(coefficients(b, rate), rate / 2., rate), 0);
        b.type = Type::HighShelf;
        near(responseDb(coefficients(b, rate), 0, rate), 0);
        near(responseDb(coefficients(b, rate), rate / 2., rate), 6);
        b.gainDb = 0; b.width = std::sqrt(.5);
        b.type = Type::LowPass;
        near(responseDb(coefficients(b, rate), b.hz, rate), 20 * std::log10(b.width));
        b.type = Type::HighPass;
        near(responseDb(coefficients(b, rate), b.hz, rate), 20 * std::log10(b.width));
        b.type = Type::BandPass;
        near(responseDb(coefficients(b, rate), b.hz, rate), 0);
        b.type = Type::Notch;
        check(responseDb(coefficients(b, rate), b.hz, rate) < -160, "notch response");
        b.type = Type::AllPass;
        for (int i = 1; i < 99; ++i) near(responseDb(coefficients(b, rate), rate * i / 200., rate), 0);
        Preset p;
        p.channels[0].preampDb = -4;
        p.channels[1].preampDb = -2;
        b.type = Type::Peak; b.gainDb = 12; b.width = 400;
        p.channels[0].bands.push_back(b);
        auto c = prepare(p, rate);
        near(c.headroomDb(), -9, 1e-5);
        near(c.responseDb(0, 1000), -1, 1e-5);
        near(c.responseDb(1, 1000), -11, 1e-5);
    }
    Band bad;
    bad.width = std::numeric_limits<double>::infinity();
    rejects([&] { coefficients(bad, 48000); }, "finite");
}
void engine() {
    Engine e(48000);
    std::array<uint32_t, 8> bits{{0, 0x80000000, 0x7fc01234, 0x7f800000, 0x3f800000, 0xbf800000, 1, 0xffffffff}};
    std::array<float, 8> bypass;
    std::memcpy(bypass.data(), bits.data(), sizeof(bits));
    process(e, bypass.data(), 4);
    check(std::memcmp(bypass.data(), bits.data(), sizeof(bits)) == 0, "true bypass changed bits");
    Preset p; p.bypass = false; p.autoHeadroom = false;
    p.channels[0].preampDb = -6;
    auto config = prepare(p, 48000);
    check(e.submit(config), "submit");
    std::vector<float> samples(2 * 1100, .5f);
    process(e, samples.data(), 1100);
    double target = .5 * std::pow(10., -.3);
    near(samples[0], .5 + (target - .5) / 960, 1e-7);
    near(samples[2 * 959], target);
    near(samples[2 * 1099], target);
    for (size_t i = 0; i < 1100; ++i) near(samples[i * 2 + 1], .5);
    check(!e.submit(prepare(p, 96000)), "rate mismatch accepted");
    check(!e.submit(Prepared{}), "unprepared config accepted");
    p.channels[0].preampDb = 12;
    check(e.submit(prepare(p, 48000)), "gain submit");
    std::fill(samples.begin(), samples.end(), .8f);
    process(e, samples.data(), 1100);
    check(e.clipped(0) > 0 && e.clipped(1) == 0, "per-channel clipping");
    p.bypass = true;
    check(e.submit(prepare(p, 48000)), "bypass submit");
    std::fill(samples.begin(), samples.end(), .1f);
    samples[2000] = std::numeric_limits<float>::quiet_NaN();
    process(e, samples.data(), 1100);
    check(std::isnan(samples[2000]), "steady bypass after fade changed sample");
    // Independent state: an impulse in L must never appear in R.
    p.bypass = false; p.channels[0].preampDb = 0;
    p.channels[0].bands = {Band{}}; p.channels[0].bands[0].gainDb = 12;
    p.channels[1].bands = p.channels[0].bands;
    check(e.submit(prepare(p, 48000)), "filter submit");
    std::fill(samples.begin(), samples.end(), 0.f); process(e, samples.data(), 1100);
    samples[0] = .1f; process(e, samples.data(), 1100);
    for (size_t i = 0; i < 1100; ++i) check(samples[2*i+1] == 0, "L/R leakage");
    samples[0] = std::numeric_limits<float>::infinity(); process(e, samples.data(), 1100);
    check(e.nonFinite() == 1, "invalid input count");
    for (float x : samples) check(std::isfinite(x), "invalid input poisoned state");
}
void concurrent() {
    Engine e(192000);
    Preset p; p.autoHeadroom = false; p.bypass = false;
    p.channels[0].bands.resize(31); p.channels[1].bands.resize(31);
    for (auto& ch : p.channels) for (auto& b : ch.bands) b.gainDb = -.1;
    auto c = prepare(p, 192000);
    for (int i = 0; i < 100; ++i) check(e.submit(c), "paused edits must coalesce");
    std::atomic<bool> done{false};
    std::thread audio([&] {
        float data[384]{};
        while (!done.load()) process(e, data, 192);
    });
    for (int i = 1; i <= 10000; ++i) {
        auto update = prepare(p, 192000, i);
        check(e.submit(update), "concurrent submit");
    }
    done.store(true); audio.join();
    float silence[7680]{};
    process(e, silence, 3840); process(e, silence, 3840);
    check(e.appliedRevision() == 10000, "latest pending revision was lost");
}
int main() {
    try { parser(); responses(); engine(); concurrent(); }
    catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
    std::cout << "PASS: APO, responses, headroom, bypass, transitions, isolation, clipping, invalid input, allocation guard, SPSC stress\n";
}

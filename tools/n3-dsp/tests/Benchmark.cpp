#include "n3dsp/Dsp.h"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <iostream>
#include <vector>
using namespace n3dsp;
int main() {
    for (uint32_t rate : {48000, 192000}) for (bool transition : {false, true}) {
        Preset p; p.autoHeadroom = false; p.bypass = false;
        for (auto& ch : p.channels) for (int i = 0; i < 31; ++i) {
            Band b; b.hz = 20 * std::pow(1000., i / 30.); b.gainDb = (i % 2 ? 1 : -1); ch.bands.push_back(b);
        }
        auto c = prepare(p, rate);
        Engine engine(rate);
        engine.submit(c);
        float data[384]{};
        for (int i = 0; i < 40; ++i) engine.process(data, 192);
        std::vector<double> times;
        for (int i = 0; i < 10000; ++i) {
            for (int j = 0; j < 384; ++j) data[j] = .01f * std::sin(static_cast<float>(i + j));
            if (transition) engine.submit(c);
            auto start = std::chrono::steady_clock::now();
            engine.process(data, 192);
            auto end = std::chrono::steady_clock::now();
            times.push_back(std::chrono::duration<double, std::micro>(end - start).count());
        }
        std::sort(times.begin(), times.end());
        std::cout << "rate=" << rate << " bands=62 crossfade=" << transition << " frames=192 deadline_us=" << 192e6 / rate
            << " p50_us=" << times[5000] << " p99_us=" << times[9900] << " max_us=" << times.back() << '\n';
    }
}

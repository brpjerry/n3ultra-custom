#include "n3dsp/Dsp.h"
#include "stdafx.h"
#include "BiQuad.h"
#include <iostream>
#include <stdexcept>

// Differential test against the separately fetched, hash-pinned upstream APO
// implementation. The reference is not linked into libn3dsp or Android output.
int main() {
    using namespace n3dsp;
    const Type types[]{Type::LowPass, Type::HighPass, Type::BandPass, Type::Notch,
        Type::AllPass, Type::Peak, Type::LowShelf, Type::HighShelf};
    size_t cases = 0;
    double maximum = 0, engineMaximum = 0;
    for (uint32_t rate : {44100, 48000, 88200, 96000, 176400, 192000})
    for (int type = 0; type < 8; ++type)
    for (double frequency : {31.5, 1000., 14000.})
    for (double width : {.5, .9, 3.})
    for (bool alternate : {false, true}) {
        Band b;
        b.type = types[type]; b.hz = frequency; b.width = width;
        b.gainDb = type >= 5 ? -7.5 : 0;
        b.widthKind = !alternate ? Width::Q : type >= 6 ? Width::Slope : Width::Octaves;
        if (b.widthKind == Width::Slope && width > 1) continue;
        auto c = coefficients(b, rate);
        BiQuad reference(static_cast<BiQuad::Type>(type), b.gainDb, frequency, rate, width, alternate);
        Preset preset; preset.bypass=false; preset.autoHeadroom=false;
        preset.channels[0].bands.push_back(b);
        Engine engine(rate); engine.submit(prepare(preset, rate));
        std::array<float, 8192> actual{};
        engine.process(actual.data(), 4096); // Finish initial fade on silence.
        uint32_t random=123;
        for (int frame=0; frame<4096; ++frame) {
            random=random*1664525u+1013904223u;
            actual[2*frame]=frame==0?1.f:frame<2048?0.f:
                static_cast<float>((static_cast<double>(random)/UINT32_MAX-.5)*.1 + .1*std::sin(frame*.07));
        }
        const auto input=actual;
        engine.process(actual.data(),4096);
        double z1 = 0, z2 = 0;
        for (int frame = 0; frame < 4096; ++frame) {
            double x = input[2*frame];
            double y = c.b0 * x + z1;
            z1 = c.b1 * x - c.a1 * y + z2;
            z2 = c.b2 * x - c.a2 * y;
            const double expected=reference.process(x);
            double error = std::abs(y - expected);
            engineMaximum=std::max(engineMaximum,std::abs(actual[2*frame]-expected));
            if(std::abs(actual[2*frame]-expected)>1e-7 || actual[2*frame+1]!=0) {
                std::cerr << "APO/Engine output mismatch\n"; return 1;
            }
            maximum = std::max(maximum, error);
            if (error > 1e-9) { std::cerr << "APO impulse mismatch\n"; return 1; }
        }
        ++cases;
    }
    std::cout << "PASS: " << cases << " APO differential impulse/noise/sine cases; double max absolute error=" << maximum << "; float Engine max absolute error=" << engineMaximum << '\n';
}

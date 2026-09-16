#include "N3DspController.h"
#include <binder/IPCThreadState.h>
#include <binder/PermissionCache.h>
#include <cutils/properties.h>
#include <utils/String8.h>
#include <algorithm>
#include <cmath>
#include <sstream>

namespace android {
namespace {
std::string readText(const Parcel& data) {
    String16 utf16;
    if (data.readString16(&utf16) != OK) throw std::invalid_argument("Missing text field");
    for (size_t i = 0; i < utf16.size(); ++i) {
        const auto c = utf16[i];
        if (c == 0) throw std::invalid_argument("NUL characters are unsupported");
        if (c >= 0xd800 && c <= 0xdbff) {
            if (++i == utf16.size() || utf16[i] < 0xdc00 || utf16[i] > 0xdfff)
                throw std::invalid_argument("Invalid Unicode text");
        } else if (c >= 0xdc00 && c <= 0xdfff) throw std::invalid_argument("Invalid Unicode text");
    }
    String8 utf8(utf16);
    return std::string(utf8.c_str(), utf8.size());
}
void end(const Parcel& data) {
    if (data.dataAvail() != 0) throw std::invalid_argument("Unexpected trailing data");
}
}

bool N3DspController::managed() {
    // Boot-level path selection. EQ bypass does not recreate client tracks.
    static const bool enabled = property_get_bool("ro.n3dsp.managed_pcm", false);
    return enabled;
}
N3DspController& N3DspController::instance() { static N3DspController controller; return controller; }
std::vector<std::shared_ptr<N3DspOutput>> N3DspController::outputs() {
    std::vector<std::shared_ptr<N3DspOutput>> result;
    for (auto it = outputs_.begin(); it != outputs_.end();) {
        if (auto output = it->lock()) { result.push_back(output); ++it; }
        else it = outputs_.erase(it);
    }
    return result;
}
std::shared_ptr<N3DspOutput> N3DspController::attach(int id, uint32_t rate, uint32_t format) {
    std::lock_guard<std::mutex> lock(mutex_);
    auto output = std::make_shared<N3DspOutput>(id, rate, format);
    // A newly attached route must validate the entire preset at its actual rate.
    // No band may silently disappear when the new Nyquist limit is lower.
    try {
        output->requested = n3dsp::prepare(preset_, rate, revision_);
    } catch (const std::exception&) {
        // Explicitly report a bypassed route (revision 0) until a valid update.
        output->requested = n3dsp::prepare(n3dsp::Preset{}, rate);
    }
    output->engine.submit(output->requested);
    outputs();
    outputs_.push_back(output);
    return output;
}
void N3DspController::apply(const std::string& text, bool bypass, bool headroom) {
    // mutex_ serializes all producers. Nothing under this lock runs on the
    // audio callback; publication transfers ownership of fixed config slots.
    if (text == text_ && bypass == preset_.bypass && headroom == preset_.autoHeadroom) return;
    auto live = outputs();
    auto preset = n3dsp::importApo({{"preset.txt", text}}, "preset.txt", live.empty() ? 48000 : live.front()->rate);
    preset.bypass = bypass;
    preset.autoHeadroom = headroom;
    std::vector<n3dsp::Prepared> prepared;
    uint32_t revision = revision_ + 1;
    if (revision == 0) revision = 1;
    for (const auto& output : live) {
        prepared.push_back(n3dsp::prepare(preset, output->rate, revision));
    }
    // Validation completed for every live output before publishing any change.
    for (size_t i = 0; i < live.size(); ++i) {
        live[i]->engine.submit(prepared[i]);
        live[i]->requested = prepared[i];
    }
    text_ = text;
    preset_ = std::move(preset);
    revision_ = revision;
}
std::string N3DspController::status() {
    std::ostringstream out;
    out << "{\"version\":1,\"available\":" << (managed() ? "true" : "false")
        << ",\"revision\":" << revision_ << ",\"bypass\":" << (preset_.bypass ? "true" : "false")
        << ",\"nativeAvailable\":false,\"nativeReason\":\"Vendor rate transitions and sample preservation are not qualified\",\"outputs\":[";
    bool first = true;
    for (const auto& node : outputs()) {
        if (!first) out << ',';
        first = false;
        out << "{\"id\":" << node->id << ",\"mixerRate\":" << node->rate
            << ",\"halReportedRate\":" << node->rate << ",\"halReportedFormat\":" << node->halFormat
            << ",\"hardwareVerified\":false,\"appRate\":null,\"headroomDb\":" << node->requested.headroomDb()
            << ",\"requestedRevision\":" << node->requested.revision()
            << ",\"appliedRevision\":" << node->engine.appliedRevision()
            << ",\"processedFrames\":" << node->processedFrames.load(std::memory_order_relaxed)
            << ",\"clippedL\":" << node->engine.clipped(0) << ",\"clippedR\":" << node->engine.clipped(1)
            << ",\"inputPeakL\":" << node->inputPeak[0].load(std::memory_order_relaxed)
            << ",\"inputPeakR\":" << node->inputPeak[1].load(std::memory_order_relaxed)
            << ",\"outputPeakL\":" << node->outputPeak[0].load(std::memory_order_relaxed)
            << ",\"outputPeakR\":" << node->outputPeak[1].load(std::memory_order_relaxed)
            << ",\"nonFinite\":" << node->engine.nonFinite() << '}';
    }
    out << "]}";
    return out.str();
}
status_t N3DspController::transact(const Parcel& data, Parcel* reply) {
    if (!reply || data.dataSize() > 128 * 1024) return BAD_VALUE;
    if (!data.enforceInterface(String16("org.n3ultra.IN3Dsp.v1"))) return PERMISSION_DENIED;
    if (!PermissionCache::checkCallingPermission(String16("org.n3ultra.permission.CONTROL_DSP"))) return PERMISSION_DENIED;
    reply->writeInt32(1); // Protocol version.
    try {
        int32_t operation;
        if (data.readInt32(&operation) != OK) throw std::invalid_argument("Missing operation");
        std::lock_guard<std::mutex> lock(mutex_);
        std::string result;
        if (operation == 0) { end(data); result = status(); }
        else if (operation == 1) {
            if (!managed()) throw std::invalid_argument("Managed PCM path is unavailable");
            const auto preset = readText(data);
            int32_t bypass, headroom;
            if (data.readInt32(&bypass) != OK || data.readInt32(&headroom) != OK ||
                (bypass != 0 && bypass != 1) || (headroom != 0 && headroom != 1))
                throw std::invalid_argument("Invalid EQ flags");
            end(data);
            apply(preset, bypass, headroom);
            result = status();
        } else if (operation == 2) {
            std::string entry = readText(data);
            int32_t count;
            if (data.readInt32(&count) != OK || count < 1 || count > 256) throw std::invalid_argument("Invalid document count");
            n3dsp::Documents documents;
            for (int32_t i = 0; i < count; ++i) {
                std::string name = readText(data);
                std::string content = readText(data);
                if (!documents.emplace(name, content).second) throw std::invalid_argument("Duplicate document name");
            }
            end(data);
            result = n3dsp::exportApo(n3dsp::importApo(documents, entry, 48000));
        } else if (operation == 3) {
            std::string text = readText(data);
            int32_t rate, headroom;
            if (data.readInt32(&rate) != OK || data.readInt32(&headroom) != OK || (headroom != 0 && headroom != 1))
                throw std::invalid_argument("Invalid graph parameters");
            end(data);
            auto preset = n3dsp::importApo({{"preset.txt", text}}, "preset.txt", rate);
            preset.autoHeadroom = headroom;
            auto prepared = n3dsp::prepare(preset, rate);
            std::ostringstream graph;
            graph << "{\"headroomDb\":" << prepared.headroomDb() << ",\"left\":[";
            for (size_t ch = 0; ch < 2; ++ch) {
                if (ch) graph << "],\"right\":[";
                for (int i = 0; i < 256; ++i) {
                    if (i) graph << ',';
                    double hz = 20 * std::pow(std::min(20000., rate * .499) / 20., i / 255.);
                    graph << prepared.responseDb(ch, hz);
                }
            }
            graph << "]}";
            result = graph.str();
        } else throw std::invalid_argument("Unsupported operation; native rate remains unavailable");
        reply->writeInt32(0);
        reply->writeString16(String16(result.c_str()));
    } catch (const std::exception& error) {
        reply->writeInt32(1);
        reply->writeString16(String16(error.what()));
    }
    return OK;
}
}

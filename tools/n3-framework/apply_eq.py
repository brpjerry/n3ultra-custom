#!/usr/bin/env python3
"""Apply the EQ milestone to the exact, validated PHH v313 audio framework."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import shutil

PINS = {
    "audioflinger/AudioFlinger.cpp": "ca39d69c119ecf7c1bdb7abfb9e4dd139dcb95d4a0738f1fb4f14125d53b6a6f",
    "audioflinger/AudioFlinger.h": "e7f6bb2695494ee2097ae0351d075da902ef097df09ba6d19d9c3e51b9f0ce77",
    "audioflinger/Threads.cpp": "dd0c3e4aca012e9ad496b189531d0947773b1de61fb6c7f747568e56525bf03c",
    "audioflinger/Threads.h": "a8504787d5b8b611f0752b94d76781cffc51105bcb04cbd3bd2db96160ffdce9",
    "audioflinger/Android.bp": "4e50adf32de66dbbea6345ae0b8a4efdeddd4672ae865019ef4fd1474c48bf70",
    "audiopolicy/managerdefault/AudioPolicyManager.cpp": "b569b75a253cea922d8c33ffd3cc1ebc3d79047db96a0f72b66add43522e924c",
}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("baseline_abi", type=Path)
    parser.add_argument("patch", type=Path)
    a = parser.parse_args()
    abi = json.loads(a.baseline_abi.read_text())
    expected = {"bin/audioserver", "lib64/libaudioflinger.so", "lib64/libaudiopolicyservice.so", "lib64/libaudiopolicymanagerdefault.so"}
    if set(abi) != expected or any(v["old_sha256"] != v["new_sha256"] for v in abi.values()):
        parser.error("unchanged framework must match the installed baseline before applying EQ")
    root = a.source.resolve() / "frameworks/av/services"
    original = {}
    for name, pin in PINS.items():
        data = (root / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != pin:
            parser.error("source is not the untouched PHH release: " + name)
        original[name] = data.decode()
    modified = dict(original)
    def replace(name, old, new):
        if modified[name].count(old) != 1:
            raise ValueError("patch anchor is not unique: " + name + ": " + old)
        modified[name] = modified[name].replace(old, new)
    replace("audioflinger/AudioFlinger.h", '#include "Configuration.h"', '#include "Configuration.h"\nnamespace android { struct N3DspOutput; }')
    for name in ("AudioFlinger.cpp", "Threads.cpp"):
        replace("audioflinger/" + name, '#include "AudioFlinger.h"', '#include "AudioFlinger.h"\n#include "N3DspController.h"')
    replace("audioflinger/AudioFlinger.cpp", "    return BnAudioFlinger::onTransact(code, data, reply, flags);",
            "    if (code == kN3DspTransaction) return N3DspController::instance().transact(data, reply);\n    return BnAudioFlinger::onTransact(code, data, reply, flags);")
    replace("audioflinger/Threads.h", "    void*                           mSinkBuffer;",
            "    std::shared_ptr<N3DspOutput>     mN3Dsp;\n    void*                           mSinkBuffer;")
    replace("audioflinger/Threads.cpp", "    // special case for FAST flag considered OK if fast mixer is present",
            "    // All client PCM must enter the normal mixer. Keep FastMixer solely\n    // as the paced sink for the already-processed normal mix.\n    if (N3DspController::managed()) {\n        *flags = static_cast<audio_output_flags_t>(*flags & ~AUDIO_OUTPUT_FLAG_FAST);\n    }\n\n    // special case for FAST flag considered OK if fast mixer is present")
    replace("audioflinger/Threads.cpp", "    mChannelCount -= mHapticChannelCount;",
            "    mChannelCount -= mHapticChannelCount;\n\n    mN3Dsp.reset();\n    if (N3DspController::managed() && mType == MIXER && mChannelCount == 2\n            && mHapticChannelCount == 0 && mSampleRate >= 8000 && mSampleRate <= 192000) {\n        mN3Dsp = N3DspController::instance().attach(mId, mSampleRate, mHALFormat);\n    }")
    replace("audioflinger/Threads.cpp", "                memcpy_by_audio_format(buffer, format, mMixerBuffer, mMixerBufferFormat,",
            "                if (mN3Dsp && !mEffectBufferValid && mSleepTimeUs == 0) {\n                    mN3Dsp->process(static_cast<float*>(mMixerBuffer), mNormalFrameCount);\n                }\n                memcpy_by_audio_format(buffer, format, mMixerBuffer, mMixerBufferFormat,")
    replace("audioflinger/Threads.cpp", "        }\n        // Process effect chains for offloaded thread even if no audio",
            "            if (mN3Dsp && mEffectBufferValid && mSleepTimeUs == 0) {\n                mN3Dsp->process(static_cast<float*>(mEffectBuffer), mNormalFrameCount);\n            }\n        }\n        // Process effect chains for offloaded thread even if no audio")
    replace("audioflinger/Android.bp", '        "AudioFlinger.cpp",', '        "AudioFlinger.cpp",\n        "N3DspController.cpp",')
    replace("audioflinger/Android.bp", '        "libcpustats",', '        "libcpustats",\n        "libn3dsp",')
    replace("audioflinger/Android.bp", "    cflags: [", '    cppflags: ["-fexceptions"],\n    cflags: [')
    policy = "audiopolicy/managerdefault/AudioPolicyManager.cpp"
    replace(policy, "    DeviceVector outputDevices;\n    const audio_port_handle_t requestedPortId",
            "    if (property_get_bool(\"ro.n3dsp.managed_pcm\", false)) {\n        if (!audio_is_linear_pcm(config->format) ||\n                (*flags & (AUDIO_OUTPUT_FLAG_MMAP_NOIRQ | AUDIO_OUTPUT_FLAG_HW_AV_SYNC))) {\n            return INVALID_OPERATION; // Client must retry decoded, ordinary PCM.\n        }\n        *flags = static_cast<audio_output_flags_t>(*flags & ~(AUDIO_OUTPUT_FLAG_DIRECT |\n                AUDIO_OUTPUT_FLAG_COMPRESS_OFFLOAD | AUDIO_OUTPUT_FLAG_FAST | AUDIO_OUTPUT_FLAG_RAW));\n    }\n    DeviceVector outputDevices;\n    const audio_port_handle_t requestedPortId")
    replace(policy, "    *output = AUDIO_IO_HANDLE_NONE;\n\n    // skip direct output selection",
            "    *output = AUDIO_IO_HANDLE_NONE;\n    if (property_get_bool(\"ro.n3dsp.managed_pcm\", false)) return NAME_NOT_FOUND;\n\n    // skip direct output selection")
    replace(policy, "bool AudioPolicyManager::isOffloadSupported(const audio_offload_info_t& offloadInfo)\n{",
            "bool AudioPolicyManager::isOffloadSupported(const audio_offload_info_t& offloadInfo)\n{\n    if (property_get_bool(\"ro.n3dsp.managed_pcm\", false)) return false;")
    patch = ""
    for name in original:
        patch += ''.join(difflib.unified_diff(original[name].splitlines(True), modified[name].splitlines(True),
                     fromfile="a/services/" + name, tofile="b/services/" + name))
    a.patch.write_text(patch)
    for name in modified:
        (root / name).write_text(modified[name])
    payload = Path(__file__).resolve().parent / "payload"
    for file in payload.iterdir():
        shutil.copyfile(file, root / "audioflinger" / file.name)
    dsp = payload.parent.parent / "n3-dsp"
    dest = a.source.resolve() / "external/n3dsp"
    dest.mkdir(exist_ok=True)
    for name in ("src", "include"):
        shutil.copytree(dsp / name, dest / name, dirs_exist_ok=True)
    shutil.copyfile(dsp / "Android.bp", dest / "Android.bp")
    print("Applied EQ. Native-rate mode remains unavailable. Managed path defaults off until enabled in a test image.")

if __name__ == "__main__":
    main()

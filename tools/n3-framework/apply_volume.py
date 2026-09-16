#!/usr/bin/env python3
"""Add route-scoped N3 hardware volume to the validated EQ framework."""
import argparse, hashlib, json, difflib
from pathlib import Path

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
 root=a.source/'frameworks/av/services';out=a.output;out.mkdir(parents=True,exist_ok=True)
 names=['audioflinger/AudioFlinger.cpp','audioflinger/AudioFlinger.h','audiopolicy/managerdefault/AudioPolicyManager.cpp']
 original={n:(root/n).read_text() for n in names};modified=dict(original)
 if any('ro.n3volume.hardware' in s for s in original.values()):raise RuntimeError('volume patch already applied')
 pins=json.loads((Path(__file__).with_name('volume-source-pins.json')).read_text())
 for n,s in original.items():assert hashlib.sha256(s.encode()).hexdigest()==pins[n],n
 def change(n,old,new):
  assert modified[n].count(old)==1,(n,old)
  modified[n]=modified[n].replace(old,new)
 af='audioflinger/AudioFlinger.cpp';h='audioflinger/AudioFlinger.h';ap='audiopolicy/managerdefault/AudioPolicyManager.cpp'
 change(af, '#include "N3DspController.h"', '#include "N3DspController.h"\nnamespace {\n// AudioFlinger is a process singleton; guarded by its existing mLock.\n// Keep its class layout compatible with the retained audioserver executable.\nint gN3VolumeIndex = -1;\nandroid::status_t gN3VolumeStatus = android::NO_INIT;\n}\n')
 change(af,'    String8 filteredKeyValuePairs = keyValuePairs;','''    // Private policy-to-driver command. Never forwarded to unrelated HALs.
    AudioParameter n3Parameters(keyValuePairs);
    String8 n3Value;
    if (n3Parameters.get(String8("n3_onboard_volume"), n3Value) == OK) {
        const uid_t uid = IPCThreadState::self()->getCallingUid();
        if (!isAudioServerUid(uid) && uid != AID_SYSTEM && uid != AID_ROOT)
            return PERMISSION_DENIED;
        if (!property_get_bool("ro.n3volume.hardware", false)) return INVALID_OPERATION;
        if (ioHandle != AUDIO_IO_HANDLE_NONE || n3Parameters.size() != 1 ||
                n3Value.size() == 0 || n3Value.size() > 3) return BAD_VALUE;
        int index = 0;
        for (size_t i = 0; i < n3Value.size(); ++i) {
            const char c = n3Value[i];
            if (c < '0' || c > '9') return BAD_VALUE;
            index = index * 10 + c - '0';
        }
        if (index > 100) return BAD_VALUE;
        Mutex::Autolock guard(mLock);
        AutoMutex hardware(mHardwareLock);
        if (!mPrimaryHardwareDev || !mPrimaryHardwareDev->canSetMasterVolume())
            return INVALID_OPERATION;
        if (index == gN3VolumeIndex && gN3VolumeStatus == OK) return OK;
        mHardwareStatus = AUDIO_HW_SET_MASTER_VOLUME;
        gN3VolumeStatus = mPrimaryHardwareDev->hwDevice()->setMasterVolume(index / 100.0f);
        mHardwareStatus = AUDIO_HW_IDLE;
        if (gN3VolumeStatus == OK) gN3VolumeIndex = index;
        ALOGI("N3 onboard volume index=%d status=%d", index, gN3VolumeStatus);
        return gN3VolumeStatus;
    }

    String8 filteredKeyValuePairs = keyValuePairs;''')
 change(af,'''    if (ioHandle == AUDIO_IO_HANDLE_NONE) {
        String8 out_s8;''','''    if (ioHandle == AUDIO_IO_HANDLE_NONE && keys == String8("n3_onboard_volume")) {
        AutoMutex hardware(mHardwareLock);
        float actual = -1;
        status_t status = mPrimaryHardwareDev
                ? mPrimaryHardwareDev->hwDevice()->getMasterVolume(&actual) : NO_INIT;
        return String8::format("n3_onboard_volume=%d;n3_onboard_applied=%d;"
                "n3_onboard_status=%d;n3_onboard_read_status=%d;n3_onboard_hal=%.6f",
                gN3VolumeIndex, gN3VolumeIndex, gN3VolumeStatus, status, actual);
    }
    if (ioHandle == AUDIO_IO_HANDLE_NONE) {
        String8 out_s8;''')
 change(af,'''            if (dev->canSetMasterVolume()) {
                dev->hwDevice()->setMasterVolume(value);''','''            if (dev->canSetMasterVolume() && !(dev == mPrimaryHardwareDev &&
                    property_get_bool("ro.n3volume.hardware", false))) {
                dev->hwDevice()->setMasterVolume(value);''')
 change(af,'''    AudioHwDevice::Flags flags = static_cast<AudioHwDevice::Flags>(0);
    if (0 == mAudioHwDevs.size()) {''','''    const bool n3Primary = strcmp(name, AUDIO_HARDWARE_MODULE_ID_PRIMARY) == 0 &&
            property_get_bool("ro.n3volume.hardware", false);
    AudioHwDevice::Flags flags = static_cast<AudioHwDevice::Flags>(0);
    // Onboard analog attenuation is independent of Android's global master.
    if (0 == mAudioHwDevs.size() && !n3Primary) {''')
 change(af,'''    if (OK == dev->setMasterVolume(mMasterVolume)) {
        flags = static_cast<AudioHwDevice::Flags>(flags |
                AudioHwDevice::AHWD_CAN_SET_MASTER_VOLUME);
    }''','''    const status_t masterStatus = dev->setMasterVolume(n3Primary ? 0.0f : mMasterVolume);
    if (OK == masterStatus) {
        flags = static_cast<AudioHwDevice::Flags>(flags |
                AudioHwDevice::AHWD_CAN_SET_MASTER_VOLUME);
    }
    if (n3Primary) {
        gN3VolumeStatus = masterStatus;
        gN3VolumeIndex = masterStatus == OK ? 0 : -1;
        // Fail closed if the retained analog volume interface is unavailable.
        if (masterStatus != OK) return AUDIO_MODULE_HANDLE_NONE;
    }''')
 change(ap,'''    outputDesc->setVolume(
            volumeDb, volumeSource, curves.getStreamTypes(), deviceTypes, delayMs, force);''','''    // The N3 onboard analog master follows the persisted MEDIA index. Temporary
    // policy mutes still use software attenuation; notifications and external
    // routes never take ownership of this shared hardware control.
    const bool n3Onboard = property_get_bool("ro.n3volume.hardware", false) &&
            volumeSource == toVolumeSource(AUDIO_STREAM_MUSIC) && mPrimaryOutput != nullptr &&
            !outputDesc->isDuplicated() &&
            outputDesc->getModuleHandle() == mPrimaryOutput->getModuleHandle() &&
            !deviceTypes.empty() && std::all_of(deviceTypes.begin(), deviceTypes.end(),
                [](audio_devices_t d) { return d == AUDIO_DEVICE_OUT_SPEAKER ||
                    d == AUDIO_DEVICE_OUT_WIRED_HEADPHONE || d == AUDIO_DEVICE_OUT_WIRED_HEADSET; });
    if (n3Onboard) {
        const int maxIndex = curves.getVolumeIndexMax();
        if (maxIndex != 100) return INVALID_OPERATION; // requires the paired 100-step property
        const int savedIndex = curves.getVolumeIndex(deviceTypes);
        const int hardwareIndex = std::max(0, std::min(100, savedIndex));
        mpClientInterface->setParameters(AUDIO_IO_HANDLE_NONE,
                String8::format("n3_onboard_volume=%d", hardwareIndex), delayMs);
        volumeDb = index == 0 ? -INFINITY : 0.0f;
    }
    outputDesc->setVolume(
            volumeDb, volumeSource, curves.getStreamTypes(), deviceTypes, delayMs, force);''')
 assert modified[h] == original[h], 'AudioFlinger layout must match the retained executable'
 patch=''
 for n in names:
  (out/(n.replace('/','_')+'.before')).write_text(original[n])
  patch+=''.join(difflib.unified_diff(original[n].splitlines(True),modified[n].splitlines(True),fromfile='a/'+n,tofile='b/'+n))
  (root/n).write_text(modified[n])
 (out/'volume-framework.patch').write_text(patch)
 (out/'source-hashes.json').write_text(json.dumps({n:hashlib.sha256(s.encode()).hexdigest() for n,s in modified.items()},indent=2)+'\n')
if __name__=='__main__':main()

#!/usr/bin/env python3
"""Reject system sound streams before policy selects/opens an audio output."""
import argparse,difflib,hashlib,json
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
path=a.source/'frameworks/av/services/audiopolicy/managerdefault/AudioPolicyManager.cpp';old=path.read_text()
assert hashlib.sha256(old.encode()).hexdigest()=='da7eb6fc2a31fa867028ef5e8408acf689c5f1ef91a24ee99a8d240718863a70','Expected verified N3 EQ + hardware-volume source'
anchor='    *stream = mEngine->getStreamTypeForAttributes(*resultAttr);\n'
assert old.count(anchor)==1
new=old.replace(anchor,anchor+'''
    // This music player must not wake its DAC/tubes for system sound effects.
    // Resolve legacy streams and AudioAttributes first, then reject before any
    // policy mix, output selection, track creation, or HAL playback can start.
    if (property_get_bool("ro.n3audio.silent_system", false)) {
        switch (*stream) {
        case AUDIO_STREAM_SYSTEM:
        case AUDIO_STREAM_RING:
        case AUDIO_STREAM_ALARM:
        case AUDIO_STREAM_NOTIFICATION:
        case AUDIO_STREAM_ENFORCED_AUDIBLE:
        case AUDIO_STREAM_DTMF:
            ALOGI("N3 suppressed system sound: usage=%d stream=%d", resultAttr->usage, *stream);
            return INVALID_OPERATION;
        default:
            break; // Media, games, speech and accessibility remain available.
        }
    }
''')
a.output.mkdir(parents=True,exist_ok=False);(a.output/'AudioPolicyManager.cpp.before').write_text(old);(a.output/'silent-system.patch').write_text(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='a/AudioPolicyManager.cpp',tofile='b/AudioPolicyManager.cpp')));path.write_text(new)
(a.output/'source.json').write_text(json.dumps(dict(before_sha256=hashlib.sha256(old.encode()).hexdigest(),after_sha256=hashlib.sha256(new.encode()).hexdigest()),indent=2)+'\n')

#!/usr/bin/env python3
"""Prepare PHH v313 sources, without applying N3 changes or touching a device."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET

MANIFEST_SHA = "ccb2580182212818f5c8d0f78c081d865e786082b9c5a593c4f0867c3effcc17"

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--sync", action="store_true")
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    data = a.manifest.read_bytes()
    if hashlib.sha256(data).hexdigest() != MANIFEST_SHA:
        p.error("not the archived PHH v313 manifest")
    root = ET.fromstring(data)
    for project in root.findall("project"):
        if not re.fullmatch(r"[0-9a-f]{40}", project.attrib["revision"]):
            p.error("manifest contains an unpinned project")
    for remote in root.findall("remote"):
        if remote.attrib["name"] == "aosp":
            remote.set("fetch", "https://android.googlesource.com/")
    out = a.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    manifest = out / "release-manifest"
    manifest.mkdir(exist_ok=True)
    normalized = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    target = manifest / "default.xml"
    if target.exists() and target.read_bytes() != normalized:
        p.error("existing manifest differs; use a fresh output directory")
    target.write_bytes(normalized)
    def run(cmd, cwd):
        subprocess.run(cmd, cwd=cwd, check=True)
    if not (manifest / ".git").exists():
        run(["git", "init", "-b", "release"], manifest)
        run(["git", "add", "default.xml"], manifest)
        run(["git", "-c", "user.name=N3 build", "-c", "user.email=build@localhost",
             "commit", "-m", "PHH v313 immutable release manifest"], manifest)
    source = out / "source"
    source.mkdir(exist_ok=True)
    # Vanilla does not use the archived Google/F-Droid/Seedvault payloads.
    groups = "default,-darwin,-local::gapps,-local::foss"
    command = ["repo", "init", "-u", str(manifest), "-b", "release",
               "--depth=1", "--groups=" + groups, "--no-clone-bundle"]
    (out / "provenance.json").write_text(json.dumps({
        "release": "v313", "manifest_sha256": MANIFEST_SHA,
        "frameworks_av": "4f6797017b45624bcbdbf0e158482ee1b93985a1",
        "aosp": "android-11.0.0_r48", "lunch": "treble_arm64_bvS-userdebug",
        "groups": groups, "baseline_boot_verified": False,
        "note": "Release PHH patches are already in pinned forks; do not apply patches.zip twice."
    }, indent=2) + "\n")
    if a.sync:
        run(command, source)
        run(["repo", "sync", "-c", "-j" + str(a.jobs), "--no-clone-bundle",
             "--no-tags", "--fail-fast"], source)
    else:
        print("Prepared manifest. Use --sync to initialize and download sources.")

if __name__ == "__main__":
    main()

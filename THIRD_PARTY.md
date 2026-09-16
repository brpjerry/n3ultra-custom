# Third-party components

The root MIT license covers original project code only. Retain all existing third-party copyright and license notices; it does not relicense upstream software, firmware, signing certificates or artwork.

| Component | Origin and terms |
| --- | --- |
| Android / PHH v313 | [PHH Treble](https://github.com/phhusson/treble_experimentations), [Android source](https://android.googlesource.com/). Immutable project revisions are in `upstream/phh-v313.xml`. Android components retain their individual Apache-2.0, BSD and other notices. |
| Stock kernel, vendor and stock 1.40 images | Cayin N3 Ultra firmware. Retained binary dependencies are outside the source repository. The vendor kernel source is not supplied by this project. |
| Public test signing identities | AOSP `platform`, `verity` and `testkey` identities. Compatibility test keys are publicly known; they are not personal signing secrets. |
| BusyBox in Magisk 30.7 | [Magisk](https://github.com/topjohnwu/Magisk) and its pinned BusyBox source dependency. Only the recovery utility binary and isolated host-test binary are used by the installer build. Retain applicable GPL source and notices with binary redistribution. |
| Gramophone 1.1.2 | [Gramophone](https://github.com/FoedusProgramme/Gramophone), GPL-3.0, source revision `31bc80024e1cafa18511774ca4d230f292f57b77`. The accompanying source archive includes recursive dependencies, license texts and dependency attribution. |
| Google applications in the compatibility image | Proprietary binary packages with their original signatures. They are not covered by the project license or rebuilt from this source. |
| Equalizer icon | FastPEQ artwork, MIT. The original artwork and license are in `tools/n3-equalizer/artwork/`. |
| Optional Equalizer APO reference tests | GPL reference files are fetched separately and compiled only into a host comparison executable. They are not included in the ROM DSP library. |

The firmware and input archives include third-party binaries. Keep the corresponding license and source materials alongside them; the public repository alone is not a complete third-party source distribution.

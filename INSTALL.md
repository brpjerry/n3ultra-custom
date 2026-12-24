# Installation and stock restoration

These packages are for the **Cayin N3 Ultra with stock 1.40 firmware**, not other Cayin models. Use the matching first-install, update or restore package. Keep the original ZIP on a FAT32 microSD card, charge above 50%, and leave power connected throughout installation.

## Stock firmware → Android 11

1. Back up files from internal storage. This operation removes internal apps, settings and files. The microSD card is preserved.
2. Copy the `first-install` ZIP to microSD.
3. Open the stock firmware's **Settings → firmware updater → Local update**, select the ZIP and accept the stock updater's confirmation.
4. Leave the player connected. It enters recovery, installs and reboots automatically. Wait for Android's home/setup screen.

No bootloader unlocking, computer connection or manual recovery navigation is required for this normal path. The stock app retains its own confirmation; the ZIP adds no installation prompt.

## Update Android 11

Open **Settings → System update → Choose firmware ZIP**. Select the compatible `update` ZIP and wait for verification, then choose **Restart and install**. Keep at least 1 GB free internally. Apps, files and settings are preserved.

If Android offers more than one System update handler, choose the firmware updater with **Choose firmware ZIP**.

## USB file transfer

Unlock the player, open the USB notification and select **File transfer**. The player appears as an MTP portable device with internal shared storage and microSD, rather than as a USB mass-storage disk. Use **Default USB configuration** in Developer options to select file transfer automatically on future connections.

The ROM gives the system MTP/media service all-files access and a writable view of microSD. This compatibility fix is limited to that system UID; ordinary applications retain their existing storage access.

## Android 11 → stock firmware

Back up internal files first. Open **Settings → System update → Choose firmware ZIP**, select the paired `restore` ZIP, wait for verification, then choose **Restart and restore**. It installs stock 1.40 and **erases internal storage**: every restore removes internal apps, settings and files. The microSD card and stock bootloader are retained. Wait for the stock home/setup screen.

Older restore ZIPs that do not support internal staging are rejected by the app. Use the matching restore ZIP supplied with the release.

## Recovery retry

If installation fails, keep the exact original ZIP and the error text. **Do not wipe data or cache** until an installation or restore has completed. The cache holds the record of the unfinished installation, and the original ZIP needs it to continue on half-written firmware. Wiping data in recovery normally clears the cache too, and neither wipe repairs the firmware.

1. Power off. Hold **Power + Next Track**, releasing at the logo.
2. At **No command**, hold Power and turn the dial up one click.
3. Choose **Apply update from SD card**, then the original ZIP. Validation and installation start automatically.
4. After verified completion, choose **Reboot system now** if recovery remains on screen.

A successfully completed first-install retry does not reset internal storage again. If an interrupted first installation or restore erased its internal ZIP copy, retry the original microSD ZIP. First-install and update ZIPs refuse firmware they do not support, and while the cache holds the record of an unfinished installation, every one but the original is refused.

### What still helps after an interrupted installation

- **You have the original ZIP and the cache was not wiped:** retry the original ZIP. An interrupted update still keeps internal storage.
- **Only the cache was wiped, during an update or first installation:** try the original ZIP first. On half-written firmware it stops with "This package does not support the installed firmware" and changes nothing. If the interruption came before or after the firmware itself was written, an update still works and keeps internal storage. A first-install ZIP only works on stock firmware, and erases internal storage.
- **The original ZIP is gone or stops with that message, or data was wiped:** choose a `restore` ZIP from this release or a later one in step 3. It installs stock 1.40 over whatever system is on the player, also a half-written one, and **erases internal storage**, also when the unfinished installation was an update.
- **The restore was interrupted too:** choose the same restore ZIP again, or another one from this release or a later one, also after a wipe.

If a ZIP stops with another message, such as a low battery, fix that and retry the same ZIP first.

The restore ZIP skips only the check for known firmware. It still needs a battery of at least 50%, an undamaged ZIP, and the player's original vendor firmware, recovery and bootloader. Older restore ZIPs refuse half-written firmware, some of them only after the cache was wiped. They can have the same file name, so compare yours with the `SHA256SUMS` of this release.

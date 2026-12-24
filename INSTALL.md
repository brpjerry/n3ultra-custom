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

Back up internal files first. Open **Settings → System update → Choose firmware ZIP**, select the paired `restore` ZIP, wait for verification, then choose **Restart and restore**. It installs stock 1.40 and resets internal storage. The microSD and stock bootloader are retained. Wait for the stock home/setup screen.

Older restore ZIPs that do not support internal staging are rejected by the app. Use the matching restore ZIP supplied with the release.

## Recovery retry

If installation fails, keep the exact original ZIP and the error text. Do not clear cache midway through an installation.

1. Power off. Hold **Power + Next Track**, releasing at the logo.
2. At **No command**, hold Power and turn the dial up one click.
3. Choose **Apply update from SD card**, then the original ZIP. Validation and installation start automatically.
4. After verified completion, choose **Reboot system now** if recovery remains on screen.

A successfully completed first-install retry does not reset internal storage again. If an interrupted first installation or restore erased its internal ZIP copy, retry the original microSD ZIP. The installer refuses unsupported baselines, and while an installation is incomplete it refuses every other first-install or update ZIP.

If you no longer have the original ZIP, choose a `restore` ZIP from this release or a later one in step 3 instead. It replaces the unfinished installation with stock 1.40, whichever version was being installed, and **erases internal storage**, also when the unfinished installation was an update. If the restore is interrupted too, retry it with the same restore ZIP or another one; first-install and update ZIPs are refused until a restore has completed.

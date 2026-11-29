# Desktop updater 0.2.15

GM1S ten-cell LUT support and the macOS AHX / Windows UPD workflows are
owner-tested, including one-click WinUSB setup. GM1/GM5 LUT targets retain
0.2.14 behavior. The ? Help button opens the repository and all project credits.
See [current app status and recovery/format instructions](../docs/gm-backup-app-test.md)
and [Windows driver setup](../docs/windows-winusb.md). Keep a full same-body
backup before modifications. New automated tests were skipped as requested.

The implementation and build instructions below also describe earlier releases.

# Lumix Firmware Updater

## Current release0.2.14 — GM1 Opacity cache

The owner requested publication of the GM1 cache fix with credit to
[ShawnMayer](https://github.com/ShawnMayer/gm1-lut-opacity-cache).
It restores Opacity with the exact tested cached target. GM5 retains its
previously released implementation; its failing cache experiment is excluded.
[Credits and usage notice](../CREDITS.md). Older version sections below are
historical; current public instructions accompany
[the0.2.14 release](https://github.com/flickering-star/lumix-firmware-research/releases/tag/updater-v0.2.14).

## 0.2.13 — reviewed GM1 internal 0111 profile

GM1 internal `0111` is now recognized using the owner's complete32MiB backup.
Its service code and ROM data have small relocations: the dispatcher is at
`40369f78`, the key record at `405ab478`, and the ROM-policy initializer at
`405c5b58`. The one temporary RAM-policy address remains `70903814`. The app
uses separate complete-page fingerprints and revision-specific ROM/key offsets;
the revision/build bypass remains removed.

**Existing stable and LUT patch payloads are unchanged.** The app still reads
the same official GM1 1.1 BIN, constructs the reviewed `0110`-based components
and installs those as an SD update. It does not apply `0110` patch offsets to
the relocated installed `0111` image. Displayed firmware remains1.1; this path
changes the internal program revision from `0111` to `0110`. Stock Program
Restore separately reproduces the reviewed `0111` program components for a
camera initially detected with that profile. Settings/calibration are excluded.

Validation includes all32,768 backup block hashes, exact host profile/refusal
checks, original `0111` service-code read/store/ACK execution and complete
package encode/decode comparisons. Physical installation on this body has not
been tested. See the [GM1 profile review](../docs/gm1-0111-updater-profile.md).

## 0.2.12 — strict profiles and recovery backups

The revision/build skip has been removed. Patching requires the exact reviewed
GM1 internal `0110`/`0111` or GM5 internal `0110`/`0111` profile. Displayed firmware
"1.1" is not an internal build identifier. A dispatcher mismatch means required
code was not recognized at its expected address; it does not identify the cause
or establish that every possible patch is incompatible. The retained GM5 `0111`
reference passes the exact profile checks. GM1 `0111` support was added in0.2.13.

**Data backup / Resume** saves a complete camera backup for later recovery if
something goes wrong. It is available on the Camera tab even if firmware
inspection fails. It reads the entire mapped 32 MiB flash window, addresses
`40000000–41ffffff`, using fixed 1 KiB read requests. It does not change the
camera or enable updates. Choose an empty folder for a new backup, or the same
folder to resume. Verified blocks are flushed before their durable checkpoints;
resume checks local block hashes, camera identity and three source anchors.
Corrupt saved data or changed anchors are refused. Pause and window close save
the current block; a disconnect leaves the completed blocks available to resume.

Before starting in service mode, use normal camera mode and set
**MENU/SET → Setup (wrench) → Economy → Sleep Mode → OFF**. Then reconnect in
service mode. See Panasonic's [GM1 advanced manual, page 49](https://help.na.panasonic.com/wp-content/uploads/2023/02/DMCGM1_VQT5D68_ENG.pdf)
and [GM5 advanced manual, page 69](https://www.panasonic.com/content/dam/Panasonic/support_manual/Digital_Still_Camera/English/DMC-GM5_Operating_Instructions_for_advanced_features.pdf).
The app displays these instructions without changing the setting. Keep the
computer awake and use stable camera power. The copy can take an hour or more.

The completed file is `flash32m.bin`, exactly 33,554,432 bytes, with a final
disk-read verification, SHA-256 and report. Partial copies use
`flash32m.bin.part`; keep the whole folder for resume. This is a sequential
mapped-flash copy. Its intended recovery route is conversion to the camera's
AHX format; conversion and physical restoration have not yet been validated.
The raw backup is not directly installable as an update BIN or AHX file. It can
include camera-specific settings, calibration and identity data; keep it private.
The owner's GM1 `0111` backup is complete and all32,768 saved block hashes have
been checked. The app's firmware patch choices are unchanged.

## Previous release 0.2.10

After an unrecognized revision or build error, hold **Read camera** for five
seconds to check layout compatibility instead of matching the installed build.
Normal clicks retain the complete-page checks. The override ignores header
metadata and unrelated page contents. It checks the service dispatcher,
memory-read and direct halfword-write paths, the ROM-to-RAM policy mapping and
the updater's use of that flag. Key, policy-value and service-mode validation
still apply, and Enable repeats the compatibility check before the fixed RAM
write. A moved required address or changed required code path is refused.

The preparation report records layout-only verification separately from an
identified build. Prepared firmware and stock restore use the reviewed source
profile shown in that report; an unrecognized installed build is not reproduced
by stock restore. GM1S remains unsupported. Offline controls cover three real
firmware inputs and deliberate compatible/incompatible changes; they do not
establish a physical result on an unrecognized camera build.

[Mac and Windows downloads](https://github.com/flickering-star/lumix-firmware-research/releases/tag/updater-v0.2.10).

**All original project code was written by a chatbot. Flashing Panasonic
cameras is risky because recovery options are limited. No independent GM1/GM5
recovery procedure is validated; a bad update can leave a camera unusable.**

Desktop application for preparing an SD firmware update. The previous0.2.4
apps are published with a GM1 opacity performance warning. The new0.2.5 apps
remain local candidates until the owner tests them.

## Development version 0.2.5

GM1 LUTs now always apply at100% with no adjustment rows. All opacity-only
hooks, settings handlers, numeric/scale drawing and blending are removed.
The owner found the no-opacity firmware usable, though slightly slower than
native styles. The new build also prevents button/touch navigation into an
invisible adjustment row. GM5 keeps its existing opacity control.

**Enable this update** remains available after each attempt. If the camera
sleeps, restarts or disconnects before installation, reconnect service USB and
use the same button again. The prepared firmware stays available; each attempt
rechecks the saved file and connected camera before any flag write. The button
is disabled while an operation is running. Disconnect USB before pressing
Playback to check for the update on the camera.

The new source adds **DMC-GM1 firmware 1.1/internal 0110**, alongside GM5
official 0110/factory 0111, with separate complete-page guards, encryption-key
locations, RAM policy addresses, component geometry and output filenames.
An identical USB product ID never establishes model compatibility.

Both model catalogs include language/update-access patches, experimental
LUTs with FAT32 import, and a stock-component restore. The exFAT overlays are
withdrawn. A separate
experimental option removes the reviewed regional 1,799-second recording policy
and selects the original longer fallback for a separate format-dependent cap.
It does not remove card-capacity, filesystem, encoder or thermal safeguards;
physical long-recording/file-segmentation testing is outstanding.

GM1's language patch exposes its existing 16-language list. Both LUT targets
restore their internal saved cells at startup without scanning the SD card.
Both LUT updates stop before their saved-bank sectors, preserving imported
cells and GM5 opacity. GM1 ignores the former saved opacity bytes and applies
full-strength tables. GM1 uses the native pool10 backing and the corrected
dispatcher/producer stack frames. GM5 retains its owner-tested adjacent-manager
build. Neither model changes settings/calibration components or installs an
independent recovery loader. The unfinished 65:24 work is excluded.

The0.2.5 desktop packages remain local test candidates. The published0.2.4
apps retain the GM1 opacity path with severe reported menu/control delays;
see its performance warning before using that older release. The owner found
the new no-opacity GM1 firmware usable, with slightly lower performance than
native styles. Transient colored vertical lines after Import/No LUT remain
an unresolved limitation. The GM5 LUT target was tested with video recording
and subsequent Library/Playback operation. Long-session and complete recording
format coverage remain incomplete. Use `GM1__V11.bin` for GM1 or `GM5__V11.bin`
for GM5, as selected by the app. Official BIN/ZIP input is model-specific and
hash checked; when download fails, select the matching official local file.

The Mac build runs frozen codec/library/TLS/catalog and GUI checks.
The Windows EXE candidate uses the owner-tested 0.1.1 Windows
bootloader, Python 3.12.3 runtime and native libraries, with matching 3.12.3
application bytecode and the same patch catalogs as Mac. Its independent
archive/PE/source audit is separate from Windows runtime testing; these new
Windows packages have not yet been launched on Windows. The original 0.1.1 owner
test does not validate new code. Nothing in this development section is a new
public GitHub release.

## Previous release0.2.4 — GM1 performance warning

- [Mac and Windows archives, checksums and warning](https://github.com/flickering-star/lumix-firmware-research/releases/tag/updater-v0.2.4)

This previous release includes GM1 Opacity. The owner reports severe delays
with that path. The upcoming0.2.5 removes opacity for GM1 and will be released
only after owner testing. GM5 retains opacity and its tested firmware target.

## Original GM5-only version 0.1.1

- [macOS Apple Silicon](https://github.com/flickering-star/lumix-firmware-research/releases/download/updater-v0.1.1/Lumix-Firmware-Updater-darwin-arm64.zip)
- [Windows x64](https://github.com/flickering-star/lumix-firmware-research/releases/download/updater-v0.1.1/Lumix-Firmware-Updater-win32-x86_64.zip)
- [Checksums and release notes](https://github.com/flickering-star/lumix-firmware-research/releases/tag/updater-v0.1.1)

The owner reports successful update workflows with both desktop versions on
Japanese and global GM5 models. The files published here are the exact version
0.1.1 archives supplied for those tests. See the
[validation and owner-test record](../evidence/lumix-updater-0.1.1.json).

Version 0.1.1 adds the official `0110` profile. Two owner-connected GM5 bodies,
one Japanese and one global, matched all six checked ROM pages of that official
build. Their key and update-policy addresses match the first research camera.
The previous app supported only `0111` and incorrectly refused these cameras.
Each revision has its own complete-page checks; unsupported or mixed builds
still fail without a camera write.

The app reads the connected service camera, validates the firmware profile,
recovers its update encryption key in memory and checks the ROM/RAM update
policy. It downloads the pinned official update or accepts an official BIN/ZIP
whose SHA-256 matches. It prepares the chosen update and a separate stock
program restore, with checksums and installation instructions.

Stable and LUT patches use the reviewed `0111` program components. Starting
from `0110` changes the internal program revision to `0111`; the displayed
firmware version stays 1.1. The separate stock restore prepared in that session
matches the detected starting profile (`0110` or `0111`). Keep that folder if
you want to return to the exact starting build; a later inspection identifies
the currently installed profile.

Choices are language unlock with permanent custom-update access, experimental
LUTs, and stock program restore. The LUT choice is currently the `fa17315e`
memory-allocation test. It has passed offline checks, and the owner confirmed
LUT video recording plus Library/Playback afterward. Recording-format and
long-session coverage remains incomplete. Detailed limitations are displayed
with the prepared update.

The app guides copying `GM5__V11.bin` to a camera-formatted card and inserting
it while the camera is off. If the ROM policy is stock, reconnecting service
USB allows one checked temporary RAM flag change. The owner then unplugs USB
and performs the update through Playback. An already modified ROM needs no
temporary change. The app does not select Yes or program camera flash over USB.

Stock restore reinstates the original language lock and signed-update policy
and clears saved experimental LUTs. It preserves camera settings/calibration
components. Reset the camera settings while patched firmware is still running,
before installing the stock restore. It requires the ordinary updater and is
not independent recovery.

## Desktop packages

The macOS package is a standalone `.app` in a ZIP. The Windows package is a
standalone application folder in a ZIP; extract the entire folder before
running its EXE. End users need neither Python nor a compiler.

Use an awake camera in service mode. Windows requires WinUSB on the exact
camera service interface (`04DA:2370`). Local0.2.15-test3 candidates add a
**Windows USB driver setup…** button with an external Zadig launcher and
[installation instructions](../docs/windows-winusb.md). The updater itself
runs without administrator access. The first
inspection only reads camera memory. A camera profile is rechecked after
reconnection before the temporary policy change.

Local0.2.15-test4 adds **Install WinUSB**, which installs for the connected GM
through a separate elevated helper. Its new runtime path has not been tested
on Windows. Touchpad scrolling now reaches the Firmware page through child
controls; text panes also receive wheel events. See the
[current local build notes](../docs/gm-backup-app-test.md).

## Using the app

1. Extract the Mac app or the entire Windows application folder, then open it.
   Keep the Windows `_internal` directory beside the EXE. End users do not need
   Python or a compiler.
2. Connect an awake supported GM1/GM5 through service USB and choose **Read camera**. Select
   the stable language/update-access patch, experimental LUTs, or stock restore.
3. Prepare the update in a new folder. The app downloads the pinned official
   firmware; if unavailable, supply the matching official GM1/GM5 1.1 BIN/ZIP. Other hashes
   are refused. Keep the prepared folder and its separate `stock-restore` copy.
4. Copy the model-specific `GM1__V11.bin` or `GM5__V11.bin` to the root of a camera-formatted SD card. Select Standard
   on the camera, switch it **off**, and insert the card. Use a fully charged
   battery.
5. Follow the app's instructions. A stock camera needs service USB and
   **Enable this update** after inserting the card. Then unplug USB while
   keeping the camera awake and powered on. A compatible patched camera needs
   no temporary RAM change.
6. Press Playback and confirm installation on the camera. Keep power stable
   until it finishes and follow the camera's restart instruction.

The app relies on an already available service interface. See the
[GM5 USB research](../docs/gm5-flashing.md) and
[manual reproduction guide](../docs/gm5-reproduction.md) for the underlying
checks and limitations. These downloads cover Apple Silicon and Windows x64;
no Intel Mac build is provided. The Mac app has a local ad-hoc signature rather
than Apple notarization; the Windows app is not code-signed.

Packages contain the application, native libraries and bounded patch deltas.
They contain no full Panasonic firmware, camera backup, or camera encryption
key. Official input and reconstructed components are checked locally.

## Building

Build on the target OS with 64-bit Python 3.11 or newer, Tk, the dependencies
in `requirements-updater.txt`, and a C compiler. macOS uses clang; Windows uses
the Visual Studio x64 Native Tools prompt or 64-bit MinGW. The checked-in
`lumix_updater/patches` directory contains the same catalog and seven bounded
deltas as the tested apps. No complete firmware or camera key is included.

```sh
python -m pip install -r apps/requirements-updater.txt
python -m unittest tests.test_lumix_updater tests.test_lumix_updater_release -v
python tools/lumix_updater_bundle.py --assets apps/lumix_updater/patches --out /private/new-updater-build
```

On Windows, use a new Windows output path instead of `/private/...`, and run
the build in an interactive desktop session. The frozen GUI check must be
able to create real windows. Alternatively, `tools/lumix_updater_windows_kit.py`
can package a minimal build kit with its PowerShell build script. Tested
build environments used Python 3.14/Tk 9 on macOS and Python 3.12/Tk 8.6 on
Windows. Rebuilt binaries are not expected to have identical archive hashes.

The bundler runs the frozen codec, patch-hash, libusb-loading and TLS-root
self-tests, then opens the actual GUI for a layout smoke check. None of these
checks opens a camera or verifies the physical USB workflow. Native firmware
output verification and explicit fixture-camera workflow controls are separate
tools in the repository. The supplied
[portable workflow probe](../tools/lumix_updater_workflow_probe.py) needs private
firmware fixtures and accepts their paths explicitly. It uses a declared fake
camera peer; its memory operations are not physical USB measurements.

This is an unmaintained reference archive. Contributions and support requests
are not accepted; see the [archive policy](../CONTRIBUTING.md).

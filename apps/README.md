# Desktop updater source

The public app is [0.2.19](https://github.com/flickering-star/lumix-firmware-research/releases/tag/updater-v0.2.19),
for reviewed GM1, GM1S, GM5 and GX9/GX7MK3 layouts. Read the [app guide](../docs/guides/desktop-app.md)
for compatibility, backup, driver and installation instructions. GX9 firmware 1.5 offers an SD plugin (recommended) and baked LUTs. GM5 includes the owner-confirmed native pool10 recording-stop fix.
Patch checkboxes automatically include required features. GM5 also offers the
confirmed 65:24 recipe, which includes LUT support. LUT-only targets are unchanged.

**AI slop warning:** all original project code was written by a chatbot.
Flashing can leave a camera unusable. Keep a complete same-body backup before
modifying it; [recovery has limits](../docs/guides/backup-recovery.md).

## Source layout

| Path | Responsibility |
| --- | --- |
| `lumix_updater/gui.py` | Desktop controls and worker dispatch |
| `lumix_updater/camera.py`, `protocol.py`, `usb.py` | Reviewed profiles and service transport |
| `lumix_updater/firmware.py` | Catalog checks, patch application and component packaging |
| `lumix_updater/selection.py` | Checkbox dependencies and complete firmware recipe selection |
| `lumix_updater/backup_firmware.py` | Full GM flash backup and resume checkpoints |
| `lumix_updater/formats.py`, `preservation.py` | Output format and body-data preservation rules |
| `lumix_updater/windows_driver.py`, `driver/` | Separate elevated WinUSB helper |
| `lumix_updater/patches/` | Hash-pinned catalogs and binary deltas, not whole firmware |

[Build instructions](../docs/development/setup.md) use `tools/run.py` so the
builder's native-code paths and existing tests retain their expected layout.
Build on the target operating system. Do not treat a successful package build
as camera validation or publish a new app before its owner test.

[Credits and upstream terms](../CREDITS.md) are also available through **? Help**
in the app.

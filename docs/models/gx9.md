# GX9 / Japanese GX7MK3

The app targets firmware 1.5 only. Japanese GX7MK3 and global GX9
use the same retained 1.5 payload, with different normal Playback filenames:
`GX7M3V15.bin` and `GX9__V15.bin`. Both startup paths use `MC282.upd`.
Japanese GX7MK3 startup UPD is owner-confirmed with **Q.MENU + UP +
Playback + AF/AE LOCK while powering on**. Global GX9 activation remains
independently unconfirmed.

## Update policy and components

Modified updates use policy **1**, opposite to GM. The live service address is
`83f1801a`, corresponding to `eep_fix + 1801a` and `program + 9801a`.
Both program shadow and stored fixed bank matter: native bank loading can
replace a program-only edit. The ordinary updater's native identity-preservation
rules remain necessary. See [authentication](../reference/firmware/authentication.md).

The official package has 36 directory records, 35 nonempty. It explicitly
includes `loader1`, `loader2`, `loader3`, postboot components, Linux components
and EEPROM/default banks. The GM raw-NOR/AHX layout is not a GX9 profile.
No GX9 AHX route is established.

## Architecture and feature scope

GX9 has separate RTOS camera firmware and Linux components. The camera UI and
imaging control are not simply a Linux application. The recovered Linux device
tree exposes CPU3 and a 47 MiB region; that does not identify every RTOS task/core.

- **10-cell LUT library (baked or SD plugin):** Baked and SD-plugin LUT deliveries
  share an implementation and differ in storage policy (internal `B:` vs SD-only
  `GX9V15.PLG`). SD plugin delivery is recommended. Updater 0.2.22 fixes the
  resident SD plugin loader by moving its `TASK1_STARTUP` hook from `0x03f78e2c`
  (before `PMIC_INIT` `0x0420111a` at `0x03f78e90`, where the SD power/voltage
  rail was still uninitialized on normal boot) to `0x03f78ed6` (`bl 0x04094428`),
  adding a 30 ms `DRIVE_PREP` retry for slow/large SDXC cards and an idempotent
  non-clearing `postboot1` wait (`0x0407e49c(2, 0xffffffff)`) before entering
  the plugin while keeping the `GX9V15.PLG` ABI unchanged. SD plugin LUT loading
  is owner-confirmed on Japanese DC-GX7MK3 (see
  [gx9-plugin-loader-v2-verification-0.2.22.json](../../research/evidence/firmware/gx9-plugin-loader-v2-verification-0.2.22.json)).
  Switching profiles can briefly pause live view.
- **Persistent policy-patch version-check bypass:** Updater 0.2.21 disables
  Stage 1 (`0x03f6d9de`) and Stage 2 (`0x040157a2`) version/build-ID rejection in
  every non-restore recipe so unmodified official `GX9__V15.bin` / `GX7M3V15.bin`
  can be flashed directly once patched (first-flash USB RAM unlock stays policy-only;
  see [version-check.md](../reference/firmware/version-check.md)).
- **Dual I.S. 2 (Experimental):** Updater 0.2.21 includes an opt-in **Experimental**
  checkbox applying a 1-byte change in `body_mode_getter` (`0x041c415a`: `1 → 2`),
  combinable with stock Policy 1, baked LUTs, or the SD plugin loader (`GX9V15.PLG`).
  It enables native gyro/accelerometer Dual I.S. 2 lens negotiation (`0xe0fd`/`0x81ee`,
  dynamic `0..200` weight sharing, and stock UI `DUAL2` icon) without G9's
  image-sensor motion estimation. Stabilization performance and long-exposure still
  behavior remain under evaluation.

[Formats](../guides/update-formats.md) · [USB](../guides/usb-protocol.md) ·
[Stabilization](../guides/stabilization.md) · [Official 1.5 page](https://av.jpn.support.panasonic.com/support/global/cs/dsc/download/fts/dl/gx9.html)

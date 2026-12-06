# GX9 / Japanese GX7MK3

The app targets firmware 1.5 only. Japanese GX7MK3 and global GX9
use the same retained 1.5 payload, with different normal Playback filenames:
`GX7M3V15.bin` and `GX9__V15.bin`. Both startup paths use `MC282.upd`.
Japanese GX7MK3 startup UPD is owner-confirmed with Playback +
AF/AE LOCK + UP while powering on. Global GX9 activation remains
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

Baked and SD-plugin LUT candidates share an implementation and differ in
storage policy. Updater 0.2.16 includes both; the SD plugin is recommended. Baked Quick Menu
switching can flicker on LCD and viewfinder for imported and stock styles, and both deliveries can
intermittently fail to activate after a power cycle. No full camera/LCD emulator or validated
Dual I.S. 2 upgrade is available.

[Formats](../guides/update-formats.md) · [USB](../guides/usb-protocol.md) ·
[Stabilization](../guides/stabilization.md) · [Official 1.5 page](https://av.jpn.support.panasonic.com/support/global/cs/dsc/download/fts/dl/gx9.html)

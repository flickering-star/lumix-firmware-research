# LumiMod references applied to GX9 1.5

Both projects help. The inspected revisions are pinned so the findings do not
depend on a moving GitHub branch:

- [S5 emulator at974416e4](https://github.com/LumiMod/s5-emulator/tree/974416e4f118ac3fdae8f1a0e3120429f13cfada).
- [S5 firmware at49991333](https://github.com/LumiMod/lumix-s5-v29-firmware/tree/49991333379384b23f5d583580f3484ab2ca7ddb).

The selected source files were read from those exact Git blobs. Their build
scripts, firmware packages, USB tools and camera procedures were not run.
LumiMod is credited as the source of these references; GX9 addresses and
original instruction evidence below come from our pinned1.5 components.

## Emulator

The useful parts include four actual Cortex-A7 CPU instances, coherent modeled
RAM views, a GIC/timer/serial/RTC framework, and an EGL/OpenVG software driver.
The project records an original startup dialog drawn through firmware calls.
It also documents incomplete full-camera startup, capture, GPU/ISP and unknown
coprocessors. Some display runs use explicit HLE and test interrupts; the
software renderer is not a GPU hardware model. These distinctions matter when
deciding what can be reused as evidence of camera behavior.

The renderer separates drawing from S5 address bindings. That is useful for
GX9, but importing S5 function addresses, RAM capacities, reset values or
unknown-MMIO defaults would not establish a GX9 board model.

The [GX9 comparison tool](../tools/gx9_lumimod_reference_map.py) recovered all
**126 matching named graphics exports** from GX9's own original name/function
pairs. It also resolves each pair's runtime location through the original
scatter record, rather than adding an assumed model-wide address delta.

| Named API | GX9 1.5 Thumb entry |
| --- | --- |
| `eglGetDisplay` | `0x047f6d9d` |
| `eglChooseConfig` | `0x047f73c7` |
| `eglSwapBuffers` | `0x047f9ce7` |
| `eglQueryFrameDMP` | `0x047fa36f` |
| `vgDrawPathDataDMP` | `0x048d5581` |
| `vgCreateImageStandardDataDMP` | `0x048d568f` |

This supplies real GX9 entry points for later renderer integration, not a
completed GX9 LCD/menu emulator. Core VG names inferred in the S5 project are
kept separate:16-byte cross-model prefix matches are often ambiguous, so the
tool records candidates and does not install them as automatic bindings.
The complete GX9 caller ABI, surface setup, image layout and original UI
startup still need to be connected.

## Plugin loader

LumiMod's resident S5 loader uses native path/open/read/close APIs, checks a
small module header and CRC, synchronizes caches, then invokes an SD module.
Its UI hooks and callback table serve a later, already-running camera system.
They cannot be used as a GX9 post-updater hook without GX9-specific work.
Its address constants, file format and module state are S5-specific.

The file-API approach has now been applied in an independently authored
[GX9 native-file loader](../research/gx9_native_plugin_loader.c), using our
existing `GX9SD001` plugin format and [minimal API](../research/gx9_sd_plugin.h).
It compiles to **1,316bytes** of Thumb code, with no text relocations, globals
or external string pool. This replaces the need to put the3,352-byte FAT
plugin profile and separate PIO/ownership code in permanent firmware, provided
the native filesystem is available at the chosen hook.

The current [fixed resident integration](gx9-plugin-resident.md) combines
preparation, loading and release in1,130 bytes, with156 bytes of hook/cache
support: **1,286 bytes total**, 102 bytes above the inspected S5 manifest.
The earlier compact prototype was1,184 bytes; it omitted release of the media
preparation it owned. The current version releases only that preparation after
a returning plugin or load failure and leaves an already-ready drive alone.
It removes general-purpose runtime configuration checks by fixing and checking
the layout at build time. SD-file bounds, exact reads, CRC and close/cache
ordering remain checked at runtime. The C above is the earlier configurable
component, rather than the preferred permanent implementation.

The native1.5 bindings are:

| Operation | Entry | Relevant contract |
| --- | --- | --- |
| Parse path | `0x040ebb49` | Produces native drive pointer, relative path and index |
| Open | `0x0409a0a5` | Existing/read-only flags `0x0401` |
| Read | `0x03fef621` | Status return separate from byte count; second output word is count |
| Close | `0x04098137` | Zero flags |

The original path parser ran for uppercase/lowercase driveA, driveB and a
rejected invalid drive:4cases/106instructions. The loader itself uses onlyA.
The native read implementation can report normal EOF detail `0xa006` after
delivering all requested final bytes; exact count and successful return are
still required. No create, truncate, append or write API is exposed.

Eleven joined native cases execute **119,979instructions**. The original GX9
path parser, new loader and actual460-byte policy-toggle plugin execute in
one CPU. Both policy directions, absence, bad CRC/kind/reserved fields,
short header/payload, read/close errors and overlapping context pass. File
handles close before plugin entry, and firmware metadata neighbors, image
guards and ARM return registers are checked.

File open/read/close and cache callbacks are **explicit models** in that run.
It does not prove real early card mounting or DMA/cache coherence. Proven
camera memory ownership and the cold mount/file-read path are still required
before a camera test. Native cache callbacks and the normal-startup policy
bank-load order have since been bound in the [resident integration](gx9-plugin-resident.md).
A separate422-byte GX9 native adapter
and44-byte post-UPD wrapper are now implemented; five bounded cases exercise
the original readiness paths and absent-card call preservation. The mount
cases stop before the real mount routine without supplying success. See
[startup integration](gx9-sd-boot.md#native-startup-binding-and-hook).
The original GX9 timer constructor and scheduler now also execute through a
real timed-sleep timeout and task resume in bounded fixtures; see
[native timers](gx9-native-timers.md). The S5 reference does not supply those
GX9 addresses or prove GX9 card readiness. No installable image was produced.

Evidence: [reference comparison](../evidence/gx9-lumimod-reference.json),
[native-file loader](../evidence/gx9-native-plugin-loader.json),
[native startup binding](../evidence/gx9-plugin-platform.json).

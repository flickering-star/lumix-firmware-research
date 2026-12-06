# Emulation scope

The emulators are offline execution harnesses for selected native paths.
They do not boot an accurately modeled complete camera, generate a complete
LCD view or prove recovery after an arbitrary damaged update.

| Area | Available controls | Missing or bounded |
| --- | --- | --- |
| MN103/AM33 | GNU decoder/simulator adapter, instruction-boundary hooks, selected RTOS paths | Board timing, devices and full task interactions |
| GM NOR | x16 command subset, read/write aliases, error/power-interruption injection | Independent physical flash validation |
| ARM/graphics | Selected workers, event/IPC paths, OpenVG/software rendering | Complete display, live-view and cross-core hardware |
| GX9 Xtensa | Decoder, window/exception and selected memory/cache controls | Full peer firmware and stabilization hardware |

The GNU simulator adapter and linked simulator are GPL-3.0-or-later; its
[COPYING](../../research/scripts/emulation/mn103_simulator/COPYING) and build
source must accompany applicable redistribution. Upstream GNU files and native
binaries are fetched/built into ignored `work/`, not bundled camera firmware.

## Entry points

List the [emulation tools](../../research/scripts/emulation), then inspect help:

```sh
python3 tools/run.py --list --category emulation
python3 tools/run.py gm5_emulator --help
python3 tools/run.py gm5_arm_emulator --help
```

Native builds use the same launcher, for example
`python3 tools/run.py mn103_simulator/build`. Building can download verified
upstream source; it is separate from running firmware scenarios. Choose the
exact image hashes, mapped regions and explicit abstractions recorded in the
[receipts](../../research/evidence/emulation).

## References actually used

[gavenomix/lumix-gx8-emulator](https://github.com/gavenomix/lumix-gx8-emulator)
supplied the OpenVG software renderer used for partial GM5 UI previews. It
helped expose label/font problems, but did not supply a complete GM5 LCD model.
[LumiMod's S5 projects](../../CREDITS.md) informed GX9 graphics-export and plugin
loader mapping; the S5 renderer is not integrated as a working GX9 emulator.
Olympus projects supplied instruction-extension and architecture comparisons,
not transferable GM board bindings. See [credits](../../CREDITS.md) for exact
repositories and revisions.

# Credits

The GM1 LUT Opacity blend cache is by **ShawnMayer**:
[gm1-lut-opacity-cache](https://github.com/ShawnMayer/gm1-lut-opacity-cache),
commit `52b4b23e93446d36e2024f3b4f59d39724aa55b6`.

Their 209-byte add-on caches unchanged blended tables, restoring practical GM1
Opacity adjustment. It is integrated into the GM1 LUT option in updater 0.2.14.
The original add-on assembly and recipe are retained in
[GM1 opacity-cache sources](research/code/patches/gm1-luts/opacity-cache).
The GM5 experiment is excluded; its released LUT implementation is unchanged.

Upstream usage notice for ShawnMayer's add-on, preserved verbatim:

> This add-on: personal, non-commercial use only. Check rights with the upstream
> author and Panasonic before any commercial use or redistribution of builds.

**gavenomix**, [lumix-gx8-emulator](https://github.com/gavenomix/lumix-gx8-emulator),
commit `78bb821a3c7120c05a84668977a6c2d3629ed5e5`, supplied the software
OpenVG renderer used in our GM5 functional Quick Menu and picture-size previews.
That integration helped expose missing label drawing and font measurements.
It produces partial UI previews; complete LCD/live-view emulation remains
unfinished. See the [display research](docs/development/emulation.md).

**LumiMod**, [s5-emulator](https://github.com/LumiMod/s5-emulator) at
`974416e4f118ac3fdae8f1a0e3120429f13cfada` and
[lumix-s5-v29-firmware](https://github.com/LumiMod/lumix-s5-v29-firmware) at
`49991333379384b23f5d583580f3484ab2ca7ddb`, provided references for the GX9
graphics export mapping and native-file plugin loader. GX9 bindings were
recovered independently; the S5 renderer has not been integrated as a working
GX9 LCD emulator. See the [reference integration](docs/development/emulation.md).

**LumiMod**, [Lumix_Tool](https://github.com/LumiMod/Lumix_Tool) at
`aeb7598b465e30aab913601963938fd6a36bd2cb`, supplied the
reference approach for one-click Windows WinUSB setup: an unelevated app starts
a separate elevated PowerShell helper, signs a local INF/catalog and installs
it through Windows PnP. Our GM-specific helper is independently implemented;
it checks the connected GM model and verifies the resulting WinUSB binding.

The emulator research also benefited from **cmdada**'s
[em10-fw](https://github.com/cmdada/em10-fw) and **flatpanda**'s
[om-emu](https://github.com/flatpanda/om-emu): instruction-extension references,
graphics architecture comparisons and documented SD-loader limitations.
Their camera addresses and peripheral models are not GM bindings. No OM-Emu
code was transplanted. See the [source comparison](docs/development/emulation.md).

**flwrgirl**, [lumix-g9-firmware](https://github.com/flwrgirl/lumix-g9-firmware)
at `34b7cb5beb09e04602cbff3ee67ea0ab4f1314b8`, supplied the component manifest
and decoder reference for independently checked G9 2.7 inputs. LumiMod's S5
packaging source at `1d1399bb21b2556cde13de1c39c049b2a9d0dd2c` supplied the
S5 2.9 container reference. The [stabilization comparison](docs/guides/stabilization.md)
uses authored reconstructions of original routines; no G9/S5 stabilization
algorithm has been installed on GX9.

The desktop applications use [Python](https://www.python.org/),
[Tcl/Tk](https://www.tcl.tk/), [libusb](https://libusb.info/) through
[libusb-package](https://github.com/pyocd/libusb-package), and
[certifi](https://github.com/certifi/python-certifi), and are packaged with
[PyInstaller](https://pyinstaller.org/). The firmware research uses the
MN10300 tools from [GNU Binutils and GDB](https://sourceware.org/binutils-gdb/).
These projects retain their respective licenses and bundled notices.

Firmware belongs to Panasonic. This repository and the desktop applications
contain patch source/deltas rather than complete Panasonic firmware or camera keys.

# Firmware and plugins from SD: current feasibility

A firmware-added loader is plausible on the retained GM5 platform, but the
tested stock SD routes install flash updates. None of the current evidence
establishes temporary firmware execution, a general plugin ABI, or a custom
bootloader that survives a failed application update. No such loader has been
installed on a camera.

## What the existing routes actually do

| Route | Evidence | Execution/recovery implication |
| --- | --- | --- |
| GM1/GM5 normal Playback `.BIN` update | Existing private package/native decoder/writer checks and owner-tested LUT updater workflow. | Installs persistent firmware. It can install a future authored loader, but is not itself a RAM plugin launcher. |
| GM5 factory `GM5.AHX` / `GM5E.AHX` | Original startup predicates, ASCII record reader, staging and separate native programming/preservation controls. | Stages at `0xb3200000`, then calls a NOR writer. S7 entry addresses are not executed. Complete physical factory entry/acceptance remains unproved. |
| GX9 `a:\MC282.upd` / `a:\MC282e.upd` | Native model-tag formatting and file selection reach original updater entry `0x04014f80` with parameters 2/3. | Another updater entrance. The tests stop before updater execution and do not establish arbitrary SD booting. |
| Released GM1/GM5 LUT import | Working FAT32 data import plus saved internal LUT banks. | Loads LUT data into the authored processing path. It does not execute instructions from the file. |

The exact factory filenames, startup gates and record grammar are documented
in the [GM5 AHX contract](gm5-ahx-format.md). The
[GX9 alternate-update route](gx9-sd-update-route.md) records its distinct
predicates and modeled file/task operations. Findings on one model do not
establish a boot mechanism on the others.

## Temporary RAM code and plugins

The native GM5 research tools execute authored AM33 code from explicitly
mapped RAM and call original routines inside the emulator. This establishes
CPU instruction/ABI behavior under those fixtures. It does not establish
that the same region is free, executable and coherent in a live camera.

A manually invoked loader in modified application firmware could read a
bounded SD payload into an owned allocation and call its entry point. A
usable implementation still needs:

- A validated native file/SD path without intercepting shared filesystem
  dispatch or adding boot/card-insertion imports.
- A real allocation with ownership, bounds and alignment guarantees, separate
  from sensor, video, LUT, DMA and other active buffers.
- The correct CPU architecture, load address/relocations, entry convention,
  exports, stack and return/cleanup contract. These cameras have multiple
  processing domains; a blob for one is not automatically executable on another.
- Image/model/extent checks before use, cache synchronization and a controlled
  handoff/return with interrupts and controller state preserved as required.
- Real native integration and physical execution evidence. Emulator RAM maps,
  a successful S-record parse or a supplied completion flag do not prove it.

The current startup/SD preservation constraints remain in force. These are
implementation requirements, not authorization to add an automatic boot scan.
There is no current loadable-plugin file format or supported plugin ABI.

## A loader that survives update failure

Keeping the reset entry and recovery dependencies outside every application
erase range could provide recovery before normal application startup. The
existing AHX route does not do that: its main entry/checks are in the first
replaceable erase sector, and retained early update failures erase them.
Original settings loading also precedes the factory check.

Private work already supplies useful native primitives: an earlier request
selector, strict record/stream staging, whole-image preflight/digest checks,
a RAM range writer with protected-range refusal, and a joined lab install
controller. Their exact scopes and unresolved dependencies are recorded in
the [protected-loader investigation](gm5-protected-bootloader.md) and
[recovery assessment](gm5-recovery.md).

Those primitives do not yet form a complete bootloader. The missing evidence
includes the physical reset/vector path, minimum clock/RAM/SD initialization,
the full dependency set that must remain intact, verified sector protection,
and real service-mode/application handoff. The first installation of a custom
loader is itself vulnerable until an independent recovery mechanism exists.

A RAM plugin loader and a protected recovery loader are therefore separate
projects. The former could use a working modified application; the latter
must work when that application is unavailable. Stock restoration that
replaces the protected entry would deliberately remove its recovery guarantee.

# Coordinated stabilization (Dual I.S. / Dual I.S. 2)

Revision 4 (December 25, 2026) documents the complete mount-time and runtime
MFT Dual I.S. / Dual I.S. 2 lens-command suite, shared-controller startup,
sample transport, and parameter/gain publication with pinned **GX9 1.5**,
**G9 2.7**, and partial **S5 2.9** bindings.

## Established software interfaces (Rev 4)

- **Mount-time & runtime MFT lens-command suite:** `0x81ed` (with `version >= 0x1900`
  bit-13/14 synthesis), `0x81e9` (`version >= 0x2200`), `0xe0fd` layout/capability
  negotiation, `0x81e8` (10-byte tuning + dual Q10 gains), `0x81eb`, `0x81ea` (2D
  `focus × zoom` OIS angular-stroke table in Q10 degrees), `0x81ec` (3D
  `aperture × focus × zoom` image-circle grids in µm), `0xe0fe`/`0xe0ff` (body IBIS
  stroke budget in µm, `600 µm` cap / `400 µm` `0x1027` quirk), `0x81ee` (startup/runtime
  mode `0x00`/`0x01`/`0x02`/`0x20`/`0x40` + 9-byte optical offset reply), `0x81ef`
  (offset sync poll & 8-byte status), and `0x6010`/`0x6011` (extended 2-byte cooperative
  weight word `0..200` + axis flags).
- **Resolved physical units & split formula:** `pair_first` (`body_cap_um`) and
  `pair_second` (`lens_cap_um`) are linear image-plane stroke capacities in micrometers
  using exact `1 / sqrt(2)` scaling and `31%`/`80%` cooperative snap thresholds.
- **Internal peripheral sequencer & Xtensa peer:** 18 matching GX9/G9 sequencer
  emitters, shared header/context startup, 32-byte sample mailbox with checksum,
  bidirectional 63-slot ARM↔peer rings, 256-entry optional selector table, packed
  input routing (`0x0106` GX9 vs `0x0c92` G9), and double-buffered gain publication.
- **External interoperability audit (`elenhinan/em1-mft-dual-is`):** documented in
  Section 10 of [abi.md](../reference/stabilization/abi.md), identifying concrete
  discrepancies in `0xe0fd`, `0x81ed`/`0x81e9`, `1/sqrt(2)` split scaling, `0x81ee`,
  `0x81e8` length, and `0x6080` vs `0x6010`.

## Experimental GX9 1.5 Dual I.S. 2 patch

Updater 0.2.21 includes an opt-in **Dual I.S. 2 (Experimental)** checkbox for
GX9 / Japanese GX7MK3 firmware 1.5, built by
[gx9_dualis2_patch_build.py](../../research/scripts/stabilization/gx9_dualis2_patch_build.py):

- Changes **1 byte** in `body_mode_getter` (`0x041c415a`, program offset `0x34415a`:
  `MOVS R0, #1` → `MOVS R0, #2`), leaving all other 34 official components and
  all LUT/plugin boot guards untouched.
- Enables native GX9 Dual I.S. 2 lens negotiation (`0xe0fd second_ready`, `0x81ee`
  `0x20`/`0x40`, `0x6010`/`0x6011` `0..200` weight sharing, and stock UI `DUAL2`
  icon via native `0x04185f9c`) using gyro/accelerometer inputs only.
- **Experimental status:** does **not** add G9's image-sensor motion estimation.
  Dual I.S. 1-only lenses fall back to Dual I.S. 1 automatically. Long-exposure
  still stabilization behavior remains under investigation.

## Remaining boundaries

Lens electrical wire framing/acknowledgements, physical inertial-sensor group
identities, axes, units, cadence, and complete actuator output/calibration loops
remain outside static software mapping.

Use the [complete Rev 4 ABI](../reference/stabilization/abi.md),
[machine-readable bindings](../../research/protocols/lumix-dualis2.json), and
[protocol evidence](../../research/evidence/stabilization/lumix-dualis2-protocol.json).
Unknown bindings remain `null`. See [credits](../../CREDITS.md) for G9, S5, and `elenhinan/em1-mft-dual-is` references.

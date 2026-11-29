# Olympus emulator references for GM5 integration

Reviewed at the owner's request on 2026-11-08. These projects can help extend
the GM5 emulator. None is an existing GM5 board model or evidence that the
physical EIR restart has been diagnosed.

| Source inspected | Useful material | Transfer limit |
| --- | --- | --- |
| [cmdada/em10-fw](https://github.com/cmdada/em10-fw/tree/6adb3bef36239859ae3fcd94b0dbb7db6de6ffa1), commit `6adb3bef36239859ae3fcd94b0dbb7db6de6ffa1` | GNU-derived instruction extensions; native multicore µITRON execution, interrupts, display and storage models; documented physical plugin-loader failures | E-M10 memory maps, peripherals, boot handoff and task identities differ. Its image-processing model completes some jobs without computing their output; that behavior cannot establish GM5 capture/LCD correctness. |
| [flatpanda/om-emu](https://github.com/flatpanda/om-emu/tree/15d407ef7a7cced39943d6f7eae4b79411f5d2d9), commit `15d407ef7a7cced39943d6f7eae4b79411f5d2d9` | CPU vectors, menu/OSD drawing, compositor structure, snapshots and explicit fidelity notes | Its documented architecture uses one executing MN103 realm with stand-ins for other cores and bounded harness entries. It is not a reset-to-camera-boot implementation. Its board families and display addresses differ from GM5. |
| Local `../pen-f`, HEAD `e71e306aec61c5df665a8b71c3e2d5d67266bc9e` | `NATIVE.md`, `LOCAL-SETUP.md` and build engine: vendor calling convention, EXTB/EXTH and MOV corrections, alignment/permission checks and native-versus-C controls | The documented runner executes bounded routines; it is not a complete LCD/RTOS camera model. Its historical test counts were read, not freshly rerun. The unrelated untracked session transcript was left alone. |

## A concrete missing GM5 instruction

The E-M10 [extension definitions](https://github.com/cmdada/em10-fw/blob/6adb3bef36239859ae3fcd94b0dbb7db6de6ffa1/emu/isa/em10.igen)
identify short `getclx`, `getchx`, `putcx` and `putx` forms for the extension
registers MCRL, MCRH and MDRQ. GM5's own interrupt save/restore at
`7be08735..7be08765` contains the same encodings. This is directly relevant to
the missing interrupt entry in the current MN103/ARM display integration.

Executing GM5's unchanged save entry with the current strict-alignment backend
(`f7e59049df5c02e443439e0e15518ede5b99badd8d20202f88187204bb14823f`)
raises SIGILL at its second instruction, `getclx d0` at `7be08738`.
The retained run is `work/gm5-olympus-reference-dsp-gap-1`; no device-memory
fault precedes it. This is an emulator ISA gap, not the camera's EIR fault.

There is an important decoder distinction: GNU's AM33-2 model interprets
`f5 00` and `f5 11` as extended-register MOV forms. On this GM5 interrupt path,
the surrounding save/load sequence instead calls for `putx` and `putcx`.
Adding instruction names alone would leave overlapping definitions. A separate
CPU variant must explicitly resolve that overlap and preserve MCRH/MCRL/MDRQ
and MCVF
when a run is stopped and resumed. Neither the silicon's complete extension
unit nor its instruction timing has been measured by this comparison.

### Check the register transfers against Panasonic's manual

Panasonic's MN103001G/F01K manual, section 3.2.3, specifies additional behavior
absent from the inspected E-M10 implementation:

* [PUTX, page 3-5](https://www.manualsdir.com/manuals/188547/panasonic-mn103001g_f01k.html?page=61)
  takes **Dm**; an asymmetrical `udf20 Dm,Dn` ignores Dn. Both inspected GNU and
  E-M10 bodies instead read Dn. Ordinary `putx Dn` duplicates the register in
  both encoding fields, which hides this difference.
* [PUTCX, page 3-6](https://www.manualsdir.com/manuals/188547/panasonic-mn103001g_f01k.html?page=62)
  also transfers PSW.V into the one-bit accumulator overflow register MCVF.
* [GETCHX, page 3-8](https://www.manualsdir.com/manuals/188547/panasonic-mn103001g_f01k.html?page=64)
  and [GETCLX, page 3-9](https://www.manualsdir.com/manuals/188547/panasonic-mn103001g_f01k.html?page=65)
  set PSW.V from MCVF and clear C. N/Z are undefined; the manual also describes
  delayed PSW reflection. They do not simply clear V based on the data value.

GM5's helper saves PSW after GETCLX, extracts its V bit on restore and executes
PUTCX. This independently explains why discarding MCVF would make an apparent
save/restore test incomplete. The new regression controls include asymmetrical
operands, both overflow states and nonzero register context. HTML copies/hashes
are retained privately in `work/gm5-emulator-olympus-reference-review-1`.
This is a manual-based functional model, not GM5 silicon identification or a
pipeline-accurate CPU claim.

### Implemented offline extension

`dsp_context_v1` now implements the four transfers in a separate GNU source and
library tree; the older strict backend's SHA-256 is unchanged. The new backend
SHA-256 is `ae0b7f233a9ccb1c214d53bd2f0a44ced6fb0e84ff93d80dd1f328e0314b8a49`.
It removes the overlapping AM33-2 F5 00..3f MOV pattern, supplies only the
reviewed F5 00..1f transfers and leaves F5 20..3f illegal.

Six regression groups pass: 201 native executions cover operand combinations,
both functional execution modes, both MCVF values, refusal of an unreviewed
opcode and the **original installed GM5 save/restore helpers** with nonzero
MDRQ/MCRH/MCRL. The remaining group checks coherent register serialization and
refusal of other unsupported nonzero registers. MCVF is retained as a one-bit
register. Undefined N/Z uses an explicit deterministic fixture; instruction
pipeline timing remains outside the model.

The complete local repository suite also passes **200 tests, zero skipped**
with the ARM dependencies available. Log:
`work/gm5-emulator-reference-review-tests-2.log`. The first full run exposed an
older negative control that treated register 14 as unsupported; it now uses
the still-unsupported E0 register 15, while MDRQ14 is explicitly serialized.
No firmware image was changed by these emulator corrections.

```sh
python3 tools/mn103_simulator/build.py --variant dsp_context_v1 \
  --unsigned-immediates --strict-alignment --dsp-context
python3 -m unittest discover -s tests -p 'test_gm5_dsp_context.py'
```

The exact earlier failing native-save scenario now returns after ten native
instructions, with no memory fault:
`work/gm5-olympus-reference-dsp-gap-fixed-1`. A further run executes the complete
common interrupt prefix at `7be02d54`, including MOVM and the DSP save, to
`7be02dbf` in 46 native instructions. Native code establishes nesting words
`1,1` and its own interrupt stack. Record:
`work/gm5-dsp-native-common-entry-1`. IPL1, a caller stack and nonzero DSP inputs
are explicit inputs; hardware vector selection/stacking, source dispatch and
full interrupt delivery remain unmodeled. Neither run reproduces the camera's
EIR crash or establishes an LCD frame.

For replay of that retained private scenario into a new output directory:

```sh
python3 tools/gm5_emulator.py run \
  --scenario work/gm5-dsp-native-common-entry-1/scenario.json \
  --backend work/toolchain/gdb-mn10300-build-dsp_context_v1/gm5-mn103-sim-dsp_context_v1 \
  --out work/gm5-dsp-native-common-entry-replay
```

An initial helper-test attempt mistakenly mapped the decoded update's packaged
secondary data at the installed executable's address. It executed table bytes,
not the helper, and failed. The corrected regression pins the separately
retained **installed executable** image, as the existing interrupt probes do.
The invalid input attempt remains in `work/gm5-dsp-native-save-diagnostic-1` and
the first test log; it is not CPU-instruction or firmware-failure evidence.

## What to reuse next

1. The short register-transfer instructions are implemented and tested as
   described above. Their backend and the old failing execution remain pinned.
2. Continue the PEN-F ABI/ISA regression approach for nonzero values, flags,
   stack frames and resumption; keep old execution receipts and binaries.
3. Compare interrupt and compositor structures while retaining the GM5's own
   native queue, display service and ARM worker. Derive GM5 device operations
   from GM5 code/captures instead of importing Olympus addresses or completion
   replies.

The follow-up now completes [both native font exchanges](gm5-native-font-service.md).
The [original ARM scheduler](gm5-native-arm-workers.md) also starts its workers
without the earlier foreground-priority overrides, and native IRQ preemption
runs the actual font worker before restoring idle. These improvements do not
produce an LCD frame. The next [drawing startup dependency](gm5-native-graphics-startup.md)
led to GM5's register-access block at `9c02a000/200/240..244`; inspected E-M10
`soc.c`, `eng.c` and `dcon.c` do not supply that device contract. A separate
[inferred region-state model](gm5-region-state-emulation.md), derived from GM5's
own callers, now advances the native service11 request into the ARM graphics
worker and allocator. GPU job processing and LCD output remain unfinished.

The E-M10 [emulator README](https://github.com/cmdada/em10-fw/blob/6adb3bef36239859ae3fcd94b0dbb7db6de6ffa1/emu/README.md)
also documents SD-loader pitfalls: bytes in section padding may not be loaded,
and invoking file operations from the wrong task can deadlock physically even
when a test harness succeeds. This supports keeping partial-load and native
task-context checks in the lower-priority GM5 SD-loader research.

## Source and execution boundaries

The public files were inspected through the GitHub connector; no external
firmware was downloaded. E-M10's GNU-derived code is GPL-3.0. No license file
was found in the inspected OM-Emu tree, so its code has not been transplanted.
OM-Emu requires Node 26+, while this Mac currently has Node 14.21.3; its test
suite was not run. These are source comparisons, not independent confirmation
of either project's advertised fidelity. See OM-Emu's
[architecture](https://github.com/flatpanda/om-emu/blob/15d407ef7a7cced39943d6f7eae4b79411f5d2d9/emu/ARCHITECTURE.md)
and [fidelity notes](https://github.com/flatpanda/om-emu/blob/15d407ef7a7cced39943d6f7eae4b79411f5d2d9/emu/FIDELITY-NOTES.md).

No physical camera writes or new firmware candidate are part of this review.

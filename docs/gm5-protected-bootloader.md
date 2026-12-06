# GM5 protected startup loader — feasibility investigation

The active goal now explicitly includes discovering a bootloader arrangement
that survives application-update failures. The design is plausible, but a
protected boot path, hardware sector locks, stock compatibility and independent
recovery have not been established on this GM5. No loader or protection setting
has been installed on the camera.

This investigation continues the earlier
[factory `.AHX` startup work](gm5-sd-code-loading.md). That work supplied the
startup call chain, ADC/key checks, record behavior, NOR geometry and original
erase/program routines. The stricter parser, earlier selector and protected
range checks address its observed limits: copying before checksum validation,
fixed programming ranges, ignored errors and an entry stored in replaceable
firmware. The new RAM writer reuses the native command-loop bytes; this is not
a newly discovered independent ROM loader or a completed cold-start path.

## Observed current update behavior

`work/gm5-bootloader-feasibility-3/summary.json` checks pinned firmware bytes
and the retained native installation journal. That journal matches its original
execution receipt. The tested main/program2 package erases 91 sectors and
programs 11648 buffers: main NOR `0..800000`, then program2
`1400000..1760000`. Each 128 KiB sector is erased and then receives all 128
1024-byte buffers before the next erase. It does not erase the entire 32 MiB
chip before programming. Other package/component selections can have different
coverage; the factory mode-0 core separately visits the full chip.

The first main sector contains the mapped entry `40000000`, first board setup
`40001000`, task entry `4001d3c3`, settings wrapper `4001d626` and factory checks
`4001d6c4`. Both retained early erase failures destroy the existing factory
recovery entry. Preserving only an SD-loader body elsewhere would not protect
the startup route to it.

The retained current-program image and official 1.1 main differ in **258 bytes
of this first sector**. Their first-sector SHA-256 values are respectively:

- `22c256803572ab4e2cf0035f2ce5b14f3f7167350291a6fef99f420728d21a5b`
- `d6856df0b5365b8702f16f85836136039bd0c17fc32a06349dc7b03719c7b2e8`

The report retains every differing offset. This is an offline comparison of
the pinned images, not a fresh camera read. Difference alone does not prove
runtime incompatibility; it rules out assuming byte-identical startup. A
compatible-stock update path needs a review of those differences and the
retained startup/application interfaces.

## Proposed protected path

The first software stage we control would need to retain the reset entry,
minimum clock/RAM setup, selection logic, loader code/data and all required
SD/verification/programming dependencies in whole erase sectors excluded from
subsequent application writes. Any processor ROM startup runs before that
stage. The physical reset/vector mechanism and earliest-stage integrity checks
remain unverified; mapped-entry function probes are not a reset demonstration.

```mermaid
flowchart LR
    R[Reset mechanism: unverified] --> B[Preserved entry and minimum board setup]
    B --> S{Recovery request?}
    S -->|Yes| L[Preserved recovery loader]
    S -->|No or unavailable| A[Original startup including service-mode checks]
    L --> V[Validate package and permitted install plan]
    V --> W[Write application sectors and verify readback]
    A --> C[Compatible application]
```

The application writer must reject every erase/program operation overlapping
the protected dependency set. Leaving loader bytes out of a package does not
enforce that rule. It must also validate the complete input and install plan
before erasing, stop on errors, and preserve this body's identity/calibration.
The current normal/factory programmer behavior is not that protected writer.

The [standalone selector](gm5-recovery-selector-isolation.md) removes original
ADC/RTOS/table calls under an explicit ADC contract. The
[incremental staging prototype](gm5-recovery-stream-staging.md) checks the
record stream with zero flash authorization. The
[RAM preflight](gm5-recovery-image-preflight.md) checks a narrow compiled
startup/extent/full-digest profile from pre-staged contexts. None establishes
cold startup, SD access, physical model identity, a protected install plan or
a protected writer. The original-helper
selector's five observed sectors are a warm-context dependency subset, not a
complete protected layout.

The later [RAM range-writer primitive](gm5-recovery-writer.md) now enforces
those five known exclusions plus the observed main/program2 intervals. Its
57 native controls verify error stops, full readback and synthetic interrupted
images. This is a minimum test policy, not the complete preserved layout or a
physical startup/SD install controller. The
[joined native lab controller](gm5-recovery-install-controller.md) now checks
all ranges and all unplanned bytes, hashes the full image and stops the whole
plan on a range failure. It still lacks production authorization and a complete
preserved cold-boot dependency layout.

## Stock compatibility and an explicit exit path

There are two distinct restoration outcomes to assess:

1. **Stock application with recovery retained.** Validate the untouched official
   package first, then install only application regions compatible with the
   preserved startup. Any adaptation needs an exact versioned rule and its own
   complete install-image integrity check. This is not necessarily a
   byte-identical factory flash image. Unknown startup changes must not be
   silently discarded.
2. **Factory startup restored.** A deliberate restore mode can replace the
   protected loader/entry with factory code. It then gives up that loader's
   recovery protection. Full input/readback validation is necessary, but cannot
   make interruption during entry-sector erasure recoverable by that same entry.

For power-loss-safe updates of the SD loader itself, a smaller immutable
selector plus two independently erasable loader slots is an option only if
the storage and boot requirements support it. The selector and its minimum
dependencies must remain intact, and it must validate a surviving loader before
entering it. Two copies sharing an erase sector do not provide this protection.
No space for such slots, immutable selector or complete handoff has been proven.

A full restore that removes the selector still needs a genuinely independent
route to cover interruption: verified processor-ROM recovery, another preserved
boot mechanism or an external programmer. Existing AHX recovery lives in the
same replaceable firmware and is not an independent fallback for its erasure.
These distinctions also apply to the initial custom-loader installation.

## UI updates, modified images and service-mode handoff

The owner's proposed split—signed stock updates through the normal UI and
modified images through the startup loader—is a reasonable design to assess.
Its recovery guarantees depend on the writer, not just on which entry invokes
it. Both paths could share protected-range enforcement for compatible
application updates. A completely unchanged stock writer can overwrite the
loader and remains vulnerable to the original entry-sector interruption case;
that path should be treated as an intentional factory-restore outcome.

The currently installed policy-zero patch permits unsigned UI input. A future
signed-only UI path must restore/enforce signature verification independently
of any custom-loader mode. Allowing modified images does not remove the need
for complete model/layout/extent/hash and readback checks. No current camera
policy was changed during this investigation.

Running first need not consume service-mode activation. A loader can recognize
a distinct recovery request, restore the CPU/controller state it changed and
continue the original startup checks with the original button state intact.
Normal boot, the physical service combination and hardware-state restoration
need explicit validation. The current RAM selector checks saved CPU state but
does not prove a physical cold-start/service-mode handoff or complete ADC-state
restoration. While deliberately remaining in recovery, the original service
USB interface is not automatically available; its firmware initialization runs
later.

There are two separate decisions: **which code runs first**, and **whether it
enters recovery**. The preserved selector must run before the application so
it can still select recovery when that application is damaged. It should enter
the recovery loader only for its own held-key request; otherwise it should
continue original startup without a recovery screen or update attempt. The
application can then recognize its existing service-mode combination normally.
A distinct combination prevents an intentional key collision, but does not by
itself prove that early ADC activity leaves the later service check unaffected.
The current scan changes controller configuration/results, and physical
service-mode pass-through remains untested. ADC unavailable/timeout paths must
also have a defined handoff, rather than accidentally selecting recovery.
The candidate's numeric controls exclude the traced stock factory-AHX request;
that is not a physical mapping or exclusion test for every service-menu entry
combination. The ordinary path should not require SD access before handing off.

## SD/RAM execution as an experimental route

Running firmware from SD ordinarily means loading it into RAM first. It still
requires working early hardware/SD initialization. Full-image RAM boot must
resolve main flash-linked addresses, other component load arrangements,
vectors, caches, processors and any reachable flash writes. A verified address-
remapping mechanism could simplify this; none has been established here.

Smaller self-contained RAM payloads can reduce the amount of firmware that
needs relocation. The [1156-byte RAM SHA closure](gm5-recovery-ram-sha256.md)
passes short controls and a complete 32 MiB digest test with original firmware
addresses unmapped. This does not prove loading/executing it from SD on the
camera or full firmware RAM boot. Both remain active research requirements.

## Protection-control evidence and limits

IC6003 is 32 MiB x16 parallel NOR in the manufacturer diagram. Its exact part,
sector-lock commands, lock scope, reversibility and power-on persistence are
unknown. The flash model currently has no hardware-protection behavior; a
software exclusion list is not evidence of hardware-enforced sector locks.

Original helper `7bd1b383` clears/sets bits `00f0` at `9c01202c` around PSW,
CPU-control `8070` and cache-tag operations. Its body has no sector-address
parameter and no NOR-bus lock command. The field's physical meaning is
unverified; this is not proof of independently protecting a boot sector.

Manual page 58's Venus `FR_WP` ball U3 is routed to **S_LCD_CS**, LCD connector
FP9006 pin 36. The pin label alone is not a NOR write-protect connection on this
board. The image was checked visually; the
[manual findings](service-manual-findings.md) retain the verified flash bus and
remaining part-identification constraints.

```sh
python3 tools/gm5_bootloader_feasibility.py --out work/gm5-bootloader-feasibility-new
```

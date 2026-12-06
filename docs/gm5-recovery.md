# GM5 recovery assessment — private research

AHX remains a useful recovery candidate when the UI is broken and the startup
path still works. It is not an independent loader: its entry, reader and writer
live in the replaceable camera firmware. A custom recovery key combination is
also feasible as a design, but no such patch or physical restore procedure has
been validated. Experimental EIR installation remains deferred for this work.

## Failure coverage established so far

| Failure | Current evidence |
| --- | --- |
| Broken menu or normal Playback updater | Separate startup-to-AHX path exists; physical recovery is untested. |
| Bad user settings | The original wrapper returns after both mapped user banks are erased in a bounded model, without repairing NOR. Physical boot/factory recovery remains unverified. The new RAM request bypasses settings under a declared initialized context. |
| Application failure after factory entry would have run | A possible recovery case if the required startup, card and programming functions remain intact. Not physically demonstrated. |
| Erased first main NOR sector | Both retained native updater failure fixtures erase the AHX entry. This route cannot cover those particular failures. |
| Damaged secondary component | Unknown; AHX input predicates, kernel/file services and writer depend on secondary code. |
| Completely invalid flash | Neither AHX nor an added same-flash loader is established as a remedy. Separate processor-ROM or board programming recovery remains unresolved. |

The table describes failure coverage, not a guarantee that every other state is
recoverable. A working backup and a rollback package are necessary resources;
the rollback still requires executable updater code.

## Original startup order and dependencies

Original main startup at `4001d3c3` performs hardware/service initialization,
calls settings wrapper `4001d626` at `4001d458`, then calls factory checks
`4001d6c4` at `4001d50b`. The wrapper calls settings-buffer setup `401e2ffe`
and the existing A/B settings loader `401e3051` at `4001d62d`. This establishes
settings-before-factory ordering from original instructions. It is not a
complete reset-to-factory emulation.

Factory checks can call `40133485` before the remaining main startup continues.
The AHX branch reads into `b3200000`, checks extent/platform conditions and
calls `7bd24722`. It uses its own startup path rather than normal Playback
confirmation. The [SD reader record](gm5-sd-code-loading.md) gives addresses,
native controls and the unverified physical input/hardware requirements.

The extent condition is also platform-dependent: RAM byte `701a7b75` selects
strictly above 8 MiB for values 3/4/5, or at/below 8 MiB otherwise. Sixty-four
native boundary controls and a reviewed C comparison verify this single
condition. A successful minimum 2 MiB reader fixture alone therefore does not
establish acceptance by the factory job on every platform. The platform's
physical meaning and full acceptance/writer path remain unresolved. Original
startup initializer `401e2ffe` sets the byte to 4; eight additional native
initializer/getter/extent controls verify that this initialized GM5 path needs
more than 8 MiB. They do not measure the physical final byte or run the full
settings loader/factory job.

Known required code spans multiple NOR sectors: startup/checks at offset
`01d3c3` in the first 128 KiB sector, factory job near `133485`, reader/parser
near `239f93`, and secondary predicates/programmer near `1544220`/`1524722`.
This is a partial dependency inventory; kernel, initialization tables, file/card
drivers and the complete writer add dependencies. Preserving just the entry
sector would not establish a working recovery system.

`tools/gm5_factory_entry.py` checks original relative calls, retains bounded
GNU disassembly, records storage/erase sectors and executes 21 native key
controls. Latest proof: `work/gm5-factory-entry-native-3/summary.json`.
Positive controls stop before unknown hardware responses; no factory entry on
the camera has been attempted.

Ten additional controls in `work/gm5-factory-adc-native-2/summary.json` run the
original ADC refresh, native semaphore calls and key predicate. The original
ADC pointer table and manual page 57 identify cross-key input AD0 IN1, rear-key1
AD0 IN8 (Playback/Movie), and rear-key2 AD0 IN9. Earlier notes calling IN8 the
mode dial were incorrect; the mode dial is IN0. The necessary numeric ranges
are IN1/IN9 221–353 inclusive and IN8 0–66. They do not yet identify a verified
physical held-key combination. Continuous-mode ADC control and channel samples
are explicit static fixtures; conversion timing and early initialization are
not modeled.

The hardware gate polls bit `0200` of `9c00c0a0`: set rejects entry; clear
reaches card setup after ten original reads. Manual page 59 identifies GPIO9
as SD card detect, and the next native call configures the card interface.
SD presence is therefore a supported interpretation of this gate, not a
verified register-to-pin mapping or physical recovery procedure. The positive
control stops before those card setup side effects.

## Original factory writer limits

`work/gm5-factory-programmer-native-2/summary.json` retains seven bounded native
programmer controls with full virtual-NOR readback. The original core and RTOS
semaphore routines execute unchanged. Platform 4, mode, callback disabled,
retained native task context and staging data are explicit inputs. This skips
the outer wrapper's existing-data preservation, AHX acceptance, display teardown
and restart; it does not establish a complete recovery operation.

| Core mode | Fixed NOR range | Erases / successful program buffers in the no-error fixture |
| --- | --- | --- |
| 0, all regions | `0..2000000` | 256 / 32768 |
| 1, application | `0..1fa0000` | 253 / 32384 |
| 2, data | `1fa0000..2000000` | 3 / 384 |

The core uses these fixed ranges rather than the advertised decoded extent.
An 8 MiB + 16-byte staging fixture, which passes the separate platform/extent
predicate, faults at its first out-of-bounds read after 65 erases and 8192
program buffers. Complete file acceptance was not executed, so this is a writer
bounds finding rather than a claim that a short real AHX file would be accepted.

Injected erase/program errors in the data region do not stop the next sector.
Native helper returns expose the error while later sectors are still written;
a separate power-cut fixture retains the expected partially programmed sector.
This is further reason to use complete pre-erase validation and first-error
handling in any new loader.

Application-only programming reaches the end-of-loop boundary. Modes 0 and 2
write all intended bytes, then the original helper attempts a reset store at
`82000000`, one address past the modeled 32 MiB NOR. These cases deliberately
stop there. Physical chip-select/mirroring behavior remains unknown; their
matching bytes are not a successful function return or a verified restore.

## Factory staging and per-camera data

`work/gm5-factory-preservation-native-3/summary.json` adds nine original-code
controls of wrapper block `7bd247ec..7bd24bc0`. Entry is after hardware shutdown
with explicit mode/mask/stack inputs and tagged RAM settings; native copy and
region-predicate functions are unchanged. Complete bounded staging plus guards,
source bytes, argument stack, native link slot and SP are checked. Execution
stops before callback/device/cache/programmer calls. It is not a complete
wrapper invocation or proof that a physical calibration set remains valid.

The original caller supplies mask `40000` and auxiliary value 0 after successful
reading. For `GM5.AHX`, mode 0 therefore copies only these three ranges here:

| Destination in staged NOR layout | Existing source | Bytes |
| --- | --- | --- |
| `1fe0000` | RAM `7bfd4800` | 20480 |
| `1fa1e00` | RAM `7bfb1e00` | 504 |
| `1fc1e00` | RAM `7bfd1e00` | 504 |

It does not replace complete staged settings banks with the live RAM settings.
The `GM5E.AHX` fallback supplies mode 3, which skips this entire preservation
block. These are original branch behaviors, not recommended recovery inputs.

Other tested mask/auxiliary combinations copy broader settings fields, two
original NOR ranges `1ec0000..1f80000`, or selected region fields, and may clear
field `334` according to the original region predicate. Their exact stores are
retained in the proof. No broad claim of preserving all calibration/identity
can be made from the common three copies alone. Calling the core directly
would skip even that preparation.

## Concrete failed-update examples

The native ordinary-updater controls retained at
`work/gm5-eir-lut-test-package-native-1/candidate/` include:

- `program_error/virtual-nor.bin`: the first main sector is erased, and the
  original updater discards the first-component error and programs secondary.
- `power_cut/virtual-nor.bin`: the first 1024 bytes have been programmed and
  the remainder of the first main sector is erased.

In both, bytes at the factory startup call `01d50b` and checks `01d6c4` are
`ff`. The existing AHX entry cannot execute from that state. This does not rule
out an unidentified mask-ROM or hardware interface.

The current EIR package programs whole main/secondary components: 91 sector
erases even though most bytes are unchanged. Its successful virtual rollback
does not make interrupted installation recoverable. A partial-sector update
strategy could reduce exposure, but would need its own native format/writer and
dependency proofs. No partial update candidate has been built.

## Proposed custom startup recovery path

The owner's suggestion is now an active research task. It has two useful scopes:

1. A startup key check that enters the existing factory job could bypass normal
   menu operation. It would retain that job's settings, RTOS, filesystem and
   hardware dependencies, and its observed parser behaviors. This is the smaller
   UI-recovery change.
2. A minimal recovery loader reached before normal settings/application setup
   could cover more application and settings failures. It needs enough verified
   clock, RAM, input, SD/filesystem and flash initialization of its own, plus a
   preserved reset-to-loader path. Calling the current factory job earlier does
   not by itself supply that initialization.

The original call at `4001d458`, immediately before settings wrapper
`4001d626`, is a concrete site to investigate for the earlier check. It is not
yet a validated patch site: native ADC access already requires an initialized
semaphore, and card/file/writer dependencies need their own initialization.
A [RAM-only entry prototype](gm5-recovery-entry-prototype.md) now tests a
five-byte redirection at this site in private emulated images. Twelve request
controls pass with all settings RAM unmapped; five integration controls select
that request or replay original settings initialization/loading with identical
settings bytes. A driver-derived ADC conversion model is explicit. No physical
startup hook, flashable package or recovery writer is installed. Initialization
from reset and preservation of every recovery dependency remain unresolved. Later
[SystemIC integration](gm5-systemic-emulation.md) executes the complete original
wrapper return and reaches `4001d45d`, stopping before its next instruction.

Tracing the original startup task before this site completes its modeled
SystemIC power-flag exchanges, then stops at an unknown Venus register access
(`9c000000` at `400b0d40`). An earlier RAM prototype now redirects the first
five bytes at task entry `4001d3c3`, replays its original stack prologue, and
checks the request before those operations. Eight native controls pass at
`work/gm5-recovery-task-entry-native-1/summary.json`, including preservation
of the incoming parent return link and a request bypassing deliberately damaged
later routine `4027582d`. The ordinary branch reproduces the same modeled
startup prefix. The selected branch stops before recovery I/O; reset-to-task,
ADC initialization, physical keys, protected storage and restoration remain
unverified. See the [entry prototype](gm5-recovery-entry-prototype.md).

The [dependency/isolation follow-up](gm5-recovery-selector-isolation.md) verifies
five main/program2 sectors needed by the original-helper request, including
two table sectors missed by instruction-only tracing. The ordinary updater
erases all five. A separate standalone polling checker now passes 23 native
cases, including task entry with later application, settings and RTOS code
unmapped and no retained RAM initializer snapshot. It removes those helper
dependencies, while still requiring verified clock/power and exclusive ADC
ownership. It stops before recovery I/O and does not establish protected storage.

The second design should have the following concrete properties before it is
described as reliable:

- A distinct, verified held-key procedure, sampled before settings-dependent
  application code. No key returns to unchanged normal startup.
- Recovery code, constants and every required startup dependency in storage
  excluded from subsequent application-update erase/program ranges. This is a
  design requirement, not a proven protected partition or hardware lock.
- No LCD/menu dependency for entry or installation. Status may use a separately
  verified LED or communication path.
- Model/layout identification, complete input bounds and integrity validation
  before any erase. Missing, corrupt or wrong-model input refuses programming.
  The stock reader's permissive final-record behavior must not become a safety
  check for a new loader.
- A bounded, verified RAM-only stage for dry-run, export and code-execution
  experiments, with explicit ABI/cache handling and no reachable flash write in
  the RAM-only mode.
- Per-operation error handling, complete readback verification and preservation
  of this body's calibration/identity. The normal updater's observed
  continue-after-error behavior is unsuitable here.
- A recovery entry that remains reachable after power loss throughout application
  installation. A second image/transaction mechanism is an option only after
  storage layout and boot selection are verified; free capacity is not assumed.

The first new [strict staging primitive](gm5-recovery-record-staging.md) now
passes 39 native controls. It validates fixed S3/S7 syntax/checksum/addresses
and bounds before any staging copy, with no original firmware or device mapped.
This is record-level input handling; SD loading, protected storage and a
verified writer remain unfinished.
The [incremental stream follow-up](gm5-recovery-stream-staging.md) now passes
162 native cases across 709 begin/feed calls, with contiguous addresses, one
terminator, explicit EOF, sticky failures and zero flash authorization. The
[RAM image preflight](gm5-recovery-image-preflight.md) adds a narrow compiled
startup profile, exact extent/count and native full-image digest checks from
explicitly pre-staged contexts. Physical model identity, authenticated stock
input, a protected install plan and actual restoration remain unfinished.

The later [RAM range writer](gm5-recovery-writer.md) reuses the original native
command loops with a new whole-range guard. It passes 57 controls, including
reported errors, silent wrong bytes, complete readback and deterministic
partial-operation cuts. All five known dependency sectors remain intact.
This remains a minimum research policy, not a complete cold-boot dependency
layout or proof of running recovery after a cut. The
[explicit fault models](gm5-nor-faults.md) describe the synthetic patterns and
their physical limits.

The [joined RAM lab controller](gm5-recovery-install-controller.md) now validates
the entire plan, rejects every unplanned candidate/NOR difference, hashes the
complete image and stops the entire plan on a writer failure. It passes 47
short plus six full-size controls under checked data alignment. This joins
pre-staged image validation and writing, not real SD input, complete protected
startup or independent physical recovery.

The initial installation of a custom loader still carries the risk of modifying
startup flash. A loader in the same erased sector as its entry cannot recover
its own erasure. A processor-ROM or external programming fallback would address
that different failure class; neither has yet been verified on this GM5.

The latest [protected-loader investigation](gm5-protected-bootloader.md) records
the observed sector-by-sector normal writer, first-sector startup dependencies,
stock-package compatibility limits and the distinction between retaining
recovery with a stock application and intentionally restoring factory startup.
The retained current/official first sectors differ in 258 bytes; no generic
skip-that-sector stock compatibility is established. Hardware sector locks and
an independent fallback remain unresolved.

Planned native fault controls must cover key absence/presence, invalid files,
UI code failure, corrupted settings, missing secondary dependencies, and
interruption at each relevant erase/program boundary. They must show the actual
native recovery entry and restore path executing, not infer recovery solely
from comparing a backup or a branch target. Full native startup and board
models remain incomplete.

## Independent hardware recovery lead

The retained Panasonic service manual (`DSC1411019CE`, SHA-256
`8b517daaaaad766987180fc4dc8fe13e3b7a0e31cdec848a471c73f09ce3a8de`)
shows IC6003 as 256 Mbit/32 MiB, sixteen-bit parallel NOR (page 58). This is not
an SPI-flash programming target. Part number, voltage, full package map, board
access and bus isolation are not established. The manual also calls for
preserving EEPROM/adjustment data when replacing flash or the main board
(pages 8 and 53).

See [service-manual findings](service-manual-findings.md) for the checked bus
and document provenance. This phase also re-extracted all 62 pages into
`work/gm5-recovery-manual-1/` and rendered original diagrams 57/58/59. No board
probe, soldering, camera access, SD write, physical update or recovery was
performed. No independent restore method is currently claimed.

# GM5 private C decompilation research

The latest [captured display fit](gm5-captured-display-geometry.md) adds one
reviewed C helper for original`7bd875f2` (109 instructions). It preserves native
staged integer arithmetic and alignment, matching eight retained calls on
camera-captured display objects under ASan/UBSan without native reruns. This
does not resolve the remaining provisional automatic C or full firmware scope.

This unfinished work stays outside the public release. It includes automatic C
pseudocode and the separately reviewed, native-tested helpers documented below.
It is not the manufacturer's source or a buildable replacement firmware.
No camera access is used by this workflow.

The reviewed [event209 C fragments](../research/decompiled/gm5_camera_event209.c)
now cover the original width-only ratio choice and160-byte descriptor stores
(103 original instruction rows). Compiled C matches11 retained ratio-prefix
results and all160 bytes of six original/patched descriptors. Pool lookup,
source setup and native fitting are imported dependencies; the full event
handler and secondary-absent branch remain outside this differential evidence.
The [control](../tools/gm5_camera_event209_C_control.py) reuses completed native
states and performs no additional native CPU run.

## Camera display callbacks and feedback —2026-11-27

The [camera-display source pass](gm5-camera-display-feedback.md#source-recovery-and-reviewed-c)
exports127 routines/views and audits5,580 instruction rows. Five entries were
missing from the older broad collection. The original49-entry camera event
table is now followed into its case bodies; the earlier C had omitted them.
The80-entry first batch is reused unchanged, with a47-entry delta. All127 emit
C;59 have warning text, with no explicit bad-stack-base, bad-data or
unimplemented-operation flags. These remain provisional pseudocode.

Separate reviewed C transcribes original camera-aspect inference`7bd9ce03`,
keeping ratio lookup as an imported dependency. Its original and research65:24
versions match130 retained native results under ASan/UBSan without native
reruns. A native callback-to-main trace confirms the new correction prevents
65:24 from becoming4:3 in current display metadata. Hardware pixel effects,
complete firmware C and USB-coverage expansion are not established.

## Reviewed menu-palette conversion —2026-11-27

The [functional display continuation](gm5-functional-display.md#native-menu-palette-and-all-vector-assets)
adds compilable C for original ARM`236c2`: ARGB component premultiplication,
RGBA packing and the transparent entry0 rule. The actual native default-palette
call processes302 entries in35,021 instructions. An ASan/UBSan C comparison
matches every output word while reusing that completed native call. This
covers the retained palette, not all inputs or aliases. It adds one reviewed
helper; it does not change USB coverage or complete firmware decompilation.

## Original display interfaces and entry views —2026-11-27

The [display-interface export](gm5-display-interfaces.md) adds source for the
actual17-method wrapper and36-method device tables.52 method entries were
missing from the previous broad C export. The new collection contains195
routines/views, including58 entries absent from that older export. Shared
native entry bodies retain both calling conventions; source-derived stack
offsets account for internal MOVM/ADD allocation.

An independent provenance audit matches14,856 original instruction rows and
every C-file hash.105 files have warning text and three retain bad-stack-base
flags; these are provisional pseudocode. No C semantic-equivalence, complete
firmware or added USB-coverage claim follows from successful export. The
separate native source-conversion trace executes7,476 original instructions
and observes the52/60/144-byte records carrying the new height into AVIO.

## Reviewed presentation-ratio decoder —2026-11-27

The [picture-plane continuation](gm5-native-picture-plane.md#reviewed-c-presentation-ratio-decoder)
adds compilable C for original`7bd2fe0a`: four stock ratio classes and its
dimension fallback, including input/output truncation and extra fields.
Thirty comparisons against original native calls match sanitized compiled C
in2,109 native instructions. This is another bounded reviewed routine; full
firmware C and hardware image processing remain incomplete.

## Reviewed ARM transform parameters —2026-11-17

New C transcribes original2d822..2db6c and the2f0e0 paint test, reusing the
reviewed program selector.120 native unit stages cover raw matrix storage,
lazy identities, dirty flags, paint types and every emitted transform mask.
Five further stages join the actual initialized worker to its previous clean
submission boundary with identical final CPU, RAM and graphics-model state.
The [transform-parameter record](gm5-arm-transform-parameters.md) distinguishes
that CPU proof from the unchanged inferred setup events and unresolved GPU
instruction effects. The optional fetch profile now retains native-proven
masks1..7/bit31;34 graphics regressions pass without executing GPU work.

## Reviewed ARM program variants —2026-11-17

New C transcriptions reproduce original3e29c cap/join flag construction and
42b28/42df2 variant selection/cache behavior. One hundred native CPU units
cover controller branches, upload-call ABI and the explicitly isolated
post-call suffix. A further76 complete original caller chains use152 native
stages, retaining CPU/stack/memory across the actual tail-call boundary.
Every stage explicitly selects run or step mode; fatal ASan/UBSan C and
complete map/output comparisons pass.

The [program-variant record](gm5-arm-program-variants.md) identifies six
cap/join selectors and records the remaining unknowns. The upload call and
GPU instruction effects are explicit unresolved boundaries. The fifth flag
word at context+294 remains unnamed, despite a provisional C array name.
These are original CPU reconstructions, not injected firmware, a completed
GPU decoder or a claim that full firmware C is finished.

## Reviewed recording-duration helpers —2026-11-17

The [shared C transcription](../research/recording-policy/recording_duration.c)
now reproduces the original rate, duration selection/scaling, timestamp scale
and encoded-duration helpers in both reviewed models. GM5 entries are
`7bd577cc`,`7bd5782f`,`7bd57a07` and`7bd57a87`; GM1 uses separately mapped
addresses and different format ranges. The C names describe arithmetic, not
verified labels for the physical recording modes.

Four native executions/49,536 API cases compare every helper result with the
compiled C reference. Another144 native publication cases and528 counter
comparisons establish the original setup and unsigned consumer behavior.
The [recording research](lumix-recording-restrictions.md) records exact scope,
image/receipt hashes and the optional separate policy/format edits. Complete
recording, muxer behavior, hardware timing and full firmware C remain open.

## Reviewed aspect/source geometry — 2026-11-15

The [65:24 investigation](gm5-aspect-ratio.md) adds reviewed C for five original
aspect/size helpers, the packed-width ID builder, the511-instruction capture
decoder and four source-region/crop helpers. The source helpers have396
original instructions in total; their external mode-controller results/state
are explicit typed inputs, not a claim to decompile that controller too.

`tools/gm5_source_crop.py` checks2399 original native calls against sanitized C:
103 source/mode/rectangle cases and2296 fit/center arithmetic cases. It preserves
the original distinction between rounded working geometry and original inputs
reloaded during clamping. Native outputs, mutable wide-latch behavior, caller
ABI, stack, output canaries and read-only inputs match. Strict CPU alignment
and fatal ASan/UBSan checks are enabled.

These C sources reconstruct existing behavior. The separate assembly65:24
prototype adds new behavior and has its own comparison receipts. Neither
artifact establishes complete camera C, actual image pixels, physical sensor
alignment or LCD output.

## Reviewed register setters and corrected startup names — 2026-11-13

`research/decompiled/gm5_venus_registers.c` adds three small reviewed helpers:
49-register low-half programming, high-half programming and control-word
bit8/readback. Original400b0d50/400b11cb access words9c029840+8*i. They read
all49 old words before writing, preserve the opposite16 bits, leave the
intervening words untouched and read49 input halfwords. The old automatic name
`capture_venus_register_bank0` is withdrawn: the complete routine is a setter.

`tools/gm5_venus_registers.py`, private native2, executes both full original
bodies under four patterns (zero, ones, distinct halves and deterministic
random data):392 register-word comparisons. Four additional control/readback
cases match C and original D0 returns. Input/output/gap guards, full caller ABI,
all native read/write order/width and unknown-gap refusal are checked. Strict
storage starts unknown; diagnostic native stores establish explicit test values.
Those inputs are not physical camera reset values or modeled register side
effects. An initial caller encoded a numeric CALL operand as a displacement;
it faulted before entering the function and remains retained separately.

Independent `tools/gm5_venus_register_audit.py` checks all13 native controls,
complete original instruction traces, exact inputs/ROM/guards and unchanged
target bytes between the native and Ghidra input builds. It freshly compiles C
and repeats396 C comparisons against retained native results without rerunning
the native CPU. This verifies these bounded software helpers; it does not make
the full firmware C equivalent or establish physical register timing.

The updated focused Ghidra export `gm5-venus-decompilation-1/c` contains14
functions with corrected names and A0 halfword-buffer/D0 status prototypes.
Native saved-PSW helpers use32-bit D0 contracts, removing the earlier spurious
64-bit return propagation. The five profile wrappers return0af0 from original
MOV instructions; it is not a hardware-ready value. Actual application startup
now runs400b0d50 with its own existing buffer70a92138, confirming the direction
of transfer. The enclosing7bd4de3a is named `apply_venus_register_profile`.

The export completes with no creation/decompilation failures, bad-data,
unsupported-operation or detected stack-base flags; two overlapping-global
warnings remain in the register-table helpers. Independent
instruction verification matches933 instructions/3031 bytes and pins all14 C
files. These remaining files are automatic pseudocode, not compiled semantic
proofs. The [native two-processor history](gm5-dual-kernel-emulation.md) separately
executes all854 ROM-table setup writes/four readbacks, the complete profile
programming sequence and original settings loading. Complete startup, hardware
behavior, LCD and full C remain open.

Two further [startup-output reconstructions](gm5-startup-output-emulation.md)
now match original native execution: the twelve byte stores at4001da07 and
the six setup stores/ICR update/RAM reset at7bd3faf9. Compiled ASan/UBSan C
matches all ordered bus effects in both retained branches. Separate audits
check four original executions/102 instructions and complete inputs, register,
memory and device effects. These are bounded reviewed memory-effect helpers,
without physical timer semantics or a complete firmware source claim.

The existing reviewed SystemIC serial C helpers also match complete bus state
across the [native initializer/GPIO history](gm5-systemic-emulation.md).
Eight saved-state controls compare every serialized bus byte and model counter
with ASan/UBSan. The new C state-control executable supplies explicit operation
plans; it is not a decompilation of the whole initializer. Native instruction
evidence and full-C equivalence remain distinct requirements.

The reviewed [startup port decoder](gm5-startup-port-decoder.md) now reconstructs
the data logic of40254070..40254197, including mode/flag/eleven-bit unpacking,
conditional settings expansion and exact16-byte cache clearing. Six native
controls match compiled C output blocks and complete serial state under
ASan/UBSan. GPIO critical-section/CPU ABI/concurrency behavior stays outside
the C bindings; those callbacks do not establish a complete firmware rebuild.

Four further reviewed [GPIO/IRQ/board data helpers](gm5-startup-gpio-irq-board.md)
now match original native runs: the GPIO short-circuit predicate, literal8a80
store, four-register priority transform and sixteen-write/six-readback board
setup. Two independent audits check18 executions/318 instructions, exact
inputs and complete ordinary/device outputs without stack exclusions.
Compiled C matches ordered effects with ASan/UBSan; physical controller
semantics, target C ABI and full firmware equivalence remain unproved.

The subsequent [GPIO bit14 copy](gm5-startup-gpio-b6.md) also has reviewed C
data effects: one16-bit input read, a shift/mask and one16-bit RAM store.
Twelve original executions match the compiled C access order/results under
ASan/UBSan. Native register/RET proof is checked separately; physical GPIO
meaning and full target-C equivalence remain unproved.

A concrete remaining automatic-C error is independently reproduced: the
write-only4014007c and readback40140091 exports have **identical C bodies**.
The decompiler dropped the latter's unused nonvolatile pointer reads. Original
instructions and the native initialization trace perform four such reads.
Thus even a complete instruction match and clean stack analysis do not prove
C semantic equivalence.

Reviewed `research/decompiled/gm5_register_tables.c` retains both behaviors with
explicit16-bit hardware-access bindings. `tools/gm5_register_table_c.py` compiles
it against an explicitly initialized-on-write register model, processes the
nine original tables and matches all858 native events:854 writes and four
readbacks, in exact address/value/order, without changing the rows. Unknown or
uninitialized reads fail the binding test. The original CPU is not rerun.
The same receipt records the identical automatic bodies as a known negative
control. Real target bindings must use volatile hardware accesses; this host
comparison is not a physical peripheral or complete firmware reconstruction.

The second low/high pair400b16cd/400b1b48 matches the complete first pair after
translating only their absolute register addresses by four. It can reuse the
same reviewed C helpers with a different base pointer. This equivalence is
checked by `tools/gm5_venus_profile_registers.py`, including94/95 embedded
address immediates; all other instruction bytes match.

`research/decompiled/gm5_venus_profile_flags.c` adds the49-flag setter400b204a.
Its inputs are32-bit words, not halfwords. It reads both old words first,
packs29/20 lowest input bits into their respective fields, preserves reserved
bits and then writes both words. `tools/gm5_venus_profile_flags.py` executes
55 complete native calls in one native caller: all49 individual bit positions
and six edge/random patterns. Compiled C matches110 output words, native access
order/width, unchanged input guards and the real caller's preserved registers.

The actual startup sequence supplies four existing49-halfword RAM buffers and
one existing49-word flags buffer. Two opposite initial-register controls
produce identical98 programmed words and retain only the reserved flag bits.
The independent profile audit compares200 freshly compiled C output words and
all802 original register events, including exact final snapshot bytes/counters.
No native code is rerun by that audit. These six reviewed register/table helpers
are bounded reconstructions; automatic pseudocode, whole-firmware C equivalence
and the hardware purpose of the profile remain separate open work.

## Inputs and toolchain

The main input is the physically tested region/policy patch's expected image,
`work/gm5-region-package-2/expected-region-main.bin`, SHA-256
`5364cde77a78a40fce270bf1c24642a9fbd2e6d7d3501bb38d8b806548a48d67`.
The secondary input is the original backup slice,
`work/gm5-emulator-installed-initializers-final/private-inputs/installed-program2.bin`,
SHA-256 `d3953f29553723e7375c537f2cf8e673ade4924e6c0de161243cf106575a74e7`.
The expected main image is not a claim that a complete post-region physical
readback was taken.

The local installation uses [Ghidra 12.2](https://github.com/NationalSecurityAgency/ghidra/releases/tag/Ghidra_12.2_build)
and the [Ghidra-Rare MN10300 extension](https://github.com/aleph-void/ghidra-mn103-extension/blob/ghidra-rare/GHIDRA-RARE.md).
Acquisition receipts and the locally built macOS ARM decompiler remain under
`work/toolchain/ghidra-local/`. Java 25 is local under `work/toolchain/jdk25/`;
no system installation is required. The upstream extension explicitly leaves
chip-specific user operations unresolved.

`tools/gm5_ghidra_profile.py` generates an experimental Panasonic compiler
profile. Register arguments include D0, D1, A0 and A1. Aligned caller-frame
conventions cover 4..252 bytes, positive frame locals and the matching return-stack purge.
The cached call indexes contain raw byte-pattern hints, including patterns in
data; filtering code windows, frame alignment and register masks does not prove
every function boundary. Conflicting or unsupported frames remain unresolved.

## Results and limits

`work/gm5-full-code-decompilation-3/` contains 29,236 known function records and
29,223 emitted C files. Thirteen decompilations and 568 function-creation attempts failed.
The independent verifier detects 561 functions with unresolved stack-base
references; this count is broader than the exporter's narrower text check.
There are 3,223 functions containing unsupported user operations, 20 containing
bad-data paths and 1,040 with warnings, recorded per function.
Some entries are small fragments or thunks. Coverage of all executable code,
indirect calls and ARM firmware has not been established.

`work/gm5-full-code-decompilation-decode-proof-3/summary.json` independently
matches 1,656,773 instructions, 4,228,304 bytes across 3,445 contiguous spans against
GNU's MN10300 decoder. It also hashes the emitted C. Matching instruction
decoding verifies the evidence used for navigation; it does not verify the C's
calling conventions, inferred types, arithmetic or semantic equivalence.

The smaller reviewed file `research/decompiled/gm5_sd_s3.c` has native/C
differential controls for three bounded parser helpers. Its 12 passing cases are
not an equivalence proof for arbitrary inputs or the complete factory updater.
Recovery and factory SD loading now precede physical EIR installation under the
owner's later instruction.

## Arithmetic semantics and the current focused export

The upstream extension leaves multiply and high-word transfer as user
operations. `tools/gm5_ghidra_arithmetic_profile.py` creates a separate language;
it does not modify the original language. It models signed multiply UDF00,
unsigned multiply UDF01, separate MDRQ storage and GETX UDF15. Register aliasing,
overflow, low/high results, flags and output guards have 416 standalone native
controls in `tools/gm5_ghidra_arithmetic_controls.py` and
`research/ghidra/GM5ArithmeticDifferential.java`.

The first successful profile (`panasonic_math_v2`) reproduced stock GNU's
sign extension of unsigned 8/16-bit immediates. That is a discrepancy with
Panasonic's published
[MULQIU specification](https://www.manualslib.com/manual/119167/Panasonic-Mn103001g-F01k.html?page=70),
which specifies zero extension. The corrected `panasonic_math_v3` profile and
separately compiled GNU backend use zero extension. Forty-eight of the 416
controls distinguish these behaviors; the other 368 agree. Earlier exports
using the legacy profile remain retained and labeled, rather than silently
treated as the corrected arithmetic.

The manual describes the compatible PanaX extension, not an identified GM5
silicon revision. Physical arithmetic on the camera is unmeasured. Undefined
CV flags use the simulator's deterministic zero fixture; PSW pipeline timing
is not modeled. The captured flags are read after intervening instructions.
Agreement between two engines is not evidence of hardware timing or a complete
source reconstruction.

`work/gm5-eir-arithmetic-decompilation-2/` exports 694 focused EIR/UI functions
with the corrected arithmetic profile. None contains the three formerly
unresolved arithmetic user operations. Other warning and stack-base flags are
retained. Native capture/poison tests justify the new primary structure's
selected/effective style bytes30/37 and the processing descriptor's selected
style byte182; the remaining fields stay opaque. The export's 45,845
instructions and 125,607 bytes independently match GNU decoding in
`work/gm5-eir-arithmetic-decode-proof-2/`. This does not identify a preview/JPEG
color matrix or establish semantic equivalence of the emitted C.

The current backend is `gm5-mn103-sim-unsigned_immediates_v2`. Its correction
is a separately compiled copy of the generated semantics with two operand
conversion changes. Original GNU source/library and historical executables are
preserved. An initial build passed CPU arithmetic but crashed in NOR handling
because its semantics object lacked GNU's hardware/inline build configuration.
The corrected build matches that configuration; the 15 native NOR controls
pass in `work/gm5-corrected-backend-nor-controls-2/`. Broader regressions have
separate logs and must be checked before claiming a new emulator milestone.

The final corrected backend passes all 170 repository tests in
`work/gm5-eir-regression-tests-10.log` (126.108 seconds, no skips). Its 416
arithmetic controls are retained in `work/gm5-ghidra-arithmetic-native-3/` and
the independent p-code comparison in `work/gm5-ghidra-arithmetic-sleigh-4/`.
The native EIR prototype's 93 cases still match 10,356 synthetic pixels, with
maximum equation error 0.895515 code values and no ROM writes, in
`work/gm5-eir-corrected-arithmetic-native-1/`. These are arithmetic and CPU
controls, not preview/JPEG output or filter calibration measurements.

## Reviewed graphics dispatch boundary

The latest focused export, `work/gm5-eir-arithmetic-decompilation-5/`, contains
996 emitted functions with no creation/decompiler failures, unresolved arithmetic
user operations or bad-data markers. It retains38warning flags; the independent
checker finds18functions with unresolved stack-base references, including native
context-switch code. All82,441instructions /218,580bytes across523spans match
GNU decoding in`work/gm5-eir-arithmetic-decode-proof-5/`.

This export corrects an earlier seed: `0x7bd3ead2` is a **CALL site** inside
`0x7bd3e9b7`, not a separate function. The original 14-entry table at
`0x7be28ff4` selects that call only for job kind8. Kinds9..14 branch past it.
`tools/gm5_graphics_dispatch.py` executes 17 range/table controls, including
invalid kinds, in `work/gm5-graphics-dispatch-native-1/`. The exporter explicitly
disassembles all verified case blocks before creating their callee prototypes;
the dispatcher's previous stack-base warning then disappears. Earlier
`construct_type14_graphics_job` labels are withdrawn; retained old exports are
historical evidence, not corrected source.

The latest seeds also cover the shared Photo Style tuning-input packer,
preview/capture builders and Monochrome table selector. Original-code controls
now follow selected metadata through the5520-byte tuning record to729-node
table programming, and separately exercise the dynamic-table cache. These
native proofs do not make the emitted C equivalent: computed switch branches,
the auxiliary descriptor and inferred parameter types still require review.
In particular, the decompiler's first misleading matrix-like shape is not used
as evidence of an RGB transform. The later software-generator probes below
establish the table coordinates directly; physical ISP behavior remains open.

## Reviewed software color helper

`research/decompiled/gm5_color_encoding.c` reconstructs the original signed
Cb/Cr-to-RGB helper at`4023c5e0`. Its portable clipping and byte-sign conversion
match1,055original CPU outputs under`tools/gm5_color_encoding.py`; disjoint and
exact in-place C calls preserve guards. The original native generator, bank
packer, dynamic-record copy and complete729-node transport also pass in
`work/gm5-color-encoding-native-3/summary.json`. This establishes the software
table's Y/Cb/Cr representation and specific full-range conversion equations,
not physical ISP transfer/interpolation or full source reconstruction. See
[color-encoding evidence](gm5-color-encoding.md) for the complete scope.

## Quick Menu and application-service export

The separate export `work/gm5-quick-menu-decompilation-4/` adds 33 named
Quick Menu, request-worker, application-service and asynchronous-job functions.
It uses the original language/policy main and original secondary, rather than
the EIR-injected images. The relevant unchanged functions are independently
exercised on the candidate in the native Quick Menu/request proofs.

Six checked original ROM tables now supply explicit function-body case blocks
before callee-frame analysis: the Quick Menu category popup and callback, general
settings dispatcher, application worker, asynchronous-job selector and request
dispatcher. All 208 nonempty targets lie within their checked original
function boundaries. Table hashes and spans are retained in the export receipt.
This corrects incomplete body/prototype traversal; it does not establish the
semantics of every case.

The earlier cached frame catalog omitted queue observer `7be054be`. Two actual
CALLs inside the asynchronous-job function allocate frame24 with maskF0;
the observer's three decoded return sites restore exactly that frame.
`tools/gm5_queue_state_emulator.py` passes five native controls at
`work/gm5-queue-state-native-1/summary.json`: empty/queued queue41, empty queue48
and two invalid IDs. Counts and error codes, complete output guards, preserved
registers/SP and unchanged queue control blocks are checked. A separate augmented
frame map records this one proven addition. The original catalog, installed
compiler profile, simulator and firmware are unchanged.

With that native-backed frame and the complete case bodies, all33functions
decompile with no creation/decompiler failures, arithmetic user-operation or
bad-data markers, or unresolved stack-base references. Three warning flags
remain. `work/gm5-quick-menu-decode-proof-4/summary.json` independently matches
all2,372instructions /7,611bytes across30native spans to GNU decoding. Earlier
partial-body and missing-frame exports remain retained. These results are
automatic C pseudocode and instruction-coverage evidence, not C equivalence or
complete firmware decompilation. The broader996-function and ARM work retains
its separately documented limits.

## Reproduction

Retain the pinned private inputs and call indexes, then generate the local
profile with `tools/gm5_ghidra_profile.py`. The exact generated frame map and
source hashes are recorded in `work/gm5-ghidra-profile-reproduction-2/`.
The headless script `research/ghidra/GM5Decompile.java` imports the images,
restores initializers, assigns reviewed prototypes and exports C plus
`instructions.tsv`. The broad run's retained headless log and scenario identify
its filtered seed list, `work/gm5-full-code-call-seeds-2.tsv`.

Independently check an export with:

```sh
python3 tools/gm5_decompilation_verify.py work/gm5-full-code-decompilation-3 --out work/gm5-decompilation-check-new
```

Use a new output directory to retain each attempt. Earlier failed profile,
seed and stack-model runs are preserved. Follow instruction bytes and native
execution when automatic C is ambiguous; an attractive matrix-shaped loop or
matching field offset alone does not identify an image color transform.

## Display and recovery follow-up

`work/gm5-display-recovery-decompilation-2` exports 26 original functions from
the factory startup/reader and graphics source/shadow/flush paths. The exporter
now supplies the native 36-byte graphics-source descriptor and reviewed A0/A1
source/callback inputs, plus the A0 descriptor/flush API inputs established by
the [16-case native display transport proof](gm5-lcd-emulation.md).

The S-record parser, platform getter and extent predicate return zero-extended
values in the full D0 register. Modeling those ABI returns as 32-bit integers
removes spurious `unkfloat1` conversions from the reader and extent C; original
MOVBU/EXTBU instructions and native outputs establish the zero extension.
The earlier export is retained for comparison.

GNU verification at `work/gm5-display-recovery-decode-proof-2/summary.json`
matches 4,983 instructions / 14,413 bytes across the 26 C functions. There are
zero creation/decompiler failures, arithmetic-userop markers or bad-data markers.
One function has warnings; the independent verifier flags two stack-base
markers (factory job and graphics source), including a raw stack-address copy
in the latter. These remain review items; matching instruction decoding is not
semantic equivalence or complete decompilation.

`research/decompiled/gm5_factory_extent.c` separately reconstructs the complete
scalar extent condition. Its compiled outputs match 64 retained original native
results at `work/gm5-factory-extent-c-1/summary.json`. Its platform byte is an
explicit input standing for getter `401e34c0`; this small reviewed function does
not implement full AHX validation or firmware recovery.

## Volatile MMIO and reviewed serial-helper C

The original automatic exports did not mark hardware memory volatile. This can
remove observable stores: native port setup writes five values where the old C
retained three, and startup controller setup writes thirteen where it retained
nine. Earlier broad/focused hardware pseudocode therefore requires re-export
and review before it can support a reconstruction.

`GM5Decompile.java` now marks CPU-control `8000..8fff` and Venus-MMIO
`9c000000..9c03ffff` volatile, uninitialized read/write memory, with no fabricated
device values. Reviewed serial/ADC prototypes retain native register arguments.
`work/gm5-systemic-volatile-decompilation-2` exports 21 focused functions with no
creation/decompiler failures, user-op/bad-data/warning/stack markers. Independent
GNU verification matches 1362 instructions/3797 bytes. It retains both concrete
store sequences, but this remains automatic pseudocode, not full C equivalence.

Reviewed `research/decompiled/gm5_systemic_io.c` preserves the three original
port-configure/read/write bodies with external bus bindings. Nine compiled C
controls match actual original CPU outputs, guards and complete serial model
state/counters at `work/gm5-systemic-c-1/summary.json`. The hardware contract is
an explicit shared model; physical behavior, CPU flags/ABI and concurrency are
outside that proof. See [serial evidence](gm5-systemic-emulation.md) for scope,
the original timeout behaviors and reproduction.

## Reviewed complete ADC-reader body

`research/decompiled/gm5_adc_io.c` reconstructs original `40252eba` with explicit
8/16/32-bit bus callbacks, target-address sample output and semaphore boundaries.
It includes bank selection, enable/busy/continuous branches, channel-limit and
result-pointer tables, bounded polling and cancellation. It preserves the
original behavior rather than adding validation absent from that function.

`tools/gm5_adc_c.py` passes 22 differential cases at
`work/gm5-adc-reviewed-c-2/summary.json`, compiled with C99, `-O2`, warnings as
errors, AddressSanitizer and UndefinedBehaviorSanitizer. Actual original CPU
instructions run with native semaphore3; the portable C uses explicit lock
callbacks. Returns, all 96 output/guard bytes, alternate-bank storage and the
complete AD0 device state/counters agree. Native preserved registers/SP, stack
guard, semaphore entry/exit and protected ROM are checked separately.

Concrete preserved behaviors include:

- Count 0 still scans through the AD0 bank's last channel and copies one result;
  count 1 at channel 2 also scans through channel 11 but copies only channel 2.
- AD0 polling succeeds at 1001 busy responses. At 1002, completion occurs during
  cleanup but the original function still returns 0. Longer/stuck conversion
  is cancelled and returns 0.
- AD1's busy branch can copy one cached result before returning 0, even with
  its separate enable word unset.
- Enabled AD1/AD2 continuous branches copy cached results and skip conversion;
  null table entries at the bank tail are skipped.

AD0 conversion remains the same explicit abstract model. AD1/AD2 cases use
declared static controls/results/enables for refusal, busy and continuous paths;
their conversion engines, physical registers/clocks/timing and concurrency are
not verified. Noncontinuous AD1/AD2 conversion and unsupported parameter/device
states remain outside the differential evidence. The reviewed complete body is
not a claim of complete input-space equivalence, recovered original source or
complete firmware decompilation.

The separate [complete ADC snapshot integration](gm5-adc-state-emulation.md)
now lets the unchanged original reader run in the two-CPU startup history
without resetting pending conversions between slices. Native scan, cache-copy
and timeout/cancellation evidence is checked independently. It extends emulator
state support rather than the input-space coverage of the22-case C proof.

The later [AD1/AD2 scan adapters](gm5-adc-bank-emulation.md) execute original
AD1 startup conversions and native timeout/cancellation with all bank states
retained. Native input/state auditing and adapter tests are additional evidence;
they do not expand the22-case reviewed-reader C differential proof. AD2's new
conversion adapter has native instruction controls, while its original startup
reader has not yet been reached in this history.

Attempt 1 matched CPU/C outputs but UBSan reported invalid intermediate pointer
arithmetic in the test adapter. Its diagnostics/source snapshots are retained
and it is excluded from sanitizer-clean evidence. Attempt 2 adds only bounded
offsets to the arrays, compiles immutable source snapshots with sanitizer
recovery disabled, and rejects nonempty control stderr. All 22 controls must
pass those checks for its report to be written.

```sh
python3 tools/gm5_adc_c.py --out work/gm5-adc-reviewed-c-new --sanitize
```

## ARM graphics event-mask helpers

Four original ARM helpers, `55fc8`, `55fea`, `5600c` and `5601c`, now have
manual C translations in `research/decompiled/gm5_arm_graphics_events.c`.
Thirty-two native run/step controls compare mask-shadow transitions, ordered
halfword MMIO stores and preserved caller state against compiled C. Host
ASan/UBSan recovery is disabled and every control's stderr must be empty.
The retained receipt is
`work/gm5-graphics-event-c-controls-2/summary.json`.

The C controls observe native writes without hardware effects. They prove the
bounded CPU translations independently of the separate inferred event-latch
model. They do not prove physical interrupt/acknowledgment semantics, GPU
command execution, LCD output or full firmware decompilation. See the
[graphics event record](gm5-graphics-event-control.md).

## ARM program selection and OpenVG matrix helpers

`research/decompiled/gm5_arm_program_select.c` translates the explicit original
CPU fragment `2db0e..2db6c`. Sixteen native run/step controls compare its command
words, selector-cache writes, conditional bit31 behavior and caller state with
sanitized C. This is [CPU emission](gm5-graphics-program-fetch.md), not a GPU
instruction decoder or a complete enclosing function.

`research/decompiled/gm5_arm_vg_matrix.c` translates original matrix-storage,
identity, flag and data-selection helpers. Fifty-four native controls cover
the constructor fragment, four official OpenVG modes, raw float words, exact
aliases and lazy ROM identity selection. These
[coordinate-transform objects](gm5-arm-vg-matrices.md) distinguish UI fill/stroke
state from an EIR capture-color transform. They add bounded reviewed C; full
firmware source equivalence and GPU rendering remain unfinished.

## Reviewed deferred-request initialization

`research/decompiled/gm5_kernel_deferred_list.c` reconstructs the storage
operations in original `7be06eea`: initialize the first list head, clear its
flags and clear subsequent configured slots. CPU/config lookup and a stable
configuration are explicit external inputs to this host C model. It is not
injected into startup.

The actual CPU0 configuration has one slot. The original18-instruction caller/
initializer control is compared with compiled C in the SSD's private
`gm5-deferred-list-audit-4`. All21 retained storage regions, caller ABI and exact
native CALL scratch agree with the bounded oracle. Multi-slot configurations,
interrupt timing and full cold boot are unverified. This missing initializer
explains a retained emulator list-head fault; it does not establish the cause
of the camera's withdrawn LUT diagnostic failure. See
[the transport investigation](gm5-stock-filesystem-transport.md).

## Shaded-resource painter dispatch (November 27)

`research/decompiled/gm5_shaded_resource.c` reconstructs original `402924f2`'s
mode selection, two-color record reads and argument normalization. The native
bitmap/shaded renderer imports remain opaque. Six controls of the compiled C
agree with192 original instructions up to the chosen painter entry, including
wide input truncation and byte-mode normalization. See the
[functional display investigation](gm5-functional-display.md) and
`evidence/gm5-functional-display.json`. This unit helps explain the missed
LUT-label route; it is not a translation of the GPU or the complete UI.

## Native display-buffer rotation (November 27)

`research/decompiled/gm5_display_buffer_cycle.c` reconstructs original
`7bce9f2e`, called through `7bcf7067`. It selects slots0..2 from three native
five-word arrays, writes the three outputs in order, increments the unsigned
cursor and returns it. These words are two buffer addresses and an ownership
handle in the native initializer; they are not three decoded pictures.

The original reloads its cursor before every lookup. The C preserves those
reloads, including when an output aliases the cursor, another output or an
array word. Eleven compiled-C/native comparisons cover ordinary cycling,
`0xfffffffe`/`0xffffffff` wrap, shared outputs and those aliases. All385 native
instructions agree, with preserved native caller registers and output guards.
The C is checked under undefined-behavior sanitization. Receipt:
`gm5-display-buffer-cycle-c-native-1`.

This pure metadata helper neither allocates nor draws buffers. The native
video startup that fills its arrays is a separate scheduler/peer-service
dependency; the translation supplies no missing startup or hardware behavior.

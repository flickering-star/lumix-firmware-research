# Independent AD1/AD2 scan state and original AD1 startup

The [two-processor startup](gm5-dual-kernel-emulation.md) now executes the
original AD1 scan, copy and timeout paths beyond9c005232. AD0 progress is
preserved and AD2 has a separate complete state. The adapters model the common
driver-observed scan subset; physical ADC behavior, continuous mode, special
acquisition controls and complete LCD startup remain unverified.

## Native initialization and adapter scope

Earlier original code already wrote1 to both5290/5292 enable words. The saved
strict board range9c005290+4 contains `01000100`, with all four bytes marked
written. Those values, initialization bits and counters are retained. The new
bank models cover only AD1's5230..5241 and AD2's5260..526b; they do not replace
the enable words or change their state on the host.

The original reader's limits at404c4ff4 are12/7/4. AD1's initialized pointer
table at70a68ff4 selects seven halfwords5234..5240 and then null entries; AD2
selects four halfwords5264..526a. `adc_bank_model.c` reuses the unchanged AD0
scan core behind strict bank-address/channel bounds. Each bank has its own
samples, latency, stuck setting, pending conversion, results and cumulative
counters. Reads of one bank do not advance another.

New banks begin in the declared model state: idle control0, last channel0,
unconverted resultsffff and zero operations. That starting state and the
synthetic samples are unmeasured assumptions, not physical reset values.
Original range/control/start/poll/copy/cancel instructions execute. Unsupported
widths, ranges, result writes, continuous and special control modes stop.
Sixteen-bit storage does not establish physical resolution or voltage scaling.

The separate backend is
`work/toolchain/gm5-adc-banks-v1/gm5-mn103-sim-adc_banks_v1`, SHA256
`8d75bb00224136d30f9405b9cc680e6dd14c29004e8ca96419c330b403e9df5e`.
Its build freezes21 prior object/library files, including the AD0 core, and
keeps the older executable unchanged. The device binding and new adapter are
compiled separately; the runner is linked with their optional commands.
Fifteen exact build-source snapshots are retained. GNU CPU semantics and
firmware bytes are unchanged.

## Complete state across CPU slices

Frontend `adc1` and `adc2` accept exactly7/4 explicit samples and the bounded
`busy_reads`, `stuck`, `snapshot`, `state` and `sha256` contract. A complete
snapshot is132 bytes: four-byte bank tag `AD11` or `AD21`, followed by the
unchanged [128-byte AD0-core format](gm5-adc-state-emulation.md).

The core's `ADC1` magic identifies its format version; the outer tag identifies
the bank. Inactive core channel slots have zero samples and ffff results. Load
validates bank, immutable profile, phase, actual7/4-channel bounds, padding and
conversion counts atomically. It preserves the event-log handle. Truncated,
trailing, wrong-bank, malformed and error states cannot authorize continuation.

`ADC1`/`ADC2` configure separate devices; corresponding `_LOAD` commands
precede execution and `_SAVE` follows it. Files are `adc1-state.bin` and
`adc2-state.bin`, with separate event logs. Reports explicitly wrap the shared
scan-core report rather than presenting it as a physical specification.
Ordinary maps, dumps, injected bytes/images, register recorders and strict
board devices cannot overlap these windows. Coherent restore carries both
banks; load-only task-frame restoration checks them unchanged. Discarding
state or silently reinitializing a bank is refused.

## Original startup evidence

`--startup-adc-banks-inputs` is accepted only at the actual first AD1 read,
CPU0 Task7 at40252efb, with original reader bytes, intact native enable words,
complete prior AD0 state and no existing AD1/AD2 model. The file declares both
sample profiles. Wrong CPU/caller, reinitialization, mixed input flags, invalid
profile shape or changed enable provenance is refused.

Apps221..227 each execute43 original instructions and stop immediately after
the AD1 start at40252fd3. They save pending control89, last6, remaining2, three
reads/three writes and one start. Apps228..234 resume those exact states:

- Six normal controls execute439 instructions. All seven results are converted;
  the first sample is copied to the original destination709c7ec2. Semaphore3 is
  released by original code.
- The stuck-AD1 control executes9331 instructions. The original timeout cancels
  at40252fee, with no sample copy. The sample buffer retains its prior value.
- AD0 remains byte-for-byte unchanged, including the earlier stuck history.
  AD2 remains idle even in the independently stuck-AD2 profile.

The original **saved count parameter is0**, atSP+10. D1 is already1 at the
stopped read because the reader reused it as the bank selector. Earlier notes
inferred count1 from that register; this corrects that inference. The original
reader still copies one result for count0, as the earlier
[reviewed C evidence](gm5-decompilation.md#reviewed-complete-adc-reader-body)
shows. The saved output pointer is independently read fromSP+4.

Independent `gm5_startup_adc_banks_audit.py` checks14 executions/12266
instructions and717 file pins. It reconstructs complete initial CPU/maps/
images/device state, checks all32 resulting registers, independently packs
both132-byte bank states and verifies native events, sample and semaphore
effects. It checks unchanged AD0, peer stack/context and unrelated devices.
The board snapshot changes only its read counter for the actual enable read.
Output comparison explicitly excludes60 bytes of active caller stack scratch
at709c7e5c. The sample destination is outside that exclusion. This is native/
state evidence, not a new complete firmware-C proof.

## Validation and next boundary

Fifty-eight targeted backend/model/interrupt/restore controls pass. Five new
tests cover host state under ASan/UBSan, every native fast/step split boundary
with three independently pending banks, cancellation, malformed states,
overlaps, unsupported operations and exact older-backend AD0 results. A later
34-test continuation suite passes, including two new bank-activation/profile
refusal methods. These suites overlap; their counts are not additive. A full
repository run is not claimed.

Further startup performs a second AD1 scan and reaches original40013a24,
which reads9c015030 before toggling bit9. The word lies in an **uninitialized
interior hole** of retained strict board range9c015020+24. Apps235..241 retain
that device error and are never resumed. Fresh Apps242..248 stop before the
read. The next contract must preserve all prior board bytes, initialization
and counters while accounting for the missing initial word. No zero/ready
value is supplied. AD2 conversion is covered by native instruction controls;
this startup history has not requested one. Graphics context70a92e24 and
surface7036924c remain zero; complete boot, SD delivery and LCD remain open.

Private evidence on X9 Pro includes `gm5-adc-banks-source-preservation-1`,
`toolchain/gm5-adc-banks-v1`, `gm5-adc-banks-host-controls-1`,
`gm5-startup-adc-bank-inputs-1`, `gm5-startup-adc-banks-audit-1`,
`gm5-startup-reset-word-boundary-1`, Apps221..248 and both test logs. No camera,
card, settings or firmware package was changed.

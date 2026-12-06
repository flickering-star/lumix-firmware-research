# GX9 Dual I.S. 2 investigation

For the consolidated interface layouts, command encodings, model bindings and
porting dependencies, use the [protocol and porting specification](lumix-dualis2-protocol.md)
and its [machine-readable map](../research/protocols/lumix-dualis2.json).
This file retains the detailed investigation and evidence history.

November30 correction: peer pointer`0x0ffc0014` is ARM secondary
(`workspace+0x5208`), while`0x0ffc0018` is ARM primary (`+0x46cc`). Historical
sample-handler references called the former "primary"; retain their relative
offsets on peer0014, not ARM BODY`+0x3c`. The
[bidirectional exchange trace](gx9-is-mailbox-exchange.md) pins the publisher,
both queue directions, outgoing checksum and five further C reconstructions.

The GX9 contains negotiation and control branches shared with a Dual I.S. 2
body, but a working upgrade has not been established. The first unchanged-code
comparisons identify a concrete body-mode difference. They do not establish
equivalent gyro hardware, actuators, calibration or correction performance.

## Reference and official baseline

Panasonic's [compatibility table](https://av.jpn.support.panasonic.com/support/global/cs/dsc/connect/dual_is.html)
places GX9/GX8/GX80/GX85 in the Dual I.S. group, separate from G9 and other
Dual I.S. 2 bodies. For the Nocticron H-NS043, it lists firmware 1.2 for
Dual I.S. and 1.3 for Dual I.S. 2. A newer lens firmware alone therefore does
not upgrade a GX9 body.

Rechecked on 2026-11-24: the table still separates GX9 from the Dual I.S. 2
bodies. Panasonic's [GX9 update page](https://av.jpn.support.panasonic.com/support/global/cs/dsc/download/fts/dl/gx9.html)
still lists version 1.5 (2020-07-21); its change notes describe lens stability
and do not announce a Dual I.S. 2 upgrade.

The G9 comparison uses [flwrgirl/lumix-g9-firmware](https://github.com/flwrgirl/lumix-g9-firmware/tree/34b7cb5beb09e04602cbff3ee67ea0ab4f1314b8) at the pinned commit. No manufacturer firmware or private captures are included.

## Unchanged GX9 code

The complete 1.4 and 1.5 main programs are the independently hash-checked
components from the [existing decoder](gx9-firmware-decryption.md).
Both have CPU base `03e80000`.

| Role | GX9 1.4 | GX9 1.5 |
| --- | --- | --- |
| E0 FD descriptor constructor | `0403a6e0` | `0403a6e0` |
| Parameter helper | `041856b6` | `041856ba` |
| Body-mode getter | `041c413c` | `041c4140` |
| Initialization admission gate | `04185648` | `0418564c` |
| Gate/constructor table pairs | `0461b458`, `0461b4e8` | `0461b498`, `0461b528` |

The original GX9 mode getter returns **1** under the unchanged original ROM
configuration. The G9 reference's original getter returns **2**. GX9 has
separate branches testing these values. This is a useful software lead, not
proof that changing one return instruction would safely implement Dual I.S. 2.

GX9 reads capability bytes through state `0634fcb8+4d4`, and the lens version
through `+4d0`. Its parameter helper already selects layout 2 when capability
bit 2 or 3 is set. Additional capability bits extend the parameter. With the
reference newer-lens capability word `04e5`, it produces parameter **6**:
descriptor command `e0fd`, parameter `0006`. These are descriptor fields;
electrical byte framing and entry into the lens's negotiation context are
not executed by this probe.

The gate skips the following constructor when `capabilities & 141c` is zero,
unless lens version is at least `2200` and extra capability-byte bit 0 is set.
Thus calling the constructor directly with an older capability word must not
be reported as a command the camera necessarily sends to that lens.

The mode distinction affects state beyond the parameter: unchanged GX9 sets
the first layout-ready word at `0634fcb8+be4`; the separate `+be8` word is
untouched. The G9 reference's mode-2 path selects its second word. A matching
wire-layout number therefore does not prove a matching body algorithm.

## Native validation

[The probe](../tools/gx9_is_negotiation_probe.py) executes original instructions
with a fresh Cortex-A7 CPU fixture for each call. The complete program and ROM
configuration stay read-only and unchanged. Capability/version pointers, input
bytes, request type, table cursor, descriptor storage and caller state are
explicit fixtures. No firmware function return, controller acknowledgement,
device register or successful boot is substituted.

The first retained run passes **220 native stages / 12,122 instructions**:

* 192 constructor calls across both firmware versions, capability boundaries,
  extra-byte/version conditions, zero/A5 storage and run/step execution.
* Four original mode-getter calls, with both CPU execution modes per version.
* Sixteen admission-gate calls, using both original gate/constructor table pairs.
* Eight missing-input/read-only-output controls, which stop at their original
  native memory accesses.

Checks cover every descriptor byte, both layout-ready words, unchanged metadata
and complete program bytes, stack restoration and preserved caller registers.
The gate probe is a bounded function call: the surrounding initialization
dispatcher and following handler do not execute. No complete lens transaction,
control loop or physical camera test is claimed.

```sh
work/arm-emulator-venv/bin/python tools/gx9_is_negotiation_probe.py \
  --decoded14 /path/to/gx9-components-v14-decoded \
  --decoded15 /path/to/gx9-components-v15-decoded \
  --out /path/to/new-private-gx9-is-negotiation-run
```

Each input folder must contain the exact decoded `program.plaintext.bin`.
The output directory must be new. The compact
[evidence record](../evidence/gx9-is-negotiation-native.json) pins the full
private receipt and source. No camera connection is needed.

## Original weight and control path

The next unchanged-code proof executes the complete native weight producer,
its original packed-word setter and the complete control caller continuously
in one CPU. No host readback is copied back between those functions. The
[authored assembly caller](../research/gx9_is_call_fixture.S) supplies explicit
CPU floating-point access and ordinary calls; it is never installed in camera
firmware. The original AF helper and descriptor constructors execute too.

| Role | GX9 1.4 | GX9 1.5 |
| --- | --- | --- |
| Complete control caller | `0418114e` | `04181152` |
| Weight producer | `041c22a0` | `041c22a4` |
| Weight-byte / bit15 setter | `04185232` | `04185236` |
| Bits13/12/14 setter | `04185268` | `0418526c` |
| Body double / Q20 coefficient store | `04139374` | `04139378` |

GX9 already has the numerical sharing rule found in the G9 reference. With
supplied processing mode6, submode2 and unsigned pair1000/3000, original code
produces target byte150, packed word`8096`, body coefficient0.25 and Q20
value262144. Its actual `6010` control descriptor has14 payload bytes and
includes that exact word. The unsigned pair's physical units remain unverified.
The later [producer checks](#native-input-production-and-controller-backing)
execute bounded producers without establishing actual startup values or a
physical control loop.

The CPU uses the original bounds, one-count transition step, divisor200 and
Q20 multiplier1048576. Other controls cover inactive modes, unit-coefficient
fallback, pending input, zero endpoint ratios and separate flag bits. Prior
payload bytes6..9, AF/iris values, metadata and output backing are explicit
fixtures; this does not execute physical lens transport or stabilization.

Both releases retain the same distinction between legacy12-byte and
capability-selected14-byte cooperative control. Prefix variants select
`6011`; separate generic branches select`6080/6081`. GX9 also has its own
header-dependent state writes: header high byte1/2 marks a change, and the
cooperative constructors write2 to`05ecb4d4` for high byte1/2/ff. That field's
later consumer is not assigned a meaning here. It is another reason not to
substitute the G9 constructor wholesale.

The maintained [control probe](../tools/gx9_is_control_probe.py) passes
**308 native stages / 50,474 instructions**:128 complete packet calls,
136 continuous weight/packet chains,32 flag-setter calls and12 negative
controls. Checks compare complete descriptor/payload buffers, packed fields,
native state writes, numerical complements, stack and registers. The negative
controls retain missing input, read-only output and disabled-VFP boundaries.
No firmware function is replaced. See the
[control evidence](../evidence/gx9-is-control-native.json).

The first attempt's general-mode fixture pointed to the wrong pending word.
A fresh diagnostic stopped at the actual original read`05ecb328`; the
corrected fixture and fresh second run passed. The third run adds the
header-dependent branches and a read-only state control. Earlier failures and
passing receipts remain unchanged; no failed CPU state was resumed.

The maintained fourth run repeats those308 stages with corrected source
archiving. An absolute script path had bypassed the intended snapshot folder;
the old audit repeated that path mistake. The corrected audit requires the
exact relative source set and compares the actual private snapshots. It
rejects the earlier absolute-path receipt. The new native run and independent
audit pass; the earlier source is separately recovered by its exact hash.

## One-byte emulator experiment

[A separate probe](../tools/gx9_is_mode_probe.py) changes only the default
`MOVS R0,#1` to`MOVS R0,#2` in an **emulator input**. It produces no update
container and accesses no camera. The original ROM configuration is unchanged.
The byte sites are`041c4156` for1.4 and`041c415a` for1.5.

This is a counterfactual experiment, not proof of a safe upgrade. It confirms
that the mode affects actual native initialization decisions: a modern-lens
case takes a different cursor branch and the constructor writes the second
ready word at`state+be8`. The negotiated command/parameter and every other
descriptor byte remain unchanged. Legacy capability inputs retain the tested
fallback. The supplied initialization-table cursor, cached stage, requested
field and ready byte remain fixtures; the preceding dispatcher, selected next
handler, full startup and hardware do not execute.

The maintained second run passes **140 native stages / 5,736 instructions**:
128 stock/diagnostic consumer cases,8 constructor comparisons and4 expected
native input/output faults. Read-only second-ready-word storage fails at the
actual native write. The full
[mode evidence](../evidence/gx9-is-mode-native.json) records both input hashes,
the sole byte change and the limits. No diagnostic image is added to the
desktop updater or offered as a camera test build.

```sh
work/arm-emulator-venv/bin/python tools/gx9_is_control_probe.py \
  --out /path/to/new-private-gx9-control-run
work/arm-emulator-venv/bin/python tools/gx9_is_mode_probe.py \
  --out /path/to/new-private-gx9-mode-run
```

The control proof additionally requires Clang's ARM assembler. Both commands
accept the decoded-directory options shown above. All raw caller objects,
observations and reports belong in private output storage.

## Startup selection through the mode command

The next [native probe](../tools/gx9_is_initialization_probe.py) executes the
complete selection function at `04183ab4` (1.4) / `04183ab8` (1.5), followed
by the original `81 EE` constructor at `0403a74e`. Both run in one CPU with
continuous RAM. Original predicates, the task-state reader, selector and body
coefficient store execute; no firmware function return is substituted.

The supplied cursor references this function in the original ROM table.
Selection of that table during boot is still unproven. Lens metadata, cached
request state, status flags, the ratio pair and body-context backing remain
explicit synthetic inputs, rather than a captured startup session.

| Supplied case | Stock mode 1 | Emulator mode 2 |
| --- | --- | --- |
| Legacy capability `0001` | Requested mode `0` | Requested mode `0` |
| Reference capability `04e5` | Requested mode `0` | Requested mode `20` |
| Capability-bit control `0008`, pair 1000/3000 | Requested mode `0` | Requested mode `40`, lens byte 150 |

All mode numbers in the table are hexadecimal. In the `0008` control, the
native constructor packs parameter `9640`: mode `40` and lens byte `96`
(150 decimal). The body coefficient is 0.25, Q20 value 262144. The `04e5`
case takes a different original branch: parameter `0020`, output byte 200
and body coefficient 1.0 under its unchanged ROM configuration. These branches
must not be described as identical algorithms or interchangeable lens inputs.
The `0008` case is a capability-bit control, not a claim about a physical lens.

The maintained run passes **80 native stages / 23,692 instructions**: 72
complete selection/constructor chains and eight expected native boundaries.
It covers both releases and image variants, run/step execution, poisoned
storage, ratio endpoints, a cached-request change and two inhibit conditions.
Absent ratio data, read-only outputs and disabled floating point stop at their
native boundaries. An [independent host audit](../tools/gx9_is_initialization_audit.py)
checks the actual source snapshots, image hashes, complete buffers, arithmetic,
case coverage and incremental observations. See the
[initialization evidence](../evidence/gx9-is-initialization-native.json).

Two early host expectations were corrected without changing native code: a
zero cached-request word clears the requested mode rather than skipping its
write; the selector's pending-state rejection still writes output byte 200
while leaving the coefficient unchanged. Those failed observations remain
preserved. The maintained third run starts each case from a fresh CPU.

```sh
work/arm-emulator-venv/bin/python tools/gx9_is_initialization_probe.py \
  --out /path/to/new-private-gx9-initialization-run
work/arm-emulator-venv/bin/python tools/gx9_is_initialization_audit.py \
  --proof /path/to/new-private-gx9-initialization-run \
  --out /path/to/new-private-gx9-initialization-audit
```

## Native input production and controller backing

Static inspection identifies the 1.5 routine at `041c23e0`, called immediately
before the weight producer by the processing worker. Its stores at
`041c2630..041c263c` fill processing fields `+82/+84/+86/+88`. The two fields
used by the sharing calculation come from a limited/calculated intermediate
and the third output of the lens-state helper at `04184a90`. The surrounding
code reads original ROM limit tables and additional body/lens state.

The [ratio probe](../tools/gx9_is_ratio_probe.py) now executes that complete
producer, the original lens-state helper, square-root/division routines and
body-parameter stores, then the weight producer and complete `6010` packet
builder. These functions run continuously in one CPU without a host RAM handoff.
Both complete original program images and ROM configurations stay unchanged.

The lens calibration records are declared synthetic one-point tables. They
exercise the original lookup path without claiming to reproduce a particular
lens. Readiness, calibration values, a scale field and controller backing are
also explicit inputs. The producer writes the ratio fields itself. In the
baseline case it produces fields 813/1704, lens weight 135, body coefficient
0.325, Q20 value 340787 and a `6010` payload containing word `8087`. A separate
processing-flag case produces 650/1704, weight 144 and coefficient 0.28.
Those results do not assign physical units to the fields.

The maintained fourth run passes **34 native stages / 27,124 instructions**:
28 complete chains, covering both releases and run/step execution, and six
expected input/output faults. Controls change readiness, the supplied table
entry, the scale field and the processing flag, including a zero output.
Every declared RAM object is compared in full, including controller backing
and packet buffers. The failed first setup, before native execution, exposed
an overlapping fixture object; that duplicate was removed. Later runs preserve
the observed original context-pointer relation.

The [binding probe](../tools/gx9_is_context_binding_probe.py) executes the
original 15-instruction startup block at `0413ac68` / `0413ac6c`. With supplied
workspace base `B`, it sets primary context `B+46cc`, secondary context
`B+5208` and four other pointers, then clears the primary context's `+728`
tail word. Eight bounded-prefix cases and six native faults pass: **14 stages /
164 instructions**. The following initializer and preceding hardware setup
do not execute. The ratio probe uses this actual pointer relation.

An [independent audit](../tools/gx9_is_ratio_audit.py) uses integer square-root
bounds and rational arithmetic for the retained vectors. It checks the source
snapshots, original images, complete output objects, pointer binding and
observations without importing the native probe's numerical/packet oracle.
See the [ratio and binding evidence](../evidence/gx9-is-ratio-native.json).

```sh
work/arm-emulator-venv/bin/python tools/gx9_is_ratio_probe.py \
  --out /path/to/new-private-gx9-ratio-run
work/arm-emulator-venv/bin/python tools/gx9_is_context_binding_probe.py \
  --out /path/to/new-private-gx9-binding-run
work/arm-emulator-venv/bin/python tools/gx9_is_ratio_audit.py \
  --ratio /path/to/new-private-gx9-ratio-run \
  --binding /path/to/new-private-gx9-binding-run \
  --out /path/to/new-private-gx9-ratio-audit
```

The earlier
[inventory script](../tools/gx9_is_input_inventory.py) retains the inspected
windows and possible direct-call/literal references in private output. Its
halfword scan can also match data; it is not a complete proven call graph.

## Supplied reply through processing and control

The original `81 EE` completion parser at `0403a70e` reads nine bytes at
`062194c2`: a mode byte followed by two little-endian 32-bit words. It writes
state fields `+c82`, `+c84` and `+c88`. The completion bytes are input fixtures;
the probe does not assert that a lens sent them or accepted the command.

The [reply-chain probe](../tools/gx9_is_feedback_probe.py) continues through
the original application function, runtime mode decision, ratio producer,
weight producer and complete packet builder in one CPU. The initial processing
mode is zero. In the retained mode-0/mode-40 reply cases, original runtime
code produces processing mode 6, sets a cooperative-state bit, and constructs
the expected `6010` packet with weight 135.

**Stock mode-1 GX9 reaches that same tested processing mode and numerical
result.** This is an important limit on the earlier clues: the existence of
complementary weights or processing mode 6 does not distinguish Dual I.S. 2.
The emulator-only mode-2 change still affects the earlier startup decisions,
but does not change the tested final runtime buffers in these cases.

A supplied `20` reply takes a different path: application sets processing
mode 4 and enters additional body setup. The first reply-chain proof stops at
the first write to an undeclared parameter buffer at `06127e78`, before the
following runtime and ratio functions. That native stop remains preserved.
The later bounded body test below starts fresh with declared output RAM;
neither run supplies a physical controller completion or peer-ready bit.

The maintained third run passes **28 stages / 19,242 instructions**: 16 complete
chains, eight expected mode-20 setup boundaries, and four missing/read-only
reply controls. Both releases, variants and execution modes are covered.
The [independent reply audit](../tools/gx9_is_feedback_audit.py) compares every
fixture object against the independently audited ratio baseline and the
specific native reply/runtime changes. It checks the original instruction
that writes mode 6. Caller stacks are retained and hashed, with their register/
stack contract checked; internal stack bytes are not compared across distinct
call chains. See the [reply evidence](../evidence/gx9-is-feedback-native.json).

The first two complete-check attempts used the packet oracle's older fixed
cooperative word; native runtime had correctly changed it from `210d` to
`212d`. The corrected checker expects those actual bytes. Earlier observations
remain intact; the native functions were not changed to satisfy the check.

```sh
work/arm-emulator-venv/bin/python tools/gx9_is_feedback_probe.py \
  --out /path/to/new-private-gx9-feedback-run
work/arm-emulator-venv/bin/python tools/gx9_is_feedback_audit.py \
  --feedback /path/to/new-private-gx9-feedback-run \
  --ratio /path/to/new-private-gx9-ratio-run \
  --ratio-audit /path/to/new-private-gx9-ratio-audit \
  --out /path/to/new-private-gx9-feedback-audit
```

## Bounded mode-20 application now returns

The [body-setup probe](../tools/gx9_is_body_setup_probe.py) supplies the small
output record at `06127e78`, cached flags and the next ordinary status byte
read by the original code. It starts a fresh CPU from the original reply
parser, then executes the complete application call. No stopped CPU is resumed.

Under the declared processing-kind 0 / submode 2 inputs, the application
returns in processing mode 4. It copies twelve halfwords from processing
fields `+5a..+70` into the record, preserving the gap at record bytes `6..0f`.
The original helper also writes body gain 1048576 and computes a
rate scalar from unchanged ROM constants. The mode getter does not execute
on this path, and stock and diagnostic image variants produce the same
tested results.

The maintained third run passes **22 native stages / 5,496 instructions**:
16 complete parser/application calls across two releases, variants, parameter
ramps and storage patterns; six missing/read-only-record/status faults retain
their actual native boundaries. An independent host audit compares every
fixture object and the retained incremental observations. The first run's
host checker mistakenly selected the 1.5 literal addresses for a 1.4
diagnostic image; it was corrected using the explicit release profile. The
second fixture left the twelfth source field zero, so it did not distinguish
copying that field from clearing it. The third tags all twelve source fields.
Native code and ROM constants were unchanged; earlier observations are retained.

This closes a missing RAM fixture in that bounded call. The processing-kind 1
branch, actual calibration producer, preceding peer startup and physical
stabilization remain outside the proof. See the
[body/reference evidence](../evidence/gx9-is-body-reference-native.json).

## Complete G9 reference available for comparison

The [official G9 2.7 download](https://av.jpn.support.panasonic.com/support/global/cs/dsc/download/fts/dl/g9.html)
was retrieved into private SSD storage. Its complete ZIP and extracted BIN
match the hashes pinned by the earlier private PEN-F research. The new
[decoder](../tools/g9_reference_decode.py) reuses this repository's tested C
codec, reads the public decoder's literal key at the pinned Git commit, and
checks every complete plaintext against both the update directory and public
component manifest. It verifies all **48 nonempty components / 49 records**.
Key values and firmware outputs are excluded from public evidence.

The [independent audit](../tools/lumix_is_reference_audit.py) rehashes the actual
ZIP, BIN, upstream Git blobs and all decoded component files. It also verifies
two bounded original-code matches between both GX9 releases and G9:

| Original region | GX9 1.5 | G9 2.7 | Checked match |
| --- | --- | --- | --- |
| IS ROM configuration | `03f069c0` | `061269c0` | 64 identical bytes |
| Mode-20 parameter publication, after its literal load | `041c3b48` | `0628a926` | 50 identical bytes / 25 instructions |

The destination-pointer literal itself differs between bodies. These exact
matches establish those blocks only; they do not establish equivalent full
algorithms, controller firmware, sensors or mechanical performance. The
complete G9 image is now available locally for those deeper comparisons.

```sh
work/arm-emulator-venv/bin/python tools/g9_reference_decode.py \
  /path/to/G9___V27.zip --g9-repo /path/to/lumix-g9-firmware \
  --out /path/to/new-private-g9-decoded
work/arm-emulator-venv/bin/python tools/gx9_is_body_setup_probe.py \
  --out /path/to/new-private-gx9-body-run
work/arm-emulator-venv/bin/python tools/lumix_is_reference_audit.py \
  --body /path/to/new-private-gx9-body-run \
  --g9 /path/to/new-private-g9-decoded --zip /path/to/G9___V27.zip \
  --out /path/to/new-private-gx9-body-g9-audit
```

## Peer/controller startup remains unresolved

The context-binding block follows device-register operations and a shared-state
wait at `0413abec`. Its successful bounded execution does not prove that wait
completes, establish the peer's memory allocation or execute its control loop.
The [private inventory](../tools/gx9_is_peer_inventory.py) preserves the exact
startup windows and checks both GX9 releases' complete `apu_boot` / `apu_inst`
components. Those two components are unchanged between 1.4 and 1.5.

A further [guard inventory](../tools/gx9_is_peer_guard_inventory.py) checks
30 original ARM instruction operands across both releases. The examined
startup path checks header `+68` against `1234`, followed by workspace fields
`+130=1234`, `+31d8=5678`, `+4038=9012`, `+42c0=3456`, `+4474=7890` and
`+5c60=5678` (hexadecimal). The ROM-controlled bypass remains original code;
the post-peer initializer proof starts after these checks.

Each of the five values occurs exactly once as a little-endian word in the
original `apu_boot`: file offsets `1ff8`, `1ff0`, `2010`, `200c` and `2008`
respectively. This is a concrete location to trace for peer initialization.
The matching literals alone do not identify their consumers, prove that the
peer writes the guard fields, or establish its instruction set/address mapping.
The subsequent code cross-check below identifies their static consumers.
See [static guard evidence](../evidence/gx9-is-peer-guard-literals.json).

The [peer exporter](../tools/gx9_is_peer_static_probe.py) and
[independent startup audit](../tools/gx9_is_peer_startup_audit.py) now identify
32-bit little-endian **Xtensa code with windowed calls**. Two original unwind
CIEs describe return register 0 and stack register 1. All 170 original FDE
entries decode as `ENTRY a1,...` with an independent GNU decoder: 140 functions
map into `apu_boot` at code base `13e20400`, and 30 into `apu_inst` at
`0ffe0000`. This identifies the software instruction family; the exact physical
core configuration remains unresolved.

The original function at `13e22ed8` contains the actual guard and header stores.
Its 126 instructions are inspected statically; 44 ARM startup instructions are
also checked across the two releases. Header `+54` receives `710`, so ARM's
workspace pointer becomes `7c1c0710`. Applying the corresponding peer-local
base `0ffc0000` makes all six guard addresses and these four controller pointers
agree exactly with ARM's own binder:

| Pointer | Workspace offset | Peer view | ARM view |
| --- | --- | --- | --- |
| Primary context | `46cc` | `0ffc4ddc` | `7c1c4ddc` |
| Secondary context | `5208` | `0ffc5918` | `7c1c5918` |
| Auxiliary context | `4df8` | `0ffc5508` | `7c1c5508` |
| Auxiliary context | `5000` | `0ffc5710` | `7c1c5710` |

All numbers in these tables are hexadecimal. This is agreement between original
software interfaces, not an executed physical aliasing or coherence test.
The header is a separate object whose pointer ARM publishes at shared `+8`.
Its first word points to auxiliary SRAM at `7c1c8f00`; that value must not be
mistaken for the header object's address.

The reset prefix writes 1 to peer-local `0ffc0000` and waits for 2. ARM's start
helper polls 1, writes 2 and then waits for a value greater than 2. The later
publisher clears the header-pointer slot, writes marker `2100`, waits for a
nonzero header pointer, fills the header and eventually writes 1 to
`0ffc0004`. ARM waits on the corresponding `7c1c0004` before checking the
header/guards. Before reading/writing the header, peer helpers loop over
64-byte cache lines using `DHI` / `DHWB`. These original waits and cache
operations have **not** been executed together.

The [small GNU decoder](../tools/gx9_xtensa_decoder_build.py) compiles unchanged
Binutils 2.42 Xtensa sources, verifying every compiled GNU dependency against
the pinned archive. Its wrapper requires exact decode/re-encode identity.
That catches a real limitation: the generic GNU configuration reports the
unsupported encoding at `13e22eee` as opcode zero (`EXCW`), but cannot reproduce
its original bytes. It is rejected explicitly; no no-op or successful target
instruction is substituted. A subsequent independent EXPSTATE table check
identifies this encoding below; the original GNU rejection remains intact.
The actual exported-state hardware behavior remains unverified. The separate linear reset window
also stops at `13e20861` after an unconditional jump; its actual branch target
is `13e20865`, so the linear stop is not evidence of an executed fault.

The maintained third export represents local SRAM as uninitialized volatile
data, separate from boot code. Earlier candidate alias views and failed host/
linear-window attempts remain diagnostic records. The audit checks complete
original components, archived source/tool dependencies, instruction bytes,
unwind entries, PC-relative literals and conditional store dependencies. No
Xtensa CPU, register-window behavior, device, cache or successful wait is modeled.
See [peer startup evidence](../evidence/gx9-is-peer-startup-static.json).

The pinned G9 component manifest instead names `apu0_code_i/e` and
`apu0_data_i/e`. Component names and sizes alone do not establish a different
CPU architecture or an incompatible control algorithm; they do prevent treating
the two update component layouts as interchangeable without further work.
No G9 peer code has been installed or emulated as a GX9 device model.

The [controller-layout inspection](../tools/lumix_is_controller_layout.py)
also checks ten original instruction operands around startup. It identifies
concrete interface differences:

| Interface detail | GX9 1.5 | G9 2.7 |
| --- | --- | --- |
| Header bytes cleared before startup | `6c` | `48` |
| Header field holding the workspace offset | `+54` | `+30` |
| Scale applied to that offset | 1 | 2 |
| Primary context offset in workspace | `46cc` | `46c8` |
| Secondary context offset | `5208` | `51f8` |

Numbers except the scale are hexadecimal. This is static interface evidence;
the original ready-state waits and device-register behavior do not execute.
The differences show why a controller blob or pointer layout cannot simply
be copied between bodies. They do not establish whether GX9's own controller
already supports the additional negotiation path.

## EXPSTATE encodings, interrupt trigger and sample mailbox

Three original instructions that the generic GNU configuration rejects now
decode and re-encode exactly using an **unchanged QEMU generated Xtensa table**:

| Original address | Original bytes | Table instruction |
| --- | --- | --- |
| `13e22eee` | `50e6f3` | `WUR.EXPSTATE a5` |
| `0ffe1a9a` | `00120e` | `CLRB_EXPSTATE 0` |
| `0ffe1ba3` | `00100e` | `SETB_EXPSTATE 0` |

The [additional decoder builder](../tools/gx9_xtensa_expstate_decoder_build.py)
pins the original [QEMU sample_controller table](https://github.com/qemu/qemu/blob/ae35f033b874c627d81d51070187fbf55f0bf1a7/target/xtensa/core-sample_controller/xtensa-modules.c.inc)
by Git blob and SHA-256. It compiles that table against unchanged,
archive-verified GNU ISA support. It supplies only the additional EXPSTATE
encodings in the combined inspection; the original GNU decoder remains primary
and still rejects all three. This does not identify the physical GX9 core as
sample_controller or install a QEMU CPU/device model.

Ghidra's earlier `WUR a5,PS` display is misleading: the instruction addresses
**user register 230**, whereas PS belongs to the special-register namespace.
The original QEMU table names this user register EXPSTATE. Cadence's
[ISA summary](https://www.cadence.com/content/dam/cadence-www/global/en_US/documents/tools/silicon-solutions/compute-ip/isa-summary.pdf)
documents the separate user-register access format. Encoding identification
does not establish the GX9 hardware connections or side effects of its exported
state bits.

The new [inventory](../tools/gx9_is_peer_expstate_inventory.py) follows
**9,748 statically reachable instruction nodes in the 170 original unwind
functions**, retaining conditional edges and hardware-loop backedges. Of these,
9,680 agree in opcode, length and operand values/roles between the two tables;
the additional table rejects 65 original instructions, for which GNU remains
authoritative. Three use the independently verified EXPSTATE encodings. No
decoder boundary remains within these reviewed function graphs. Functions
without unwind records, hardware behavior and dynamic indirect targets are
separate coverage questions.

The [independent audit](../tools/gx9_is_peer_expstate_audit.py) re-decodes every
exported instruction from the complete original components, checks four
additional assembly helpers (61 instructions), 61 specific peer operands and
22 original ARM instructions across both releases. It establishes these static
software connections:

```text
Startup: register callback 0ffe2aac for interrupt 3; request enable mask 8
    callback writes 1 to shared flag 0ffc001c
    waiting loop 0ffe2abc observes 1, clears it, calls cycle 0ffe2000
    cycle calls bank consumer 0ffe0760, then sample handler 0ffe1a94
```

Startup helper `13e2302c` supplies callback index 3 and pointer `0ffe2aac`.
The original priority-table byte is 1, satisfying the registrar's below-3
condition; the reviewed registration branch writes callback slot `13e279d0`
and argument 3 at `13e279d4`. Its enable helper writes INTENABLE using mask 8.
This locates the software trigger producer; it does not prove that a physical
interrupt was delivered or identify the external event that causes it.

The sample handler polls this concrete mailbox:

| Field | Peer view | Software-corresponding ARM view | Interpretation from original instructions |
| --- | --- | --- | --- |
| Fifteen 16-bit data words | `0ffc8fe0..0ffc8ffe` | `7c1c8fe0..7c1c8ffe` | Thirty data bytes; physical units/source unverified. |
| Status halfword | `0ffc8ffe` | `7c1c8ffe` | A nonzero low byte satisfies its ready wait; low seven bits hold the checksum. |
| Error flag | `0ffc00e4` | `7c1c00e4` | Set to 1 by the checksum mismatch branch. |
| Error signal | `0ffc0010` | `7c1c0010` | Set to 1 on that branch, together with EXPSTATE bit 0. |

The checksum is `(sum(words) + (sum(words) >> 8)) & 0x7f`. The handler copies
data into its controller structures **before** taking the checksum branch;
the check must not be described as preventing all bad-data copies. It clears
the status halfword after handling. A nonzero high status byte also selects
a call to the four-halfword ring publisher `0ffe18a0`. The caller later clears
error flag`0ffc00e4` at`0ffe28bf`, after building the outgoing frame; the
separate error signal`0ffc0010` is not assumed cleared by that store.

ARM's original auxiliary-buffer getter `040e0746` returns `7c1c8f00`, matching
the peer's base plus the already established software address correspondence.
Its error consumer at `04138eee` (1.4) / `04138ef2` (1.5) tests
`7c1c0010 == 1` and can OR bit 1 into the halfword at `7f083008`. This links
the peer error signal to a concrete ARM peripheral request in code, without
claiming measured aliasing, cache coherence or a successful peripheral action.

Maintained private outputs are
`work/goal-20261124/gx9-is-peer-expstate-inventory-2` and
`gx9-is-peer-expstate-audit-2`, with decoder build
`work/toolchain/xtensa-qemu-controller-decoder-4`. Earlier attempts are retained.
The [portable audit](../evidence/gx9-is-peer-expstate-static.json) records the
exact source/decoder/component pins. No peer CPU, physical interrupt, normal
mailbox producer or complete startup/control loop has executed. No native ARM
backend, original firmware, updater target or camera-test package changed.

## Bounded paired reset/ARM exchange now executes in a declared model

Original peer reset instructions and the original ARM software-handshake suffix
now run together, using an **authored common-ISA interpreter for the peer** and
the unchanged validated Cortex-A7 backend for ARM. This is a new execution
model, not identification or validation of the complete physical GX9 Xtensa
configuration. The earlier EXPSTATE and control-loop inventories remain static
evidence; those later paths have not executed in this run.

The [interpreter](../tools/gx9_xtensa_execution.py) keeps physical register
backing and window state, rejects undefined registers and undeclared/protected
memory, and stops at unsupported instructions and cache/device operations.
The [window comparison](../tools/gx9_xtensa_window_reference.py) compiles the
unchanged [QEMU window helpers](https://github.com/qemu/qemu/blob/ae35f033b874c627d81d51070187fbf55f0bf1a7/target/xtensa/win_helper.c)
with a small authored host field adapter. Its 1,440 comparisons check entry,
return, window rotation, illegal returns, overflow and underflow across 32- and
64-register hypotheses. Exception hooks retain the original helpers'
pre-dispatch state and stop; they do not supply a spill or exception handler.
This checks that window model, rather than every implemented instruction or
the target's actual register count.

The [paired probe](../tools/gx9_is_paired_startup_probe.py) has explicit entry
boundaries:

| Side | Entry and declared context |
| --- | --- |
| Peer | Original reset vector at `13e20408`, which loads the destination from `13e20404` and jumps indirectly to `13e2084c`. Register backing begins undefined; reset-prefix PS is an explicit zero-valued hypothesis. |
| ARM | Original software-polling suffix at `040e2488`, **after device setup which does not execute**. Its four live inputs are `r0=7c1c0000`, `r2=7c140720`, `r7=0`, `r8=1`. This is not a full invocation of the containing hardware-start function. |
| Shared bridge | Peer `0ffc0000..0ffd0000` corresponds to ARM `7c1c0000..7c1d0000`. Only actual instruction stores are copied between views. The bridge's immediate visibility is a declared model, not measured physical aliasing/cache coherence. |
| Peripheral outputs | Stores to `7c140720` and `7c14076c` are write-only captures. They provide no read value, device effect, clock response or completion. |

Under that contract, original code performs the first exchange:

```text
peer reset:  shared[0] = 1
ARM suffix: observe 1, perform its original captured stores, shared[0] = 2
peer reset: observe 2, write INTENABLE=0 and VECBASE=13e20600
peer stops: IIU a3,0 at 13e20878
ARM remains waiting for shared[0] > 2
```

`IIU` remains an unsupported cache-operation boundary. It is never replaced by
a no-op or a successful response. The later ready word at shared `+4`, header
pointer, guard publication and controller loop do not become ready in this
experiment. No peer-ready, initialized controller or firmware function result
is supplied.

Maintained `work/goal-20261124/gx9-is-paired-startup-model-2` contains fifteen
cases: eight first exchanges across ARM firmware 1.4/1.5, 32/64-register
hypotheses and both single-step schedules; five missing/protected-memory
controls; and two absent-participant controls. With ARM absent, peer code keeps
waiting at value 1; with peer absent, ARM keeps waiting at zero. No participant
is replaced by a success value. The read-only ARM case has actual Unicorn page
protection as well as the byte-level guard. Model1 is retained; its positive
results match, but its read-only negative initially had only the byte guard.

The [independent audit](../tools/gx9_is_paired_startup_audit.py) replays all
1,440 original QEMU helper comparisons, re-decodes the executed peer prefix,
checks sixteen ARM operands across both images, and reconstructs **all
1,835,008 retained shared-output bytes** from ordered original stores. It
checks unchanged complete original code and the exact ARM library, with no
firmware function substitution. Totals are 550 ARM instructions and 551
interpreted peer instructions, including the negative/wait cases.

The [portable result](../evidence/gx9-is-paired-startup-model.json) pins the
model, caller contract, source archives, window reference and actual output
audit. Maintained independent audit is
`work/goal-20261124/gx9-is-paired-startup-audit-2`; audit1 retained an incorrect
direct-jump expectation which was corrected against the original vector,
without changing execution results. Survey1 refused the default ARM library;
survey2 ran with the required pinned backend. No stopped CPU was resumed with
injected state.

To reproduce with the same pinned local inputs and a fresh output:

```sh
LIBUNICORN_PATH=work/toolchain/unicorn-arm-it-hooks-2bf1098-2/build \
work/arm-emulator-venv/bin/python tools/gx9_is_paired_startup_probe.py \
  --matrix --out work/new-gx9-paired-model
```

This closes the first software exchange under the stated model. Correct
physical cache/profile behavior, the preceding ARM device setup, full peer
startup, sampled controller operation, actual lens negotiation and a working
Dual I.S. 2 installation patch remain unresolved. No firmware, updater target,
camera or SD card changed.

## Stateful index-cache reset model and retained profile counterexamples

The strict paired model above still stops at `IIU` by default. A separate
[optional cache-index backend](../tools/gx9_xtensa_cache_index.py) now models
the original reset loops' lock, valid and dirty metadata changes with explicit
geometry and poisoned initial state. It does not implement ordinary cache
fetch/fill behavior, writeback, TLB translation, pipeline effects or physical
shared-memory coherence. Advancing this optional model is not validation of
the GX9's cache configuration.

Cadence's [ISA summary, sections 8.3.85–86 and 8.3.120–122](https://www.cadence.com/content/dam/cadence-www/global/en_US/documents/tools/silicon-solutions/compute-ip/isa-summary.pdf)
defines the index operations and documents implementation-dependent index
mapping. Unlock removes a lock; invalidation preserves locked lines. Index
operations do not use the addressed bytes as ordinary memory. The model uses
the documented index-bit mapping as an explicit hypothesis. It also tests the
documented instruction-unlock variant that additionally invalidates a line.

The unchanged original reset bytes execute these loops:

| Operation | First opcode address | Effective address sequence | Executed operations per complete model case |
| --- | --- | --- | ---: |
| `IIU` | `13e20878` | `0, 64, ... 0xfc0` | 64 |
| `III` | `13e20892` | `0, 64, ... 0x7c0` | 32 |
| `DIU` | `13e208ac` | `0, 64, ... 0x1fc0` | 128 |
| `DII` | `13e208c3` | `0, 64, ... 0xfc0` | 64 |

The [probe](../tools/gx9_is_cache_index_probe.py) uses the **exact prior paired
runner source**, selecting the optional peer backend before constructing a
fresh CPU. Existing firmware, interpreter defaults, ARM library and memory
guards remain unchanged. No stopped CPU is resumed and no operation is replaced
with a no-op. The original `1 → 2` exchange still comes from original stores;
the later ready/header fields remain zero.

The declared 2 KiB instruction / 4 KiB data / 64-byte-line index profile reaches
`RITLB1 a8,a3` at `13e20904` after 288 index operations. That TLB read remains
an unsupported boundary; no original TLB entry or physical mapping is invented.
This result repeats for both ARM versions, 32/64-register hypotheses and both
step schedules. Extra cases vary initial metadata, associativity, unlock
behavior and geometry:

| Explicit hypothesis, initially locked/valid | Metadata remaining after the original loops |
| --- | --- |
| 2 KiB I / 4 KiB D, 64-byte lines | All modeled lines unlocked and invalid. |
| 4 KiB I / 8 KiB D, 64-byte lines, unlock-only | 32 I lines remain valid; 64 D lines remain valid and dirty. |
| 2 KiB I / 4 KiB D, 32-byte lines | 32 I and 64 D lines remain locked/valid; the D lines remain dirty. |
| Index-lock option absent | Stops at the first `IIU` with an illegal-instruction boundary. |
| Cache geometry unspecified | Stops at the first `IIU`; no metadata success is supplied. |

These are model results and counterexamples under stated mapping rules, not
measurements or a unique deduction of physical capacity, line size or ways.
In particular, the apparently successful small profile cannot be adopted as
the physical core's configuration just because it clears the seeded metadata.

Maintained private outputs are `work/goal-20261124/gx9-is-cache-index-model-1`
and `gx9-is-cache-index-audit-1`. The
[independent audit](../tools/gx9_is_cache_index_audit.py) checks all sixteen
cases, 4,032 index operations, sixteen original cache-instruction operands,
the closed-form loop address footprints and an independent set-coverage
metadata oracle. It preserves both geometry counterexamples and reconstructs
all 2,097,152 shared-output bytes from the original stores. Totals are 6,686
ARM and 6,690 interpreted peer instructions. The
[portable receipt](../evidence/gx9-is-cache-index-model.json) pins sources,
results and the remaining limits.

The optional index model does not close the physical cache/coherence gap or
establish full startup, controller operation or Dual I.S. 2 support. The next
layer below tests a conditional region-TLB profile; the physical cache/profile
and preceding ARM device setup still require verification.

## Conditional region translation and original instruction-cache bytes

The original reset code preserves the translation words above bit 3 and
replaces only their low attribute nibble. A separate
[optional region backend](../tools/gx9_xtensa_region_tlb.py) now executes this
prefix with declared initial entries. This does not identify the GX9's memory
management option, physical mappings, cache geometry or local-memory attachment.
The strict interpreter and the earlier index-only model remain byte-unchanged.

Cadence's [ISA summary, sections 5.3–5.4](https://www.cadence.com/content/dam/cadence-www/global/en_US/documents/tools/silicon-solutions/compute-ip/isa-summary.pdf)
documents eight 512 MiB regions per instruction/data table under the Region
Translation option. That option resets to identity mappings with attribute 2
(cache bypass). These are conditional architectural defaults, not recovered
camera register values. Nonidentity fixtures in unaccessed regions independently
test whether the original code preserves supplied physical address bits.
Reserved read bits are explicitly zero in these profiles; full MMU behavior
and other reserved-bit results are outside this model.

The [reference builder](../tools/gx9_xtensa_region_reference.py) compiles eleven
byte-identical function slices from original QEMU v9.2.0
[`mmu_helper.c`, commit `ae35f033`](https://github.com/qemu/qemu/blob/ae35f033b874c627d81d51070187fbf55f0bf1a7/target/xtensa/mmu_helper.c).
The complete input is Git-blob/SHA-256 checked and archived with its license.
The authored host adapter enables region translation only; unreachable MMU
branches abort and host translation invalidations are counted. It is a table
reference, not an executing QEMU CPU or a physical core profile. It agrees with
512 read/write case pairs and 384 translations. The independent audit also
checks reset from poisoned, nonidentity entries, rather than only comparing an
already-reset table with itself.

The unchanged [paired runner](../tools/gx9_is_region_tlb_probe.py) selects the
new memory/backend dependencies before constructing each fresh CPU. It executes:

| Original instructions | Observed effect under the declared region option |
| --- | --- |
| `RITLB1` at `13e20904`, `WITLB` at `13e208f0` / `13e20915` | Reads and updates all eight instruction entries, preserving their physical region bits. |
| `WITLB` at `13e208f0`, immediately followed by `ISYNC` at `13e208f3` | Synchronizes the currently executing region within one cache line. |
| `ISYNC` at `13e2091e` | Commits the other instruction-region updates before their use. |
| `RDTLB1` at `13e20928`, `WDTLB` at `13e20937`, `DSYNC` at `13e20943` | Reads and updates all eight data entries, then synchronizes them. |

The original literal `0x22224224` gives attributes `[4,2,2,4,2,2,2,2]` in
increasing region order. Thus regions `00000000..1fffffff` and
`60000000..7fffffff` become cacheable; the other six use bypass. The model
requires the documented synchronization and leaves a pending-region access
as a boundary. It does not replace a translation read with an arbitrary ready
or success value.

After the first instruction-region synchronization, the model fetches from
actual cache-line payloads filled from the immutable original RX firmware.
Capacity, ways, line size, external-memory attachment and first-free invalid-way
allocation remain explicit hypotheses. Valid-line replacement is unresolved;
an unknown payload or replacement requirement stops execution. There is no
pipeline timing, speculative fetch, data-cache writeback or physical coherence
claim. In particular, local/XLMI attachment might change whether a physical
access uses the cache; it has not been established for the GX9.

Twelve complete prefix cases reach the original runtime entry `13e225f4`.
They stop on `L32R a1` at `13e225f7`, reading literal `13e22300` after data
region 0 has become cacheable. The data path is deliberately unimplemented:
the load produces no stack-pointer result, and no cacheable data store can
pass through the earlier coherent bridge. This is a new model boundary,
not evidence that the camera would fault there. Shared word 0 remains 2;
the later ready/header/context are still unpublished.

Maintained outputs are `work/goal-20261124/gx9-xtensa-region-reference-1`,
`gx9-is-region-tlb-model-1` and `gx9-is-region-tlb-audit-3`. The sixteen-case
matrix covers both ARM versions, 32/64-register hypotheses and both schedules,
nonidentity/varying-attribute fixtures, one/four-way allocation hypotheses,
an unresolved translation option, an unmapped translated fetch, and missing or
read-only shared backing. The last four retain their actual boundaries.

The [independent audit](../tools/gx9_is_region_tlb_audit.py) checks 39 original
instruction operands, three literals, all 192 table updates, 3,744 index
operations, 7,896 positive-case fetch segments, 48 original cache-line fills
and 1,872 hits. It reconstructs all 2,031,616 available shared-output bytes
from original stores. Totals are 8,163 ARM and 8,166 interpreted peer
instructions. The [portable receipt](../evidence/gx9-is-region-tlb-model.json)
pins sources and outputs. Survey 1 and earlier audits remain retained: audit 1
caught an expected-table `ADD.N` typo for the original `ADD` at `13e20934`;
audit 2 passed, and audit 3 adds the poisoned-reset and unknown-option index
controls. Original execution and its source pins did not change.

The separate data-cache model below implements and checks that path, while
retaining the unresolved local-memory and physical-profile alternatives.
Preceding ARM device setup, full peer startup/control, sampled inputs, lens
negotiation and physical correction still need evidence. There is no Dual
I.S. 2 installation patch or camera/SD/firmware change.

## Cached startup bytes and shared memory alternatives

The optional [data-cache backend](../tools/gx9_xtensa_data_cache.py) now
executes beyond the first cacheable runtime load with actual line bytes,
write allocation, dirty replacement and per-byte initialization masks.
LRU and FIFO are explicit replacement hypotheses. They are not identified
physical policies. The original strict CPU, region/index backends, original
firmware files and pinned Cortex-A7 library remain unchanged.

Cadence's [ISA summary, section 5.3.3 and the DHI/DHWB/DHWBI descriptions](https://www.cadence.com/content/dam/cadence-www/global/en_US/documents/tools/silicon-solutions/compute-ip/isa-summary.pdf)
distinguishes cache attributes, local memory and explicit maintenance. Local
memory consults access rights without using the external cache policy. Dirty
writeback publishes modified line bytes; invalidation can discard them.
The model tests those alternatives without assuming which attachment the GX9
uses. It does not model bus timing, speculative traffic or hardware snooping.

The original runtime's table at `13e222e4` declares two zero-initialized ranges:

| Native range, end exclusive | Length | Original four-byte zero stores |
| --- | ---: | ---: |
| `0ffc0000..0ffc8910` | 35,088 bytes | 8,772 |
| `13e27a60..13e286e0` | 3,200 bytes | 800 |

The private range is explicitly modeled as non-executable, initially undefined
RAM. Its poison bytes are not a firmware input value: cached loads from an
undefined byte still stop, and line writeback preserves the byte's undefined
status until an original store initializes it. Two additional four-byte data
cells are writable and retain their original initial contents: `13e2787c`,
written by `13e262b9`, and `13e276e4`, a runtime registration counter written
by `13e269e1` and a later registration path. Original literal loads establish
these exact targets. Nearby `13e27694` is executable helper code and stays
protected. No surrounding page or guessed whole data segment is made writable.

The [probe](../tools/gx9_is_cached_startup_probe.py) retains a reviewable diff
from the prior paired runner. The bridge now copies **physical commits**, not
every cached store. ARM stores update physical backing and are recorded in the
same ordered journal; a non-snooping profile does not secretly update cached
copies. Other changes supply explicit initial input bytes and rename the
exchange ledger. Instruction, object-permission and source guards remain.
Each run constructs fresh CPUs; no stopped state is repaired or resumed.

The original code clears both ranges, performs runtime setup and reaches peer
publisher `13e22ed8` under the 64-register hypotheses. The matrix retains two
materially different shared-memory results:

| Explicit memory hypothesis | Executed result and remaining boundary |
| --- | --- |
| Shared memory uses the external writeback cache | The original peer stores ready word `0x2100` in a dirty line. Physical shared word 0 remains zero after earlier native clearing/writebacks. ARM waits at `040e249e..040e24a2`; the peer waits for the header pointer at shared `+8`, in `13e22f3e..13e22f43`. The scheduler limit ends these runs. |
| `0ffc0000..0ffd0000` is local shared memory, with the same explicit physical bridge | The original `0x2100` store becomes visible. ARM leaves its wait and reaches `STR` at `040e24a8`, targeting unmapped context `05ebecbc`. The original guard stops that write; no context value or header pointer is supplied. |

The local-memory result is not a hardware identification or full-startup proof.
It demonstrates why external cache semantics and the physical shared-memory
attachment cannot be conflated. The preceding ARM device setup is still
unexecuted. The next layer below supplies the original context initializer and
executes its native ready store; subsequent header publication and actual
memory attachment still need evidence.

The four 32-register baseline cases stop at a real window-overflow boundary
at `13e25433`. The model does not execute an exception spill handler. This
does not disprove a physical 32-register configuration: that configuration
could require the original handler. Selecting 64 registers to avoid this
boundary would not identify the camera's register count.

The [53 directed cache controls](../tools/gx9_xtensa_data_cache_controls.py)
test delayed visibility, byte stores, writeback, invalidation, stale data after
an external write, different LRU/FIFO eviction victims, undefined bytes,
read-only stores, locked-line maintenance, the local-memory alternative and
unknown configurations.
These controls call the authored memory interface; they do not execute firmware
or a physical CPU. Their expected byte/visibility results are independent of
the cache event journal. The first attempt caught an incorrect partial-aperture
extent check. A later control caught invalidation incorrectly removing a
locked line. Both are corrected, with the failed attempts retained. Locked
lines survive DHI; DHWB/DHWBI can write them back while preserving their lock.

Maintained outputs under `work/goal-20261124` are
`gx9-is-cached-startup-model-4`, `gx9-xtensa-data-cache-controls-4` and
`gx9-is-cached-startup-audit-3`. Twenty-two cases include both firmware
versions, register hypotheses and schedules; LRU/FIFO and one/four-way
variants; shared/private poison; the local-memory alternative; and eight
unknown-profile, replacement, missing-memory or read-only controls.

The [independent audit](../tools/gx9_is_cached_startup_audit.py) replays all
53 contracts, checks native clear bounds and data-cell targets, compares index
sweeps with the prior audit, and reconstructs each cache fill, dirty byte,
writeback, external store, eviction and returned initialization mask. It
checks **171,656 architectural stores**, **18,038 physical writes**,
**10,473 data fills**, **9,236 writeback requests** and **306 instruction
fills**. It reconstructs all **4,328,864 available output/mask bytes**.
Totals are **258,259 ARM and 258,259 interpreted peer instructions**.
The [portable receipt](../evidence/gx9-is-cached-startup-model.json) preserves
the profiles, boundaries and source hashes. New source archives use explicit
relative paths so they remain inside each run's archive directory.

Surveys 1–4 retain the earlier data-cell, instruction-replacement and wait
boundaries. Model 1 retains the pre-correction extent check; model 2 reruns
the complete matrix after that correction. Model 3 stopped with disk full;
its partial journal remains. Model 4 repeats the matrix after the locked-line
fix and stores a complete compressed journal without duplicating it inside
the summary. Its decoded execution journal matches model 2 byte for byte:
this prefix never reaches hit maintenance. Historical model-1/survey summaries
are retained as verified `summary.json.gz` files; the lossless-compression
receipt records their original hashes. Only regenerable bytecode/compiler
objects were discarded. Audit 1 passes; audits 2–3 additionally check all
negative boundaries and the original index sweep. No camera,
SD card, firmware image, updater target or install package changed. A working
Dual I.S. 2 patch, sampled controller loop and physical correction remain open.

## ARM ready value stored in the original startup context

The next [paired probe](../tools/gx9_is_arm_context_probe.py) supplies a narrow
64-byte ARM context at `05ebecb8` using the original program's initialized-data
scatter record. It does not invent those default bytes or supply a ready
value. The initializer is at `0473d314` in 1.4 and `0473d354` in 1.5; both
yield identical context bytes. The prior strict CPU, peer cache model,
physical-commit bridge and Cortex-A7 library remain unchanged.

The additional stack is an explicit ABI fixture at `23008000..2300c000`,
with initial SP `2300a000`. These addresses are not a measured camera stack.
All bytes initially remain undefined despite their stored poison pattern.
The original ARM pushes define the bytes they write; an added read guard
rejects a load from undefined input bytes. No saved caller frame, function
return value, lock state, controller register or peer header is supplied.
The model selects these memory objects before executing fresh CPUs.

With the same conditional local-shared-memory profile as above, the original
64-register peer publishes `0x2100`. ARM executes its original store at
`040e24a8`, writing that value to context `+4`, **`05ebecbc`**. Every other
context byte remains equal to the supplied original initializer. This closes
the previous unmapped-store boundary within the declared model.

The following original call pushes ten registers, then its nested helper
pushes four more. Those fourteen word stores define 56 stack bytes; remaining
stack bytes are still undefined. Execution then stops on **`LDREX r1,[r3]`
reading `00060040`**. This occurs at `041d4f42` in 1.4 and `041d4f46` in 1.5.
The helper disables interrupts and attempts to acquire that word with an
exclusive access. Neither an initial lock value nor a successful acquisition
is provided. Additional literal references identify another consumer of that
address, not its initialization or physical storage. The code has not returned
to the outer caller or published the header pointer at shared `+8`.

| Fourteen-case matrix | Observed boundary |
| --- | --- |
| Both versions, 64 registers, both schedules | Native ready store reaches the initialized ARM context; stops on the unknown exclusive-load source at `00060040`. |
| Both versions, 32 registers, both schedules | Retains the peer's original window-overflow boundary at `13e25433`; the ARM context remains unchanged. |
| Missing / read-only context | Stops at original `040e24a8`; the protected context is unchanged. |
| Context bytes marked undefined | The ready store defines only context `+4`; no preceding context value is consumed before the same lock boundary. |
| Missing / read-only stack | Stops on the original first push at `041d50b6`; no stack bytes are supplied through a successful return. |
| Separate fresh CPU at original stack load `040e24b0` | Rejects the undefined word at SP `+8` on its first instruction. This is a guard control, not a resumed handshake. |

The [independent audit](../tools/gx9_is_arm_context_audit.py) checks original
context/stack/lock instructions and literals in both releases, reuses the
unchanged peer cache-byte oracles, and reconstructs all **3,269,872 output and
initialization-mask bytes**, including **77 native ARM input stores**. Totals
are **165,858 ARM and 165,852 interpreted peer instructions**. No lock or
device response is present in the input objects or native-store journal.
Read-only controls use actual Unicorn page protection in addition to the
existing object guards.

Maintained private outputs are `work/goal-20261124/gx9-is-arm-context-model-2`
and `gx9-is-arm-context-audit-1`. The initial survey and thirteen-case model 1
are retained. Model 2 adds the direct undefined-stack load control; complete
journals remain compressed and summaries contain their hashes rather than
duplicating trace data. The [portable receipt](../evidence/gx9-is-arm-context-model.json)
pins sources, the previous audited model and all case boundaries.

At this stage the lock initializer and subsequent controller operations were
unresolved. The following native-loader work identifies the initializer and
executes acquisition; the real caller and header publication remain open.
The preceding device setup, physical memory attachment, 32-register spill
handlers, complete peer loop and physical Dual I.S. 2 behavior remain open.
No firmware image, updater, camera, SD card or installation package changed.

## Lock bank and bounded loader initialization coverage

The next [native probe](../tools/gx9_is_lock_initialization_probe.py) identifies
the fixed `00060040` lock as **slot 1 of a bank addressed as
`00060000 + index * 64`**, with ordinary 32-bit arithmetic. Original indexed
acquisition at `041b2fe0` in 1.5 (`041b2fdc` in 1.4) calculates that address,
disables interrupts and attempts `LDREX`. The fixed-slot helper reaches the
same word. This establishes the software address calculation, not the bank's
physical capacity, backing memory, reset value or successful acquisition.

Twenty fresh-CPU prefixes cover both versions, nine explicit index inputs
(including wraparound controls), and the fixed-slot helper. The bank is never
mapped for these calls: each stops on the actual unmapped exclusive load.
Only the four original PUSH stores change the explicit ABI stack. No lock
value, release operation, device completion or function return is supplied.
The earlier paired startup model is unchanged and is not resumed.

Twelve separate controls execute these original ARM initialization loops,
with two initial poison patterns in both releases:

| Component | Reviewed initialization destination, end exclusive | Native operation |
| --- | --- | --- |
| `loader1` | `60009d00..60009ea8` | Copy 424 bytes from original component offset `6a8`. |
| `loader2` | `7c18a090..7c18a100` | Clear 112 bytes. |
| `loader3` | `0000b1c4..0000c308` | Clear 4,420 bytes. |

These are scoped loop entries with declared link bases, not execution from
hardware reset or through preceding device setup. Guards surround each
destination. A separate forbidden-access observer at `00060040` remains
untouched; its sentinel is never admitted as a lock input. The six main C
scatter destinations also exclude that address, checked from the original
table without re-executing the whole scatter stage in this probe. The other
loader routines, later copy loops and computed initialization paths are not
excluded by these results.

The [independent audit](../tools/gx9_is_lock_initialization_audit.py) checks the
complete component hashes against the decoded official directories, derives
bounds from the original PC-relative instructions, and reconstructs every
instruction path, all **5,072 native stores** and all **348,320 saved output
bytes**. The 32 cases execute **20,610 native ARM/Thumb instructions**.
Maintained private outputs are
`work/goal-20261124/gx9-is-lock-initialization-model-1` and
`gx9-is-lock-initialization-audit-1`; the
[portable receipt](../evidence/gx9-is-lock-initialization-model.json) pins both
sources and the previous context model. The complete journal is compressed.

One related-source lead is Panasonic's GH5 Linux `CONFIG_PVC_CMN_EXCLUSION`:
its `mach-pvc/pvc02v-brb.c` references a shared exclusion-memory mapping and
`common_spin_lock.h`. The ARM Makefile obtains that header from the external
`$(PVCPF_ROOT)/usr/src/include` tree. A fresh traversal of all 51,376 members
of the retained vendor archive found no such header. The three reviewed source
files were read directly from the archive and compared with the retained
extractions; hashes and copies are in
`work/goal-20261124/gx9-lock-platform-source-review-1`. This is a related-platform
lead only: the GX9 option, addresses, initialization and any relationship to
`00060040` remain unproved. It supplies no lock value to the model.

That bounded probe narrowed the initializer search without establishing that
no initializer exists. The separate loader routine found next closes the
initializer gap; none of the earlier negative-coverage results is an absence
proof. No firmware image, updater, camera, SD card or installation package
changed, and a working Dual I.S. 2 patch remains unfinished.

## Original loader clears the bank and ARM acquires its lock

The original `loader3` contains the missing initialization. At component
offset `00000204`, ARM executes `BLX 00002048`; that Thumb routine starts with
a loop that stores zero to **30 words at `00060000 + index * 64`**, indices
0 through 29. Its store is at `0000205a`, and the loop ends before `0000205e`.
This initializes the lock at `00060040`. The instructions and call are
identical in the decoded 1.4 and 1.5 components. The previously inspected
loader data/BSS loops were different routines.

The [new probe](../tools/gx9_is_lock_bank_probe.py) executes that original ARM
call and Thumb prefix on fresh Cortex-A7 CPUs. The bank begins poisoned and
undefined; **only the 120 bytes written by the 30 native word stores become
defined**. The other 1,800 bytes of its 1,920-byte input window remain poisoned
and undefined. Guard bytes and the complete original loader are preserved.
Native PUSH stores define the 16-byte initializer frame. Execution stops
before the following GPIO/device configuration, without replacing any function
or providing its return.

Those resulting bank bytes and masks become explicit inputs to separate,
fresh paired CPUs using the unchanged context runner and definedness guards.
No stopped CPU is resumed. This is a staged initialization model: the other
loader/platform/RTOS operations between that prefix and the ARM handshake,
including other possible lock clients, are not executed. The initializer's
zero stores do not establish the camera's current lock state or its physical
memory/cache configuration.

Under the existing 64-register/local-shared-memory hypothesis, ARM now
executes the original exclusive acquisition successfully: one `LDREX`, one
`STREX` storing 1 at `00060040`, the original zero-delay helper, the saved-status
store and the helper's actual POP return. The controller call's selector comes
from original literal `040e27a8 = 30100013`; it is not the context pointer.
The next actual stop is:

| Release | Native instruction | Unprovided input |
| --- | --- | --- |
| 1.4 | `041d540e: LDR r1,[r4]` | Controller register `7c15024c`, four bytes. |
| 1.5 | `041d5412: LDR r1,[r4]` | The same controller register. |

The register address comes from original literal `7c150248` plus four. No
controller input, readback behavior or completion has been modeled. At this
stop the acquired lock remains 1, context `+4` contains the native peer-ready
value `2100`, and the peer header at shared `+8` is still unpublished. There
is no successful outer-function return or completed device operation.

Eight initializer controls cover both versions and two poison patterns,
plus missing-bank and genuinely page-protected read-only-bank failures. The
nineteen paired cases cover both versions/register counts/schedules, both
bank poisons, missing/read-only/undefined bank inputs and the earlier six
context/stack controls. Missing and undefined bank inputs stop at `LDREX`;
read-only bank input stops on the actual protected `STREX`. The four
32-register baselines retain the real modeled window overflow at `13e25433`.
They must not be discarded to assert a physical 64-register configuration.

The [independent audit](../tools/gx9_is_lock_bank_audit.py) verifies original
component hashes, exact call/loop/acquisition/controller operands, complete
native-store provenance, all output bytes and all definedness masks. It reuses
the unchanged peer cache-byte oracles. Totals are **152 initializer stores**
over **656 native instructions**, **166 paired ARM input stores**, and
**4,804,504 reconstructed output/mask bytes**. Paired execution accounts for
**230,762 native ARM and 230,751 interpreted peer instructions**.

Maintained private outputs are
`work/goal-20261124/gx9-is-native-lock-bank-model-1` and
`gx9-is-native-lock-bank-audit-1`; survey 1 is retained. Complete journals are
compressed and the [portable receipt](../evidence/gx9-is-native-lock-bank-model.json)
pins the executed sources and preceding model. All old CPU/cache/context
sources and the validated native library remain unchanged. The remaining
work is the controller contract and preceding device setup, real caller/header
publication, physical configuration, window spill handlers and complete peer
operation. No firmware image, updater target, camera, SD card or install patch
changed; working Dual I.S. 2 support is still unproved.

## Fixed header binding and separate publication now execute

The header pointer has an original native producer. At `04138eea` in 1.5
(`04138ee6` in 1.4), a three-instruction suffix loads fixed address
**`13e62c00`** and stores it to controller global `05ec4c28 + 38`. That global
field begins at zero in its original scatter initializer. No heap allocator
is involved in this binding. The preceding two flash reads in the larger
routine are not executed by this suffix control.

The [header producer probe](../tools/gx9_is_header_producer_probe.py) executes
that binding and two further, separate instruction slices. These slices are
not a substitute for the unresolved controller operation at `7c15024c`.
No stopped paired CPU is resumed or supplied with a completed hardware call.

The caller slice begins at `0413abb6` in 1.5 (`0413abb2` in 1.4). It builds
this descriptor on an initially undefined ABI stack:

| Descriptor field | Native value |
| --- | --- |
| `+0`, word | `13e60000`, copy source. |
| `+4`, halfword | `2c00`, byte length. |
| `+6` and `+7` | Unwritten padding; remains undefined. |
| `+8`, word | `13e20400`, supplied boot address. |

Its original `BL 040ddfc0` reaches the branch veneer and then `040e2380`.
The prologue pushes twelve registers, allocates 48 bytes and stores `c8` at
its new SP `+8`. That provides a native source for the word later loaded on
return at `040e24b0`; it is not an invented saved frame. Its value at the
eventual return still depends on the intervening calls. Explicit caller input
`r9=1` comes from the earlier original `MOV.W sb,#1`; the earlier caller path
is not executed in this slice. The real next stop is the first device store
at `040e23b0` to `7c14077c`, with no peripheral effects or successful return.

The publication slice starts separately at `0413abce` in 1.5 (`0413abca` in
1.4), after the unexecuted startup call. Its BODY input is the result of the
executed binding above. Header and shared destinations begin poisoned and
undefined. The original native ARM/NEON clear helper clears exactly **108
header bytes** and preserves its four vector registers through its own native
stack save/restore. Explicit FP enable is an ABI capability fixture; native
FP startup is not reconstructed. Original following instructions then:

1. Store `7c1c8f00` to header word zero, using the original constant getter.
2. Clear the word at that auxiliary shared address.
3. Publish the actual header address `13e62c00` to shared `7c1c0008`.

The slice stops before the original wait at `0413abec`, without consuming a
peer response. Only the header's 108 bytes, the two shared words and the
native stack save become defined. This is independent proof of the ARM-side
header producer, not execution of the complete ARM/peer handshake or physical
alias/cache behavior.

The nineteen-case matrix covers both releases/two destination poisons,
missing/protected BODY and stack, missing/protected header, protected shared
storage, an undefined header pointer and disabled FP. Actual page protection
backs the read-only controls; disabled FP stops on the original vector save.
The [independent audit](../tools/gx9_is_header_producer_audit.py) checks exact
operands/literals, all instruction paths and ARM/Thumb transitions, every
**177 native stores**, and all **1,644,992 output/definedness bytes** across
**324 native instructions**. Maintained private outputs are
`work/goal-20261124/gx9-is-header-producer-model-1` and
`gx9-is-header-producer-audit-2`; survey 1 and audit 1's literal-address typo
are retained. Only the auditor's `040e27ac` versus actual getter-pool
`040e07ac` expectation was corrected; native execution and source guards were
unchanged. The [portable receipt](../evidence/gx9-is-header-producer-native.json)
pins the sources and preceding native-bank model.

The physical device contract, complete startup call, peer header/cache
consumption and full Dual I.S. 2 controller behavior remain open. No firmware,
updater target, camera, USB, SD card or installation package changed.

## Original register-window spill and restore handlers now execute

The optional [window-vector layer](../tools/gx9_xtensa_window_vectors.py)
dispatches the frozen core's existing overflow/underflow exceptions to the
original firmware handlers. It adds execution of `S32E`, `L32E`, `RFWO` and
`RFWU`; no firmware handler is replaced by a host spill or a successful return.
The original strict interpreter and all preceding cache/CPU sources remain
unchanged and retain their old boundaries when used directly.

The software's written `VECBASE=13e20600` and original handler bytes support
the following explicit relocatable-vector layout hypothesis:

| Saved register count | Overflow entry | Underflow entry |
| --- | --- | --- |
| 4 | `13e20600` | `13e20640` |
| 8 | `13e20680` | `13e206c0` |
| 12 | `13e20700` | `13e20740` |

This is not a measurement of the physical core's vector options. The vector
layer records actual WB/WS/PS/EPC1 transitions, executes the handler loads and
stores through the existing cache/permission machinery, restores the old
window and retries the interrupted original instruction. Enabled-interrupt
delivery remains a stopping boundary at window return.

The [return-state reference](../tools/gx9_xtensa_window_return_reference.py)
compiles the exact original QEMU `translate_rfw` function and complete
`win_helper.c`, with original license notices retained. Authored host adapters
evaluate the emitted 32-bit operations; the result is a state-transformation
oracle, not a QEMU system or identified GX9 configuration. All **1,280**
WB/OWB/WS/return variants match and are replayed by the audit. The sources are
the pinned [QEMU v9.2.0 translator](https://github.com/qemu/qemu/blob/v9.2.0/target/xtensa/translate.c)
and [window helper](https://github.com/qemu/qemu/blob/v9.2.0/target/xtensa/win_helper.c).

The first actual spill reaches `13e605d0`. Native stack-top literal
`13e22300` contains `13e60600`; the prior declared boot image ends at
`13e60400`. The new paired cases declare only the intervening **512-byte
non-executable stack window**, initially poisoned and wholly undefined.
This lower bound is an input hypothesis that preserves all original RX code,
not proof of physical stack capacity, allocation or independent RAM ownership.
The missing/read-only stack controls retain their actual first-spill faults.

Some registers being saved have no defined initial value. The optional
[spill-value layer](../tools/gx9_xtensa_window_spill_values.py) copies these
values with undefined-byte masks; it does not supply a usable register value.
Their cache fills, dirty replacements and writebacks retain those masks.
`L32E` restores an unknown word as an unknown AR value. Ordinary loads,
addressing and decisions retain the frozen core's strict unknown-input stops.
In particular, the undefined-backchain control still stops when the restored
unknown pointer would be used. Directed unknown-register round trips preserve
the unknown value through both original handlers.

With these explicit inputs, **both 32- and 64-register hypotheses now reach
the original peer-ready marker `2100` and the same ARM controller boundary**
in both releases and instruction schedules. Each completed 32-register case
executes three overflows (4/8/8 registers) and three underflows (8/8/4), with
44 handler memory operations. The 64-register cases need no window exception
in this prefix. Successful software execution therefore selects neither
register count as the physical configuration. The paired model still stops
at unprovided controller register `7c15024c`; it has not executed the separate
ARM header-publication slice or the peer header-consumption handshake.

The [probe](../tools/gx9_is_window_vectors_probe.py) retains 78 directed
handler cases, including 74 spill/restore pairs, missing/protected stack,
undefined backchain and enabled-interrupt controls. Sixteen paired cases
include both releases/register counts/schedules, two stack poisons, missing
vector profile, missing/protected peer stack, protected lock bank and missing
ARM context. A strict-value control retains the previous unknown-register stop
at `13e20698`, rather than silently assigning that register a value.

The [independent audit](../tools/gx9_is_window_vectors_audit.py) interprets the
original directed vectors independently and checks paired exception/return
states and every handler data operation. Its reviewed cache-oracle extension
adds only the explicit spill opcodes, mask copying and exception-handler cache
epoch; the frozen byte oracle remains unchanged. Source and adaptation diff
are archived. It reconstructs all **5,743,616 output/definedness bytes**,
**604 directed stores** over **1,450 interpreted original instructions**, and
**185 paired ARM input stores**. Paired totals are **206,048 native ARM and
206,040 interpreted peer instructions**. There are 52 dispatches and 49
completed returns across the matrix, including the partial negative prefixes.

Maintained private outputs are `work/goal-20261124/gx9-is-window-vectors-model-1`
and `gx9-is-window-vectors-audit-1`, with reference
`gx9-xtensa-window-return-reference-1`. Surveys 1 (no peer stack), 2 (strict
unknown saved registers) and 3 (mask-preserving copies) are retained. Complete
journals are compressed; actual source archives use relative paths. The
[portable receipt](../evidence/gx9-is-window-vectors-native.json) pins the new
layers and unchanged preceding model. No controller/device result, stopped
CPU state injection, firmware image, updater target, USB/camera/SD operation
or installation patch is supplied. Physical configuration, real device
startup and full Dual I.S. 2 support remain unproved.

## Controller-call dependence with unknown device bits

The [controller-bus probe](../tools/gx9_is_controller_bus_probe.py) retained an
earlier 12-case native experiment. The newly completed
[bit-definedness audit](../tools/gx9_is_controller_bus_audit.py) now checks it:
**83,266 completed instruction observations**, four terminal faulting loads,
348 stores, 6,666 conditional branches and 1,154 known-bit truth-table controls.
Both releases use the unchanged validated ARM core. Each of the three device
reads in a full call has **zero known bits**, independently; the four witness
patterns are concrete trace carriers, not measured values or ready responses.

The independent [replay](../tools/gx9_arm_bus_definedness.py) propagates known
bits through the original copy, mask and logical instructions. Unknown bits
may be copied to the stack or output capture; arithmetic addresses, branch
conditions and return addresses must remain defined. The entire traced call
returns and releases its RAM lock for every assignment to the device-read
bits under this finite trace contract. It does not poll device completion.

Stores to `7c15024c` have known upper halfword `0010` and unknown lower halfword.
Stores to command capture `7c150258` are fully defined: `00080000` twice, then
zero twice. The original caller-clobbered **R0 returns with its low 16 bits
unknown**. Its witness must not become a usable result in a continuation.
All callee-saved registers remain defined and preserved. Missing-control-read
and missing-release-read cases stop at their original loads, with no device
result substituted.

Two failed auditor surveys remain recorded: MRS initially retained execution
bits that the original native helper masks out, and an initial assertion
incorrectly treated caller-clobbered R0 as preserved. The final replay follows
the exact frozen helper's `CPSR_EXEC/PSTATE_SS` mask and explicitly retains
R0's unknown bits. Firmware, native core and saved native observations were
unchanged. The [portable evidence](../evidence/gx9-is-controller-bus-definedness.json)
pins these sources and private receipts.

This resolves software dependence **inside the bounded controller call**.
It does not establish actual register values, device effects, full hardware
setup, paired continuation or Dual I.S. 2. The real caller's next instruction
at `040e24b0` overwrites R0 from its stack, but its stack frame must come from
the preceding original caller/prologue; the old paired suffix's undefined
stack cannot be supplied with a successful return. Joining genuine startup,
that frame, header publication and peer consumption remains the next step.

## The original caller prefix now builds its own frame continuously

The [new prefix probe](../tools/gx9_is_startup_prefix_probe.py) begins at the
real descriptor construction in `0413abb6` (1.5) / `0413abb2` (1.4), and runs
the original call, veneer, prologue and configuration path continuously.
The loader's original lock initializer executes separately before each fresh
case. No call frame or completed function return is injected into an older CPU.

The original prologue itself writes `c8` at its saved SP `+8`; its saved return
is the real caller instruction at `0413abce` / `0413abca`. Descriptor padding
bytes 6/7 remain unwritten and unknown. The caller's stack remains live through
the genuine nested lock and configuration calls. The prior unexecuted setup
boundary at `040e23b0` is now a write-only observation of the original store.

The prefix updates `7c150298` by clearing bit 19. Every other bit of that
register remains unknown. Its two reads are independent unknown words, and
the later `7c14077c` read is also independent of the preceding store to that
address. No latched echo or ready value is supplied. All seven device reads
in each complete prefix have zero known bits.

The next real data requirement is now explicit: **`TST.W r0,#30000` at
`040e51a8`**, testing clock-mode bits 16/17 from `7c015000`. The delay helper
also reads configuration words at `7c015008` and `7c015020`. The probe stops
before that test rather than selecting a clock mode from a witness. This
does not finish device startup, the copy, the peer handshake or Dual I.S. 2.

The [audit](../tools/gx9_is_startup_prefix_audit.py) checks 14 fresh cases:
both releases, two stack poisons, two independent bus patterns, and six
missing/protected-input controls. It checks **74,635 completed native ARM
instructions**, six terminal faulting-instruction observations, **2,170 native
loader instructions**, 476 initializer stores, 662 prefix stores, 5,727 defined
control transfers and all 476,856 output/provenance bytes. Byte store-provenance
masks are kept separate from semantic known bits; writing an unknown value
does not make it known.

The [oracle extension](../tools/gx9_arm_startup_knownness.py) retains the earlier
controller oracle unchanged and archives its exact reviewed adaptation/diff.
It adds shifted operands, the actual table branch, bit extraction, declared
loader inputs and this clock-test boundary. Unsupported instructions or an
unknown control/address still fail. The [portable receipt](../evidence/gx9-is-startup-prefix-knownness.json)
pins the sources. Private model 1 is retained: model 2 fixes only an initial-mask
metadata label before a fresh run. No firmware, CPU core, camera or updater
target changed.

## Conditional native setup reaches the complete instruction copy

The earlier loader provides a concrete **conditional** clock profile. The
identical original `loader2` on 1.4/1.5 writes `10d00` to `7c015008`, then polls
bit 6 of `7c0150a8` at `d3e..d44`. Its separate post-poll instructions clear
divider bits 8–11 of `7c015020` and write `20000` to `7c015000`. The poll has
not been executed or supplied here. Hardware latching and persistence of those
fields until the later caller are explicit, unmeasured hypotheses.

Under those selected fields, the [copy probe](../tools/gx9_is_startup_copy_probe.py)
executes the real caller and complete setup/delay path. Both original ARM
64-bit helpers execute: the clock calculation uses `200000 / 2496`, producing
80; the following native delay calculates count 75 for its input 60. These are
software numbers, not measurements of clock frequency or physical time.

The original copy then performs **2,816 word loads/stores**, transferring all
**11,264 bytes of the exact `apu_inst` component** from `13e60000` to the ARM
window `7c1e0000`. It reaches the actual handshake entry `040e2488`, retaining
the native caller's 48-byte frame. Stores to `7c140720` are 1 before the copy
and 0 after it; their physical reset effect is not supplied by this probe.
Shared-memory words at offsets 0/2c are written by original instructions;
other bytes begin undefined, rather than being given a completed handshake.

The [independent audit](../tools/gx9_is_startup_copy_audit.py) covers 13 cases:
eight complete copies across both releases/two poisons/two bus patterns, one
missing-clock-profile boundary, and four missing/protected-input controls.
It checks **391,344 completed native instruction observations**, 2,015 original
loader instructions, **22,528 copy stores**, all 23,715 native stores, and all
2,590,480 output/provenance bytes. The read-only copy destination has actual
native page protection. Raw instruction extents, ARM/Thumb modes, integer ABI
operands/results and every copied word are checked. This is a native byte/data
audit, not a universal bit-dependence proof for the post-clock continuation.

The first copy run omitted the PLL word's low three shift-selector bits from
the conditional profile. Native execution exposed different delay values
between witnesses. That run remains retained; model 2 includes those fields
from the original `10d00` literal. All eight complete cases now execute the same
39,433 instructions and produce the same copy. No firmware/core change or
successful return substitution was used. See the
[portable receipt](../evidence/gx9-is-startup-copy-native.json).

The placement also clarifies the next memory model. The original storage-read
caller supplies `3fc00` bytes at `13e20400` from driver coordinate `43840000`,
and `2c00` bytes at `13e60000` from `43880000`. The official `apu_boot` is
`40000` bytes, with an `ff`-filled final `400`; its read excludes that padding.
The separate incoming `apu_inst` occupies `13e60000..13e62c00`, ending exactly
at the native header address. Its staging range numerically includes the
peer's literal-addressed stack `13e60400..13e60600`. The native copy finishes
before the later store that can release the peer. Connecting those aliases,
staging reuse, actual reset behavior and header consumption needs a fresh
paired model; it is not proved by the older undefined-stack fixture.

No complete hardware startup, physical alias/reset/clock profile, paired header
handshake or Dual I.S. 2 support is established. The tested 65:24 packages and
published updater remain unchanged.

## Fresh copy-to-peer surveys and audited reproduction

Three new private surveys connect the actual ARM setup/copy to a fresh peer
CPU. They use the conditional clock fields above and explicit hypotheses for
the initial execution gate and address aliases. Peer instruction memory begins
undefined; only the 2,816 actual ARM copy stores populate it. The initial peer
gate opens after the actual zero store to `7c140720`; subsequent stores are
recorded, without claiming a complete physical reset-device model.

The peer stack's starting bytes now come from the original `apu_inst` staging
input at `13e60400..13e60600`, after the native instruction copy completes.
The original boot mapping ends before its excluded `ff` padding. The header
binding and ARM context come from their original native producer/scatter data;
caller registers 7/8/9 have the values produced by the earlier original caller
instructions. FP capability is an explicit input. No original function return,
peer-ready value, header signature or successful hardware response is supplied.

In these conditional surveys, the original ARM setup/copy, ready exchange,
controller call and actual stack return execute continuously. The real caller
then runs its native NEON header clear and publishes `13e62c00`. The peer
consumes that pointer and executes its own header stores, including signature
`1234` at offset `68`. Those peer stores remain in its dirty cache at the
current boundary; ARM backing still showing zero is not a reason to invent
a cache flush or completed handshake.

Survey 1 stops at peer `13e22f91`: a header store triggers a 64-byte cache-line
fill extending past the declared 108-byte object. Survey 2 declares 20 more
**undefined**, non-executable backing bytes to complete its two cache lines.
The ARM clear still writes exactly 108 bytes; the additional bytes remain
unknown. That run reaches original `BNONE` at `13e2720e`, which the frozen
interpreter does not implement.

The new optional [BNone layer](../tools/gx9_xtensa_boolean_branches.py) retains
the old CPU unchanged. The [reference comparison](../tools/gx9_xtensa_bnone_reference.py)
compiles unchanged QEMU `translate_bany`, with the original BNone `EQ` mapping.
It checks 5,184 operand/window variants, eight loop-end controls and sixteen
unknown-register/missing-or-changed-code controls against the original GX9
instruction. Original fetch, window, TLB and unknown-input guards remain.
The [reference receipt](../evidence/gx9-xtensa-bnone-native.json) pins the sources;
this is an instruction transformation reference, not QEMU system emulation.

Survey 3 selects this layer before creating its fresh CPU and reaches a new
**encoding boundary at `13e27226`**. The existing single-slot GNU CLIs
reject it; the additional encoding investigation below identifies a candidate
two-slot decode without executing it or replacing the firmware helper.
At this point ARM is still polling at `0413abf0`. The survey
records 60,633 ARM and 21,200 interpreted peer instruction observations, with
the exact copied instruction component and immutable boot prefix preserved.

These three initial runs remain **surveys**. Their private
drivers, derived runners, coupling diffs and complete observations are retained
under `gx9-native-copy-peer-survey-{1,2,3}`. A new
[maintained probe](../tools/gx9_is_native_copy_peer_probe.py) reproduces survey 3's
entire native/peer journal and all **46 output files / 345,888 bytes** exactly.
It then runs a fresh 40-case matrix: both releases, 32/64 physical-register
hypotheses, reset PS values 0/`1f`, two poison/bus-pattern pairs and one/four peer
instructions per ARM instruction. It also checks entry through the original
first jump at `13e20400`, alongside the older `13e20408` entry hypothesis.

All **33 main cases** reach the same unimplemented encoding at `13e27226`.
The seven dependency/profile controls retain these limits:

* Missing clock fields stop before the original clock test; a missing copy
  source faults at its original load.
* Omitting the initial release-gate model leaves ARM in its original poll for
  the bounded instruction budget, with no peer instruction executed.
* Omitting the instruction-RAM alias leaves that whole RAM object undefined.
  This prefix still reaches its existing boundary because it has not fetched
  from instruction RAM yet. This control establishes nonuse in this prefix,
  rather than a missing-alias fault or a physical mapping.
* Missing header-tail backing stops the actual cache-line fill. A read-only
  peer header stops its original store; omitting the BNone extension preserves
  the frozen interpreter's rejection.

The [independent chronology/output auditor](../tools/gx9_is_native_copy_peer_audit.py)
checks **2,214,992 native ARM observations**, **1,186,402 interpreted peer
observations**, 107,008 actual copy stores and **13,812,912 output/mask bytes**.
It rebuilds ordinary ARM objects independently, drives a fresh frozen peer CPU
only from actual ordered ARM stores, and compares the full peer/window/cache
journals and both bridge directions. A separate byte/LRU oracle reconstructs
all backing/cache payloads and masks; original vector checks preserve unknown
spilled values. These are observations, including retained faulting attempts,
rather than a count of completed instructions only. Original loader execution
adds 6,200 instructions and 1,360 checked stores.

The peer's actual header signature store is checked as dirty-cache output in
every main case; ARM backing still contains zero at that signature. The audit
does not flush it. See the [portable matrix receipt](../evidence/gx9-is-native-copy-peer-model.json).

Earlier auditor attempts are retained. One lacked the newly reached no-hit
`DHI` events; another assumed A5 witness bytes for every undefined spill.
The missing-tail case also exposed that the frozen cache implementation
completes its dirty writeback before a failing fill replaces the old entry.
The final auditor checks that exact terminal state without continuing the CPU
or changing its cache implementation. Another early auditor catalog lookup
incorrectly included optional zero-size records; it is now scoped to the three
components used in this audit. No source firmware or executed model changed.

This independently audits the joined sequence's chronology, retained bytes and
declared cache behavior. It is not a separate complete instruction-set
implementation, universal post-clock bit-dependence proof, physical profile
validation or a completed peer handshake. Physical clock/reset/alias/extension
behavior and Dual I.S. 2 remain unproved.

## The next encoding matches a HiFi2 bundle, with state still unresolved

The new [inventory](../tools/gx9_is_peer_hifi2_inventory.py) compares five
isolated, unchanged ISA tables through a separate
[multi-slot CLI](../research/gx9_xtensa_bundle_decode.c). Every accepted
instruction must re-encode **all slots and every instruction byte** exactly.
The earlier single-slot decoders and CPU models remain unchanged.

This distinguishes the CLI limitation from an unsupported table. For
`13e27226`, the GNU default table recognizes an eight-byte format but cannot
re-encode its slots. The controller table reports an undefined length; the
QEMU DSP3400 table has an undefined slot. A separate diagnostic wrapper retains
these failures rather than accepting the tables' partial opcode results.

The unmodified [QEMU HiFi2 configuration](https://github.com/qemu/qemu/blob/ae35f033b874c627d81d51070187fbf55f0bf1a7/target/xtensa/core-test_mmuhifi_c3/xtensa-modules.c.inc)
does reproduce the eight-byte instruction exactly as two operations:
`ADDI a2,a7,-8` and `AE_ZEROP48 aep0`. The following three-byte instruction
at `13e27231` reproduces as `AE_SP24X2S.IU aep0,a2,8`, after the original
`LOOPNEZ`. This is consistent with the surrounding zero-fill path, but the
packed store's complete execution semantics have **not** been independently
validated. These new operations have not been executed in the paired model.

The comparison includes all 343 distinct PCs from survey 3. HiFi2 agrees with
334 of the primary table's 342 accepted prior decodes. The eight differences
are the original four `IIU` and four `DIU` encodings, which this reference
configuration rejects. The remaining custom `EXPSTATE` encoding is still
handled only by the earlier separately bounded decoder. A HiFi3 table also
roundtrips the new bytes, with different audio operations and operands. Thus a
successful encoding roundtrip alone cannot select the physical configuration
or justify replacing the existing decoder wholesale.

There is an additional state requirement. Both HiFi2 operation classes list
`CPENABLE` as an **implicit input** in the original table. The prior model has
no initialized `CPENABLE` value or native write to it. It would be incorrect
to supply an enabled state just to continue. The matching
[Tensilica-generated Linux declarations](https://github.com/torvalds/linux/blob/8d7fe9885c62fc9a95bf55d9db244d9672a8aadc/arch/xtensa/variants/test_mmuhifi_c3/include/variant/tie.h)
describe eight 48-bit packed registers with eight-byte save slots for that
reference configuration; they do not identify GX9's actual coprocessor gate,
register initialization or packed-store behavior.

The [independent encoding audit](../tools/gx9_is_peer_hifi2_audit.py) replays
**1,750 strict decoder requests / 350 distinct original PCs** across the five
tables. It checks complete component hashes, the original QEMU table's Git blob,
all retained results, missing-bundle-byte rejection, external-configuration
rejection, implicit state inputs and unchanged legacy decoder failures.
See the [portable receipt](../evidence/gx9-xtensa-hifi2-decode.json).
This audits the new decoding inventory. The subsequent 40-case reproduction
above separately audits the joined startup chronology, bytes and cache state;
the physical configuration and new packed operations remain unresolved.

The next execution work must establish the required extension/gate state and
validate the packed operations, including pointer update and bundle semantics.
The actual CPU remains stopped at `13e27226`; no fill-helper return, ready
response, cache writeback, new firmware package or Dual I.S. 2 result is supplied.

The [standard-encoding scan](../tools/gx9_is_peer_cpenable_inventory.py) narrows
the gate question. It checks all 48 standard `RSR`/`WSR`/`XSR CPENABLE` encodings
across sixteen register selectors against the unchanged strict decoder, then
scans both complete components at every byte offset. The 273,408 bytes are
identical between 1.4 and 1.5. There are **no standard write or exchange
candidates**. The sole read-shaped sequence, at `13e21767`, starts at the last
byte of an unwind-record length and crosses into its CIE-reference field. It
is metadata, not a reached setup instruction. The earlier 9,748 static
instruction rows and survey 3's 21,200 executed observations contain no
`CPENABLE` operation. See the
[static scan receipt](../evidence/gx9-xtensa-cpenable-static.json).

This is evidence about the reference table's standard encodings. It does not
exclude a custom mechanism, pre-entry initialization or a configuration in
which the extension has different gating. No enabled state is inferred from
the absence of a write.

Cadence's [HiFi3 guide, legacy addressing table](https://manualzz.com/doc/57477010/cadence-hifi-3-dsp-user-manual)
documents `.IU` as using base plus immediate for both the effective address
and the updated pointer. This supports the inference that the preceding
`a7-8` adjustment positions the first `+8` store at `a7`. It resolves the
addressing convention, rather than independently validating all packed-store
bits, exceptions, bundle behavior or GX9's extension configuration.

## Parameter-bank publication and runtime enable

The [peer control inventory](../tools/gx9_is_peer_control_inventory.py) follows
36 original functions through 4,725 decoded control-flow nodes. It retains
both conditional edges and hardware-loop backedges. Constant-address analysis
identifies 374 memory references; unknown values stay unknown. One reached
encoding at `0ffe1a9a` is rejected by the generic GNU configuration. This is
an inventory of static paths, not an executed controller loop or proof that
other accesses are absent.

The original peer loop at `0ffe2abc` waits for flag `0ffc001c` to equal 1,
clears it, calls cycle function `0ffe2000`, then repeats. That cycle calls
`0ffe0760` at `0ffe27b0`. The latter conditionally reads the word at
`0ffc4b98`, corresponding to ARM workspace `+4488`, and uses it to select an
eight-byte bank at workspace `+4478+8*index`. It reads the high word at
`0ffe0b86` and low word at `0ffe0b8b`. The bank path requires a nonzero
halfword at primary-context `+63c`; the other branch bypasses these bank reads.
The physical flag trigger, timing, sample data and downstream correction
remain unverified.

The index publisher is **original ARM code**, already present in the retained
initializer execution. At `0413977a` (1.5), it stores both parameter words into
the inactive bank; `04139784` then publishes the new index. The independent
audit now checks the actual store order and integer calculation in all 16
positive initializer cases, including both initial binary indices and poisoned
surroundings. With original native cached parameter 420,000, the divisor is
210,000 and the published 64-bit integer is
`floor((2^48-1)/210000) = 1340357031`. These quantities have not been assigned
physical units. The previously active bank remains unchanged. The initial
binary index is still an input to this bounded suffix proof; it does not
execute the earlier SRAM clearing or peer startup.

The [runtime flag probe](../tools/gx9_is_runtime_flags_probe.py) executes that
same native initializer followed by the complete original caller at
`041c3446` (1.4) / `041c344a` (1.5). No context pointer, enable output, gain,
ready flag or firmware-function result is supplied. Settings kind 1/3 and the
word at `state+630` are explicit synthetic inputs. With the other tested raw
inputs zero, that word controls bit 6 of processing flags and original setter
`0413c52c` writes primary-context `+63c` to 0/1. Its parameter/filter-update
tail also executes, rather than returning a substituted success.

Both releases and paired run/single-step modes pass **16 complete runtime
returns and 16 expected faults**, **32 stages / 458,760 instructions**.
Missing setting/source/lens-ready input and a read-only runtime cache stop at
their original native accesses. An
[independent audit](../tools/gx9_is_runtime_flags_audit.py) reconstructs every
returned output byte from **46,216 native writes**, checks the exact original
core/sources/callers, bank arithmetic/store order and 15 independently decoded
peer instruction operands. See [runtime flag evidence](../evidence/gx9-is-runtime-flags-native.json).

This establishes a native ARM producer and the peer's matching static consumer.
It does not run a shared ARM/Xtensa cycle, prove that actual runtime inputs take
these paths, or distinguish Dual I.S. 2: the mode getter is never called.

## Active submode-1 gain publication

The isolated Unicorn build from upstream commit
`2bf1098e0defd95dd28553e78f853412e0507958` is now available as the local
`unicorn-arm-it-hooks-2bf1098-2` backend. Its library digest is
`fe152614716165d73858b3616ba263e1bc0da47b1b5f050552f0d4156d1d92bd`.
The retained copy proof checks 28 guarded native copies and six negative
controls with that exact library. The installed older library and failed
observations remain intact.

With the repaired backend, the original gain scatter copy completes before
mode-20 body setup. Extending the declared work object to its original
pre-context boundary (`B+46cc`) exposes a read at `0x05f9ba88`, after 870
native instructions. This is ordinary requested-gain state, rather than the
earlier emulator IT-state failure.

The [active gain probe](../tools/gx9_is_active_gain_probe.py) supplies nine
explicit synthetic gain scalars there and poisoned output storage for the
three reset words at `0x05f9b9f8`. It starts a fresh CPU for each case and
executes the original parser, application, scatter copy and gain setters.
No controller completion, firmware-function return or ready bit is supplied.

Eight positive cases cover two distinct scalar ramps, firmware 1.4/1.5 and
run/single-step execution. Original code publishes all nine gains into both
its cache and controller context:

| Field | Native layout checked |
| --- | --- |
| Requested matrix | `0x05f9ba88 + axis*12 + channel*4`. |
| Cached matrix | `0x05f9ba28 + axis*12 + channel*4`. |
| Controller destination | `context + 0x15c + axis*336 + channel*112`. |

Both indices run from 0 to 2. Every published scalar is checked against its
independent fixture value. The original ROM flag at `0x03f06c44` selects this
requested-scalar path in both releases. Four omitted-input controls retain the
original read boundary at `0x05f9ba88`. All paired execution modes have equal
registers, memory outputs, instruction traces, writes and fault records.

The third survey reaches a further undeclared read at `0x05f9ba04`, at
instruction `0x0413ba24` (1.4) / `0x0413ba28` (1.5). The original function
there compares three cached control words with its requested values and
stores changes to the controller context. The subsequent fresh fixtures
declare those three ordinary cache words, initially zero or `a5` bytes.

The maintained fifth survey contains **12 stages / 16,664 instructions**.
All eight positive parser/application calls return, after 1,648 instructions
each, with their saved registers and stack preserved. They publish all nine
gains, clear all three reset words, and write the three control words to 1
in both cache and context (`context+658`). The processing mode becomes 4;
the mode getter does not execute. These remain stock mode-1 GX9 images, so
the result does not distinguish Dual I.S. 2 capability. The actual producer
of the requested gain matrix and controller initializer were outside that
proof. The subsequent results below close those bounded CPU dependencies;
physical calibration and peer startup remain unresolved. See
[active-gain evidence](../evidence/gx9-is-active-gain-native.json).

The earlier surveys retain their narrower stops: the first declares no reset
output, the second declares only its first word, and the third stops at the
control-word cache. They are not relabelled as complete calls. The fourth
first returns with that cache declared; the fifth adds independent reset,
control-field and processing-mode checks. No native firmware bytes changed.

```sh
LIBUNICORN_PATH=work/toolchain/unicorn-arm-it-hooks-2bf1098-2/build \
work/arm-emulator-venv/bin/python tools/gx9_is_active_gain_probe.py \
  --manifest work/toolchain/unicorn-arm-it-hooks-2bf1098-2/build.json \
  --copy-proof PRIVATE/gx9-is-scatter-fixed-1/summary.json \
  --reset-output --control-cache --out work/new-private-active-gain-run
```

## Native gain production and post-peer initialization

The original gain producer is `0x04138fc4` (1.4) / `0x04138fc8` (1.5).
It computes the matrix at `0x05f9ba88` from its scalar argument, ROM tables
and body coefficient. It also clamps the argument and writes its reciprocal
scale. The [new probe](../tools/gx9_is_gain_producer_probe.py) starts the matrix
with poisoned bytes; every gain is written by original instructions.

The native matrix includes low/high clamp cases, the 300/301/350/400 transition,
arguments beyond the upper bound, five supplied body coefficients and the
original initial-apply branch. The
[independent scalar oracle](../tools/gx9_is_gain_math.py) rounds each single-
precision operation separately and uses the original ROM constants. Forty-eight
complete calls join the producer to the original reply parser and mode-20 /
submode-1 application, with continuous RAM and no host output handoff. A
further 48 complete calls cover the producer alone. Twenty missing/read-only
controls retain their actual native faults. Across both releases and execution
modes, this is **116 stages / 107,180 instructions**.

Static original callers include startup call `0x0413ab20` and runtime call
`0x041c2924` in 1.5. The runtime caller is now executed in the separate proof
below. The earlier producer-only proof's scalar argument and coefficient remain
explicit CPU inputs with unverified physical units.

The [controller-initializer probe](../tools/gx9_is_controller_init_probe.py)
then executes the original startup suffix at `0x0413ac68` (1.4) /
`0x0413ac6c` (1.5), **after the unresolved peer-ready checks**. Its authored
caller supplies the original ten-register prologue's frame, the BODY address,
zero in R7 and a workspace pointer. Original code binds the primary/secondary
contexts, runs the complete initializer (`0x0413a1a6` / `0x0413a1aa`) and
returns through its original epilogue. No primary/context pointer, ready flag,
gain result or firmware-function return is supplied by the host.

BODY state, calibration caches and filter coefficient tables come from the
original initialized-data scatter record. Processing/cache buffers use their
original zero-initialized data extent. The separately declared workspace is
24 KiB; it is an emulator input, not a verified camera allocation.

The initializer requires a valid binary index at `workspace+0x4488`. Original
code selects `workspace+0x4478+8*uint16(1-index)` in the examined store.
Both supplied indices 0 and 1 return with either zero or
`a5` surrounding workspace bytes. An all-`a5` index reaches a real out-of-bounds
write at `0x20036758` and faults; it is not masked or treated as success.
The later bank audit above identifies its original ARM publisher. The initial
index before this bounded suffix and the earlier complete startup remain unproved.

All 16 positive run/single-step cases return with the saved CPU registers and
SP intact, bind the original context offsets and write BODY `+0x58` to 1.
That last value is an output of the original startup suffix, **not evidence
that the earlier peer handshake ran**. The initializer supplies body coefficient
1.0 and calls the gain producer with its original ROM argument **35.0**.
Cached and requested gains both become:

```text
209538, 1676310, 255000
419077, 3352621, 255000
419077, 3352621, 255000
```

The nine entries match the independent oracle. The mode getter is not called.
Twenty-four controls retain invalid-index, absent calibration/processing/table,
and read-only state/workspace faults. This is **40 stages / 269,664 instructions**.
No gyro sampling, peer firmware execution, lens transport, actuator correction
or full reset path executes.

The [independent retained-output audit](../tools/gx9_is_startup_audit.py)
checks both datasets: **156 stages / 376,844 instructions**, with 112 complete
returns and 44 expected faults. It rehashes the complete original programs,
archived sources, fixed core and compiled caller data. All paired CPU modes
match. For every returning call, it reconstructs every declared output byte
from the original fixtures and **64,008 native writes**, in addition to the
pointer and independent gain checks. That establishes retained-output fidelity;
it does not independently validate the full filter response or physical
controller behavior. See [portable evidence](../evidence/gx9-is-gain-startup-native.json).

The native guard/CPU source is unchanged. The longer calls use saved derivatives
of the pinned runner with only the instruction budget increased from 2,000 to
4,096 (producer) or 20,000 (initializer). The audit checks that exact difference.
Earlier initializer surveys preserve their narrower missing-input stops. Run6
stopped in the host negative-control checker because an unmapped access uses
a numeric Unicorn code; run7 checks that code's read/write meaning and the
same exact native address. No firmware or native fault was changed to pass it.

## Initialized context through the reply/application call

The [joined probe](../tools/gx9_is_initialized_application_probe.py) now runs
the original gain scatter copy, pointer binding, complete initializer, gain
producer, reply parser and mode-20/submode-1 application continuously in one
fresh CPU. It reuses only the independently audited initializer's **input**
fixtures. There is no host readback/patching between native calls, and no
host-supplied primary context, requested gain matrix or initialized flag.

Processing submode 1 and the `20` reply are still explicitly synthetic inputs.
The preceding peer handshake and actual lens acknowledgement do not execute.
Both releases, zero/poisoned surrounding workspace and both valid binary
indices are covered in paired run/single-step calls. All eight positive chains
return after **14,410 instructions each**, with the original saved registers
and SP preserved. The gain matrices match the initializer's ROM-35 / coefficient-1
oracle and the actual context fields. The application reaches processing mode 4,
clears the three reset words and publishes the three control fields as 1.
The original mode getter does not execute.

Eight omitted-reply/read-only-state controls execute the initializer, then stop
at the original parser's actual missing read (`0x062194c2`) or protected write
(`0x0635093a`). They do not receive a successful reply substitution. The complete
dataset has **16 stages / 217,716 instructions**.

The [independent joined audit](../tools/gx9_is_initialized_application_audit.py)
checks the original program/source/caller hashes, initial inputs and native call
order. It reconstructs every returned output byte from **23,040 native writes**
and checks the gain/context/control results against their independent oracles.
See [joined evidence](../evidence/gx9-is-initialized-application-native.json).
This closes the former gap between initialized backing and the bounded body
application. It does not establish physical controller operation, Dual I.S. 2
performance or a complete negotiation/transport loop.

## Runtime scalar production from status and lens records

The [runtime probe](../tools/gx9_is_runtime_matrix_probe.py) joins the audited
original binder/initializer to the complete runtime caller at `0x041c26fc`
(1.4) / `0x041c2700` (1.5), in one fresh CPU. The host supplies raw status or
explicitly synthetic lens records. It supplies no computed scalar, requested
gain, controller pointer or ready output. Original initialized-data bytes and
zero-initialized history storage retain their scatter-record provenance.

With the lens-ready input clear, original code divides the status halfword at
`0x06352e26` by 10. With it set, the examined path reads the original calibration
extractor at `0x0417f3fe` / `0x0417f402`. Eight arrays of single-precision lens
coefficients feed three polynomials in the signed measurement minus its lookup
value. Capability bit 6 selects point interpolation; the other tested branch
indexes the arrays directly. The examined result is `(1+B)*A+B*C`, with
nonpositive polynomial values cleared and a nonpositive combined result falling
back to the halfword at `state+0xb2c`. These names describe arithmetic, not
verified physical units. Further capability/request branches remain untested.

The matrix covers status zero/500, direct coefficient selection, first/last
points, interpolation on either side, an exact point and the nonpositive
fallback. Both releases pass paired run/single-step calls: **36 complete returns**
and **16 expected faults**, **52 stages / 693,300 instructions**. Missing status,
points or coefficients and read-only runtime state stop at their actual native
accesses. The earlier surveys preserve their missing-request/history stops.

The [independent audit](../tools/gx9_is_runtime_audit.py) reconstructs every
returned output byte from **95,308 native writes**. It checks original program,
source, core and compiled callers, then independently calculates interpolation,
the polynomials, clamp/reciprocal and every gain. Requested/cache matrices and
all nine context gains agree. The original initializer supplies coefficient 1;
the runtime caller computes and publishes the scalar without host intervention.
See [runtime evidence](../evidence/gx9-is-runtime-scalar-native.json).

The mode getter is never called. This closes a bounded scalar-input dependency;
it does not distinguish Dual I.S. 2, establish actual lens calibration records,
or execute the preceding peer handshake, lens transport or physical correction.

## Next evidence

Verify the physical cache/profile behavior behind the strict model's `IIU`
boundary. The optional stateful index model reaches `RITLB1` under declared
geometry, while incompatible geometries retain incomplete initialization;
the separate region-translation hypothesis preserves supplied mappings and
executes the original attribute updates. Its optional data-cache layer now
reaches the publisher and exposes different external/local shared-memory
results. Establish the actual translation option, memory attachment and
physical state and verify the actual vector/stack arrangement. The optional
window layer now executes the original spill/restore handlers under the
32-register hypothesis while preserving undefined saved values. Both register
counts reach the same remaining controller boundary. The local-memory layer
stores native readiness in the original
ARM context and executes the original `loader3` lock initializer/acquisition.
Trace the unprovided `7c15024c` controller register and subsequent controller
operations, then join the complete caller to header publication. The fixed
header binding and publication slices are separately verified; the paired
model still stops at its actual hardware boundary. Execute the preceding ARM
device setup and full peer startup/control path. The register-window model now agrees with
original QEMU helpers and the first software exchange runs without supplied
ready values; the target's complete configuration and physical shared-memory
behavior remain unverified. The EXPSTATE encodings,
interrupt-3 callback and 32-byte sample mailbox are now identified statically;
verify their actual hardware source, normal producer and acknowledgement.
Join the peer's conditional reads to the native ARM bank/index and enable
publishers. Complete the remaining calibration capability/request
branches and join initialized state to actual
negotiation/transport and compare with G9's controller behavior. The bounded CPU chains do not execute a real
controller acknowledgement or prove that physical GX9 hardware can provide
Dual I.S. 2.

There is no GX9 Dual I.S. 2 installation package or physical success claim.
The owner's GM1/GM5 test builds and installed camera firmware remain unchanged.

# Inferred region-state contract for graphics startup

The original GM5 graphics initializer now gets past its indexed region-state
accesses, emits a real service-11 request and waits for its original ARM worker.
That request-stage proof stops before returning or signaling the drawing
semaphore. A subsequent [real reply exchange](gm5-graphics-service-startup.md)
does complete those native operations. The new region model is a
bounded software contract inferred from the original callers, with explicit
initial state. Physical memory allocation, address translation, register reset
values and bus timing remain unverified.

## Native contract and inference

Range helper `4027864d` divides the address into a high-nibble bank and a 2 MiB
region index. Helper `400b3366` selects bank `9c02a200`, reads indexed halfwords
at `9c02a000 + 2*index` until stable, then returns that word. Query wrapper
`400a69f3` tests bit `100`.

The state-change wrappers use a keyed sequence:

```
8114 -> 9c02a242
bank -> 9c02a200
5489 or 5963 -> indexed halfword
1991 -> 9c02a240
```

Native `400a6a1f` accepts only prior bit8=0, submits `5489` and returns 1900;
with bit8 already set it returns 1905 without submitting a change. Its paired
`400a6a66` requires prior bit8=1, submits `5963` and returns 1900; with bit8
clear it returns 1906. The abstract model therefore treats **5489 as set-bit8
and 5963 as clear-bit8**, rather than storing those command tokens as status
words. This inverse relationship is an inference from paired caller behavior,
not a measured silicon transition or a naming of physical allocation states.

The model has 16 banks of 128 one-bit entries. Both the complete 256-byte bitmap
and selected bank are explicit inputs. It stages a command after the key and
changes the bit only on the commit word. Only the indexed table and exact
selector/key/commit words are bound; adjacent registers remain unknown.
Unsupported keys, commands, widths, sequencing and overlapping ordinary maps
or recorders are refused. A continuation with an open transaction is rejected;
clean continuations preserve the actual output bitmap and bank.

Native PSW helpers `400a6ad2/adb` disable/enable bit `800`. Their original
instructions execute; automatic C exports that omit those flag effects are not
used as replacements.

## Tests and retained backend

`region_table_v1` is a separate DSP/strict-alignment backend. Its SHA-256 is:

```
ab4d03862f3469ecd25707e2519dc359036098a79fa7e19eec5e559df1484a69
```

Older strict, DSP and cache backends are retained unchanged. The new sources
are `tools/mn103_simulator/region_model.c` and `.h`; the Python scenario key is
`region_table`, with `bits` and `selected_bank` fields. Model state, events,
source/build hashes and original executable inputs are retained in receipts.

Five regression groups pass:

* ASan/UBSan C checks for bank separation, staging versus commit, edge index,
  inverse transitions and invalid transfers.
* Original paired wrappers in both CPU execution modes: success, repeated
  operation rejection, inverse operation, repeated inverse rejection.
* Original query for both bit8 inputs, including its return value and PSW
  critical-section behavior.
* Unknown/unkeyed/adjacent accesses preserve a stop and perform no commit.
* Invalid or overlapping profiles and open-transaction resumption are refused.

Log: `work/gm5-region-table-native-tests-1.log`. The separate backend also passes
49 alignment controls and 16 native updater controls:
`work/gm5-region-table-alignment-1` and `work/gm5-region-table-updater-1`.

```sh
python3 tools/mn103_simulator/build.py --variant region_table_v1 \
  --unsigned-immediates --strict-alignment --dsp-context --jobs 4
work/arm-emulator-venv/bin/python -m unittest discover -s tests \
  -p test_gm5_region_table.py -v
```

These checks establish implementation and native caller behavior under the
declared state contract. They do not independently establish the hardware's
response to these commands.

## Whole original graphics initializer

`tools/gm5_graphics_startup.py request` runs the whole original `40240777`
initializer from the coherent, returned native font state. It retains these
explicit inputs and omissions:

* The observed two-byte configuration latch `9c015022` starts at zero.
* The existing native cache-command bank `9c010008/0e` supplies its separately
  tested bit4 polling contract.
* Byte `93e0001f` starts clear for an uncontended single-CPU lock. Original
  BSET/BCLR and PSW save/restore run; cross-CPU contention timing is unmodeled.
* Stores to selector `9c02a24e` and pulse words `9c02a258..25c` are recorded
  without readable backing, physical memory effects, ACKs or job completion.

Two region controls start the nine visited bank-1 entries 16..24 clear or set.
They finish with identical complete CPU state and every ordinary memory dump;
the set case executes nine native clear commands. Native registration installs
callback `40240934`, the initializer sends these actual bytes:

```
0b800c00000000000000000000a86a11
```

This is service `800b`, length 12, opcode 0, mode 0 and pointer `116aa800`.
Task 7 enters its real waiting state. Semaphore 70 remains zero. Disabling the
region model preserves the original write fault at `400b3371`/`9c02a200`.
Supplying a held lock keeps original `7bc874c3` polling and sends no request.
Service registration still updates its own mask before acquiring the lock;
that update is distinct from producing a transfer-ring message.

Maintained proof: `work/gm5-native-graphics-request-2/summary.json`. The first
maintained held-lock assertion compared the registration prefix as well as the
transfer rings and failed on that legitimate mask update. It was corrected to
check the unchanged transfer rings and held lock. The failed record/log is
preserved; it was not a bypass of the original lock.

The [graphics startup record](gm5-native-graphics-startup.md) follows the real
request into ARM and its next device boundary. These programs have no USB
transport and prepare no update package. No camera or card was changed.

## Complete region transactions across original CPU/task switches

The optional `region_table.snapshot=true` mode now saves a portable308-byte
`region-state.bin`. Its `RGS1` format contains selected bank, staged index,
keyed/staged flags, staged bit value, error marker, three64-bit access/commit
counters and all256 bitmap bytes. The log handle is reopened separately.
`REGION_LOAD` restores that complete state; `REGION_SAVE` preserves it after
execution. The new Python continuation checks every field against the native
report and hashes the exact file. A CPU or task switch cannot silently discard
a pending key/write or reset its counters.

The older bit-array/bank-only continuation remains available for isolated
quiescent controls. It refuses an open transaction and does not claim cumulative
device-state retention. The genuine two-processor startup always uses the full
snapshot option. Both modes now reject faulted native region histories.

Four new tests cover native continuations after the key, staged write and
commit, complete CPU/memory/device equality with uninterrupted execution, and
the original commit error caused by deliberately discarding pending state.
Standalone ASan/UBSan controls roundtrip every operation boundary, retain64-bit
counters/log binding, reject all308 truncated lengths, trailing bytes,
malformed flags/counts and error states, and preserve the destination on failed
loads. All five older region tests also pass on the new backend, including
native fast/step controls and unknown-access refusals.

The separately linked executable is
`work/toolchain/gm5-region-state-v1/gm5-mn103-sim-region_state_v1`, SHA256
`c886b4de9361284bf18e78fbd027246fd397eb5c0245e356b4e126709046b5e8`.
The relink rebuilds only the relevant device/model harness and compiles its
runner against the same frozen GNU CPU objects/libraries. Earlier executables
and objects remain unchanged. Twenty-six backend/source/frozen pins are
verified. The snapshot is an emulator feature; no camera firmware is modified.

The genuine main-task continuation now runs from its pending original region
access with two explicit unmeasured initial bitmaps, all clear or all set.
Both visit bank1 indices0..24 and read each entry twice. The clear input
executes its own25 keyed transitions; the set input requires none. There are
100 verified reads,150 writes and25 commits across the two runs. The model
still describes only the inferred bit8 contract; physical allocation,
translation, controller timing and hardware correctness remain unverified.

Both reach the same original scheduler choice after9594/8819 instructions:
task8050, entry7bd1b8f4, followed by task804f, entry7bd1bb6f. The native kernel
selects these tasks, saves outgoing SPs and publishes runnable TCBs. Their
original ROM descriptors and constructor-generated frames are checked before
the two native load/return instructions execute. No frame, task choice, ready
result, IRQ or reply is supplied by the host.

`tools/gm5_region_startup_audit.py` independently verifies those eight native
executions/19349 instructions, exact whole input CPU/RAM/device state, all250
region events and complete snapshots, both original frame restores and the
suspended peer CPU's registers/whole stack. Region keys/flags/bits/counters,
serial FIFO/state and strict-register bytes remain unchanged across the
load-only restores and subsequent8050 worker execution. The original CPU is
not rerun by the audit. Two additional refusal tests reject changed activation
entry/argument and an outgoing SP that was not actually saved by native code.

The [dual-kernel record](gm5-dual-kernel-emulation.md) tracks the later original
workers and current bootstrap-frame boundary. Full startup, filesystem message
delivery, interrupts and LCD rendering remain unfinished.

# Native drawing service and pending graphics commands

The original drawing wrapper now completes three further two-CPU service
exchanges and reaches a clean graphics-event wait. It submits its own command
data, but the emulator does not execute that data. The drawing-context pointer
at `70a92e24` is still zero. No LCD frame or camera EIR failure has been
reproduced.

This continues the [graphics startup exchange](gm5-graphics-service-startup.md).
The source states already include native font startup, graphics allocation,
the service11 reply and the original semaphore70 signal/acquisition. They are
bounded startup states, not reset-to-camera boot.

## Actual request/reply sequence

`tools/gm5_drawing_service.py` starts at the clean MN103 instruction `7bc952c2`
and supplies an explicit, unmeasured halfword input at `9c01503a`. Both 0 and
`5240` follow original code into these requests:

| Native request on service800a | Original ARM reply | Resulting native progress |
| --- | --- | --- |
| `0e` | opcode `0e`, value1 | MN103 sends the next configuration request. |
| `0f`, parameter `021c02e0` | opcode `0f`, status1 and native buffer/configuration data | Original allocation and graphics setup return through the worker. |
| `1f` | opcode `1f` | MN103 continues to another graphics request. |
| `14` | No reply yet | ARM submits a second command list and waits for an engine event. |

Requests come from the real MN103 ring. Replies come from the original ARM
worker after its native IRQ, queue and scheduler path. The host transfers the
actual rings and coherent peer RAM; it does not construct reply payloads,
write the drawing pointer or supply callback results. Each completed exchange
preserves the suspended MN103 task frame until original stack restoration.
The receiver/wake and continuation use the same bounded IRQ/idle fixtures
documented in the font and graphics startup records.

The new clean terminal state is ARM PC `5731c`, immediately before a halfword
read of `9c00f014`. The original poll is waiting for mask `01000000` (bit24).
No value for that register or event is supplied. The current strict device
model still refuses the read if execution is advanced. This is a missing
graphics-engine behavior, not a reproduced camera exception.

Maintained runs:

* `work/gm5-native-drawing-service-4/summary.json`: hardware word0, additional
  command storage initially zero.
* `work/gm5-native-drawing-service-5/summary.json`: hardware word`5240`,
  additional command storage initially A5.

The two runs have identical submitted command words. The unmeasured hardware
input survives every MN103 continuation as its own retained input/dump. This
guards against a fixture accidentally resetting the nonzero input to zero.

## Bounded transport models

The optional ARM profiles now preserve native FIFO words and command-list
descriptors. Queue capacities and the pending-work busy mask are explicit
fixtures, not measured silicon parameters.

| Offset from `9c00f000` | Contract derived from original ARM code |
| --- | --- |
| `000/002` | Native word FIFO writes as low/high halfwords; reads report available word credits. Original reservation helper `57a62`, writer `57aa0`. |
| `050/052` | Command-list physical address, written as low/high halfwords. |
| `054/056` | Submission word `40000000 \| (word_count-1)`, written as low/high halfwords. Original submitter `3c404`. |
| `058/05a` | Available command-list credits. Original credit helper `3c3c8`. |
| `020/022` | Existing immutable graphics-status input, with explicit pending-work busy bits ORed in. |

`018/01a` retain the earlier strict initialization-store contract. They are
separate from the list-address port. An initial exploratory interpretation
confused these offsets; the retained native access to `050` disproved it
before a successful submission was accepted.

The FIFO queues five original words, forming two reviewed `42` packets:
`42003001,c` and `42000002,18c6318c,18c`. No word is consumed. The command-list
profile queues these two original descriptors:

| Physical address | ARM ordinary-RAM view | Word count | Counted packets |
| --- | --- | --- | --- |
| `119f6600` | `219f6600` | 27 | 10 |
| `119fa600` | `219fa600` | 203 | 59 |

The descriptor observer reads the actual mapped RAM at submission. It records
the input for analysis; recorded bytes are not a substitute for a future
engine fetching live memory. No list is consumed, no credit is returned, no
interrupt is generated and no GPU completion or pixel data is supplied.
Pending work keeps the modeled graphics-status busy bits set.

Original command-buffer pointers at `3c0bac` publish eleven buffers, each
`1000` words according to native context capacity `2fe86c+78`. The prior RAM
map ended at `219f7000`, covering only part of those allocations. The new
driver validates the native pointers and extends ordinary storage only through
the missing page-rounded tail, `219f7000..21a23000`. It retains existing data
and lets original code fill the new storage. It supplies no allocator result,
buffer pointer, command count or command words. The earlier failure at
`219fa600` was a missing emulator RAM map, not evidence of a firmware overflow.

### Packet framing is not execution

Original emitters establish count/index fields for packet classes `43`, `45`,
`46`, `47` and `48`. The `43` emitter `3feda` shifts its index by14; the other
reviewed emitters shift by12. Native regression probes exercise those emitters
and compare the emitted header and payload with the decoder. Both submitted
lists are fully framed, including floating-point words and pointers retained
as raw values. Their register meanings, processor payloads and rendering
effects remain unknown. These are graphics-driver commands; finding them does
not establish an EIR capture-color transform.

`decode_list_framing()` stops on unknown opcodes, unsupported extents or
incomplete packets. It does not silently skip unreviewed words. Partial port
writes, pending queues and descriptor state survive clean snapshots. Full
queues keep native credit polling blocked. Invalid ordering, addresses,
lengths, flags or overlapping device profiles are refused.

### Setup observations

Original setup writes at `00c`, `010` and `05c` are narrowly recorded without
readback or effects. They share the strict graphics page without opening the
rest of that page to ordinary RAM. Unknown reads, neighboring writes and
modeled-register overlaps remain errors. The `00c/010` pair brackets the
original event wait, but the recorder does not claim interrupt enable,
acknowledgment or completion semantics.

Unicorn's STRH write hook can expose the full source register even though the
bus transfers only16bits. The FIFO/list adapters mask the value to the actual
transfer width. The first exploratory FIFO attempt exposed this adapter issue;
it was corrected before accepting the original packet stream. Earlier failed
explorations remain retained under their original paths.

## Public source lead

The original ARM image contains `TAKUMI Corporation` at `290b78`, referenced
by native graphics initialization data. TAKUMI's own
[GV300/GV500 announcement](https://www.takumi-corp.com/en/new-gshark-takumi-series-graphics-accelerator-ip-coregv500-and-gv300-supporting-2d-vector-graphics/)
documents OpenVG1.1 graphics IP, and its
[GSV3100 page](https://www.takumi-corp.com/en/products/gsv3100/)
describes combined shader and OpenVG hardware. This makes TAKUMI driver
documentation a concrete lead. It does not identify the GM5's exact GPU core
or establish that another core has the same command protocol.

The later [native renderer query](gm5-arm-renderer-identity.md) now reports
`TAKUMI Corporation` / `GV210` / `1.1` in both execution modes. This identifies
the driver's declared core name without reading a physical hardware ID. Its
precise silicon revision and command protocol remain unverified.

Nuvoton's official
[Linux BSP manual](https://www.nuvoton.com/export/resource-files/en-us--N9H2_N329_Series_MPU_Linux_2.6.35_BSP_User_Manual.pdf)
lists `/dev/gshark` and `drivers/char/ovg/` for N3291x. No matching driver was
found in the inspected `drivers/char` directory of the separate official
N32926 BSP. That is an uncompleted source lead; no foreign GPU implementation
has been transplanted and no register compatibility is claimed.

## Reproduction and validation

Use the retained private startup states, both native backends and a fresh
output directory:

```sh
work/arm-emulator-venv/bin/python tools/gm5_drawing_service.py \
  --out work/gm5-drawing-transport-new
work/arm-emulator-venv/bin/python tools/gm5_drawing_service.py \
  --out work/gm5-drawing-transport-control-new \
  --word-fixture 0x5240 --storage-fill 0xa5
work/arm-emulator-venv/bin/python -m unittest discover -s tests \
  -p 'test_gm5_arm_graphics_*.py' -v
work/arm-emulator-venv/bin/python -m unittest discover -s tests \
  -p test_gm5_drawing_service.py -v
```

The dedicated transport/state regressions cover FIFO/list native run/step
execution, halfword resumption, full-queue busy behavior, malformed commands,
strict observation boundaries and original software-list emitters. The joined
regression checks both input/storage controls, actual replies, original task
frames, ROM protection, pending descriptors, clean snapshot restoration and
continued refusal of the unmodeled event-status read. Its two groups pass in
`work/gm5-native-drawing-service-tests-1.log`.

The complete repository suite passes **239 tests, zero skipped**, in356.715
seconds: `work/gm5-drawing-transport-repository-tests-1.log`. Earlier227-test
results belong to the previous graphics-startup source state.

The next requirement is executing the reviewed engine commands against live
RAM and deriving their event behavior before resuming this clean wait. Setting
bit24 by hand would bypass that requirement. Drawing-context return, stock
menu composition, LCD scanout, EIR-specific failure reproduction and another
camera candidate remain unverified. These tools perform no USB, SD-card or
physical flash operations.

The subsequent [event-control record](gm5-graphics-event-control.md) translates
four original CPU helpers to checked C and adds a narrow inferred bit24 latch.
The actual worker clears stale input and keeps polling with zero pending
status. The old clean snapshot is preserved; this continuation still executes
no engine commands and produces no fresh completion event.

The later [upload-sequence record](gm5-graphics-upload-sequence.md) verifies a
fifth CPU helper's C translation and identifies two waits, with the count write
between them. Original metadata partitions the copied program into12-byte
records; its base upload argument is2034words/8136bytes. All26pending program
descriptors match the metadata arithmetic. Neither wait is completed.

A separate [parent-font diagnostic](gm5-native-parent-font-diagnostic.md)
explicitly enters the post-video context-publication window. It allows24actual
font exchanges across stock/EIR controls, including EIR's24×20 metrics, before
a shared missing-surface fault. That startup-order fixture is not a continuation
of the pending graphics wait or a rendered LCD proof.

The [opt-in inferred engine](gm5-inferred-graphics-engine.md) now starts before
the first submission, executes supported setup packets and a live-RAM program
copy, then lets the original worker pass both upload waits. The later work
batch is still refused. Register effects, index1c serialization, copy trigger
and marker-event production are explicit model assumptions; this is not a
hardware-validated graphics initializer. The transport-only results above
continue to apply with that profile disabled.

The additional [program-fetch profile](gm5-graphics-program-fetch.md) retains
the next native mode/selector prefix, fetches the copied first record under
an explicit12-byte addressing hypothesis and stops on its unknown instruction.
It retires no further list and creates no event/reply/pixels. The original
CPU selector fragment independently matches checked C in16executions.

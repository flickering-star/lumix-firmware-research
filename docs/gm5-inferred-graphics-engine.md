# Inferred graphics setup and program-copy engine

An opt-in graphics sequencer now lets the original ARM worker pass its two
program-upload waits and reach a clean later submission boundary. It consumes
the real setup packets, copies **2,034 words / 8,136 bytes** from live native
RAM and interprets two original markers. The CPU clears those events through
its original helpers.

**The device effects are an inferred functional model, not verified GV210
hardware semantics.** In particular, the count-triggered copy, index1c
serialization and marker-to-bit24 interpretation are explicit assumptions.
The later [GT2D manual comparison](gm5-gshark-family-reference.md) corroborates
the PE synchronization packet and bit24 relationship in related hardware;
it leaves exact GV210 execution and its incompatible DMA fields unverified.
This does not establish successful graphics initialization, a request14 reply,
native drawing-context publication, image rendering or LCD output. It does
not reproduce the camera's EIR restart.

## What executes, and what is assumed

The model is `tools/gm5_arm_graphics_engine.py`, enabled only by an explicit
`graphics_engine_state` scenario. Existing FIFO/list/event profiles retain
their prior behavior without it. Original ARM instructions, queue handling,
allocator, calls and waits execute in the same native backend.
The GV210 name comes from the [original software query](gm5-arm-renderer-identity.md);
the physical core revision is still unverified.

| Operation | Evidence and scope |
| --- | --- |
| Counted framing | Original CPU emitters establish classes `42/43/45/46/47/48`, counts and index shifts. |
| Register packets | The model retains the reviewed setup indices and raw payloads. Interpreting these as banked state loads is inferred; pixel effects are not implemented. |
| Program copy | Native metadata proves word counts and sources. The model interprets class45/index28 as the trigger for a bounded live-RAM word copy into explicit internal program storage, at target 0 only. The real hardware trigger and destination units remain unverified. |
| Serialization | Class45/index1c value 0 serializes the one supported work type in this model. This is a stated model choice, not proof that the hardware register is otherwise inert. |
| Event | Class48/index22 tag 1, preceded by class46/index41 value 0 and supported serialization, latches bit24. The tag and wait-mask relation is native; its hardware event effect remains inferred. |
| Credits | Supported FIFO words and lists retire immediately; credits return as a functional queue model. Hardware concurrency, timing and cache visibility are not reproduced. |
| Unknown work | Unknown opcodes, indices, extents, control values and transfers refuse execution. No following marker is processed after an unknown command. |

Every program copy fetches current ordinary RAM. Neither recorded submission
bytes nor an expected firmware reply act as completed work. Capacity and initial
program storage are explicit inputs; original code never receives a supplied
context pointer, ready flag or API return.

The sequencer must start before the first queued command. Enabling a fresh
instance on an existing FIFO/list backlog is rejected: the historical ordering
between those queues cannot be recovered from their final contents alone.
Partial native halfword writes, partial FIFO packets, program storage, banks,
counters and event state survive clean snapshots. Fault snapshots remain
ineligible for automatic continuation.

## Original startup replay

`tools/gm5_graphics_engine_startup.py` starts from the actual op0f handoff with
empty transport queues, before any setup command has been submitted. It runs
the original worker to idle, checks that the **entire actual reply ring** and
peer RAM match the original execution, then reuses the corresponding retained
MN103 continuation's next request. The same checks cover op1f. Thus later
retained peer inputs depend on verified identical reply/peer bytes, not an
invented response.

Original request14 then runs under the inferred engine. Three native lists
retire: 27, 203 and 8 words. The separate FIFO contributes five words. There are
75 supported packets in total at the clean boundary, one program copy and two
markers. Both events start from zero pending input and are later cleared by
the original CPU. No event bit is seeded at a wait PC.

Original execution stops cleanly at `2b050`, immediately before submitting a
new 73-word list. It has not replied to request14 or published the MN103 drawing
pointer. With the setup-only profile, continuation processes the supported
prefix, then refuses class45/index0 value1. The separate optional
[program-fetch hypothesis](gm5-graphics-program-fetch.md) permits observed
mode1/3 and index18 writes, then stops at the first undecoded program record.
Neither path produces a third event or executes GPU work.

The next list contains mode1/index18=0 and mode3/index18=21, each followed by
index1c=0 and opcodeA0. As an **unverified lead**, interpreting index18 as a
12-byte program-record offset selects two seven-record groups whose21raw words
differ in only two positions. The differences are word1 of record0
(`06cc0000` versus `aacc0000`) and word1 of record5 (`06000000` versus
`aa000000`). Those may encode different operands or destinations; their
meaning has not been decoded. This comparison does not prove index18's units,
a GPU PC, or that either group is safe to execute as a no-op. Retained raw
comparison: `work/gm5-gpu-dispatch-entry-analysis-1/summary.json`.

The real native upload order remains:

```text
mode/source/target/serialize -> first marker/wait
count/serialize             -> second marker/wait
next setup/work batch       -> unknown control refused
```

The [native upload translation](gm5-graphics-upload-sequence.md) independently
checks the CPU sequence and word-count calculation. Its two isolated emission
phases do not themselves complete either wait.

## Ordinary storage and complementary controls

After both upload waits, original code allocates an 88-byte work template at
physical `11e55200`. The old map ended at `21a23000`, before that allocator-owned
storage. Native free-list node `216aaa60` contains:

```text
original base = 119ea800
cursor        = 11e55200
remaining     = 000d5600
end           = 11f2a800
```

The model adds only the missing ordinary-RAM tail, `21a23000..21f2b000`, ending
at the page-rounded native bound. It does not change the allocator result or
write the template. Original code fills the new allocation itself. These are
ordinary storage bytes, not device registers or image completion.

Zero/A5 input controls produce identical native CPU traces, existing ordinary
RAM and 88-byte copied template. Other newly mapped bytes retain their explicit
input fill. The model's copied program prefix matches the actual source bytes;
uncopied program words retain their explicit zero/A5 input.

Two negative controls retain the original unknown-device limits:

* A 1,024-word program store refuses the original 2,034-word copy, before the second
  marker. The first event has already been consumed by original code.
* With the sequencer disabled, bit24 stays zero, both original lists remain
  queued and the worker exhausts its bounded budget in the original poll.

Maintained run: `work/gm5-inferred-engine-startup-4/summary.json`.
Earlier runs/explorations are retained separately. Initial exploration1 copied
an IRQ entry while retaining Thumb mode; corrected runs enter the actual ARM
vector mode. The earliest port regression omitted its return stop after a
fresh function entry; that fixture was corrected before passing runs. Neither
is firmware-failure evidence.

## Validation and next requirement

The unit/native tests cover complementary live source contents, partial
halfword and packet restoration, source-map bounds, missing profiles, fresh
backlog refusal, undersized program storage, malformed work/control commands,
event ordering and continued refusal after the supported prefix. The joined
startup test repeats both storage controls and both negative controls through
the original workers. A passing test establishes this declared model's
behavior, not hardware compatibility.

The complete repository suite passes **260 tests, zero skipped**, in725.179
seconds: `work/gm5-inferred-engine-repository-tests-1.log`. The28graphics
state/native groups pass separately in30.431seconds. After full-suite discovery,
the startup verifier was tightened to compare all pre-existing ordinary RAM
and untouched new-pool bytes; its final focused regression passes in22.127
seconds (`work/gm5-inferred-engine-startup-tests-2.log`). The engine/backend
execution behavior did not change during that verification tightening.

```sh
work/arm-emulator-venv/bin/python tools/gm5_graphics_engine_startup.py \
  --out work/gm5-inferred-engine-startup-new
work/arm-emulator-venv/bin/python -m unittest discover -s tests \
  -p 'test_gm5_arm_graphics_*.py' -v
work/arm-emulator-venv/bin/python -m unittest discover -s tests \
  -p test_gm5_graphics_engine_startup.py -v
```

The [reviewed CPU selector fragment](gm5-graphics-program-fetch.md) now matches
compiled C in16native executions. The [matrix helpers](gm5-arm-vg-matrices.md)
also establish that context+58/+84 are OpenVG fill/stroke transforms, with lazy
identity flags; these particular matrices do not identify EIR capture-color
processing.

The remaining task is to establish and implement the next work/dispatch
semantics and validate the inferred effects against stronger hardware or
matching driver evidence. Rendering requires more than acknowledging the new
control. Full surface creation, parent-screen drawing and LCD scanout remain
unresolved. These tools perform no camera, USB, SD-card or firmware-package
operations.

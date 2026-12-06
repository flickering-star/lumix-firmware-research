# Native ARM worker startup and idle preemption

GM5's unchanged ARM scheduler now starts the font, graphics and UI service
workers from its actual initial application-task frame. This removes the
foreground priority overrides used in the earlier isolated worker experiments.
Both original MN103 font requests also complete through these naturally started
workers: an explicit IRQ event wakes the waiting font worker, the native
scheduler runs it, and the original interrupt/scheduler code restores idle.
This remains a bounded startup continuation, not reset-to-camera boot or LCD
output. The physical EIR restart is still unresolved.

## Native startup

`tools/gm5_arm_native_workers.py startup` resumes
`work/gm5-arm-native-ui-worker-1/04-next-task` at `1ae5c4`, with native task 1
current. It preserves PC, SP, registers, banked/VFP state, all ARM memory and
native application objects. It adds the explicit peer RAM input from the
retained MN103 startup context and enables the existing exact-PC discarded-read
fixture. It does not call a priority API from a new caller, replace an activation
frame, write queue fields or deliver an interrupt during startup.

The original generic task entry calls wrapper `1a7414`, which obtains the
application entry from TCB+`c8`. Each observed TCB's identity at +`b0` is checked
against the native lookup table at `3682b8`, selected by ROM literal `1d7bac`
and lookup code `1d7954`. Task IDs are not inferred from TCB spacing or its
attributes word.

The native activation order is:

```
1, 56, 50, 48, 49, 57, 44, 54, 52, 53, 55, 45, 47, 58, 51
```

After 12,133 instructions, the scheduler selects idle task 51 and reaches its
Thumb entry `7c04`. Twelve original callbacks are registered:

| Service | Native callback |
| --- | --- |
| 2 | `7fb5` |
| 5 | `8805` |
| 9 | `8625` |
| 10, font | `763d` |
| 11 | `7509` |
| 12 | `13f91` |
| 13 | `137067` |
| 15, UI | `bb8d` |
| 19 | `2606b` |
| 20 | `a431` |
| 21 | `a43d` |
| 22 | `a44b` |

Every registration emits its own halfword notification at `9c013006`; the
complete 16 MiB peer RAM remains unchanged. Service callback addresses include
the Thumb-state bit.

The maintained proof has four controls:

1. Continue with the narrow discarded-read fixture returning zero.
2. Repeat from the same clean source with `a5a5a5a5`. Final CPU and every
   retained memory map are identical.
3. Disable that fixture: the original unknown word read at `10000000`, PC
   `26094`, still faults. No broad device-memory window is created.
4. Continue from clean idle without adding a new model: the original halfword
   read at `9c01501e`, PC `7c08`, still faults. Idle's configuration and WFI
   behavior have not been modeled.

Retained proof: `work/gm5-arm-native-workers-2/summary.json`.

## Real requests preempt idle

The `font` mode transfers the actual MN103 request/ring state and supplies one
architectural IRQ32 event at clean idle entry. Original vector `18`, GIC
acknowledge/EOI, receiver `23c20`, callback `763c` and queue-7 send execute.
Unlike the earlier foreground-worker proof, the interrupt now wakes a blocked
task. The native scheduler selects that task, restores its saved context,
processes the request and eventually restores the interrupted idle task.

Both actual exchanges pass:

* Opcode `21`, parameter 2 → native reply `0a00040021000000`.
* Opcode `23`, native allocated context pointer → native reply
  `0a0008002300000000000000`. Original context/font initialization reads the
  exact installed GUI ROM, mapped read-only and non-executable.

The final live general registers, CPSR and floating-point state equal the
interrupted idle state. Banked exception link/status values can legitimately
change during the native IRQ/context switches; they are retained in each
receipt. Queue 7 is empty and GIC pending/active bits are clear afterward. No
host-created reply, task frame, wake result or client-ready flag is supplied.

The integration regression joins these replies to the original MN103 waiting
task, including its actual suspended stack, DSP save and cache-command model.
The MN103 initializer returns and writes its own ready flag. See the earlier
[font-service record](gm5-native-font-service.md) for those seven-stage receipt
paths and their remaining MN103 idle/controller fixtures.

Retained joined run: `work/gm5-native-workers-font-1/summary.json`, with 17
native stages after the retained request and startup proofs. Its final ARM
state is the restored idle entry; its final MN103 state is the returned
font initializer with the native ready flag set. Both regression groups pass;
the full repository suite passes **213 tests, zero skipped** in 230.487 seconds
(`work/gm5-native-workers-repository-tests-1.log`).

## Reproduction and limits

From the checkout root with the retained private inputs:

```sh
work/arm-emulator-venv/bin/python tools/gm5_arm_native_workers.py startup \
  --out work/arm-native-workers-new
work/arm-emulator-venv/bin/python -m unittest discover -s tests \
  -p test_gm5_arm_native_workers.py -v
```

For a separately retained real MN103 request, the reply command is:

```sh
work/arm-emulator-venv/bin/python tools/gm5_arm_native_workers.py font \
  --arm-state work/arm-native-workers-new/00-zero-discarded-read \
  --mn-state work/gm5-mn103-native-font-request-1/01-native-font-request \
  --out work/arm-native-font-new
```

The earlier fixture still invokes original service initialization `6038` before
the application constructor; its physical boot call site is unresolved. ARM
reset, caches/MMU, timers and actual interrupt delivery timing remain unmodeled.
GIC enable bits 1/2 and CBAR `60000000` are explicit bounded controller/CPU
inputs; the IRQ event is also explicit. The discarded-read fixture supplies
only reviewed original reads whose values are discarded, not a peripheral
implementation. Serial peer handoff is not a concurrent two-CPU bus model.

This code has no camera transport. No new firmware image was prepared and no
camera, card, settings or flash was written. Startup/service progress does not
establish a stock Photo Style screen, EIR processing or reliable recovery.

The next [graphics startup proof](gm5-native-graphics-startup.md) now uses the
naturally registered service11/queue8/worker53 for the actual MN103 startup
request. Its native allocator reaches the graphics register boundary. This
advances the startup dependency; it does not complete that request or LCD output.

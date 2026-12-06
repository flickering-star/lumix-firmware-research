# GM5 recovery-selector dependencies — private research

The recovery request can now be selected in a minimal native CPU fixture with
all original ADC/RTOS code, lookup tables, settings and initialization snapshots
unmapped. This is a RAM prototype, not an installed recovery loader. Reset,
ADC clock/power, exclusive access, storage preservation and SD restoration
remain separate requirements.

## Original-helper dependencies

`tools/gm5_recovery_dependencies.py` traces every instruction in four original-
helper request cases, then removes all other main/program2 sectors. Additional
ROM reads are discovered through actual unmapped-access faults. Four sparse
runs reproduce the exact CPU/device result, instruction trace, ADC events and
full retained primary RAM/declared RTOS storage. Five negative controls remove
each required sector in turn and fault at its actual read/fetch dependency.

Report: `work/gm5-recovery-dependencies-native-1/summary.json`.

| Runtime sector | NOR offset | Observed requirement |
| --- | --- | --- |
| `40000000` | `0000000` | Patched main-task entry |
| `40240000` | `0240000` | Original ADC reader |
| `404c0000` | `04c0000` | ADC channel-limit table read at `404c4ff4` |
| `7be00000` | `1600000` | Native RTOS/semaphore instructions |
| `7be40000` | `1640000` | RTOS table read at `7be41c20` |

Every sector is 128 KiB. The two table sectors have no executed instruction
addresses in these cases; a list of executed code alone would miss them.
Each component's runtime-to-NOR mapping is checked byte for byte against the
pinned current image. The ordinary whole-component native installation log
contains an erase for every one of these sectors.

This is a bounded dependency closure for request/absence/stock-key/timeout
paths under the retained initialized context. It excludes reset, earlier RAM
initializers, filesystem, SD and writer dependencies. It does not identify a
complete protected storage layout.

## Standalone polling checker

`research/gm5_recovery_poll_probe.S` removes the original ADC/semaphore/table
calls from the checker. It contains 106 bytes / 40 instructions, with no calls
to another routine. It accepts an idle control word of 0 or 9, sets the same
AD0 channel 0..9 scan, performs a bounded poll and inspects IN1/IN8/IN9 only
after completion. Return values remain 1 for request, 0 for absent, and
`ffffffff` for unavailable ADC or timeout. Initial busy/unsupported state is
refused; an existing conversion is not cancelled or restarted.

The same candidate raw ranges apply: IN1 221..353 and IN8/IN9 0..66, inclusive.
The stock factory combination is excluded. Individual physical keys, debounce,
boot-time analog settling and a reliable held-key procedure are not verified.

`tools/gm5_recovery_poll_probe.py` passes 23 cases in
`work/gm5-recovery-poll-native-2/summary.json`:

- Fifteen differential cases match the original reader's return and full ADC
  state/counters except read count: the original copies ten channels, while
  the direct checker reads three. These include range edges, stock keys,
  absence, stuck state and the exact polling boundary.
- Repeated calls complete two scans without a host reset, exercising idle
  control 9 as well as the initial control 0.
- A conversion started by an explicit native setup sequence remains pending
  and unchanged when the checker refuses it.
- An unsupported control word in a declared static register fixture remains
  byte-identical. This is a refusal control, not a physical register model.
- An absent ADC produces an actual unresolved `9c005202` read; no ready reply
  or successful function return is invented.
- Four main-task controls select request, absence, stock-key rejection and
  timeout with all main code outside the first sector, all program2, settings,
  CPU-index and RTOS storage unmapped. No retained RAM snapshot is loaded.
  Original task prologue, saved frame, parent link, registers/SP and code bytes
  are checked. Ordinary results stop before the next original startup call.

The polling-edge case with 1002 busy responses completes only on the cleanup
read and still returns failure, matching the original reader. A scan completing
before that boundary is accepted. This is an instruction/read-count bound,
not a measured time interval.

The [reviewed original ADC C](gm5-decompilation.md#reviewed-complete-adc-reader-body)
also matches 22 actual native controls under sanitizers. Its AD1 busy branch
can copy a sample while returning failure; count 0 is not an empty read. A
sample buffer alone therefore does not establish a successful conversion.

The proof's 149-byte RAM bundle contains the checker, task redirector, stop
marker and busy-state fixture. SHA-256:
`5b2bee13431d3c9369c9c8da86256fcb87909ab80836df5ca44d0be94c8325c1`.
The bundle is not a flashable package or a reserved live-camera allocation.
Attempt 1 passed 21 cases; attempt 2 adds repeated-idle/unsupported-state
controls and stronger reference-input checks. Both artifacts are retained.

## Remaining recovery work

The direct checker assumes the ADC already has working clocks/power and that
no other task or interrupt starts a conversion between its idle check and
start. Refusing a busy controller does not establish exclusive access. These
requirements must be solved in the reset-to-loader path before a camera patch.
The retained task-entry address is not proof of reaching it after damaged
earlier startup, and the first main sector itself must remain intact.

The intended boot policy is to run the preserved selector on every startup,
then enter recovery only for its distinct request. Other keys continue to the
original startup, including the application's existing service-mode checks.
The direct checker changes ADC configuration/results on a completed scan;
saved CPU registers are not evidence of restored controller state. Neither a
different combination nor the four bounded task-entry controls establishes a
physical service-mode handoff.

The selected path still stops before file I/O. A complete loader needs bounded
SD input, model/layout/integrity checks before erasing, checked programming and
readback, calibration preservation, and a reset-to-loader dependency chain
excluded from future update erases. Initial loader installation still needs
its own failure assessment. See [recovery assessment](gm5-recovery.md).

```sh
python3 tools/gm5_recovery_dependencies.py --out work/gm5-recovery-dependencies-native-new
python3 tools/gm5_recovery_poll_probe.py --out work/gm5-recovery-poll-native-new
```

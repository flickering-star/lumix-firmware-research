# GM5 early recovery request prototype — private research

A bounded prototype now redirects the original pre-settings call site to a
RAM-only key check. Native tests demonstrate selecting the request path with
settings completely unmapped, and replaying the original settings load when
the request is absent or ADC conversion fails. No complete recovery loader,
protected flash layout, startup package or physical installation is implemented.

## Driver-derived AD0 model

The original ADC reader at `40252eba` acquires semaphore 3, configures a scan,
sets bit `80` in control `9c005202`, waits for it to clear, copies results, and
releases the semaphore. On timeout it clears that bit and reports failure.
Earlier positive tests supplied static continuous-mode bit `20`, which skipped
this conversion path.

`tools/mn103_simulator/adc_model.c` now provides an explicit abstract model for
the driver's AD0 subset:

| Address | Modeled contract inferred from original instructions |
| --- | --- |
| `9c005200` | Last channel index, bounded to 0..11. |
| `9c005202` | Prepared/start control; first channel in bits 8..12, busy bit `80`. Only the observed scan-control family is accepted. |
| `9c005204..9c00521a` | Twelve halfword results; initially `ffff`. Writes are refused. |

The twelve input samples and number of busy status reads are explicit fixture
inputs. Results change only when the configured scan completes, and only for
the selected channel range. A stuck scan never completes; the original
reader's cancellation leaves results unchanged. Unsupported widths, modes,
ranges and busy writes stop the model. The adjacent register remains unmapped.
Frontend validation rejects overlapping storage/recorders and device-reading
dumps, which could otherwise alter polling state after the recorded run.

This is a software-contract model, not a verified Venus register specification.
It does not simulate ADC clocks, analog conversion, interrupts, continuous mode,
power-on configuration or physical timing. It does not manufacture a native
function return or kernel result; original ADC and RTOS instructions execute.

The separate backend is
`work/toolchain/gdb-mn10300-build/gm5-mn103-sim-adc_scan_v1`, SHA-256
`a0b48677c8521da5d6669e91a4009a90ddcd632acf60f32bf4bae8a8311b662c`.
Its build receipt is `gm5-emulator-build-adc_scan_v1.json` in the same directory.
The default `unsigned_immediates_v2` executable retains its previous hash
`15f42db400aba2b9bbb1144609bb85e6a92e18720008add1858537b089abe2b8`.
Both use the reviewed unsigned-immediate arithmetic correction; the existing
default executable was not overwritten.

Five model/bus tests pass without skips. Fifteen native NOR controls also pass
using this new backend at `work/gm5-adc-backend-nor-controls-1/summary.json`.
The broader suite passes all 175 tests in the ARM environment
(`work/gm5-eir-regression-tests-13.log`, 136.166 seconds). The preceding system-
Python run retained 16 ARM dependency skips; it is not the all-tests result.

## Settings-independent request function

`research/gm5_recovery_key_probe.S` assembles a 60-byte, 25-instruction request
checker at emulated RAM `70090000`. It calls original ADC reader `40252eba` for
channels 0..9 and validates its success before inspecting any sample. Return
values are 1 for a request, 0 for absence and `ffffffff` for ADC failure.
The candidate raw condition is IN1 221..353 inclusive, IN8/IN9 0..66. This is
distinct from the stock factory input, whose IN9 condition is 221..353.
No physical button recipe is claimed.
This RAM location is a harness workspace; ownership and cache handling for a
live camera allocation are not established.

`tools/gm5_recovery_key_probe.py` passes twelve native cases at
`work/gm5-recovery-key-probe-native-1/summary.json`: centers/edges, each range
rejection, stock combination excluded, no keys, long completed conversion,
timeout and a stuck scan with a stale local buffer that matches the request.
All settings/adjustment RAM `7bfb0000..7bff0000` is unmapped in every case.
Caller registers/SP, stack guards and code bytes are checked; no executable-ROM
write, settings-loader call, factory-reader call or programmer call occurs.

The retained initialized task7 context and native semaphore objects are explicit
prerequisites. This does not demonstrate executing the check before the RTOS or
ADC hardware has been initialized.

## Original pre-settings call site

`research/gm5_recovery_entry_probe.S` adds a RAM redirector. The test's private
main/NOR images replace exactly the original five-byte call at `4001d458`
(`cdce010008`, call `4001d626`, frame 8) with a jump to RAM `7009003c`.
No installed camera bytes are changed.

The redirector calls the request checker. A request stops at an emulator-only
marker `70090053`, before settings or recovery I/O. Other results call original
settings wrapper `4001d626` with its original frame 8. The assembled normal
return continues to `4001d45d`. The initial proof below stops before that return;
the later SystemIC integration now executes it under declared device inputs.

Five native controls in `work/gm5-recovery-entry-native-1/summary.json` cover:

- Unmodified call site through original settings initialization/A-B load.
- Redirected request with settings completely unmapped.
- No request through that same original settings load.
- Stock factory combination excluded, then original settings load.
- ADC timeout, then original settings load.

The ordinary controls stop at `4001d634`, after the original settings loader
returns. Every settings byte matches the unmodified baseline, preserved caller
registers/SP and upper stack guard match, and complete virtual NOR remains
unchanged. This establishes bounded request selection and settings-load replay,
not the remaining original wrapper, normal startup or complete recovery.

A separate original-wrapper probe at `work/gm5-settings-wrapper-probe-1` reaches
an unresolved SystemIC interprocessor-lock access at `93e00004`, native PC
`7be0058b`. No ready value or SystemIC reply was supplied to make it return.

The later [SystemIC model and native controls](gm5-systemic-emulation.md) now
cover that shared lock and original serial exchange. Five joined controls at
`work/gm5-recovery-entry-complete-settings-native-2/summary.json` execute the
complete original settings wrapper and actual `4001d45d` continuation. Ordinary
settings match the unmodified baseline; a request still stops before settings
with no SystemIC access. Full reset-to-site and recovery programming remain open.

## Earlier task-entry redirection

`research/gm5_recovery_task_probe.S` moves the request selection to original
main-task entry `4001d3c3`, ahead of the SystemIC, controller and Venus-context
setup that precedes the earlier pre-settings site. The private main image
replaces exactly five bytes, `cff0f8fef4`, with a jump to RAM `7009003c`.
The combined request/redirector is 82 bytes, containing 31 instructions and an
emulator-only stop byte. Its SHA-256 is
`6ed46012c38d35f6f7aa73bf9d57a7ab8dc8e8b68ff2af4b6ce62f425a236a21`.

The redirector first replays the exact original `MOVM [d2,d3,a2,a3]` and
`ADD -12,SP` prologue, then calls the request checker. This order matters:
a native nested `CALL` stores its return link at the caller's SP. Replaying
the prologue first keeps that scratch link separate from the incoming parent's
return link. A request reaches marker `70090051` with SP 28 bytes below the
incoming SP; other results jump to original `4001d3c8` with the same saved frame.

`tools/gm5_recovery_task_probe.py` passes eight native cases at
`work/gm5-recovery-task-entry-native-1/summary.json`:

- The original prologue provides the saved-frame baseline.
- Request, no request, stock factory combination and ADC timeout select the
  expected branch with settings RAM entirely unmapped and no SystemIC or
  Venus-context model supplied.
- A private damage control changes only the first byte of later routine
  `4027582d` to `ff`. A request bypasses it; without the request, original
  execution reaches that byte and breaks. This is a bounded damaged-code
  control, not recovery after a physical sector erase.
- The ordinary branch continues through the original modeled startup prefix.
  Its eight SystemIC exchanges and thirteen controller stores match the
  unmodified baseline, and it stops at the same unknown `9c000000` read at
  `400b0d40`. The complete virtual NOR remains unchanged.

The controls compare saved registers, the original stack frame excluding its
scratch-link word, incoming parent link and stack guard. They check unchanged
RAM code, protected ROM writes and ADC completion/cancellation. No settings,
factory loader or writer is called by the selected request.

These runs start at the task entry under the retained initialized task7/RTOS
context, not at reset. ADC clock/power initialization and physical button
voltages remain unverified. The RAM address is still a harness workspace,
not a reserved allocation on the camera. The selected branch stops before
recovery I/O; it is not an installed loader or a demonstrated restore.

## Reset-to-task entry is still hardware-dependent

`tools/gm5_boot_prefix.py` retains six controls from the original mapped main
entry `40000000`: missing CPU-index input, CPU0's first unresolved store, a
write-only capture followed by an unresolved read, secondary dispatch, and two
synthetic idle-table indices. Report: `work/gm5-boot-prefix-native-1/summary.json`.

For explicit CPU index 0, original code sets SP and reaches board write
`9c015034` at `40001002`. Capturing just that zero halfword leaves the following
read of `9c015032` at `40001008` unresolved. No board-ready register value is
supplied. The entry and these initialization instructions occupy the first
128 KiB main sector, which ordinary whole-main updates erase.

The start PC and CPU-index inputs are fixtures. These controls do not measure
the physical reset vector, prove extra physical cores, execute reset-to-hook,
identify a mask-ROM fallback or demonstrate booting after erased startup flash.

## Next integration requirements

The later [dependency and standalone-polling proof](gm5-recovery-selector-isolation.md)
identifies five sectors needed by the original-helper checker, then removes
its ADC/RTOS/table dependencies with a separate 106-byte RAM implementation.
Twenty-three native cases include minimal task-entry runs without retained
initialization snapshots. Clock/power and exclusive ADC access remain unproved.

Complete the reset-to-task initialization and input mapping, then add a bounded
validated input stage and a writer that preserves the complete recovery
dependency chain. Model invalid/wrong-model/truncated inputs, programming errors
and power loss before considering a physical package. The current RAM marker
does not restore firmware. See the [recovery assessment](gm5-recovery.md) for
the failure coverage and independent fallback requirement.

```sh
python3 tools/mn103_simulator/build.py --variant adc_scan_v1 --unsigned-immediates
python3 -m unittest discover -s tests -p test_gm5_adc.py -v
python3 tools/gm5_recovery_key_probe.py --out work/gm5-recovery-key-probe-native-new
python3 tools/gm5_recovery_entry_probe.py --out work/gm5-recovery-entry-native-new
python3 tools/gm5_recovery_task_probe.py --out work/gm5-recovery-task-entry-native-new
python3 tools/gm5_boot_prefix.py --out work/gm5-boot-prefix-native-new
```

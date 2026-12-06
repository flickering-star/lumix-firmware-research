# GM5 original core interrupt path

The emulator can now enter the original MN103 interrupt path from a genuine
saved idle context, run its DSP save, application dispatcher and kernel exit,
then return through native `RTI` or resume the native-selected waiting task.
This advances the [dual-kernel startup](gm5-dual-kernel-emulation.md). Physical
notification routing, full reset boot, filesystem request delivery and LCD
output remain unfinished.

## Explicit event and controller contracts

`core_irq` represents one explicit external event for a chosen CPU, level and
vector. For the actual CPU0 startup control these are CPU0, level6 and original
vector `400000d4`. The original ROM vector jumps to common prefix `7be02d54`.
The event waits while IE is clear, the priority is masked, or the other CPU is
selected. On acceptance it saves PC at SP−4 and the low PSW halfword at SP−8,
preserving the two padding bytes, clears IE, updates the interrupt level and
enters the vector. All following instructions are original. No task state,
saved task frame or kernel function result is supplied.

The core entry follows the locally pinned GNU `dv-mn103cpu.c` implementation;
return is the existing native `RTI` instruction implementation. The GNU CPU
semantics objects and libraries are unchanged. A separately named backend
rebuilds the execution runner and adds the core event module. The event's
complete pending/accepted/interrupted-context state persists across slices;
an already accepted event cannot reset to pending on continuation.

Example explicit input:

```json
"core_irq": {"cpu": 0, "level": 6, "vector": "0x400000d4"}
```

`irq_group` separately models one explicit ICR/IAGR group. Its request/detect
and level/enable behavior follows GNU `dv-mn103int.c`. The startup experiment
retains the actual native ICR word `00006700`, supplies one request at group20
source0 or source1, and returns `20*4` from IAGR `8a70`. Only ICR `8950..8953`
and IAGR `8a70..8a71` are bound. Unknown neighboring registers remain unknown.
The four-byte ICR storage mapping is replaced exactly by the group model;
all configuration and upper bytes are preserved. Reads/writes and IAGR counts
are retained with the complete request/configuration state.

```json
"irq_group": {
  "group": 20, "config": "0x6700", "requests": 1,
  "reads": 0, "writes": 0, "iagr_reads": 0
}
```

These two explicit inputs are software-path controls. The observed byte1 store
to `9c013004` is still only a candidate source for this event; no automatic
doorbell-to-controller wiring, multiple-group arbitration or physical timing
has been installed. In particular, earlier write2 routines at `7bc15445` and
`7bc7a629` also run during service initialization/outgoing notification. Their
role is **not established as an acknowledgment**. The actual application
handler clears this explicit request through its ICR write.

## Native startup results

| Control | Original execution | Result |
| --- | --- | --- |
| Actual idle prefix, two prior input branches | 49 instructions each | Native core/DSP save, interrupt-stack selection, nesting and installed dispatcher; stop before unknown IAGR |
| Group20 with pending remote task, sources0/1 | 248 instructions each | Native ICR clear, remote queue drain, original task8003 selected and outgoing SP saved |
| Group20 with empty remote queue | 216 instructions after prefix | Full original exit/DSP restore/`RTI`; all32 interrupted registers match exactly |
| Restore task8003 | Two instructions per branch | Actual earlier native saved frame restored, no new frame construction |
| Execute task8003 | 393 instructions per branch | Original worker runs and kernel selects main task7 |
| Restore main task7 | Two instructions per branch | Actual earlier native main-task save resumes |

The runtime dispatcher matters: the saved IPL6 entry at `70a01e64` contains
`7bc1aac9`, installed by original startup, rather than default `7be02d01`.
The application divides IAGR by4, indexes ROM table `7be359d4`, and selects
group20 handler `7bc1acf7`. That handler reads ICR, ANDs `ff0f`, and writes it
back. The functional model exposes request/detect `11` or `22`; the native
write clears the request. IRQ exit performs a further native clear/readback
for the peer's source, then drains the real remote-work array.

Two initial experiments assumed the default dispatcher stop point. They reached
an unmapped IAGR read in the installed dispatcher and are retained as failed
controls. Fresh replays stop before the correct read; no faulted context was
resumed. A first core unit test also expected the pre-`CLR` PSW after a fixture
changed the CPU selector. The native `CLR` correctly changed flags; the expected
interrupted PSW was corrected. Neither observation required a CPU semantics fix.

The independent `gm5_irq_path_audit.py` checks ten executions/867 instructions:
complete CPU/RAM/device inputs, actual installed handler, core frame/padding,
full peer context/stack, exact ICR/IAGR events, full empty return and both native
saved task types. It pins468 files and reruns no CPU. Seven core event tests,
four group-model/native-handler tests and eleven native continuation/restore
tests pass. Host ASan/UBSan controls cover56 accepted/392 held combinations,
invalid stacks/states and65,536 ICR request/detect writes. These results verify
the declared contracts and software path, not the GM5's physical routing.

## Subsequent coherent startup

After the IRQ experiment, both actual contexts continue with the complete
core/group state preserved. CPU0 main task waits while CPU1 holds a native
kernel lock. CPU1 runs the original filesystem callback workers, including
tasks1019..1022 at `7bdc0e6f`, then the remaining original worker activations.
It eventually selects idle task1002, entry `7be7261e`, and releases that lock.

The first task1002 continuation reaches an unmodeled halfword read of CPU
control register `8040`. Fresh Apps81/82 stop immediately before the read.
They keep CPU0's exact paused state and both whole stacks. Resuming CPU0 on
this newer shared state advances main startup to output byte `35` at
`9c005014`, PC `4001da09`. Earlier exploratory Apps83/84 retain that unmapped
write fault; clean Apps85/86 stop before the store. No register value, output
success, task wake or queue acknowledgment is supplied to pass these boundaries.

The original leaf `4001da07..4001da68` contains twelve byte stores to
`9c005010/11/12/14/15/16` and `9c005441/45`. Its first action is the pending
write. This gives a bounded next output-storage inventory; it does not justify
mapping the surrounding hardware aperture or inventing timer behavior.

## Private artifacts and reproduction

The existing complete-state backend is preserved. Separate builds:

```sh
python tools/mn103_simulator/relink_core_irq.py --out work/toolchain/gm5-core-irq-new
python tools/mn103_simulator/relink_irq_group.py --out work/toolchain/gm5-irq-group-new
```

These scripts use pinned earlier build objects. The first additionally requires
the preserved earlier runner source identified in the script. Current private
artifacts are `gm5-core-irq-v1` (SHA256
`47fa9fa47a848626fa76a4570ef2e1945f09671af6e4b195dae4bce26690a7be`) and
`gm5-irq-group-v1` (SHA256
`563ad43d28dbe8e5aef0ef72591e860b0a6d962db2e787828ed5b5f93cc00ecc`).
Each build's `SOURCE-ARCHIVE.json` pins exact source snapshots matching its
original manifest, including earlier frontend revisions. Existing manifests
and executables are not rewritten when the working source advances.

On the private SSD, `gm5-dual-irq-prefix-{3,4,5}`, `gm5-dual-irq-dispatch-{1,2,3}`,
`gm5-irq-path-audit-1`, Apps70..86 and
`gm5-dual-scheduled-workers-cpu1-irq-{clear,set}-{1,2}` retain the native history.
Later worker stages have adapter checks, not the ten-execution independent
audit's complete-input coverage. The LUT menu test package, camera firmware,
boot code and shared filesystem implementation are unchanged.

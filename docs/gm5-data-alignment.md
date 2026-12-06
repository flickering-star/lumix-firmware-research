# GM5 data alignment and code-residency limits

The MN103/AM33 GM5 path needs the same class of alignment review raised in
[cmdada's E-M10 I report](https://www.mu-43.com/threads/modified-firmware-looking-for-users.99804/post-1886273).
He reports a physical boot failure from unaligned 32-bit relocation accesses
that his emulator allowed, fixed by relocating byte by byte. He also reports
that firmware FF padding was not resident until its section-copy descriptor
was extended. Those are attributed E-M10 I observations; its addresses, copy
tables and recovery behavior are not assumed portable to GM5.

The primary forum HTML and retrieval/hash record are retained privately in
`work/mu43-cmdada-1886273-response.html` and
`work/gm5-cmdada-alignment-source-1.json`. Direct HTTPS retrieval succeeded
when the web text fetch did not.

## Concrete GM5 constraints and remaining questions

| Layer | Constraint or evidence | Limit |
| --- | --- | --- |
| CPU data | New audit requires halfword addresses divisible by 2 and word addresses divisible by 4 | Not a physical alignment/exception-handler measurement on this GM5 |
| Doubleword data | Audit checks at least 4-byte alignment | An additional doubleword-specific physical rule is unverified |
| Instruction stream | AM33 variable-length instructions and immediate fields are fetched separately from data | Do not impose word alignment on all code or relocate operand words with unaligned data loads |
| Calls and stack | Native CALL/RET frames save word data; stack and word locals need alignment | Correct frame size/mask, parent link and task stack ownership remain separate requirements |
| NOR | Traced x16 bus, 128 KiB erase sectors, complete 1024-byte program buffers | Exact chip identification, hardware locks, analog timing and physical power-loss patterns remain open |
| Resident code | Executable bytes must be present at their actual runtime addresses before a hook uses them | FF padding alone does not establish residency or ownership |
| DMA/GPU/cache | Alignment and ownership must be established for each engine and memory view | CPU alignment checks do not validate DMA buffers, physical cache coherence or display formats |

The earlier GNU harness allowed misaligned data accesses to directly mapped
RAM. Its fault observer could report an alignment error from a failed lookup,
but that did not cover successful mapped accesses. This was a real verification
gap. Earlier passing controls remain bounded evidence and do not retroactively
become physical alignment guarantees.

The EIR generator uses a checked 12 KiB erased slot at `406f5000` in the mapped
main image and replaces whole decoded instructions. Its existing placement and
initializer proofs are separate from the Olympus section-copy mechanism. The
recovery addresses `7009...700c...` are emulated RAM workspaces; no physical
startup copy, reserved allocation or cache handoff has been demonstrated.

## Separate checked backend

Build `data_alignment_v1` with:

```sh
python3 tools/mn103_simulator/build.py --variant data_alignment_v1 --unsigned-immediates --strict-alignment
python3 tools/gm5_data_alignment.py --out work/gm5-data-alignment-controls-new
```

The backend adds checks at six data macros: load/store halfword, word and
doubleword. Copies of the target interpreter, generated semantics and the two
helper objects that use those macros are compiled with the checked header.
GNU's original header/library and earlier backend executables stay intact.
Byte data accesses remain valid at any address. SETLB's four-byte instruction-
buffer fetch at PC+1 is explicitly routed through the instruction map, so it
does not become a false data-alignment fault.

A violation records the original PC, address, width and direction and halts
as `alignment_violation` **before that memory transfer**. It does not dispatch
an invented hardware exception or continue with a successful read/store. For
an instruction with multiple memory transfers, earlier valid transfers may
already have occurred. Observation dumps are not target instructions and do
not invoke the data checks.

Receipt:
`work/toolchain/gdb-mn10300-build/gm5-emulator-build-data_alignment_v1.json`.
Executable SHA-256:
`f7e59049df5c02e443439e0e15518ede5b99badd8d20202f88187204bb14823f`.
The exact original build-driver snapshot and later report-only clarification
are recorded at `work/gm5-data-alignment-build-metadata-1.json`; compiler
commands and checked code are unchanged by that clarification.

`work/gm5-data-alignment-controls-2/summary.json` passes 49 controls: fast and
single-step mapped byte/halfword/word reads/stores at all four address offsets,
odd instruction entry and an actual SETLB loop. Twenty violations explicitly
compare with the permissive backend's successful result. Misaligned stores
leave the complete guarded data buffer unchanged. Additional repository
controls check native CALL stack alignment and its first invalid store.

The checked backend also passes the existing EIR paths without changing their
candidate bytes or expected tables:

| Retained report under `work/` | Checked scope |
| --- | --- |
| `gm5-eir-lut-alignment-1` | 48 hook controls plus 10 parent baselines; linear/square diagnostic transfers |
| `gm5-eir-editor-alignment-1` | 127 calibration editor, touch, text and transaction controls |
| `gm5-eir-ui-pipeline-alignment-1` | 6 menu/editor/publication-to-both-table-slot stages |
| `gm5-eir-quick-menu-alignment-1` | 11 construction, selection and caption controls |
| `gm5-eir-queue-alignment-1` | 3 deferred ordering/cache controls |
| `gm5-eir-font-alignment-1` | 14 native caption rasters and the original font initializer |

Those runs have no alignment violation in their executed paths. They do not
verify physical transfer curves, complete LCD composition, hardware DMA or all
future editor inputs. The linear and square build hashes remain the previously
pinned candidate hashes.

Recovery checks include 39 record, 162 stream, 14 relocated-hash and 57 guarded
writer controls, plus 47 short and six full-size joined install controls. The
selector's original driver deliberately pins its comparison backend and
refused a direct override before target execution. A separate frozen replay
at `work/gm5-recovery-selector-alignment-2/summary.json` reruns all 26 original
scenarios and compares complete CPU/device results and every memory dump,
ignoring only the new audit field. The old driver's backend pin is unchanged.
The replay tool verifies each frozen scenario's hash before executing it.

The final full repository run passes **185 tests, zero skips**, at
`work/gm5-eir-regression-tests-17.log`. An earlier run had one compiler
invocation fail with its captured diagnostics hidden by the old test. The
identical command then compiled successfully, both NOR tests passed separately,
and the complete final run passed. The cause of that first compile failure is
unproven. The test now includes compiler diagnostics in a failure, disables
sanitizer recovery and requires empty sanitizer stderr. The original failed
log and rechecks are retained at `work/gm5-alignment-verification-rechecks-1.json`.

This audit covers the main MN103/AM33 backend. ARM/Thumb alignment, privilege,
DMA and cache behavior need their own checks; these results do not certify
the separate ARM backend's full hardware semantics.

## Continuing scope

Passing this audit checks only the executed native paths and supplied addresses.
It does not certify every runtime pointer, task, DMA operation, CPU instruction
or controller state. PSW pipeline effects, some arithmetic flags, real cache
maintenance and full reset-to-menu/LCD behavior remain unresolved.
The [emulator scope](gm5-emulator.md), [EIR hook](gm5-eir-lut-hook.md) and
[protected-loader assessment](gm5-protected-bootloader.md) retain those limits.

# Explicit NOR corruption and interruption fixtures

The emulator now supports declared silent byte corruption and partial-operation
prefixes, in addition to the original reported failures and cuts between
completed operations. These fixtures test a writer's handling of wrong data
and interrupted images. They do not model the physical chip's analog timing,
wear, ECC, hardware locks or exact power-loss patterns.

## Configuration

A scenario's `nor.faults` dictionary accepts these optional unsigned fields:

| Field | Meaning |
| --- | --- |
| `silent_erase` / `silent_program` | One-based attempt to corrupt after committing normally; zero disables |
| `corrupt_offset` | Byte within that operation; must fit every selected operation type |
| `corrupt_mask` | Nonzero byte mask XORed at that offset, 1..255 |
| `cut_erase` / `cut_program` | One-based attempt interrupted after a declared prefix; mutually exclusive |
| `cut_bytes` | Prefix length, 0 through operation length minus 1 |

For a selected silent corruption the normal operation commits, the requested
byte is XORed, and the model returns normal backing data. There is no separate
error-status flag. The native driver can detect a changed poll bit; otherwise
full readback is needed. The event log records the exact changed byte.

A partial cut applies only the declared prefix: erased bytes become `ff`, or
programmed bytes receive old AND requested data. The remainder is untouched.
It records `erase_interrupted` or `program_interrupted`, then halts as
`nor_power_cut` without counting that operation as committed. A zero-byte cut
is distinguished by `interrupted_operations=1`, even though `partial_bytes=0`.
Odd prefixes are deliberate synthetic bounds controls, not claims about x16
programming granularity during an actual interruption.

The prefix limit is checked against the actual operation length before any
partial data change. A short buffer whose configured offset/prefix does not
fit stops explicitly without applying it. Reported injected failure takes
priority over either post-commit corruption or partial completion. Ordinary
`cut_after` cannot be combined with partial-cut configuration.

The Python frontend and native C model both reject invalid extents, masks,
conflicting cuts and inactive fields carrying parameters. No extra protocol
command is emitted for the default all-zero fixture, preserving older backend
use. `NOR_FAULTS` is only available in the newly built backend.

```json
{
  "faults": {
    "silent_program": 128,
    "corrupt_offset": 1023,
    "corrupt_mask": 1
  }
}
```

This example is the `faults` part of a `nor` object. It flips the last byte of
the 128th program buffer while preserving its low-byte DQ7 bit. A separate
example, `{"cut_erase": 2, "cut_bytes": 131071}`, leaves the final byte of the
second erase attempt unchanged and halts before a committed erase is reported.

## Evidence and backend preservation

`nor_faults_v1` is a separately named build; its executable SHA-256 is
`77dc27ae6612d177bc64e6f61a22d767e60c1bca34aad4985e8e1520a52b7e41`.
The receipt is `work/toolchain/gdb-mn10300-build/gm5-emulator-build-nor_faults_v1.json`.
The earlier `unsigned_immediates_v2` and `systemic_spi_v1` executables retain
their pinned hashes; they were not overwritten. CPU instruction semantics
retain the previously reviewed unsigned-immediate corrections.

`work/gm5-recovery-writer-native-3/summary.json` passes **57 native controls**,
including 14 added faults. The original RAM command loops execute unchanged.
The guarded writer returns -34 for silent erase mismatch, -36 for silent
program mismatch, and stops on all tested partial cuts. Every NOR-backed test checks the
entire 32 MiB result against an independent byte oracle and keeps all five
known protected dependency sectors unchanged. Rejected range cases have no
NOR/staging device mapped. See [the writer's narrower policy and limits](gm5-recovery-writer.md).

`work/gm5-nor-faults-legacy-controls-1/summary.json` additionally passes all 15
earlier native NOR/writer controls with this new backend, including the
original default command behavior and negative boundaries.

`tests/gm5_nor_faults_test.c` covers complete-image bounds and neighbors,
first/last-byte corruption, zero/odd/maximal partial prefixes, short operations,
failure priority and invalid configuration without state changes. The retained
proof at `work/gm5-nor-faults-sanitized-1/summary.json` compiles frozen source
snapshots with ASan/UBSan and `-fno-sanitize-recover=all`; compile/run stderr is
empty. The three frontend/device tests pass. The full repository suite passes
**183 tests, zero skips**, recorded in `work/gm5-eir-regression-tests-15.log`.

These controls do not establish a physical bootloader, complete preserved
dependency layout or successful recovery from an interrupted installation.
Actual target startup, cache/interrupt/bus ownership and an independent way to
restore erased startup code remain open.

```sh
python3 tools/mn103_simulator/build.py --variant nor_faults_v1 --unsigned-immediates
python3 tools/gm5_recovery_writer_probe.py --extended-faults --out work/gm5-recovery-writer-faults-new
work/arm-emulator-venv/bin/python -m unittest discover -s tests -v
```

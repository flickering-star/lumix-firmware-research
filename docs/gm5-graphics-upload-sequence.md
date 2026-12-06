# Original ARM program-upload emission and metadata

Original Thumb helper `42a30` emits two command phases separated by native
waits. The first wait occurs **before** writing the count. A checked C
translation matches both CPU emission phases. This establishes the software
sequence; it executes no graphics transfer and generates no completion event.

## Ordered emissions

`42e26` emits class45 packets with a low12-bit index. Its caller's logical
addresses have prefix400000; they are command-stream addresses, not CPU MMIO.

| Phase | Packet header | Payload |
| --- | --- | --- |
| First | `4503c001` | 1 |
| First | `45020001` | Source argument |
| First | `45024001` | Target argument |
| First | `4501c001` | 0 |
| Boundary | Call `4299a` | Submit and wait |
| Second | `45028001` | Count minus1, wrapping as uint32 |
| Second | `4501c001` | 0 |
| Boundary | Tail branch `4299a` | Submit and wait |

`4299a` appends class46/index41 value0 and class48/index22 value1,
clears/enables bit24, submits the actual list, waits, clears/disables the event
and rotates the native buffer. The [event proof](gm5-graphics-event-control.md)
covers its CPU mask helpers; no fresh engine event is currently generated.

The pending native request14 is at the first wait. Its 203-word list includes
source119ea800, target0 and the marker. It has not emitted the count-register
write. Completing every submitted list without interpreting its effects would
hide this distinction. Index1c and the precise transfer trigger remain unknown.

## Program records and count units

The coherent ARM state at
`work/gm5-native-drawing-service-4/04-arm-native-service` contains program
context `2fea4c`, original ROM metadata at `2924f8`, and copied program data
at physical `119ea800`. The copied payload matches original ROM `2926f8`.

The metadata partitions **3,527 records of 12 bytes**: **10,581 words / 42,324 bytes**.
This is storage layout; the program ISA is not decoded.

Row 0 declares 678 records for the base program. Original instructions
`42c9a..42ca8` read this count, multiply by3 and store it in the context.
The actual `42a30` count argument `7f2` therefore means **2,034 words / 8,136 bytes**
of source data. It is not 2,034 twelve-byte records. Native run/step controls
overwrite initial 0/A5 count storage with the same result.

The next 26 rows use slots `70..89`. Original builder `42a7c` emits:

```text
source = native_program_base + 12 * source_record_offset
destination = original row's destination field, unchanged
count_field = 3 * record_count - 1
```

All 26 descriptors match the actual pending command words fetched from coherent
RAM. Their source ranges, together with row 0, cover the exact copied payload
without gaps. Several rows share destination fields, identifying alternative
regions rather than one flat destination image. Hardware destination units
and execution/selection rules remain unverified.

Private reproducible analysis and four original count-window executions:
`work/gm5-graphics-program-layout-analysis-1.py` and
`work/gm5-graphics-program-layout-analysis-1/summary.json`.

## C translation and native controls

`research/decompiled/gm5_arm_graphics_upload.c` has an explicit word-emission
callback and unresolved wait callback. The control records words and wait
boundaries, with no hardware implementation.

`tools/gm5_arm_graphics_upload_controls.py` runs four argument triples in both
execution modes, with two isolated original-code phases per case. Phase1
stops at42a60 before its wait. Phase2 explicitly enters42a64 using original
ABI-preserved r4/r5/r6 inputs and stops before the second wait. This unit
phase-entry fixture does not simulate a successful wait.

All 8 cases / 16 native phases match the C words, both wait boundaries, native
buffer counts and restored caller frame. Host ASan/UBSan run without recovery;
compiler/control stderr is checked empty. Count 0 wraps to `ffffffff`, matching the
emitter's lack of validation. That does not make zero-length hardware transfers
safe. Maintained proof: `work/gm5-arm-graphics-upload-controls-1/summary.json`.

```sh
work/arm-emulator-venv/bin/python tools/gm5_arm_graphics_upload_controls.py \
  --out work/gm5-arm-graphics-upload-controls-new
work/arm-emulator-venv/bin/python -m unittest discover -s tests \
  -p test_gm5_arm_graphics_upload.py -v
```

GPU program execution, dispatch effects, transfer timing, fresh events and LCD
pixels are outside these proofs. No camera, card, package or flash is changed.

The new native/C regression is included in the **252-test repository PASS**,
zero skipped, in696.252seconds: `work/gm5-parent-font-repository-tests-1.log`.
The four metadata count-window probes and coherent descriptor/payload analysis
are retained separately in the analysis directory above.

The later [inferred setup engine](gm5-inferred-graphics-engine.md) implements
the reviewed word copy and an explicit model of serialization/markers. The
original worker passes both waits under that contract, then stops at unknown
work. This is additional model execution evidence, not proof of the hardware
transfer trigger, event semantics or renderer compatibility.

# Native cap/join program selection

The original CPU code now identifies the roles of six graphics-program selector
values. They select processing associated with line caps and joins. This gives
the program investigation concrete inputs and purposes, but does not decode
the GPU instructions or complete the pending LCD initializer.

## Original caller chain

Original Thumb `3e29c` builds a flag word and tail-calls `42df2`. That guard
compares the flags with cached state at `2fea4c`; a match returns without
emitting words. A mismatch calls original controller `42b28`.

For incoming mode1, the builder reads context+e0/e4 as cap/join styles.
The values match Khronos's retained
[OpenVG header](https://registry.khronos.org/OpenVG/api/1.1/openvg.h).
The other tested modes ignore those fields: mode0 produces flags1 and other
values produce flags4. NULL-context controls verify those branches do not
dereference the style object.

| Native style | Flag field | CPU selector value |
| --- | --- | --- |
| `VG_CAP_BUTT` (`1700`) | `00010000` | 66 (`42`) |
| `VG_CAP_ROUND` (`1701`) | `00020000` | 64 (`40`) |
| `VG_CAP_SQUARE` (`1702`) | `00040000` | 62 (`3e`) |
| `VG_JOIN_MITER` (`1800`) | `00100000` | 56 (`38`) |
| `VG_JOIN_ROUND` (`1801`) | `00200000` | 58 (`3a`) |
| `VG_JOIN_BEVEL` (`1802`) | `00400000` | 60 (`3c`) |

The builder also sets low flags2 for mode1. Unsupported cap/join values follow
the same default branches as square/bevel. This describes the low-level
builder's behavior; public API validation may reject such inputs earlier.

The controller's branch condition is `flags & 7`, with bit1 selecting the
attribute-update path. It compares the cap field against state+8 and the join
field against state+4. Changed fields emit serialization, selector and A0
words through the original emitters, invalidate native selector cache `2fe8dc`
and update only their corresponding cache. The final flag word is cached.
No GPU receives or executes these ordinary-RAM test words.

## Upload branch and cache invalidation

When the low three flag bits are zero, the controller instead chooses one of
three native source/count pairs at state+1c/+24/+2c. Exact low byte10 chooses
the first,20 the second; other values choose the third. It emits selector0
and reaches the original `42a30` upload call with target0 and that pair.

The native test stops **before** this call. A separate CPU-unit entry at
`42c04` checks only the post-call suffix: class45/indexf8 value0, rebuild flag1,
mask `0x4` in five context flag words and the final cached flags. Four are
the previously identified matrix flags; the fifth, context+294, remains
unnamed. The C array name `matrix_flags` does not establish its type. That
explicit phase entry is not evidence that an upload or its waits completed.
The earlier [upload-emission proof](gm5-graphics-upload-sequence.md) documents
the callee's CPU sequence separately.

## Reviewed C and native evidence

The new `research/decompiled/gm5_arm_program_variant*` C files transcribe the
builder and controller, with an explicit unresolved upload boundary. The
original flags guard, packet emitters and buffer accounting execute in native
controls. The new proofs use no graphics device or completion hooks.

* `gm5-arm-program-variant-controls-2`:100 native stages across42 input sets,
  including both cache fields, guard hits, disabled attribute updates, source
  selection and the explicitly isolated post-upload suffix.
* `gm5-arm-program-variant-chain-2`:76 complete original caller chains across
  38 input sets, split into152 native stages at the real tail-call destination.
  The continuation retains the original CPU, stack and memory. All nine valid
  cap/join combinations, nine exact flag-cache hits, invalid-style defaults
  and nonstroke NULL-context cases pass.

Both proofs explicitly select run/step mode in every stage. All original ARM
map bytes and all caller bytes outside declared256-byte stack scratch are
compared, including untouched context fields, output guards and preserved
registers. Compiled C uses fatal ASan/UBSan and empty diagnostic checks.

First attempts1 remain retained. Their restored suffixes inherited the
backend's default run mode even for step-labeled prefixes. Attempts2 make the
execution mode explicit throughout; no CPU, model or firmware fix was needed.

```sh
work/arm-emulator-venv/bin/python tools/gm5_arm_program_variant_controls.py \
  --out work/gm5-arm-program-variant-controls-new
work/arm-emulator-venv/bin/python tools/gm5_arm_program_variant_chain.py \
  --out work/gm5-arm-program-variant-chain-new
```

## Effect on the undecoded program

Under the existing12-byte-record hypothesis, selector values56..66 point to
six two-record sequences in the uploaded base program. They differ in one
word (`389c0007`, `38a00007`, `38a40007`, `38b40007`, `38b00007`,
`38ac0007`) and share a final raw word `000001f8`. Their association with
cap/join selection is now grounded in original CPU execution. The addressing
units, operand layout, instruction effects and meaning of that final word
remain unverified.

These labels must not turn into invented GPU returns or a shortcut past the
[strict program-fetch refusal](gm5-graphics-program-fetch.md). Request14,
native drawing-context publication, rasterization and LCD output remain
unfinished. No firmware candidate or desktop updater changed.

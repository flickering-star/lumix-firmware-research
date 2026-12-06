# Native graphics startup reply and drawing gate

The original GM5 graphics initializer now consumes its actual ARM reply,
returns 0 with its original caller stack, and signals semaphore 70 from zero
to one. The host does not write that semaphore. The original drawing wrapper
then acquires it and advances to its next hardware read, `9c01503a` at
`7bc952c2`, before creating the final drawing context. No complete stock screen,
LCD frame or EIR failure reproduction follows from this startup progress.

The subsequent [native drawing transport](gm5-native-drawing-transport.md)
now advances beyond that hardware read under explicit input controls. Three
more real service exchanges complete and two original command lists are
submitted, before a clean graphics-event wait. The context pointer remains
zero; commands are not consumed and no completion event is invented.

## Cache synchronization source lead

Original ARM helper `1a6b24` writes word 8 to `612c0244`, issues a DMB, reads
the same word at `1a6b48`, and discards the read data into its local stack. The
upstream [UniPhier cache driver](https://github.com/torvalds/linux/blob/2656821f1f202d58224551b71eff41aafd1edf8b/arch/arm/mm/cache-uniphier.c)
defines register offset `244` as the cache operation entry and command 8 as
buffer synchronization; its sync function also writes that command and reads
it back. This corroborates the interpretation of the native GM5 helper. It
does not identify the camera's exact cache controller or verify its physical
base, cache contents, latency or complete initialization.

The pinned upstream revision is `2656821f1f202d58224551b71eff41aafd1edf8b`;
the original source is retained privately at
`work/gm5-cache-sync-source-review-1/cache-uniphier.c`. The source comparison
uses its register/command contract, not a transplanted Linux driver.

The new optional ARM `outer_cache_sync_state` profile accepts only a word
write of 8 followed by a word readback at `612c0244`. The readback value is an
explicit arbitrary input. Pending state is preserved across clean snapshots;
wrong widths, other commands/addresses and invalid ordering stop. Ordinary
emulator RAM is already coherent; the profile does not implement cache-line
data, queued maintenance, bus timing or GPU work.

Three regression groups pass, including the original helper in run/step modes
with 0, 8 and A5 readback values; native SP/R11 and preserved arguments; pending
write/readback resumption; unknown transfers and profile refusal. The first
test attempt invoked this ARM helper in Thumb mode and failed; the fixture was
corrected to the actual instruction set. The failed and corrected logs remain
`work/gm5-arm-outer-cache-tests-1.log` and `-2.log`; that fixture error is not a
firmware or CPU-semantics failure.

## Native ARM reply

`tools/gm5_graphics_service.py arm-reply` resumes the clean
[graphics idle prefix](gm5-native-graphics-startup.md) just before `1a6b40`.
That earlier prefix includes the original allocator, controller poll and four
driver payload copies. GPU status is still an **explicit immutable idle input**;
no rendering/reset/job completion has been modeled.

The original sync helper returns, worker53 finishes the command, and the native
scheduler restores idle. The actual service11 reply is:

```
0b0008000000000000000000
```

Its outbound ring has capacity 768, head 20 and tail 32; earlier consumed font
reply bytes remain present before the current head. Queue8 is empty, the GIC
transaction is complete, and native notification `23ab8` writes word1 to
`9f000fc0`. All 16 MiB of peer RAM remains unchanged.

The zero/A5 discarded-read controls have identical final CPU, transfer ring,
graphics work/payload bytes, peer RAM and read-only GUI ROM. Freed task-stack
scratch may retain the differing discarded values; it is retained as part of
each coherent snapshot. Disabling the profile preserves the original write
fault at `1a6b40`/`612c0244`, rather than silently accepting the access.

Maintained proof: `work/gm5-arm-native-graphics-reply-1/summary.json`.

## Original waiting MN103 initializer

The `mn-reply` mode copies the actual ARM-updated transfer ring into the
original waiting MN103 state. It follows the same bounded interrupt/idle
fixtures as the [font-service integration](gm5-native-font-service.md):

1. Original code stores the outgoing task SP; its suspended frame is retained.
2. A separate bounded caller runs the original lock-release function before
   the uninitialized MN103 idle frame.
3. Original common IRQ prefix executes MOVM and DSP save under explicit IPL1.
4. Original receiver `7bc159aa` invokes the actual service11 callback
   `40240934`; its real queue/wake operation readies task7.
5. Original IRQ tail chooses task7, and its real saved stack is restored.
6. Original `40240777` continuation consumes its reply, calls the native
   semaphore signal and returns through its CALLS caller at `70008006`.

The suspended frame remains unchanged until the native restore. Semaphore70
remains zero through callback/wake and becomes one only when the original
initializer continues. Its native result is 0, SP `700f0000`. No callback
pointer, task choice, API result, semaphore value or expected reply is supplied
by the host. MN103 physical IRQ arbitration, full idle transition and receiver
controller words `8950/899c` remain explicit model limits.

Maintained proof: `work/gm5-mn103-native-graphics-reply-1/summary.json`.

The `drawing-prefix` mode then calls original wrapper `7bd60385`. It acquires
the now-available semaphore70 itself and gets past the old startup wait. A clean
stop at `7bc952c2` preserves the next unknown halfword read `9c01503a`.
The native code compares that value with `5240`, affecting its following
configuration choice; its hardware meaning/value is not established. The
drawing-context pointer `70a92e24` remains zero at this boundary.

### Earlier exploratory dependency trace

`work/gm5-native-drawing-hardware-input-exploration-1` supplies the single
unknown halfword as either 0 or `5240`, explicitly without identifying its
physical value or meaning. Both original branches reach the same real request:
service800a, length4, opcode `0e`. The source0 path is passed through the
retained native ARM IRQ/font worker and produces the actual reply
`0a0008000e00000001000000`. Its original MN103 continuation still has no
drawing context and sends a further request:

```
0a8008000f000000e0021c02
```

That is opcode `0f` with parameter `021c02e0`. The unchanged ARM worker begins
handling it but the strict graphics profile stops on a halfword write to
`9c00f05c`, PC `572e6`, value0. No new reply is emitted. The semantics of that
register and the packed parameter are not established here. The idle-status
profile has not been expanded to accept this operation.

Retained exploratory records are `work/gm5-arm-font-command0e-exploration-1`,
`work/gm5-mn103-drawing-font-reply-exploration-1` and
`work/gm5-arm-font-command0f-exploration-1`. These are additional dependency
traces under an unmeasured hardware input, not complete drawing/UI proofs.
The last ARM run is a fault snapshot; resume work from its preceding clean
idle state with a newly reviewed device contract, not by resuming the fault.

## Reproduction

Use fresh output directories and the retained private prefix inputs:

```sh
work/arm-emulator-venv/bin/python tools/gm5_graphics_service.py arm-reply \
  --out work/graphics-arm-reply-new
python3 tools/gm5_graphics_service.py mn-reply \
  --arm-run work/graphics-arm-reply-new --out work/graphics-mn-reply-new
python3 tools/gm5_graphics_service.py drawing-prefix \
  --mn-run work/graphics-mn-reply-new --out work/graphics-drawing-new
work/arm-emulator-venv/bin/python -m unittest discover -s tests \
  -p test_gm5_graphics_service.py -v
```

The joined regression passes all three ARM controls, seven MN103 receipt/
continuation stages and the next drawing prefix. These tools have no camera
transport and produce no update package. Full hardware startup, rendering,
style application, EIR processing and independent recovery remain unfinished.

The complete current repository suite passes **227 tests, zero skipped** in
300.955 seconds: `work/gm5-graphics-region-repository-tests-3.log`. This includes
the region-state, graphics-prefix, idle-input, outer-cache and joined service
regressions. Earlier 220/223-test logs remain retained for their earlier source
states; they are not substitutes for this final run.

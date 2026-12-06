# Original GPIO predicate, priority setup and board outputs

The [two-processor startup](gm5-dual-kernel-emulation.md) now passes the GPIO
predicate after the [port decoder](gm5-startup-port-decoder.md), the next
interrupt-control storage setup and the original board-output initializer.
These are native executions with retained state. Physical GPIO levels,
interrupt-controller side effects, timer timing and complete LCD output remain
unverified. No camera, card or firmware package is changed.

The14 instructions/47 bytes at40254b0b..40254b3a have SHA256
`879c6653e3a9200b654912ddabe0fddfe048d18b2709dcaed6e90b63f60c480e`.
They store one32-bit result at702171ac. The logic is:

```c
result = !(gpio_c0b0 & 0x40)
      && (mode == 1 || !(gpio_c0aa & 0x8000));
```

The original short-circuit read order matters. The retained input at9c00c0aa
is already8000; it is preserved. Only the previously absent halfword9c00c0b0
receives explicit0or0040. Apps133..138 cover modes0/1 and both new input levels,
returning to the actual caller40253ee2 in7/9/13 instructions. Mode1 with bit6
clear produces1; the other tested combinations produce0. These input levels
are synthetic, not camera measurements.

Independent `gm5-startup-gpio-audit-1` checks all six executions/58instructions
and208 file pins. It verifies exact initial CPU/maps/images/device inputs,
all32 resulting registers, every ordinary output byte, preserved peer stack
and complete device states. There is no caller-stack exclusion. The reviewed
C predicate matches the ordered reads and final store, compiled with ASan/UBSan.

The surrounding original initializer then returns in both decoded modes.
Fresh Apps143..146 stop before4001d90d, which writes literal02e6 to8a80.
Apps147..150 append only unknown two-byte backing at8a80 and execute the
original store/RETF in two instructions. No initial value or IRQ effect is
supplied. Faulted Apps139..142 are retained separately and never resumed.

Original40643716 reads8934/89e8/89ec/89f0 and writes each as
`(old & 0x0fff) | 0x6000`. Apps155..158 declare previously absent halfword
inputs0orffff; the actual CALL and complete native function return in20
instructions with6000or6fff. Existing controller state is preserved. This
checks software read/modify/write behavior, not hardware IRQ configuration.
The original CALL leaves its exact return word in the outgoing stack slot;
that stack effect is checked rather than excluded. Apps151..154 retain the
earlier missing-input faults.

The next native40274296 setup reaches the same board initializer seen in the
earlier warm UI research. Its44 instructions/138bytes at402742bd..40274347
have SHA256 `c3c18df54353296daf8e92663113e4eeb2f5a661e2155474c561527a46a07509`.
Only six missing ranges are appended:894c+2,8a1c+2,9c005017+1,9c005400+4,
9c005447+1 and9c005600+4. Existing5013/5443 subranges are reused intact.
New bytes begin unknown; the original writes initialize all six later
readbacks. The strict device now has124ranges, below its128range limit.

Apps171..174 execute43 instructions from the pending first store through
the actual RET to40274efc. They produce sixteen bus writes, six readbacks
and two original RAM-byte stores at70a74230/49. The real caller frame contains
the return PC atSP+12. An initial probe used MDR, which held a later inner-call
return; Apps167..170 ran beyond the intended boundary to an unknown ADC access.
Those runs remain fault evidence. Corrected probes start fresh from163..166
and derive the boundary from the exact saved CALL frame, without modifying it.

Independent `gm5-startup-irq-board-audit-1` checks twelve executions/260
instructions and606 file pins. Every initial CPU/map/image/device input,
all32 resulting registers, complete ordinary memory and the entire peer stack
are checked, with no stack-output exclusion. It verifies the exact board
extension, native read/write sequence, initialization bits, all old values and
counters, and unchanged unrelated devices. The three reviewed C helpers in
`research/decompiled/gm5_startup_irq_setup.c` match the ordered effects under
ASan/UBSan. Neither audit reruns a native CPU; neither establishes physical
peripheral semantics or full firmware-C equivalence.

Twenty-eight targeted continuation/restore/strict-device tests pass, including
wrong CPU/input ranges, repeated setup, partial overlap, ordinary-storage
replacement and capacity refusal. No full-repository test rerun is claimed.

At that checkpoint, clean Apps175..178 execute1292 further instructions and stop before
40252f85 reads9c005202. The unchanged180-instruction ADC reader at40252eba
matches the existing abstract AD0 model. The subsequent
[complete ADC state integration](gm5-adc-state-emulation.md) now retains
samples/results, conversion control, pending phase/latency and counters across
CPU slices. Actual startup completes its scan or follows the native timeout
cancellation path, then proceeds to the next GPIO boundary at4001d747.
The native graphics context70a92e24 and surface
7036924c remain zero; full startup, filesystem delivery, GPU/LCD and final LUT
import remain unfinished.

Private evidence is on X9 Pro under `lumix-firmware-research/private`:
`gm5-startup-gpio-audit-1`, `gm5-startup-irq-board-audit-1`,
`gm5-startup-adc-boundary-1`, Apps133..178 and
`gm5-gpio-irq-board-continuation-tests-1.log`.

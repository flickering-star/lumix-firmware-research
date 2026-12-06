# Original startup GPIO bit14 capture

After the [ADC state integration](gm5-adc-state-emulation.md), original startup
reads GPIO9c00c0b6 and copies bit14 into RAM703000e2 as a halfword. The five
instructions/21 bytes at4001d747..4001d75c have SHA256
`8ea987bcf1fa11f2104cb691ba4cd94c5bc2f6db843c21f31adefcc471a0b88e`.
The physical meaning of this GPIO input is not established.

`--startup-gpio-b6-word` supplies one explicit, unmeasured halfword only at
that actual CPU0 Task7 instruction. It refuses an existing overlapping register,
an unrelated context, mixed hardware inputs or a changed caller frame. The
original CALL at4001d50b entered4001d6c4. Its saved return atSP+4 is4001d510;
MDR contains an inner call's return and is not substituted for that frame.
Native RET consumes the original frame and advances SP by4.

Apps199..210 cover all five clean parent histories and inputs0/4000/ffff,
with additional8000/bfff controls showing that other bits do not affect the
copied value. Each executes the original read, shift, AND, halfword store and
RET in five instructions. Only RAM703000e2 changes; input storage and all
prior converter, serial, board and interrupt state remain unchanged.

Independent `tools/gm5_startup_gpio_b6_audit.py`, private receipt
`gm5-startup-gpio-b6-audit-1`, checks twelve executions/60 instructions and327
file pins. It reconstructs complete initial CPU/maps/images/device inputs,
checks all32 resulting registers, every ordinary byte and the suspended peer's
entire stack/context. There is no caller-stack exclusion. The reviewed
`research/decompiled/gm5_startup_gpio_b6.c` matches ordered read/store effects
under ASan/UBSan in all twelve C controls. This portable I/O binding does not
implement target PSW/RET ABI or establish physical GPIO semantics.

Thirty-two targeted continuation/restore/bootstrap/device tests pass with no
skips, including new wrong-CPU/range/mixed-input/repeated-stage, overlap and
changed-caller-frame refusals. No complete repository test rerun is claimed.
An initial audit template expected a100000-instruction budget rather than the
actual100 limit; its source and failed check are retained. Correcting that
audit contract required no native CPU rerun or change to the recorded controls.

Further main startup runs through four more AD0 scans. Clean Apps216..220
stop before original40252efb reads9c005232: the reader's bank1 branch for
logical first channel20. The saved count parameter is0; D1 at this boundary
has already been reused for bank selector1. Normal controls now retain six starts/six
completions/40 converted channels; the stuck control retains six starts/six
cancellations. The cumulative AD0 state is preserved across every continuation.
Earlier faulted Apps211..215 remain separate evidence and are never resumed.

The subsequent [AD1/AD2 adapter integration](gm5-adc-bank-emulation.md) now
executes original AD1 scans and timeout/cancellation without resetting AD0.
Latest clean Apps242..248 stop at the following uninitialized control word
9c015030. The physical GPIO/ADC behavior and full LCD remain unverified.

AD1 control/enable/result behavior is the next missing contract. It must be
derived from the original reader and initialization; a flat ready value or
implicit AD0 reset would not establish it. CPU1 remains in its actual idle task
before8040. Native graphics context70a92e24 and surface7036924c are still zero;
complete boot, filesystem delivery and LCD output remain unfinished. No camera,
settings, card or firmware package was changed.

Private inputs, source preservation, checked listing, native snapshots, audit,
twelve compiled C controls and test log are on X9 Pro under
`lumix-firmware-research/private`: `gm5-startup-gpio-b6-boundary-1`,
`gm5-startup-gpio-b6-audit-1`, Apps199..220 and
`gm5-startup-gpio-b6-continuation-tests-1.log`.

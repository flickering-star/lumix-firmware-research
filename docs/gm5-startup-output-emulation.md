# Original startup output sequences

The two-processor history now passes two more original main-task setup helpers.
These controls extend strict write-first storage; they do not implement the
physical clock/timer, elapsed time, interrupt generation or LCD output. No
firmware instruction, camera RAM or card is changed.

`tools/gm5_startup_byte_outputs.py` pins the 97 original bytes at
`4001da07..4001da68` and their actual caller. Its checked instruction inventory
permits twelve byte stores to eight addresses. Only `9c005010+7` and
`9c005441+5` are appended to the retained board state. Interior holes start
unknown, as do all other new bytes. Existing ranges, values, initialization
maps and counters remain intact.

Clean Apps87/88 resume the actual pending first store in Apps85/86. Each runs
28 instructions and returns to `4001d47c`. The twelve ordered values agree in
both existing startup branches. The reviewed C reconstruction in
`research/decompiled/gm5_startup_byte_outputs.c`, compiled with ASan/UBSan,
produces the same ordered effects. Independent byte audit2 checks complete
inputs, all32 registers, ordinary snapshots, peer stack and peripheral state
for both native runs: 56 instructions and104 file pins, without rerunning a CPU.

The next helper is the unchanged 66-byte body at `7bd3faf9..7bd3fb3b`, called
from `4001d482`. Apps89/90 initially fault at its first unknown halfword store;
those snapshots are retained and never continued. Fresh Apps91/92 instead
resume the clean Apps87/88 with only unknown output storage at `9c005060+11`.
Each runs23 instructions and returns to `4001d489`. Native code performs six
setup writes, reads the already retained ICR at `8928`, ORs `0100` into it,
writes it back and clears the original byte at `70a918f8`.

`tools/gm5_startup_timer_outputs.py` pins that helper and bounds its additions.
Independent timer audit1 checks both executions, all inputs/registers, exact
ordinary memory and device deltas, and the whole suspended peer stack. Its C
control matches six setup writes plus the ICR read/write, with ASan/UBSan.
The original CALL also leaves its exact return address in the caller's outgoing
stack slot; the audit checks those four bytes explicitly. The initial audit
omitted this ordinary CALL effect and refused; no native run was changed or
repeated to resolve that audit error.

The two reviewed C helpers describe ordered memory effects. They do not prove
hardware register meanings, physical timer behavior or a rebuildable firmware.
Output backing refuses a wrong CPU, replacement hardware inputs, a completed or
unrelated saved context, overlap and excess range capacity. Fifteen targeted
continuation/restore/board-extension tests pass, including unknown-byte refusal
and preserved existing native writes. No full-repository test rerun is claimed.

Private evidence is on X9 Pro under `lumix-firmware-research/private`:
`gm5-startup-byte-audit-2`, `gm5-startup-timer-audit-1`, Apps87..92 and
`gm5-startup-output-continuation-tests-1.log`. Latest clean parents are Apps91/92;
CPU1 still stops before its unmodeled `8040` access. Continue from these clean
parents, preserving both CPUs and complete devices. Automatic doorbell routing,
full cold boot, filesystem delivery and LCD composition remain unfinished.

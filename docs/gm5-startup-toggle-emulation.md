# Original startup bit9 sequence and unknown register input

The [ADC startup history](gm5-adc-bank-emulation.md) now continues through the
original read/clear/store/four-NOP/read/set/store sequence at40013a24..40013a38.
An explicit initial halfword is provided only for9c015030, previously an unknown
interior hole of strict board range9c015020+24. Physical reset semantics and
timing are not inferred from that software sequence.

`gm5_board_io_projection.py` validates the complete source snapshot against its
native report, refuses any already written target byte, and splits its range
into retained prefix9c015020+16 and suffix9c015032+6. Their values and written
bits remain exact; every unrelated record and both cumulative counters remain
exact. No fake native write, initial value or written bit is placed in strict
storage. The two removed bytes become a separate ordinary register input.
Adjacent unknown bytes still fault on read. Projection also rejects malformed
state, unaligned/crossing targets, overlaps and insufficient range capacity.

The follower option `--startup-toggle-word` requires the actual CPU0 Task7
instruction, A0=9c015030 and matching original code. It rejects wrong CPU,
unrelated/repeated stages, mixed hardware options and existing ordinary input.
The declared initial values0/ffff/0200/fdff are unmeasured fixtures. Original
instructions clear and set bit9 themselves, producing `input | 0x200`.

Apps249..264 execute ten instructions each across all seven native parent
histories. Independent `gm5-startup-toggle-audit-1` checks sixteen executions,
160 instructions and536 file pins: exact initial CPU/maps/images/device state,
independently reconstructed projection bytes, every ordinary output byte,
all32 resulting registers and the complete suspended peer stack/context.
There are no output stack exclusions. AD0/AD1/AD2, SystemIC, region and IRQ
states are unchanged. The compiled reviewed C block reproduces ordered reads,
writes and four explicit NOP callbacks under ASan/UBSan. It does not implement
the target ABI or physical timing. Thirty-nine targeted tests pass, including
three native projection tests and two new follower refusal methods.

The next original caller40013a38..40013d0d contains38 MOV-table/count/CALL
groups. A checked inventory identifies8547 unique halfword destinations;
633 missing contiguous ranges of at most32 bytes would bring the retained
strict range count to758. Its current capacity is128. No broad zero-filled
hardware aperture is justified by this inventory. Apps265..272 retain the
missing-output faults; fresh Apps273..280 stop cleanly before the table helper's
first store. The next step is a separately bounded storage-capacity extension
and exact native table replay with all earlier device state preserved.

Private evidence is on X9 Pro under `lumix-firmware-research/private`:
`gm5-board-input-source-preservation-1`, `gm5-startup-toggle-audit-1`,
`gm5-startup-post-toggle-tables-1`, Apps249..280 and
`gm5-board-projection-continuation-tests-1.log`. Graphics context/surface are
still zero. Complete boot, filesystem transport and LCD output remain open.

During this work the owner connected the identified FAT LUMIX card. Unchanged
Library menu package3 was copied with exact readback and safely ejected;
receipt `gm5-lut-language-test-card-3/summary.json`. The previous update and
three diagnostic files were preserved on the SSD. The package hash is
`5ad579594ab34a845a7ae8edb8173f5f97180bb1b2119e503dd4ce1a247b12c1`.
Installation and the physical ten-cell list/Back result are still pending.

# Service USB protocol

## Coverage (December 25, 2026)

All static firmware USB software mapping frontiers across **GM1, GM5, GM1S and GX9** are complete:

| Model | Active service opcodes | SCSI CDB values | E5 selectors | Active entries | Reviewed C views | Combined unique functions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| GM1 | 95 | 28 | 2 | 125 | 186 | 516 |
| GM5 | 95 | 28 | 2 | 125 | 222 | 543 |
| GM1S | 95 | 28 | 2 | 125 | 222 | 543 |
| GX9 | 89 | 11 | 6 | 106 | 127 | 583 |
| **Total** | | | | **481** | **757** | **2,185** |

All 256 byte values in each of the three namespaces have routing classifications,
including rejected and immediate-return values. Across all 1,767 automatic
decompilation entries plus 418 newly discovered reviewed entries (2,185 combined
unique functions from 22 static inventories / 361 templates / 32,902 original
instructions), all quality flags are closed (`0` unresolved `bad_stack_base`,
`0` `bad_data`, `0` `unimplemented`).

In addition, **10 readable refactored C modules** live under
[research/code/usb/readable/](../../research/code/usb/readable/), and four
exhaustive native CPU vs compiled-C (`-O0` and `-O2`) whole-page RAM equivalence
audits verified **553,752 native runs**, **11,435,711 instruction observations**,
and **6,239,608,832 bytes (~5.81 GiB)** of 4 KiB RAM pages byte-for-byte.

Remaining boundaries are strictly physical/hardware (live USB wire/DMA/IRQ timing,
lens-mount bus timing, NOR/NAND persistence) and unavailable proprietary PC
software (newer Panasonic DIAS installer/model databases).

## Transport

The reviewed service interface is `04DA:2370`, configuration 1, interface/alternate
0, class/subclass/protocol `ff/a0/b0`; endpoints are bulk OUT `01`, bulk IN `82`
and interrupt IN `83`. Storage/PTP is a different interface.

A transaction prepares OUT with vendor control `4000000000000000`, sends the
request, prepares IN with `4000000001000000`, reads one response-type byte,
prepares IN again and reads the complete response including that type byte.
Check length, framing, status and checksum before interpreting data. A local
ACK is not proof of a later asynchronous action.

## Important operations

| Operation | Established software meaning | Boundary |
| --- | --- | --- |
| Service `5c` | CPU-addressed interval read; class-one reply with 1,024 payload bytes | Host readers constrain requests to 1 KiB |
| Service `9b` / `9c` | Addressed halfword read/store | A store is not a complete NOR erase/program sequence |
| Service `06` mode 1 | Dual-core MN103 remote-memory IPC (`900f`/`9010`, 64 KiB bounce buffer) | Core-1 memory access on GM1/GM5/GM1S |
| Service `34` / `35` / `37` / `38` | Settings RAM shadow & bank access (`10/11` user; GM `20` vs GX9 `21/22` fixed) | Critical GX9 delta: area `20` hits scratch shadow on GX9 |
| Service `45` | Destination / region service selector (1 B on GM vs **2 B** on GX9) | Guarded 5-flag gate; breaking format delta across generations |
| Service `5a` / `5b` | Preservation-list and upload staging | Pool 4 stays `count=1, width=64 B` (no runtime `cre_mpf`); `5b` re-broadcasts prior pointer |
| Legacy SCSI `e2` | CPU-addressed 512 B block read | Skips `usb_irq_reenable(0)` at CBW end; deferred kick fails gate if `BYTE(0x702fe2ec)==0`, wedging USB IRQ bit 8 |
| GX9 SCSI `e5` (`a3..a6`) | Raw NAND info/read/write/erase via `048b0514..051c` | Static + native-audited software path; no physical NAND write test |

GM5/GM1S settings wrappers discard erase/program results. GM1 can acknowledge
before requesting the save. Therefore status zero cannot by itself establish
persistent flash success.

## References

- [Current USB status (Dec 25, 2026)](../reference/usb/current-status.md)
- [Command fields and replies](../reference/usb/commands.md)
- [Complete opcode routing](../reference/usb/opcodes.md)
- [DIAS / TATSUJIN cross-reference & 1,767-entry audit](../reference/usb/dias-crossref.md)
- [C decompilation & 553,752-run native audit summary](../reference/usb/c-decompilation.md)
- [Dispatch, queues, banks and completion](../reference/usb/internals.md)
- [Readable refactored USB C modules](../../research/code/usb/readable/)
- [Reviewed-source inventory](../../research/evidence/usb/lumix-usb-reviewed-source.json)
- [Protocol map](../../research/evidence/usb/lumix-usb-protocol-map.json)

Original fields, addresses, pools and event IDs differ between models. Use the
model-specific bindings rather than substituting GM5 coordinates.

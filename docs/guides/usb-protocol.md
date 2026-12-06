# Service USB protocol

## Coverage

| Model | Active service opcodes | SCSI CDB values | E5 selectors | Active model/command entries |
| --- | --- | --- | --- | --- |
| GM1 | 95 | 28 | 2 | 125 |
| GM1S | 95 | 28 | 2 | 125 |
| GM5 | 95 | 28 | 2 | 125 |
| GX9 | 89 | 11 | 6 | 106 |
| Total | | | | 481 |

All 256 byte values in each namespace have routing classifications, including
rejected and immediate-return values. Routing is complete for the retained
inputs; end-to-end behavior and physical completion are not.

The source inventory records 1,767 automatic pseudocode routines and 201 reviewed
model/function views from 77 logic templates. Including 114 reviewed entries
absent from the automatic index gives 1,881 unique entries. These are inventory
counts, not a percentage of the camera firmware rebuilt in C.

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
| Service `35` / `38` | Fixed-area settings access | Area/index conventions require the exact model map |
| Service `5a` / `5b` | Preservation-list and upload staging | Deferred ownership/completion remain partly unresolved |
| Legacy SCSI `e2` | Separate addressed-read preparation in 512-byte blocks | Actual 512-byte GM5 reads timed out; not a working faster backup route |
| Settings-save paths | Shadow validation, queued actions, native bank writers | ACK and writer status can be independent |

GM5/GM1S settings wrappers discard erase/program results. GM1 can acknowledge
before requesting the save. Therefore status zero cannot by itself establish
persistent flash success. NOR source identifies erase returns 0/3/4 and
1,024-byte program blocks, but a complete physically validated host firmware
flashing procedure is not available.

## References

- [Command fields and replies](../reference/usb/commands.md)
- [Complete opcode routing](../reference/usb/opcodes.md)
- [Dispatch, queues, banks and completion](../reference/usb/internals.md)
- [DIAS/TATSUJIN host workflows](../reference/usb/service-software.md)
- [Reviewed-source inventory](../../research/evidence/usb/lumix-usb-reviewed-source.json)
- [Protocol map](../../research/evidence/usb/lumix-usb-protocol-map.json)

Original fields, addresses, pools and event IDs differ between models. Use the
model-specific bindings rather than substituting GM5 coordinates.

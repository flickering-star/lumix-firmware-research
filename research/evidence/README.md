# Evidence receipts

Receipts retain the input hashes, original coordinates, source hashes, controls
and results of a specific observation or execution. They support current
[technical references](../../docs/README.md); they are not installation guides
or a list of successful patches.

| Subject | Receipts |
| --- | --- |
| Firmware | [Containers, updates, backups and settings](firmware) |
| USB | [Dispatch, fields, queues and host workflows](usb) |
| Emulation | [CPU/task/IPC and bounded rendering](emulation) |
| Stabilization | [Body/lens/controller interfaces](stabilization) |
| Patches | [LUT, UI, geometry and owner observations](patches) |
| Development | [App/source/release checks](development) |

Original path strings and timestamps are provenance. Translate old relative
paths using [tools/layout.json](../../tools/layout.json), or prepare the
compatibility workspace. Do not rewrite an old receipt to imply a current run.
Private manufacturer images, full device backups, keys and captures are not
included. See [reproducibility](../../docs/development/reproducibility.md) for
how to separate static, emulated, readback and physical-installation evidence.

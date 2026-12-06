# USB, recovery and stabilization research update — December 6, 2026

USB dispatch routing is mapped for the retained GM1, GM1S, GM5 and GX9 inputs.
End-to-end command behavior is still incomplete. AHX recovery has physical
owner confirmation; a working GX9 Dual I.S. 2 upgrade has not been established.
No desktop app release accompanies this research update: new app builds remain
under owner testing.

## USB coverage

| Model | Active service opcodes | SCSI CDB values | E5 selectors | Active model/command entries |
| --- | --- | --- | --- | --- |
| GM1 | 95 | 28 | 2 | 125 |
| GM1S | 95 | 28 | 2 | 125 |
| GM5 | 95 | 28 | 2 | 125 |
| GX9 | 89 | 11 | 6 | 106 |
| Total | | | | 481 |

All256 byte values in each namespace have routing classifications, including
rejected and immediate-return values. There are1,767 automatic C pseudocode
routines and201 reviewed model/function C views based on77 logic templates.
The reviewed source inventories contain114 entries absent from the automatic
index, giving1,881 combined unique entries. These counts measure different
things; they are not a percentage of completed command behavior or rebuilt
firmware.

The added source follows request preparation, deferred replies, transfer
callbacks, RPC transport, task/mailbox delivery, settings-save handshakes and
NOR erase/program completion. It records model-specific differences instead
of copying GM5 addresses into GM1 or GM1S. Receiving device work, complete
message/payload ownership and final physical USB delivery still have gaps.
Historical native/C comparison receipts are distinguished from newer static
source-only reconstructions. No new camera operations or execution tests ran
for this publication.

The mapped interfaces include CPU-addressed reads/stores and separate settings
and storage paths. A memory store alone is not a flash programmer. NOR erase
and programming control flow is documented, but a complete, physically
validated USB firmware-flashing procedure is not available. Legacy E2 suggests
larger reads in its software path; actual512-byte GM5 attempts timed out, so
it is not presented as a faster working backup command.

Start with [current status](lumix-usb-current-status.md), the
[opcode table](lumix-usb-opcode-table.md),
[command reference](lumix-usb-command-reference.md),
[C source inventory](usb-c-decompilation.md), and
[Tatsujin command comparison](tatsujin-command-map.md).

## AHX, UPD and the factory BIN investigation

AHX takes sequential S3 records in raw flash-image order, rather than an
encrypted consumer UPD container renamed to AHX. The ordinary GM entry selects
full-image writer mode0. Other internal writer modes cover the application
prefix or data tail, but the AHX file cannot choose them through its header,
filename, sparse addresses or length. The extended E.AHX entry does not select
the calibration-preserving prefix-only mode.

The final384KiB contains settings and adjustment/calibration data, not the
updater itself. Full-image AHX rewrites that tail even when its supplied bytes
are unchanged. Use a verified complete backup from the same body before
modifying it. The owner-confirmed GM1S policy installation and GM5 recovery
cases are documented separately; no body backup or recovery image is shared.

Startup UPD reaches the ordinary component decoder and its model/version/
signature policy. On GM, AHX is checked first; leaving an unintended AHX on
the card can therefore select that route instead. The GM1 UPD installation
case is owner-confirmed. GX9 1.5 uses internal startup filename MC282.upd on
both GX9 and Japanese GX7MK3; its physical entry chord remains unconfirmed.
The GX9 and GM update-policy values have opposite conventions.

The TZ6 reference's cipher/MD5 tooling was reviewed against its pinned source.
MD5 repair does not demonstrate signing, and it does not remove the newer
cameras' separately established ECDSA checks. FIRMWARE.BIN/ROMDATA.BIN strings
are present in GM images, but a working import/export consumer and activation
sequence have not been established. Literal strings are not proof of a route.

See the [AHX contract](gm5-ahx-format.md),
[GM5 recovery and mode limits](gm5-ahx-recovery.md),
[GM1S installation](gm1s-ahx-policy.md),
[GM1 UPD case](gm1-startup-upd-route.md),
[GX9 startup route](gx9-sd-update-route.md), and
[TZ6 comparison](tz6-factory-bin-review.md).

## Coordinated stabilization

The [porting specification](lumix-dualis2-protocol.md) and
[machine-readable bindings](../research/protocols/lumix-dualis2.json) document
lens negotiation descriptors, internal sequencer commands, shared-controller
startup, sample mailboxes, selector publication and packed input routing.
They distinguish GX9/G9 bindings and the
[S5 native reference](s5-native-is-reference.md).

Lens electrical framing/acknowledgements, the physical sensor groups' axes,
units and cadence, full actuator output, and hardware compatibility remain
unresolved. Selecting a newer negotiation layout is not proof of a newer
stabilization algorithm. These are reusable research findings, not a completed
Dual I.S. 2 patch or a claim of physical correction performance.

The public reference work is credited through its pinned source links, including
[flwrgirl's G9 work](https://github.com/flwrgirl/lumix-g9-firmware) and
[LumiMod's S5 firmware work](https://github.com/LumiMod/lumix-s5-v29-firmware).
Manufacturer firmware, camera calibration, raw captures and firmware keys are
not part of this update.

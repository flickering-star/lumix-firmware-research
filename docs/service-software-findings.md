# Historical Panasonic service software: FZ30 static findings

A public FZ30 TATSUJIN package has now been acquired and unpacked. Its program
contains an EEPROM read routine and its documentation explicitly describes USB
maintenance mode. This provides a concrete older protocol reference, **not a
GM5-compatible memory reader**.

## Acquisition and extraction

Source: the [firsthand Lumix service-software page](https://www.inweb.ch/foto/lumixfun.html)
and its linked [FZ30 archive](https://www.inweb.ch/foto/downloads/Dmc-fz30.exe.zip).
The archive is 4,303,322 bytes, SHA-256
`a686e01733a90c43a80fa91348ec15ffa3c9fce0de620b784c19cf17ab192fc9`.
It is a third-party mirror of historical software, not an authenticated current
Panasonic service download.

The ZIP contains a 4,548,273-byte Windows installer. Static inspection found an
InstallShield overlay with three filename-encoded records. Using the format
described by [ISx](https://github.com/lifenjoiner/ISx), those records were decoded
without executing the installer. The embedded MSI and its MSZip cabinet were
then unpacked with 7-Zip. Cabinet extraction completed without errors.

The resulting 26 files include `fz30.exe`, `mkeusb01.dll`, `mkeusb01.sys`,
`mkeusb01.inf`, `howto.pdf`, `usage.pdf`, calibration PDFs and configuration files.
`sys.cfg` identifies DMC-FZ30, version 1.00, copyright 2005. All inputs and outputs
remain under ignored `work/service-software/`. The
[evidence record](../evidence/fz30-service-software.json) contains their hashes.

No installer or extracted Windows program was run, no driver was installed, and
no camera was contacted.

### GF2 software reference

Panasonic's GF2 service manual, [page 48 of this mirror](https://www.manualslib.com/manual/2482783/Panasonic-Lumix-Dmc-Gf2kpp.html?page=48),
refers to adjustment software with its own included adjustment manual. It also
describes backing up and rewriting VENUS FHD data when replacing the main board.
This establishes a GF2 adjustment-software workflow, but does not identify the
program as TATSUJIN or DIAS. No verified GF2 executable, included manual or driver
package has been acquired. The FZ30 program and its bundled driver have not been
shown compatible with GF2.

## Documentation narrows the backup's meaning

`howto.pdf` pages 2–4 explicitly calls the connection **service mode / USB
maintenance mode**. Its backup section saves EEPROM data, and the menu description
separates EEPROM save/restore, EEPRAM/EEPROM editing and calibration functions.
`submenu.txt` makes the same distinctions.

The actual editor resource says `Buffer / EEPROM Read / Write`, with buffer and
ROM choices and `Update` versus `Adjust / Fix` selectors. Within this tool's
context, a label containing `ROM` does not establish executable program access.
The correspondence to the GM5 update's `eep_ow_*` / `eep_adjfix` names is a lead
for comparison, not a demonstrated shared protocol.

## USB and read-path evidence

The INF binds Panasonic vendor ID `04da` with product IDs `0904` and `2370`.
These are **old driver bindings**, not IDs observed from the owner's GM5. The DLL
exports `open_dev`, `open_file`, bulk-read/write preparation and size/status
helpers. It uses Windows `DeviceIoControl`; this is not a network service.

Static disassembly of the FZ30 host program identified:

| PE virtual address | Observation |
| --- | --- |
| `0x40d110` | Read wrapper identified by its `Busy! Read EEPROM` branch |
| `0x40d173` | Builds a three-byte argument: low address byte, high address byte, selector |
| `0x40d196` | Passes type `0x08` and operation `0x38` to the request helper |
| `0x40cdbc` | Read request setup and retry/response path |
| `0x40c6e4` | Shared request-buffer builder |
| `0x40c850` | Additive byte-checksum helper |

For that path, the reconstructed host buffer is 16 bytes. Its prefix is
`08 00 ff 38`, followed by the two address bytes and selector; remaining payload
bytes are zero-filled. Byte 14 contains the modulo-256 sum of bytes 1 through 13,
and byte 15 is zero. The code subsequently passes the buffer to its USB write
path. This is static reconstruction, **not a captured/validated transaction**.
The retained disassemblies include the surrounding instructions and have hashes
in the evidence record.

The limited address field plus selector may refer to calibration records or
banked storage. Neither arbitrary CPU addresses nor the main program region has
been shown accessible. A Windows IOCTL value is a driver API, not an on-camera
opcode; the two should not be confused.

Further [named-handler tracing](offline-consumer-findings.md) connects ROM mode
to operation `0x38`, buffer mode to `0x35`, and the update/fixed selectors to
`0x10`/`0x20`. A bulk read uses `0x3e`. These are static FZ30 results; GM5 support
and arbitrary program-memory access remain unverified.

The [GH2 service-sequence comparison](gh2-service-sequence.md) now traces the
DLL's `preBulkWrite_CZ30` and `preBulkRead_CZ30` through the driver into vendor USB
request zero, using index zero/one. GH2 has corresponding camera-side preparation
branches after vendor mode is selected. No driver was installed or executed.

## Additional mapped operations

The [DIAS / TATSUJIN command map](tatsujin-command-map.md) now traces 19 named
FZ30 UI operations, including outside control and status Get/Reset/Set. It
verifies 110 compiler method records, 36 direct CALL links and 23 status-nibble
masks. A new independent native audit establishes that GM1/GM5/GM1S `94/A0–A7`
read the same RAM-shadow words as area `20`, indices `0110–0117`, through `35`;
actual `34` writes are visible through both query paths.

This strengthens a particular protocol correspondence without establishing
complete FZ30-host compatibility. The older example LCD/EVF restore items in
`howto.pdf` are absent from this FZ30 `submenu.txt`. The manuals still contain
useful untraced workflows; they were not exhausted by the earlier backup work.

Further [restore-workflow tracing](tatsujin-command-map.md#full-restore-and-initialization-file-workflow)
now connects File03 and File04 to the same five8192byte CDB e5/3d transfers.
Their dialog selectors differ, while both constructor patterns select full
blocks. A compiled alternate branch handles11fixed adjustment words, but those
two menu actions do not select it. The original host leaves two CDB bytes
unspecified and discards its block worker's result; neither detail should be
replaced with an invented canonical packet or successful completion.

An independent4983case GM1/GM5/GM1S native bank-parser audit now verifies area,
word-offset, byte-count, view and staging-capacity behavior before USB APIs.
It exposes different model-specific read bases, including GM1 flash settings
banks. This remains separate from an executed data phase or a compatible full
settings restore, and does not establish whole-program bulk access.

Two further native audits cover 2,208 special-write staging/state controls and
1,089 completion-event/status controls. A separate static map follows the
save-message constructor into its callback broadcaster. Another audited native
continuation joins registration, the callback and actual event bytes through
the task dispatcher to the save-request boundary. Allocations and queue delivery
remain explicit gaps, along with persistent save, as recorded in the
[updated camera-side map](lumix-usb-protocol-map.md#special-area-write-staging-and-state-flag).
The old host's packet construction, camera-side RAM acceptance, constructed
status and durable storage completion are separate pieces of evidence.

The [backup generator](tatsujin-command-map.md#backup-generator-and-its-settings-text)
is now traced through its five `e5/3e` reads and labeled text output. It represents
40,960 settings bytes as hexadecimal words under Update and Adjust/Fix headings.
Read-view byte `00` differs from the restore writer's `02`. The static mapper
checks 46 sites and 33 CALL links; Windows and physical backup/restore remain
unexecuted.

The [restore-record map](tatsujin-command-map.md#restore-records-numeric-errors-and-incomplete-files)
now checks the original form and its string/file/error helpers. It selects
uppercase `H` records, discards five label characters and places 16 words per
record by sequence rather than printed address. Comma characters are skipped
without validation. EOF reaches the five-write workflow without checking that
all 40 KiB was parsed; unfilled global-buffer contents are not cleared by this
form. A separate independently audited execution of the original x86 numeric
leaf covers all 65,793 zero/one/two-byte half-cells, including malformed input
and NUL termination. Those are host numeric cases, outside the camera USB
catalog. Full Windows file/exception behavior and physical restore remain open.

The [memory editor](tatsujin-command-map.md#memory-editor-rom-view-buffer-writes-and-commit)
is also traced through both read/write windows and ROM Write. Buffer and ROM
reads select `35` and `38`; normal writes send a 16-bit settings word with `34`,
while ROM Write separately requests `37`. The two writes do not establish an
arbitrary firmware-programming operation or a separate ROM chip. This static
map checks 13 compiler bindings, 48 instruction sites and 20 CALL links; editor
runtime, newer-model compatibility and persistent completion remain untested.

The [shutter-counter study](gm-shutter-counter.md) now binds the service-screen
`SHTCNT` to a plain 32-bit user-settings field and its original saturating
increment on GM1, GM5 and GM1S. Its bank is flash-backed. This is distinct from
a hardware lifetime counter or proof of an untampered history; a physical
rollback and absence of all secondary checks have not been demonstrated.

## What this enables next

A GM5 adjustment package or an existing trace of its backup can now be compared
against concrete names, framing and read semantics. The useful questions are
whether the newer tool retains this protocol, expands its addressing, or adds
program-area operations. Another model's packet should not be replayed merely
because the vendor or a UI label matches.

This work improves the service-software lead while reinforcing the distinction
between a calibration backup and a full executable dump. The
[GM5 manual](service-manual-findings.md) leaves that backup's extent unresolved.

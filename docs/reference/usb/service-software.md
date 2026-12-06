# DIAS and TATSUJIN operation mapping

The retained DMC-FZ30 TATSUJIN 1.00 executable provides actual host packet
builders and named UI handlers. Its documents still contain unused research
leads; they were not exhausted by the earlier setup/backup investigation.
This report connects another 19 UI operations to packets and verifies the
calibration-status word correspondence in GM1, GM5 and GM1S original firmware.

The Windows application and driver were not started. One isolated original x86
numeric routine was emulated and independently audited, as described below.
No camera was contacted. Raw programs, original-code listings, packets and
native journals remain in private ignored storage.

## Available software and manuals

The public [FZ30 service-software page](https://www.inweb.ch/foto/lumixfun.html)
links the [historical package](https://www.inweb.ch/foto/downloads/Dmc-fz30.exe.zip).
The unpacked `fz30.exe` SHA-256 is
`5a5852ebb7f9455f61566634baf1861cec65d4b235032117c3612a93da63da70`.
Its bundled `howto.pdf`, `usage.pdf`, `submenu.txt` and `sys.cfg` describe a
model-specific PC-aided adjustment system, USB maintenance mode, EEPROM
backup/editor functions, outside control, destination setting and status flags.
Acquisition and input hashes are in [the earlier evidence](../../../research/evidence/usb/fz30-service-software.json).

Panasonic's [DMC-FH8/FS45 service manual, page 29](https://www.csportal.panasonic-la.com/descargaspla/PLA/DIGITALES/CAMARAS/COMPACTA/DMC-FH8PU/DOCUMENTO/MANUAL%20DE%20SERVICIO/FH8_Manual%20de%20Servicio1_.pdf)
explicitly calls the newer tool **DIAS, DSC Integrated Assist Software**, and
points service personnel to TSN support downloads. The available GM5 manual
uses the generic term adjustment software; it does not explicitly name DIAS.
A public software-catalog listing is a lead, but its
[download page](https://dsc-integrated-assist-software.software.informer.com/download/)
reports a missing download link. No GM1/GM5 DIAS installer or model database has
been obtained. FZ30 software is not a demonstrated replacement for it.

A further primary source, Panasonic's
[DMC-TS5 service manual, page23](https://www.csportal.panasonic-la.com/descargaspla/PLA/DIGITALES/CAMARAS/STANDARD/DMC-TS5PU/DOCUMENTO/MANUAL%20DE%20SERVICIO/DMC-TS5PU%20SM.pdf),
also assigns repair-record reading and entry to DIAS and points to TSN's support
downloads. DIAS therefore has documented host workflows beyond adjustment flags
on that model. This does not identify GM1/GM5 repair-record packets or provide
a public installer; the official-source search still found manual references
rather than a downloadable GM1/GM5 software package.

## Reproducible host tracing

[The static mapper](../../../research/scripts/usb/fz30_service_operations_map.py) verifies all 110
retained compiler method records against the pinned PE, binds handlers by name
and address, checks 36 direct CALL links, and checks original packet-construction
instructions. Method names are not globally unique: the Each Mode and status
forms both have a `BtSetClick` handler at different addresses.

The counted static run is `work/goal-20261125/fz30-service-operations-map-5`.
[Portable evidence](../../../research/evidence/usb/fz30-service-operations.json) contains addresses,
descriptions, counts and hashes, without executable or packet dumps. Earlier
parser/preimage-check failures are retained separately and not counted as
additional findings.

The following paths use the non-demo branch, transport class `08`, and the
shared packet builder at `0040c6e4`.

| FZ30 UI operation | Opcode | Payload |
| --- | --- | --- |
| Half shutter | `2b` | None |
| Full shutter | `28` | None |
| Left / Right / Up / Down | `2a` | One byte: `0 / 1 / 2 / 3` |
| Menu / Set / Tele / Wide / Dust | `2a` | One byte: `4 / 5 / 6 / 7 / 8`; Dust is the original handler name |
| Color radio group | `31` | One byte, selected index `0–2` |
| LCD/EVF radio group | `71` | One byte, selected index `0–1` |
| Iris selection | `40` | One configured byte, values `00–05` |
| Shutter selection | `32` | One configured byte, values `00–03` |
| `BtWhtSelectClick` | `33` | One configured byte, values `00–02`; the FZ30 form labels this White Balance Mode |
| Get Info | `94` | One selector byte; six requests `A0–A5` |
| Reset / Set adjustment flags | `34`, then `37`, then `94` | Six area-`20` shadow-word writes, commit request, status reread |

UI names identify FZ30 host intent; they do not by themselves name the
corresponding newer-model hardware operation.

The [static preset mapper](../../../research/scripts/usb/fz30_external_values_map.py) binds the
supplied `fz30.txt` model data to its original configuration parser, DWORD
arrays, UI readers and one-byte packet builders. It checks 25 original
instruction sites and 11 CALL links, retaining the earlier executable and
19-operation report pins. [Portable evidence](../../../research/evidence/usb/fz30-external-control-values.json)
records all 13 configured values:

| Config section / opcode | Value and original UI label |
| --- | --- |
| `IRIS / 40` | `00` Auto; `01` Preset; `02` F2; `03` F4; `04` F8; `05` Close |
| `SHUTTER / 32` | `00` Normal; `01` Preset1; `02` Preset2; `03` Preset3 |
| `WHITE / 33` | `00` Normal; `01` Preset1; `02` Preset2 |

The parser at `0040a8f0` builds a path ending in `\Each\<handle>.txt`.
The supplied system configuration names handle FZ30. The three arrays used by
the UI are `004bf8dc`, `004bf980` and `004bfa24`; their native loader branches
parse the matching sections and selected values reach the packet builders'
single argument byte. This is a static interpretation of the retained model
configuration and original code, not an executed Windows startup or camera
operation. The preset names do not specify shutter timings or white-balance
temperatures; those meanings and all GM1/GM5 parameter compatibility remain
unresolved.

The read helper constructs a two-byte selector local, but passes argument count
**one** to the request wrapper. Thus `94` sends a selector ID, not a two-byte
memory address. The wrapper extracts only the low byte of its argument-count
parameter. The frame builder zero-fills unused payload, so the FZ30 one-byte
key command supplies zero in the next frame byte.

Newer-model key compatibility is now explicitly bounded by the
[native2a matrix](internals.md#external-key-ids-are-model-specific):
all256 IDs with actions00/A5 are checked on GM1, GM5 and GM1S up to the original
action-call boundary. The FZ30 Left ID00 and Wide ID07 are not registered on
those three models. UI names from this executable are not a drop-in control
mapping for the later cameras.

## Calibration flags: host workflow and native correspondence

Get Info reads six status words through selectors `A0–A5`. Reset and Set start
from the current six host status words and change checkbox-selected nibbles.
There are 23 mapped checkbox masks: four per word for `0110–0114` and three in
`0115`. Reset AND-clears the selected nibble; Set ORs it with `F`.

Each path writes six words through `34` with payload:

| Payload offset | Field |
| --- | --- |
| `f4–f5` | LE16 word index, `0110–0115` |
| `f6–f7` | LE16 modified value |
| `f8` | Area `20` |

The host then requests `37`, waits 200 ms and reads status again. Its `37`
helper passes four unspecified local-stack bytes. They must not be presented
as a canonical four-zero payload or meaningful control fields. The newer
firmware's separately mapped `37` path queues settings-save action 7.

The [native status suite](internals.md#tatsujin-status-queries-and-adjustment-shadow-words)
independently verifies all 256 `94` byte selectors on all three models. It
establishes eight aliases:

| Query selector | Area-`20` word index |
| --- | --- |
| `A0–A7` | `0110–0117`, respectively |

Actual original `34` RAM-write outputs are read back through both `94` and
`35`, with complete replies and source-page neighbors checked. The FZ30 host
uses the first six of these eight words. Shared offsets do not establish that
all 23 calibration names or nibble meanings remained unchanged across models.
No flag-reset packet, commit request or calibration procedure was run on hardware.

The separate newer opcode96 is now independently audited too: it takes a
16-bit selector and value, writes only09/A0–A7, echoes accepted values through36
and returns zero for refused selectors. High selector bytes are significant.
Actual96 outputs read back through94, including all eight adjustment-shadow
aliases. This is RAM mutation; no persistence is established. The retained
FZ30 host flag workflow above uses34 and37 instead.

`usage.pdf` pages 1–4 distinguishes PC flag management from automatic alignment
inside the camera. It explains that completed flags prevent alignment from
running again and that the camera sets completion after alignment. A calibration
menu item therefore need not correspond to a unique PC-issued USB opcode.

## Manual examples are not an implemented command inventory

`howto.pdf` page 4 describes selective LCD and EVF restore in a reused older
FZ1 menu example. The supplied FZ30 `submenu.txt` instead maps `File03` to full
EEPROM restore and `File04` to initialization-data writing. It contains no
separate LCD/EVF restore entries. Their absence in this menu is not proof that
all internal selective-transfer capability is absent; it means those example
items cannot establish FZ30 commands or GM1/GM5 support.

## Backup generator and its settings text

[The backup mapper](../../../research/scripts/usb/fz30_backup_workflow_map.py) checks the original
File01 menu binding, save form, five read calls, conversion loops and text
literals: 46 instruction sites and 33 CALL links.
[Portable evidence](../../../research/evidence/usb/fz30-backup-workflow.json) records these checks.
The Windows application and driver were not executed, and no backup file was
generated or read from a camera.

The normal backup path reads five 8,192-byte blocks through CDB `e5/3e`:

| Order | Area | Starting word offset | Read-view byte |
| --- | --- | --- | --- |
| 1 | `10` | `0000` | `00` |
| 2 | `20` | `0000` | `00` |
| 3 | `20` | `1000` | `00` |
| 4 | `20` | `2000` | `00` |
| 5 | `20` | `3000` | `00` |

These represent 40,960 settings bytes, matching the retained restore form's
block geometry. Before each read, the host queries `35/area20/word3de2` and
then forces that guard's result locally. The read worker writes a 31-byte CBW,
reads 8,192 data bytes and reads 13 status bytes. Its mapped body checks API
Booleans without validating CSW contents or requiring the returned data count
to equal the request. Its general host-side chunk cap is 32 KiB; that is not a
verified camera transfer limit or an arbitrary-address reader.

Read-view byte `00` is distinct from the restore writer's byte `02` and the
saved USB descriptor mode. The read worker also takes CDB bytes 9–10 from an
uninitialized local halfword; those bytes have no established canonical value.

The output has `Update Area` and `Adjust/Fix Area` section headings. The first
contains 4,096 words and the second 16,384 words. Both have 16 columns with `L`
plus a hexadecimal column index. Each row has an `H` address label, a space,
16 four-digit hexadecimal words separated by commas, a trailing comma and a
logical newline. The update section has 256 rows; the fixed section has 1,024.
The row number times 16, plus the column, gives the word index. The original
label formatter is `%.*x`; runtime letter case was not executed or assumed.

The raw read is interpreted as LE16 words. Each word's high byte is formatted
first with `%02x`, then its low byte: wire bytes `34 12` become text `1234`.
Each 8 KiB read therefore becomes 16 KiB of ASCII hex before serialization.
The host's temporary ASCII views overlap; the form serializes each block before
reading the next. These are PC buffer addresses, not camera addresses.

The source supplies output mode `w` and LF literals; physical Windows text-mode
newline translation remains unexecuted. The restore form's record handling is
now traced below. The `**` value in the restore constructors remains a form
argument, separate from these file headings. None of this proves a compatible
GM1/GM5 restore.

## Full restore and initialization-file workflow

[The static workflow mapper](../../../research/scripts/usb/fz30_restore_workflow_map.py) checks
53 original instruction sites,22 CALL links, four compiler method bindings and
the actual menu configuration. It resolves both menu actions to one form:

| Menu handler | Constructor pattern | Dialog selector | Wire-data path |
| --- | --- | --- | --- |
| `File03Click`, full EEPROM restore | `**` | `0` | Five bulk settings blocks |
| `File04Click`, initialization-data file | `**` | `1` | Same five-block path, another input-file dialog |

The constructor stores the pattern and dialog selector separately. The pattern
is a **constructor argument**, not a file-header byte sequence. These two menu
actions both pass `**`. Their data transfer is **CDB e5/selector3d**, separate
from the ordinary service3d page-upload namespace.

| Order | Area | Starting word offset | Bytes |
| --- | --- | --- | --- |
| 1 | `10` | `0000` | 8192 |
| 2 | `20` | `0000` | 8192 |
| 3 | `20` | `1000` | 8192 |
| 4 | `20` | `2000` | 8192 |
| 5 | `20` | `3000` | 8192 |

The first buffer is at host address004cbc94; the four remaining blocks come
from004cdc94 with the corresponding8192byte strides. The transfer covers
40,960 settings bytes in this historical format. Before every block the host
reads ordinary35, area20, word3de2. Its following guard forces the success bit
and zero error locally; that query's return does not enforce the displayed gate.

The helper at0040e528 chooses area10/20, sets CDB byte8 to2 and passes an8192byte
count to0040e638. CDB bytes4–5 are a LE16 word offset; bytes6–7 are a LE16 byte
count. Bytes9–10 come from an **uninitialized local halfword** in this routine,
outside its zeroed buffer. They must not be specified as zeros or an area field.
Byte11 is zero. The CBW builder emits signature USBC, tag bytes00/01/02/03,
8192data bytes, flags80, LUN0 and CDB length12. Flags80 is what the original
code supplies even for this OUT workflow; it has not been normalized here.

The program writes a31byte CBW, writes the data and reads13status bytes. The
original import thunks are resolved to Windows WriteFile and ReadFile. In the
mapped worker, the API Boolean is checked but the returned CSW contents are
not validated. The outer block wrapper discards that worker result and returns
zero on its normal paths; the caller's error branch cannot establish a completed
write from this return value. These are properties of the retained host code,
not observed camera failures.

The same compiled form contains a `*2` pattern branch: it writes11 fixed
area20 words through34, waits100ms per word, then requests37. The indices are
`0151,0171,0152,0172,0154,0157,0155,0159,0158,0156,015a`. Neither reviewed
File03 nor File04 constructor selects this branch. Its presence does not add
an implemented LCD/EVF restore entry to the supplied FZ30 menu.

[Portable host evidence](../../../research/evidence/usb/fz30-restore-workflow.json) links the
original-source checks to the separately audited
[bank-parser matrix](internals.md#e5-bank-fields-and-native-preparation).
The five matching newer vectors establish known field decoding only. Their
otherwise unspecified bytes are explicit test data, not captured or canonical
FZ30 packets. Windows was not executed, no camera was contacted, and complete
GM1/GM5 transfer, save completion and backup-format compatibility remain open.

## Restore records, numeric errors and incomplete files

[The parser mapper](../../../research/scripts/usb/fz30_restore_parser_map.py) checks 64 original
instruction sites, 47 CALL links, nine branches and 1,246 original listing
rows, with the embedded bank jump table kept separate from instructions.
[Portable evidence](../../../research/evidence/usb/fz30-restore-parser.json) pins the executable,
earlier backup/restore maps and the numeric run and independent audit.
The form, string helpers, file reader and exception route are static evidence;
only the isolated numeric leaf was executed.

The form's `FormActivate` is at `0040fc5c`. It opens input in mode `r` and
requests at most 254 bytes plus a terminator per file-read call. Each returned
fragment is processed separately. A record is selected only if its first
character is uppercase `H`; comparison is case sensitive. Other records,
including the two section headings and column labels, do not select an area.

For each selected record it deletes the first five characters without parsing
the printed row address. It then consumes 16 cells at one-based positions
`1,6,...,76` in the remaining string. Each cell requests two characters for
the high byte and two for the low byte; the low byte is converted and stored
first. Thus text `1234` becomes bytes `34 12`. Every fifth character is skipped,
so commas and the trailing separator are not validated. Remaining characters
after the cells are ignored by that record's cell loop.

Placement depends entirely on accepted record order: 256 records fill the
8 KiB update bank, followed by four groups of 256 records for the fixed banks.
Duplicate or out-of-order printed addresses do not redirect a write. Reading
stops after those 1,280 records; excess input is not required to reach EOF.

The substring helper clamps a two-character request to the available tail.
The form prefixes that substring with `x` and calls the original integer
converter at `00433300`. [The native probe](../../../research/scripts/usb/fz30_restore_numeric_probe.py)
and [independent auditor](../../../research/scripts/usb/fz30_restore_numeric_audit.py) cover all
65,793 zero-, one- and two-byte raw half-cell inputs: **3,026,139 original
instruction observations**, with 538,976,256 RAM/stack bytes independently
reconstructed and checked. Both hex letter cases are accepted; a one-digit
substring can succeed. An empty or non-hex substring produces a conversion
error. C-string NUL termination is covered too. Fixed cell positions still
apply; this does not mean arbitrary short rows are accepted.

The wrapper at `004242b8` checks that conversion status. A nonzero result
selects the conversion-exception constructor, then the original exception
raiser. Its runtime-slot initializer points to the actual `KERNEL32.DLL`
`RaiseException` import. This interrupts the normal parse-to-upload path;
earlier byte stores in the host buffers have no rollback in this form.
The full Windows exception handler, displayed error and subsequent UI state
were not executed.

**EOF does not enforce completeness.** A NULL read result, including EOF or
stream error, closes the file and selects the constructor's transfer pattern.
There is no check there that all five banks were filled. With `**`, an empty
file or one ending after a whole accepted record can therefore reach the five
bulk-write attempts using whatever remains in unfilled host-buffer positions.
The form has no explicit clearing of those global buffers; their contents
must not be assumed zero. The reviewed form also has no checksum, model,
version or printed-address validation. This is a source-code finding, not an
observed camera write or a recommendation to use incomplete files.

The numeric cases are host-software tests and are **not** added to the
camera-side USB catalog's 18 audits / 48,282 invocations. Physical Windows
text translation, complete file/exception execution and a successful newer
camera restore remain unverified.

Further newer-firmware work now covers special-write staging and the internal
completion handlers: 2,208 and 1,089 additional independently audited native
invocations, respectively. It establishes the RAM staging metadata, conditional
save-allocation gate and complete 13-byte status construction before transmit.
The static save producer creates a `USBMNT` message and broadcasts reason `18`
through a two-slot callback registry. A further 36-scenario / 228-invocation
native audit now joins original registration, the callback, queue-object
construction and received-event dispatch to the save-request boundary. The two
allocation pointers are explicit ABI fixtures; actual delivery, GM1's preceding
ACK return, persistent save and transmitted status remain unproved. See the
[completion and save boundaries](internals.md#completion-events-and-status-construction).
The subsequent [original-pool/local-queue study](internals.md#original-pools-allocation-and-local-event-delivery)
executes allocation, retry and 387 local event cycles, while exposing a 64-byte
startup pool-4 block versus the producer's 248-byte clear request. It stops
before that clear and uses the allocated pointer only as an opaque token in
the separate queue study. Runtime service setup and complete-message delivery
remain unresolved.
These newer-camera findings do not establish that the retained FZ30 host completes
a compatible restore; its mapped worker still does not validate CSW contents.

## Memory editor: ROM view, buffer writes and commit

[The editor mapper](../../../research/scripts/usb/fz30_memory_editor_map.py) checks 13 compiler
bindings, 48 instruction sites, 20 CALL links and 1,650 original listing rows.
[Portable evidence](../../../research/evidence/usb/fz30-memory-editor.json) pins the supplied menu,
executable and earlier operation map. `Edit01Click` constructs the memory
editor; both read windows use the same area/view routing function.

| Editor action | Ordinary service opcode | Arguments |
| --- | --- | --- |
| Read with Buffer selected, mode `1` | `35` | LE16 word index, area byte |
| Read with ROM selected, mode `0` | `38` | LE16 word index, area byte |
| Either window's Write button | `34` | LE16 word index, LE16 value, area byte |
| ROM Write button | `37` | Four unspecified helper-local stack bytes |

The area selectors choose `10` for Update and `20` for Adjust. Both windows
share the main area selection; conditional Spy reads use a separate area
selection and always call the buffer reader, `35`. The UI's upper index checks
are `0fff` for Update and `3fff` for Adjust: 4,096 and 16,384 **words**, or
8 KiB and 32 KiB. The read result and write value are 16 bits despite the
supplied submenu's description of editing per byte. The packet builders
retain the low 16 bits of the host index and value. These are settings-bank
indices, not arbitrary program addresses.

The ordinary Write handlers call `34`, then optionally refresh two Spy values
through `35`. They do not request `37`. The writer's result is overwritten
by a UI control getter without being tested in those handlers, so this UI
sequence alone cannot establish a successful write. An over-limit read index
also returns zero locally before any transport call; the displayed zero need
not have come from the camera.

`RomWriteButtonClick` instead checks that at least one window's address text
is nonempty, then invokes the shared `37` helper without passing an address or
word value. It also ignores that helper's result. The helper's four payload
bytes are not initialized by this routine; they must not be described as a
canonical four-zero request. Shared PC-side demo/ready/busy guards are
separate from camera-side USB entry conditions.

This identifies **buffer mutation followed by a separate settings-save
request** in the historical host. The independently mapped newer `37`
consumer selects deferred save action `7`; physical completion is still open.
The label ROM Write establishes neither a separate ROM chip nor an arbitrary
firmware programmer. The editor and its helpers were not executed, and the
retained FZ30 UI is not established as compatible with newer cameras.

## Destination buttons

[The destination mapper](../../../research/scripts/usb/fz30_destination_map.py) checks all nine
named region buttons, their confirmation/request/delay/key paths and the shared
request helper. The counted static run is
`work/goal-20261125/fz30-destination-map-3`; its
[portable evidence](../../../research/evidence/usb/fz30-destination-operations.json) records110
compiler bindings,52 instruction sites and38 direct CALL links. The first run
stopped because the JP button uses `xor edx,edx` for zero rather than a nonzero
immediate; its source/listings remain preserved.

| Original button | Command45 one-byte selector |
| --- | --- |
| US | `01` |
| EU | `02` |
| UK | `03` |
| JP | `00` |
| KR | `04` |
| AS | `05` |
| TW | `06` |
| CN | `07` |
| EG | `09` |

The confirmation helper must return6 before the command path runs. In the
non-demo path, helper `0040d540` builds class08/opcode45 with exactly one
argument byte. The caller does not check its result: it updates the UI, waits
2000ms, sends opcode2a with the single byte01, then closes the form. No separate
37 commit call appears in this reviewed direct button path.

This gives historical host intent for45. GM1/GM5/GM1S also copy **one** argument
byte, while **GX9 copies two**. The legacy consumers have additional settings,
mode and validation gates. The old frame builder zero-fills unused payload,
but the shared argument size does not establish that its selectors or resulting
destination action are compatible with the newer models. Windows, driver and physical destination
programming were not executed.

Remaining useful work includes complete Windows file/exception execution,
newer-model destination validation and completion,
calibration-field names, camera-action consumers, E5 data/status/save consumers,
and an actual newer DIAS model database. The manuals and retained program still
provide useful workflow constraints and packet evidence.

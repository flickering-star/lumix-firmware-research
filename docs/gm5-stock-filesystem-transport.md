# Stock filesystem transport after withdrawing the shared hook

The second LUT diagnostic froze ordinary card access. Its global directory
entry patch is withdrawn. [Temporary service-USB repair and accepted-EIR
rollback](gm5-lut-usb-recovery.md) restored the camera. These offline controls
investigate the original API and preserve its missing dependencies. They do not
justify another camera candidate yet.

The replacement path must preserve original startup initialization and shared
filesystem entries. The owner has explicitly requested avoiding changes to
code that runs at boot. Importer initialization and SD discovery belong to the
explicit LUT Library action. Earlier startup adapters remain historical
experiments; they are not approved templates for the replacement.

## Original client constructs its array descriptor

Two further offline captures use the exact accepted EIR executable images and
a four-record output buffer at unaligned `70045003`, with a null callback.
The high-level client accepts the raw caller buffer; its own marshaller invokes
`7bdc04f6` to construct the164-byte segmented descriptor. The caller must not
substitute a prebuilt descriptor for that raw pointer.

Private array-client2 stops at the constructor in1596 instructions. Actual
registers are D0=496, D1=0, A0=`70045003`, A1=`98e45d0c`. Array-client1 runs
to the subsequent cache boundary in2380 instructions. Its complete original
descriptor contains leading61, aligned384 and trailing51 bytes. The scratch
segments point to the native descriptor's own first/second64-byte areas; the
middle points to `70045040`. All164 bytes match the constructor layout,
and the guarded output buffer remains untouched before the request.

The first host postprocessor expected A0 in a watch event, but this backend's
watch format provides only D0/D1. It failed after the native execution had
already completed cleanly. Full constructor registers come from the second
capture. Array-client-audit1 checks identical initial CPU/memory/maps/image
hashes, the actual arguments and complete resulting descriptor without
reexecuting the first run. No descriptor/result is supplied by the host.
This establishes client-side array marshalling; peer delivery and file results
are still unfinished. The menu crash reported during this work is separate.

## Original client and native wait

`tools/gm5_lut_filesystem_transport_research.py` starts from the retained actual
Task8 warm snapshot at `work/gm5-lut-ram-test-startup-2/006-ram-startup`.
The current native secondary image is restored byte for byte to the first
diagnostic, whose directory worker retains its original prefix. No gateway,
RTOS, semaphore or message result is replaced. Mounted software fields and an
ordinary query are explicit inputs; physical mount/SD hardware are not run.

The native drive getter matters: its opaque handle is the `b0` view. An initial
API caller passed the internal `70` view and received ordinary errorC301 before
the gateway. That retained65-instruction control is not a transport success.
The revised caller obtains the handle through original getter `7bdbf7ab`.

The exact original command1a client then executes:

| Stage | Original entry |
| --- | --- |
| Directory request packer | `7bdbf6a7` |
| Common gateway | `7bdbff9e` |
| Request-buffer allocation | `7bdbfe28` |
| Per-caller slot claim | `7bdc01d4` |
| Task identity and priority capture | `7be02067`, `7be01f70` |
| Pointer marshalling | `7bdc05b8` |
| Cache metadata | `7bdc0a00` |
| Cache operation wrapper | `7bd4e4ea` |
| Original request queue post | `7bdbfe57` |
| Original reply wait | `7bdbfe77` |

No scratch-geometry pointers, preconstructed message or reply bytes are
supplied. The retained native initializer state supplies the buffer geometry.
The existing abstract cache-command model remains an explicit limitation;
physical cache/bus timing and CPU1 transfer are unproved.

On X9 Pro private storage, `gm5-lut-filesystem-transport-research-2` reaches
the cache-request boundary in1621 instructions. Run3 reaches the reply-wait
entry in7456 instructions, after the original queue post. Run4 executes that
wait and the original kernel's next selection, stopping before stack restore
in7760 instructions. All are free of memory faults and executable writes.
They are separate bounded controls from the same declared input, not one
complete cold boot or successful file operation.

## Following the original scheduler

`gm5-lut-filesystem-transport-follow-2` checks actual activation/saved frame
layout and executes the original two-MOVM restoration. Native scheduling picks
tasks23,25 and24, in that order. No next TCB, stack frame, ready state or reply
is inserted by the host. Their task executions total428,444 and259 instructions;
each restoration executes two instructions with register/full-dump checks.

Task24 reaches an unmapped read of address4 at `7be071f3`. That original code
is walking a software object chain. The retained warm state has not initialized
the required dependency. The fault is retained, never resumed or converted to
a successful return. Full native startup/transport remains incomplete; this
boundary does not explain the camera's SD freeze by itself.

`gm5-lut-filesystem-transport-follow-1` is the earlier single-switch control,
which follows only task23. Its successful output is retained separately.

## Original directory callback

The stock worker `7bdbdc49` already supports a callback. Its query includes a
path, option/count halfwords, a required zero word, callback pointer and user
context. Original iterators call converter `7bdc9547`, then callback bridge
`7bdc178e`. That bridge uses ordinary queued transport (`7bdc1863`), so callback
delivery is an additional dependency, not a direct function call to assume.

`tools/gm5_stock_directory_callback_probe.py` executes the original worker on
the natively constructed CPU1 filesystem context1019, selected explicitly as a
bounded API fixture. Mounted state and card sectors are declared inputs. Only
SD-sector transfer is replaced; original locks, directory walk and conversion
are unchanged. The global directory hook is absent.

The first FAT32 query used path `\` and returnedA508 after16650 instructions,
with no callback. The next uses the explicit directory pattern `\*.*` and
reaches the original callback bridge after15999 instructions. Its actual124-byte
record contains:

- Short name `IDENTI~1.CUB` and path field `\IDENTI~1.CUB`.
- File size123 and attributes32.
- Original user context `70044000` in the callback envelope.

The input directory includes VFAT long name `IDENTITY.CUBE`, but this record
contains the short alias. Therefore complete logical-name/type discovery is
still unresolved. Do not claim that the callback already lists the requested
Cube filenames. The original callback transport has not executed in these
controls, and no camera import, exFAT callback or image rendering is proved.

This path can potentially supply the importer without a global filesystem
entry patch, but that remains an implementation direction until normal
transport, callback delivery, naming and cleanup are verified together.

## Bounded array return and filename limitations

The worker also accepts an output-array representation with a null callback.
The probe now calls original segmented-buffer preparation `7bdc04f6`, the
unchanged worker, copyback `7bdc07c9`, and cursor release `7bdbddaf`. Its
unaligned caller buffer exercises the native split into leading scratch,
aligned middle and trailing scratch segments. No segment descriptor, cursor or
result bytes are supplied by the host.

The exFAT bulk iterator additionally requires the mounted cluster-byte-size
field at volume+36. The earlier fixture left this zero and returnedA301. A
subsequent explicit one-sector/512-byte mounted-state input reaches the callback
bridge in21121 instructions. This corrects an incomplete virtual mount fixture;
it is not a physical mount test. Its actual callback envelope is `98e41dcc`,
whose user-context word is `70044000`. The first host summary read the FAT
envelope address instead and reported zero for that word; the retained native
snapshot contains the correct value.

Independent `gm5-stock-directory-array-audit-1` on the private SSD audits four
executions/121127 instructions, including two negative filename/count controls:

| Virtual input | Observed original return |
| --- | --- |
| FAT32, one VFAT Cube, `\*.CUBE`, limit1 | Success, count1, alias `IDENTI~1.CUB` |
| exFAT, one `SWAP.VLT`, `\*.VLT`, limit1 | Success, count1, `SWAP.VLT` |
| FAT32 mixed entries, `\*.CUBE`, limit4 | Success, count2: Cube alias and a plain `BARE.CUB` |
| exFAT mixed entries, `\*.*`, limit4 | A508/count0, while the output buffer contains `SWAP.VLT` and `IMAGE.JPG`; `ID.CUBE` is skipped |

All four release their native directory cursor and restore semaphore1007,
100b and100d counts to1. Output guards, the caller ABI and the unchanged
filesystem code are checked independently. Only the declared virtual sector
transfer differs in the private emulator secondary image.

These results rule out using this short-name query unchanged as the promised
compatible-file list. A four-character extension is not handled as an exact
logical `.CUBE` test in these fixtures. An end/error result can also leave
partial buffer contents without publishing their count. Neither behavior is
silently normalized to importer success. Exact logical naming and the complete
request/reply path remain open.

## Original callback submission from CPU0

`tools/gm5_stock_callback_transport_probe.py` asks the original bridge to send
an existing ROM no-op callback to CPU1, using the exact accepted EIR images and
the retained actual Task8 stack. No ROM code is replaced. The probe returnsB001
after62 instructions, before posting a request or calling the no-op.

The native allocation helper indexes its free-message queue table by the
current CPU, not simply by the requested destination. Original table
`7be37328` contains CPU0=0 and CPU1=1005; the post table `7be37260` likewise has
CPU0=0 and CPU1=900d. The observed CPU0 allocation therefore has no configured
queue. This existing callback submission path is not a demonstrated substitute
for a new CPU0-to-CPU1 worker. It does not show that all cross-CPU execution or
filesystem request mechanisms are unavailable.

## Missing native kernel prerequisite

The Task24 address4 fault above has a specific missing software prerequisite
in the retained fixture. Original `7be071bc` consumes the deferred-request list
at `98e3cdc8`. The original initializer `7be06eea`, called by normal startup at
`7be0317d`, links its head to itself. The bounded RTOS fixture omitted this
initializer and retained an all-zero head. The native CPU0 configuration has
one eight-byte slot.

`gm5-lut-filesystem-transport-research-5` first verifies that this list is still
uninitialized, then executes that unchanged initializer in18 instructions.
Run6 includes it before repeating the original request and wait, reaching the
next native stack restore in7778 instructions. Both executable images in these
new controls are the exact accepted EIR baseline, including original startup
and filesystem code. The warm RAM history still comes from the earlier fixture;
this alternative-image API control is not a new cold boot.

`gm5-lut-filesystem-transport-follow-3` follows the original choices23,25,24.
Their executions take428,444 and766 instructions, with six original MOVM frame
restoration instructions. Task24 now reaches the next native switch without a
fault. The next boundary is an unreviewed idle frame. No list pointer, next
task, reply or frame is supplied by the host, and the earlier faulted execution
is never resumed. CPU1 transport and full startup remain incomplete.

The small [C storage reconstruction](../research/decompiled/gm5_kernel_deferred_list.c)
describes this initializer. Its CPU/config lookup is external to the C model;
`gm5-deferred-list-audit-4` compares the real one-slot native result with
compiled C, all21 retained storage regions and the exact three-word native
CALL scratch. The caller ABI is preserved. Three earlier host-auditor attempts
used the source's entry registers, an incorrect CALL scratch extent, then the
wrong A-register save order; they are retained. No native execution was changed
or repeated to repair those host comparisons. Multi-slot configurations and
interrupt timing remain outside that equivalence check.

## Original CPU1 initialization boundary

`tools/gm5_cpu1_kernel_startup_probe.py` continues the software-prerequisite
investigation from the original inactive peer-context/lock-owner prefix.
Original peer startup `7be04025` calls common kernel initializer `7be0314b`.
Both executable images again remain exactly the accepted EIR baseline. CPU1
selection is an explicit serial fixture input; the actual peer handshake and
simultaneous processors are not modeled.

Run1 stops after16261 instructions at an unmapped write to `98e37cc0`, inside
original fixed-pool construction. CPU1's original configuration `7be41d9c+164`
points at descriptor table `7be70aa0`. Seven shared pools900a..9010 require
19584 bytes of backing RAM absent from the earlier bounded fixture. Their
block counts, payload width128 and eight metadata bytes per block come from
that table and the original constructor. Two other pools use the original
allocator; their addresses are not supplied by the host.

Run2 declares only those seven missing RAM ranges, initially zero as an explicit
BSS/storage fixture contract. Original constructors create their links. It
starts again from the unfaulted source and reaches22771 instructions before an
unmapped halfword read of controller word `8950` at `7be03e4f`. The initializer
performs a peer-interrupt read/modify/write there. No ready value, IRQ or
successful return is fabricated. Neither run completes common initialization,
delivers the filesystem request or proves cold boot. These remaining hardware
and peer-state dependencies are part of the next transport work.

Subsequent [two-context kernel execution](gm5-dual-kernel-emulation.md) now
constructs both original object sets, passes the native software barrier and
restores the first tasks selected by both schedulers. Original task startup
still reaches explicit hardware boundaries before filesystem service readiness.
This improves the emulator prerequisites; it is not a new camera crash cause
or completed filesystem request/reply proof.

## Packaging preservation guard

`tools/gm5_lut_entry_isolation.py` compares exact candidate bytes with the
accepted EIR reference for the main/secondary first erase sectors, original
Task8 initializer/call site, and shared filesystem/iterator/transport interval.
The package tool runs it before admitting a diagnostic. The accepted reference
passes; the first LUT diagnostic is refused for its startup hook, and the
withdrawn second diagnostic differs in both startup and filesystem intervals.
The exact withdrawn executable pair also retains its independent hard refusal.

This is a guard over identified ranges, not proof of complete boot reachability
or permission to install a candidate. The next importer needs initialization
through the explicit Library action and current transport evidence; historical
startup-adapter proofs cannot satisfy that requirement. No new firmware
candidate is prepared by these tools.

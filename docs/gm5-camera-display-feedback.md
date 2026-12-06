# GM5 camera display feedback and aspect correction

The later [captured display-geometry trace](gm5-captured-display-geometry.md)
uses six historical camera captures to establish native16:9,640×480
coordinates. It reproduces the stored4:3 window and computes640×316 for65:24.
It also connects the captured kind1 source to native format5/controller
group`16e`. The correction below still needs actual source integration and
physical confirmation.

The original camera-window consumer loses 65:24 after accepting the new window:
with capture size `011b`, it stores aspect `0100` (4:3) for ratio 4160:1536. The
original publisher/receiver carries that value back to the main program,
which replaces its current display aspect with 4:3 despite 65:24 being selected.
A 62-byte research correction preserves `0500` through the same native chain.

This establishes a metadata propagation error and a bounded correction. It
does not yet prove that this error causes the reported physical stretch, or
that live-view/playback pixels and LCD proportions are repaired. No new
camera access or installable firmware is produced. The withdrawn 23-cell
candidate remains withdrawn; its boot failure is still unresolved.

## Camera initialization adds the missing callbacks

The earlier [display-interface pass](gm5-display-interfaces.md) inspected the
registry after display-library startup. It contained only callback slot 0 in
each wrapper. The library primary callback ignores window-change event 3.
That was an incomplete camera initialization state.

`tools/gm5_camera_display_registration.py` now starts from the retained native
state before display-object startup and executes original camera initializer
`7bd67403` through `7bd674da`, in 138,970 instructions. The original object
factory and registry APIs run. The prefix stops before the remaining camera
setup, without supplying any callback pointer or registration result.

| Wrapper | Slot 0, already known | Slot 1, added by camera initialization |
| --- | --- | --- |
| `703b7220` | `7bd80ec8` | `7bd688ca` |
| `703b72cc` | `7bd81160` | `7bd6893c` |

The camera also registers device callbacks `7bd688b2` and `7bd68939`.
Primary callback `7bd688ca` accepts event 3, gets the actual stored window and
ratio, divides the signed vertical origin by 2, and calls
`7bd683fa`→`7bd9c88d`. The latter stores six words at `7040b590` and marks byte
`7040b4ee` dirty. The original library callback still runs first and ignores
event 3; the newly registered camera callback then handles it.

Separate bounded calls use the exact windows produced by the earlier native
presentation cases. The old case provides `[0,0,640,480,16,9]`; the new case
provides `[0,82,640,316,4160,1536]`. Original publication executes both registered
callbacks and stores `[0,41,640,316,4160,1536]` for the new case. Neither callback
pointer nor desired output is supplied. These inputs originate in the earlier
bounded renderer experiments, not a newly measured physical camera mode.

Receipt: `gm5-camera-display-registration-1/summary.json`. The two callback
calls take 2,383 and 2,379 instructions. Full camera initialization, concurrent
scheduling and active physical mode ownership remain unproven.

## Where 65:24 becomes 4:3

Original `7bd9c47f` consumes the dirty flag and calls `7bd9c586`. The latter
copies the window to `7040c4d0`, doubles the stored vertical origin back to 82,
and calls `7bd9ce03` with the ratio pair at `7040b5a0`.

That inference routine first tries the capture aspect from `7040bcd2 & 0f00`,
then ratios `0100`, `0200`, `0300`, `0400`. It compares low 32-bit products and
falls back to the capture aspect when none match. The retained coherent
aspect-apply state has capture size `011b` even after the requested preview
size becomes `0510`. Thus 4160:1536 matches none of the four stock ratios and
falls back to `0100`. The result goes to `7040c4e0`.

`tools/gm5_xpan_camera_plane_ratio.py` serially transfers the exact callback
record into that coherent metadata state. This joins actual native records
from two bounded executions; it is not a claim of concurrent camera execution.
`tools/gm5_camera_plane_consumer.py` then resumes each clean prefix through
the original consumer's return without adding pointers, dimensions, return
values, zoom results or hardware behavior.

The proposed entry shim recognizes positive 16-bit dimensions with
`width * 24 == height * 65`, returning `0500` through the original 96-byte caller
frame. Other inputs replay the original entry instructions and continue at
`7bd9ce0a`. The stock result is unchanged. Both complete consumers return
without faults; the new window remains `[0,82,640,316]`. Native device dimensions
remain 640×480 and derived bounds remain `[0,82,640,398]` in both new cases.
The correction changes the inferred aspect, not these window coordinates.

## The incorrect aspect reaches the main program

`tools/gm5_camera_window_publication.py` continues the returned consumers:

1. Original `7bc7d65c` publishes the changed 64-byte block from `7040c4c8` into
   `70304438`, setting pending mask `0100`.
2. Original `7bc7d776` receives it into the real main state at `701a85b4` and
   clears the consumed mask. Its aspect halfword is at `701a85cc`.
3. Original `401e97b0` consumes the populated dimensions and aspect, updates
   current display aspect `701ad8a8` and executes the native refresh chain.

These are serialized original calls, without a modeled notification delivery
or injected API success. All four calls finish in 73,150 instructions each.
The selected aspect at `701ad60e` remains `0500` throughout.

| Native input case | Existing current display aspect | Corrected current display aspect |
| --- | --- | --- |
| Stock control with 16:9 ratio metadata | `0300` | `0300` |
| New 4160:1536 ratio metadata | `0100` | `0500` |

Thus the incorrect fallback is observable beyond its local helper. The trace
still supplies no image pixels and does not establish physical LCD scaling.
Receipts: `gm5-xpan-camera-plane-ratio-1`, `gm5-camera-plane-consumer-1` and
`gm5-camera-window-publication-1`.

## Component placement and controls

`research/gm5_xpan_camera_plane_ratio.S` is 62 bytes/24 decoded instructions.
`tools/gm5_xpan_camera_ratio_component.py` links it at `40798e00`, in erased
space inside the existing display application-module envelope, and records
the seven-byte entry change at `7bd9ce03`. No original body is relocated. The
only module-byte difference from the tested RAM placement is the final external
JMP displacement. Two native calls also execute the intended ROM-address
placement:279 instructions total, matching the earlier stock/new results.

The tool writes the module and a two-range delta manifest only. It produces
no complete program image or BIN/AHX, and explicitly sets
`firmware_package_allowed:false` and `ready_for_camera_test:false`. Startup,
LUT restoration and saved LUT banks are outside both edits. The exact retained
display components are pinned:

| Component | SHA256 |
| --- | --- |
| Main | `f63840ec12048942c6f050ef42a483e7833b72e7df83cbf5d140a1a9577fac64` |
| Secondary | `afaedfca1577769e40187fa599077dbabcc4ed398d42d8d2828ef95458b927a4` |

`tools/gm5_camera_ratio_controls.py` batches 130 native calls across 65 input
sets: five capture-aspect classes, four stock ratios, three new JPEG sizes,
65:24, zeros, a near-match, high words and multiplication-overflow inputs.
All positive 16-bit 65:24 cases return `0500`; every other result matches the
existing helper. Caller registers, input buffers, settings and guards remain
unchanged. The batch takes 25,433 instructions; it is not rerun for the C audit.
Receipts: `gm5-camera-ratio-controls-1` and `gm5-xpan-camera-ratio-component-1`.

## Source recovery and reviewed C

`tools/gm5_camera_display_source.py` recovers 127 original routines/views,
including the camera callbacks, window publisher/receiver and main consumer.
Five entries were absent from the older broad export. The 80-entry first batch
is reused byte-for-byte;47 entries are exported separately. An audit checks
all 5,580 instruction rows and C-file hashes. All 127 emit C, with 59 warning-text
files and no explicit bad-stack-base, bad-data or unimplemented-operation
flags. A separate input audit confirms all 5,580 rows match the actual input
images in the registration, existing inference and existing publication states.
It reuses those inputs without native reruns. This remains provisional
automatic pseudocode.

The source pass also corrects the earlier truncated event dispatcher
`7bd7d16e`: it validates the range `0201..0231`, subtracts `0201`, and follows all
49 table entries at `7be2e2e4`. Its 133 recovered instructions now include the
case bodies. Event `0209` reaches `7bd8065d` only when byte 5 of its pointed payload
equals 1. That separate routine infers aspect from widths 1440/1620/1920/1080,
defaulting to 4:3. It remains a source lead; the current work does not establish
that event's physical image ownership or change that routine.

Reviewed `research/decompiled/gm5_camera_aspect.{c,h}` transcribes `7bd9ce03`
with the ratio decoder as an explicit imported dependency. The research 65:24
wrapper is separate. ASan/UBSan compiled C matches all 130 retained native
results without new native execution. The first C control used the wrong
raw `0500` lookup assumption. Original `7bd734fd` still sends that raw value to
`7bd72014`, whose default pair is 2048:1536; the accepted second audit uses
that original fallback. Full size `0510` is a different decoder input.

An earlier static note also searched the wrong entry `7bd9cdbf`, which is the
last byte of a preceding RET. The real maximum-dimensions helper begins at
`7bd9cdc0` and has an original caller. That earlier lack-of-callers observation
does not establish that the real helper is unused. It is not changed here.

Canonical receipts: `gm5-camera-display-source-2`,
`gm5-camera-display-c-{1,2}/export`, `gm5-camera-display-c-audit-2` and
`gm5-camera-aspect-c-audit-2`. This adds no USB protocol coverage and does not
complete the full firmware C reconstruction.

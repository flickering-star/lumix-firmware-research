# GM5 native display interfaces and C export

The library-initialized native registry identifies both actual display interfaces,
their53 method entries and their registered callbacks. A private C export
covers195 routines and entry views, including58 entries absent from the older
29,236-entry broad export. This improves source navigation and ABI information;
it does not complete firmware decompilation or establish C equivalence.

## Interfaces from actual native objects

The retained successful presentation state has wrappers`703b7220` and
`703b72cc`. Both point to original17-method table`7be2e5bc`. Their inner objects
are`70406ab4` and`70406c4c`, using original36-method table`7be2e600`.
Every instruction of the53 collected methods matches the actual program image
loaded in that native state. The method tables are bounded separately;
the next bytes after the second table are pathname data.

The previous broad C export included only one of these53 method entry points.
That export followed direct calls and did not discover the other52 through
these interface tables. These are display interfaces, not additional USB
commands or USB-coverage evidence.

`tools/gm5_display_routes.py` collects their original control flow, the main
presentation/fit APIs, AVIO source/frame APIs, window publishers and direct
dependencies. Native registered callback pairs also supply entry points:

| Wrapper | Active callback | Original event gate |
| --- | --- | --- |
| `703b7220` | `7bd80ec8` | Only event1 calls`7bd80c40`; other events return. |
| `703b72cc` | `7bd81160` | Event1; additionally checks the wrapper/device state before calling`7bd80ed8`. |

Original window publisher`7bd871da` emits event3 when its stored window or
ratio changes. The primary callback in this earlier library-initialized state
ignores that event. The later [camera-initialization trace](gm5-camera-display-feedback.md)
adds slot1 callbacks`7bd688ca`/`7bd6893c`; the primary camera callback accepts
event3 and updates camera image settings. It also exposes and corrects a
65:24-to-4:3 fallback through the main program's display-aspect state. Physical
mode ownership, pixels and LCD scaling remain unproven.

## Shared native entries and stack metadata

Device method`7bd88218` saves registers and allocates local storage, then falls
through into`7bd8821d`. Other original callers enter`7bd8821d` directly with
an already allocated44-byte frame. Treating both as disjoint function entries
had truncated the virtual method to its first two instructions.

The collector now preserves the shared body in both entry views. Ghidra exports
overlapping views in separate projects, because one project cannot assign the
same original bytes to both function bodies. The first export has168 entries;
the second has17. A later10-entry delta adds the registered callbacks and
source-conversion dependencies. All185 earlier function records were compared
and reused unchanged for that delta.

The source collector also tracks entry-relative SP across explicit MOVM saves,
ADD/SUB allocation and original control-flow edges. Optional
`stack_argument_offsets` feed the generic exporter, avoiding the earlier raw
SP-offset scan's confusion between internally allocated locals and caller
arguments. Dynamic/ambiguous SP remains explicit. Indirect SP aliases, complete
types and register effects across opaque calls are not proven. Direct CALL
frame-byte candidates retain their original locations; their enclosing caller
ownership is not assumed merely from a byte match.

## Export audit and limits

`tools/gm5_display_c_audit.py` checks the original image pins, complete source
records, every exported instruction byte/length and every generated C-file
hash. It audits14,856 instruction rows across the195 routines/views; shared
bytes can occur in more than one entry view. No native CPU case is reexecuted
for this audit.

All195 entries emit C with no export failures, bad-data flags or explicit
unimplemented-operation flags.105 files carry warning text, including inlining
annotations. Three retain bad-stack-base flags:
`40378b6a`,`7bd2bc55` and`7bd88f9e`. Those bodies remain provisional. Successful
emission and matching instruction bytes do not make the C buildable firmware
or establish its semantics. Full firmware C, indirect calls, active physical
live-view ownership and the reported65:24 stretch remain unfinished.

Private receipts:`gm5-display-route-source-3/4`,
`gm5-display-c-1/part-0/export`,`gm5-display-c-1/part-1/export`,
`gm5-display-c-2/export` and`gm5-display-c-audit-1`.
Source attempt1 exposed the truncated shared entry; attempt2 corrected that
split but lacked some external caller-frame observations. The accepted third
source pass adds those observations. A host Python3.9 compatibility error in
that pass was corrected before its output directory was created. No firmware,
camera, card or GitHub write occurred.

The [native device-source trace](gm5-native-picture-plane.md#native-device-source-conversion)
separately executes the relevant original conversion methods. It establishes
their bounded metadata behavior, rather than relying on the automatic C.

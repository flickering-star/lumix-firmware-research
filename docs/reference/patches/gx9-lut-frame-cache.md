# GX9 native LUT cache ownership

The private baked22/plugin8 candidate removes one authored write to the native
table-cache ID. This addresses unnecessary interference with the original
loader; the intermittent black frame is not yet confirmed fixed.

Both forms contain the same shared32,224-byte LUT image. Baked uses internal
B: storage; plugin uses SD. (`GX9V15.PLG` ABI is unchanged; updater 0.2.22
moved the resident loader hook from `0x03f78e2c` to `0x03f78ed6` after
`PMIC_INIT` so `GX9V15.PLG` actually loads on normal boot.) PRESET
keeps seven columns and CUSTOM its native layout. Original Photo Style apply,
save countdowns, native Reset, memory reservations and binding sites remain.

## Native reload contract

Original0403e87e compares a dynamic row7 request's eight-byte stamp at+0xb70
against the selected channel's cached stamp at06359738. Comparator0423c628
checks bytes0..2 and halfwords4/6. A difference copies the new stamp and sets
the reload flag even when the native cached table ID is already7.

The adapter already includes its publication epoch in that compared field.
The epoch advances on every snapshot publication, including reloading an
unchanged file generation. The native loader therefore detects publication
changes without the adapter first writing78, its empty-cache sentinel, to
05ece76c. That authored write occurred before native control/staging began.
It is removed. Both cache pointers are now const/volatile in the adapter;
only the original loader updates those native records.

The original bank stager04046828 copies the input halfwords synchronously
into native channel storage. The patch still builds its expanded729-node
table in the original request, leases an immutable packed payload while
reading it, and calls the original parent. This change adds no extra buffer,
pixel processing, task, allocator, native routine or dispatch binding.

The owner describes an intermittent black screen lasting about a quarter
second during Quick Menu switching. A zeroed/partially overwritten table and
a display transition remain possible explanations. Removing the redundant
shared write is a source-level correction, not proof of that symptom's cause.

[Source](../../../research/code/patches/gx9-luts/gx9_lut_core.c) ·
[native/source/package identities](../../../research/evidence/gx9-native-LUT-cache-ownership.json).
Compilation, static native-code comparison, placement/binding checks and host
container coding were performed. Tests, target/C/emulator execution and
camera/card access were skipped. Final desktop integration remains pending.

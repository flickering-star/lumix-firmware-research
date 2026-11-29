# GM1S LUT backing overwritten after recording

On November29 the owner reported that LUT colors disappeared after video
recording stopped, and connected the GM1S in that failed state. Read-only USB
captures confirm that the Library's saved controller pointer is still
`b8600220`, while the root and controller memory are overwritten. Installed
reader/painter pages match the preceding Library-correction build. No camera
memory, firmware, SD card or policy was written during diagnosis.

The failed backing uses the released GM5 general-manager design, ported to
GM1S API addresses. It requests128KiB, which the native manager rounds to a
2MiB block. The captured software record still claims bus
`18600000..18800000`, owner `b8600000`, active1, kind0, identifier`0802`.
The LUT subpool exposes the first128KiB at`b8600000..b8620000`.

This is the same address and ownership failure pattern observed in the older
[GM1 backing incident](gm1-lut-backing-overwrite.md). Reusing matching native
allocator calls did not establish physical isolation from GM1S recording.
The existing GM1 pool10 repair should have informed this port before handing
off another general-manager-backed build.

The complete failed128KiB capture has SHA-256
`e38cbf3be3131ed4189ce6a7343427e999056d93b4f167bc3985ec2922fe4390`.
Its root starts`000001e0000081c0`, rather than the expected allocation record
and`LPH1` header. An earlier GM1S capture has intact headers at this address;
the first three overlapping pages differ at1012,1018 and1021 byte positions.
Those are separate captures across a firmware update/restart, not an atomic
before/after recording trace. The writing routine or DMA engine is not yet
identified. A still-live software owner record did not protect these bytes.

## Replacement

The new component uses the ownership implementation of the existing
[GM1 pool10 repair](gm1-lut-pool10-relocation.md), with GM1S's own independently
recovered and physically read bindings:

| Field | GM1S native value |
| --- | --- |
| Pool getter | `7bd77312`, index10 |
| Original index10 case | `7bd7737d` |
| Pool10 descriptor | `70383e34` |
| Pool10 bus arena | `13200000..13400000`,2MiB |
| Ordinary image/video pool1 | `13400000..18600000` |
| Pool vtable / child vtable | `7be242d0` / `7be24320` |
| Retained child request |128KiB through the original allocation vtable |

GM1's pool10 starts at`13000000`; copying that address into GM1S would be
wrong. The replacement requests an actual native child and retains its real
descriptor/parent reference. A native subpool inside that child holds the
existing ten-cell runtime. It can fail normally when capacity is unavailable.
It makes no general-manager reservation and claims no fixed empty RAM hole.

The934-byte replacement occupies existing authored program padding at
`40798000`. The failed authored backing body at`40790000` is erased except
for its three stable public entry relays. The address-span helper and five
existing UI/processing pointer checks now admit the GM1S pool10 arena and
reject the retired retained-storage range. Temporary file buffers keep their
original image-pool path. No original boot, startup, video or allocator body
is relocated or edited by this correction. Saved LUT banks, their format,
ten opacity values, calibration and the GM1/GM5 patch targets are unchanged.

The new main component SHA-256 is
`b3fccad779a98fcee66f73e75d30ab2ad1157f126f8313d2a29ef6b13bb6991a`.
The [builder](../tools/gm1s_lut_pool10_backing.py) pins the original GM1S image,
the live pool descriptors, previous target and exact authored preimages.
Desktop assets retain inverse deltas for both preceding GM1S targets, allowing
their completed backups to be recognized. On November 29 the owner confirmed
that the GM1S patch works, including preparation/installation through macOS AHX
and Windows UPD, and that the one-click WinUSB setup works. This is owner
acceptance of the replacement; it is not an allocation readback or exhaustive
recording-mode/long-duration result. New emulator, GUI and unit tests were
skipped at the owner's request. See the [owner receipt](../evidence/owner-feedback-2026-11-29.json).

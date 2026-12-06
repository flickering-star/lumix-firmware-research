# GM1S versus GM1 firmware layout

The retained GM1S firmware is **a different build with a different main/GUI
boundary and initialized RAM layout**. It shares the broad GM1 architecture,
secondary-program location and some binary data, but it is not a GM1 image
with a changed model name. Existing GM1 offsets and patches cannot be applied
by adding a GM1S model alias.

This comparison uses the physically read GM1S prefix and the decoded official
GM1 1.1 components. It does not use an official GM1S update container. Evidence:
[portable comparison report](../evidence/gm1s-gm1-layout-comparison.json) and
[offline verifier](../tools/gm1s_firmware_compare.py).

## Capture coverage

The later owner-authorized resume completed the entire requested window on
2026-11-24: **33,554,432 bytes**, `0x40000000..0x42000000`, in
`work/goal-20261124/gm1s-nor-read-20261124-resume-1/nor-window.bin`.
All **32,768 saved responses** were independently revalidated against every
dump byte. Its SHA-256 is
`31a976014477704164844ccb9618bf5e920f50a0cc250ecf824ca9189d5f3230`.
The reader reports success and zero camera RAM/flash writes. The original
partial capture remains byte-identical. The pinned comparison and table below
have not yet been extended to analyze the newly captured tail.

The original comparison's GM1S dump contains **30,944,256 bytes**, covering
`0x40000000..0x41d82c00` (end exclusive), of the requested 32 MiB window.
All **30,219 saved 1 KiB responses** were checked again for protocol integrity,
ordered addresses and equality to every dump byte. The terminal report records
`complete: false` and `Prepare USB direction failed (libusb -1)`. No camera was
contacted or capture resumed for this comparison.

Its SHA-256 is
`21020554919ed257e7791a8719fca574987f2bc449025f25129f0c48732f8ca7`.
The captured body's native revision halfwords were `0106`; this is not an
assertion that its consumer version matches GM1 1.1. The requested address
window does not independently measure physical flash or RAM capacity.

## Flash regions and components

All addresses below use the `0x40000000` read mapping; ends are exclusive.

| Region | GM1 1.1 | Retained GM1S | Comparison |
| --- | --- | --- | --- |
| Main program window | `0x40000000..0x40900000`, 9 MiB | `0x40000000..0x40800000`, 8 MiB | Different bytes and boundary. |
| GUI/font resource window | `0x40900000..0x41400000`, 11 MiB | `0x40800000..0x41400000`, 12 MiB | Different bytes; GM1S begins 1 MiB earlier. |
| Secondary MN103 program | `0x41400000..0x41760000`, `0x360000` bytes | Same source bounds and runtime destination `0x7bc00000` | Complete regions differ. |
| ARM program | Starts `0x41760000`; official component is `0x340000` bytes | ARM vectors at the same start; the corresponding `0x340000`-byte window is captured | Window differs; GM1S component's exact end is not independently established. |
| `other` data | `0x41b40000..0x41ec0000`, `0x380000` bytes | Original comparison covers `0x41b40000..0x41d82c00`; remaining bytes are now captured | All `0x242c00` compared bytes match GM1; tail not yet compared. |
| EEP/settings component | `0x41fa0000..0x42000000`, `0x60000` bytes | Now captured; outside the original comparison | No comparison or GM1S boundary verification yet. |

GM1 region names and component sizes come from its official directory, whose
CRC and component fields are checked by the verifier. GM1S main/GUI windows
come from observed native references, not an invented GM1S directory:

- GM1 instruction `0x402504d6` loads font/resource base `0x40900000`.
  GM1S instruction `0x40238927` loads `0x40800000`. Both locations begin with
  the `FDL Font` header.
- The secondary-copy tail at GM1 `0x400511d6..0x4005121d` and GM1S
  `0x4001e8c6..0x4001e90d` is byte-identical (71 bytes). Both explicitly copy
  from `0x41400000` through `0x41760000` to the secondary runtime mapping.
- The first 56 reset bytes match, including the branch to `0x7bc00000`.
  That common bootstrap does not make the programs interchangeable.

The differing complete GM1S windows have these SHA-256 values:

| Window | GM1S SHA-256 |
| --- | --- |
| Main, 8 MiB | `9a1f48eca292853c8609e6ba87bffcc60602addc4be3e12a6d735818caede6db` |
| GUI/font, 12 MiB | `4915c1954be23adde7dce0f44cfbac63e2fd635aeead1e3568171215204fca07` |
| Secondary, `0x360000` bytes | `de60c0409034acb0a5f6672c63301fc6a3a89aec2ae48503f59efd6eb6b057a4` |
| ARM comparison window, `0x340000` bytes | `61132d7d5109cae9f564a97eef23f9b4148bc651102886889724fcee5e0282ec` |

## Initialized RAM also differs

The early copy instructions at `0x4000018f` have the same structure but
different native source bounds:

| Property | GM1 1.1 | GM1S |
| --- | --- | --- |
| Initialized data in flash | `0x405a3884..0x405ab54c` | `0x40629e74..0x406318b0` |
| Copy length | `0x7cc8` bytes | `0x7a3c` bytes |
| Destination start | `0x70000000` | `0x70000000` |
| Destination end | `0x70007cc8` | `0x70007a3c` |

Function locations have moved too: the reviewed secondary-copy/setup routine
begins at GM1 `0x400510dd`, versus GM1S `0x4001e7cd`. These observations
establish different compiled code and initialized data placement. They do not
measure total RAM, prove an identical MMU map, or locate every GM1S service
field. The old GM1 guard pages do not match GM1S. A later model-specific trace
located the policy initializer at `0x40692634`, copied to RAM `0x70a4ebc4`;
the connected GM1S returned policy1 at both locations before updating. See
[the policy-zero AHX experiment](gm1s-ahx-policy.md) for native evidence and
the separate key-mapping limits of this original comparison.

## GM1S also has its own AHX path

GM1S contains native references to `A:\GM1S.AHX` at `0x40396d68` and
`A:\GM1SE.AHX` at `0x40396d74`. Calls at `0x40133111` and `0x40133138`
reach its reader `0x40237952`; that calls parser `0x40237b77` at
`0x402379d3`. Static review finds the same 48-text-byte/16-decoded-byte
S3 pattern, sequential-offset check, checksum and CRLF checks. The reader's
minimum is `0x600010` file bytes. Its caller stages at **`0xb3200000`**;
GM1's independently traced caller uses **`0xb3000000`**.

The GM1S caller checks decoded extent through `0x40133266`, then can call
secondary programming wrapper `0x7bd23603` at `0x40133194`. This is static
evidence of a model-specific factory route, not a physical activation recipe
or a demonstrated complete GM1S image acceptance/programming operation.
The detailed behavioral controls in the [AHX contract](gm5-ahx-format.md)
belong to GM5; they must not be relabelled as native GM1S tests. The later
[GM1S policy experiment](gm1s-ahx-policy.md) prepares a full same-body AHX
candidate and rollback, with independent full-image decoding and 15 focused
GM1S CPU controls. The owner subsequently activated AHX and installed the
candidate; physical readback confirms flash/RAM policy1→0 after its automatic
restart. Complete post-update flash readback remains unperformed.

## Reproduce offline

With the retained private capture and decoded official GM1 components available:

```sh
python3 tools/gm1s_firmware_compare.py \
  '/Volumes/X9 Pro/lumix-firmware-research/private/gm1s-nor-read-20261121-1' \
  --out work/gm1s-gm1-layout-recheck
```

The output must be fresh. The verifier pins the partial capture, its archived
reader, the official GM1 package and all six decoded components; validates
every saved response; checks twelve contiguous native disassembly regions,
five relative calls and layout/filename literals; and writes local listings
and a sanitized report. It never opens a device or produces a firmware image.
The portable report corresponds to
`work/goal-20261124/gm1s-gm1-layout-compare-3/report.json`.

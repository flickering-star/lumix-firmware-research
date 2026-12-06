# GM AHX parser and writer contract

AHX is a raw flash-image programming route inside replaceable GM firmware.
GM1S installation/policy readback and GM5 same-body recovery have physical
confirmation. Exact full-image post-recovery readback and independent ROM
recovery are not established.

## File representation

Data records are sequential uppercase ASCII S3 records with 16 data bytes:

```text
S315<8 address hex digits><32 data hex digits><2 checksum hex digits><CR><LF>
```

The count byte is `15`; the checksum is the one's complement of the sum of
count, address bytes and data. Addresses start at zero and increase by 16.
The conventional trailer is `S70500000000FA` followed by CRLF. It terminates
the reader; its address is not executed. A complete 32 MiB image occupies
100,663,312 text bytes in this form.

This is not a sparse S-record flash driver. The writer reads fixed image
ranges rather than interpreting omissions as preservation. Short images can
reach erase/program operations before missing source data faults. Erased-fill
padding requests erased data, not “leave unchanged.”

An ordinary encrypted BIN/UPD container cannot be hex-encoded directly as AHX.
Its components must first be decoded and placed at their flash offsets. Official
updates also omit gaps and cannot supply another body's identity/calibration.
Use a verified complete same-body image.

## Entry and stage

Hold **Playback + Q.Menu/Delete/Return + UP while switching power on**, with a
card inserted. The separate service-mode combination uses RIGHT instead of UP.
The AHX predicate does not test the mode dial; P is not an AHX requirement.

On retained GM5, original decoded inputs require:

| Input | Required value |
| --- | --- |
| Cross-key IN1 | 221–353 inclusive; decoded bit `08` |
| Rear-key IN9 | 221–353 inclusive; decoded bit `80` |
| Playback IN8 | 0–66 inclusive |
| Card predicate | Return 1; GPIO `9c00c0a0` bit `0200` clear across the original samples |

The key mask must satisfy `(mask & 0x88) == 0x88`. Startup checks the card predicate
twice and invokes native setup/services. Reader success and a platform-specific
extent gate are still required. The initialized retained GM5 platform requires
strictly more than 8 MiB; a small valid record stream alone is insufficient.

The path runs in the main startup task after settings initialization/loading,
before remaining normal startup. Its reader, card services and secondary
programmer must survive. This is not a separate immutable bootloader.

## Writer modes

Offsets are hexadecimal; ends are exclusive.

| Internal writer mode | Programmed range | Data-tail result |
| --- | --- | --- |
| 0 | `0000000..2000000` | Rewrites all 32 MiB, including calibration |
| 1 | `0000000..1fa0000` | Leaves final 384 KiB unwritten |
| 2 | `1fa0000..2000000` | Rewrites only the data tail |

The ordinary `GM5.AHX` caller selects mode 0. A file cannot select mode 1 through
its header, filename, record addresses or length. `GM5E.AHX` is tried after normal
file-open failure and selects extended mode 3; it still reaches the tail. A parse
failure does not select the extended fallback. GM1/GM1S have model-specific
readers; do not transfer GM5 addresses or every writer-mode detail without tracing.

The tail contains settings/history and fixed adjustment/calibration, including
GM5's `1fe0000..1fec000` area. It is not the AHX updater. Application-only mode
still rewrites firmware containing recovery dependencies.

## Useful proof

- [Entry/service predicate comparison](../../../research/evidence/firmware/gm5-ahx-entry-comparison.json)
- [Same-body GM5 recovery](../../../research/evidence/firmware/gm5-ahx-recovery.json)
- [GM1S policy installation](../../../research/evidence/firmware/gm1s-ahx-policy.json)

For route selection and policy, see [formats](../../guides/update-formats.md).
For failure coverage, see [backup/recovery](../../guides/backup-recovery.md).

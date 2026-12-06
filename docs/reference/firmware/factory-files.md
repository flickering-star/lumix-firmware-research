# FIRMWARE.BIN, ROMDATA.BIN and the TZ6 toolkit

No working GM `FIRMWARE.BIN` or `ROMDATA.BIN` import/export route has been
established. The filename literals exist, but a filename alone identifies
neither a file consumer nor an activation condition. Read and write paths were
both considered; neither generic-BIN direction is verified.

## Reviewed literals and startup counterparts

Addresses are hexadecimal and specific to the retained images.

| Image | `A:\FIRMWARE.BIN` string | AHX startup job | Startup UPD wrapper |
| --- | --- | --- | --- |
| TZ6 1.30 | `77b6ffc2` | `77948ec9` | `77949177` |
| GM1 `0110` | `403bc866` | `40158fe8` | `7bd97b79` |
| GM1 `0111` | `403bc862` | Not independently bound here | Not independently bound here |
| GM1S `0106` | `40442992` | `40132f79` | `7bd9daa5` |
| Retained GM5 | `40450f4a` | `40133485` | `7bda76c8` |

The same images contain drive-B and `ROMDATA.BIN` variants. Direct address-span
searches, broader alias candidates, checked nearby references, known file-open
calls, selected copy ranges and write-side candidates did not establish a
consumer. Computed/copied/relative filenames and unresolved dynamic callers
remain outside that negative result.

Actual AHX and UPD startup calls are independently traced. In GM1S the UPD
wrapper constructs model `.upd` / `e.upd` paths, selects request 2/3 and calls
ordinary update job `7bd4e76b`. That does not identify a generic BIN exporter.
The startup UPD path retains ordinary authentication policy.

## What the external project supplies

The reviewed [TZ6 toolkit](https://github.com/iampaulc/lumix-tz6-firmware-tools/tree/176e28a7d949d8fef0fff122948ae46301572f97)
provides a reproducible cipher/MD5 roundtrip. Its BIN filename roles are not
accompanied by an equivalent native consumer address or read/write trace.
The exported C also omits actual AHX/UPD entries present in the binary;
absence from the C export is not evidence of absence from the camera.

The toolkit computes unkeyed MD5 over plaintext `200..EOF`, writes its sixteen
bytes at header `40..50`, then applies the reversible MT19937/parity cipher.
An independent implementation matched all 9,831,424 ciphertext payload bytes.
Native TZ6 code tests digest selector 2 and compares the MD5; cipher selector
1 is a separate header field. This is checksum repair/re-encryption, not
asymmetric digital signing. It does not establish acceptance of edited images
or exclude authentication elsewhere.

GM1/GM5 and GX9 ordinary packages instead have independently verified ECDSA
P-256 authentication. Component decryption keys do not generate signatures.
Policy-enabled unsigned update routes are a separate mechanism; see
[formats](../../guides/update-formats.md) and
[GX9 authentication](authentication.md).

## Evidence and limits

- [Toolkit/cipher review](../../../research/evidence/firmware/lumix-factory-bin-review.json)
- [TZ6/GM startup-function audit](../../../research/evidence/firmware/tz6-gm-factory-bin-functions.json)
- [GM5 nearby references](../../../research/evidence/firmware/gm5-factory-bin-reference-trace.json)
- [GM5 file-I/O trace](../../../research/evidence/firmware/gm5-factory-bin-io-trace.json)
- [GM5 write-side trace](../../../research/evidence/firmware/gm5-factory-bin-export-trace.json)

These are bounded static findings, not a validated recovery path. Use the
[AHX contract](ahx.md) and [backup/recovery guide](../../guides/backup-recovery.md)
for the established GM routes and their calibration risks.

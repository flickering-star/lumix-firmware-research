# BIN, UPD and AHX

| Format | Payload and entry | Calibration |
| --- | --- | --- |
| Normal `.bin` | Encoded component container; Playback updater | Determined by component ranges; GM app packages omit the data tail |
| Startup `.upd` | Same ordinary container; startup update path | Same declared ranges as BIN; the extension preserves nothing by itself |
| GM `.AHX` | Sequential ASCII S3 records; factory startup programmer | Normal entry rewrites all 32 MiB, including calibration |

Renaming BIN to UPD changes file selection, not decoding, signature policy,
model checks or payload ranges. Encoding the encrypted BIN as S3 does not
produce the raw image expected by AHX.

## Names and policy

| Camera | Playback file | Startup file | Modified-update policy |
| --- | --- | --- | --- |
| GM1 | `GM1__V11.bin` | `GM1.upd` | `0` |
| GM1S | `GM1S__V10.bin` | `GM1S.upd` | `0` |
| GM5 | `GM5__V11.bin` | `GM5.upd` | `0` |
| GX9 | `GX9__V15.bin` | `MC282.upd` | `1` |
| Japanese GX7MK3 | `GX7M3V15.bin` | `MC282.upd` | `1` |

Use the exact final extension: `GM1.upd.bin` is not `GM1.upd`. GX9 startup
selection uses the internal MC282 tag. A temporary RAM policy change does not
prove persistence across power cycling. GX9's stored policy needs the matching
program shadow and `eep_fix` value; see [authentication](../reference/firmware/authentication.md).

On GM, AHX is checked before UPD. Remove unintended `MODEL.AHX`, `MODELE.AHX`
and extended `MODELe.upd` files before ordinary UPD. Extended AHX does not
select a calibration-preserving writer mode.

The established GM startup combination is **Playback + Q.Menu/Delete/Return +
UP held while powering on**. GM1 UPD installation, GM1S AHX installation and
GM5 AHX recovery have physical owner reports. Japanese GX7MK3 startup UPD is
also owner-confirmed: **Playback + AF/AE LOCK + UP while powering on**
(the service-mode chord uses RIGHT). Global GX9 startup buttons remain independently unconfirmed.

See the [AHX contract](../reference/firmware/ahx.md) for exact record, entry and
writer rules.

The [FIRMWARE.BIN investigation](../reference/firmware/factory-files.md) has no
verified generic BIN import/export route. Its filename literals are not an
alternative recovery procedure.

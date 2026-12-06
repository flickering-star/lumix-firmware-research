# Service EEPROM exports

GM service text exports represent selected settings areas, not an entire camera
flash backup. The reviewed GM1 exports use `EEPROM DATA INFORMATION` headers,
metadata records, columns `L0..Lf` and sequential `H000...` rows of sixteen
16-bit hexadecimal values.

| File/area | Words | Represented bytes |
| --- | --- | --- |
| `GM1U.TXT`, area `10` / UPDATE | `2000` | 16,384 |
| `GM1F.TXT`, area `20` / FIX ADJUST | `4000` | 32,768 |

Declared sizes count words, not bytes or text characters. With start address
zero, row `Hhhh` / column `Ll` selects word `0xhhhl`; its binary byte offset is
twice that index. This is an area-relative coordinate, not a CPU/NOR address.
Little-endian serialization reproduces the recognizable text fields in this
sample. It does not assign semantics to every numeric value.

The reviewed U/F pair represents 48 KiB. It is neither the full 384 KiB GM
settings/data tail nor a complete 32 MiB recovery image. The supplied format
had no separate checksum/footer; camera import validation remains a separate
question. Do not treat a repeated numeric pattern as a proven debug flag.

See [settings evidence](../../../research/evidence/firmware/gm1-settings-backup.json) and
[DIAS/TATSUJIN workflows](../usb/service-software.md) for host export/import
behavior and its model limits.

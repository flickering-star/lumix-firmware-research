# Backup and recovery

Make and verify a complete same-body backup before modifying firmware. On GM,
retain all 32 MiB, including identity, settings and calibration, and keep an
untouched copy off the camera's SD card. Another body's backup can transplant
those values.

## GM backup

**Data backup / Resume** reads `40000000..41ffffff` in 1 KiB requests without
changing camera memory. A complete image is 33,554,432 bytes. Verified checkpoints
support pause, interruption and resume in the same folder; retain the journal
and identity records.

Disable **Setup → Economy → Sleep Mode** first. Keep camera and computer awake.
Backup reuse checks local hashes and the connected body. A raw backup is not a
consumer update container. This 32 MiB GM feature is not a GX9 backup procedure.

## Recovery coverage

| Route | Established result | Required surviving code |
| --- | --- | --- |
| Same-body GM AHX | GM5 recovery and GM1S installation reported; GM1S policy readback confirmed | Main startup, settings initialization, card/file services, secondary programmer |
| Startup UPD | GM1 installation reported | Startup/card code, ordinary decoder and writer |
| Playback update | Released patch workflows | UI and ordinary updater |
| Independent processor-ROM recovery | Not established | Unknown |

AHX runs in replaceable firmware after settings initialization. It is not an
immutable loader. Damage to its startup sector, secondary code or other
dependencies can make it unreachable. A rollback file still requires an
executable update path.

## Calibration rule

Normal AHX entry selects full-image mode 0. It erases and rewrites the calibration
tail even when the supplied bytes are unchanged. File names, headers, sparse
addresses and short images cannot select the internal application-only mode.
Padding with erased bytes does not preserve existing sectors.

Use this body's complete image and review the [writer contract](../reference/firmware/ahx.md).
Ordinary GM app BIN/UPD packages instead stop before saved data/calibration;
the exact declared component ranges determine what is preserved.

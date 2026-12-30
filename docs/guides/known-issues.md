# Known issues and unsupported claims

| Area | Limit |
| --- | --- |
| Recording-limit removal | Withdrawn after corrupt recordings beyond 30 minutes; retain native limits |
| GM 21-cell bank migration | The v3 21-cell LUT bank format differs from 0.2.19's 10-cell bank; keep your original `.VLT`/`.CUBE` files and a full same-body backup |
| GX9 Dual I.S. 2 (Experimental) | 1-byte `body_mode_getter` (`1 → 2`) enables native gyro/accelerometer Dual I.S. 2 lens negotiation without G9 image-sensor motion estimation; long-exposure still stabilization performance is still under evaluation |
| GX9 profile switching | Profile changes can briefly pause live view and are slightly slower than native switching; SD plugin delivery is recommended |
| GX9 startup UPD | GX7MK3 `Q.MENU + UP + Playback + AF/AE LOCK` chord owner-confirmed; global GX9 chord remains independently unconfirmed |
| Windows 0.2.22 repack | Assembled from matching CPython 3.12.3 bytecode over the owner-tested Windows runtime and independently audited; live Windows execution was not run in this macOS build environment |
| USB firmware flashing | No complete physically validated host flashing procedure |
| Faster SCSI `E2` backup | Static analysis + native audit established the deferred-kick IRQ-mask wedge root cause; `E2` is not a working faster backup route |
| Full camera/LCD emulator | Not implemented |
| Whole-firmware C rebuild | Not complete; reviewed routines cover USB and stabilization subsystems rather than the entire camera image |

An ACK, update prompt, successful import or bounded emulator run establishes
only that observation. It does not prove persistent storage, long-session
recording reliability, arbitrary recovery or compatibility with another build.
Historical candidates are not current installation recommendations.

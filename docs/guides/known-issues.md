# Known issues and unsupported claims

| Area | Limit |
| --- | --- |
| Recording-limit removal | Withdrawn after corrupt recordings beyond 30 minutes; retain native limits |
| GM1 LUTs | Brief colored lines after Import/No LUT remain; opacity cache has some overhead |
| GM5 cache / 23-cell experiments | Excluded from released app payloads |
| Experimental GM exFAT import | No confirmed repair; later experimental routes froze the camera |
| 65:24 | Experimental; GM5 candidate33 playback is owner-confirmed fixed; current35 first-screen Pinpoint no longer sticks. Magnified Pinpoint geometry and exFAT import still require repairs |
| GX9 profile switching | Prepared0.2.18 uses the owner-reported working build; profile changes can briefly pause live view and are a little slower than native switching. Plugin is recommended |
| GX9 delivery coverage | The latest matching package is reported working; the owner did not specify which delivery was retested. Baked and plugin share LUT code, with different storage policies |
| GX9 app validation | Mac/Windows apps owner-tested; GX9 camera workflow on Mac and a new flash of app-generated plugin output were not covered |
| GM5 recording reset | Fixed in 0.2.17 by native pool10 backing; owner confirmed the December 6 candidate |
| GX9 startup UPD | GX7MK3 UP chord owner-confirmed; global GX9 chord remains independently unconfirmed |
| USB firmware flashing | No complete physically validated host procedure |
| Faster SCSI E2 backup | Actual 512-byte GM5 reads timed out |
| Dual I.S. 2 | No validated GX9 upgrade |
| Full camera/LCD emulator | Not implemented |
| Whole-firmware C rebuild | Not complete; reviewed routines differ from automatic pseudocode |

An ACK, update prompt, successful import or bounded emulator run establishes
only that observation. It does not prove persistent storage, long-session
recording reliability, arbitrary recovery or compatibility with another build.
Historical candidates are not current installation recommendations.

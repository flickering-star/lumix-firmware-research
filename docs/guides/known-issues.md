# Known issues and unsupported claims

| Area | Limit |
| --- | --- |
| Recording-limit removal | Withdrawn after corrupt recordings beyond 30 minutes; retain native limits |
| GM1 LUTs | Brief colored lines after Import/No LUT remain; opacity cache has some overhead |
| GM5 cache / 23-cell experiments | Excluded from released app payloads |
| Experimental GM exFAT import | No confirmed repair; later experimental routes froze the camera |
| 65:24 | Experimental; GM5 Medium/Large playback geometry remains wrong; live-view success does not establish every display path |
| GX9 baked LUTs | Quick Menu switching flickers on LCD and viewfinder, including all eleven stock styles; plugin is recommended |
| GX9 activation | Both deliveries may intermittently fail to activate after power cycling; plugin is not a confirmed fix |
| GX9 app validation | Mac/Windows apps owner-tested; GX9 camera workflow on Mac and a new flash of app-generated plugin output were not covered |
| Newer GM5 LUT UI build | Colors reset after video recording; excluded in favor of the exact prior released 0.2.15 LUT payload |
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

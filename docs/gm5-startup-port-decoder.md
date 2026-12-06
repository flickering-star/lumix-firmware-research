# Native startup port decoder and reviewed C

Original40254070..40254197 reads generic ports10/11 through7be00552.
Those ports map to SystemIC registers0434/0436. The78 instructions occupy295
bytes, SHA256 `9b22d8737a0e30b534e0f1e741ee234818daa646ad61cb7ee8a1188b9ad32ccb`.
Register041a bit0 is read by original7be006ff. Hardware meanings of these
external inputs are not established by the software field names below.

| Output | Original data expression |
| --- | --- |
| Mode at70a690b0 | `(port10 & 0x70) >> 4` |
| Flag at702171b4 | `(port10 & 0x80) >> 7` |
| Word at702171a4 | `((port10 & 7) << 8) + port11` |
| Byte at702171b0 | `SystemIC041a & 1` |

For nonzero mode, original code unpacks settings words0aa8/0aac/0aae/0ab0/
0ab8/0abc/0abe into70217198..ab. For zero mode it preserves those earlier
fields. Both paths clear exactly16 bytes at70a690a0, then perform the original
additional byte-zero write at70a690a4.

The [application follower](../tools/gm5_dual_application_follow.py) can now append
explicit serial-register inputs at the actual pending reader7bdff721. It
requires main task7, an original-ROM return, a destination inside retained
storage and an input record for the actual pending register. The existing
quiescent-state extender preserves all prior registers/permissions, native
writes, FIFO/configuration/latency/counters and refuses replacement or an
in-flight/error exchange. It supplies register bytes rather than a native
function return. No camera is accessed.

Six controls start at clean Apps107/108 and declare readonly0434/0436 values
`00/00`, `10/00` or `a5/c3`. These are unmeasured test inputs. First-reader
Apps109..112/117..118 execute93 instructions and return to7be005ae. Apps113..116
and119..120 continue the remaining original code; Apps121..124 complete the
original RET where the first four controls had stopped just before it. All six
final states reach real caller40253edd with its preserved ABI. The mixed-bit
control produces mode2, flag1 and word05c3, independently of the C result.

`research/decompiled/gm5_startup_port_decode.c` reconstructs the decoder's data
logic with explicit GPIO, SystemIC-bit and memory callbacks. Reads and stores
retain their widths, repeated settings reads and ordering. The C control starts
from the actual RAM/settings and complete already-configured serial state
immediately before the first reader. Its GPIO callback resumes those serial
reads rather than replaying the already executed critical prefix.

`tools/gm5_startup_port_decode_audit.py` checks sixteen native executions/2760
instructions and589 file pins, including exact initial CPU, maps, images,
mutable/peripheral inputs, readonly append-only register expansion, genuine
lineage, preserved peer context/whole stack and unrelated devices. It compiles
the decoder and reviewed serial helpers with ASan/UBSan. All six output blocks,
complete serialized bus snapshots and bus counters match native results. The
only ordinary-state differences outside decoder outputs and bounded native
caller scratch are the original GPIO-lock exit bytes.

This verifies the declared data and serial behavior. Native GPIO locking and
CPU register/PSW ABI execute in the native controls but are not implemented in
the C callback bindings. Full concurrency, error paths, physical register
semantics, full boot and LCD output are not established. The caller-stack
exclusion is explicit; it is not an independent C explanation of every stack
byte. The audit reruns no native CPU.

The next original function40254b0b reads unmapped halfword9c00c0b0, tests bit6,
and may read9c00c0aa bit15 depending on the decoded mode. Apps125..128 preserve
those actual faults. Fresh Apps129..132 instead stop before its first read
after one original CALL. These are clean continuations for the next GPIO-input
investigation; no unknown input or successful result was invented.

Twenty-four targeted application/restore/bootstrap/strict-device tests pass,
including missing pending-register and replacement-input refusal. No full
repository-suite rerun is claimed. Private evidence is on X9 Pro in
`lumix-firmware-research/private/gm5-startup-port-decode-audit-1`,
`gm5-startup-port-inputs-1`, Apps109..132 and
`gm5-startup-port-continuation-tests-1.log`.

The [following GPIO/priority/board stages](gm5-startup-gpio-irq-board.md) now
pass their own original native controls and compiled C comparisons. The next
clean boundary is the AD0 reader at40252f85, where integrating complete ADC
state preservation is required. No LCD or full-startup result is inferred.

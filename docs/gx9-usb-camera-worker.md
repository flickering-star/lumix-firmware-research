# GX9 queued USB workers and class3 receiver

The ordinary class2 route reaches queue `5a`, read by task `2c` at `040b7694`.
Event `2c20a` maps through `040b704c` to selector `1000000b`, then `040e6b54`
checks the USBMNT signature and invokes `0406c902`. Queue and task IDs differ.

The acceptor stores the message pointer before its gates. Runtime mode must be
2 or 4, the pending word must be zero and the opcode must be B0. Diagnostic
priority is null pointer `1238`, runtime mode `1239`, busy `123a`, opcode `123b`.
Accepted messages receive marker B1 at byte122. Offsets here are decimal.

| Action/kind, hex | Initial worker phase | Result before completion |
| --- | --- | --- |
| `08/02` | 4 | Phase5; action/kind echoed at123/124; declared reply count6 |
| `0b/07` | 12 | Phase13; selector echo, query result and status word; count6 |
| `01/07` | 14 | Phase15; selector echo and four queried bytes; count6 |
| Other pairs | 16 | Generic helper; normally phase17 after it returns |

All 89 constructor pairs and their two data/mode variants are included in the
[audited worker inventory](../evidence/gx9-usb-camera-consumer.json). It records
actual assigned reply offsets, declared counts, non-message writes and the
first external action for every pair. The GX9 generic helper has additional
effects and extended selectors beyond the earlier legacy eight-effect helper.
Kind07 actions02/03/05/06 declare12-byte replies; other extended branches also
produce distinct counts. Constructor acceptance alone does not name an action.

Completion `0406cc38` calls ring sender `040eb318`. The native five-word record
is `[5a,2c,2c20a,message,1]`, posted to queue C1. Task and IRQ contexts reach
`041d4de4` and `040e8fac` respectively. The pending phase is cleared only after
the post returns; the audited controls stop before that return. No queue
delivery or final wire reply is inferred from those operands.

Return dispatcher `03f6d0ec` passes the actual message to `0416fa08`. Separate
receiver controls using the actual producer's non-stack store history cover
704 fresh ABI branches: ordinary completion, existing local pending operation,
mode1 idle and mode1 busy. They reach event-flag API `041d1688`, local reply
helper `041f09ce`, handler `0416ef98`, or an ordinary return. The
[receiver audit](../evidence/gx9-usb-return-receiver.json) is joined into the catalog.

The helper previously labeled USB completion, `042604e6`, first calls
synchronization wrapper `042601c6` and later releases the message through pool
API `048b05c0` with pool ID20. It does not itself format a wire reply. The
synchronization wrapper invokes group3e with mask7fffffff, then a group3f wait
for mask2000 with timeoutffffffff; RTOS behavior and the later transmission
still require tracing. No successful synchronization return is supplied.

## Located class3 route

The class3 constructor sets service state17 and callback event `2c411`.
Wrapper `053f8076` posts it using `053f7a4c`; alias `048b08c4` reaches API
`04211028`. The actual header is `[76,6b,2c411,message,0]`, directed to queue5a.
This differs from the class2 forwarding and reply-ring APIs above.

The same actual receiver maps this header to selector `10000015` and handler
`040310e4`. That handler invokes `0406c82e(3,message)`. The consumer uses the
same runtime mode and pending state as B0 and calls preparer `0406ddba`.
Prepared mode3 requests enter worker phase9; its next transfer action is
separate from successful hardware completion. Mode2 preparation uses phase6.

The original initialized-data registry at `05ecb474` has five12-byte records:

| Registry ID, hex | Preparation callback | Completion callback |
| --- | --- | --- |
| `0011` | `0406df23` | `0406de51` |
| `0012` | `0406df5d` | zero |
| `0101` | `0406dfc1` | zero |
| `0102` | `0406dfdf` | zero |
| `0103` | `0406e077` | zero |

Callback addresses retain the Thumb bit. These records come from the original
ROM initialization image, rather than synthetic registration results.

The preparation selector is LE16 at message12: kind14/action03 prepares F1D3
with11 bytes; kind14/action04 uses11 plus `min((2*message18)&255,39)` bytes.
Kind14/action07 uses the LE16 registry ID at14 and passes payload starting16
to the matching callback. Other pairs prepare command F0D2 with30 bytes.
Unknown registry IDs produce no prepared transfer. Local callbacks can build
a reply instead of returning a transfer descriptor; that is distinct from
assigning worker phase1. Device meanings of the five IDs remain under review.

Source collection is `tools/gx9_usb_class3_consumer_source.py`. The class3
consumer/registry C export contains43 routines/views and adds27 unique C entries.
The [class3 audit](../evidence/gx9-usb-class3-consumer.json) covers621 logical
cases and2,412 native prefixes:551 actual positive constructor messages plus70
registry variants. There are549 prepared-transfer prefixes. The original
F0D2/F1D3 command, count, payload and descriptor pointers are checked before
action API0411c760(selector3a); the pending phase remains9 at that boundary.
Other cases reach local reply or registry-specific action boundaries. These
controls do not establish queue delivery, successful peripheral action or
physical USB transmission.

## Operation engine follow-up

[The operation-engine map](gx9-usb-operation-engine.md) follows actual registration
returns, B4 mode2 preparation, four operation dispatch variants and refusal
completion into the reply helper. Phase10 does not by itself prove registration;
C3 does not by itself prove a hardware operation succeeded. Callback bodies
across32 lists/76 distinct entries now have private C exports. Peripheral/IRQ
completion and final USB delivery remain unproved.

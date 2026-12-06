# GM save preparation and finish replies

The [new static map](../evidence/gm-usb-save-handshake-source.json) joins the
camera-side preparation state machine to the main-task
[settings-save path](gm-usb-settings-save.md). Twelve complete original bodies
have [reviewed C](../research/decompiled/gm_native_usb_save_handshake.c): five
logic templates and481 instruction rows. These are additional functions of
already cataloged commands, not481 new commands.

No tests, firmware/C routine, emulator, camera or USB operation ran. C syntax
compilation and original-byte/branch-table inspection do not prove delivered
events or hardware readiness.

## Event round trip

The preparation/finish requests use flags0 and the camera queue. Source and
module are8 on GM5/GM1S,9 on GM1. The camera mapper selects these tokens:

| Model | Preparation event / token | Finish event / token | Controller |
| --- | --- | --- | --- |
| GM1 | `1b303` / `2000001d` | `1b304` / `2000001e` | `7bd4e677` |
| GM5 | `1a303` / `2000001c` | `1a304` / `2000001d` | `7bd52dde` |
| GM1S | `1a303` / `2000001c` | `1a304` / `2000001d` | `7bd519aa` |

Those type2 selector cases call the controller with local transition event0
(prepare) or2 (finish). These numbers are not USB opcodes or RTOS event IDs.
The controller's response helper posts the original RTOS event number back to
main task8/9 with flags1. Its record source is camera queue26/27; its module
is camera task1a/1b. Queue identifiers are hexadecimal.

The main module dispatcher reaches the return bridge for that camera module.
Flags0 select its normal handler; flags1 select its urgent handler. The urgent
handler's real32-entry hash table contains the following reply cases:

| Model | Main return bridge | Preparation reply calls | Finish reply calls |
| --- | --- | --- | --- |
| GM1 | `40234ceb` | `40235724`: run pending save | `40235795`: finish/retry |
| GM5 | `40221e1b` | `402228f5`: run pending save | `40222966`: finish/retry |
| GM1S | `4021fb43` | `4022061d`: run pending save | `4022068e`: finish/retry |

The old automatic urgent-handler C graph omitted these hash cases. The current
map includes all321 original instructions on GM5/GM1S and302 on GM1. Those
complete dispatcher graphs are source evidence; they are not counted as extra
reviewed C functions in the twelve-body total.

```mermaid
flowchart LR
  A[Action7 requested] --> B[Camera preparation event]
  B --> C[Controller transition0]
  C --> D[Preparation reply flags1]
  D --> E[Main task drains action7]
  E --> F[Both settings writers]
  F --> G[GM5/GM1S status0 request]
  G --> H[Camera finish event]
  H --> I[Controller transition2]
  I --> J[Finish reply flags1]
  J --> K[Clear finish flag and retry if pending]
```

GM1's USB acknowledgement precedes action7. The diagram's GM5/GM1S status0
node is independent of the writers' validation and erase/program results.

## Controller states and submission conditions

| Current state | Transition event | Original local behavior |
| --- | --- | --- |
| `0` | `0` | Call native predicate. If false, post preparation reply immediately, ignoring its submission result. Otherwise enable the native control, clear a halfword counter, call control helper with `(26,1)` and enter state1. |
| `0` | `2` | Post finish reply without checking submission result, call original finish helper, remain state0. |
| `1` | `1` | Post preparation reply. Only submission result0 clears the counter and enters state2. GM5/GM1S additionally call a native helper here; GM1 omits it. |
| `2` | `2` | Disable the native control, call original finish helper, clear the counter and enter state3. |
| `3` | `3` | Post finish reply. Only submission result0 clears the counter, calls `(26,0)` and returns to state0. |
| Other pairs | — | Return unhandled and emit three native diagnostics. |

The literal26 passed to the control helper is retained on **all three models**;
it is not renamed to the camera task number. Its hardware meaning is unresolved.
The state1/state3 event producers and native predicate remain the next boundary.
The evidence establishes the software branches, not that a connected camera
necessarily reaches them.

The post helper selects one of128 16-byte ring records under the native helper
pair, advances the cursor modulo128, writes the event and calls one of two
original queue APIs according to the native context query. It returns that
API's result and logs a nonzero result. Allocation/copying/lifetime inside those
APIs is not supplied by this reconstruction.

The main finish/retry continuation clears coordination bit1. If the retry
byte is nonzero, it clears that byte **before** invoking preparation again.
This explains the software retry gate without inventing a successful queue or
controller acknowledgement.

## Correctly bounded original tables

The camera type2 selector checks and subtracts a nonzero lower bound before
indexing its table. GM5/GM1S accept26..73 decimal:48 entries. GM1 accepts27..63:
37 entries. The map derives those bounds from both comparisons and the actual
subtraction. Treating the upper bound as a zero-based table size incorrectly
walks into the next native function. The earlier generic CFG heuristic had
that limitation. The current extractor recognizes the two unsigned guards and
the contiguous bias/subtract/scale sequence. Its corrected48/48/37-entry graphs
match this inventory's independently supplied bounded vectors on the three
original images; see the [static receipt](../evidence/gm-mn103-biased-vectors-20261203.json).
No instruction execution or test suite was used for that comparison.

The reviewed USB index is now165 model/function entries,65 templates and7,239
instruction rows. With overlap removed,1,767 retained automatic entries plus78
new entries give1,845 unique function entries. The active command/model count
remains481. Final transport, hardware readiness, physical persistence and the
separate5b retained-message lifecycle remain open.

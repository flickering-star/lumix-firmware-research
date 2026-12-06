# GM USB requests through the main mailbox

The [static source inventory](../evidence/gm-usb-main-source.json) joins the
previous request callback to the main mailbox receive wrapper, flags dispatch,
module dispatch and maintenance consumer. Nineteen complete original bodies
have compiled research C: nine templates and1,131 instruction rows. Native
task loops and event-filter prefixes are separately retained as context;
they are not counted as complete C translations or executed delivery.

| Model | Main task and mailbox | Initial request | Normal dispatcher | Urgent dispatcher |
| --- | --- | --- | --- | --- |
| GM1 | 9 | `9202` |264 instructions,17 cases |29 instructions |
| GM5 | 8 | `8202` |74 instructions,21 cases |23 instructions |
| GM1S | 8 | `8202` |74 instructions,21 cases |23 instructions |

Original ROM task records establish those task/mailbox bindings. Request flags0
take the normal dispatcher. Its maintenance bridge unwraps the pointed pool4
message and reaches the already mapped MNT consumer. GM1 implements additional
work inline and has separate [normal/urgent C](../research/decompiled/gm1_native_usb_main_events.inc);
its body is not normalized into the GM5 template. GM1's USB bridge and idle
envelope construction are inline, so they are not counted as extra functions.

The receive wrapper copies all four words of the16-byte event and then frees
its pool3 allocation **before** application dispatch. It does not copy,
retain or free the pointed pool4 maintenance message. This closes the
receiver-side envelope ownership question; preparation and lifetime of the
maintenance payload remain separate work. Request filters probe to an empty
hash key and take native default zero, rather than an invented matching entry.

The [shared C](../research/decompiled/gm_native_usb_main.c) preserves separate
flags, normal, urgent and module dispatch. Cross-model checks account for
different CALL frame/save conventions and short/long CALL encodings; these
are not claims of native ABI execution equivalence. Imported callees remain
explicit dependencies. The reconstructed C is research source, not replacement
camera firmware.

The later [message preparation](gm-usb-message-preparation.md),
[settings-save source](gm-usb-settings-save.md) and
[camera save handshake](gm-usb-save-handshake.md) passes bring the
[review index](../evidence/lumix-usb-reviewed-source.json) to165
reviewed model/function entries across65 templates. Seventy-eight entries were
absent from the retained1,767-entry automatic index, giving1,845 unique source
entries. The static inventories total7,239 instruction rows. The frozen481
command/model entries and historical execution counts are unchanged.

Scheduler delivery,5b payload preparation/lifetime, controller IRQ/status,
physical storage completion and final USB transmission remain open. Only
static decoding, source comparison and C compilation ran. No tests,
firmware/C execution, camera/card contact or publication occurred.

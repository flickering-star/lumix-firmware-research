# GM USB message preparation

[Reviewed C](../research/decompiled/gm_native_usb_message.c) and its
[source inventory](../evidence/gm-usb-message-source.json) cover five complete
constructors on GM1, GM5 and GM1S: 15 model bodies and 1,296 instruction rows.
They describe original firmware behavior; they are not installed camera code.

| Constructor | GM1 | GM5 | GM1S |
| --- | --- | --- | --- |
| Generic | `4036a4b4` | `4036d1c1` | `4035f14c` |
| Control 28 | `4036aec8` | `4036dbd5` | `4035fb60` |
| Control 2B | `4036af74` | `4036dc81` | `4035fc0c` |
| B4 | `4036c19f` | `4036eeac` | `40360e37` |
| Extended C0/C2 | `4036c708` | `4036f415` | `403613a0` |

The generic constructor and dedicated 28/2B constructors allocate from pool 4
into a local pointer. Any initial allocation error causes one retry. Only
error -50 also releases the previous global message before retrying. The local
pointer replaces the global after successful allocation. A second failure
sets I/O state 2 and produces ACK 5. The 248-byte clear is payload
initialization, not an allocation-size argument.

Generic preparation copies the native message tag and opcode, selects work
and class through the checked 64-record hash table, then stores the
opcode-specific count and inline bytes. It saves the previous phase and sets
pending, phase 6 and I/O state 4. Refusal releases the message and calls the
original fallback; the native global pointer is not cleared after release.

Dedicated 28/2B preparation saves phase and selector, but does not set pending
or work. Its success return is the selector byte. Command 28 additionally sets
its retained control flag; 2B leaves that flag untouched.

B4 and extended C0/C2 allocate directly into the global pointer once, without
the retry/release sequence. Allocation failure directly produces ACK 5. They
prepare phase 17 rather than phase 6. B4 stores an external payload pointer;
that pointer is not inline data or proof of completed storage. Extended C0/C2
accept kind 14: actions 1/2 copy 6/8 bytes; other actions copy 99 bytes. Event
and class fields are stored before the kind-refusal branch.

The mapper checks original bytes, complete instruction graphs, model-specific
bindings and native hash records, and compiles the research C. Tests and
C/native execution were skipped. Full 5B preparation, retained-object lifetime,
scheduling, storage effects and final wire completion remain open.

The [combined review index](../evidence/lumix-usb-reviewed-source.json) contains
165 reviewed model entries across 65 logic templates and 7,239 instruction
rows after the later [settings-save pass](gm-usb-settings-save.md) and
[camera handshake](gm-usb-save-handshake.md).
Its overlap with the retained 1,767 automatic entries leaves 1,845 unique
function entries. These are source counts, not new command coverage; the
active command-pair inventory remains 481.

/* Nonblocking CPU0 serialization for the existing LRL1 registry.
 * CALL F0/20. The original runtime remains an explicitly serialized API;
 * all controller commit/clear/snapshot/close calls are rebound to these
 * wrappers. Registry+16 is now a gate (0free/1held), not the runtime busy
 * field at+4. Acquisition/release mask interrupts only around the word
 * transaction. No call, copy, allocator or wait runs with interrupts masked.
 * A contender returns -2; it never waits behind a suspended owner.
 * enter/leave are low-level balanced-owner APIs, not recursive locks.
 */
        .text
        .am33_2
        .global lut_registry_enter,lut_registry_leave
        .global lut_registry_commit,lut_registry_accept,lut_registry_clear
        .global lut_registry_snapshot,lut_registry_close,lut_registry_guard_end
        .extern lut_ram_span
        .extern original_commit,original_accept,original_clear
        .extern original_snapshot,original_close

lut_registry_enter:
        mov a0,a3
        mov (0x8050),d0
        cmp 0,d0
        bne .Largs
        mov a3,d0
        and 3,d0
        bne .Largs
        mov a3,d0
        mov 1024,d1
        call lut_ram_span,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        mov psw,d3
        and 63487,psw
        mov (a3),d0
        cmp 0x314c524c,d0
        bne .Lmasked_args
        mov (16,a3),d0
        cmp 0,d0
        bne .Loccupied
        mov 1,d0
        mov d0,(16,a3)
        mov d3,psw
        clr d0
        clr d1
        ret [d2,d3,a2,a3],20
.Loccupied:
        cmp 1,d0
        bne .Lcorrupt
        mov d3,psw
        mov -2,d0
        clr d1
        ret [d2,d3,a2,a3],20
.Lcorrupt:
        mov d3,psw
        mov -18,d0
        clr d1
        ret [d2,d3,a2,a3],20
.Lmasked_args:
        mov d3,psw
.Largs:
        mov -1,d0
        clr d1
        ret [d2,d3,a2,a3],20

/* Only the successful enter owner may call leave, with its original A0.
 * No arbitrary-pointer entry is exposed to menu input or filesystem data. */
lut_registry_leave:
        mov psw,d3
        and 63487,psw
        clr d0
        mov d0,(16,a0)
        mov d3,psw
        ret [d2,d3,a2,a3],20

        .macro guarded name,original
\name:
        mov a0,a3
        mov a1,a2
        mov d0,d2
        call lut_registry_enter,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn_\@
        mov a3,a0
        mov a2,a1
        mov d2,d0
        call \original,[d2,d3,a2,a3],20
        mov d0,d2
        mov d1,a2
        mov a3,a0
        call lut_registry_leave,[d2,d3,a2,a3],20
        mov d2,d0
        mov a2,d1
.Lreturn_\@:
        ret [d2,d3,a2,a3],20
        .endm
        guarded lut_registry_commit,original_commit
        guarded lut_registry_accept,original_accept
        guarded lut_registry_clear,original_clear
        guarded lut_registry_snapshot,original_snapshot
        guarded lut_registry_close,original_close
lut_registry_guard_end:

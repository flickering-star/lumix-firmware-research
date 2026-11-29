/* Resolve the real native child pointer before returning it to its caller.
 * Entry replaces only MOV (4,A0),A0 / BRA child_return in the original
 * keyed child-list lookup. Every parent identity uses this same boundary.
 * The existing helper retains CPU, heap, ownership and descriptor guards.
 * Preserve the native volatile outputs except for the intended A0 result.
 */
        .text
        .am33_2
        .global xpan_child_resolve,xpan_child_resolve_end
        .extern native_list_helper,native_child_return
xpan_child_resolve:
        mov (4,a0),a0
        /* Native lookup returns with RETF: nested CALLs replace MDR. Stack
         * offset zero also belongs to CALL's return address, not our locals. */
        mov psw,d2
        add -20,sp
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov a1,(12,sp)
        mov mdr,d0
        mov d0,(16,sp)
        cmp ORIGINAL_LIST,a0
        bne .Lrestore
        call native_list_helper,[d2,d3,a2,a3],20
.Lrestore:
        mov (16,sp),d0
        mov d0,mdr
        mov (4,sp),d0
        mov (8,sp),d1
        mov (12,sp),a1
        add 20,sp
        mov d2,psw
        jmp native_child_return
xpan_child_resolve_end:

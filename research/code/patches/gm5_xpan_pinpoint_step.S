/* Shared MF/Pinpoint position movement. Selected through the existing
 * module26/kind37 DATA field; original native instructions stay unchanged.
 * The 65:24 Y step can be2 while the native edge snap has a4-unit deadband.
 * Retain the original movement/bounds/stores, with a minimum positive Y step4.
 * The old AF-mode11/state1 gate excluded MF from this same native path.
 * No new task, fixed RAM, coordinate or bounds formula.
 */
        .text
        .am33_2
        .global xpan_pinpoint_step_case,xpan_pinpoint_move_copy
        .global xpan_pinpoint_get_step,xpan_pinpoint_step_end
        .extern native_direction_case,native_case_finish,native_get_step
        .extern native_point_clamp

xpan_pinpoint_step_case:
        movhu (0x7040bcd2),d0
        and 0x0f00,d0
        cmp 0x0500,d0
        bne .Lnative
        movhu (0x701ad60e),d0
        cmp 0x0500,d0
        bne .Lnative
        mov (0x701af0e0),d0
        btst 1,d0
        bne .Lnative
        mov (0x703824c8),d0
        cmp 1,d0
        blt .Lcheck_pinpoint
        cmp 3,d0
        ble .Lstate_ok
.Lcheck_pinpoint:
        mov (0x701a84f0),d0
        cmp 1,d0
        blt .Lcheck_mf
        cmp 3,d0
        ble .Lstate_ok
.Lcheck_mf:
        movbu (0x70a67847),d0
        cmp 1,d0
        blt .Lnative
        cmp 3,d0
        bgt .Lnative
.Lstate_ok:
        mov (8,a2),a0
        mov (a0),d0
        cmp 3,d0
        bhi .Lnative
        call xpan_pinpoint_move_copy,[d2],32
        mov 1,d0
        movbu d0,(0x703824be)
        jmp native_case_finish
.Lnative:
        jmp native_direction_case

/* Exact native7bd538bf instruction sequence and frame. Only its step CALL
 * selects the owned wrapper; local branches retain their original targets.
 */
xpan_pinpoint_move_copy:
.Ln7bd538bf: mov d0,d2
.Ln7bd538c0: movhu (0x703824c4),d0
.Ln7bd538c6: mov sp,a0
.Ln7bd538c7: inc4 a0
.Ln7bd538c8: mov sp,a1
.Ln7bd538c9: add 8,a1
.Ln7bd538cb: call xpan_pinpoint_get_step,[d2,d3,a2,a3],20
.Ln7bd538d0: cmp 0,d2
.Ln7bd538d2: beq .Ln7bd538e2
.Ln7bd538d4: cmp 1,d2
.Ln7bd538d6: beq .Ln7bd538ec
.Ln7bd538d8: cmp 2,d2
.Ln7bd538da: beq .Ln7bd538f9
.Ln7bd538dc: cmp 3,d2
.Ln7bd538de: beq .Ln7bd53906
.Ln7bd538e0: bra .Ln7bd53912
.Ln7bd538e2: mov (4,sp),a1
.Ln7bd538e4: mov sp,a0
.Ln7bd538e5: add 12,a0
.Ln7bd538e7: mov a1,(12,sp)
.Ln7bd538e9: mov d2,d0
.Ln7bd538ea: bra .Ln7bd53918
.Ln7bd538ec: mov (4,sp),d0
.Ln7bd538ee: mov sp,a0
.Ln7bd538ef: add 12,a0
.Ln7bd538f1: not d0
.Ln7bd538f3: inc d0
.Ln7bd538f4: mov d0,(12,sp)
.Ln7bd538f6: clr d0
.Ln7bd538f7: bra .Ln7bd53918
.Ln7bd538f9: mov sp,a0
.Ln7bd538fa: clr d0
.Ln7bd538fb: mov d0,(12,sp)
.Ln7bd538fd: mov (8,sp),d0
.Ln7bd538ff: add 12,a0
.Ln7bd53901: not d0
.Ln7bd53903: inc d0
.Ln7bd53904: bra .Ln7bd53918
.Ln7bd53906: mov (8,sp),a1
.Ln7bd53908: mov sp,a0
.Ln7bd53909: add 12,a0
.Ln7bd5390b: mov a1,(16,sp)
.Ln7bd5390d: clr d0
.Ln7bd5390e: mov d0,(12,sp)
.Ln7bd53910: bra .Ln7bd5391a
.Ln7bd53912: mov sp,a0
.Ln7bd53913: add 12,a0
.Ln7bd53915: clr d0
.Ln7bd53916: mov d0,(12,sp)
.Ln7bd53918: mov d0,(16,sp)
.Ln7bd5391a: mov sp,a1
.Ln7bd5391b: add 20,a1
.Ln7bd5391d: call native_point_clamp,[d2,d3,a2,a3],28
.Ln7bd53922: mov (20,sp),d0
.Ln7bd53924: mov d0,(0x7038269c)
.Ln7bd5392a: mov (24,sp),d0
.Ln7bd5392c: mov d0,(0x703826a0)
.Ln7bd53932: mov 1,d0
.Ln7bd53934: mov d0,(0x70382698)
.Ln7bd5393a: ret [d2],32

xpan_pinpoint_get_step:
        mov a1,a2
        call native_get_step,[a2,a3],20
        mov (a2),d0
        cmp 0,d0
        blt .Lstep_done
        cmp 4,d0
        bge .Lstep_done
        mov 4,d0
        mov d0,(a2)
.Lstep_done:
        ret [d2,d3,a2,a3],20
xpan_pinpoint_step_end:

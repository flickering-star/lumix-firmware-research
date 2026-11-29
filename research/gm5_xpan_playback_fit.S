/* Extend the original Playback validation and fit selectors for aspect0500.
 * New fit uses the native target modes:0=4:3,1=3:2,2=16:9. The original
 * output record, rotation handling and caller frame stay unchanged. Each
 * non0500 input replays the displaced native comparison and branch.
 */
        .text
        .am33_2
        .global xpan_playback_validate
        .global xpan_playback_fit_normal,xpan_playback_fit_rotated
        .global xpan_playback_fit_upright,xpan_playback_fit_end
        .extern validate_native_equal,validate_native_next
        .extern fit_normal_equal,fit_normal_next
        .extern fit_rotated_equal,fit_rotated_next
        .extern fit_upright_equal,fit_upright_next

xpan_playback_validate:
        cmp 0x0500,d0
        beq .Lvalidate_recognized
        cmp 0x0100,d0
        beq .Lvalidate_recognized
        jmp validate_native_next
.Lvalidate_recognized:
        jmp validate_native_equal

xpan_playback_fit_normal:
        cmp 0x0500,d3
        beq .Lwide
        cmp 0x0100,d3
        beq .Lnormal_equal
        jmp fit_normal_next
.Lnormal_equal:
        jmp fit_normal_equal

xpan_playback_fit_upright:
        cmp 0x0500,d3
        beq .Lwide
        cmp 0x0100,d3
        beq .Lupright_equal
        jmp fit_upright_next
.Lupright_equal:
        jmp fit_upright_equal

.Lwide:
        mov (52,sp),d0
        mov 32,d1
        mov 65,d2
        cmp 1,d0
        beq .Lwide_three_two
        cmp 2,d0
        bne .Lwide_scale
        mov 128,d1
        mov 195,d2
        bra .Lwide_scale
.Lwide_three_two:
        mov 36,d1
.Lwide_scale:
        mov (0x70a80aec),d0
        udf01 d1,d0
        clr d1
        mov d1,mdr
        divu d2,d0
        mov 1,d1
        movbu d1,(50,a2)
        mov d0,(56,a2)
        mov (0x70a80aec),d1
        sub d0,d1
        lsr 1,d1
        mov d1,(64,a2)
        ret [d2,d3,a2,a3],44

xpan_playback_fit_rotated:
        cmp 0x0500,d3
        beq .Lportrait
        cmp 0x0100,d3
        beq .Lrotated_equal
        jmp fit_rotated_next
.Lrotated_equal:
        jmp fit_rotated_equal
.Lportrait:
        mov (52,sp),d0
        mov 24,d1
        mov 65,d2
        cmp 1,d0
        beq .Lportrait_three_two
        cmp 2,d0
        bne .Lportrait_scale
        mov 18,d1
        bra .Lportrait_scale
.Lportrait_three_two:
        mov 64,d1
        mov 195,d2
.Lportrait_scale:
        mov (0x70a80aec),d0
        udf01 d1,d0
        clr d1
        mov d1,mdr
        divu d2,d0
        mov 1,d1
        movbu d1,(50,a2)
        mov d0,(52,a2)
        mov (0x70a80ae8),d1
        sub d0,d1
        lsr 1,d1
        mov d1,(60,a2)
        ret [d2,d3,a2,a3],44
xpan_playback_fit_end:

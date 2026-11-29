/* Guard the existing private controller Close while its session also owns
 * a native worker/completion job at raw+2432. Original allocator stays exact.
 * F0/20, A0CTRL. The displaced original prologue is replayed unchanged in ABI.
 */
        .text
        .am33_2
        .global lut_gm1_async_close,lut_gm1_async_close_end
        .extern lut_gm1_control_get,lut_gm1_session_view
        .extern original_close_worker,original_close_continue
lut_gm1_async_close:
        mov a0,a3
        call lut_gm1_control_get,[d2,d3,a2,a3],20
        cmp a3,d0
        bne .Loriginal
        cmp 0,d0
        beq .Loriginal
        mov (12,a3),d0
        cmp 2,d0
        bne .Loriginal
        mov a3,a0
        add 32,a0
        call lut_gm1_session_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Linvalid
        add 2432,d0
        mov d0,a0
        mov (a0),d0
        cmp 0,d0
        beq .Loriginal
        cmp 0x314a414c,d0
        bne .Linvalid
        mov (4,a0),d0
        mov (16,a0),d1
        or d1,d0
        mov (72,a0),d1
        or d1,d0
        mov (108,a0),d1
        or d1,d0
        cmp 0,d0
        beq .Loriginal
        mov -2,d0
        ret [d2,d3,a2,a3],20
.Linvalid:
        mov -18,d0
        ret [d2,d3,a2,a3],20
.Loriginal:
        mov a3,a0
        mov a0,a3
        call original_close_worker,[d2,d3,a2,a3],20
        jmp original_close_continue
lut_gm1_async_close_end:

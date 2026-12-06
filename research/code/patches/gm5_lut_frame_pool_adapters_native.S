/* Same F0/20 convention as original controller Load/Close. These run only
 * on the existing explicit Library worker. Original controller remains intact.
 */
        .text
        .am33_2
        .global lut_frame_pool_load,lut_frame_pool_controller_close
        .global lut_frame_pool_adapters_end
        .extern lut_frame_pool_open,lut_frame_pool_close
        .extern original_load,original_close,lut_ram_span
lut_frame_pool_load:
        mov a0,a3
        mov d0,d2
        mov d1,d3
        mov (0x70a0e9c0),d0
        mov a3,d1
        cmp d1,d0
        bne .Loriginal_load
        mov a3,d0
        mov 2496,d1
        call lut_ram_span,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        mov a3,a0
        mov (1804,a3),a1
        call lut_frame_pool_open,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
.Loriginal_load:
        mov a3,a0
        mov d2,d0
        mov d3,d1
        call original_load,[d2,d3,a2,a3],20
.Lreturn:
        ret [d2,d3,a2,a3],20
.Largs:
        mov -1,d0
        ret [d2,d3,a2,a3],20
lut_frame_pool_controller_close:
        mov a0,a3
        mov (0x70a0e9c0),d0
        mov a3,d1
        cmp d1,d0
        bne .Loriginal_close
        call lut_frame_pool_close,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
.Loriginal_close:
        mov a3,a0
        call original_close,[d2,d3,a2,a3],20
        ret [d2,d3,a2,a3],20
lut_frame_pool_adapters_end:

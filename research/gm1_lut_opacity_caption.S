/* GM1's actual adjustment-caption bitmap CALL has C0/28 frame. Redirect only
 * its loaded LUT Contrast3567 caption to native text. GM1 text uses F0/76,
 * whereas GM5's F0/60 painter is not ABI-compatible. Keep stock fallbacks.
 */
        .text
        .am33_2
        .global lut_gm1_caption,lut_gm1_caption_end
        .extern lut_gm1_opacity_read,lut_gm1_opacity_caption
        .extern native_bitmap_paint,native_text_paint
lut_gm1_caption:
        add -28,sp
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov a0,(12,sp)
        mov a1,(16,sp)
        mov mdr,d0
        mov d0,(20,sp)
        mov psw,d0
        mov d0,(24,sp)
        mov a0,d0
        cmp 3567,d0
        bne .Lstock
        movhu (0x7022506e),d0
        cmp 0x1003,d0
        beq .Lpage
        cmp 0x1004,d0
        bne .Lstock
.Lpage:
        movhu (0x702267d8),d0
        cmp 0,d0
        bne .Lstock
        movbu (0x702250fa),d0
        call lut_gm1_opacity_read,[d2,d3,a2,a3],20
        cmp -1,d0
        beq .Lstock
        add -32,sp
        clr d0
        mov d0,(4,sp)
        mov d0,(16,sp)
        mov d0,(20,sp)
        mov 4,d0
        mov d0,(8,sp)
        /* Native bitmap caller's foreground argument: entrySP+32. */
        mov (92,sp),d0
        mov d0,(12,sp)
        mov (36,sp),d0
        mov (40,sp),d1
        mov lut_gm1_opacity_caption,a0
        mov 1,a1
        call native_text_paint,[d2,d3,a2,a3],76
        add 32,sp
        add 28,sp
        ret [d2,d3],28
.Lstock:
        mov (24,sp),d0
        mov d0,psw
        mov (20,sp),d0
        mov d0,mdr
        mov (8,sp),d1
        mov (12,sp),a0
        mov (16,sp),a1
        mov (4,sp),d0
        add 28,sp
        jmp native_bitmap_paint
lut_gm1_caption_end:

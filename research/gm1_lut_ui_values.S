/* GM1's original E0/16 Photo Style parameter getter. A loaded user LUT
 * selected in the UI gets neutral Standard parameters (5,5,5,5,0).
 * Internal native style IDs keep their original meaning when the selected
 * UI style differs, or no owned loaded-cell mask authorizes the LUT.
 * No image-job, opacity, settings-bank or startup hook is included here.
 */
        .text
        .am33_2
        .global lut_gm1_ui_values,lut_gm1_ui_values_end
        .extern native_values_continue
        .ifndef GM1_UI_BYTES
        .equ GM1_UI_BYTES,320
        .endif
lut_gm1_ui_values:
        mov d0,d3
        mov a0,a2
        mov d1,d2
        extbu d2
        cmp 7,d2
        bcs .Lstock
        cmp 16,d2
        bhi .Lstock
        movbu (0x70101252),d0
        cmp d2,d0
        bne .Lstock
        mov (0x708f47a4),a0
        mov a0,d0
        and 3,d0
        bne .Lstock
        mov a0,d0
        cmp 0x70789490,d0
        bcs .Lstock
        cmp 0x708e187c-GM1_UI_BYTES,d0
        bhi .Lstock
        mov (a0),d0
        cmp 0x3149544c,d0
        bne .Lstock
        mov (4,a0),d0
        cmp a0,d0
        bne .Lstock
        mov (8,a0),d0
        cmp GM1_UI_BYTES,d0
        bne .Lstock
        mov (12,a0),d0
        cmp 288,d0
        bne .Lstock
        movhu (304,a0),d0
        sub 7,d2
        lsr d2,d0
        and 1,d0
        add 7,d2
        cmp 0,d0
        beq .Lstock
        mov 5,d0
        movbu d0,(a2)
        movbu d0,(1,a2)
        movbu d0,(2,a2)
        movbu d0,(3,a2)
        clr d0
        movbu d0,(4,a2)
        mov 5,d0
        ret [d2,d3,a2],16
.Lstock:
        mov a2,a0
        mov d3,d0
        cmp 19,d2
        jmp native_values_continue
lut_gm1_ui_values_end:

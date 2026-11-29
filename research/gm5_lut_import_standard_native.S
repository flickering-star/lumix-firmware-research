/* UI-owner adapter around the manager's existing completion Start call.
 * Same F0/20 ABI: A0job,D0operation,D1file/cell,A1options.
 * For an actual confirmed Load, request Standard using the original setter
 * before submitting work. Do not run it from a worker/IRQ/wrong owner.
 * Invalid/non-Load calls delegate unchanged to original validation.
 * This updates the setting/pending processing state, not an ISP drain fence.
 * No file access, allocation, boot hook, new persistent/RAM state or loop.
 */
        .text
        .am33_2
        .global lut_import_standard_start,lut_import_standard_end
        .extern original_completion_start,native_set_style,native_context,lut_ram_span
        .equ S,0x70a0e978

lut_import_standard_start:
        add -12,sp
        mov a0,a3
        mov d0,(4,sp)
        mov d1,d2
        mov a1,(8,sp)
        cmp 2,d0
        bne .Lforward
        mov (0x8050),d0
        cmp 0,d0
        bne .Lforward
        call native_context,[],0
        extbu d0
        cmp 0,d0
        bne .Lforward
        mov a3,d0
        mov 128,d1
        call lut_ram_span,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lforward
        mov (a3),d0
        cmp 0x314a414c,d0
        bne .Lforward
        mov (68,a3),d0
        cmp 0x31544355,d0
        bne .Lforward
        mov (4,a3),d0
        cmp 0,d0
        bne .Lforward
        mov (72,a3),d0
        cmp 0,d0
        bne .Lforward
        mov (88,a3),d0
        cmp 0,d0
        beq .Lforward
        mov (0x70a01d48),d1
        cmp d1,d0
        bne .Lforward
        mov (S+72),d0
        add 1792,d0
        mov a3,d1
        cmp d1,d0
        bne .Lforward
        mov (S+4),d0
        cmp 1,d0
        bne .Lforward
        mov (S+76),d0
        cmp 3,d0
        bne .Lforward
        movhu (0x70a1fa2c),d0
        cmp 0x10f0,d0
        bne .Lforward
        /* Reapply even when the visible setting is already Standard: the
         * owner reports a frozen/color-changed view after import from0 too.
         * Do not assume that setting0 proves the hardware path is quiescent. */
        clr d0
        call native_set_style,[d2,d3,a2],16
        movbu (0x701ad636),d0
        cmp 0,d0
        bne .Lstyle_failed
.Lforward:
        mov a3,a0
        mov (4,sp),d0
        mov d2,d1
        mov (8,sp),a1
        call original_completion_start,[d2,d3,a2,a3],20
        ret [d2,d3,a2,a3],32
.Lstyle_failed:
        mov -22,d0
        clr d1
        ret [d2,d3,a2,a3],32

lut_import_standard_end:

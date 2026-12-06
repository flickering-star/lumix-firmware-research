/* Original D2/4 caller; four local bytes own the outgoing nested CALL slot.
 * Preserve original reset/Custom6 restriction, then hide unregistered LUTs.
 */
        .text
        .am33_2
        .global lut_quick_rows,lut_quick_rows_end
        .extern native_all_rows,native_row_state
lut_quick_rows:
        add -4,sp
        call native_all_rows,[d2],4
        clr d2
.Lrow:
        movhu (0x70a0dec0),d1
        lsr d2,d1
        btst 1,d1
        bne .Lnext
        mov d2,d0
        add 7,d0
        mov 1,d1
        mov 0x70a0de00,a0
        call native_row_state,[d2,d3],8
.Lnext:
        inc d2
        cmp 10,d2
        bcs .Lrow
        mov 4,d0
        ret [d2],8
lut_quick_rows_end:

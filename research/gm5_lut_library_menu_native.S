/* LUT Library entry and ten-cell selector, CALLS event/draw callbacks.
 * Uses96bytes explicitly obtained by moving the original constant option list.
 * 0magic,4active,8cell,12parentScreen,16parentEvent,20parentList,
 * 24parentSelections(u16pair),28parentMode,32parentScroll,36cellRequest,
 * 40..95reserved for the later import/registration controller.
 * MENU/SET publishes a bounded selected-cell request, not a completed import.
 * No SD access, automatic loader, active-slot change or storage writer here.
 */
        .text
        .am33_2
        .global lut_library_setup_dispatch,lut_library_open,lut_library_event
        .global lut_library_draw,lut_library_text,lut_library_is_text
        .global lut_library_menu_end
        .extern native_setup_continue,native_setup_tail,native_set_type
        .extern native_get_type,native_screen,native_set_screen,native_list_bind
        .extern native_previous,native_next,native_refresh,native_parent_event
        .extern native_draw_left,native_draw_top,native_text_draw
        .extern lut_ui_text,lut_ui_is_text,lut_library_rows,lut_library_captions
        .extern lut_library_cell_labels,lut_library_selected_labels
        .equ state,0x70a0e978
        .equ magic,0x31534d4c

/* Whole original Setup dispatch frame remains C0/12. */
lut_library_setup_dispatch:
        movhu (0x701aeebe),d0
        cmp 182,d0
        bne .Lstock_setup
        call lut_library_open,[d2,d3,a2,a3],20
        clr d2
        mov 1,d3
        jmp native_setup_tail
.Lstock_setup:
        clr d3
        mov 65535,d2
        jmp native_setup_continue

/* Explicit menu entry, CALL F0/20. No file access or allocation on open. */
lut_library_open:
        mov (state),d0
        cmp magic,d0
        beq .Lopen_existing
        mov state,a0
        mov 24,d1
.Lfresh:
        mov (a0),d0
        cmp 0,d0
        bne .Lbusy
        inc4 a0
        sub 1,d1
        bne .Lfresh
        mov magic,d0
        mov d0,(state)
.Lopen_existing:
        mov (state+4),d0
        cmp 0,d0
        bne .Lbusy
        mov (state+8),d0
        cmp 10,d0
        bcs .Lvalid_cell
        clr d0
        mov d0,(state+8)
.Lvalid_cell:
        call native_screen,[],0
        mov d0,(state+12)
        call native_get_type,[],0
        mov d0,(state+16)
        mov (0x701aeec8),d0
        mov d0,(state+20)
        movhu (0x701aeebe),d0
        movhu d0,(state+24)
        movhu (0x701aeec0),d0
        movhu d0,(state+26)
        movbu (0x701aeec4),d0
        mov d0,(state+28)
        movbu (0x701aeed9),d0
        mov d0,(state+32)
        clr d0
        mov d0,(state+36)
        mov 209,d0
        call native_set_type,[d2],8
        mov lut_library_rows,a0
        mov (state+8),d1
        mov 0x10f0,d0
        call native_list_bind,[d2,a2],12
        mov 1,d0
        mov d0,(state+4)
        call native_refresh,[d2],8
        clr d0
        ret [d2,d3,a2,a3],20
.Lbusy:
        mov -2,d0
        ret [d2,d3,a2,a3],20

lut_library_event:
        movm [d2,d3,a2,a3],(sp)
        add -16,sp
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov a0,(12,sp)
        mov (state),d0
        cmp magic,d0
        bne .Levent_done
        mov (state+4),d0
        cmp 1,d0
        bne .Levent_done
        call native_screen,[],0
        cmp 0x10f0,d0
        bne .Levent_done
        mov (4,sp),d0
        cmp 0x0f000002,d0
        bne .Levent_done
        mov (8,sp),d0
        cmp 0x10003,d0
        blt .Lkey
        cmp 0x10006,d0
        bgt .Lkey
        sub 0x10000,d0
.Lkey:
        cmp 5,d0
        beq .Lprevious
        cmp 6,d0
        beq .Lnext
        cmp 14,d0
        beq .Lprevious
        cmp 15,d0
        beq .Lnext
        cmp 7,d0
        beq .Lselect
        cmp 8,d0
        beq .Lback
        /* Original Language/common-option Back key, table40388f2c. */
        cmp 10,d0
        beq .Lback
        cmp 11,d0
        beq .Lback
        cmp 3,d0
        beq .Lback
        cmp 2,d0
        ble .Lleave_shutter
        bra .Levent_done
.Lprevious:
        movhu (0x701aeebe),d0
        mov 1,d1
        mov lut_library_rows,a0
        call native_previous,[d2,d3,a2,a3],20
        bra .Lcell_changed
.Lnext:
        movhu (0x701aeebe),d0
        mov 1,d1
        mov lut_library_rows,a0
        call native_next,[d2,d3,a2],16
.Lcell_changed:
        cmp 10,d0
        bcc .Levent_done
        mov d0,(state+8)
        movhu d0,(0x701aeebe)
        clr d0
        mov d0,(state+36)
        bra .Lrefresh
.Lselect:
        movhu (0x701aeebe),d0
        cmp 10,d0
        bcc .Levent_done
        mov d0,(state+8)
        inc d0
        mov d0,(state+36)
.Lrefresh:
        call native_refresh,[d2],8
.Levent_done:
        ret [d2,d3,a2,a3],32
.Lback:
        call .Lrestore_parent,[d2,d3,a2,a3],20
        bra .Lrefresh
.Lleave_shutter:
        call .Lrestore_parent,[d2,d3,a2,a3],20
        mov (4,sp),d0
        mov (8,sp),d1
        mov (12,sp),a0
        add 16,sp
        movm (sp),[d2,d3,a2,a3]
        jmp native_parent_event
.Lrestore_parent:
        mov (state+16),d0
        call native_set_type,[d2],8
        mov (state+12),d0
        call native_set_screen,[],0
        mov (state+20),d0
        mov d0,(0x701aeec8)
        movhu (state+24),d0
        movhu d0,(0x701aeebe)
        movhu (state+26),d0
        movhu d0,(0x701aeec0)
        mov (state+28),d0
        movbu d0,(0x701aeec4)
        mov (state+32),d0
        movbu d0,(0x701aeed9)
        clr d0
        mov d0,(state+4)
        mov d0,(state+36)
        ret [d2,d3,a2,a3],20

/* Native text producer: five rows/page, selected cell and empty/loaded state.
 * This is a render callback, not proof of display-worker publication/LCD pixels.
 */
lut_library_draw:
        movm [d2,d3,a2,a3],(sp)
        add -28,sp
        mov (state),d0
        cmp magic,d0
        bne .Ldraw_done
        mov (state+4),d0
        cmp 1,d0
        bne .Ldraw_done
        call native_screen,[],0
        cmp 0x10f0,d0
        bne .Ldraw_done
        mov (state+8),d2
        cmp 10,d2
        bcc .Ldraw_done
        call native_draw_left,[],0
        add 24,d0
        mov d0,(20,sp)
        call native_draw_top,[],0
        add 18,d0
        mov d0,a3
        mov 8012,d0
        call lut_library_text,[],0
        mov (20,sp),d0
        mov a3,d1
        call .Ldraw_line,[d2,d3],32
        mov 0,d3
        cmp 5,d2
        bcs .Lpage
        mov 5,d3
.Lpage:
        mov d3,(24,sp)
        add 40,a3
.Lrow:
        mov lut_library_cell_labels,a1
        cmp d2,d3
        bne .Llabel
        mov lut_library_selected_labels,a1
.Llabel:
        mov d3,d0
        asl2 d0
        mov (d0,a1),a0
        mov (20,sp),d0
        mov a3,d1
        call .Ldraw_line,[d2,d3],32
        movhu (0x70a0dec0),d0
        lsr d3,d0
        btst 1,d0
        beq .Lempty
        mov 8014,d0
        bra .Lvalue
.Lempty:
        mov 8013,d0
.Lvalue:
        call lut_library_text,[],0
        mov (20,sp),d0
        add 238,d0
        mov a3,d1
        call .Ldraw_line,[d2,d3],32
        add 32,a3
        inc d3
        mov (24,sp),d0
        add 5,d0
        cmp d0,d3
        bcs .Lrow
        mov 8015,d0
        call lut_library_text,[],0
        mov (20,sp),d0
        mov a3,d1
        call .Ldraw_line,[d2,d3],32
.Ldraw_done:
        ret [d2,d3,a2,a3],44
.Ldraw_line:
        clr d2
        mov d2,(4,sp)
        mov 4,d2
        mov d2,(8,sp)
        mov 2,d2
        mov d2,(12,sp)
        clr d2
        mov d2,(16,sp)
        mov d2,(20,sp)
        mov 1,a1
        call native_text_draw,[d2,d3,a2,a3],60
        ret [d2,d3],32

lut_library_is_text:
        mov d0,d1
        exthu d1
        sub 8012,d1
        cmp 4,d1
        bcc .Lclass_stock
        mov 1,d0
        retf [],0
.Lclass_stock:
        jmp lut_ui_is_text
lut_library_text:
        mov d0,d1
        exthu d1
        sub 8012,d1
        cmp 4,d1
        bcc .Ltext_stock
        asl2 d1
        mov lut_library_captions,a0
        mov (d1,a0),a0
        retf [],0
.Ltext_stock:
        jmp lut_ui_text
lut_library_menu_end:

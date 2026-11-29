/* Private GM5 Photo Style interaction experiment. The image-processing
 * connection is a separate, unfinished part of the EIR implementation.
 * State occupies the reviewed 40-byte part of the relocated UI table group:
 * active:u8, reserved:u8, selected:u16, saved record:12, text scratch:24.
 */
        .text
        .am33_2
        .global eir_ui_open_parameter
        .global eir_ui_parent_backup
        .global eir_ui_parent_cancel
        .global eir_ui_event
        .global eir_ui_text
        .global eir_ui_is_text
        .global eir_ui_draw
        .global eir_ui_interaction_code_end
        .global eir_ui_style_names
        .global eir_ui_style_icons
        .global eir_ui_style_small_icons
        .global eir_ui_text_pointers
        .extern gm5_parameter_open_continue
        .extern gm5_parent_backup_continue
        .extern gm5_parent_cancel_continue
        .extern gm5_stock_ui_event
        .extern gm5_stock_text_continue
        .extern gm5_stock_is_text_continue
        .extern gm5_stock_photo_draw
        .extern gm5_memcpy
        .extern gm5_screen
        .extern gm5_refresh
        .extern gm5_return_photo
        .extern gm5_style_pending
        .extern gm5_text_draw
        .extern gm5_draw_top
        .extern gm5_draw_left
        .extern eir_calibration_init
        .extern eir_menu_event

        .equ state,0x70a0dea8
        .equ parent,0x70a0de78
        .equ record,0x7bfb263c

/* Extend the ORIGINAL parent screen's settings transaction. Native entry
 * backs up ten six-byte style records; native cancel restores those60bytes.
 * Our extra12bytes are saved at that same entry and restored at that same
 * cancel, including an unknown tag. No new settings bank or RAM area is used.
 * The displaced loads are replayed and original parent frames are retained.
 */
eir_ui_parent_backup:
        mov parent,a0
        mov record,a1
        mov 12,d0
        call gm5_memcpy,[a2,a3],8
        mov 1,d0
        movbu d0,(parent+12)
        clr d0
        movbu d0,(state)
        movhu (0x70a1fc48),d0
        jmp gm5_parent_backup_continue

eir_ui_parent_cancel:
        movbu (parent+12),d0
        cmp 1,d0
        bne .Lparent_cancel_replay
        mov record,a0
        mov parent,a1
        mov 12,d0
        call gm5_memcpy,[a2,a3],8
        call gm5_style_pending,[],0
        clr d0
        movbu d0,(parent+12)
        movbu d0,(state)
.Lparent_cancel_replay:
        movhu (0x7001e10a),d0
        jmp gm5_parent_cancel_continue

/* Original CALL [],4 frame is retained. Seven displaced bytes are replayed.
 * Other style/parameter combinations do not initialize or edit our record.
 */
eir_ui_open_parameter:
        extbu d0
        clr d1
        movbu d1,(state)
        cmp 4,d0
        bne .Lopen_replay
        movbu (0x701ad636),d1
        cmp 7,d1
        bne .Lopen_replay
        mov record,a0
        call eir_calibration_init,[a2],8
        mov state+4,a0
        mov record,a1
        mov 12,d0
        call gm5_memcpy,[a2,a3],8
        mov 1,d0
        movbu d0,(state)
        clr d0
        movhu d0,(state+2)
        mov 4,d0
.Lopen_replay:
        movhu d0,(0x70a1fc48)
        jmp gm5_parameter_open_continue

/* Same indirect CALLS convention as the stock screen event handler. */
eir_ui_event:
        movm [d2,d3,a2,a3],(sp)
        add -16,sp
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov a0,(12,sp)
        movbu (state),d2
        cmp 1,d2
        bne .Levent_delegate
        movbu (0x701ad636),d2
        cmp 7,d2
        bne .Levent_leave
        call gm5_screen,[],0
        cmp 0x1004,d0
        bne .Levent_leave
        mov (4,sp),d0
        cmp 0x0f000002,d0
        beq .Levent_key
        cmp 0x0f000010,d0
        beq .Levent_touch
        bra .Levent_delegate
.Levent_key:
        mov (8,sp),d0
        cmp 0x10003,d0
        blt .Lkey_normal
        cmp 0x10006,d0
        bgt .Lkey_normal
        sub 0x10000,d0
.Lkey_normal:
        mov 16,d1
        cmp 3,d0
        beq .Levent_decrease
        cmp 4,d0
        beq .Levent_increase
        cmp 5,d0
        beq .Levent_previous
        cmp 6,d0
        beq .Levent_next
        mov 256,d1
        cmp 14,d0
        beq .Levent_decrease
        cmp 15,d0
        beq .Levent_increase
        cmp 16,d0
        beq .Levent_decrease
        cmp 17,d0
        beq .Levent_increase
        cmp 30,d0
        beq .Levent_decrease
        cmp 31,d0
        beq .Levent_increase
        cmp 7,d0
        beq .Levent_accept
        cmp 8,d0
        beq .Levent_cancel
        cmp 11,d0
        beq .Levent_cancel
        /* Half/full shutter events cancel the editor before the native
         * handler receives them. Their original meanings are retained. */
        cmp 2,d0
        ble .Levent_cancel_delegate
        bra .Levent_done
.Levent_touch:
        mov (8,sp),d0
        cmp 0,d0
        bne .Levent_done
        mov (12,sp),a0
        movhu (16,a0),d0
        cmp 0x1602,d0
        beq .Ltouch_decrease
        cmp 0x1603,d0
        beq .Ltouch_increase
        cmp 0x160a,d0
        beq .Levent_cancel
        cmp 0x160b,d0
        beq .Levent_accept
        cmp 0x160f,d0
        beq .Ltouch_last
        sub 0x1604,d0
        cmp 0,d0
        blt .Levent_done
        cmp 3,d0
        bgt .Levent_done
        bra .Ltouch_selected
.Ltouch_last:
        mov 4,d0
.Ltouch_selected:
        movhu d0,(state+2)
        bra .Levent_refresh
.Ltouch_decrease:
        mov 16,d1
        bra .Levent_decrease
.Ltouch_increase:
        mov 16,d1
        bra .Levent_increase
.Levent_next:
        clr d0
        bra .Levent_edit
.Levent_previous:
        mov 1,d0
        bra .Levent_edit
.Levent_decrease:
        mov 2,d0
        bra .Levent_edit
.Levent_increase:
        mov 3,d0
.Levent_edit:
        mov record,a0
        mov state+2,a1
        call eir_menu_event,[d2,d3,a2,a3],20
        call gm5_style_pending,[],0
.Levent_refresh:
        call gm5_refresh,[d2],8
.Levent_done:
        ret [d2,d3,a2,a3],32
.Levent_cancel:
        mov record,a0
        mov state+4,a1
        mov 12,d0
        call gm5_memcpy,[a2,a3],8
.Levent_accept:
        clr d0
        movbu d0,(state)
        call gm5_style_pending,[],0
        mov 1,d0
        call gm5_return_photo,[d2],8
        bra .Levent_done
.Levent_cancel_delegate:
        mov record,a0
        mov state+4,a1
        mov 12,d0
        call gm5_memcpy,[a2,a3],8
        call gm5_style_pending,[],0
.Levent_leave:
        clr d0
        movbu d0,(state)
.Levent_delegate:
        mov (4,sp),d0
        mov (8,sp),d1
        mov (12,sp),a0
        add 16,sp
        movm (sp),[d2,d3,a2,a3]
        jmp gm5_stock_ui_event

/* The native resource classifier treats IDs >=3507 as bitmap resources.
 * Explicitly classify only our new IDs (and EIR's renamed fifth-row caption)
 * as text, so stock width/height/layout paths reach the UTF-16 resolver.
 * Replay the displaced EXTHU/CMP before the stock conditional branch.
 */
eir_ui_is_text:
        exthu d0
        cmp 0x1cae,d0
        bne .Lclass_new
        movbu (0x702d23c6),d1
        cmp 7,d1
        beq .Lclass_yes
.Lclass_new:
        mov d0,d1
        sub 7800,d1
        cmp 0,d1
        blt .Lclass_stock
        cmp 8,d1
        ble .Lclass_yes
        sub 10,d1
        cmp 0,d1
        blt .Lclass_stock
        cmp 4,d1
        bgt .Lclass_stock
.Lclass_yes:
        mov 1,d0
        retf [],0
.Lclass_stock:
        cmp 2191,d0
        jmp gm5_stock_is_text_continue

/* Extended text lookup, retaining the stock no-frame function convention.
 * Numeric scratch is consumed synchronously
 * by the drawing task, as with the stock text scratch ring.
 */
eir_ui_text:
        mov d0,d1
        exthu d1
        cmp 0x1cae,d1
        bne .Ltext_new
        movbu (0x702d23c6),d1
        cmp 7,d1
        bne .Ltext_stock
        mov 7801,d0
.Ltext_new:
        mov d0,d1
        exthu d1
        sub 7800,d1
        cmp 0,d1
        blt .Ltext_stock
        cmp 8,d1
        bgt .Ltext_numeric
        asl2 d1
        mov eir_ui_text_pointers,a0
        mov (d1,a0),a0
        retf [],0
.Ltext_numeric:
        sub 10,d1
        cmp 0,d1
        blt .Ltext_stock
        cmp 4,d1
        bgt .Ltext_stock
        add d1,d1
        mov record,a0
        movhu (d1,a0),d0
        cmp 16384,d0
        ble .Ltext_bound
        clr d0
.Ltext_bound:
        mov 10000,d1
        mul d1,d0
        add 2048,d0
        lsr 12,d0
        mov state+16,a0
        .macro digit divisor,offset
        clr d1
1:      cmp \divisor,d0
        blt 2f
        sub \divisor,d0
        inc d1
        bra 1b
2:      add 48,d1
        movhu d1,(\offset,a0)
        .endm
        digit 10000,0
        mov 46,d1
        movhu d1,(2,a0)
        digit 1000,4
        digit 100,6
        digit 10,8
        digit 1,10
        clr d1
        movhu d1,(12,a0)
        /* MUL uses MDR, also the fast-return register. Return through the
         * saved call address after arithmetic instead of the clobbered MDR. */
        ret [],0
.Ltext_stock:
        mov d0,d1
        exthu d1
        cmp 7773,d1
        jmp gm5_stock_text_continue

/* Renderer callback: stock screens retain their original complete renderer.
 * Calibration uses the native UTF-16 text renderer with explicit coordinates,
 * font selector4 and the existing display state. No host-drawn caption pixels.
 */
eir_ui_draw:
        movm [d2,d3,a2,a3],(sp)
        add -20,sp
        movbu (state),d0
        cmp 1,d0
        bne .Ldraw_stock
        movbu (0x702d23c6),d0
        cmp 7,d0
        bne .Ldraw_stock
        call gm5_screen,[],0
        cmp 0x1004,d0
        bne .Ldraw_stock
        call gm5_draw_left,[],0
        add 24,d0
        mov d0,a2
        call gm5_draw_top,[],0
        add 18,d0
        mov d0,a3
        mov 7801,d0
        call eir_ui_text,[],0
        mov a0,d0
        mov d0,(16,sp)
        mov a2,d0
        mov a3,d1
        mov (16,sp),a0
        call .Ldraw_line,[d2,d3],32
        add 34,a3
        clr d2
.Ldraw_row:
        mov d2,d0
        add 7802,d0
        call eir_ui_text,[],0
        mov a0,(16,sp)
        mov a2,d0
        mov a3,d1
        mov (16,sp),a0
        call .Ldraw_line,[d2,d3],32
        mov d2,d0
        add 7810,d0
        call eir_ui_text,[],0
        mov a0,(16,sp)
        mov a2,d0
        add 252,d0
        mov a3,d1
        mov (16,sp),a0
        call .Ldraw_line,[d2,d3],32
        movhu (state+2),d0
        cmp d2,d0
        bne .Ldraw_no_cursor
        mov 7808,d0
        call eir_ui_text,[],0
        mov a0,(16,sp)
        mov a2,d0
        sub 20,d0
        mov a3,d1
        mov (16,sp),a0
        call .Ldraw_line,[d2,d3],32
.Ldraw_no_cursor:
        add 30,a3
        inc d2
        cmp 5,d2
        blt .Ldraw_row
        mov 7807,d0
        call eir_ui_text,[],0
        mov a0,(16,sp)
        mov a2,d0
        mov a3,d1
        mov (16,sp),a0
        call .Ldraw_line,[d2,d3],32
        ret [d2,d3,a2,a3],36
.Ldraw_stock:
        add 20,sp
        movm (sp),[d2,d3,a2,a3]
        jmp gm5_stock_photo_draw

/* Text pointer A0, rotation1, font4 and stock unselected-text palette index2.
 * The caller provides24bytes of locals plus two saved registers. */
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
        call gm5_text_draw,[d2,d3,a2,a3],60
        ret [d2,d3],32

eir_ui_interaction_code_end:
        .balign 4
eir_ui_style_names:
        .hword 0,0x352,1,0x353,2,0x354,3,0x355
        .hword 4,0x356,5,0x357,6,0x358,7,7800,65535,0
eir_ui_style_icons:
        .hword 0,0x9aa,1,0x9ac,2,0x1618,3,0x1617
        .hword 4,0x9ab,5,0x1619,6,0x9a9,7,0x9aa,65535,0
eir_ui_style_small_icons:
        .hword 0,0x9ae,1,0x9b0,2,0x161c,3,0x161b
        .hword 4,0x9af,5,0x161d,6,0x9ad,7,0x9ae,65535,0
eir_ui_text_pointers:
        .long .Lname,.Ltitle,.Lleak_r,.Lleak_g,.Lgain_ir
        .long .Lgain_r,.Lgain_g,.Lhint,.Lcursor
/* UTF-16 ASCII captions, independent of the camera's selected language. */
.Lname:    .hword 69,73,82,0
.Ltitle:   .hword 69,73,82,32,99,97,108,105,98,114,97,116,105,111,110,0
.Lleak_r:  .hword 73,82,32,108,101,97,107,97,103,101,32,82,0
.Lleak_g:  .hword 73,82,32,108,101,97,107,97,103,101,32,71,0
.Lgain_ir: .hword 73,82,32,103,97,105,110,0
.Lgain_r:  .hword 86,105,115,105,98,108,101,32,82,32,103,97,105,110,0
.Lgain_g:  .hword 86,105,115,105,98,108,101,32,71,32,103,97,105,110,0
.Lhint:    .hword 65,114,114,111,119,115,58,32,102,105,110,101,32,32,68,105,97,108,58,32,99,111,97,114,115,101,0
.Lcursor:  .hword 62,0

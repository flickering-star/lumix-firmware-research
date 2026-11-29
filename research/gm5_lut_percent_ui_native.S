/* LUT-only percentage editor. Uses the existing16-byte UI state reserve:
 * C0mask:u16,C2flags:u8 (bit0active,bit1parent backup valid,high4bits index),
 * C3saved child value:u8,C4..CFparent12-byte strength record backup.
 * Settings tail263C:10percent bytes +LS tag. No SD, allocation or NOR writer.
 * Editor is connected to UI events, not yet to the rendering-table selector.
 */
        .text
        .am33_2
        .global lut_percent_init,lut_percent_get,lut_percent_open
        .global lut_percent_parent_backup,lut_percent_parent_cancel
        .global lut_percent_event,lut_percent_draw,lut_percent_code_end
        .extern native_memcpy,native_screen,native_refresh,native_return_photo
        .extern native_style_pending,native_stock_event,native_open_parameter
        .extern native_open_continue,native_backup_continue,native_cancel_continue
        .extern native_stock_draw,native_draw_left,native_draw_top,native_text_draw
        .extern lut_ui_text
        .equ state,0x70a0dec0
        .equ flags,state+2
        .equ child_value,state+3
        .equ parent_copy,state+4
        .equ record,0x7bfb263c

/* A0=12-byte strength record. CALL F0/20. Return0valid /1reset to100%. */
lut_percent_init:
        mov a0,a2
        call .Lrecord_valid,[d2,d3,a2,a3],20
        cmp 1,d0
        beq .Linit_valid
        mov a2,a0
        mov 10,d1
        mov 100,d0
.Ldefault:
        movbu d0,(a0)
        inc a0
        sub 1,d1
        bne .Ldefault
        mov 0x4c53,d0
        movhu d0,(a0)
        mov 1,d0
        ret [d2,d3,a2,a3],20
.Linit_valid:
        clr d0
        ret [d2,d3,a2,a3],20

/* A0=record,D0=index. Pure getter returns100 for invalid record/index.
 * No rendering/task/boot path mutates a setting just by reading a value. */
lut_percent_get:
        cmp 10,d0
        bcc .Lget_default
        mov d0,d3
        mov a0,a2
        call .Lrecord_valid,[d2,d3,a2,a3],20
        cmp 1,d0
        bne .Lget_default
        add d3,a2
        movbu (a2),d0
        ret [d2,d3,a2,a3],20
.Lget_default:
        mov 100,d0
        ret [d2,d3,a2,a3],20
.Lrecord_valid:
        movhu (10,a0),d0
        cmp 0x4c53,d0
        bne .Lrecord_bad
        mov 10,d1
.Lrecord_byte:
        movbu (a0),d0
        cmp 100,d0
        bhi .Lrecord_bad
        inc a0
        sub 1,d1
        bne .Lrecord_byte
        mov 1,d0
        ret [d2,d3,a2,a3],20
.Lrecord_bad:
        clr d0
        ret [d2,d3,a2,a3],20

/* Retain original parent-entry frame and displaced load. Backup BEFORE any
 * initialization, so parent cancel restores unknown/old record bytes exactly. */
lut_percent_parent_backup:
        mov parent_copy,a0
        mov record,a1
        mov 12,d0
        call native_memcpy,[a2,a3],8
        mov 2,d0
        movbu d0,(flags)
        movhu (0x70a1fc48),d0
        jmp native_backup_continue
lut_percent_parent_cancel:
        movbu (flags),d0
        and 2,d0
        beq .Lcancel_replay
        mov record,a0
        mov parent_copy,a1
        mov 12,d0
        call native_memcpy,[a2,a3],8
        call native_style_pending,[],0
        clr d0
        movbu d0,(flags)
.Lcancel_replay:
        movhu (0x7001e10a),d0
        jmp native_cancel_continue

/* Original CALL [],4; replay its displaced EXTBU/MOVHU and continue. */
lut_percent_open:
        extbu d0
        movbu (flags),d1
        and 254,d1
        movbu d1,(flags)
        cmp 4,d0
        bne .Lopen_replay
        movbu (0x701ad636),d1
        cmp 7,d1
        blt .Lopen_replay
        cmp 16,d1
        bgt .Lopen_replay
        sub 7,d1
        asl 4,d1
        or 1,d1
        movbu (flags),d0
        and 2,d0
        or d0,d1
        movbu d1,(flags)
        mov record,a0
        call lut_percent_init,[d2,d3,a2,a3],20
        movbu (flags),d0
        lsr 4,d0
        mov record,a0
        call lut_percent_get,[d2,d3,a2,a3],20
        movbu d0,(child_value)
        mov 4,d0
.Lopen_replay:
        movhu d0,(0x70a1fc48)
        jmp native_open_continue

/* Actual callback uses CALLS: owns register save and a nested-call slot. */
lut_percent_event:
        movm [d2,d3,a2,a3],(sp)
        add -16,sp
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov a0,(12,sp)
        movbu (flags),d2
        and 1,d2
        beq .Lparent_event
        movbu (flags),d0
        lsr 4,d0
        cmp 10,d0
        bcc .Lleave
        add 7,d0
        movbu (0x701ad636),d1
        cmp d1,d0
        bne .Lleave
        call native_screen,[],0
        cmp 0x1004,d0
        bne .Lleave
        mov (4,sp),d0
        cmp 0x0f000002,d0
        beq .Leditor_key
        cmp 0x0f000010,d0
        beq .Leditor_touch
        bra .Ldelegate
.Leditor_key:
        mov (8,sp),d0
        cmp 0x10003,d0
        blt .Lnormal_key
        cmp 0x10006,d0
        bgt .Lnormal_key
        sub 0x10000,d0
.Lnormal_key:
        mov 1,d3
        cmp 3,d0
        beq .Ldecrease
        cmp 4,d0
        beq .Lincrease
        mov 10,d3
        cmp 14,d0
        beq .Ldecrease
        cmp 15,d0
        beq .Lincrease
        cmp 16,d0
        beq .Ldecrease
        cmp 17,d0
        beq .Lincrease
        cmp 30,d0
        beq .Ldecrease
        cmp 31,d0
        beq .Lincrease
        cmp 7,d0
        beq .Laccept
        cmp 8,d0
        beq .Lcancel
        cmp 11,d0
        beq .Lcancel
        cmp 2,d0
        ble .Lleave
        bra .Ldone
.Leditor_touch:
        mov (8,sp),d0
        cmp 0,d0
        bne .Ldone
        mov (12,sp),a0
        movhu (16,a0),d0
        mov 1,d3
        cmp 0x1602,d0
        beq .Ldecrease
        cmp 0x1603,d0
        beq .Lincrease
        cmp 0x160a,d0
        beq .Lcancel
        cmp 0x160b,d0
        beq .Laccept
        bra .Ldone
.Ldecrease:
        clr d0
        sub d3,d0
        mov d0,d3
.Lincrease:
        movbu (flags),d2
        lsr 4,d2
        mov d2,d0
        mov record,a0
        call lut_percent_get,[d2,d3,a2,a3],20
        add d3,d0
        cmp 0,d0
        bge .Lbound_high
        clr d0
.Lbound_high:
        cmp 100,d0
        ble .Lstore
        mov 100,d0
.Lstore:
        mov record,a0
        add d2,a0
        movbu d0,(a0)
        call native_style_pending,[],0
        bra .Lrefresh
.Lcancel:
        call .Lrestore_child,[d2,d3,a2,a3],20
.Laccept:
        movbu (flags),d0
        and 254,d0
        movbu d0,(flags)
        call native_style_pending,[],0
        mov 1,d0
        call native_return_photo,[d2],8
        bra .Ldone
.Lleave:
        call .Lrestore_child,[d2,d3,a2,a3],20
        call native_style_pending,[],0
        bra .Ldelegate

/* Parent: up/down opens the only visible row, never the stock filter editor.
 * Original style navigation and parent accept/cancel retain their handlers. */
.Lparent_event:
        movbu (0x701ad636),d0
        cmp 7,d0
        blt .Ldelegate
        cmp 16,d0
        bgt .Ldelegate
        call native_screen,[],0
        cmp 0x1003,d0
        bne .Ldelegate
        mov (4,sp),d0
        cmp 0x0f000002,d0
        beq .Lparent_key
        cmp 0x0f000010,d0
        bne .Ldelegate
        mov (12,sp),a0
        movhu (16,a0),d0
        cmp 0x160f,d0
        beq .Lparent_touch_open
        cmp 0x1602,d0
        blt .Ldelegate
        cmp 0x1607,d0
        ble .Ldone
        cmp 0x1609,d0
        beq .Ldone
        cmp 0x1610,d0
        beq .Ldone
        bra .Ldelegate
.Lparent_touch_open:
        mov (8,sp),d0
        cmp 0,d0
        bne .Ldone
        bra .Lopen_loaded
.Lparent_key:
        mov (8,sp),d0
        cmp 5,d0
        beq .Lopen_loaded
        cmp 6,d0
        beq .Lopen_loaded
        cmp 0x10005,d0
        beq .Lopen_loaded
        cmp 0x10006,d0
        bne .Ldelegate
.Lopen_loaded:
        movbu (0x701ad636),d0
        sub 7,d0
        movhu (state),d1
        lsr d0,d1
        and 1,d1
        beq .Ldone
        mov 4,d0
        call native_open_parameter,[],4
.Lrefresh:
        call native_refresh,[d2],8
.Ldone:
        ret [d2,d3,a2,a3],32
.Ldelegate:
        mov (4,sp),d0
        mov (8,sp),d1
        mov (12,sp),a0
        add 16,sp
        movm (sp),[d2,d3,a2,a3]
        jmp native_stock_event

/* Restore the saved cell, even if an external screen/style transition occurred.
 * Corrupted index flags never permit an out-of-record byte write. */
.Lrestore_child:
        movbu (flags),d0
        mov d0,d1
        and 254,d1
        movbu d1,(flags)
        and 1,d0
        beq .Lrestore_done
        lsr 4,d1
        cmp 10,d1
        bcc .Lrestore_done
        mov record,a0
        add d1,a0
        movbu (child_value),d0
        cmp 100,d0
        bls .Lrestore_store
        mov 100,d0
.Lrestore_store:
        movbu d0,(a0)
.Lrestore_done:
        ret [d2,d3,a2,a3],20

/* Native text renderer, one value. No host-painted LCD or new framebuffer.
 * Stock render callback is retained outside this exact child screen. */
lut_percent_draw:
        movm [d2,d3,a2,a3],(sp)
        add -20,sp
        movbu (flags),d0
        and 1,d0
        beq .Ldraw_stock
        call native_screen,[],0
        cmp 0x1004,d0
        bne .Ldraw_stock
        movbu (flags),d0
        lsr 4,d0
        cmp 10,d0
        bcc .Ldraw_stock
        mov d0,d2
        movbu (0x702d23c6),d1
        sub 7,d1
        cmp d1,d0
        bne .Ldraw_stock
        call native_draw_left,[],0
        add 24,d0
        mov d0,a2
        call native_draw_top,[],0
        add 18,d0
        mov d0,a3
        mov d2,d0
        add 7900,d0
        call lut_ui_text,[],0
        mov a2,d0
        mov a3,d1
        call .Ldraw_line,[d2,d3],32
        add 54,a3
        mov 7910,d0
        call lut_ui_text,[],0
        mov a2,d0
        mov a3,d1
        call .Ldraw_line,[d2,d3],32
        mov d2,d0
        mov record,a0
        call lut_percent_get,[d2,d3,a2,a3],20
        add 7911,d0
        call lut_ui_text,[],0
        mov a2,d0
        add 252,d0
        mov a3,d1
        call .Ldraw_line,[d2,d3],32
        add 60,a3
        mov .Lhint,a0
        mov a2,d0
        mov a3,d1
        call .Ldraw_line,[d2,d3],32
        ret [d2,d3,a2,a3],36
.Ldraw_stock:
        add 20,sp
        movm (sp),[d2,d3,a2,a3]
        jmp native_stock_draw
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
lut_percent_code_end:
        .balign 2
.Lhint:
        .hword 65,114,114,111,119,115,58,32,49,37,32,32,68,105,97,108,58,32,49,48,37,0

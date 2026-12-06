/* Lazy native-owned GM1 Photo Style tables. CALL F0/20, A0=original
 * style/parameter/numeric rows ->A0=owned counterpart or unchanged input.
 * CPU0 kernel allocation, retained until reset. Original style-list
 * terminator aux word owns it; all five initialized descriptors are checked.
 * No image-buffer hole, SD access, persistent writer or new boot entry.
 * UI rendering, setting new IDs and capture hooks are separate work.
 */
        .text
        .am33_2
        .global lut_gm1_ui_rows,lut_gm1_ui_supported,lut_gm1_ui_styles
        .global lut_gm1_ui_tables_end
        .extern native_cpu_lock,native_cpu_unlock,native_heap_allocate
        .extern native_style_mode,native_style_continue,native_supported_continue
        .extern native_row_state
        .equ OLD,0x708f4768
        .equ OWNER,0x708f47a4
        .equ HEAP_STATE,0x708e91b0
        .equ HEAP_START,0x7078947c
        .equ HEAP_END,0x708e187c
        .equ MAGIC,0x3149544c
        .ifndef GM1_UI_BYTES
        .equ GM1_UI_BYTES,320
        .endif

lut_gm1_ui_rows:
        /* Inline literal adapters may interrupt an active SETLB loop.
         * Preserve LIR/LAR and MDR with the native architectural save. */
        movm [other],(sp)
        mov a0,a3
        mov 16,d3
        cmp OLD,a3
        beq .Lknown
        mov 160,d3
        cmp OLD+64,a3
        beq .Lknown
        mov 208,d3
        cmp OLD+112,a3
        bne .Lreturn
.Lknown:
        mov (0x8050),d0
        cmp 0,d0
        bne .Lreturn
        /* Literal accesses can precede kernel initialization. Do not enter
         * its lock until both the original heap and CPU0 context exist. */
        mov (HEAP_STATE),d0
        cmp HEAP_START,d0
        bne .Lreturn
        mov (0x93f00030),d0
        cmp 0x7be2ce04,d0
        bne .Lreturn
        add -16,sp
        mov sp,a0
        inc4 a0
        call native_cpu_lock,[],0
        mov (OWNER),a2
        cmp 0,a2
        bne .Lvalidate
        /* Original heap initialization and descriptors must exist. */
        mov (HEAP_STATE),d0
        cmp HEAP_START,d0
        bne .Lunlock
        .irp address,0x708f4754,0x708f6294,0x708f63dc,0x708f64f4
        mov (\address),d0
        cmp OLD,d0
        bne .Lunlock
        .endr
        mov (0x708f475c),d0
        cmp OLD+64,d0
        bne .Lunlock
        mov GM1_UI_BYTES,d0
        call native_heap_allocate,[d2,d3,a2,a3],16
        mov a0,a2
        cmp 0,a2
        beq .Lunlock
        mov MAGIC,d0
        mov d0,(a2)
        mov a2,(4,a2)
        mov GM1_UI_BYTES,d0
        mov d0,(8,a2)
        mov 288,d0
        mov d0,(12,a2)
        mov OLD,a0
        mov a2,a1
        add 16,a1
        mov 14,d1
.Lstyles_copy:
        mov (a0),d0
        mov d0,(a1)
        inc4 a0
        inc4 a1
        sub 1,d1
        bne .Lstyles_copy
        mov 7,d2
.Lnew_styles:
        movhu d2,(a1)
        mov 1,d0
        movbu d0,(2,a1)
        movbu d0,(3,a1)
        clr d0
        mov d0,(4,a1)
        add 8,a1
        inc d2
        cmp 17,d2
        blt .Lnew_styles
        mov 65535,d0
        mov d0,(a1)
        clr d0
        mov d0,(4,a1)
        mov OLD+64,a0
        mov a2,a1
        add 160,a1
        mov 36,d1
.Lcontrols_copy:
        mov (a0),d0
        mov d0,(a1)
        inc4 a0
        inc4 a1
        sub 1,d1
        bne .Lcontrols_copy
        clr d0
        mov d0,(304,a2)
        mov 0x0a0a0a0a,d0
        mov d0,(308,a2)
        mov d0,(312,a2)
        mov 0x0a0a,d0
        mov d0,(316,a2)
        .if GM1_UI_BYTES > 320
        clr d0
        .irp offset,320,324,328,332
        mov d0,(\offset,a2)
        .endr
        .endif
.Lvalidate:
        mov a2,d0
        and 3,d0
        bne .Lunlock
        mov a2,d0
        cmp HEAP_START+20,d0
        bcs .Lunlock
        cmp HEAP_END-GM1_UI_BYTES,d0
        bhi .Lunlock
        mov (a2),d0
        cmp MAGIC,d0
        bne .Lunlock
        mov (4,a2),d0
        mov a2,d1
        cmp d1,d0
        bne .Lunlock
        mov (8,a2),d0
        cmp GM1_UI_BYTES,d0
        bne .Lunlock
        mov (12,a2),d0
        cmp 288,d0
        bne .Lunlock
        mov a2,d1
        add 16,d1
        .irp address,0x708f4754,0x708f6294,0x708f63dc,0x708f64f4
        mov (\address),d0
        cmp OLD,d0
        beq .Laccept_\address
        cmp d1,d0
        bne .Lunlock
.Laccept_\address:
        .endr
        mov (0x708f475c),d0
        cmp OLD+64,d0
        beq .Lpublish
        mov a2,d1
        add 160,d1
        cmp d1,d0
        bne .Lunlock
.Lpublish:
        mov a2,d0
        add 16,d0
        .irp address,0x708f4754,0x708f6294,0x708f63dc,0x708f64f4
        mov d0,(\address)
        .endr
        mov a2,d0
        add 160,d0
        mov d0,(0x708f475c)
        mov a2,(OWNER)
        mov a2,a3
        add d3,a3
.Lunlock:
        mov (4,sp),d0
        call native_cpu_unlock,[],0
        add 16,sp
.Lreturn:
        movm (sp),[other]
        mov a3,a0
        ret [d2,d3,a2,a3],20

/* Same CALLS-owned4B frame as original4020f958. Existing IDs keep their
 * original capability query; loaded LUT IDs7..16 inherit Standard's query.
 * This callback never allocates and rejects uninitialized/foreign owners.
 */
lut_gm1_ui_supported:
        add -4,sp
        cmp 7,d0
        bcs .Lstock_supported
        cmp 16,d0
        bhi .Lstock_supported
        sub 7,d0
        mov d0,d1
        mov (OWNER),a0
        mov a0,d0
        and 3,d0
        bne .Lunsupported
        mov a0,d0
        cmp HEAP_START+20,d0
        bcs .Lunsupported
        cmp HEAP_END-GM1_UI_BYTES,d0
        bhi .Lunsupported
        mov (a0),d0
        cmp MAGIC,d0
        bne .Lunsupported
        mov (4,a0),d0
        mov a0,a1
        cmp a1,d0
        bne .Lunsupported
        mov (8,a0),d0
        cmp GM1_UI_BYTES,d0
        bne .Lunsupported
        mov (12,a0),d0
        cmp 288,d0
        bne .Lunsupported
        movhu (304,a0),d0
        lsr d1,d0
        and 1,d0
        beq .Lunsupported
        clr d0
.Lstock_supported:
        mov 0x700fd4cc,a0
        jmp native_supported_continue
.Lunsupported:
        clr d0
        ret [],4

/* Wrap original availability body. Its own frame is nested unchanged;
 * afterward empty LUT cells stay hidden even in a disabled camera mode.
 */
lut_gm1_ui_styles:
        call .Loriginal_styles,[a2],8
        mov OLD,a0
        call lut_gm1_ui_rows,[d2,d3,a2,a3],20
        mov a0,d0
        cmp OLD,d0
        beq .Lstyles_return
        mov 0,a2
.Lhide_empty:
        mov (OWNER),a0
        movhu (304,a0),d1
        mov a2,d0
        lsr d0,d1
        and 1,d1
        bne .Lhide_next
        mov a2,d0
        add 7,d0
        mov 1,d1
        mov (OWNER),a0
        add 16,a0
        call native_row_state,[d2,d3],8
.Lhide_next:
        inc a2
        mov a2,d0
        cmp 10,d0
        blt .Lhide_empty
.Lstyles_return:
        ret [a2],8
.Loriginal_styles:
        call native_style_mode,[d2],8
        jmp native_style_continue
lut_gm1_ui_tables_end:

/* Diagnostic only: four last-stage records in otherwise unused owned core
 * padding. Core layout is32root + UI336@32 + CTRL128@384 + Library6144@544;
 * Library ends6688, footer is8188. Trace uses6720..6975 only.
 * CALL F0/20: A0=CTRL, D0=stage1lock/2begin/3post/4unlock, D1=raw status.
 * Validate the registered original8192-byte core lease with IRQs masked;
 * no write follows an invalid/unowned/shared lease or mismatched controller.
 * No allocator, native producer, SD, startup, MMIO or persistent-log edit.
 */
        .text
        .am33_2
        .global lut_gm1_producer_trace,lut_gm1_producer_trace_end
        .extern trace_exclusive_view
        .equ HOME,0x708f52f0
        .equ MAGIC,0x3152544c
lut_gm1_producer_trace:
        add -16,sp
        mov d0,d2
        mov d1,(4,sp)
        mov a0,(12,sp)
        mov psw,d0
        mov d0,(8,sp)
        mov (0x8050),d0
        cmp 0,d0
        bne .Ltrace_return
        cmp 1,d2
        bcs .Ltrace_return
        cmp 4,d2
        bhi .Ltrace_return
        and 63487,psw
        mov HOME,a0
        call trace_exclusive_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Ltrace_return
        cmp 8192,d1
        bne .Ltrace_return
        mov d0,a2
        mov (a2),d0
        cmp 0x31434c4c,d0
        bne .Ltrace_return
        mov (4,a2),d0
        cmp a2,d0
        bne .Ltrace_return
        mov (8,a2),d0
        cmp 8192,d0
        bne .Ltrace_return
        mov (12,a2),d0
        cmp 1,d0
        bne .Ltrace_return
        mov (8188,a2),d0
        cmp 0x31434c4c,d0
        bne .Ltrace_return
        mov a2,d0
        add 384,d0
        mov (12,sp),a3
        cmp a3,d0
        bne .Ltrace_return
        mov (a3),d0
        cmp 0x31434d47,d0
        bne .Ltrace_return
        mov (4,a3),d0
        cmp a3,d0
        bne .Ltrace_return
        mov (8,a3),d0
        cmp 128,d0
        bne .Ltrace_return
        mov a2,a1
        add 6720,a1
        mov (a1),d0
        cmp MAGIC,d0
        beq .Ltrace_ready
        mov a1,a0
        mov 64,d1
        clr d0
.Ltrace_zero:
        mov d0,(a0)
        inc4 a0
        sub 1,d1
        bne .Ltrace_zero
        mov MAGIC,d0
        mov d0,(a1)
.Ltrace_ready:
        mov (4,a1),d0
        inc d0
        mov d0,(4,a1)
        mov d2,(8,a1)
        mov (4,sp),d1
        mov d1,(12,a1)
        mov d2,d1
        asl 5,d1
        mov a1,a0
        add d1,a0
        mov d0,(a0)
        mov (4,sp),d0
        mov d0,(4,a0)
        mov (28,a3),d0
        mov d0,(8,a0)
        mov (20,a3),d0
        mov d0,(12,a0)
        mov (24,a3),d0
        mov d0,(16,a0)
        mov (76,a3),d0
        mov d0,(20,a0)
        movbu (0x70101252),d0
        mov d0,(24,a0)
        mov (68,a3),d0
        mov d0,(28,a0)
        /* Retain the native sender task separately for every stage. A later
         * busy caller must not erase the last post/unlock caller identity. */
        mov d2,d1
        asl2 d1
        mov a1,a0
        add 12,a0
        add d1,a0
        mov (0x708e90fc),d0
        mov d0,(a0)
.Ltrace_return:
        mov (8,sp),d0
        mov d0,psw
        ret [d2,d3,a2,a3],36
lut_gm1_producer_trace_end:

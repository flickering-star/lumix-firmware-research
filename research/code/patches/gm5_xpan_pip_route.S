/* Camera notification1e006 has an original classifier DATA slot. At that
 * slot A0=message+4, D2 is saved by native CALL[d2]/4, and MDR is its return.
 * Divert only immutable kind2/65:24 frames to our camera event20d. All other
 * frames tail-enter their original classifier case, without a second post.
 * No native instruction, startup/task/SD descriptor or executor is patched.
 */
        .text
        .am33_2
        .global xpan_pip_classify,xpan_pip_dispatch,xpan_pip_route_end
        .extern native_frame_classify,native_event_unhandled,pip_native_7bd2baf6

        .macro qualify_frame bad
        mov (4,a0),a1
        cmp 0,a1
        beq \bad
        mov (128,a1),d0
        cmp 2,d0
        bne \bad
        mov (100,a1),d0
        cmp 65,d0
        bne \bad
        mov (104,a1),d0
        cmp 24,d0
        bne \bad
        .endm

        .macro restore_classify
        mov (16,sp),d1
        mov d1,psw
        mov (4,sp),d1
        mov (8,sp),a0
        mov (12,sp),a1
        add 20,sp
        .endm

xpan_pip_classify:
        add -20,sp
        mov d1,(4,sp)
        mov a0,(8,sp)
        mov a1,(12,sp)
        mov psw,d1
        mov d1,(16,sp)
        qualify_frame .Lclassify_native
        restore_classify
        mov 0x020d,d0
        retf [d2],4
.Lclassify_native:
        restore_classify
        jmp native_frame_classify

/* Original camera event dispatcher has A3=message and CALL[d2,a2,a3]/20.
 * Its unused20d slot still behaves as native-unhandled for every other
 * notification. On ours, retain native acceptance, allocation, queue and
 * completion/error paths in the owned copy. Original class101 is considered
 * handled after acceptance regardless of its D0: this returns the same1.
 */
xpan_pip_dispatch:
        mov a3,a0
        mov (4,a0),d0
        cmp 0x1e006,d0
        bne .Levent_native
        inc4 a0
        qualify_frame .Levent_native
        mov a3,a0
        call pip_native_7bd2baf6,[d2,d3,a2,a3],32
        mov 1,d0
        ret [d2,a2,a3],20
.Levent_native:
        jmp native_event_unhandled
xpan_pip_route_end:

/* The native size producer owns twelve mutable rows. Preserve those rows and
 * every native filter, then publish a separate, native-heap-owned 3x5 matrix.
 * Each original group of four gains its corresponding 65:24 size. New choices
 * inherit the native format bit and are unavailable when any original choice
 * in that size group is unavailable or uses the native RAW-only 0x4000 form.
 * No initializer, heap implementation, settings writer or filesystem changes.
 */
        .text
        .am33_2
        .global xpan_size_list,xpan_size_refresh,xpan_size_producer
        .global xpan_size_aspect_filter,xpan_size_matrix_code_end
        .extern native_cpu_lock,native_cpu_unlock,native_heap_allocate
        .extern native_size_producer_resume
        .extern native_size_aspect_resume
        .extern native_aspect_list_helper

xpan_size_list:
        mov -1,d1
xpan_size_refresh:
        mov a0,a3
        cmp SIZE_OLD,a3
        bne .Lreturn
        mov (0x8050),d0
        cmp 0,d0
        bne .Lreturn
        add -16,sp
        mov d1,(8,sp)
        clr d0
        mov d0,(12,sp)
        mov sp,a0
        inc4 a0
        call native_cpu_lock,[],0
        mov (SIZE_OWNER),a2
        cmp 0,a2
        bne .Lvalidate
INITIAL_DESCRIPTOR_CHECKS
        /* The original picture-record shim prepares its extended table only
         * after 0500 is selected. Quick Menu needs those records while any
         * aspect is selected. Prepare that same guarded owner before exposing
         * a single new size ID. These native CPU mask helpers nest safely:
         * the inner restore retains the outer interrupt mask. */
        mov ASPECT_OLD,a0
        call native_aspect_list_helper,[d2,d3,a2,a3],20
        cmp ASPECT_OLD,a0
        beq .Lunlock
        mov 160,d0
        call native_heap_allocate,[d2,d3,a2,a3],16
        mov a0,a2
        cmp 0,a2
        beq .Lunlock
        mov 1,d0
        mov d0,(12,sp)
        mov 0x31515853,d0
        mov d0,(a2)
        mov a2,(4,a2)
        mov 160,d0
        mov d0,(8,a2)
        mov 128,d0
        mov d0,(12,a2)
        mov 0xceaea7ac,d0
        mov d0,(144,a2)
        clr d0
        mov d0,(148,a2)
        mov d0,(152,a2)
        mov d0,(156,a2)
.Lvalidate:
        mov a2,d0
        and 3,d0
        bne .Lunlock
        cmp HEAP_START+20,a2
        bcs .Lunlock
        cmp HEAP_END-160,a2
        bhi .Lunlock
        mov (a2),d0
        cmp 0x31515853,d0
        bne .Lunlock
        mov (4,a2),d0
        mov a2,d1
        cmp d1,d0
        bne .Lunlock
        mov (8,a2),d0
        cmp 160,d0
        bne .Lunlock
        mov (12,a2),d0
        cmp 128,d0
        bne .Lunlock
        mov (144,a2),d0
        cmp 0xceaea7ac,d0
        bne .Lunlock
        mov a2,d1
        add 16,d1
REUSE_DESCRIPTOR_CHECKS
        mov (12,sp),d0
        cmp 0,d0
        bne .Laspect_ready
        mov ASPECT_OLD,a0
        call native_aspect_list_helper,[d2,d3,a2,a3],20
        cmp ASPECT_OLD,a0
        beq .Lunlock
.Laspect_ready:
        mov (8,sp),d0
        cmp -1,d0
        bne .Lpolicy
        mov (12,sp),d0
        cmp 0,d0
        beq .Lpublish
        clr d0
.Lpolicy:
        clr d1
        cmp 1,d0
        bne .Lpolicy_done
        mov 1,d1
        movbu (CROSS_UI_KIND),d0
        cmp 1,d0
        bne .Lpolicy_done
        movbu (CROSS_UI_FLAG),d0
        cmp 0,d0
        beq .Lpolicy_done
        clr d1
.Lpolicy_done:
        mov d1,(148,a2)
        mov SIZE_OLD,a0
        mov a2,a1
        add 16,a1
        clr d3
.Lgroup:
        mov 4,d2
.Lcopy_native:
        mov (a0),d0
        mov d0,(a1)
        inc4 a0
        inc4 a1
        mov (a0),d0
        mov d0,(a1)
        inc4 a0
        inc4 a1
        sub 1,d2
        bne .Lcopy_native
        /* The original producer's 4:3 fallback supplies the three native
         * size restrictions when the actual selected aspect is 0500. In
         * single-aspect menus only the new column remains selectable. */
        movhu (SIZE_ASPECT),d0
        cmp 0x0500,d0
        bne .Lavailability_start
        mov (148,a2),d0
        cmp 0,d0
        bne .Lavailability_start
        mov a1,a3
        add -32,a3
        mov 4,d2
.Lhide_fallback:
        mov 1,d0
        movbu d0,(2,a3)
        add 8,a3
        sub 1,d2
        bne .Lhide_fallback
.Lavailability_start:
        mov a0,a3
        add -32,a3
        mov 4,d1
        mov 4,d2
        mov (148,a2),d0
        cmp 0,d0
        bne .Lavailability
        movhu (SIZE_ASPECT),d0
        cmp 0x0500,d0
        bne .Lunavailable
        mov 1,d2
.Lavailability:
        movhu (a3),d0
        and 0x4000,d0
        bne .Lunavailable
        movbu (2,a3),d0
        cmp 4,d0
        bne .Lunavailable
        add 8,a3
        sub 1,d2
        bne .Lavailability
        bra .Lnew_id
.Lunavailable:
        mov 1,d1
.Lnew_id:
        mov 0x0510,d2
        cmp 0,d3
        beq .Lformat
        mov 0x050b,d2
        cmp 1,d3
        beq .Lformat
        mov 0x0502,d2
.Lformat:
        mov a0,a3
        add -32,a3
        movhu (a3),d0
        and 0x8000,d0
        or d0,d2
        movhu d2,(a1)
        movhu (2,a3),d0
        and 0xff00,d0
        or d1,d0
        movhu d0,(2,a1)
        clr d0
        mov d0,(4,a1)
        add 8,a1
        inc d3
        cmp 3,d3
        blt .Lgroup
        mov 65535,d0
        mov d0,(a1)
        clr d0
        mov d0,(4,a1)
.Lpublish:
        mov a2,a3
        add 16,a3
PUBLISH_DESCRIPTORS
        mov a2,(SIZE_OWNER)
.Lunlock:
        mov (4,sp),d0
        call native_cpu_unlock,[],0
        add 16,sp
.Lreturn:
        mov a3,a0
        ret [d2,d3,a2,a3],20

/* Keep the complete original producer and every return path. The displaced
 * count load is replayed before a native CALL to its unchanged continuation.
 * Refresh/publish only after that entire native invocation has returned. */
xpan_size_producer:
        add -8,sp
        mov d1,(4,sp)
        movbu (NATIVE_SIZE_COUNT),d3
        call native_size_producer_resume,[d2,d3,a2,a3],NATIVE_PRODUCER_FRAME
SAVE_NATIVE_OUTPUTS
        mov (32,sp),d1
        mov SIZE_OLD,a0
        call xpan_size_refresh,[d2,d3,a2,a3],20
RESTORE_NATIVE_OUTPUTS
        add 8,sp
        ret [d2,d3,a2,a3],NATIVE_PRODUCER_FRAME

/* Treat 0500 as the existing 4:3 availability source in this producer only.
 * Its twelve original records/filters are retained. The owned matrix maps
 * those restrictions onto the new column without changing the saved aspect. */
xpan_size_aspect_filter:
        add -12,sp
        mov d1,(4,sp)
        mov psw,d1
        mov d1,(8,sp)
        movhu (SIZE_ASPECT),d0
        cmp 0x0500,d0
        bne .Laspect_resume
        mov 0x0100,d0
.Laspect_resume:
        mov (8,sp),d1
        mov d1,psw
        mov (4,sp),d1
        add 12,sp
        jmp native_size_aspect_resume

CONSUMER_ADAPTERS
xpan_size_matrix_code_end:

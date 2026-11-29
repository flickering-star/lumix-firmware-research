/* Lazy native-owned mutable aspect list. A0=original aspect list or another
 * native list; CALL F0/20 ->A0=expanded list or unchanged input on refusal.
 * One640B allocation from CPU0's ORIGINAL kernel heap lives until reset.
 * Original initialized terminator aux word owns the pointer; four existing
 * descriptor references publish the completed list. No fixed RAM hole, image
 * buffer, flash write, SD access or new startup entry point is used.
 * Native CPU critical helpers protect the per-CPU heap and publication.
 */
        .text
        .am33_2
        .global aspect_65_menu_list
        .global aspect_65_list_bind
        .global aspect_65_menu_list_end
        .global aspect_65_menu_module_end
        .extern native_cpu_lock,native_cpu_unlock,native_heap_allocate
        .extern native_screen_set,stock_bind_resume
        .equ OLD,0x70a0c688
        .equ OWNER,0x70a0c6ac
        .equ HEAP_START,0x7089fabc
        .equ HEAP_END,0x709f7ebc
        .equ MAGIC,0x35365341

aspect_65_menu_list:
        mov a0,a3
        cmp OLD,a3
        bne .Lreturn
        mov (0x8050),d0
        cmp 0,d0
        bne .Lreturn
        add -16,sp
        mov sp,a0
        inc4 a0
        call native_cpu_lock,[],0
        mov (OWNER),a2
        cmp 0,a2
        bne .Lvalidate
        /* Refuse foreign descriptors before claiming memory. */
        mov (0x70a0c014),d0
        cmp OLD,d0
        bne .Lunlock
        mov (0x70a0c3e4),d0
        cmp OLD,d0
        bne .Lunlock
        mov (0x70a0d854),d0
        cmp OLD,d0
        bne .Lunlock
        mov (0x70a12b44),d0
        cmp OLD,d0
        bne .Lunlock
        mov 640,d0
        call native_heap_allocate,[d2,d3,a2,a3],16
        mov a0,a2
        cmp 0,a2
        beq .Lunlock
        mov MAGIC,d0
        mov d0,(a2)
        mov a2,(4,a2)
        mov 640,d0
        mov d0,(8,a2)
        mov 48,d0
        mov d0,(12,a2)
        mov OLD,a0
        mov a2,a1
        add 16,a1
        mov 8,d1
.Lcopy:
        mov (a0),d0
        mov d0,(a1)
        inc4 a0
        inc4 a1
        sub 1,d1
        bne .Lcopy
        mov 0x01040500,d0
        mov d0,(48,a2)
        clr d0
        mov d0,(52,a2)
        mov 65535,d0
        mov d0,(56,a2)
        clr d0
        mov d0,(60,a2)
        mov 0xcac9acbe,d0
        mov d0,(64,a2)
        clr d0
        mov d0,(68,a2)
        mov d0,(72,a2)
        mov d0,(76,a2)
        /* This separate mutable UI table has24 original16B records. Keep
         * their current native tags and append five JPEG records BEFORE
         * its new terminator. The original table remains untouched. */
        mov 0x70a7d094,a0
        mov a2,a1
        add 80,a1
        mov 96,d1
.Lcopy_records:
        mov (a0),d0
        mov d0,(a1)
        inc4 a0
        inc4 a1
        sub 1,d1
        bne .Lcopy_records
        mov .Lnew_records,a0
        mov 24,d1
.Lcopy_new_records:
        mov (a0),d0
        mov d0,(a1)
        inc4 a0
        inc4 a1
        sub 1,d1
        bne .Lcopy_new_records
.Lvalidate:
        mov a2,d0
        and 3,d0
        bne .Lunlock
        mov a2,d0
        cmp HEAP_START+20,d0
        bcs .Lunlock
        cmp HEAP_END-640,d0
        bhi .Lunlock
        mov (a2),d0
        cmp MAGIC,d0
        bne .Lunlock
        mov (4,a2),d0
        mov a2,d1
        cmp d1,d0
        bne .Lunlock
        mov (8,a2),d0
        cmp 640,d0
        bne .Lunlock
        mov (12,a2),d0
        cmp 48,d0
        bne .Lunlock
        mov (64,a2),d0
        cmp 0xcac9acbe,d0
        bne .Lunlock
        /* Reuse must not overwrite an unrelated descriptor binding. */
        mov a2,d1
        add 16,d1
        mov (0x70a0c014),d0
        cmp OLD,d0
        beq .Ldescriptor_two
        cmp d1,d0
        bne .Lunlock
.Ldescriptor_two:
        mov (0x70a0c3e4),d0
        cmp OLD,d0
        beq .Ldescriptor_three
        cmp d1,d0
        bne .Lunlock
.Ldescriptor_three:
        mov (0x70a0d854),d0
        cmp OLD,d0
        beq .Ldescriptor_four
        cmp d1,d0
        bne .Lunlock
.Ldescriptor_four:
        mov (0x70a12b44),d0
        cmp OLD,d0
        beq .Lpublish
        cmp d1,d0
        bne .Lunlock
.Lpublish:
        mov a2,a3
        add 16,a3
        mov a3,(0x70a0c014)
        mov a3,(0x70a0c3e4)
        mov a3,(0x70a0d854)
        mov a3,(0x70a12b44)
        mov a2,(OWNER)
.Lunlock:
        mov (4,sp),d0
        call native_cpu_unlock,[],0
        add 16,sp
.Lreturn:
        mov a3,a0
        ret [d2,d3,a2,a3],20

/* Original401286ce D0screen/D1selection/A0rows; CALL A0/12.
 * Replay the complete displaced prefix, then resolve only the aspect list.
 * All other callers keep their original rows and original continuation. */
aspect_65_list_bind:
        mov a0,a2
        mov d1,d2
        exthu d0
        call native_screen_set,[],0
        /* Quick Menu binds its size/aspect parent rather than the aspect
         * rows directly. Initialize the same shared children on first use. */
        cmp 0x70a10068,a2
        beq .Lquick_bind
        mov a2,a0
        call aspect_65_menu_list,[d2,d3,a2,a3],20
        mov a0,a2
        jmp stock_bind_resume
.Lquick_bind:
        mov OLD,a0
        call aspect_65_menu_list,[d2,d3,a2,a3],20
        jmp stock_bind_resume
aspect_65_menu_list_end:
        .balign 4,0xff
.Lnew_records:
        .hword 0x0510
        .byte 2,0
        .hword 0x0500,0,8095,7773,4160,1536
        .hword 0x050b
        .byte 1,0
        .hword 0x0500,0,8095,7773,3120,1152
        .hword 0x0502
        .byte 0,0
        .hword 0x0500,0,8095,7773,2080,768
        .hword 0x850b
        .byte 1,0
        .hword 0x0500,1,8095,7773,3120,1152
        .hword 0x8502
        .byte 0,0
        .hword 0x0500,1,8095,7773,2080,768
        .hword 65535
        .zero 14
aspect_65_menu_module_end:

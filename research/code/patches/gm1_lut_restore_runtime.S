/* One restore owner shared by GM1 startup and explicit Library opening.
 * Both follow GM5's order: ensure owned runtime, read internal banks, release
 * temporary ownership, then select a restored choice. Never access SD/write.
 * F0/20 runtime(D0desired) ->D0status,D1mask. Completion is bound to the
 * currently validated3072B session; existing Open zeros the complete session.
 */
        .text
        .am33_2
        .global lut_gm1_durable_library_open,lut_gm1_restore_runtime
        .global lut_gm1_durable_library_open_end
        .extern previous_library_open,lut_gm1_library_ensure,lut_gm1_library_get
        .extern lut_gm1_durable_resolve,lut_gm1_control_open,lut_image_view
        .extern lut_gm1_store_restore,lut_gm1_store_restore_cleanup,lut_gm1_store_release
        .extern native_set_style,native_style_dirty
        .equ S,0x708f52c8
        .equ RESTORED,3056
        .equ RESTORE_MAGIC,0x3153524c

lut_gm1_durable_library_open:
        call previous_library_open,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Oreturn
        movbu (0x70101252),d0
        call lut_gm1_restore_runtime,[d2,d3,a2,a3],20
        cmp 0,d0
        blt .Oerror
        clr d0
.Oreturn:
        ret [d2,d3,a2,a3],20
.Oerror:
        mov d0,(S+88)
        mov 6,d1
        mov d1,(S+76)
        /* Keep the real open page/Back/touch lifetime on restore refusal. */
        clr d0
        ret [d2,d3,a2,a3],20

lut_gm1_restore_runtime:
        add -12,sp
        mov d0,(4,sp)
        call lut_gm1_library_ensure,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Rinvalid
        mov d0,a3
        mov a3,a0
        call lut_gm1_durable_resolve,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Rreturn
        call lut_gm1_control_open,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Rreturn
        mov (12,a3),a0
        add 32,a0
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Rinvalid
        cmp 3072,d1
        bne .Rinvalid
        mov d0,a2
        mov (RESTORED,a2),d0
        cmp RESTORE_MAGIC,d0
        beq .Rcheck_session
        cmp 0,d0
        bne .Rinvalid
        mov (RESTORED+4,a2),d0
        mov (RESTORED+8,a2),d1
        or d1,d0
        mov (RESTORED+12,a2),d1
        or d1,d0
        cmp 0,d0
        bne .Rinvalid
        /* Restore cleanup owns its workspace/gate until the original API
         * succeeds. Retry that ownership before considering another read. */
        mov (104,a3),d0
        cmp 2,d0
        bne .Rbegin
        mov a3,a0
        call lut_gm1_store_restore_cleanup,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Rreturn
        mov a3,a0
        call lut_gm1_store_release,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Rreturn
.Rbegin:
        mov (0x708f47a4),a0
        movhu (304,a0),d0
        cmp 0,d0
        bne .Rstamp
        /* A native stock choice such as Vivid also has to be temporarily
         * Standard: the empty-registry restore API requires that exact state. */
        clr d0
        call native_set_style,[d2,d3],12
        mov a3,a0
        call lut_gm1_store_restore,[d2,d3,a2,a3],20
        mov d0,(8,sp)
        mov (36,a3),d0
        cmp 0,d0
        bne .Rretained
        mov a3,a0
        call lut_gm1_store_release,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Rselect_error
.Rretained:
        mov (8,sp),d0
        cmp 0,d0
        blt .Rselect_error
        mov (36,a3),d0
        cmp 0,d0
        bne .Rinvalid
.Rstamp:
        mov a2,(RESTORED+4,a2)
        mov (12,a3),d0
        mov d0,(RESTORED+8,a2)
        mov 1,d0
        mov d0,(RESTORED+12,a2)
        mov RESTORE_MAGIC,d0
        mov d0,(RESTORED,a2)
        clr d0
.Rselect_error:
        mov d0,(8,sp)
        mov (4,sp),d2
        cmp 16,d2
        bhi .Rstandard
        cmp 7,d2
        bcs .Rselect
        /* Kind2 uses native internal numeric IDs, as in the existing
         * GM1 style guard. A normal custom selection requires its cell bit. */
        mov (0x700fcec8),d0
        cmp 2,d0
        beq .Rselect
        mov d2,d0
        sub 7,d0
        mov (0x708f47a4),a0
        movhu (304,a0),d1
        lsr d0,d1
        and 1,d1
        bne .Rselect
.Rstandard:
        clr d2
.Rselect:
        mov d2,d0
        call native_set_style,[d2,d3],12
        call native_style_dirty,[],0
        mov (8,sp),d0
        bra .Rmask
.Rcheck_session:
        mov (RESTORED+4,a2),d0
        cmp a2,d0
        bne .Rinvalid
        mov (RESTORED+8,a2),d0
        mov (12,a3),d1
        cmp d1,d0
        bne .Rinvalid
        mov (RESTORED+12,a2),d0
        cmp 1,d0
        bne .Rinvalid
        /* An existing completed runtime keeps the current UI selection. */
        clr d0
.Rmask:
        mov (0x708f47a4),a0
        movhu (304,a0),d1
        ret [d2,d3,a2,a3],32
.Rinvalid:
        mov -18,d0
.Rreturn:
        clr d1
        ret [d2,d3,a2,a3],32
lut_gm1_durable_library_open_end:

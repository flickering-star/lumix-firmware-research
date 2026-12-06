/* Explicit Library opening only, CALL F0/20. No startup or SD scan.
 * Existing opener owns UI lifetime. Resolve pending mutation first, then open
 * the real controller. Restore only when no live cells exist, using Standard.
 */
        .text
        .am33_2
        .global lut_gm1_durable_library_open,lut_gm1_durable_library_open_end
        .extern previous_library_open,lut_gm1_library_get,lut_gm1_control_open
        .extern lut_gm1_durable_resolve,lut_gm1_import_standard
        .extern lut_gm1_store_restore,lut_gm1_store_release
        .equ S,0x708f52c8
lut_gm1_durable_library_open:
        call previous_library_open,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Oreturn
        call lut_gm1_library_get,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Oinvalid
        mov d0,a3
        mov d0,a0
        call lut_gm1_durable_resolve,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Oerror
        call lut_gm1_control_open,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Oerror
        mov (0x708f47a4),a0
        movhu (304,a0),d0
        cmp 0,d0
        bne .Oready
        call lut_gm1_import_standard,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Oerror
        mov a3,a0
        call lut_gm1_store_restore,[d2,d3,a2,a3],20
        mov d0,d3
        mov (36,a3),d0
        cmp 0,d0
        bne .Oretained
        mov a3,a0
        call lut_gm1_store_release,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Oerror
.Oretained:
        mov d3,d0
        cmp 0,d0
        blt .Oerror
.Oready:
        clr d0
.Oreturn:
        ret [d2,d3,a2,a3],20
.Oinvalid:
        mov -18,d0
.Oerror:
        mov d0,(S+88)
        mov 6,d1
        mov d1,(S+76)
        /* Keep the already-open native page/Back lifetime intact. The normal
         * draw callback shows the error phase; touch setup still proceeds. */
        clr d0
        ret [d2,d3,a2,a3],20
lut_gm1_durable_library_open_end:

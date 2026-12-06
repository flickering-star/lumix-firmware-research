/* GM1 Library mutation controller, public CALL F0/20.
 * adopt(A0CTRL,D0cell,A1actual LDS candidate); clear(A0CTRL,D0cell).
 * resolve(A0Library) retries publication/cleanup without re-parsing/writing.
 * T=Library+4928,256B owned metadata after the24B native touch backup.
 * 0DGT1,4phase0idle/1prepared/2snapshot/3writing/4durable/5published/6abort,
 * 8op1import2clear,12cell,16primary,20cleanup,24planned epoch,28bank sequence,
 * 32owned candidate64,96BORROWED old cell64 (never Release),160UTF16name32,
 * 192ASCII name16,208prior epoch,212mask,216raw,220format,224trygate,
 * 228Library owner,232selected file index,236..255reserved.
 * Slow parsing stays in the existing explicit UI worker before adopt entry.
 * No boot/SD insertion caller or original filesystem/allocator change.
 */
        .text
        .am33_2
        .global lut_gm1_durable_adopt,lut_gm1_durable_clear,lut_gm1_durable_resolve
        .global lut_gm1_durable_before_write,lut_gm1_durable_after_write
        .global lut_gm1_durable_library_end
        .extern lut_gm1_library_get,lut_gm1_import_standard,native_context
        .extern lut_gm1_store_export,lut_gm1_store_commit,lut_gm1_store_release
        .extern lut_gm1_store_capture_enter,lut_gm1_store_capture_leave
        .extern lut_image_view,lut_image_lease_close,lut_gm1_record_check_table
        .extern lut_gm1_cell_adopt,lut_gm1_cell_clear,lut_load_dialog_close
        .extern lut_store_name_check,lut_store_image_check,native_memcpy
        .extern lut_gm1_durable_seal
        .equ T,4928
        .equ MAGIC,0x31544744
        .equ S,0x708f52c8

lut_gm1_durable_adopt:
        mov 1,d2
        bra .Dbegin
lut_gm1_durable_clear:
        mov 2,d2
.Dbegin:
        add -24,sp
        mov a0,a3
        mov d0,(4,sp)
        mov a1,(8,sp)
        cmp 10,d0
        bcc .Dargs
        call .Dworker,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Dreturn
        call lut_gm1_library_get,[d2,d3,a2,a3],20
        cmp a3,d1
        bne .Dargs
        cmp 0,d0
        beq .Dargs
        mov d0,a3
        call .Denter,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Dreturn
        mov a3,a2
        add T,a2
        mov d2,(8,a2)
        mov (4,sp),d0
        mov d0,(12,a2)
        mov 1,d0
        mov d0,(4,a2)
        cmp 2,d2
        beq .Dclose_dialog
        mov (128,a3),d0
        cmp 0x3153444c,d0
        bne .Dinvalid
        mov (132,a3),d0
        cmp 3,d0
        bne .Dinvalid
        mov (8,sp),a0
        mov a3,d0
        add 352,d0
        cmp a0,d0
        bne .Dinvalid
        mov (24,a0),d0
        cmp 2348,d0
        bne .Dinvalid
        mov (12,a3),a1
        mov (44,a1),d0
        mov (12,a0),d1
        cmp d1,d0
        bne .Dinvalid
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Dinvalid
        cmp 2348,d1
        bcs .Dinvalid
        mov (388,a3),d1
        cmp d1,d0
        bne .Dinvalid
        mov d0,(64,a2)
        mov d0,a0
        call lut_gm1_record_check_table,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Dinvalid
        mov (S+84),d0
        cmp 64,d0
        bcc .Dinvalid
        mov (152,a3),d1
        cmp d1,d0
        bne .Dinvalid
        mov (148,a3),d1
        cmp d1,d0
        bcc .Dinvalid
        mov d0,(232,a2)
        asl 5,d0
        mov a3,a0
        add 968,a0
        add d0,a0
        mov a2,a1
        add 160,a1
        mov a2,d3
        add 192,d3
        mov 16,d1
.Dname:
        movhu (a0),d0
        cmp 127,d0
        bhi .Dinvalid
        movhu d0,(a1)
        add 2,a1
        mov a0,(12,sp)
        mov d3,a0
        movbu d0,(a0)
        mov (12,sp),a0
        inc d3
        cmp 0,d0
        beq .Dname_done
        add 2,a0
        sub 1,d1
        bne .Dname
        bra .Dinvalid
.Dname_done:
        mov (240,a3),d0
        mov d0,(220,a2)
        mov a2,a0
        add 192,a0
        call lut_store_name_check,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Dinvalid
        /* Normalize only the selected display buffer's unused name tail;
         * the original post-adopt caption copy then remains canonical. */
        mov (232,a2),d0
        asl 5,d0
        mov a3,a0
        add 968,a0
        add d0,a0
        mov a2,a1
        add 160,a1
        mov 32,d0
        call native_memcpy,[a2,a3],8
        mov (8,sp),a0
        mov a2,a1
        add 32,a1
        mov 8,d1
.Dmove_candidate:
        mov (a0),d0
        mov d0,(a1)
        clr d0
        mov d0,(a0)
        inc4 a0
        inc4 a1
        sub 1,d1
        bne .Dmove_candidate
.Dclose_dialog:
        call .Ddialog_close,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Dabort
        call lut_gm1_import_standard,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Dabort
        mov a3,a0
        call lut_gm1_store_export,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Dabort
        mov d1,d3
        mov d1,(12,sp)
        /* The durable controller owns its try gate throughout. Claim the
         * staging gate only while replacing/sealing this one record. */
        mov psw,d0
        and 63487,psw
        mov (36,a3),d1
        cmp 0,d1
        bne .Dstage_busy
        mov 1,d1
        mov d1,(36,a3)
        mov d0,psw
        mov a3,a0
        call lut_gm1_store_capture_enter,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Dstage_abort
        mov d1,(216,a2)
        mov (12,a3),a0
        mov (72,a0),d0
        cmp 0xfffffffe,d0
        bcc .Depoch
        mov d0,(208,a2)
        inc d0
        mov d0,(24,a2)
        mov d0,(68,a2)
        mov (0x708f47a4),a0
        movhu (304,a0),d0
        mov d0,(212,a2)
        mov d3,a0
        mov (20,a0),d1
        cmp d1,d0
        bne .Dsnapshot_changed
        mov (16,a0),d0
        mov (208,a2),d1
        cmp d1,d0
        beq .Dcopy_prior
        cmp 0,d1
        bne .Dsnapshot_changed
        cmp 1,d0
        bne .Dsnapshot_changed
        mov (212,a2),d0
        cmp 0,d0
        bne .Dsnapshot_changed
.Dcopy_prior:
        mov (12,a2),d0
        asl 6,d0
        mov (216,a2),a1
        add 1792,a1
        add d0,a1
        mov a2,a0
        add 96,a0
        mov 64,d0
        call native_memcpy,[a2,a3],8
        mov a3,a0
        call lut_gm1_store_capture_leave,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Dstage_abort
        mov (12,a2),d0
        mov 2220,d1
        mul d1,d0
        mov d3,a0
        add 64,a0
        add d0,a0
        mov a0,(16,sp)
        mov 2220,d0
        call .Dzero,[d2,d3,a2,a3],20
        mov (12,a2),d0
        mov 1,d1
        asl d0,d1
        mov d3,a0
        mov (20,a0),d0
        mov (8,a2),a1
        cmp 2,a1
        bne .Dimport_record
        not d1
        and d1,d0
        mov d0,(20,a0)
        bra .Dseal
.Dimport_record:
        or d1,d0
        mov d0,(20,a0)
        mov (16,sp),a0
        mov 1,d0
        mov d0,(a0)
        mov (220,a2),d0
        mov d0,(4,a0)
        mov (24,a2),d0
        mov d0,(8,a0)
        add 16,a0
        mov a2,a1
        add 192,a1
        mov 16,d0
        call native_memcpy,[a2,a3],8
        mov (16,sp),a0
        add 32,a0
        mov (64,a2),a1
        add 96,a1
        mov 2188,d0
        call native_memcpy,[a2,a3],8
        mov 1,d0
        mov d0,(92,a2)
.Dseal:
        mov d3,a0
        mov (24,a2),d0
        mov d0,(16,a0)
        mov 2,d0
        mov d0,(4,a2)
        call lut_gm1_durable_seal,[d2,d3,a2,a3],20
        mov d3,a0
        clr d0
        call lut_store_image_check,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Dstage_abort
        mov d3,a0
        mov (16,a0),d0
        mov d0,(48,a3)
        mov (20,a0),d0
        mov d0,(52,a3)
        mov 2,d0
        mov d0,(40,a3)
        clr d0
        mov d0,(36,a3)
        mov 3,d0
        mov d0,(4,a2)
lut_gm1_durable_before_write:
        mov a3,a0
        call lut_gm1_store_commit,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Dabort
        mov d1,(28,a2)
        mov 4,d0
        mov d0,(4,a2)
lut_gm1_durable_after_write:
        call .Dpublish,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Dpending
        call .Dcleanup,[d2,d3,a2,a3],20
        bra .Dreturn
.Depoch:
        mov -17,d0
        bra .Dcapture_abort
.Dsnapshot_changed:
        mov -2,d0
.Dcapture_abort:
        mov d0,(20,sp)
        mov a3,a0
        call lut_gm1_store_capture_leave,[d2,d3,a2,a3],20
        mov (20,sp),d0
.Dstage_abort:
        mov d0,(20,sp)
        clr d0
        mov d0,(36,a3)
        mov (20,sp),d0
        bra .Dabort
.Dstage_busy:
        mov d0,psw
        mov -2,d0
        bra .Dabort
.Dinvalid:
        mov -18,d0
.Dabort:
        mov d0,(16,a2)
        mov 6,d0
        mov d0,(4,a2)
        call .Dcleanup,[d2,d3,a2,a3],20
        bra .Dreturn
.Dpending:
        mov d0,(20,a2)
        mov -15,d0
        bra .Dreturn
.Dargs:
        mov -18,d0
.Dreturn:
        clr d1
        ret [d2,d3,a2,a3],44

/* A3Library; claim only the transaction gate, no kernel lock held on return. */
.Denter:
        mov a3,a0
        add T,a0
        mov (a0),d0
        cmp MAGIC,d0
        beq .Dclaim
        cmp 0,d0
        bne .Dbad
        mov 64,d1
.Dfresh:
        mov (a0),d0
        cmp 0,d0
        bne .Dbad
        inc4 a0
        sub 1,d1
        bne .Dfresh
        mov MAGIC,d0
        mov d0,(T,a3)
        mov a3,(T+228,a3)
.Dclaim:
        mov (T+228,a3),d0
        cmp a3,d0
        bne .Dbad
        mov psw,d3
        and 63487,psw
        mov (T+224,a3),d0
        cmp 0,d0
        bne .Dclaim_busy
        mov (T+4,a3),d0
        cmp 0,d0
        bne .Dclaim_busy
        mov 1,d0
        mov d0,(T+224,a3)
        mov d3,psw
        clr d0
        ret [d2,d3,a2,a3],20
.Dclaim_busy:
        mov d3,psw
        mov -2,d0
        ret [d2,d3,a2,a3],20
.Dbad:
        mov -18,d0
        ret [d2,d3,a2,a3],20
.Dworker:
        mov (0x8050),d0
        cmp 0,d0
        bne .Dbad
        mov (0x93f00030),d0
        cmp 0x7be2ce04,d0
        bne .Dbad
        call native_context,[],0
        extbu d0
        cmp 0,d0
        bne .Dbad
        ret [d2,d3,a2,a3],20
.Ddialog_close:
        mov (128,a3),d0
        cmp 0,d0
        beq .Dclosed
        mov a3,a0
        add 128,a0
        call lut_load_dialog_close,[d2,d3,a2,a3],20
        ret [d2,d3,a2,a3],20
.Dclosed:
        clr d0
        ret [d2,d3,a2,a3],20

/* Retain a durable candidate if the original mutation cannot publish yet. */
.Dpublish:
        mov a3,a0
        call lut_gm1_store_capture_enter,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Dpublish_return
        mov (216,a2),d0
        cmp d1,d0
        bne .Dpublish_changed
        mov (12,a3),a0
        mov (72,a0),d0
        mov (208,a2),d1
        cmp d1,d0
        bne .Dpublish_changed
        mov (0x708f47a4),a0
        movhu (304,a0),d0
        mov (212,a2),d1
        cmp d1,d0
        bne .Dpublish_changed
        mov (12,a2),d0
        asl 6,d0
        mov (216,a2),a0
        add 1792,a0
        add d0,a0
        mov a2,a1
        add 96,a1
        mov 64,d0
        call .Dequal,[d2,d3,a2,a3],20
        cmp 1,d0
        bne .Dpublish_changed
        mov a3,a0
        call lut_gm1_store_capture_leave,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Dpublish_return
        mov (12,a3),a0
        mov (12,a2),d0
        mov (8,a2),d1
        cmp 2,d1
        beq .Dpublish_clear
        mov a2,a1
        add 32,a1
        call lut_gm1_cell_adopt,[d2,d3,a2,a3],20
        bra .Dpublished
.Dpublish_clear:
        call lut_gm1_cell_clear,[d2,d3,a2,a3],20
.Dpublished:
        cmp 0,d0
        bne .Dpublish_return
        mov a2,a0
        add 32,a0
        mov 64,d0
        call .Dzero,[d2,d3,a2,a3],20
        mov (12,a2),d0
        asl 5,d0
        mov a3,a0
        add 3016,a0
        add d0,a0
        mov a2,a1
        add 160,a1
        mov 32,d0
        call native_memcpy,[a2,a3],8
        mov (24,a2),d0
        mov (28,a2),d1
        cmp d1,d0
        bcc .Dpublish_epoch
        mov d1,d0
.Dpublish_epoch:
        mov (12,a3),a0
        mov d0,(72,a0)
        mov 5,d0
        mov d0,(4,a2)
        clr d0
.Dpublish_return:
        ret [d2,d3,a2,a3],20
.Dpublish_changed:
        mov a3,a0
        call lut_gm1_store_capture_leave,[d2,d3,a2,a3],20
        mov -2,d0
        bra .Dpublish_return

.Dcleanup:
        call .Ddialog_close,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Dcleanup_pending
        mov (32,a2),d0
        cmp 0,d0
        beq .Dcleanup_workspace
        mov a2,a0
        add 32,a0
        call lut_image_lease_close,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Dcleanup_pending
        mov a2,a0
        add 32,a0
        mov 64,d0
        call .Dzero,[d2,d3,a2,a3],20
.Dcleanup_workspace:
        mov (32,a3),d0
        cmp 0,d0
        beq .Dcleanup_done
        mov a3,a0
        call lut_gm1_store_release,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Dcleanup_pending
.Dcleanup_done:
        mov (16,a2),d3
        mov a2,a0
        inc4 a0
        mov 220,d0
        call .Dzero,[d2,d3,a2,a3],20
        mov a2,a0
        add 232,a0
        mov 24,d0
        call .Dzero,[d2,d3,a2,a3],20
        mov psw,d2
        and 63487,psw
        clr d0
        mov d0,(224,a2)
        mov d2,psw
        mov d3,d0
        ret [d2,d3,a2,a3],20
.Dcleanup_pending:
        mov d0,(20,a2)
        mov -15,d0
        ret [d2,d3,a2,a3],20

lut_gm1_durable_resolve:
        mov a0,a3
        call .Dworker,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Dresolve_return
        call lut_gm1_library_get,[d2,d3,a2,a3],20
        cmp a3,d0
        bne .Dbad
        cmp 0,d0
        beq .Dbad
        mov a3,a2
        add T,a2
        mov (a2),d0
        cmp 0,d0
        beq .Dclosed
        cmp MAGIC,d0
        bne .Dbad
        mov (228,a2),d0
        cmp a3,d0
        bne .Dbad
        mov (4,a2),d0
        cmp 0,d0
        beq .Dclosed
        mov (224,a2),d0
        cmp 1,d0
        bne .Dbad
        mov (4,a2),d0
        cmp 4,d0
        beq .Dresolve_publish
        cmp 5,d0
        beq .Dresolve_cleanup
        cmp 6,d0
        bne .Dresolve_busy
        bra .Dresolve_cleanup
.Dresolve_publish:
        call .Dpublish,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Dresolve_pending
.Dresolve_cleanup:
        call .Dcleanup,[d2,d3,a2,a3],20
.Dresolve_return:
        clr d1
        ret [d2,d3,a2,a3],20
.Dresolve_pending:
        mov d0,(20,a2)
        mov -15,d0
        bra .Dresolve_return
.Dresolve_busy:
        mov -2,d0
        bra .Dresolve_return
.Dequal:
        movbu (a0),d1
        movbu (a1),d2
        cmp d1,d2
        bne .Dnot_equal
        inc a0
        inc a1
        sub 1,d0
        bne .Dequal
        mov 1,d0
        ret [d2,d3,a2,a3],20
.Dnot_equal:
        clr d0
        ret [d2,d3,a2,a3],20
.Dzero:
        clr d1
.Dzero_byte:
        movbu d1,(a0)
        inc a0
        sub 1,d0
        bne .Dzero_byte
        ret [d2,d3,a2,a3],20
lut_gm1_durable_library_end:

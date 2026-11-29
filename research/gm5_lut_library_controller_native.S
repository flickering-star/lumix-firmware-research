/* Serialized Library controller; A0=owned aligned1792B, CALL F0/20.
 * 0LCL1,4phase1idle/2list/3busy/4error/5closed/6cleanup-needed;
 * 8primary,12cancel,16cell,20count,24file,28FS,32LDScleanup;
 * 36list0none/1active/2retired,40listView,44listCleanup,48..63reserved.
 * 64LRL1[1024],1088LDS1[320],1408listLIL1[32],1440cellNames[10][32].
 * Temporary list is a separate2632B lease request (3072Brounded), view+32:
 * UTF16names[64][32] at0, generic rows[65][8] at2048, total2568bytes.
 * Only explicit open allocates/scans. Load/dismiss retire the list. Caller
 * releases it AFTER UI/render quiescence using list_release; actual externally
 * shared descriptors refuse release. Never publish then report list-release
 * failure as a failed import; the two lifetimes are separate.
 * No menu binding, global mask, boot caller, RTOS mutex or persistence added.
 */
        .text
        .am33_2
        .global lut_controller_init,lut_controller_open,lut_controller_file_name
        .global lut_controller_rows,lut_controller_load,lut_controller_dismiss
        .global lut_controller_clear,lut_controller_cell_name,lut_controller_mask
        .global lut_controller_snapshot,lut_controller_cancel,lut_controller_close
        .global lut_controller_list_release
        .global lut_controller_end
        .extern lut_ram_span,native_memcpy
        .extern lut_image_lease_open,lut_image_lease_close,lut_image_view
        .extern lut_load_dialog_init,lut_load_dialog_open,lut_load_dialog_file
        .extern lut_load_dialog_select,lut_load_dialog_cancel,lut_load_dialog_close
        .extern lut_runtime_init,lut_runtime_commit,lut_runtime_clear
        .extern lut_runtime_snapshot,lut_runtime_close
        .equ MAGIC,0x324c434c

lut_controller_init:
        mov a0,a3
        call .Lspan,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov a3,a0
        mov 448,d1
.Lfresh:
        mov (a0),d0
        cmp 0,d0
        bne .Lbusy
        inc4 a0
        sub 1,d1
        bne .Lfresh
        mov a3,a0
        add 64,a0
        call lut_runtime_init,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov a3,a0
        add 1088,a0
        call lut_load_dialog_init,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov -1,d0
        mov d0,(16,a3)
        mov d0,(24,a3)
        mov MAGIC,d0
        mov d0,(a3)
        mov 1,d0
        mov d0,(4,a3)
        clr d0
        ret [d2,d3,a2,a3],20

/* D0=destination cell. Names are copied before list phase is published. */
lut_controller_open:
        mov a0,a3
        mov d0,d3
        cmp 10,d3
        bcc .Largs
        call .Lidle,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        /* The caller must acknowledge old-list render completion explicitly. */
        mov (36,a3),d0
        cmp 0,d0
        bne .Lbusy
        mov (40,a3),d0
        cmp 0,d0
        bne .Lbusy
        mov a3,a0
        add 1088,a0
        call lut_load_dialog_close,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
        mov 3,d0
        mov d0,(4,a3)
        mov d3,(16,a3)
        clr d0
        mov d0,(8,a3)
        mov d0,(12,a3)
        mov d0,(20,a3)
        mov d0,(28,a3)
        mov d0,(32,a3)
        mov -1,d0
        mov d0,(24,a3)
        mov a3,a0
        add 1088,a0
        mov 80,d0
        call .Lzero,[d2,d3,a2,a3],20
        mov a3,a0
        add 1088,a0
        call lut_load_dialog_init,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
        mov a3,a0
        add 1088,a0
        call lut_load_dialog_open,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
        mov (1108,a3),d0
        cmp 64,d0
        bhi .Lopen_bad
        mov d0,d3
        mov (1100,a3),d0
        mov d0,(28,a3)
        /* Retirement owns even a failed allocation record until cleanup. */
        mov 2,d0
        mov d0,(36,a3)
        mov a3,a0
        add 1408,a0
        mov 2632,d0
        call lut_image_lease_open,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
        mov a3,a0
        add 1408,a0
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lopen_bad
        add 32,d0
        mov d0,(40,a3)
        mov d0,a2
        mov d0,a0
        mov 642,d0
        call .Lzero,[d2,d3,a2,a3],20
        clr d2
.Llist:
        cmp d3,d2
        bcc .Llisted
        mov a3,a0
        add 1088,a0
        mov d2,d0
        call lut_load_dialog_file,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lfile_failed
        mov d0,a0
        add 19,a0
        mov d2,d0
        asl 5,d0
        mov a2,a1
        add d0,a1
        call .Lname,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
        mov d2,d0
        asl 3,d0
        mov a2,a0
        add 2048,a0
        add d0,a0
        movhu d2,(a0)
        mov 0x0104,d0
        movhu d0,(2,a0)
        inc d2
        bra .Llist
.Llisted:
        mov d2,d0
        asl 3,d0
        mov a2,a0
        add 2048,a0
        add d0,a0
        mov -1,d0
        movhu d0,(a0)
        mov d3,(20,a3)
        mov 1,d0
        mov d0,(36,a3)
        mov 2,d0
        mov d0,(4,a3)
        clr d0
        ret [d2,d3,a2,a3],20
.Lfile_failed:
        mov d1,d0
        bra .Lfailed
.Lopen_bad:
        mov -1,d0
        bra .Lfailed

/* File captions and generic row table are stable borrowed controller storage.
 * D0=index for file_name; return D0=pointer/0,D1=status (rows: D1=count).
 */
lut_controller_file_name:
        mov a0,a3
        mov d0,d2
        call .Llisting,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lpointer_error
        mov (20,a3),d0
        cmp d0,d2
        bcc .Lpointer_args
        mov d2,d0
        asl 5,d0
        mov (40,a3),d1
        add d1,d0
        clr d1
        ret [d2,d3,a2,a3],20
lut_controller_rows:
        mov a0,a3
        call .Llisting,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lpointer_error
        mov (40,a3),d0
        add 2048,d0
        mov (20,a3),d1
        ret [d2,d3,a2,a3],20
.Lpointer_args:
        mov -1,d0
.Lpointer_error:
        mov d0,d1
        clr d0
        ret [d2,d3,a2,a3],20

/* D0=file index,D1=explicit Standard choice0/1. Synchronous worker API;
 * a future menu must schedule/serialize it, not block an event callback.
 */
lut_controller_load:
        /* SP+0 is the outgoing CALL return slot; caption starts at SP+4. */
        add -36,sp
        mov a0,a3
        mov d0,d2
        mov d1,d3
        cmp 1,d3
        bhi .Lload_args
        call .Llisting,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lload_return
        mov (20,a3),d0
        cmp d0,d2
        bcc .Lload_args
        mov (16,a3),d0
        cmp 10,d0
        bcc .Lload_args
        /* Prepare the displayed caption before commit. No fallible caption
         * conversion is allowed after a registered cell is replaced. */
        mov d2,d0
        asl 5,d0
        mov (40,a3),a1
        add d0,a1
        mov sp,a0
        add 4,a0
        mov 32,d0
        call .Lcopy,[d2,d3,a2,a3],20
        mov d2,(24,a3)
        mov 3,d0
        mov d0,(4,a3)
        mov a3,a0
        add 1088,a0
        mov d2,d0
        mov d3,d1
        call lut_load_dialog_select,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lload_failed
        mov a3,a0
        add 64,a0
        mov a3,a1
        add 1088,a1
        mov (16,a3),d0
        call lut_runtime_commit,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lload_failed
        mov a3,a0
        add 1440,a0
        mov (16,a3),d0
        asl 5,d0
        add d0,a0
        mov sp,a1
        add 4,a1
        mov 32,d0
        call .Lcopy,[d2,d3,a2,a3],20
        clr d0
        mov d0,(8,a3)
        mov d0,(20,a3)
        mov d0,(32,a3)
        mov 1,d0
        mov d0,(4,a3)
        mov 2,d0
        mov d0,(36,a3)
        clr d0
        bra .Lload_return
.Lload_failed:
        call .Lfailed,[d2,d3,a2,a3],20
        bra .Lload_return
.Lload_args:
        mov -1,d0
.Lload_return:
        ret [d2,d3,a2,a3],56

/* Leave list/error, retire temporary text/rows until UI/render acknowledgement. */
lut_controller_dismiss:
        mov a0,a3
        call .Lready,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov a3,a0
        add 1088,a0
        call lut_load_dialog_close,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
        call .Lretire_list,[d2,d3,a2,a3],20
        clr d0
        mov d0,(12,a3)
        mov d0,(20,a3)
        mov d0,(32,a3)
        mov 1,d0
        mov d0,(4,a3)
        clr d0
        ret [d2,d3,a2,a3],20

/* Caller has left the file screen and completed every borrowed text/row draw.
 * Only this acknowledgement (or full Close) releases the separate list lease.
 * Does not touch registered cells/names or turn a prior success into failure.
 */
lut_controller_list_release:
        mov a0,a3
        call .Lready,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        call .Lrelease_list,[d2,d3,a2,a3],20
        ret [d2,d3,a2,a3],20
.Lrelease_list:
        mov (36,a3),d0
        cmp 0,d0
        beq .Lok
        cmp 2,d0
        bne .Lbusy
        mov a3,a0
        add 1408,a0
        call lut_image_lease_close,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Llist_release_failed
        mov a3,a0
        add 1408,a0
        mov 8,d0
        call .Lzero,[d2,d3,a2,a3],20
        clr d0
        mov d0,(36,a3)
        mov d0,(40,a3)
        mov d0,(44,a3)
        mov d0,(20,a3)
        ret [d2,d3,a2,a3],20
.Llist_release_failed:
        mov -15,d0
        mov d0,(44,a3)
        ret [d2,d3,a2,a3],20

lut_controller_clear:
        mov a0,a3
        mov d0,d2
        cmp 10,d2
        bcc .Largs
        call .Lidle,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov a3,a0
        add 64,a0
        mov d2,d0
        call lut_runtime_clear,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov a3,a0
        add 1440,a0
        mov d2,d0
        asl 5,d0
        add d0,a0
        mov 8,d0
        call .Lzero,[d2,d3,a2,a3],20
        clr d0
        ret [d2,d3,a2,a3],20

lut_controller_cell_name:
        mov a0,a3
        mov d0,d2
        cmp 10,d2
        bcc .Lpointer_args
        call .Lready,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lpointer_error
        mov (72,a3),d0
        lsr d2,d0
        btst 1,d0
        beq .Lcell_empty
        mov d2,d0
        asl 5,d0
        add 1440,d0
        mov a3,d1
        add d1,d0
        clr d1
        ret [d2,d3,a2,a3],20
.Lcell_empty:
        mov -3,d0
        bra .Lpointer_error

lut_controller_mask:
        mov a0,a3
        call .Lready,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lpointer_error
        mov (72,a3),d0
        clr d1
        ret [d2,d3,a2,a3],20

lut_controller_snapshot:
        add -8,sp
        mov a0,a3
        mov a1,a2
        mov d0,d2
        call .Lready,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lsnapshot_error
        /* The runtime rejects overlap with its own1024B. Reject output
         * overlap with the entire enclosing controller as well. */
        mov a2,d0
        mov 2284,d1
        call .Lrange,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lsnapshot_args
        mov d0,d3
        mov d1,(4,sp)
        mov a3,d0
        mov 1792,d1
        call .Lrange,[d2,d3,a2,a3],20
        cmp d1,d3
        bcc .Lsnapshot_disjoint
        mov (4,sp),d1
        cmp d0,d1
        bhi .Lsnapshot_args
.Lsnapshot_disjoint:
        mov (40,a3),d0
        cmp 0,d0
        beq .Lsnapshot_runtime
        mov 2568,d1
        call .Lrange,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lsnapshot_args
        cmp d1,d3
        bcc .Lsnapshot_runtime
        mov (4,sp),d1
        cmp d0,d1
        bhi .Lsnapshot_args
.Lsnapshot_runtime:
        mov a3,a0
        add 64,a0
        mov a2,a1
        mov d2,d0
        call lut_runtime_snapshot,[d2,d3,a2,a3],20
        ret [d2,d3,a2,a3],28
.Lsnapshot_args:
        mov -1,d0
.Lsnapshot_error:
        clr d1
        ret [d2,d3,a2,a3],28

/* Cancellation entry performs no file/lease release. The owner must retain
 * this controller until the serialized worker/cleanup has returned. */
lut_controller_cancel:
        mov a0,a3
        call .Lvalidate,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (4,a3),d0
        cmp 5,d0
        beq .Lbusy
        mov 1,d0
        mov d0,(12,a3)
        mov a3,a0
        add 1088,a0
        call lut_load_dialog_cancel,[d2,d3,a2,a3],20
        ret [d2,d3,a2,a3],20

lut_controller_close:
        mov a0,a3
        call .Lvalidate,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (4,a3),d0
        cmp 5,d0
        beq .Lclosed
        cmp 3,d0
        beq .Lbusy
        mov 3,d0
        mov d0,(4,a3)
        mov a3,a0
        add 1088,a0
        call lut_load_dialog_close,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
        call .Lretire_list,[d2,d3,a2,a3],20
        call .Lrelease_list,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lclose_list_failed
        mov a3,a0
        add 64,a0
        call lut_runtime_close,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
        mov 5,d0
        mov d0,(4,a3)
        clr d0
        mov d0,(20,a3)
        mov d0,(32,a3)
.Lclosed:
        clr d0
        ret [d2,d3,a2,a3],20
.Lclose_list_failed:
        mov 6,d1
        mov d1,(4,a3)
        ret [d2,d3,a2,a3],20

/* Failure cleanup never discards retryable LDS/runtime ownership. */
.Lfailed:
        mov d0,d2
        mov d0,(8,a3)
        call .Lretire_list,[d2,d3,a2,a3],20
        mov a3,a0
        add 1088,a0
        call lut_load_dialog_close,[d2,d3,a2,a3],20
        mov d0,(32,a3)
        mov 4,d1
        cmp 0,d0
        beq .Lfailed_state
        mov 6,d1
.Lfailed_state:
        mov d1,(4,a3)
        mov d2,d0
        ret [d2,d3,a2,a3],20

.Llisting:
        call .Lready,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (4,a3),d0
        cmp 2,d0
        bne .Lbusy
        mov (20,a3),d0
        cmp 64,d0
        bhi .Largs
        mov (36,a3),d0
        cmp 1,d0
        bne .Largs
        mov (1432,a3),d0
        cmp 2632,d0
        bne .Largs
        mov a3,a0
        add 1408,a0
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        add 32,d0
        mov (40,a3),d1
        cmp d1,d0
        bne .Largs
        clr d0
        ret [d2,d3,a2,a3],20
.Lidle:
        call .Lready,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (4,a3),d0
        cmp 1,d0
        beq .Lok
        cmp 4,d0
        bne .Lbusy
.Lok:
        clr d0
        ret [d2,d3,a2,a3],20
.Lready:
        call .Lvalidate,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (4,a3),d0
        cmp 3,d0
        beq .Lbusy
        cmp 5,d0
        beq .Lbusy
        clr d0
        ret [d2,d3,a2,a3],20
.Lvalidate:
        call .Lspan,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (a3),d0
        cmp MAGIC,d0
        bne .Largs
        mov (4,a3),d0
        cmp 1,d0
        bcs .Largs
        cmp 6,d0
        bhi .Largs
        clr d0
        ret [d2,d3,a2,a3],20
.Lspan:
        mov a3,d0
        mov 1792,d1
        call .Lrange,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        clr d0
.Lreturn:
        ret [d2,d3,a2,a3],20
.Lrange:
        btst 3,d0
        bne .Lbad_range
        call lut_ram_span,[d2,d3,a2,a3],20
        ret [d2,d3,a2,a3],20
.Lbad_range:
        clr d0
        clr d1
        ret [d2,d3,a2,a3],20
.Largs:
        mov -1,d0
        ret [d2,d3,a2,a3],20
.Lbusy:
        mov -2,d0
        ret [d2,d3,a2,a3],20
.Lretire_list:
        mov (36,a3),d0
        cmp 0,d0
        beq .Lok
        mov 2,d0
        mov d0,(36,a3)
        clr d0
        ret [d2,d3,a2,a3],20
.Lzero:
        mov d0,d1
        clr d0
.Lzero_word:
        mov d0,(a0)
        inc4 a0
        sub 1,d1
        bne .Lzero_word
        ret [d2,d3,a2,a3],20
.Lcopy:
        call native_memcpy,[a2,a3],8
        ret [d2,d3,a2,a3],20
/* ASCII basename -> zero-padded UTF16[16], bounded13chars + terminator. */
.Lname:
        mov a0,a2
        mov a1,a0
        mov 8,d0
        call .Lzero,[d2,d3,a2,a3],20
        mov 14,d1
.Lname_char:
        movbu (a2),d0
        cmp 127,d0
        bhi .Largs
        movhu d0,(a1)
        cmp 0,d0
        beq .Lok
        inc a2
        add 2,a1
        sub 1,d1
        bne .Lname_char
        bra .Largs
lut_controller_end:

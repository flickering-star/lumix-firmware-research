/* CPU0 explicit LUT Library UI. Direct entries F0/20 unless noted; callbacks
 * CALLS. Keeps the existing ten-cell menu/parent navigation and original jobs.
 * Global LMS1 state:40ownerLIL1[32],72core,76view0cells/1actions/2files/
 * 3confirm/4busy/6error,80file,84operation,88primary error,92cancel/exit flags.
 * Session owner request2560:32reserve+2496payload+32reserve. LCL2 at0,
 * LAJ1 at1792, persistent generic rows[65] at1920, deferred key/context at
 * 2440/2444, post-cleanup intent2448, file count2452. Selected caption uses
 * the controller's previously reserved32bytes1760..1791. No directory names
 * are retained outside its temporary lease except that selected caption.
 * Draw snapshots five32-byte names onto its own stack BEFORE painting. The
 * bounded CPU0 copy masks interrupts using the original kernel PSW mask and
 * calls no API while masked. Stable generic rows never point into the list.
 * Thus a retired list may be released after the view leaves FILES: any older
 * draw has either completed its raw reads or will refuse the snapshot.
 * No persistent writer, live/capture selector or boot/card-insertion caller.
 */
        .text
        .am33_2
        .global lut_manager_setup,lut_manager_open,lut_manager_event
        .global lut_manager_ready,lut_manager_draw,lut_manager_copy_page
        .global lut_manager_end
        .extern lut_library_open,lut_library_event,lut_library_rows
        .extern lut_library_cell_labels,lut_library_selected_labels
        .extern native_setup_continue,native_setup_tail,native_screen
        .extern native_list_bind,native_next,native_previous,native_refresh
        .extern native_memcpy,native_draw_left,native_draw_top,native_text_draw
        .extern native_set_style
        .extern lut_image_lease_open,lut_image_lease_close,lut_image_view
        .extern lut_controller_init,lut_controller_close,lut_controller_file_name
        .extern lut_async_job_init,lut_ui_completion_init,lut_ui_completion_start
        .extern lut_ui_completion_cancel
        .extern lut_manager_actions,lut_manager_confirm,lut_manager_busy
        .extern lut_manager_file_rows,lut_manager_strings
        .equ S,0x70a0e978

lut_manager_setup:
        movhu (0x701aeebe),d0
        cmp 182,d0
        bne .Lsetup_stock
        call lut_manager_open,[d2,d3,a2,a3],20
        clr d2
        mov 1,d3
        jmp native_setup_tail
.Lsetup_stock:
        clr d3
        mov 65535,d2
        jmp native_setup_continue

lut_manager_open:
        mov (S+72),a0
        cmp 0,a0
        beq .Lopen
        mov (1796,a0),d0
        cmp 0,d0
        bne .Lbusy_error
        mov (1864,a0),d0
        cmp 0,d0
        bne .Lbusy_error
.Lopen:
        call lut_library_open,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        clr d0
        mov d0,(S+76)
        mov d0,(S+88)
        mov d0,(S+92)
        ret [d2,d3,a2,a3],20

lut_manager_event:
        movm [d2,d3,a2,a3],(sp)
        add -16,sp
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov a0,(12,sp)
        mov (S),d0
        cmp 0x31534d4c,d0
        bne .Levent_done
        mov (S+4),d0
        cmp 1,d0
        bne .Levent_done
        call native_screen,[],0
        cmp 0x10f0,d0
        bne .Levent_done
        mov (S+76),d3
        cmp 0,d3
        bne .Lown_event
        mov (4,sp),d0
        mov (8,sp),d1
        /* Retained parents may have the earlier library handler. Translate
         * the stock Back10 event only for this cell-view delegation. */
        cmp 0x0f000002,d0
        bne .Ldelegate_cell_key
        cmp 10,d1
        bne .Ldelegate_cell_key
        mov 8,d1
.Ldelegate_cell_key:
        mov (12,sp),a0
        mov lut_library_event,a1
        calls (a1)
        mov (S+4),d0
        cmp 1,d0
        bne .Levent_done
        mov (S+36),d0
        cmp 0,d0
        beq .Levent_done
        clr d0
        mov d0,(S+36)
        call .Lactions,[d2,d3,a2,a3],20
        bra .Levent_done
.Lown_event:
        mov (4,sp),d0
        cmp 0x0f000002,d0
        bne .Levent_done
        mov (8,sp),d2
        cmp 0x10003,d2
        blt .Lkey
        cmp 0x10006,d2
        bgt .Lkey
        sub 0x10000,d2
.Lkey:
        cmp 0,d2
        blt .Levent_done
        cmp 2,d2
        ble .Lshutter
        cmp 8,d2
        beq .Lback
        cmp 10,d2
        beq .Lback
        cmp 11,d2
        beq .Lback
        cmp 3,d2
        beq .Lback
        cmp 4,d3
        beq .Levent_done
        cmp 6,d3
        beq .Lerror_key
        cmp 7,d2
        beq .Lselect
        cmp 5,d2
        beq .Lprevious
        cmp 14,d2
        beq .Lprevious
        cmp 6,d2
        beq .Lnext
        cmp 15,d2
        bne .Levent_done
.Lnext:
        call .Lnav_table,[d2,d3,a2,a3],20
        cmp 0,a0
        beq .Levent_done
        movhu (0x701aeebe),d0
        mov 1,d1
        call native_next,[d2,d3,a2],16
        bra .Lselected
.Lprevious:
        call .Lnav_table,[d2,d3,a2,a3],20
        cmp 0,a0
        beq .Levent_done
        movhu (0x701aeebe),d0
        mov 1,d1
        call native_previous,[d2,d3,a2,a3],20
.Lselected:
        movhu d0,(0x701aeebe)
        cmp 2,d3
        bne .Levent_refresh
        mov d0,(S+80)
        bra .Levent_refresh
.Lselect:
        movhu (0x701aeebe),d2
        cmp 1,d3
        beq .Laction_select
        cmp 2,d3
        beq .Lfile_select
        cmp 3,d3
        bne .Levent_done
        cmp 0,d2
        bne .Lfiles_return
        mov (S+72),a3
        mov 0,d0
        mov d0,(2448,a3)
        mov 2,d0
        mov (S+80),d1
        mov 1,a1
        call .Lsubmit,[d2,d3,a2,a3],20
        bra .Levent_done
.Laction_select:
        cmp 2,d2
        bcc .Levent_done
        call .Lensure_core,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Levent_error
        mov (S+72),a3
        mov 2,d0
        cmp 0,d2
        beq .Lintent
        mov 3,d0
.Lintent:
        mov d0,(2448,a3)
        clr d0
        mov d0,(S+88)
        mov d0,(S+92)
        call .Lcontinue,[d2,d3,a2,a3],20
        bra .Levent_done
.Lfile_select:
        mov (S+72),a3
        mov (2452,a3),d0
        cmp d0,d2
        bcc .Levent_done
        mov d2,(S+80)
        mov a3,a0
        mov d2,d0
        call lut_controller_file_name,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Levent_error_status
        mov d0,a1
        mov a3,a0
        add 1760,a0
        mov 32,d0
        call native_memcpy,[a2,a3],8
        mov 3,d0
        mov d0,(S+76)
        mov lut_manager_confirm,a0
        clr d1
        call .Lbind,[d2,d3,a2,a3],20
        bra .Levent_done
.Lfiles_return:
        call .Lfiles,[d2,d3,a2,a3],20
        bra .Levent_done
.Lerror_key:
        cmp 7,d2
        bne .Levent_done
        call .Lactions,[d2,d3,a2,a3],20
        bra .Levent_done
.Lback:
        cmp 4,d3
        beq .Lcancel
        cmp 2,d3
        beq .Ldismiss
        cmp 3,d3
        beq .Lfiles_return
        call .Lcells,[d2,d3,a2,a3],20
        bra .Levent_done
.Lshutter:
        cmp 4,d3
        beq .Ldefer_shutter
        cmp 2,d3
        beq .Ldefer_shutter
        cmp 3,d3
        beq .Ldefer_shutter
        call .Ldelegate,[d2,d3,a2,a3],20
        bra .Levent_done
.Ldefer_shutter:
        mov (S+72),a3
        mov d2,(2440,a3)
        mov (12,sp),d0
        mov d0,(2444,a3)
        mov 2,d0
        mov d0,(S+92)
        cmp 4,d3
        beq .Lcancel_job
        mov 4,d0
        mov d0,(2448,a3)
        bra .Ldo_dismiss
.Lcancel:
        mov 1,d0
        mov d0,(S+92)
.Lcancel_job:
        mov (S+72),a0
        add 1792,a0
        call lut_ui_completion_cancel,[d2,d3,a2,a3],20
        bra .Levent_done
.Ldismiss:
        mov (S+72),a3
        clr d0
        mov d0,(2448,a3)
.Ldo_dismiss:
        mov 4,d0
        clr d1
        mov 0,a1
        call .Lsubmit,[d2,d3,a2,a3],20
        bra .Levent_done
.Levent_error_status:
        mov d1,d0
.Levent_error:
        call .Lerror,[d2,d3,a2,a3],20
        bra .Levent_done
.Levent_refresh:
        call native_refresh,[d2],8
.Levent_done:
        ret [d2,d3,a2,a3],32

/* Original completion callback, after Ack and bridge reference release. */
lut_manager_ready:
        movm [d2,d3,a2,a3],(sp)
        add -4,sp
        mov d0,d2
        mov d1,d3
        mov (S+72),a3
        mov a3,d0
        add 1792,d0
        mov a1,d1
        cmp d1,d0
        bne .Lready_done
        mov (S+84),d0
        mov d0,a2
        cmp 0,d2
        beq .Lresult_saved
        cmp -12,d2
        bne .Lsave_failure
        mov (S+92),d0
        cmp 0,d0
        bne .Lresult_saved
.Lsave_failure:
        mov (S+88),d0
        cmp 0,d0
        bne .Lresult_saved
        mov d2,(S+88)
.Lresult_saved:
        mov a2,d0
        cmp 1,d0
        bne .Lnot_open
        cmp 0,d2
        bne .Lcleanup_dismiss
        mov (S+92),d0
        cmp 0,d0
        bne .Lcleanup_dismiss
        mov (S+4),d0
        cmp 1,d0
        bne .Lcleanup_dismiss
        call .Lfiles,[d2,d3,a2,a3],20
        bra .Lready_done
.Lnot_open:
        cmp 2,d0
        beq .Lpublish
        cmp 3,d0
        bne .Lnot_publish
.Lpublish:
        cmp 0,d2
        bne .Lcleanup_dismiss
        movhu d3,(0x70a0dec0)
        movbu (0x701ad636),d0
        cmp 7,d0
        bcs .Lnot_publish
        cmp 16,d0
        bhi .Lnot_publish
        sub 7,d0
        mov d3,d1
        lsr d0,d1
        btst 1,d1
        bne .Lnot_publish
        clr d0
        call native_set_style,[d2,d3,a2],16
        mov (S+72),a3
.Lnot_publish:
        mov a2,d0
        cmp 2,d0
        beq .Lcleanup_dismiss
        cmp 3,d0
        beq .Lfinish
        cmp 4,d0
        bne .Lreleased
        mov (36,a3),d0
        cmp 2,d0
        bne .Lfinish
        mov 5,d0
        clr d1
        mov 0,a1
        call .Lsubmit,[d2,d3,a2,a3],20
        bra .Lready_done
.Lreleased:
        cmp 5,d0
        bne .Lready_done
.Lfinish:
        mov (S+92),d0
        cmp 2,d0
        bne .Lfinish_back
        mov 4,d0
        mov d0,(2448,a3)
        bra .Lfinish_status
.Lfinish_back:
        cmp 1,d0
        bne .Lfinish_status
        clr d0
        mov d0,(2448,a3)
.Lfinish_status:
        mov (S+88),d0
        cmp 0,d0
        bne .Lready_error
        call .Lcontinue,[d2,d3,a2,a3],20
        bra .Lready_done
.Lcleanup_dismiss:
        mov 4,d0
        clr d1
        mov 0,a1
        call .Lsubmit,[d2,d3,a2,a3],20
        bra .Lready_done
.Lready_error:
        call .Lerror,[d2,d3,a2,a3],20
.Lready_done:
        ret [d2,d3,a2,a3],20

/* Post-cleanup intent0cells/1actions/2Open/3Clear/4parent. */
.Lcontinue:
        mov (36,a3),d0
        cmp 0,d0
        bne .Lcontinue_cleanup
        mov (4,a3),d0
        cmp 1,d0
        bne .Lcontinue_cleanup
        mov (2448,a3),d0
        cmp 2,d0
        beq .Lbegin_open
        cmp 3,d0
        beq .Lbegin_clear
        clr d1
        mov d1,(2448,a3)
        cmp 4,d0
        beq .Lparent
        cmp 1,d0
        beq .Lactions
        jmp .Lcells
.Lbegin_open:
        clr d0
        mov d0,(2448,a3)
        mov d0,(S+80)
        mov 1,d0
        bra .Lbegin
.Lbegin_clear:
        clr d0
        mov d0,(2448,a3)
        mov 3,d0
.Lbegin:
        mov (S+8),d1
        mov 0,a1
        jmp .Lsubmit
.Lcontinue_cleanup:
        mov 4,d0
        clr d1
        mov 0,a1
        jmp .Lsubmit
.Lparent:
        mov (2440,a3),d1
        mov (2444,a3),a0
        mov 0x0f000002,d0
        mov lut_library_event,a1
        calls (a1)
        clr d0
        mov d0,(S+76)
        mov d0,(S+92)
        ret [d2,d3,a2,a3],20
.Ldelegate:
        mov (4+20,sp),d0
        mov (8+20,sp),d1
        mov (12+20,sp),a0
        mov lut_library_event,a1
        calls (a1)
        clr d0
        mov d0,(S+76)
        ret [d2,d3,a2,a3],20

/* Existing core survives closing this menu: it owns registered LUT cells. */
.Lensure_core:
        mov (S+72),d0
        cmp 0,d0
        bne .Lsuccess
        mov S+40,a0
        mov 2560,d0
        call lut_image_lease_open,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lensure_failed
        mov S+40,a0
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lensure_owner
        add 32,d0
        mov d0,a3
        mov d0,a0
        mov 624,d1
        clr d0
.Lzero_session:
        mov d0,(a0)
        inc4 a0
        sub 1,d1
        bne .Lzero_session
        mov a3,a0
        call lut_controller_init,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lensure_failed
        mov a3,a0
        add 1792,a0
        mov S+40,a1
        call lut_async_job_init,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lensure_failed
        mov a3,a0
        add 1792,a0
        mov lut_manager_ready,a1
        mov S,d0
        call lut_ui_completion_init,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lensure_failed
        mov a3,a0
        add 1920,a0
        mov lut_manager_file_rows,a1
        mov 520,d0
        call native_memcpy,[a2,a3],8
        mov a3,(S+72)
.Lsuccess:
        clr d0
        ret [d2,d3,a2,a3],20
.Lensure_owner:
        mov -18,d0
.Lensure_failed:
        mov d0,d3
        mov S+40,a0
        call lut_image_lease_close,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov S+40,a0
        mov 8,d1
        clr d0
.Lzero_owner:
        mov d0,(a0)
        inc4 a0
        sub 1,d1
        bne .Lzero_owner
        mov d3,d0
        ret [d2,d3,a2,a3],20

.Lsubmit:
        mov d0,d2
        mov (S+72),a0
        add 1792,a0
        call lut_ui_completion_start,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lerror
        mov d2,(S+84)
        mov 4,d0
        mov d0,(S+76)
        mov lut_manager_busy,a0
        clr d1
        jmp .Lbind
.Lerror:
        mov d0,(S+88)
        mov 6,d0
        mov d0,(S+76)
        mov lut_manager_busy,a0
        clr d1
        jmp .Lbind
.Lcells:
        clr d0
        mov d0,(S+76)
        mov d0,(S+92)
        mov lut_library_rows,a0
        mov (S+8),d1
        jmp .Lbind
.Lactions:
        mov 1,d0
        mov d0,(S+76)
        mov lut_manager_actions,a0
        clr d1
        jmp .Lbind
.Lfiles:
        mov (S+72),a3
        mov (20,a3),d2
        cmp 64,d2
        bhi .Largs
        mov d2,(2452,a3)
        mov a3,a0
        add 1922,a0
        clr d1
.Lenable_rows:
        mov 1,d0
        cmp d2,d1
        bcc .Lrow_state
        mov 4,d0
.Lrow_state:
        movbu d0,(a0)
        add 8,a0
        inc d1
        cmp 64,d1
        bcs .Lenable_rows
        mov 2,d0
        mov d0,(S+76)
        mov a3,a0
        add 1920,a0
        mov (S+80),d1
        cmp d2,d1
        bcs .Lfiles_bind
        clr d1
        mov d1,(S+80)
.Lfiles_bind:
        jmp .Lbind
.Lnav_table:
        mov lut_manager_actions,a0
        cmp 1,d3
        beq .Lreturn
        mov lut_manager_confirm,a0
        cmp 3,d3
        beq .Lreturn
        mov (S+72),a0
        mov (2452,a0),d0
        cmp 0,d0
        beq .Lno_table
        add 1920,a0
        ret [d2,d3,a2,a3],20
.Lno_table:
        mov 0,a0
        ret [d2,d3,a2,a3],20
.Lbind:
        mov (S+4),d0
        cmp 1,d0
        bne .Lsuccess
        mov 0x10f0,d0
        call native_list_bind,[d2,a2],12
        call native_refresh,[d2],8
        clr d0
.Lreturn:
        ret [d2,d3,a2,a3],20
.Lbusy_error:
        mov -2,d0
        ret [d2,d3,a2,a3],20
.Largs:
        mov -1,d0
        ret [d2,d3,a2,a3],20

/* A0=owned ordinary-RAM160-byte output,D0=first,D1=kind0cells/1files/2chosen.
 * CALL F0/20; adds16 local bytes, RET F0/36. No calls while PSW is masked.
 * All source reads finish before restoring PSW. Output never aliases image RAM.
 */
lut_manager_copy_page:
        add -16,sp
        mov a0,a2
        mov d0,d2
        mov d1,(4,sp)
        mov (0x8050),d0
        cmp 0,d0
        bne .Lpage_args
        mov a2,d0
        btst 3,d0
        bne .Lpage_args
        cmp 0x70000000,d0
        bcs .Lpage_args
        cmp 0x70ffff60,d0
        bhi .Lpage_args
        cmp 64,d2
        bcc .Lpage_args
        cmp 2,d1
        bhi .Lpage_args
        mov psw,d3
        and 63487,psw
        mov (S+4),d0
        cmp 1,d0
        bne .Lpage_busy
        mov (S+72),a3
        cmp 0,a3
        beq .Lpage_view
        mov a3,d0
        btst 3,d0
        bne .Lpage_bad
        cmp 0xb3400000,d0
        bcs .Lpage_bad
        cmp 0xb85ff640,d0
        bhi .Lpage_bad
        mov (a3),d0
        cmp 0x324c434c,d0
        bne .Lpage_bad
.Lpage_view:
        mov (S+76),d0
        cmp 0,d1
        beq .Lpage_cells
        cmp 1,d1
        beq .Lpage_files
        cmp 3,d0
        bne .Lpage_busy
        mov 1,d1
        mov 1760,d0
        bra .Lpage_core
.Lpage_cells:
        cmp 0,d0
        bne .Lpage_busy
        mov 10,d1
        mov 1440,d0
        bra .Lpage_core
.Lpage_files:
        cmp 2,d0
        bne .Lpage_busy
        mov (S+72),a3
        cmp 0,a3
        beq .Lpage_busy
        mov (36,a3),d0
        cmp 1,d0
        bne .Lpage_busy
        mov (20,a3),d1
        cmp 64,d1
        bhi .Lpage_bad
        mov (40,a3),a3
        mov a3,d0
        btst 3,d0
        bne .Lpage_bad
        cmp 0xb3400000,d0
        bcs .Lpage_bad
        cmp 0xb85ff5f8,d0
        bhi .Lpage_bad
        bra .Lpage_range
.Lpage_core:
        mov (S+72),a3
        cmp 0,a3
        bne .Lpage_source
        cmp 1440,d0
        bne .Lpage_busy
        bra .Lpage_range
.Lpage_source:
        add d0,a3
.Lpage_range:
        cmp 0,d1
        beq .Lpage_empty
        cmp d1,d2
        bcc .Lpage_bad
.Lpage_empty:
        mov d1,(8,sp)
        mov a2,a1
        mov 40,d1
        clr d0
.Lpage_zero:
        mov d0,(a1)
        inc4 a1
        sub 1,d1
        bne .Lpage_zero
        cmp 0,a3
        beq .Lpage_copied
        mov a2,a1
        mov d2,d0
        asl 5,d0
        add d0,a3
        mov 5,d0
        mov d0,(12,sp)
.Lpage_row:
        mov (8,sp),d0
        cmp d0,d2
        bcc .Lpage_copied
        mov 8,d1
.Lpage_word:
        mov (a3),d0
        inc4 a3
        mov d0,(a1)
        inc4 a1
        sub 1,d1
        bne .Lpage_word
        inc d2
        mov (12,sp),d0
        sub 1,d0
        mov d0,(12,sp)
        bne .Lpage_row
.Lpage_copied:
        mov d3,psw
        mov (8,sp),d1
        clr d0
        ret [d2,d3,a2,a3],36
.Lpage_busy:
        mov d3,psw
        mov -2,d0
        clr d1
        ret [d2,d3,a2,a3],36
.Lpage_bad:
        mov d3,psw
.Lpage_args:
        mov -1,d0
        clr d1
        ret [d2,d3,a2,a3],36

lut_manager_draw:
        movm [d2,d3,a2,a3],(sp)
        add -208,sp
        mov (S+4),d0
        cmp 1,d0
        bne .Ldraw_done
        call native_screen,[],0
        cmp 0x10f0,d0
        bne .Ldraw_done
        mov (S+76),d2
        mov d2,(24,sp)
        call native_draw_left,[],0
        add 24,d0
        mov d0,(20,sp)
        call native_draw_top,[],0
        add 18,d0
        mov d0,a3
        cmp 0,d2
        beq .Ldraw_page
        cmp 2,d2
        beq .Ldraw_page
        cmp 3,d2
        beq .Ldraw_confirm
        mov d2,d0
        cmp 1,d0
        beq .Ldraw_actions
        mov 9,d0
        cmp 6,d2
        bne .Ldraw_message
        mov 10,d0
.Ldraw_message:
        call .Lstring,[d2,d3,a2,a3],20
        mov (20,sp),d0
        mov a3,d1
        call .Lpaint,[d2,d3],32
        bra .Ldraw_done
.Ldraw_actions:
        mov 0,d0
        call .Ltitle,[d2,d3,a2,a3],20
        add 40,a3
        mov 1,d0
        call .Loption,[d2,d3,a2,a3],20
        add 40,a3
        mov 2,d0
        call .Loption,[d2,d3,a2,a3],20
        bra .Ldraw_done
.Ldraw_confirm:
        mov sp,a0
        add 32,a0
        clr d0
        mov 2,d1
        call lut_manager_copy_page,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Ldraw_done
        mov 3,d0
        call .Ltitle,[d2,d3,a2,a3],20
        add 40,a3
        mov sp,a0
        add 32,a0
        mov (20,sp),d0
        mov a3,d1
        call .Lpaint,[d2,d3],32
        add 40,a3
        mov 4,d0
        call .Loption,[d2,d3,a2,a3],20
        add 40,a3
        mov 5,d0
        call .Loption,[d2,d3,a2,a3],20
        bra .Ldraw_done
.Ldraw_page:
        mov (S+8),d0
        clr d1
        cmp 0,d2
        beq .Lpage_index
        mov (S+80),d0
        mov 1,d1
.Lpage_index:
        mov d0,(28,sp)
        mov d0,d3
        mov 5,d0
        clr d2
        mov d2,mdr
        divu d0,d3
        mul d0,d3
        mov d3,(192,sp)
        mov sp,a0
        add 32,a0
        mov d3,d0
        call lut_manager_copy_page,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Ldraw_done
        mov d1,(196,sp)
        mov 0,d0
        mov (24,sp),d1
        cmp 0,d1
        beq .Lpage_title
        mov 1,d0
.Lpage_title:
        call .Ltitle,[d2,d3,a2,a3],20
        add 40,a3
        mov (196,sp),d0
        cmp 0,d0
        bne .Lpaint_page
        mov 8,d0
        call .Loption,[d2,d3,a2,a3],20
        bra .Ldraw_done
.Lpaint_page:
        clr d2
.Lpaint_row:
        mov (192,sp),d3
        add d2,d3
        mov (196,sp),d0
        cmp d0,d3
        bcc .Lpage_footer
        mov (24,sp),d0
        cmp 0,d0
        bne .Lfile_label
        mov lut_library_cell_labels,a1
        mov (28,sp),d0
        cmp d3,d0
        bne .Lcell_label
        mov lut_library_selected_labels,a1
.Lcell_label:
        mov d3,d0
        asl2 d0
        mov (d0,a1),a0
        mov (20,sp),d0
        mov a3,d1
        call .Lpaint,[d2,d3],32
.Lfile_label:
        mov (24,sp),d0
        cmp 2,d0
        bne .Lfile_name
        mov (28,sp),d0
        cmp d3,d0
        bne .Lfile_name
        mov 6,d0
        call .Lstring,[d2,d3,a2,a3],20
        mov (20,sp),d0
        mov a3,d1
        call .Lpaint,[d2,d3],32
.Lfile_name:
        mov d2,d0
        asl 5,d0
        mov sp,a0
        add 32,a0
        add d0,a0
        movhu (a0),d0
        cmp 0,d0
        bne .Lname_ready
        mov 2,d0
        call .Lstring,[d2,d3,a2,a3],20
.Lname_ready:
        mov (20,sp),d0
        mov (24,sp),d1
        cmp 0,d1
        bne .Lfile_position
        add 154,d0
        bra .Lname_position
.Lfile_position:
        add 20,d0
.Lname_position:
        mov a3,d1
        call .Lpaint,[d2,d3],32
        add 32,a3
        inc d2
        cmp 5,d2
        bcs .Lpaint_row
.Lpage_footer:
        mov 7,d0
        call .Lstring,[d2,d3,a2,a3],20
        mov (20,sp),d0
        mov a3,d1
        call .Lpaint,[d2,d3],32
.Ldraw_done:
        ret [d2,d3,a2,a3],224
.Ltitle:
        call .Lstring,[d2,d3,a2,a3],20
        mov (20+20,sp),d0
        mov a3,d1
        call .Lpaint,[d2,d3],32
        ret [d2,d3,a2,a3],20
.Loption:
        mov d0,d2
        call .Lstring,[d2,d3,a2,a3],20
        mov (20+20,sp),d0
        add 20,d0
        mov a3,d1
        call .Lpaint,[d2,d3],32
        cmp 2,d2
        bls .Laction_arrow
        cmp 4,d2
        beq .Lconfirm_arrow
        cmp 5,d2
        bne .Loption_done
.Lconfirm_arrow:
        sub 4,d2
        bra .Loption_arrow
.Laction_arrow:
        sub 1,d2
.Loption_arrow:
        movhu (0x701aeebe),d0
        cmp d2,d0
        bne .Loption_done
        mov 6,d0
        call .Lstring,[d2,d3,a2,a3],20
        mov (20+20,sp),d0
        mov a3,d1
        call .Lpaint,[d2,d3],32
.Loption_done:
        ret [d2,d3,a2,a3],20
.Lstring:
        asl2 d0
        mov lut_manager_strings,a0
        mov (d0,a0),a0
        ret [d2,d3,a2,a3],20
.Lpaint:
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
lut_manager_end:

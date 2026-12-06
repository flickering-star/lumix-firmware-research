/* GM1 Library actions on the reused GM5 parent/cell navigation.
 * API entries F0/20; event/draw callbacks CALLS with their own frames.
 * Stable metadata is the6144B native heap owner, never an image/video hole.
 * Only explicit Load/confirm actions call LDS1. No boot/card insertion read.
 * S: fixed96B reclaimed constant-list tail; +72metadata,+76phase,
 * +80file count,+84file selection,+88error. Phases0cells/1actions/2files/
 * 3confirm/4busy/6error. LDS1 at metadata+128, stable filenames+968,
 * stable cell names+3016, generic rows+448. Owner remains live until reset.
 */
        .text
        .am33_2
        .global lut_gm1_library_open,lut_gm1_library_event,lut_gm1_library_draw
        .global lut_gm1_library_scan,lut_gm1_library_commit,lut_gm1_library_dismiss
        .global lut_gm1_library_text,lut_gm1_library_is_text
        .global lut_gm1_library_menu_end
        .extern lut_library_open,lut_library_event,lut_library_restore_parent
        .extern lut_library_rows,lut_library_actions,lut_library_confirm
        .extern lut_library_message,lut_library_descriptors,lut_library_texts
        .extern lut_gm1_library_get,lut_gm1_import_standard
        .extern lut_load_dialog_init,lut_load_dialog_open,lut_load_dialog_file
        .extern lut_load_dialog_select,lut_load_dialog_close
        .extern lut_gm1_control_open,lut_gm1_cell_adopt,lut_gm1_cell_clear
        .extern lut_gm1_resource_class,lut_gm1_resource_text
        .extern native_screen,native_list_bind,native_next,native_previous
        .extern native_refresh,native_language_painter,native_memcpy
        .equ S,0x708f52c8

lut_gm1_library_open:
        call lut_library_open,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        clr d0
        mov d0,(S+76)
        mov d0,(S+88)
.Lreturn:
        ret [d2,d3,a2,a3],20

/* Resolve the owned metadata, with its control owner validated again. */
.Lowner:
        call lut_gm1_library_get,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lbad_owner
        mov (S+72),a0
        cmp a0,d0
        bne .Lbad_owner
        clr d0
        ret [d2,d3,a2,a3],20
.Lbad_owner:
        mov -18,d0
        ret [d2,d3,a2,a3],20

/* End the previous explicit dialog before its record can be reused. */
lut_gm1_library_dismiss:
        call .Lowner,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (128,a0),d0
        cmp 0,d0
        beq .Ldismiss_done
        add 128,a0
        call lut_load_dialog_close,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
.Ldismiss_done:
        clr d0
        ret [d2,d3,a2,a3],20

/* A complete selected-card scan, entered only by explicit Load from SD.
 * Copies bounded short names into the permanent RAM metadata before bind.
 */
lut_gm1_library_scan:
        call lut_gm1_library_dismiss,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        call lut_gm1_import_standard,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        call lut_gm1_control_open,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (S+72),a3
        mov a3,a0
        add 128,a0
        clr d0
        mov 80,d1
.Lzero_dialog:
        mov d0,(a0)
        inc4 a0
        sub 1,d1
        bne .Lzero_dialog
        mov a3,a0
        add 128,a0
        call lut_load_dialog_init,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov a3,a0
        add 128,a0
        call lut_load_dialog_open,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (148,a3),d2
        cmp 64,d2
        bhi .Lbad_owner
        mov d2,(S+80)
        clr d0
        mov d0,(S+84)
        mov a3,a2
        add 448,a2
        clr d3
.Lrows:
        cmp d2,d3
        bcc .Lrows_end
        movhu d3,(a2)
        mov 4,d0
        movbu d0,(2,a2)
        mov 1,d0
        movbu d0,(3,a2)
        clr d0
        mov d0,(4,a2)
        mov a3,a0
        add 128,a0
        mov d3,d0
        call lut_load_dialog_file,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lfile_error
        mov d0,a1
        add 19,a1
        mov d3,d0
        asl 5,d0
        mov a3,a0
        add 968,a0
        add d0,a0
        mov 15,d1
.Lname:
        movbu (a1),d0
        movhu d0,(a0)
        add 2,a0
        inc a1
        sub 1,d1
        cmp 0,d0
        beq .Lname_end
        cmp 0,d1
        bne .Lname
.Lname_end:
        clr d0
        movhu d0,(a0)
        add 8,a2
        inc d3
        bra .Lrows
.Lrows_end:
        mov 65535,d0
        mov d0,(a2)
        clr d0
        mov d0,(4,a2)
        ret [d2,d3,a2,a3],20
.Lfile_error:
        mov d1,d0
        ret [d2,d3,a2,a3],20

/* Confirmed file selection. Move its retained lease into the selected cell,
 * then close only temporary work/root storage. Active style stays Standard.
 */
lut_gm1_library_commit:
        call .Lowner,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov a0,a3
        mov (S+84),d0
        mov (S+80),d1
        cmp d1,d0
        bcc .Lbad_owner
        mov a3,a0
        add 128,a0
        mov 1,d1
        call lut_load_dialog_select,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (12,a3),a0
        mov a3,a1
        add 352,a1
        mov (S+8),d0
        call lut_gm1_cell_adopt,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (S+8),d0
        asl 5,d0
        mov a3,a0
        add 3016,a0
        add d0,a0
        mov (S+84),d0
        asl 5,d0
        mov a3,a1
        add 968,a1
        add d0,a1
        mov 32,d0
        call native_memcpy,[a2,a3],8
        call lut_gm1_library_dismiss,[d2,d3,a2,a3],20
        ret [d2,d3,a2,a3],20

lut_gm1_library_event:
        movm [d2,d3,a2,a3],(sp)
        add -16,sp
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov a0,(12,sp)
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
        bra .Lactions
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
        cmp 4,d3
        beq .Levent_done
        cmp 8,d2
        beq .Lback
        cmp 10,d2
        beq .Lback
        cmp 11,d2
        beq .Lback
        cmp 3,d2
        beq .Lback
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
        mov (0x70102938),a0
        movhu (0x7010292e),d0
        mov 1,d1
        call native_next,[d2,d3,a2],16
        bra .Lselected
.Lprevious:
        mov (0x70102938),a0
        movhu (0x7010292e),d0
        mov 1,d1
        call native_previous,[d2,d3,a2,a3],20
.Lselected:
        movhu d0,(0x7010292e)
        cmp 2,d3
        bne .Lrefresh
        mov d0,(S+84)
        bra .Lrefresh
.Lselect:
        movhu (0x7010292e),d2
        cmp 6,d3
        beq .Lactions
        cmp 1,d3
        beq .Laction
        cmp 2,d3
        beq .Lfile
        cmp 3,d3
        bne .Levent_done
        cmp 0,d2
        bne .Lfiles
        mov 4,d0
        mov d0,(S+76)
        call lut_gm1_library_commit,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lerror
        bra .Lactions
.Laction:
        cmp 0,d2
        beq .Lscan
        cmp 1,d2
        bne .Levent_done
        call .Lowner,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lerror
        mov (12,a0),a0
        mov (S+8),d0
        call lut_gm1_cell_clear,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lerror
        bra .Lactions
.Lscan:
        mov 4,d0
        mov d0,(S+76)
        call lut_gm1_library_scan,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lerror
.Lfiles:
        mov 2,d0
        mov d0,(S+76)
        mov (S+72),a0
        add 448,a0
        mov (S+84),d1
        mov (S+80),d0
        cmp 0,d0
        bne .Lbind
        mov lut_library_message,a0
        clr d1
        bra .Lbind
.Lfile:
        mov (S+80),d0
        cmp d0,d2
        bcc .Levent_done
        mov d2,(S+84)
        mov 3,d0
        mov d0,(S+76)
        mov lut_library_confirm,a0
        clr d1
        bra .Lbind
.Lback:
        cmp 3,d3
        beq .Lfiles
        call lut_gm1_library_dismiss,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lerror
        cmp 1,d3
        bne .Lactions
        clr d0
        mov d0,(S+76)
        mov lut_library_rows,a0
        mov (S+8),d1
        bra .Lbind
.Lactions:
        mov 1,d0
        mov d0,(S+76)
        mov lut_library_actions,a0
        clr d1
        bra .Lbind
.Lerror:
        mov d0,(S+88)
        mov 6,d0
        mov d0,(S+76)
        mov lut_library_message,a0
        clr d1
.Lbind:
        mov 0x10f0,d0
        call native_list_bind,[d2,a2],12
.Lrefresh:
        call native_refresh,[d2],8
.Levent_done:
        ret [d2,d3,a2,a3],32

/* The original Language-list orchestration and renderer consume these
 * descriptors. All name pointers remain in a native-owned metadata object.
 */
lut_gm1_library_draw:
        movm [d2,d3,a2,a3],(sp)
        add -4,sp
        mov (S+4),d0
        cmp 1,d0
        bne .Ldraw_done
        mov (S+76),d0
        cmp 6,d0
        bhi .Ldraw_done
        asl2 d0
        mov lut_library_descriptors,a0
        mov (d0,a0),a0
        mov 57,d0
        call native_language_painter,[d2,d3,a2,a3],68
.Ldraw_done:
        ret [d2,d3,a2,a3],20

/* Original frameless ABI: only D0/D1/A0 may change. Dynamic strings have
 * bounded permanent RAM storage; no borrowed directory pointer is exposed.
 */
lut_gm1_library_is_text:
        exthu d0
        cmp 7030,d0
        bcs .Lclass_stock
        cmp 7113,d0
        bhi .Lclass_stock
        mov 1,d0
        retf [],0
.Lclass_stock:
        jmp lut_gm1_resource_class

lut_gm1_library_text:
        mov d0,d1
        exthu d1
        cmp 121,d1
        bne .Lresource
        movhu (0x7022506e),d1
        cmp 0x10f0,d1
        bne .Ltext_stock
        mov 7030,d1
        bra .Lstatic
.Lresource:
        cmp 7030,d1
        bcs .Ltext_stock
        cmp 7113,d1
        bhi .Ltext_stock
        cmp 7040,d1
        bcs .Lstatic
        mov (S+72),a0
        mov a0,d1
        and 3,d1
        bne .Lstatic_again
        mov a0,d1
        cmp 0x70789490,d1
        bcs .Lstatic_again
        cmp 0x708e007c,d1
        bhi .Lstatic_again
        mov (a0),d1
        cmp 0x314c4d47,d1
        bne .Lstatic_again
        mov (4,a0),d1
        cmp a0,d1
        bne .Lstatic_again
        mov (8,a0),d1
        cmp 6144,d1
        bne .Lstatic_again
        mov d0,d1
        exthu d1
        sub 7040,d1
        cmp 10,d1
        bcs .Lcell_name
        sub 10,d1
        cmp 64,d1
        bcc .Lstatic_again
        asl 5,d1
        add 968,a0
        bra .Ldynamic
.Lcell_name:
        asl 5,d1
        add 3016,a0
.Ldynamic:
        add d1,a0
        movhu (a0),d1
        cmp 0,d1
        beq .Lstatic_again
        retf [],0
.Lstatic_again:
        mov d0,d1
        exthu d1
.Lstatic:
        sub 7030,d1
        asl2 d1
        mov lut_library_texts,a0
        mov (d1,a0),a0
        retf [],0
.Ltext_stock:
        jmp lut_gm1_resource_text
lut_gm1_library_menu_end:

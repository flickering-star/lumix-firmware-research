/* GM1 live-library snapshot to an owned pointer-free v2 staging image.
 * APIs CALL F0/20, A0=validated6144B Library owner. Export returnsD0status,
 * D1staging/0. Release closes only its temporary regular-region workspace.
 * Library+32GST1,+36try-gate,+40phase0closed/1workspace/2exported/3error,
 * +44status,+48sequence,+52mask,+56stage,+64..95ownedLIL1. LDS1 starts128.
 * CTRL+76 serializes cell/name copies; slow CRC/checking follows its release.
 * No NOR access, save/publication, UI/boot caller or persistent pointer.
 */
        .text
        .am33_2
        .global lut_gm1_store_export,lut_gm1_store_release
        .global lut_gm1_store_capture_enter,lut_gm1_store_capture_leave
        .global lut_gm1_store_export_end
        .extern lut_gm1_library_get,lut_image_view,lut_import_image_view
        .extern lut_import_image_lease_open,lut_import_image_lease_close
        .extern lut_gm1_record_check_table,lut_store_name_check
        .extern lut_store_crc32,lut_store_image_check,native_context,native_memcpy
        .equ MAGIC,0x31545347
        .equ REQUEST,28672
        .equ STAGING,23552
        .equ CONTENT,22264
        .equ BODY,22200
        .equ PADDED,22528

.Lowner:
        mov a0,a3
        mov (0x8050),d0
        cmp 0,d0
        bne .Linvalid
        mov (0x93f00030),d0
        cmp 0x7be2ce04,d0
        bne .Linvalid
        call native_context,[],0
        extbu d0
        cmp 0,d0
        bne .Linvalid
        call lut_gm1_library_get,[d2,d3,a2,a3],20
        cmp a3,d0
        bne .Linvalid
        cmp 0,d0
        beq .Linvalid
        clr d0
        ret [d2,d3,a2,a3],20
.Linvalid:
        mov -18,d0
        clr d1
        ret [d2,d3,a2,a3],20

.Lenter:
        call .Lowner,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (32,a3),d0
        cmp MAGIC,d0
        beq .Lclaim
        cmp 0,d0
        bne .Linvalid
        mov a3,a0
        add 32,a0
        mov 24,d1
.Lfresh:
        mov (a0),d0
        cmp 0,d0
        bne .Linvalid
        inc4 a0
        sub 1,d1
        bne .Lfresh
        mov MAGIC,d0
        mov d0,(32,a3)
.Lclaim:
        mov psw,d2
        and 63487,psw
        mov (36,a3),d0
        cmp 0,d0
        bne .Lbusy
        mov 1,d0
        mov d0,(36,a3)
        mov d2,psw
        clr d0
.Lreturn:
        ret [d2,d3,a2,a3],20
.Lbusy:
        mov d2,psw
        mov -2,d0
        ret [d2,d3,a2,a3],20
.Lleave:
        mov psw,d2
        and 63487,psw
        clr d0
        mov d0,(36,a3)
        mov d2,psw
        ret [d2,d3,a2,a3],20

.Lworkspace:
        mov (64,a3),d0
        cmp 0,d0
        beq .Lallocate
        cmp 0x314c494c,d0
        bne .Linvalid
        mov (68,a3),d0
        cmp 1,d0
        beq .Lview
        cmp 2,d0
        beq .Lrecycle
        cmp 3,d0
        bne .Linvalid
.Lrecycle:
        mov a3,a0
        add 64,a0
        call lut_import_image_lease_close,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (72,a3),d0
        .irp offset,76,80,84
        mov (\offset,a3),d1
        or d1,d0
        .endr
        cmp 0,d0
        bne .Linvalid
        mov (88,a3),d0
        cmp REQUEST,d0
        bne .Linvalid
        mov a3,a0
        add 64,a0
        mov 8,d1
        clr d0
.Lzero_lease:
        mov d0,(a0)
        inc4 a0
        sub 1,d1
        bne .Lzero_lease
.Lallocate:
        mov a3,a0
        add 64,a0
        mov REQUEST,d0
        call lut_import_image_lease_open,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov a3,a0
        add 64,a0
        call lut_import_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Linvalid
        cmp REQUEST,d1
        bne .Linvalid
        mov d0,a2
        mov d0,a0
        mov 32,d0
        mov 214,d1
        call .Lfill,[d2,d3,a2,a3],20
        mov a2,a0
        add REQUEST-32,a0
        mov 32,d0
        mov 214,d1
        call .Lfill,[d2,d3,a2,a3],20
.Lview:
        mov a3,a0
        add 64,a0
        call lut_import_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Linvalid
        cmp REQUEST,d1
        bne .Linvalid
        mov d0,a2
        mov (88,a3),d0
        cmp REQUEST,d0
        bne .Linvalid
        mov a2,a0
        mov 32,d1
.Lfront_guard:
        movbu (a0),d0
        cmp 214,d0
        bne .Linvalid
        inc a0
        sub 1,d1
        bne .Lfront_guard
        mov a2,a0
        add REQUEST-32,a0
        mov 32,d1
.Ltail_guard:
        movbu (a0),d0
        cmp 214,d0
        bne .Linvalid
        inc a0
        sub 1,d1
        bne .Ltail_guard
        add 32,a2
        mov a2,(56,a3)
        mov 1,d0
        mov d0,(40,a3)
        mov a2,d1
        clr d0
        ret [d2,d3,a2,a3],20

/* Check LDS1 idle/closed before and after copying; a candidate/import's
 * caption publication is outside the old cell gate until dialog Close. */
.Ldialog_idle:
        mov (128,a3),d0
        cmp 0,d0
        beq .Ldialog_ok
        cmp 0x3153444c,d0
        bne .Linvalid
        mov (132,a3),d0
        cmp 0,d0
        beq .Ldialog_ok
        cmp 5,d0
        bne .Ldialog_busy
.Ldialog_ok:
        clr d0
        ret [d2,d3,a2,a3],20
.Ldialog_busy:
        mov -2,d0
        ret [d2,d3,a2,a3],20

lut_gm1_store_capture_enter:
        mov a0,a3
        call .Lowner,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        call .Ldialog_idle,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (12,a3),a2
        mov (12,a2),d0
        cmp 2,d0
        bne .Linvalid
        mov (64,a2),d0
        cmp 13,d0
        bne .Linvalid
        mov a2,a0
        add 32,a0
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Linvalid
        cmp 3072,d1
        bne .Linvalid
        mov d0,a0
        mov (16,a2),d1
        cmp d1,d0
        bne .Linvalid
        mov (32,a0),d0
        cmp 0x31504647,d0
        bne .Linvalid
        mov (36,a0),d0
        cmp a2,d0
        bne .Linvalid
        mov psw,d3
        and 63487,psw
        mov (76,a2),d0
        cmp 0,d0
        bne .Lcapture_busy
        mov (12,a2),d0
        cmp 2,d0
        bne .Lcapture_busy
        mov 1,d0
        mov d0,(76,a2)
        mov d3,psw
        mov a0,d1
        clr d0
        ret [d2,d3,a2,a3],20
.Lcapture_busy:
        mov d3,psw
        mov -2,d0
        clr d1
        ret [d2,d3,a2,a3],20

lut_gm1_store_capture_leave:
        mov a0,a3
        call .Lowner,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (12,a3),a0
        mov (76,a0),d0
        cmp 1,d0
        bne .Linvalid
        mov psw,d2
        and 63487,psw
        clr d0
        mov d0,(76,a0)
        mov d2,psw
        ret [d2,d3,a2,a3],20

lut_gm1_store_export:
        add -40,sp
        mov a0,a3
        clr d0
        mov d0,(32,sp)
        call .Lenter,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lexport_return
        call .Lworkspace,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lexport_error
        mov d1,a2
        mov a2,a0
        mov STAGING,d0
        mov 255,d1
        call .Lfill,[d2,d3,a2,a3],20
        mov a2,a0
        mov CONTENT,d0
        clr d1
        call .Lfill,[d2,d3,a2,a3],20
        mov a3,a0
        call lut_gm1_store_capture_enter,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lexport_error
        mov d1,(4,sp)
        mov 1,d0
        mov d0,(32,sp)
        mov (12,a3),a0
        mov (72,a0),d0
        cmp 0,d0
        beq .Lexport_invalid
        cmp -1,d0
        beq .Lexport_invalid
        mov d0,(8,sp)
        mov d0,(16,a2)
        mov (0x708f47a4),a0
        movhu (304,a0),d0
        cmp 1023,d0
        bhi .Lexport_invalid
        mov d0,(12,sp)
        mov d0,(20,a2)
        mov 0x4c354d47,d0
        mov d0,(a2)
        mov 0x00325455,d0
        mov d0,(4,a2)
        mov 2,d0
        mov d0,(8,a2)
        mov 10,d0
        mov d0,(12,a2)
        mov BODY,d0
        mov d0,(24,a2)
        clr d2
        mov a2,d3
        add 64,d3
.Lcell:
        mov (4,sp),a0
        add 1792,a0
        mov d2,d0
        asl 6,d0
        add d0,a0
        mov (12,sp),d0
        lsr d2,d0
        and 1,d0
        beq .Lempty_cell
        mov (60,a0),d0
        cmp 1,d0
        bne .Lexport_invalid
        mov (36,a0),d0
        cmp 0,d0
        beq .Lexport_invalid
        mov (8,sp),d1
        cmp d1,d0
        bhi .Lexport_invalid
        mov d3,a1
        mov d0,(8,a1)
        mov (32,a0),d0
        mov d0,(16,sp)
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lexport_invalid
        cmp 2284,d1
        bcs .Lexport_invalid
        mov (16,sp),d1
        cmp d1,d0
        bne .Lexport_invalid
        mov d0,a0
        call lut_gm1_record_check_table,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lexport_invalid
        mov d2,d0
        asl 5,d0
        mov a3,a0
        add 3016,a0
        add d0,a0
        mov d3,a1
        add 16,a1
        mov 16,d1
.Lname_copy:
        movhu (a0),d0
        cmp 127,d0
        bhi .Lexport_invalid
        movbu d0,(a1)
        add 2,a0
        inc a1
        sub 1,d1
        bne .Lname_copy
        mov d3,a0
        add 16,a0
        mov 1,d0
        call lut_store_name_check,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lvlt_name
        mov d3,a0
        add 16,a0
        mov 2,d0
        call lut_store_name_check,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lexport_invalid
        mov 2,d0
        bra .Lname_kind
.Lvlt_name:
        mov 1,d0
.Lname_kind:
        mov d3,a0
        mov d0,(4,a0)
        mov 1,d0
        mov d0,(a0)
        add 32,a0
        mov (16,sp),a1
        add 96,a1
        mov 2188,d0
        call native_memcpy,[a2,a3],8
        bra .Lnext_cell
.Lempty_cell:
        mov 16,d1
.Lempty_words:
        mov (a0),d0
        cmp 0,d0
        bne .Lexport_invalid
        inc4 a0
        sub 1,d1
        bne .Lempty_words
.Lnext_cell:
        add 2220,d3
        inc d2
        cmp 10,d2
        bcs .Lcell
        call .Ldialog_idle,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lexport_error
        mov a3,a0
        call lut_gm1_store_capture_leave,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lexport_error
        clr d0
        mov d0,(32,sp)
        clr d2
        mov a2,d3
        add 64,d3
.Lrecord_crc:
        mov (12,sp),d0
        lsr d2,d0
        and 1,d0
        beq .Lcrc_next
        mov d3,a0
        add 32,a0
        mov 2188,d0
        call lut_store_crc32,[d2,d3,a2,a3],20
        mov d3,a0
        mov d0,(12,a0)
.Lcrc_next:
        add 2220,d3
        inc d2
        cmp 10,d2
        bcs .Lrecord_crc
        mov a2,a0
        add 64,a0
        mov BODY,d0
        call lut_store_crc32,[d2,d3,a2,a3],20
        mov d0,(28,a2)
        mov a2,a0
        mov 32,d0
        call lut_store_crc32,[d2,d3,a2,a3],20
        mov d0,(32,a2)
        mov 0x434c3547,d0
        mov d0,(PADDED,a2)
        mov 0x0032544d,d0
        mov d0,(PADDED+4,a2)
        mov (8,sp),d0
        mov d0,(PADDED+8,a2)
        mov (32,a2),d0
        mov d0,(PADDED+12,a2)
        mov a2,a0
        clr d0
        call lut_store_image_check,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lexport_error
        mov (8,sp),d0
        mov d0,(48,a3)
        mov (12,sp),d0
        mov d0,(52,a3)
        mov 2,d0
        mov d0,(40,a3)
        clr d0
        mov d0,(44,a3)
        call .Lleave,[d2,d3,a2,a3],20
        mov a2,d1
        clr d0
        ret [d2,d3,a2,a3],60
.Lexport_invalid:
        mov -18,d0
.Lexport_error:
        mov d0,(20,sp)
        mov (32,sp),d0
        cmp 0,d0
        beq .Lexport_unlocked
        mov a3,a0
        call lut_gm1_store_capture_leave,[d2,d3,a2,a3],20
.Lexport_unlocked:
        mov (20,sp),d0
        mov d0,(44,a3)
        mov 3,d0
        mov d0,(40,a3)
        call .Lleave,[d2,d3,a2,a3],20
        mov (20,sp),d0
.Lexport_return:
        clr d1
        ret [d2,d3,a2,a3],60

lut_gm1_store_release:
        mov a0,a3
        call .Lenter,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (64,a3),d0
        cmp 0,d0
        beq .Lreleased
        mov a3,a0
        add 64,a0
        call lut_import_image_lease_close,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lrelease_error
.Lreleased:
        clr d0
        .irp offset,40,44,48,52,56
        mov d0,(\offset,a3)
        .endr
        call .Lleave,[d2,d3,a2,a3],20
        clr d0
        ret [d2,d3,a2,a3],20
.Lrelease_error:
        mov d0,d3
        call .Lleave,[d2,d3,a2,a3],20
        mov d3,d0
        ret [d2,d3,a2,a3],20

.Lfill:
        cmp 0,d0
        beq .Lreturn
.Lfill_byte:
        movbu d1,(a0)
        inc a0
        sub 1,d0
        bne .Lfill_byte
        ret [d2,d3,a2,a3],20
lut_gm1_store_export_end:

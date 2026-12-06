/* Explicit selected VLT -> bounded read -> native parser, no library commit.
 * A0=completed owned root list,A1=fresh initialized32768-byte VLT context,
 * D0=selected index,D1=maxfile bytes. CALL F0/20. Context tail: cancel flag@40,
 * read buffer1024@30720, owned32-byte session@31744, native close status@44.
 * Rechecks mounted generation for every read. Closes before final parser status
 * can become complete. Parse/read/cancel errors close the owned session and
 * never publish complete. Invalid/busy arguments do not touch foreign sessions.
 * Original file API locking and semantics are retained. No startup hook.
 * CUBE_IMPORT reuses this controller with a separate512KiB parser context,
 * buffer@520192,session@521216 and .cube validation; VLT binary unchanged.
 */
        .text
        .am33_2
        .global lut_vlt_import,lut_vlt_import_code_end
        .extern lut_root_open,lut_root_current,lut_sd_read,lut_sd_close
        .extern root_text_feed,root_text_finish
        .ifdef CUBE_IMPORT
        .global lut_cube_import,lut_cube_import_code_end
        .set lut_cube_import,lut_vlt_import
        .set lut_cube_import_code_end,lut_vlt_import_code_end
        .equ PARSER_MAGIC,0x31425543
        .equ READ_BUFFER,520192
        .equ READ_SESSION,521216
        .else
        .equ PARSER_MAGIC,0x31544c56
        .equ READ_BUFFER,30720
        .equ READ_SESSION,31744
        .endif

lut_vlt_import:
        cmp 0,a0
        beq .Linvalid
        cmp 0,a1
        beq .Linvalid
        mov a0,d2
        and 3,d2
        bne .Linvalid
        mov a1,d2
        and 3,d2
        bne .Linvalid
        mov (a1),d2
        cmp PARSER_MAGIC,d2
        bne .Linvalid
        mov (4,a1),d2
        cmp 1,d2
        bne .Lbusy
        .irp offset,8,12,16,20,READ_SESSION,READ_SESSION+16
        mov (\offset,a1),d2
        cmp 0,d2
        bne .Lbusy
        .endr
        mov (a0),d2
        cmp 0x3152544c,d2
        beq .Lroot_ok
        cmp 0x3158454c,d2
        bne .Linvalid
.Lroot_ok:
        mov a0,a2
        mov a1,a3
        add -8,sp
        mov (40,a3),d2
        cmp 0,d2
        bne .Lcancel_before
        mov a3,a1
        add READ_SESSION,a1
        mov d0,(4,sp)
        call lut_root_open,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
        mov (4,sp),d0
        mov 80,d1
        mul d1,d0
        mov a2,a0
        add d0,a0
        mov (a2),d0
        cmp 0x3152544c,d0
        beq .Lfat_name
        add 9747,a0
        bra .Lextension
.Lfat_name:
        add 1043,a0
.Lextension:
        movbu (a0),d0
        inc a0
        cmp 0,d0
        beq .Lformat_error
        cmp 46,d0
        bne .Lextension
        movbu (a0),d0
        or 32,d0
        .ifdef CUBE_IMPORT
        cmp 99,d0
        bne .Lformat_error
        movbu (1,a0),d0
        or 32,d0
        cmp 117,d0
        bne .Lformat_error
        movbu (2,a0),d0
        or 32,d0
        cmp 98,d0
        bne .Lformat_error
        movbu (3,a0),d0
        .ifdef STOCK_ALIAS_CUBE
        cmp 0,d0
        beq .Lcube_alias_extension_end
        .endif
        or 32,d0
        cmp 101,d0
        bne .Lformat_error
        movbu (4,a0),d0
        .ifdef STOCK_ALIAS_CUBE
.Lcube_alias_extension_end:
        .endif
        .else
        cmp 118,d0
        bne .Lformat_error
        movbu (1,a0),d0
        or 32,d0
        cmp 108,d0
        bne .Lformat_error
        movbu (2,a0),d0
        or 32,d0
        cmp 116,d0
        bne .Lformat_error
        movbu (3,a0),d0
        .endif
        cmp 0,d0
        bne .Lformat_error
.Lread:
        mov (40,a3),d0
        cmp 0,d0
        bne .Lcancel
        call lut_root_current,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lclose_failed
        mov a3,a0
        add READ_SESSION,a0
        mov a3,a1
        add READ_BUFFER,a1
        mov 1024,d0
        call lut_sd_read,[d2,d3,a2,a3],20
        cmp 0,d0
        blt .Lread_error
        mov d0,d3
        call lut_root_current,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lclose_failed
        mov (40,a3),d0
        cmp 0,d0
        bne .Lcancel
        cmp 0,d3
        beq .Leof
        mov a3,a0
        mov a3,a1
        add READ_BUFFER,a1
        mov d3,d0
        call root_text_feed,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lclose_failed
        bra .Lread
.Leof:
        mov a3,a0
        add READ_SESSION,a0
        call lut_sd_close,[d2,d3,a2,a3],20
        mov (READ_SESSION+24,a3),d1
        mov d1,(44,a3)
        cmp 0,d0
        bne .Lclose_error
        call lut_root_current,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
        mov (40,a3),d0
        cmp 0,d0
        bne .Lcancel
        mov a3,a0
        call root_text_finish,[d2,d3,a2,a3],20
        ret [d2,d3,a2,a3],28
.Lread_error:
        mov -9,d0
        bra .Lclose_failed
.Lformat_error:
        mov -13,d0
        bra .Lclose_failed
.Lcancel:
        mov -12,d0
.Lclose_failed:
        mov d0,(4,sp)
        mov a3,a0
        add READ_SESSION,a0
        call lut_sd_close,[d2,d3,a2,a3],20
        mov (READ_SESSION+24,a3),d1
        mov d1,(44,a3)
        mov (4,sp),d0
        bra .Lfailed
.Lclose_error:
        mov -10,d0
        bra .Lfailed
.Lcancel_before:
        mov -12,d0
.Lfailed:
        mov d0,(28,a3)
        mov 3,d1
        mov d1,(4,a3)
        ret [d2,d3,a2,a3],28
.Linvalid:
        mov -1,d0
        ret [d2,d3,a2,a3],20
.Lbusy:
        mov -2,d0
        ret [d2,d3,a2,a3],20
lut_vlt_import_code_end:

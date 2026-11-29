/* Explicit LUT import read session; no boot/card-insertion hook.
 * All functions use direct CALL [d2,d3,a2,a3],20. No extra MOVM on entry.
 * Owned, aligned 32-byte context: handle,size,remaining,error,magic,total,
 * native_close_status,reserved. Caller initializes it to zero.
 * open: A0=root path, A1=context, D0=max bytes (1..8MiB), D1=FS profile
 *       (1=FAT32,2=exFAT). Return0 or negative error; failures retain context.
 * read: A0=context, A1=owned destination, D0=capacity/request (1..4096).
 *       Return bytes,0=complete EOF,negative error. Read failures close handle.
 * close: A0=context; return0 or negative. Closed contexts may be closed again.
 * path_allowed: A0=path, D0=FS profile; return0 or -1. Alphanumeric stem,
 *       .cube/.vlt, exact A:\ root. Panasonic S9 filename limits.
 * This module does not enumerate, parse, allocate, commit or write to SD/NOR.
 * Ordinary D-register small loads avoid the observed extended-A-load fault.
 */
        .text
        .am33_2
        .global lut_sd_path_allowed,lut_sd_open,lut_sd_read,lut_sd_close
        .global lut_sd_open_path_checked
        .global lut_sd_code_end,lut_sd_read_mode
        .extern native_file_open,native_file_size,native_file_read,native_file_close
        .equ LS_MAGIC,0x3146534c

lut_sd_path_allowed:
        cmp 0,a0
        beq .Lpath_bad
        cmp 1,d0
        beq .Lfat32
        cmp 2,d0
        bne .Lpath_bad
        mov 251,d3
        bra .Lprefix
.Lfat32:
        mov 8,d3
.Lprefix:
        movbu (a0),d0
        cmp 65,d0
        bne .Lpath_bad
        movbu (1,a0),d0
        cmp 58,d0
        bne .Lpath_bad
        movbu (2,a0),d0
        cmp 92,d0
        bne .Lpath_bad
        mov a0,a2
        add 3,a2
        clr d2
.Lstem:
        movbu (a2),d0
        cmp 46,d0
        beq .Lextension
        cmp d3,d2
        bge .Lpath_bad
        cmp 48,d0
        blt .Lpath_bad
        cmp 57,d0
        ble .Lstem_next
        or 32,d0
        cmp 97,d0
        blt .Lpath_bad
        cmp 122,d0
        bgt .Lpath_bad
.Lstem_next:
        inc d2
        inc a2
        bra .Lstem
.Lextension:
        cmp 0,d2
        beq .Lpath_bad
        movbu (1,a2),d0
        or 32,d0
        cmp 118,d0
        beq .Lvlt
        cmp 99,d0
        bne .Lpath_bad
        /* .cube has five characters including dot; exFAT max255 total. */
        cmp 250,d2
        bgt .Lpath_bad
        movbu (2,a2),d0
        or 32,d0
        cmp 117,d0
        bne .Lpath_bad
        movbu (3,a2),d0
        or 32,d0
        cmp 98,d0
        bne .Lpath_bad
        movbu (4,a2),d0
        or 32,d0
        cmp 101,d0
        bne .Lpath_bad
        movbu (5,a2),d0
        bra .Lend_extension
.Lvlt:
        movbu (2,a2),d0
        or 32,d0
        cmp 108,d0
        bne .Lpath_bad
        movbu (3,a2),d0
        or 32,d0
        cmp 116,d0
        bne .Lpath_bad
        movbu (4,a2),d0
.Lend_extension:
        cmp 0,d0
        bne .Lpath_bad
        clr d0
        ret [d2,d3,a2,a3],20
.Lpath_bad:
        mov -1,d0
        ret [d2,d3,a2,a3],20

lut_sd_open:
        cmp 0,a1
        beq .Linvalid
        mov a1,d2
        and 3,d2
        bne .Linvalid
        cmp 1,d0
        blt .Linvalid
        cmp 0x800000,d0
        bgt .Linvalid
        mov (a1),d2
        cmp 0,d2
        bne .Lbusy
        mov (16,a1),d2
        cmp 0,d2
        bne .Lbusy
        mov d0,d2
        mov d1,d3
        mov a1,a2
        mov a0,a3
        mov d3,d0
        call lut_sd_path_allowed,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Linvalid
/* Internal common body: D2=validated cap,A2=fresh read context,A3=checked
 * physical root path; caller owns the same F0/20 frame. The FAT adapter can
 * use a decoder-verified on-disk alias after separately checking its logical
 * LUT name. Merely exporting this label does not change existing bytes.
 */
lut_sd_open_path_checked:
        mov a3,a0
        mov lut_sd_read_mode,a1
        call native_file_open,[d2,d3],32
        cmp 0,a0
        beq .Lopen_failed
        mov a0,d3
        call native_file_size,[],8
        cmp 1,d0
        blt .Lsize_failed
        cmp d2,d0
        bgt .Lsize_failed
        mov d3,(a2)
        mov d0,(4,a2)
        mov d0,(8,a2)
        clr d0
        mov d0,(12,a2)
        mov d0,(20,a2)
        mov d0,(24,a2)
        mov d0,(28,a2)
        mov LS_MAGIC,d1
        mov d1,(16,a2)
        ret [d2,d3,a2,a3],20
.Lsize_failed:
        mov d3,a0
        call native_file_close,[d2],8
        mov -4,d0
        ret [d2,d3,a2,a3],20
.Lopen_failed:
        mov -3,d0
        ret [d2,d3,a2,a3],20
.Lbusy:
        mov -2,d0
        ret [d2,d3,a2,a3],20

lut_sd_read:
        cmp 0,a0
        beq .Linvalid
        mov a0,d1
        and 3,d1
        bne .Linvalid
        cmp 0,a1
        beq .Linvalid
        cmp 1,d0
        blt .Linvalid
        cmp 4096,d0
        bgt .Linvalid
        mov (16,a0),d1
        cmp LS_MAGIC,d1
        bne .Linvalid
        mov (a0),d1
        cmp 0,d1
        beq .Linvalid
        mov (8,a0),d1
        cmp 0,d1
        beq .Leof
        cmp d0,d1
        bge .Lrequest_bounded
        mov d1,d0
.Lrequest_bounded:
        mov d0,d2
        mov a0,a2
        mov a1,a3
        mov (a2),a1
        mov a3,a0
        call native_file_read,[a2],20
        cmp 1,d0
        blt .Lread_failed
        cmp d2,d0
        bgt .Lread_failed
        mov (8,a2),d1
        sub d0,d1
        mov d1,(8,a2)
        mov (20,a2),d1
        add d0,d1
        mov d1,(20,a2)
        ret [d2,d3,a2,a3],20
.Lread_failed:
        mov (a2),a0
        call native_file_close,[d2],8
        mov d0,(24,a2)
        clr d0
        mov d0,(a2)
        mov d0,(16,a2)
        mov -5,d0
        mov d0,(12,a2)
        ret [d2,d3,a2,a3],20
.Leof:
        clr d0
        ret [d2,d3,a2,a3],20

lut_sd_close:
        cmp 0,a0
        beq .Linvalid
        mov a0,d0
        and 3,d0
        bne .Linvalid
        mov (16,a0),d0
        cmp LS_MAGIC,d0
        beq .Lclose_valid
        cmp 0,d0
        bne .Linvalid
        mov (a0),d0
        cmp 0,d0
        bne .Linvalid
        ret [d2,d3,a2,a3],20
.Lclose_valid:
        mov a0,a2
        mov (a2),a0
        cmp 0,a0
        beq .Linvalid
        call native_file_close,[d2],8
        mov d0,(24,a2)
        mov d0,d1
        clr d0
        mov d0,(a2)
        mov d0,(16,a2)
        cmp 0,d1
        beq .Lclosed
        mov -6,d0
        mov d0,(12,a2)
.Lclosed:
        ret [d2,d3,a2,a3],20
.Linvalid:
        mov -1,d0
        ret [d2,d3,a2,a3],20
lut_sd_code_end:
        .balign 4
lut_sd_read_mode:
        .asciz "rb"

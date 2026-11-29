/* Bounded Panasonic VLT Rev1.0 stream parser, no I/O or library mutation.
 * init(A0=aligned32768-byte owned context,D0=capacity), feed(A0,A1=chunk,
 * D0=0..4096bytes), finish(A0). All direct CALL F0/20.
 * Header: magic,status(1active,2complete,3failed),bytes,lineLength,
 * headerPhase,rows,reserved,error,skipLF,lineNumber. Line1024@128,
 * RGB16 rows4913*6@1152. Successful finish alone publishes complete status.
 * Whitespace is ASCII space/tab; CRLF/LF/CR accepted across chunk boundaries.
 * Header matches retained official Rev1.0 files. Row values must be0..4095.
 * No dynamic allocation, boot/insertion hook, guessed transfer or base style.
 * CUBE_FORMAT builds a separate512KiB Cube counterpart with external line,
 * UTF8 and finish handlers. The ordinary VLT binary must remain byte-identical.
 */
        .text
        .am33_2
        .global lut_vlt_init,lut_vlt_feed,lut_vlt_finish,lut_vlt_code_end,lut_vlt_end
        .ifdef CUBE_FORMAT
        .global lut_cube_init,lut_cube_feed,lut_cube_finish,lut_cube_code_end,lut_cube_end
        .set lut_cube_init,lut_vlt_init
        .set lut_cube_feed,lut_vlt_feed
        .set lut_cube_finish,lut_vlt_finish
        .set lut_cube_code_end,lut_vlt_code_end
        .set lut_cube_end,lut_vlt_end
        .extern cube_text_line,cube_text_finish,cube_utf8_byte
        .set .Lline,cube_text_line
        .equ VLT_MAGIC,0x31425543
        .equ TEXT_BYTES,524288
        .equ TEXT_WORDS,131072
        .else
        .equ VLT_MAGIC,0x31544c56
        .equ TEXT_BYTES,32768
        .equ TEXT_WORDS,8192
        .endif

lut_vlt_init:
        cmp TEXT_BYTES,d0
        bcs .Linvalid
        cmp 0,a0
        beq .Linvalid
        mov a0,d0
        and 3,d0
        bne .Linvalid
        mov a0,a2
        mov TEXT_WORDS,d1
.Lclear:
        mov d0,(a0)
        inc4 a0
        sub 1,d1
        bne .Lclear
        mov VLT_MAGIC,d0
        mov d0,(a2)
        mov 1,d0
        mov d0,(4,a2)
        .ifdef CUBE_FORMAT
        mov 65536,d0
        mov d0,(76,a2)
        mov d0,(80,a2)
        mov d0,(84,a2)
        .endif
        clr d0
        ret [d2,d3,a2,a3],20

lut_vlt_feed:
        cmp 4096,d0
        bhi .Linvalid
        cmp 0,a0
        beq .Linvalid
        mov a0,d1
        and 3,d1
        bne .Linvalid
        mov (a0),d1
        cmp VLT_MAGIC,d1
        bne .Linvalid
        mov (4,a0),d1
        cmp 1,d1
        bne .Lnot_active
        cmp 0,d0
        beq .Lempty_feed
        cmp 0,a1
        beq .Linvalid
        mov (8,a0),d1
        add d0,d1
        cmp 0x800000,d1
        bhi .Lbyte_limit_initial
        add -12,sp
        mov a0,a2
        mov a1,a3
        mov d0,d2
.Lbyte:
        movbu (a3),d0
        inc a3
        sub 1,d2
        mov (8,a2),d1
        inc d1
        mov d1,(8,a2)
        mov d0,d3
        .ifdef CUBE_FORMAT
        call cube_utf8_byte,[d2,d3,a2,a3],20
        cmp 1,d0
        beq .Lnext_byte
        cmp 0,d0
        bne .Lfeed_failed
        .endif
        mov (32,a2),d0
        cmp 0,d0
        beq .Lnormal_byte
        clr d0
        mov d0,(32,a2)
        cmp 10,d3
        beq .Lnext_byte
.Lnormal_byte:
        cmp 13,d3
        beq .Lcr
        cmp 10,d3
        beq .Lnewline
        cmp 9,d3
        beq .Lappend
        cmp 32,d3
        bcs .Lascii_bad
        .ifndef CUBE_FORMAT
        cmp 126,d3
        bhi .Lascii_bad
        .endif
.Lappend:
        mov (12,a2),d0
        cmp 1023,d0
        bcc .Lline_limit
        mov a2,a0
        add 128,a0
        add d0,a0
        movbu d3,(a0)
        mov (12,a2),d0
        inc d0
        mov d0,(12,a2)
        bra .Lnext_byte
.Lcr:
        mov 1,d0
        mov d0,(32,a2)
.Lnewline:
        call .Lline,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfeed_failed
        clr d0
        mov d0,(12,a2)
.Lnext_byte:
        cmp 0,d2
        bne .Lbyte
        clr d0
        ret [d2,d3,a2,a3],32
.Lascii_bad:
        mov -3,d0
        bra .Lfeed_failed
.Lline_limit:
        mov -8,d0
.Lfeed_failed:
        mov d0,(28,a2)
        mov 3,d1
        mov d1,(4,a2)
        ret [d2,d3,a2,a3],32
.Lbyte_limit_initial:
        mov -7,d0
        mov d0,(28,a0)
        mov 3,d1
        mov d1,(4,a0)
        ret [d2,d3,a2,a3],20
.Lempty_feed:
        clr d0
        ret [d2,d3,a2,a3],20
.Lnot_active:
        cmp 3,d1
        bne .Lfinished_feed
        mov (28,a0),d0
        ret [d2,d3,a2,a3],20
.Lfinished_feed:
        mov -2,d0
        ret [d2,d3,a2,a3],20

lut_vlt_finish:
        cmp 0,a0
        beq .Linvalid
        mov a0,d0
        and 3,d0
        bne .Linvalid
        mov (a0),d0
        cmp VLT_MAGIC,d0
        bne .Linvalid
        mov (4,a0),d1
        cmp 3,d1
        beq .Lnot_active
        cmp 2,d1
        beq .Lempty_feed
        cmp 1,d1
        bne .Linvalid
        mov a0,a2
        mov (12,a2),d0
        cmp 0,d0
        beq .Lfinish_count
        call .Lline,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfinish_failed
        clr d0
        mov d0,(12,a2)
.Lfinish_count:
        .ifdef CUBE_FORMAT
        call cube_text_finish,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfinish_failed
        .else
        mov (16,a2),d0
        cmp 4,d0
        bne .Lmissing
        mov (20,a2),d0
        cmp 4913,d0
        bne .Lmissing
        .endif
        mov 2,d0
        mov d0,(4,a2)
        clr d0
        ret [d2,d3,a2,a3],20
.Lmissing:
        mov -5,d0
.Lfinish_failed:
        mov d0,(28,a2)
        mov 3,d1
        mov d1,(4,a2)
        ret [d2,d3,a2,a3],20
.Linvalid:
        mov -1,d0
        ret [d2,d3,a2,a3],20

/* A2=state; trim line in place, parse only into uncommitted owned staging. */
        .ifndef CUBE_FORMAT
.Lline:
        add -16,sp
        mov (36,a2),d0
        inc d0
        mov d0,(36,a2)
        mov a2,a0
        add 128,a0
        mov a0,a1
        mov (12,a2),d0
        add d0,a1
.Lleft:
        cmp a1,a0
        beq .Ltrimmed
        movbu (a0),d0
        cmp 32,d0
        beq .Lleft_next
        cmp 9,d0
        bne .Lright
.Lleft_next:
        inc a0
        bra .Lleft
.Lright:
        cmp a0,a1
        beq .Ltrimmed
        sub 1,a1
        movbu (a1),d0
        cmp 32,d0
        beq .Lright
        cmp 9,d0
        beq .Lright
        inc a1
.Ltrimmed:
        clr d0
        movbu d0,(a1)
        mov (16,a2),d0
        cmp 4,d0
        beq .Ldata
        cmp 0,d0
        beq .Lheader0
        cmp 1,d0
        beq .Lheader1
        cmp 2,d0
        beq .Lheader2
        cmp a1,a0
        bne .Lheader_bad
        bra .Lheader_ok
.Lheader0:
        mov .Lversion,a1
        call .Lexact,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lheader_bad
        bra .Lheader_ok
.Lheader2:
        mov .Lsize,a1
        call .Lexact,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lheader_bad
        bra .Lheader_ok
.Lheader1:
        mov a0,a3
        mov a1,d2
        sub a0,d2
        cmp .Lsource_end-.Lsource+1,d2
        bcs .Lheader_bad
        mov .Lsource,a1
        mov .Lsource_end-.Lsource,d1
.Lprefix:
        movbu (a0),d0
        movbu (a1),d2
        cmp d2,d0
        bne .Lheader_bad
        inc a0
        inc a1
        sub 1,d1
        bne .Lprefix
.Lquote:
        movbu (a0),d0
        cmp 0,d0
        beq .Lheader_bad
        inc a0
        cmp 34,d0
        bne .Lquote
        movbu (a0),d0
        cmp 0,d0
        bne .Lheader_bad
.Lheader_ok:
        mov (16,a2),d0
        inc d0
        mov d0,(16,a2)
        bra .Lline_ok
.Ldata:
        cmp a1,a0
        beq .Lline_ok
        mov (20,a2),d0
        cmp 4913,d0
        bcc .Lrow_count_bad
        mov a0,a3
        clr d3
.Lvalue:
        clr d2
        clr d1
.Ldigit:
        movbu (a3),d0
        cmp 48,d0
        bcs .Ltoken_end
        cmp 57,d0
        bhi .Ltoken_end
        sub 48,d0
        mov d0,(sp)
        mov 10,d0
        mul d0,d2
        mov (sp),d0
        add d0,d2
        cmp 4095,d2
        bhi .Lrow_bad
        inc d1
        inc a3
        bra .Ldigit
.Ltoken_end:
        cmp 0,d1
        beq .Lrow_bad
        mov sp,a0
        add 4,a0
        mov d3,d0
        asl 2,d0
        add d0,a0
        mov d2,(a0)
        inc d3
        movbu (a3),d0
        cmp 0,d0
        beq .Lrow_end
        cmp 32,d0
        beq .Lskip
        cmp 9,d0
        bne .Lrow_bad
.Lskip:
        inc a3
        movbu (a3),d0
        cmp 32,d0
        beq .Lskip
        cmp 9,d0
        beq .Lskip
        cmp 3,d3
        bcc .Lrow_end
        bra .Lvalue
.Lrow_end:
        cmp 3,d3
        bne .Lrow_bad
        movbu (a3),d0
        cmp 0,d0
        bne .Lrow_bad
        mov (20,a2),d0
        mov d0,d1
        asl 1,d0
        asl 2,d1
        add d1,d0
        mov a2,a0
        add 1152,a0
        add d0,a0
        mov (4,sp),d0
        movhu d0,(a0)
        mov (8,sp),d0
        movhu d0,(2,a0)
        mov (12,sp),d0
        movhu d0,(4,a0)
        mov (20,a2),d0
        inc d0
        mov d0,(20,a2)
.Lline_ok:
        clr d0
        ret [d2,d3,a2,a3],36
.Lheader_bad:
        mov -4,d0
        ret [d2,d3,a2,a3],36
.Lrow_count_bad:
        mov -5,d0
        ret [d2,d3,a2,a3],36
.Lrow_bad:
        mov -6,d0
        ret [d2,d3,a2,a3],36

.Lexact:
        movbu (a0),d0
        movbu (a1),d1
        cmp d1,d0
        bne .Lexact_bad
        cmp 0,d0
        beq .Lexact_ok
        inc a0
        inc a1
        bra .Lexact
.Lexact_ok:
        clr d0
        ret [d2,d3,a2,a3],20
.Lexact_bad:
        mov -4,d0
        ret [d2,d3,a2,a3],20
        .endif
lut_vlt_code_end:
        .ifndef CUBE_FORMAT
        .balign 4
.Lversion:
        .asciz "# panasonic vlt file version 1.0"
.Lsize:
        .asciz "LUT_3D_SIZE 17"
.Lsource:
        .ascii "# source vlt file \""
.Lsource_end:
        .endif
lut_vlt_end:

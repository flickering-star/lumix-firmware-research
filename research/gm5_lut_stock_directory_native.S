/* Explicit CPU0 stock-directory client. No boot hook or shared FS patch.
 * CALL F0/20: init(A0=owned aligned16384B,D0=capacity), scan(A0),
 * close(A0), filter(A0). All outputs remain owned until native calls return.
 * Header: 0magic LSQ1,4state0idle/1busy/2queried/3error/4cleanup-needed,
 * 8primary native status,12cursor,16filteredCount,20reserved,24reserved,
 * 28cancel,32opaqueDrive,36nativeCount,40nativeOutput,44closeStatus,
 * 48..67nativequery. Original124B records64@128; indices64*u16@16000.
 * CUB/VLT aliases are candidate names, not proof of valid LUT contents.
 * Original APIs marshal the raw array, queue CPU1 work and copy results back.
 * No direct CPU1 semaphore, sector reader, callback or private command runs.
 */
        .text
        .am33_2
        .global lut_stock_directory_init,lut_stock_directory_scan
        .global lut_stock_directory_close,lut_stock_directory_filter
        .global lut_stock_directory_code_end
        .extern native_drive_get,native_directory_query,native_directory_close
        .equ MAGIC,0x3151534c
        .equ BYTES,16384

lut_stock_directory_init:
        cmp BYTES,d0
        bcs .Largs
        mov a0,a3
        call .Lspan,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        mov (a3),d0
        cmp MAGIC,d0
        bne .Lzero
        mov (12,a3),d0
        cmp 0,d0
        bne .Lbusy
        mov (4,a3),d0
        cmp 1,d0
        beq .Lbusy
.Lzero:
        mov a3,a0
        mov 4096,d1
        clr d0
1:      mov d0,(a0)
        inc4 a0
        sub 1,d1
        bne 1b
        mov MAGIC,d0
        mov d0,(a3)
        clr d0
        ret [d2,d3,a2,a3],20

lut_stock_directory_scan:
        mov a0,a3
        call .Lvalidate,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (4,a3),d0
        cmp 0,d0
        bne .Lbusy
        mov (12,a3),d0
        cmp 0,d0
        bne .Lbusy
        mov (28,a3),d0
        cmp 0,d0
        bne .Lcancel
        mov 1,d0
        mov d0,(4,a3)
        mov a3,a0
        add 32,a0
        clr d0
        call native_drive_get,[],4
        cmp 0,d0
        bne .Lquery_failed
        mov .Lroot_pattern,d0
        mov d0,(48,a3)
        mov 0x00400003,d0
        mov d0,(52,a3)
        clr d0
        mov d0,(56,a3)
        mov d0,(60,a3)
        mov d0,(64,a3)
        add -20,sp
        mov a3,d0
        add 128,d0
        mov d0,(4,sp)
        mov a3,d0
        add 36,d0
        mov d0,(8,sp)
        mov a3,d0
        add 12,d0
        mov d0,(12,sp)
        mov (32,a3),a0
        mov a3,a1
        add 48,a1
        mov a3,d1
        add 40,d1
        clr d0
        call native_directory_query,[d2,a2],80
        add 20,sp
        mov d0,(8,a3)
        mov d0,d2
        call .Lclose_cursor,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lcleanup_failed
        cmp 0,d2
        bne .Lquery_result_failed
        mov (36,a3),d0
        cmp 64,d0
        bhi .Lbad_count
        mov (28,a3),d0
        cmp 0,d0
        bne .Lcancel_after
        mov 2,d0
        mov d0,(4,a3)
        mov a3,a0
        call lut_stock_directory_filter,[d2,d3,a2,a3],20
        ret [d2,d3,a2,a3],20
.Lquery_failed:
        mov d0,(8,a3)
.Lquery_result_failed:
        mov 3,d0
        mov d0,(4,a3)
        mov -5,d0
        ret [d2,d3,a2,a3],20
.Lbad_count:
        mov -1,d0
        mov d0,(8,a3)
        bra .Lquery_result_failed
.Lcleanup_failed:
        mov 4,d0
        mov d0,(4,a3)
        mov -30,d0
        ret [d2,d3,a2,a3],20
.Lcancel_after:
        mov -12,d0
        mov d0,(8,a3)
        bra .Lquery_result_failed
.Lcancel:
        mov -12,d0
        ret [d2,d3,a2,a3],20

lut_stock_directory_close:
        mov a0,a3
        call .Lvalidate,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (4,a3),d0
        cmp 1,d0
        beq .Lbusy
        call .Lclose_cursor,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        clr d0
        mov d0,(4,a3)
        mov d0,(16,a3)
        mov d0,(36,a3)
        ret [d2,d3,a2,a3],20
.Lclose_cursor:
        mov (12,a3),a1
        cmp 0,a1
        beq .Lclose_ok
        mov (32,a3),a0
        call native_directory_close,[d2,a2],84
        mov d0,(44,a3)
        cmp 0,d0
        bne .Lreturn
        mov d0,(12,a3)
.Lclose_ok:
        clr d0
        ret [d2,d3,a2,a3],20

/* Candidate filtering touches only count/indices, never native records.
 * Raw names are short aliases; directories/volume labels/empty/large files
 * and unsafe names are rejected. File parsing remains a later operation.
 */
lut_stock_directory_filter:
        mov a0,a3
        call .Lvalidate,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (4,a3),d0
        cmp 2,d0
        bne .Largs
        mov (36,a3),d0
        cmp 64,d0
        bhi .Largs
        mov (12,a3),d0
        cmp 0,d0
        bne .Lbusy
        clr d0
        mov d0,(16,a3)
        mov d0,d2
.Lrecord:
        mov (36,a3),d0
        cmp d0,d2
        bcc .Lfilter_done
        mov 124,d0
        mul d2,d0
        mov a3,a2
        add 128,a2
        add d0,a2
        call .Lcompatible,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lrecord_next
        mov (16,a3),d1
        mov d1,d0
        asl 1,d0
        mov a3,a0
        add 16000,a0
        add d0,a0
        movhu d2,(a0)
        inc d1
        mov d1,(16,a3)
.Lrecord_next:
        inc d2
        bra .Lrecord
.Lfilter_done:
        clr d0
        ret [d2,d3,a2,a3],20
.Lcompatible:
        mov (88,a2),d0
        and 0x18,d0
        bne .Lnot_compatible
        mov (84,a2),d0
        cmp 0,d0
        bne .Lnot_compatible
        mov (80,a2),d0
        cmp 1,d0
        bcs .Lnot_compatible
        cmp 0x800000,d0
        bhi .Lnot_compatible
        clr d2
        clr d3
.Lname:
        cmp 13,d2
        bcc .Lnot_compatible
        movbu (d2,a2),d0
        cmp 0,d0
        beq .Lname_end
        cmp 46,d0
        beq .Ldot
        cmp 48,d0
        bcs .Lnot_compatible
        cmp 57,d0
        bls .Lname_next
        cmp 95,d0
        beq .Lname_next
        cmp 126,d0
        beq .Lname_next
        or 32,d0
        cmp 97,d0
        bcs .Lnot_compatible
        cmp 122,d0
        bhi .Lnot_compatible
.Lname_next:
        inc d2
        bra .Lname
.Ldot:
        cmp 0,d3
        bne .Lnot_compatible
        cmp 1,d2
        bcs .Lnot_compatible
        cmp 8,d2
        bhi .Lnot_compatible
        mov d2,d3
        bra .Lname_next
.Lname_end:
        cmp 0,d3
        beq .Lnot_compatible
        sub d3,d2
        cmp 4,d2
        bne .Lnot_compatible
        mov a2,a0
        add d3,a0
        movbu (1,a0),d0
        or 32,d0
        cmp 99,d0
        beq .Lcub
        cmp 118,d0
        bne .Lnot_compatible
        movbu (2,a0),d0
        or 32,d0
        cmp 108,d0
        bne .Lnot_compatible
        movbu (3,a0),d0
        or 32,d0
        cmp 116,d0
        bne .Lnot_compatible
        bra .Lpath
.Lcub:
        movbu (2,a0),d0
        or 32,d0
        cmp 117,d0
        bne .Lnot_compatible
        movbu (3,a0),d0
        or 32,d0
        cmp 98,d0
        bne .Lnot_compatible
.Lpath:
        movbu (13,a2),d0
        cmp 92,d0
        bne .Lnot_compatible
        clr d1
.Lpath_char:
        movbu (d1,a2),d0
        mov a2,a0
        add 14,a0
        movbu (d1,a0),d3
        cmp d3,d0
        bne .Lnot_compatible
        cmp 0,d0
        beq .Lyes
        inc d1
        cmp 13,d1
        bcs .Lpath_char
.Lnot_compatible:
        clr d0
        ret [d2,d3,a2,a3],20
.Lyes:
        mov 1,d0
        ret [d2,d3,a2,a3],20
.Lvalidate:
        call .Lspan,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        mov (a3),d0
        cmp MAGIC,d0
        bne .Largs
        clr d0
        ret [d2,d3,a2,a3],20
.Lspan:
        mov a3,d0
        and 3,d0
        bne .Lno_span
        mov a3,d0
        cmp 0x70000000,d0
        bcs .Luncached
        cmp 0x70ffc000,d0
        bls .Lspan_ok
.Luncached:
        cmp 0xb1000000,d0
        bcs .Lno_span
        cmp 0xb4ffc000,d0
        bhi .Lno_span
.Lspan_ok:
        mov 1,d0
        ret [d2,d3,a2,a3],20
.Lno_span:
        clr d0
        ret [d2,d3,a2,a3],20
.Lbusy:
        mov -2,d0
        ret [d2,d3,a2,a3],20
.Largs:
        mov -1,d0
.Lreturn:
        ret [d2,d3,a2,a3],20
lut_stock_directory_code_end:
        .balign 4
.Lroot_pattern:
        /* Drive is already the opaque A0 handle; worker takes a relative path. */
        .asciz "\\*.*"

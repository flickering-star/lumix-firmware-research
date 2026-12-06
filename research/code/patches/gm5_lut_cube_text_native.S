/* Cube line/finish handlers for the shared bounded stream engine.
 * A2=owned524288-byte Cube context, CALL F0/20. line adds32 locals.
 * Header16=size,20=rows,24=expectedRows,52=domainSeen,64=minQ16[3],
 * 76=maxQ16[3],88=metadataSeen,92=styleClass(0untagged/1STD/2other),
 * 100=titleSeen. Five96-byte raw metadata records@1152; RGBQ16 rows@4096.
 * Preserves metadata tokens, never selects an implicit Photo Style. Metadata
 * interpretation/applicability and conversion must gate registration later.
 * No I/O, allocation, library mutation, startup hook or rendering claim.
 */
        .text
        .am33_2
        .global cube_text_line,cube_text_finish,cube_text_code_end,cube_text_end
        .extern lut_decimal_q16

cube_text_line:
        add -32,sp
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
        mov a0,(4,sp)
        mov a1,(8,sp)
        cmp a1,a0
        beq .Lok
        movbu (a0),d0
        cmp 35,d0
        beq .Lcomment
        mov .Ltitle,a1
        call .Lkeyword,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Ltitle_value
        mov (4,sp),a0
        mov .Lsize,a1
        call .Lkeyword,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lsize_value
        mov (4,sp),a0
        mov .Lmin,a1
        call .Lkeyword,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lmin_value
        mov (4,sp),a0
        mov .Lmax,a1
        call .Lkeyword,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lmax_value
        mov (16,a2),d0
        cmp 0,d0
        beq .Lheader_bad
        mov (20,a2),d0
        mov (24,a2),d1
        cmp d1,d0
        bcc .Lcount_bad
        clr d0
        mov d0,(12,sp)
        mov (4,sp),a0
        jmp .Ltriples
.Ltitle_value:
        mov (20,a2),d0
        cmp 0,d0
        bne .Lheader_bad
        mov (100,a2),d0
        cmp 0,d0
        bne .Lheader_bad
        movbu (a0),d0
        cmp 34,d0
        bne .Lheader_bad
        inc a0
.Ltitle_quote:
        movbu (a0),d0
        cmp 0,d0
        beq .Lheader_bad
        inc a0
        cmp 34,d0
        bne .Ltitle_quote
        movbu (a0),d0
        cmp 0,d0
        bne .Lheader_bad
        mov 1,d0
        mov d0,(100,a2)
        bra .Lok
.Lsize_value:
        mov (16,a2),d0
        cmp 0,d0
        bne .Lheader_bad
        clr d2
        clr d3
.Lsize_digit:
        movbu (a0),d0
        cmp 0,d0
        beq .Lsize_end
        cmp 48,d0
        bcs .Lheader_bad
        cmp 57,d0
        bhi .Lheader_bad
        sub 48,d0
        mov 10,d1
        mul d1,d2
        add d0,d2
        cmp 33,d2
        bhi .Lheader_bad
        inc a0
        inc d3
        bra .Lsize_digit
.Lsize_end:
        cmp 0,d3
        beq .Lheader_bad
        cmp 2,d2
        bcs .Lheader_bad
        mov d2,(16,a2)
        mov d2,d0
        mul d2,d0
        mul d2,d0
        mov d0,(24,a2)
        bra .Lok
.Lmin_value:
        mov 1,d0
        bra .Ldomain
.Lmax_value:
        mov 2,d0
.Ldomain:
        mov d0,(12,sp)
        mov (20,a2),d1
        cmp 0,d1
        bne .Lheader_bad
        mov (52,a2),d1
        and d0,d1
        bne .Lheader_bad
.Ltriples:
        mov a0,a3
        clr d3
.Ltoken:
        mov a3,a0
.Ltoken_end:
        movbu (a3),d0
        cmp 0,d0
        beq .Ltoken_ready
        cmp 32,d0
        beq .Ltoken_ready
        cmp 9,d0
        beq .Ltoken_ready
        inc a3
        bra .Ltoken_end
.Ltoken_ready:
        mov a3,d0
        sub a0,d0
        mov sp,a1
        add 16,a1
        mov d3,d1
        asl 2,d1
        add d1,a1
        call lut_decimal_q16,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lrow_bad
        inc d3
.Lspace:
        movbu (a3),d0
        cmp 32,d0
        beq .Lspace_next
        cmp 9,d0
        bne .Lnext_token
.Lspace_next:
        inc a3
        bra .Lspace
.Lnext_token:
        cmp 3,d3
        bcs .Ltoken
        movbu (a3),d0
        cmp 0,d0
        bne .Lrow_bad
        mov (12,sp),d0
        cmp 0,d0
        bne .Ldomain_store
        mov (20,a2),d0
        mov 12,d1
        mul d1,d0
        mov a2,a0
        add 4096,a0
        add d0,a0
        mov (20,a2),d0
        inc d0
        mov d0,(20,a2)
        bra .Lthree_store
.Ldomain_store:
        mov (52,a2),d1
        or d0,d1
        mov d1,(52,a2)
        mov a2,a0
        cmp 1,d0
        bne .Lmax_store
        add 64,a0
        bra .Lthree_store
.Lmax_store:
        add 76,a0
.Lthree_store:
        mov (16,sp),d0
        mov d0,(a0)
        mov (20,sp),d0
        mov d0,(4,a0)
        mov (24,sp),d0
        mov d0,(8,a0)
        bra .Lok

.Lcomment:
        clr d2
.Lmetadata_search:
        mov d2,d0
        asl 2,d0
        mov .Lmetadata_names,a1
        add d0,a1
        mov (a1),a1
        mov a1,(28,sp)
        mov (4,sp),a0
        call .Lkeyword,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lmetadata
        inc d2
        cmp 5,d2
        bcs .Lmetadata_search
        jmp .Lok
.Lmetadata:
        mov a0,a3
        mov a1,d0
        mov (28,sp),d1
        sub d1,d0
        mov (4,sp),a0
        add d0,a0
        movbu (a0),d0
        cmp 32,d0
        bne .Lmetadata_bad
        inc a0
        cmp a3,a0
        bne .Lmetadata_bad
        mov a2,a0
        add 128,a0
        mov (4,sp),a1
        cmp a1,a0
        bne .Lmetadata_bad
        mov (12,a2),d0
        add d0,a0
        mov (8,sp),a1
        cmp a1,a0
        bne .Lmetadata_bad
        mov (100,a2),d0
        cmp 1,d0
        bne .Lmetadata_bad
        mov (20,a2),d0
        cmp 0,d0
        bne .Lmetadata_bad
        mov d2,d0
        asl 2,d0
        mov .Lmetadata_bits,a0
        add d0,a0
        mov (a0),d1
        mov (88,a2),d0
        and d1,d0
        bne .Lmetadata_bad
        mov (88,a2),d0
        or d1,d0
        mov d0,(88,a2)
        mov d2,d0
        mov 96,d1
        mul d1,d0
        mov a2,a1
        add 1152,a1
        add d0,a1
        mov a1,(28,sp)
        add 4,a1
        clr d3
.Lmetadata_value:
        movbu (a3),d0
        cmp 0,d0
        beq .Lmetadata_value_done
        cmp 33,d0
        bcs .Lmetadata_bad
        cmp 126,d0
        bhi .Lmetadata_bad
        cmp 63,d3
        bcc .Lmetadata_bad
        movbu d0,(a1)
        inc a1
        inc a3
        inc d3
        bra .Lmetadata_value
.Lmetadata_value_done:
        cmp 0,d3
        beq .Lmetadata_bad
        movbu d0,(a1)
        mov (28,sp),a0
        mov d3,(a0)
        cmp 0,d2
        bne .Lok
        add 4,a0
        mov .Lstandard,a1
        call .Lexact,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lstandard_style
        mov 2,d0
        bra .Lstyle_store
.Lstandard_style:
        mov 1,d0
.Lstyle_store:
        mov d0,(92,a2)
.Lok:
        clr d0
        ret [d2,d3,a2,a3],52
.Lheader_bad:
        mov -4,d0
        ret [d2,d3,a2,a3],52
.Lcount_bad:
        mov -5,d0
        ret [d2,d3,a2,a3],52
.Lrow_bad:
        mov -6,d0
        ret [d2,d3,a2,a3],52
.Lmetadata_bad:
        mov -10,d0
        ret [d2,d3,a2,a3],52

/* Match an entire first keyword and return remaining non-space source in A0;
 * A1 remains at literal terminator (used for canonical metadata spacing).
 */
.Lkeyword:
        movbu (a1),d1
        cmp 0,d1
        beq .Lkeyword_end
        movbu (a0),d0
        cmp d1,d0
        bne .Lkeyword_bad
        inc a0
        inc a1
        bra .Lkeyword
.Lkeyword_end:
        movbu (a0),d0
        cmp 0,d0
        beq .Lkeyword_ok
        cmp 32,d0
        beq .Lkeyword_space
        cmp 9,d0
        bne .Lkeyword_bad
.Lkeyword_space:
        inc a0
        movbu (a0),d0
        cmp 32,d0
        beq .Lkeyword_space
        cmp 9,d0
        beq .Lkeyword_space
.Lkeyword_ok:
        clr d0
        ret [d2,d3,a2,a3],20
.Lkeyword_bad:
        mov -4,d0
        ret [d2,d3,a2,a3],20
.Lexact:
        movbu (a0),d0
        movbu (a1),d1
        cmp d1,d0
        bne .Lkeyword_bad
        cmp 0,d0
        beq .Lkeyword_ok
        inc a0
        inc a1
        bra .Lexact

cube_text_finish:
        mov (108,a2),d0
        cmp 0,d0
        bne .Lutf8_bad
        mov (112,a2),d0
        cmp 0,d0
        bne .Lutf8_bad
        mov (16,a2),d0
        cmp 2,d0
        bcs .Lfinish_count_bad
        mov (20,a2),d0
        mov (24,a2),d1
        cmp d1,d0
        bne .Lfinish_count_bad
        mov a2,a0
        add 64,a0
        mov 3,d2
.Ldomain_check:
        mov (a0),d0
        mov (12,a0),d1
        cmp d1,d0
        bge .Ldomain_bad
        inc4 a0
        sub 1,d2
        bne .Ldomain_check
        clr d0
        ret [d2,d3,a2,a3],20
.Lutf8_bad:
        mov -3,d0
        ret [d2,d3,a2,a3],20
.Lfinish_count_bad:
        mov -5,d0
        ret [d2,d3,a2,a3],20
.Ldomain_bad:
        mov -11,d0
        ret [d2,d3,a2,a3],20
cube_text_code_end:
        .balign 4
.Ltitle: .asciz "TITLE"
.Lsize: .asciz "LUT_3D_SIZE"
.Lmin: .asciz "DOMAIN_MIN"
.Lmax: .asciz "DOMAIN_MAX"
.Lstandard: .asciz "STD"
.Lstyle: .asciz "#LUMIXPHOTOSTYLE"
.Lgrain: .asciz "#GRAINEFFECT"
.Lnoise: .asciz "#COLORNOISE"
.Lsharp: .asciz "#SHARPNESS"
.Lreduce: .asciz "#NOISEREDUCTION"
        .balign 4
.Lmetadata_names: .long .Lstyle,.Lgrain,.Lnoise,.Lsharp,.Lreduce
.Lmetadata_bits: .long 1,2,4,8,16
cube_text_end:

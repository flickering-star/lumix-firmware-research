/* Bounded ASCII decimal -> signed Q16.16, exact nearest/half-away rounding.
 * A0=immutable token,A1=aligned4-byte output,D0=length1..1023; CALL F0/20.
 * Optional sign/dot/exponent; no whitespace, hex, NaN/Inf or trailing junk.
 * Output untouched on errors:-1args,-2syntax,-3rounded value out of int32.
 * Seventeen fractional decimal places suffice: all Q16 half thresholds have
 * denominator2^17 and therefore terminate by decimal place17. Trailing places
 * cannot cross a half threshold. Fast path uses exact64-bit product/divide;
 * longer fractions use decimal digit doubling for17 binary bits, no float.
 * All work is bounded caller stack. No I/O, global state, LUT slot or boot hook.
 */
        .text
        .am33_2
        .global lut_decimal_q16,lut_decimal_code_end,lut_decimal_end

lut_decimal_q16:
        cmp 1,d0
        bcs .Largs
        cmp 1023,d0
        bhi .Largs
        cmp 0,a0
        beq .Largs
        cmp 0,a1
        beq .Largs
        mov a1,d1
        and 3,d1
        bne .Largs
        add -96,sp
        mov a1,(4,sp)
        mov a0,a2
        mov a0,a3
        add d0,a3
        clr d0
        .irp offset,20,24,32,36,40,48,52
        mov d0,(\offset,sp)
        .endr
        movbu (a2),d0
        cmp 45,d0
        beq .Lnegative
        cmp 43,d0
        bne .Lstart
        inc a2
        bra .Lstart
.Lnegative:
        mov 1,d0
        mov d0,(32,sp)
        inc a2
.Lstart:
        mov a2,(8,sp)
        clr d2
        mov -1,d3
.Lmantissa:
        cmp a3,a2
        beq .Lmantissa_end
        movbu (a2),d0
        cmp 101,d0
        beq .Lmantissa_end
        cmp 69,d0
        beq .Lmantissa_end
        cmp 46,d0
        beq .Ldot
        cmp 48,d0
        bcs .Lsyntax
        cmp 57,d0
        bhi .Lsyntax
        cmp 48,d0
        beq .Ldigit_next
        cmp -1,d3
        bne .Ldigit_next
        mov d2,d3
.Ldigit_next:
        inc d2
        inc a2
        bra .Lmantissa
.Ldot:
        mov (24,sp),d0
        cmp 0,d0
        bne .Lsyntax
        mov 1,d0
        mov d0,(24,sp)
        mov d2,(20,sp)
        inc a2
        bra .Lmantissa
.Lmantissa_end:
        cmp 0,d2
        beq .Lsyntax
        mov d2,(16,sp)
        mov d3,(28,sp)
        mov (24,sp),d0
        cmp 0,d0
        bne .Lhave_dot
        mov d2,(20,sp)
.Lhave_dot:
        cmp a3,a2
        beq .Lnumber
        inc a2
        cmp a3,a2
        beq .Lsyntax
        movbu (a2),d0
        cmp 45,d0
        beq .Lexponent_negative
        cmp 43,d0
        bne .Lexponent_start
        inc a2
        bra .Lexponent_start
.Lexponent_negative:
        mov 1,d0
        mov d0,(36,sp)
        inc a2
.Lexponent_start:
        cmp a3,a2
        beq .Lsyntax
        clr d2
.Lexponent:
        movbu (a2),d0
        cmp 48,d0
        bcs .Lsyntax
        cmp 57,d0
        bhi .Lsyntax
        sub 48,d0
        mov d0,(12,sp)
        mov 10,d1
        mul d1,d2
        mov (12,sp),d0
        add d0,d2
        cmp 10000,d2
        bls .Lexponent_next
        mov 10000,d2
.Lexponent_next:
        inc a2
        cmp a3,a2
        bne .Lexponent
        mov (36,sp),d0
        cmp 0,d0
        beq .Lexponent_store
        clr d0
        sub d2,d0
        mov d0,d2
.Lexponent_store:
        mov d2,(40,sp)
.Lnumber:
        mov (28,sp),d2
        cmp -1,d2
        beq .Lzero
        mov (20,sp),d0
        mov (40,sp),d1
        add d1,d0
        mov d0,(44,sp)
        sub d2,d0
        cmp 5,d0
        bgt .Lrange
        cmp 0,d0
        ble .Lfraction
        clr d3
.Lwhole:
        mov (16,sp),d0
        cmp d0,d2
        bcc .Lwhole_zero
        mov d2,d0
        mov (24,sp),d1
        cmp 0,d1
        beq .Lwhole_address
        mov (20,sp),d1
        cmp d1,d0
        bcs .Lwhole_address
        inc d0
.Lwhole_address:
        mov (8,sp),a0
        add d0,a0
        movbu (a0),d0
        sub 48,d0
        bra .Lwhole_digit
.Lwhole_zero:
        clr d0
.Lwhole_digit:
        mov 10,d1
        mul d1,d3
        add d0,d3
        cmp 32768,d3
        bhi .Lrange
        inc d2
        mov (44,sp),d0
        cmp d0,d2
        blt .Lwhole
        mov d3,(48,sp)
.Lfraction:
        clr d3
.Lfill:
        mov (44,sp),d2
        add d3,d2
        cmp 0,d2
        blt .Lfill_zero
        mov (16,sp),d0
        cmp d0,d2
        bcc .Lfill_zero
        mov d2,d0
        mov (24,sp),d1
        cmp 0,d1
        beq .Lfill_address
        mov (20,sp),d1
        cmp d1,d0
        bcs .Lfill_address
        inc d0
.Lfill_address:
        mov (8,sp),a0
        add d0,a0
        movbu (a0),d0
        sub 48,d0
        bra .Lfill_store
.Lfill_zero:
        clr d0
.Lfill_store:
        mov sp,a0
        add 64,a0
        add d3,a0
        movbu d0,(a0)
        inc d3
        cmp 17,d3
        bcs .Lfill
.Ltrim:
        cmp 0,d3
        beq .Lfraction_zero
        mov sp,a0
        add 63,a0
        add d3,a0
        movbu (a0),d0
        cmp 0,d0
        bne .Lfraction_nonzero
        sub 1,d3
        bra .Ltrim
.Lfraction_nonzero:
        mov d3,(60,sp)
        cmp 9,d3
        bhi .Lslow
        mov sp,a0
        add 64,a0
        clr d2
        mov 1,d1
.Linteger_fraction:
        movbu (a0),d0
        mov d0,(12,sp)
        mov 10,d0
        mul d0,d2
        mul d0,d1
        mov (12,sp),d0
        add d0,d2
        inc a0
        sub 1,d3
        bne .Linteger_fraction
        mov d1,(12,sp)
        mov d2,d0
        mov 65536,d1
        /* Unsigned MULQ D1,D0 and GETX D1: same instruction family as the
         * independent416-case multiplication/high-word control suite. */
        .byte 0xf6,0x14
        .byte 0xf6,0xf1
        mov (12,sp),d2
        mov d2,d3
        lsr 1,d3
        add d3,d0
        bcc .Lproduct_no_carry
        inc d1
.Lproduct_no_carry:
        mov d1,mdr
        divu d2,d0
        bra .Lcombine
.Lslow:
        mov 17,d0
        mov d0,(56,sp)
        clr d3
.Lbit:
        mov (60,sp),d2
        clr d1
.Ldouble_digit:
        sub 1,d2
        mov sp,a0
        add 64,a0
        add d2,a0
        movbu (a0),d0
        asl 1,d0
        add d1,d0
        clr d1
        cmp 10,d0
        bcs .Ldouble_store
        sub 10,d0
        mov 1,d1
.Ldouble_store:
        movbu d0,(a0)
        cmp 0,d2
        bne .Ldouble_digit
        asl 1,d3
        add d1,d3
        mov (56,sp),d0
        sub 1,d0
        mov d0,(56,sp)
        bne .Lbit
        mov d3,d0
        inc d0
        lsr 1,d0
        bra .Lcombine
.Lfraction_zero:
        clr d0
.Lcombine:
        mov (48,sp),d1
        asl 16,d1
        add d1,d0
        cmp 0x80000000,d0
        bhi .Lrange
        mov (32,sp),d1
        cmp 0,d1
        bne .Lnegative_result
        cmp 0x7fffffff,d0
        bhi .Lrange
        bra .Lwrite
.Lnegative_result:
        mov d0,d1
        clr d0
        sub d1,d0
        bra .Lwrite
.Lzero:
        clr d0
.Lwrite:
        mov (4,sp),a0
        mov d0,(a0)
        clr d0
        ret [d2,d3,a2,a3],116
.Lsyntax:
        mov -2,d0
        ret [d2,d3,a2,a3],116
.Lrange:
        mov -3,d0
        ret [d2,d3,a2,a3],116
.Largs:
        mov -1,d0
        ret [d2,d3,a2,a3],20
lut_decimal_code_end:
lut_decimal_end:

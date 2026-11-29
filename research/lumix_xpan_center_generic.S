/* Seventh coordinate API: signed center offsets with a caller-supplied source
 * width/height. Its native500 special preset stays distinct through the same
 * require_xpan macro as the six preceding adapters. This body is appended to
 * that module; the six previously checked bodies remain byte-for-byte equal.
 */
        .text
        .am33_2
        .global xpan_af_center_generic,xpan_af_extended_end
        .extern native_center_generic_resume

xpan_af_center_generic:
        exthu d0
        require_xpan .Lgeneric_original
        mov (a1),d0
        mov (a1),d2
        udf00 320,d1
        udfu01 160,d0
        add d0,d1
        clr d0
        mov d0,mdr
        divu d2,d1
        mov d1,(a0)
        mov (12,sp),d1
        inc4 a1
        mov (a1),d0
        mov (a1),d2
        udf00 118,d1
        udfu01 120,d0
        add d0,d1
        clr d0
        mov d0,mdr
        divu d2,d1
        mov d1,(4,a0)
        ret [d2,d3],8
.Lgeneric_original:
        cmp 0x0100,d0
        jmp native_center_generic_resume
xpan_af_extended_end:

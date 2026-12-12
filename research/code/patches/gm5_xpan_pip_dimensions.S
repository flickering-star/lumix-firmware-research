/* Lookup used ONLY by the owned kind2/65:24 sampling chain. Native73664
 * quantizes65/24 to27 and falls through to4:3; the owned copy adds the actual
 * registered new-L dimensions. Everything else delegates to original73664.
 * Original CALL/RET[d2]/4; no extra stack, I/O, allocation or pixel work.
 */
        .text
        .am33_2
        .global xpan_pip_dimensions,xpan_pip_dimensions_end
        .extern native_ratio_dimensions,new_L_width,new_L_height
xpan_pip_dimensions:
        mov (a0),d0
        cmp 1,d0
        bcs .Lnative
        cmp 65535,d0
        bhi .Lnative
        mov (4,a0),d1
        cmp 1,d1
        bcs .Lnative
        cmp 65535,d1
        bhi .Lnative
        udfu01 24,d0
        udfu01 65,d1
        cmp d0,d1
        bne .Lnative
        mov new_L_width,d0
        mov d0,(a1)
        mov new_L_height,d0
        mov d0,(4,a1)
        ret [d2],4
.Lnative:
        jmp native_ratio_dimensions
xpan_pip_dimensions_end:

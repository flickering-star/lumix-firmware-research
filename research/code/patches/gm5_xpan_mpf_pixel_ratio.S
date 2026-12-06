/* Two playback-only submitters construct the same native72-byte source
 * records, unlike the generic display constructor used by other paths.
 * The third source carries the MPF preview. For a65:24 image stored in the
 * valid native1440x1080 preview, retain its logical image ratio and describe
 * the preview's physical4:3 pixel shape in the SECOND ratio pair.
 * No pixel dimensions, stride, buffer, source pointer or JPEG bytes change.
 *
 * Entered through the SAME native CALL [d2,d3,a2,a3]/40. Those registers are
 * already saved by that caller frame. Original arguments D0/D1/A0/A1 and SP
 * stay intact; MDR is restored before the tail to the unchanged submitter.
 */
        .text
        .am33_2
        .global xpan_mpf_pixel_ratio,xpan_mpf_pixel_ratio_end
        .extern native_submit
xpan_mpf_pixel_ratio:
        mov a0,a2
        add 204,a2
        mov (a2),d2
        cmp 3,d2
        bne .Lnative
        mov (20,a2),d2
        cmp 1440,d2
        bne .Lnative
        mov (24,a2),d2
        cmp 1080,d2
        bne .Lnative
        mov (52,a2),d2
        cmp 0,d2
        beq .Lnative
        mov (56,a2),d3
        cmp 0,d3
        beq .Lnative
        or d2,d3
        lsr 16,d3
        bne .Lnative
        mov mdr,d3
        mov d3,a3
        mov (52,a2),d2
        mov (56,a2),d3
        udf01 24,d2
        udf01 65,d3
        cmp d2,d3
        bne .Lrestore
        mov 4,d2
        mov d2,(60,a2)
        mov 3,d2
        mov d2,(64,a2)
.Lrestore:
        mov a3,d3
        mov d3,mdr
.Lnative:
        jmp native_submit
xpan_mpf_pixel_ratio_end:

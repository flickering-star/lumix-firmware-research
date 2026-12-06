/* Replace the authored aspect resource handlers. Native resource calls still
 * delegate to the existing LUT handlers. New numeric labels are UTF16 data.
 * Variant retains its original D2/4 frame; text/classification use []/0.
 */
        .text
        .am33_2
        .global xpan_label_variant,xpan_label_text,xpan_label_is_text
        .global xpan_label_code_end
        .extern previous_variant,previous_text,previous_is_text

xpan_label_variant:
        exthu d0
        cmp BIG_RESOURCE,d0
        bne .Lsmall
        extbu d1
        cmp 0,d1
        bne .Lblank
        mov BIG_IMAGE,d0
        retf [d2],4
.Lsmall:
        cmp SMALL_RESOURCE,d0
        bne .Lvariant_previous
        extbu d1
        cmp 0,d1
        bne .Lblank
        mov SMALL_IMAGE,d0
        retf [d2],4
.Lblank:
        clr d0
        retf [d2],4
.Lvariant_previous:
        jmp previous_variant

xpan_label_text:
        mov d0,d1
        exthu d1
        cmp CAPTION_RESOURCE,d1
        bne .Lformat
        mov xpan_label_caption,a0
        retf [],0
.Lformat:
        cmp FORMAT_BASE,d1
        bcs .Ltext_previous
        cmp FORMAT_END,d1
        bcc .Ltext_previous
        sub FORMAT_BASE,d1
        asl 2,d1
        mov xpan_label_formats,a0
        add d1,a0
        mov (a0),a0
        retf [],0
.Ltext_previous:
        jmp previous_text

xpan_label_is_text:
        exthu d0
        cmp CAPTION_RESOURCE,d0
        beq .Lyes
        cmp BIG_RESOURCE,d0
        beq .Lno
        cmp SMALL_RESOURCE,d0
        beq .Lno
        cmp FORMAT_BASE,d0
        bcs .Lclassify_previous
        cmp FORMAT_END,d0
        bcs .Lyes
.Lclassify_previous:
        jmp previous_is_text
.Lyes:
        mov 1,d0
        retf [],0
.Lno:
        clr d0
        retf [],0
xpan_label_code_end:

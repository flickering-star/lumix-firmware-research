/* Two new resources, preserving all earlier LUT resource wrappers. The ratio
 * badge uses native numeral contours;8095 is the UTF16 label. No startup or
 * SD callback. Variant ABI D2/4, text and classifier []/0 are unchanged. */
        .text
        .am33_2
        .global aspect_65_resource_variant,aspect_65_resource_text
        .global aspect_65_resource_is_text,aspect_65_resources_code_end
        .global aspect_65_caption,aspect_65_ui_choices,aspect_65_resources_end
        .extern previous_variant,previous_text,previous_is_text

aspect_65_resource_variant:
        exthu d0
        cmp 7788,d0
        bne .Lvariant_previous
        extbu d1
        cmp 0,d1
        bne .Lvariant_blank
        mov 7249,d0
        retf [d2],4
.Lvariant_blank:
        clr d0
        retf [d2],4
.Lvariant_previous:
        jmp previous_variant

aspect_65_resource_text:
        mov d0,d1
        exthu d1
        cmp 8095,d1
        bne .Ltext_previous
        mov aspect_65_caption,a0
        retf [],0
.Ltext_previous:
        jmp previous_text

aspect_65_resource_is_text:
        exthu d0
        cmp 8095,d0
        beq .Lyes_text
        cmp 7788,d0
        bne .Lclassify_previous
        clr d0
        retf [],0
.Lyes_text:
        mov 1,d0
        retf [],0
.Lclassify_previous:
        jmp previous_is_text
aspect_65_resources_code_end:
        .balign 4,0xff
aspect_65_caption:
        .hword 54,53,58,50,52,0
aspect_65_ui_choices:
        .hword 0x0100,4344,3116
        .hword 0x0200,4345,3117
        .hword 0x0300,4346,3118
        .hword 0x0400,4809,3119
        .hword 0x0500,7788,8095
        .hword 65535,0,0
aspect_65_resources_end:

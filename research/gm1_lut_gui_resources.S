/* GM1 resource extensions: bitmap IDs7000..7011 and text7020. Original
 * entries/continuations remain valid, including their internal entry points.
 * Native bitmap/table/dimension code consumes the appended image records.
 * Contrast32 aliases Opacity only in the published loaded-LUT editor.
 * No allocation, SD access, settings write or new boot/insertion hook.
 */
        .text
        .am33_2
        .global lut_gm1_resource_variant,lut_gm1_resource_class,lut_gm1_resource_text
        .global lut_gm1_resource_code_end,lut_gm1_resource_end
        .global lut_gm1_opacity_caption
        .extern native_variant_continue,native_class_continue,native_text_continue
        .equ FIRST_RESOURCE,7000
        .equ LAST_RESOURCE,7011
        .equ FIRST_IMAGE,7261
        .equ CAPTION_RESOURCE,7020

/* Original D2/4 leaf frame; no nested CALL or MDR change. */
lut_gm1_resource_variant:
        mov d0,d2
        exthu d2
        cmp FIRST_RESOURCE,d2
        bcs .Lvariant_stock
        cmp LAST_RESOURCE,d2
        bhi .Lvariant_stock
        extbu d1
        cmp 0,d1
        bne .Lvariant_empty
        sub FIRST_RESOURCE,d2
        add FIRST_IMAGE,d2
        mov d2,d0
        retf [d2],4
.Lvariant_empty:
        add d1,d1
        clr d0
        retf [d2],4
.Lvariant_stock:
        cmp 6849,d2
        jmp native_variant_continue

/* Original frameless resource classifier. */
lut_gm1_resource_class:
        exthu d0
        cmp FIRST_RESOURCE,d0
        bcs .Lclass_stock
        cmp LAST_RESOURCE,d0
        bls .Lclass_bitmap
        cmp CAPTION_RESOURCE,d0
        bne .Lclass_stock
        mov 1,d0
        retf [],0
.Lclass_bitmap:
        clr d0
        retf [],0
.Lclass_stock:
        cmp 1975,d0
        jmp native_class_continue

/* Original frameless text getter. Only A0,D0,D1 may change. */
lut_gm1_resource_text:
        mov d0,d1
        exthu d1
        cmp CAPTION_RESOURCE,d1
        beq .Lcaption
        cmp 32,d1
        bne .Ltext_stock
        movhu (0x7022506e),d1
        cmp 0x1003,d1
        beq .Lcaption_context
        cmp 0x1004,d1
        bne .Ltext_stock
.Lcaption_context:
        movhu (0x702267d8),d1
        cmp 0,d1
        bne .Ltext_stock
        movbu (0x702250fa),d1
        cmp 7,d1
        bcs .Ltext_stock
        cmp 16,d1
        bhi .Ltext_stock
        mov (0x708f47a4),a0
        mov a0,d1
        and 3,d1
        bne .Ltext_stock
        mov a0,d1
        cmp 0x70789490,d1
        bcs .Ltext_stock
        cmp 0x708e172c,d1
        bhi .Ltext_stock
        mov (a0),d1
        cmp 0x3149544c,d1
        bne .Ltext_stock
        mov (4,a0),d1
        cmp a0,d1
        bne .Ltext_stock
        mov (8,a0),d1
        cmp 336,d1
        bne .Ltext_stock
        mov (12,a0),d1
        cmp 288,d1
        bne .Ltext_stock
        movhu (304,a0),d1
        movbu (0x702250fa),d0
        sub 7,d0
        lsr d0,d1
        and 1,d1
        mov 32,d0
        cmp 0,d1
        beq .Ltext_stock
.Lcaption:
        movbu (0x70224828),d1
        asl2 d1
        exthu d0
        asl2 d0
        mov lut_gm1_opacity_caption,a0
        retf [],0
.Ltext_stock:
        mov d0,d1
        exthu d1
        cmp 6849,d1
        jmp native_text_continue
lut_gm1_resource_code_end:
        .balign 4
lut_gm1_opacity_caption:
        .hword 76,85,84,32,79,112,97,99,105,116,121,0
lut_gm1_resource_end:

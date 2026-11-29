/* Read-only text adapters for the single retained core. Native frameless
 * leaf contract is preserved, including the entry MDR fast-return link.
 * The existing full-core lifetime retains names until reset; temporary-list
 * lifetime is a separate follow-up. No allocation or writer runs here.
 */
        .text
        .am33_2
        .global lut_gm1_core_library_text,lut_gm1_core_resource_text
        .global lut_gm1_core_text_end
        .extern lut_gm1_core_library_get,lut_gm1_core_ui
        .extern lut_library_texts,lut_gm1_opacity_caption,native_text_continue

lut_gm1_core_library_text:
        add -20,sp
        mov mdr,d1
        mov d1,(4,sp)
        mov d0,(8,sp)
        mov a1,(12,sp)
        exthu d0
        cmp 121,d0
        bne .Lresource
        movhu (0x7022506e),d1
        cmp 0x10f0,d1
        bne .Lprevious
        mov 7030,d0
        bra .Lstatic
.Lresource:
        cmp 7030,d0
        bcs .Lprevious
        cmp 7113,d0
        bhi .Lprevious
        cmp 7040,d0
        bcs .Lstatic
        mov d0,(16,sp)
        call lut_gm1_core_library_get,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lstatic_original
        mov d0,a0
        mov (0x708f5310),d1
        cmp d1,d0
        bne .Lstatic_original
        mov (16,sp),d0
        sub 7040,d0
        cmp 10,d0
        bcs .Lcell
        sub 10,d0
        cmp 64,d0
        bcc .Lstatic_original
        add 968,a0
        bra .Lindex
.Lcell:
        add 3016,a0
.Lindex:
        asl 5,d0
        add d0,a0
        movhu (a0),d0
        cmp 0,d0
        beq .Lstatic_original
        bra .Lreturn
.Lstatic_original:
        mov (8,sp),d0
        exthu d0
.Lstatic:
        sub 7030,d0
        asl2 d0
        mov lut_library_texts,a0
        mov (d0,a0),a0
.Lreturn:
        mov (4,sp),d0
        mov d0,mdr
        mov (8,sp),d0
        mov (12,sp),a1
        add 20,sp
        retf [],0
.Lprevious:
        mov (4,sp),d1
        mov d1,mdr
        mov (8,sp),d0
        mov (12,sp),a1
        add 20,sp
        jmp lut_gm1_core_resource_text

lut_gm1_core_resource_text:
        mov d0,d1
        exthu d1
        cmp 7020,d1
        beq .Ldirect_caption
        cmp 32,d1
        bne .Loriginal_text
        movhu (0x7022506e),d1
        cmp 0x1003,d1
        beq .Lcaption_page
        cmp 0x1004,d1
        bne .Loriginal_text
.Lcaption_page:
        movhu (0x702267d8),d1
        cmp 0,d1
        bne .Loriginal_text
        add -16,sp
        mov d0,(4,sp)
        mov mdr,d1
        mov d1,(8,sp)
        mov a1,(12,sp)
        call lut_gm1_core_ui,[d2,d3,a2,a3],20
        cmp 0,a0
        beq .Lcaption_refused
        movbu (0x702250fa),d0
        cmp 7,d0
        bcs .Lcaption_refused
        cmp 16,d0
        bhi .Lcaption_refused
        sub 7,d0
        movhu (304,a0),d1
        lsr d0,d1
        and 1,d1
        beq .Lcaption_refused
        mov (8,sp),d1
        mov d1,mdr
        mov (4,sp),d0
        mov (12,sp),a1
        add 16,sp
        bra .Ldirect_caption
.Lcaption_refused:
        mov (8,sp),d1
        mov d1,mdr
        mov (4,sp),d0
        mov (12,sp),a1
        add 16,sp
        bra .Loriginal_text
.Ldirect_caption:
        movbu (0x70224828),d1
        asl2 d1
        exthu d0
        asl2 d0
        mov lut_gm1_opacity_caption,a0
        retf [],0
.Loriginal_text:
        mov d0,d1
        exthu d1
        cmp 6849,d1
        jmp native_text_continue
lut_gm1_core_text_end:

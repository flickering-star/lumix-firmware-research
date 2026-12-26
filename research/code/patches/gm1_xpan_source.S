/* GM1's original crop constructor uses a mode/aspect ROM table instead of
 * GM5's standalone source-dimensions routine. Extend its two table readers
 * with one bounded fifth row per original mode. Original IDs/modes keep their
 * exact native instructions. Native copies, optional margins, scale, centering
 * and even-coordinate rounding execute unchanged. No startup/SD/allocator hook.
 * Tables are generated from reviewed original coordinate domains by the host
 * builder; sensor/DMA and physical crop alignment remain unproven.
 */
        .text
        .am33_2
        .global gm1_xpan_picture_index,gm1_xpan_source_rectangle
        .global gm1_xpan_request_rectangle,gm1_xpan_processing_ratio
        .global gm1_xpan_source_code_end
        .extern native_picture_index_resume,native_source_rectangle_resume
        .extern native_source_rectangle_copy,native_request_rectangle_resume
        .extern native_request_rectangle_copy,native_processing_ratio_resume
        .extern gm1_xpan_source_rectangles,gm1_xpan_request_rectangles

gm1_xpan_picture_index:
        and 0x0f00,d0
        cmp 0x0500,d0
        bne .Lindex_original
        movbu (0x70102b28),d0
        cmp 1,d0
        beq .Lindex_restore
        movbu (0x70102bb0),d0
        cmp 2,d0
        beq .Lindex_restore
        movbu (0x7010128d),d0
        cmp 0,d0
        bne .Lindex_restore
        mov 4,d0
        retf [],0
.Lindex_restore:
        mov 0x0500,d0
.Lindex_original:
        cmp 0x0300,d0
        jmp native_picture_index_resume

gm1_xpan_source_rectangle:
        cmp 4,d0
        bne .Lsource_original
        asl 4,d1
        add gm1_xpan_source_rectangles,d1
        mov d1,a1
        jmp native_source_rectangle_copy
.Lsource_original:
        asl 6,d1
        add 0x7be1fd1c,d1
        jmp native_source_rectangle_resume

gm1_xpan_request_rectangle:
        cmp 4,d0
        bne .Lrequest_original
        asl 4,d1
        mov d1,a1
        add gm1_xpan_request_rectangles,a1
        jmp native_request_rectangle_copy
.Lrequest_original:
        asl 6,d1
        mov d1,a1
        add 0x7be1f95c,a1
        jmp native_request_rectangle_resume

gm1_xpan_processing_ratio:
        mov d0,d1
        and 0x0f00,d1
        cmp 0x0500,d1
        bne .Lratio_original
        movbu (0x70102b28),d1
        cmp 1,d1
        beq .Lratio_restore
        movbu (0x70102bb0),d1
        cmp 2,d1
        beq .Lratio_restore
        movbu (0x7010128d),d1
        cmp 0,d1
        bne .Lratio_restore
        mov (40,sp),a0
        mov 65,d0
        movhu d0,(a0)
        mov 24,d0
        movhu d0,(2,a0)
        ret [],36
.Lratio_restore:
        mov d0,d1
        and 0x0f00,d1
.Lratio_original:
        jmp native_processing_ratio_resume
gm1_xpan_source_code_end:

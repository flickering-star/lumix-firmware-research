/* Replacement body for the scoped dimensions classifier. Original recognized
 * ratios keep priority. The same native tolerance routine used by those ratios
 * accepts even-pixel display sizes such as640x236 and1920x708.
 * Entry retains the original E0/16 frame.
 */
        .extern stock_dimension_classifier,stock_dimension_tolerance
xpan_dimensions_ratio:
        mov d0,a2
        mov d1,d3
        call stock_dimension_classifier,[d2,d3,a2],16
        mov psw,d2
        cmp 0,d0
        beq .Ldimensions_extra
        mov d2,psw
        ret [d2,d3,a2],16
.Ldimensions_extra:
        mov a2,d0
        cmp 65535,d0
        bhi .Ldimensions_fallback
        cmp 65535,d3
        bhi .Ldimensions_fallback
        mov d3,d1
        mov 65,a0
        mov 24,a1
        call stock_dimension_tolerance,[d2,d3],12
        extbu d0
        cmp 0,d0
        beq .Ldimensions_fallback
        mov 0x0500,d0
        ret [d2,d3,a2],16
.Ldimensions_fallback:
        mov a2,d0
        mov d3,d1
        jmp stock_dimension_classifier

/* ADDITIONAL_SELECTORS */
        .global xpan_preview_descriptor_ratio,xpan_hd_descriptor_ratio
        .global xpan_playback_size_ratio,xpan_display_handoff_end
        .extern preview_four_three,preview_compare_continue,preview_ratio_ready
        .extern hd_four_three,hd_compare_continue,hd_flag_store
        .extern playback_size_wide,playback_size_next,playback_size_height_store
        .extern playback_size_width

/* The original preview constructor supplies this canvas to4015e7be. */
xpan_preview_descriptor_ratio:
        cmp 0x0500,d0
        bne .Lpreview_stock
        mov 1920,d0
        mov d0,(1164,sp)
        mov 708,d0
        mov d0,(1168,sp)
        clr d2
        jmp preview_ratio_ready
.Lpreview_stock:
        cmp 0,d0
        beq .Lpreview_four_three
        cmp 0x0100,d0
        jmp preview_compare_continue
.Lpreview_four_three:
        jmp preview_four_three

/* Both complete original HD-canvas callers use the resulting dimensions.
 * Their existing wide-image mode and non-square flag remain valid.
 */
xpan_hd_descriptor_ratio:
        cmp 0x0500,d0
        bne .Lhd_stock
        mov 1,d0
        mov d0,(a3)
        mov 1920,d0
        mov d0,(a2)
        mov 708,d0
        mov d0,(4,a2)
        clr d0
        jmp hd_flag_store
.Lhd_stock:
        cmp 0,d0
        beq .Lhd_four_three
        cmp 0x0100,d0
        jmp hd_compare_continue
.Lhd_four_three:
        jmp hd_four_three

/* Playback's initial native decode-size selection precedes its later canvas
 * and limit helpers. Give its new aspect the fitted wide-image dimensions.
 */
xpan_playback_size_ratio:
        cmp 0x0500,d0
        bne .Lplayback_size_stock
        mov 1920,d0
        mov d0,(playback_size_width)
        mov 708,d0
        jmp playback_size_height_store
.Lplayback_size_stock:
        cmp 0x0300,d0
        beq .Lplayback_size_wide
        jmp playback_size_next
.Lplayback_size_wide:
        jmp playback_size_wide
xpan_display_handoff_end:

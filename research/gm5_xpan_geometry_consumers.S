/* Preserve the declared image dimensions through native display consumers.
 * Some callers carry a legacy aspect alongside a new cropped image/canvas.
 * Recognize the actual source/canvas before the existing enum selectors.
 * No setting, image buffer, allocation, driver return or pixel is supplied.
 */
        .text
        .am33_2
        .extern classify
        .extern old_viewport,old_primary,old_secondary,old_screen
        .extern format_zero,format_next
        .extern stock_classifier,dimensions_after_stock
        .global xpan_viewport_geometry,xpan_primary_geometry
        .global xpan_secondary_geometry,xpan_screen_geometry
        .global xpan_file_format,xpan_consumer_code_end
        .global xpan_dimensions_exact

/* The reduced1690x624 stream is EXACT65:24 but1690 is not divisible by16.
 * The old tolerance-only extension rejected it. Check the bounded exact
 * rational identity before delegating to the previous classifier body.
 * Entry/RET keep that body's original E0/16 frame and caller ABI.
 */
xpan_dimensions_exact:
        add -8,sp
        mov mdr,d2
        mov d2,(4,sp)
        cmp 0,d0
        beq .Lexact_native
        cmp 0,d1
        beq .Lexact_native
        cmp 65535,d0
        bhi .Lexact_native
        cmp 65535,d1
        bhi .Lexact_native
        mov d0,d2
        udf00 24,d2
        mov d1,d3
        udf00 65,d3
        cmp d2,d3
        bne .Lexact_native
        mov (4,sp),d2
        mov d2,mdr
        add 8,sp
        mov 0x0500,d0
        ret [d2,d3,a2],16
.Lexact_native:
        mov (4,sp),d2
        mov d2,mdr
        add 8,sp
        mov d0,a2
        mov d1,d3
        call stock_classifier,[d2,d3,a2],16
        jmp dimensions_after_stock

        .macro save_inputs
        add -32,sp
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov a0,(12,sp)
        mov a1,(16,sp)
        mov psw,d0
        mov d0,(20,sp)
        mov mdr,d0
        mov d0,(24,sp)
        .endm

        .macro restore_inputs
        mov (20,sp),d0
        mov d0,psw
        mov (24,sp),d0
        mov d0,mdr
        mov (4,sp),d0
        mov (8,sp),d1
        mov (12,sp),a0
        mov (16,sp),a1
        add 32,sp
        .endm

xpan_viewport_geometry:
        save_inputs
        mov (44,sp),a0
        mov (a0),d0
        mov (4,a0),d1
        call classify,[d2,d3,a2,a3],24
        cmp 0x0500,d0
        bne .Lviewport_native
        restore_inputs
        mov 0x0500,d0
        jmp old_viewport
.Lviewport_native:
        restore_inputs
        jmp old_viewport

/* At both native selectors A0 is source+48. The source record contains
 * source dimensions at0/4 and its canvas at52/56. A legacy enum may coexist
 * with a65:24 pair in either place. All other paths keep their exact enum.
 */
        .macro layer name,previous
\name:
        save_inputs
        mov (4,a0),d0
        mov (8,a0),d1
        call classify,[d2,d3,a2,a3],24
        cmp 0x0500,d0
        beq .Llayer_wide\@
        mov (12,sp),a0
        mov (-48,a0),d0
        mov (-44,a0),d1
        call classify,[d2,d3,a2,a3],24
        cmp 0x0500,d0
        beq .Llayer_wide\@
        restore_inputs
        jmp \previous
.Llayer_wide\@:
        restore_inputs
        mov 0x0500,d0
        jmp \previous
        .endm
        layer xpan_primary_geometry,old_primary
        layer xpan_secondary_geometry,old_secondary

xpan_screen_geometry:
        save_inputs
        mov (0x7004ddfc),d0
        mov (0x7004ddf8),d1
        call classify,[d2,d3,a2,a3],24
        cmp 0x0500,d0
        bne .Lscreen_native
        restore_inputs
        mov 0x0500,d1
        jmp old_screen
.Lscreen_native:
        restore_inputs
        jmp old_screen

/* The file-information path has native format codes1..4, independently
 * of the aspect word. Reuse its wide-image code1 for the new wide canvas;
 * the actual dimensions and rational fit remain65:24, not16:9.
 */
xpan_file_format:
        cmp 0x0500,d0
        bne .Lformat_native
        mov 1,d0
        ret [],4
.Lformat_native:
        mov d0,d1
        cmp 0,d1
        beq .Lformat_zero
        jmp format_next
.Lformat_zero:
        jmp format_zero
xpan_consumer_code_end:

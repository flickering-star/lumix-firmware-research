/* Fifth still-aspect support for the shared GM1/GM5 coordinate family.
 * Original0500 is a separate native preset (and not supported by every GM1
 * converter). Admit XPAN only while the selected still aspect is0500. Every
 * other request replays its complete original prefix and original function.
 * Coordinates stay in the native320x240 normalized space. The65:24 viewport
 * is320x118, top61; sensor-region geometry matches the4160x1536 crop component.
 * Native signed division/positive reverse bias and unsigned extent semantics
 * are retained. No allocator, startup, SD, graphics asset or MMIO is changed.
 */
        .text
        .am33_2
        .global xpan_af_center_to_canvas,xpan_af_source_dimensions
        .global xpan_af_canvas_to_center,xpan_af_point_to_canvas
        .global xpan_af_extent_to_canvas,xpan_af_canvas_to_point
        .global xpan_af_code_end
        .extern selected_capture_aspect
        .extern native_center_to_canvas_resume,native_source_dimensions_resume
        .extern native_canvas_to_center_resume,native_point_to_canvas_resume
        .extern native_extent_to_canvas_resume,native_canvas_to_point_resume

        .macro require_xpan fallback
        cmp 0x0500,d0
        bne \fallback
        movhu (selected_capture_aspect),d0
        cmp 0x0500,d0
        beq .Laccepted\@
        mov 0x0500,d0
        bra \fallback
.Laccepted\@:
        .endm

/* D1/A1 are signed offsets from the source center. Original C0/8 frame. */
xpan_af_center_to_canvas:
        mov a1,d3
        exthu d0
        require_xpan .Lcenter_stock
        udf00 320,d1
        add 665600,d1
        mov 4160,d0
        ext d1
        div d0,d1
        mov d1,(a0)
        udf00 118,d3
        add 184320,d3
        mov 1536,d0
        ext d3
        div d0,d3
        mov d3,(4,a0)
        ret [d2,d3],8
.Lcenter_stock:
        cmp 0x0100,d0
        jmp native_center_to_canvas_resume

xpan_af_source_dimensions:
        exthu d0
        require_xpan .Ldimensions_stock
        mov 4160,d0
        mov d0,(a0)
        mov 1536,d0
        mov d0,(4,a0)
        retf [],0
.Ldimensions_stock:
        cmp 0x0100,d0
        jmp native_source_dimensions_resume

/* Retain the original reverse mapper's positive bias before signed DIV. */
xpan_af_canvas_to_center:
        mov a1,d2
        exthu d0
        require_xpan .Lreverse_stock
        add -160,d1
        udf00 4160,d1
        add 319,d1
        mov 320,d0
        ext d1
        div d0,d1
        mov d1,(a0)
        add -120,d2
        udf00 1536,d2
        add 117,d2
        mov 118,d0
        ext d2
        div d0,d2
        mov d2,(4,a0)
        ret [d2],4
.Lreverse_stock:
        cmp 0x0200,d0
        jmp native_canvas_to_center_resume

/* A1 points to the source width/height. Extra unsigned Y is at8,sp. */
xpan_af_point_to_canvas:
        exthu d0
        require_xpan .Lpoint_stock
        mov (a1),d0
        udf00 320,d1
        clr d2
        mov d2,mdr
        divu d0,d1
        mov d1,(a0)
        mov (4,a1),d1
        mov (8,sp),d0
        inc4 a0
        udf00 118,d0
        mov d2,mdr
        divu d1,d0
        mov d0,(a0)
        add 61,d0
        mov d0,(a0)
        ret [d2],4
.Lpoint_stock:
        cmp 0x0100,d0
        jmp native_point_to_canvas_resume

/* Extents have no origin offset. Same original80/4 caller. */
xpan_af_extent_to_canvas:
        exthu d0
        require_xpan .Lextent_stock
        mov (a1),d0
        udf00 320,d1
        clr d2
        mov d2,mdr
        divu d0,d1
        mov d1,(a0)
        mov (8,sp),d0
        mov (4,a1),d1
        udf00 118,d0
        mov d2,mdr
        divu d1,d0
        mov d0,(4,a0)
        ret [d2],4
.Lextent_stock:
        cmp 0x0100,d0
        jmp native_extent_to_canvas_resume

/* Unsigned canvas X/Y to source coordinates. The original offset flag at
 *20,sp controls subtraction; caller owns the input bounds, as in stock. */
xpan_af_canvas_to_point:
        movhu (16,sp),d2
        exthu d0
        mov d2,a2
        require_xpan .Lcanvas_stock
        movbu (20,sp),d2
        cmp 0,d2
        beq .Lcanvas_no_offset
        mov a2,d0
        exthu d0
        add -61,d0
        mov d0,a2
.Lcanvas_no_offset:
        mov (a1),d2
        exthu d1
        udf01 d2,d1
        mov 320,d0
        clr d2
        mov d2,mdr
        divu d0,d1
        mov d1,(a0)
        mov (4,a1),d1
        mov a2,d0
        exthu d0
        udf01 d1,d0
        mov 118,d1
        mov d2,mdr
        divu d1,d0
        mov d0,(4,a0)
        ret [d2,d3,a2],12
.Lcanvas_stock:
        jmp native_canvas_to_point_resume
xpan_af_code_end:

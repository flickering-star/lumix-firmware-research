/* Two original dimension-derived display-canvas helpers only recognize the
 * four built-in still ratios and return(0,0) for an exact65:24 image. Their
 * classifier CALLs use the existing scoped exact-dimension classifier; these
 * two selectors fit the new ratio inside the original1920x1080 canvas.
 * Width1920/height708 follow the same even-pixel rounding as640x236. Original
 * enable flags, all other dimensions, frame conventions and paths stay native.
 */
        .text
        .am33_2
        .global xpan_canvas_first,xpan_canvas_second,xpan_canvas_end
        .extern canvas_first_four_three,canvas_first_next
        .extern canvas_second_four_three,canvas_second_next

        .macro canvas_selector name,four_three,next_case
\name:
        cmp 0x0500,d0
        bne .Lstock\@
        mov 1920,d0
        mov d0,(a2)
        mov 708,d0
        mov d0,(4,a2)
        ret [a2],8
.Lstock\@:
        cmp 0x0100,d0
        beq .Lfour_three\@
        jmp \next_case
.Lfour_three\@:
        jmp \four_three
        .endm

        canvas_selector xpan_canvas_first,canvas_first_four_three,canvas_first_next
        canvas_selector xpan_canvas_second,canvas_second_four_three,canvas_second_next
xpan_canvas_end:

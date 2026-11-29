/* The existing Playback event handler receives four native size limits in
 * its original44-byte message. Keep that message, its writer and all native
 * state sizes unchanged. For exact65:24 image dimensions, derive a fifth
 * display limit at use from the current native16:9 pair. No startup table,
 * SD route, persistent field, new RAM owner or event-message field is added.
 */
        .text
        .am33_2
        .global xpan_playback_bounds,xpan_playback_bounds_end
        .extern playback_sixteen_nine_width,playback_sixteen_nine_height
        .extern playback_selected_limit_width,playback_limit_height_store
        .extern playback_four_three,playback_next_aspect

xpan_playback_bounds:
        cmp 0x0500,d0
        bne .Lplayback_original
        mov (playback_sixteen_nine_width),d1
        mov d1,(playback_selected_limit_width)
        mov (playback_sixteen_nine_height),d1
        asl 7,d1
        add 195,d1
        clr d2
        mov d2,mdr
        mov 390,d0
        divu d0,d1
        add d1,d1
        jmp playback_limit_height_store
.Lplayback_original:
        cmp 0x0100,d0
        beq .Lplayback_four_three
        jmp playback_next_aspect
.Lplayback_four_three:
        jmp playback_four_three
xpan_playback_bounds_end:

/* Shared authored GM1/GM5 65:24 display-ratio adapters.
 *
 * Each entry replaces one complete CMP/conditional-branch pair. Every input
 * other than the new still-aspect word0500 takes the original branch. Native
 * rotation, fitting, centering and downstream display code remain in charge.
 * There is no storage, allocator, startup, SD, DMA or capture-decoder hook.
 * The six screen-stack offsets/targets are linked separately for each model.
 */
        .text
        .am33_2
        .global xpan_viewport_ratio
        .global xpan_fit_ratio
        .global xpan_record_ratio
        .global xpan_screen_ratio
        .global xpan_dimensions_ratio
        .global xpan_classify_ratio
        .global xpan_display_end
        .extern viewport_four_three
        .extern viewport_next_case
        .extern viewport_store_denominator
        .extern fit_four_three
        .extern fit_next_case
        .extern fit_ratio_ready
        .extern record_four_three
        .extern record_next_case
        .extern record_ratio_ready
        .extern screen_four_three
        .extern screen_next_case
        .extern screen_ratio_ready
        .extern screen_width_slot
        .extern screen_height_slot
        .extern screen_numerator_slot
        .extern screen_denominator_slot
        .extern stock_dimension_classifier
        .extern stock_display_classify_continue

/* The complete native viewport helper has F0/72 caller ABI. D1 retains the
 * native rotation input. A0 points at the same stack pair as in stock code. */
xpan_viewport_ratio:
        cmp 0x0500,d0
        bne .Lviewport_stock
        mov sp,a0
        add 24,a0
        mov 65,d2
        mov d2,(24,sp)
        mov 24,d2
        jmp viewport_store_denominator
.Lviewport_stock:
        cmp 0x0100,d0
        beq .Lviewport_four_three
        jmp viewport_next_case
.Lviewport_four_three:
        jmp viewport_four_three

/* Existing caller owns stack52/56 and handles rotation after this branch. */
xpan_fit_ratio:
        cmp 0x0500,d1
        bne .Lfit_stock
        mov 65,d0
        mov d0,(52,sp)
        mov 24,d0
        mov d0,(56,sp)
        jmp fit_ratio_ready
.Lfit_stock:
        cmp 0x0100,d1
        beq .Lfit_four_three
        jmp fit_next_case
.Lfit_four_three:
        jmp fit_four_three

/* Existing record builder owns A3/D2, then swaps them for90/270 degrees. */
xpan_record_ratio:
        cmp 0x0500,d0
        bne .Lrecord_stock
        mov 65,a3
        mov 24,d2
        jmp record_ratio_ready
.Lrecord_stock:
        cmp 0x0100,d0
        beq .Lrecord_four_three
        jmp record_next_case
.Lrecord_four_three:
        jmp record_four_three

/* Native640-wide screen descriptors also round3:2 to640x426. Use the same
 * even-pixel convention for65:24:640x236. The separate ratio stays exact.
 * The GM1 four slots are four bytes earlier than the GM5 slots. */
xpan_screen_ratio:
        cmp 0x0500,d1
        bne .Lscreen_stock
        mov 640,d0
        mov d0,(screen_width_slot,sp)
        mov 236,d0
        mov d0,(screen_height_slot,sp)
        mov 65,d0
        mov d0,(screen_numerator_slot,sp)
        mov 24,d0
        mov d0,(screen_denominator_slot,sp)
        jmp screen_ratio_ready
.Lscreen_stock:
        cmp 0x0100,d1
        beq .Lscreen_four_three
        jmp screen_next_case
.Lscreen_four_three:
        jmp screen_four_three

/* The display classifier calls this under its original E0/16 frame. Use
 * exact JPEG pixel geometry. The 16-bit dimension bound keeps each product
 * in range. Stock callers outside the display path keep their original call. */
xpan_dimensions_ratio:
        cmp 0,d0
        beq .Ldimensions_stock
        cmp 0,d1
        beq .Ldimensions_stock
        cmp 65535,d0
        bhi .Ldimensions_stock
        cmp 65535,d1
        bhi .Ldimensions_stock
        mov d0,d3
        asl 4,d3
        mov d3,a2
        mov d0,d3
        asl 3,d3
        add d3,a2
        mov d1,d3
        asl 6,d3
        add d1,d3
        cmp a2,d3
        bne .Ldimensions_stock
        mov 0x0500,d0
        ret [d2,d3,a2],16
.Ldimensions_stock:
        jmp stock_dimension_classifier

/* Pass the new enum through the display wrapper's four-ratio filter. */
xpan_classify_ratio:
        cmp 0x0500,d0
        bne .Lclassify_stock
        ret [d2,d3,a2,a3],24
.Lclassify_stock:
        mov 256,a2
        cmp a2,d0
        jmp stock_display_classify_continue
xpan_display_end:

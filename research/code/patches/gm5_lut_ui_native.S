/* Separate LUT-only UI foundation, on the stock language/policy baseline.
 * No EIR code, file access, storage writer or boot/insertion importer.
 * Ten loaded bits live in the existing relocated208-byte table group.
 */
        .text
        .am33_2
        .global lut_ui_supported
        .global lut_ui_styles
        .global lut_ui_parameter_values
        .global lut_ui_parameters
        .global lut_ui_widgets
        .global lut_ui_event
        .global lut_ui_selected_metadata
        .global lut_ui_effective_metadata
        .global lut_ui_is_text
        .global lut_ui_text
        .global lut_ui_code_end
        .extern stock_supported_body
        .extern stock_style_mode
        .extern stock_style_continue
        .extern stock_values_continue
        .extern stock_parameters
        .extern stock_widgets
        .extern stock_event
        .extern stock_selected_continue
        .extern stock_effective_continue
        .extern stock_is_text_continue
        .extern stock_text_continue
        .extern row_state
        .extern lut_ui_captions

        .equ valid_mask,0x70a0dec0
        .equ parameters,0x70a0de90

/* Native capability callbacks use CALLS and own this four-byte frame.
 * Loaded LUTs inherit Standard's eligibility; empty slots are unsupported.
 */
lut_ui_supported:
        add -4,sp
        cmp 7,d0
        blt .Lsupported_stock
        cmp 16,d0
        bgt .Lsupported_stock
        sub 7,d0
        movhu (valid_mask),d1
        lsr d0,d1
        btst 1,d1
        beq .Lunsupported
        clr d0
.Lsupported_stock:
        jmp stock_supported_body
.Lunsupported:
        clr d0
        ret [],4

/* Same automatic A2/8 frame as original400a86f6. Re-run the original
 * builder/capability callbacks, then hide empty cells regardless of mode.
 */
lut_ui_styles:
        call .Lstock_styles,[a2],8
        clr d0
        mov d0,a2
.Lstyle:
        mov a2,d0
        movhu (valid_mask),d1
        lsr d0,d1
        btst 1,d1
        bne .Lstyle_next
        mov a2,d0
        add 7,d0
        mov 1,d1
        mov 0x70a0de00,a0
        call row_state,[d2,d3],8
.Lstyle_next:
        inc a2
        mov a2,d0
        cmp 10,d0
        blt .Lstyle
        ret [a2],8
.Lstock_styles:
        call stock_style_mode,[d2],8
        jmp stock_style_continue

/* Original E0/16 getter frame. Slot styles use fixed Standard parameters;
 * no inherited hidden adjustments are read from original IDs7..9 settings.
 */
lut_ui_parameter_values:
        mov d1,d2
        extbu d2
        cmp 7,d2
        blt .Lvalues_stock
        cmp 16,d2
        bgt .Lvalues_stock
        mov 5,d0
        movbu d0,(a0)
        movbu d0,(1,a0)
        movbu d0,(2,a0)
        movbu d0,(3,a0)
        movbu d0,(5,a0)
        clr d0
        movbu d0,(4,a0)
        mov 5,d0
        ret [d2,d3,a2],16
.Lvalues_stock:
        mov d0,d3
        mov a0,a2
        mov d1,d2
        extbu d2
        cmp 22,d2
        jmp stock_values_continue

/* Original B0/16 frame. Only the dedicated Strength row4 is exposed.
 * Its new editor is a separate integration; the event guard prevents the
 * stock Monochrome filter editor opening before that integration is complete.
 */
lut_ui_parameters:
        movbu (0x701ad636),d2
        cmp 7,d2
        blt .Lparameters_stock
        cmp 16,d2
        bgt .Lparameters_stock
        clr d1
        call stock_parameters,[d2,a2,a3],16
        movbu (parameters+2),d2
        clr d0
        mov d0,a2
.Lparameter:
        mov a2,d0
        mov 1,d1
        mov parameters,a0
        call row_state,[d2,d3],8
        inc a2
        mov a2,d0
        cmp 6,d0
        blt .Lparameter
        mov 4,d0
        mov d2,d1
        mov parameters,a0
        call row_state,[d2,d3],8
        mov 1,d0
        mov d2,d1
        mov 0x70a0dde8,a0
        call row_state,[d2,d3],8
        mov 2,d0
        mov 1,d1
        mov 0x70a0dde8,a0
        call row_state,[d2,d3],8
        ret [d2,a2,a3],16
.Lparameters_stock:
        jmp stock_parameters

lut_ui_widgets:
        movbu (0x701ad636),d2
        cmp 7,d2
        blt .Lwidgets_stock
        cmp 16,d2
        bgt .Lwidgets_stock
        clr d0
        call stock_widgets,[d2,a2,a3],16
        mov .Lwidget_ids,a2
        mov 7,d0
        mov d0,a3
.Lwidget:
        movhu (a2),d0
        mov 1,d1
        mov 0x70a12630,a0
        call row_state,[d2,d3],8
        movhu (a2),d0
        mov 1,d1
        mov 0x70a12698,a0
        call row_state,[d2,d3],8
        add 2,a2
        mov a3,d0
        sub 1,d0
        mov d0,a3
        bne .Lwidget
        movbu (0x70a0ddf2),d2
        cmp 4,d2
        beq .Lstrength_widget
        mov 1,d2
.Lstrength_widget:
        mov 0x160f,d0
        mov d2,d1
        mov 0x70a12630,a0
        call row_state,[d2,d3],8
        mov 0x160f,d0
        mov d2,d1
        mov 0x70a12698,a0
        call row_state,[d2,d3],8
        ret [d2,a2,a3],16
.Lwidgets_stock:
        jmp stock_widgets

/* CALLS callback: ignored LUT adjustment events own a minimal frame;
 * all other events tail-delegate with their original D0,D1,A0 inputs.
 */
lut_ui_event:
        mov d0,a1
        movbu (0x701ad636),d0
        cmp 7,d0
        blt .Levent_stock
        cmp 16,d0
        bgt .Levent_stock
        movhu (0x70a1fa2c),d0
        cmp 0x1003,d0
        bne .Levent_stock
        mov a1,d0
        cmp 0x0f000002,d0
        beq .Lkey
        cmp 0x0f000010,d0
        bne .Levent_stock
        movhu (16,a0),d0
        cmp 0x1602,d0
        blt .Levent_stock
        cmp 0x1607,d0
        ble .Lignore
        cmp 0x1609,d0
        beq .Lignore
        cmp 0x160f,d0
        beq .Lignore
        cmp 0x1610,d0
        beq .Lignore
        bra .Levent_stock
.Lkey:
        cmp 5,d1
        beq .Lignore
        cmp 6,d1
        beq .Lignore
        cmp 0x10005,d1
        beq .Lignore
        cmp 0x10006,d1
        bne .Levent_stock
.Lignore:
        add -4,sp
        clr d0
        ret [],4
.Levent_stock:
        mov a1,d0
        jmp stock_event

/* Map only the ten user-slot IDs to Standard metadata. No native processing
 * enum, RAW metadata array or stock style setting is extended blindly.
 */
lut_ui_selected_metadata:
        movbu (50,a2),d0
        cmp 7,d0
        blt .Lselected
        cmp 16,d0
        bgt .Lselected
        clr d0
.Lselected:
        mov 31,a2
        movbu d0,(30,a0)
        jmp stock_selected_continue
lut_ui_effective_metadata:
        mov d2,a2
        movbu (58,a2),d0
        cmp 7,d0
        blt .Leffective
        cmp 16,d0
        bgt .Leffective
        clr d0
.Leffective:
        movbu d0,(37,a0)
        jmp stock_effective_continue

lut_ui_is_text:
        exthu d0
        cmp 0x1cae,d0
        bne .Lclass_new
        movbu (0x702d23c6),d1
        cmp 7,d1
        blt .Lclass_new
        cmp 16,d1
        ble .Lclass_text
.Lclass_new:
        mov d0,d1
        sub 7900,d1
        cmp 0,d1
        blt .Lclass_stock
        cmp 111,d1
        bgt .Lclass_stock
.Lclass_text:
        mov 1,d0
        retf [],0
.Lclass_stock:
        cmp 2191,d0
        jmp stock_is_text_continue
lut_ui_text:
        mov d0,d1
        exthu d1
        cmp 0x1cae,d1
        bne .Ltext_new
        movbu (0x702d23c6),d1
        cmp 7,d1
        blt .Ltext_stock
        cmp 16,d1
        bgt .Ltext_stock
        mov 7910,d0
.Ltext_new:
        mov d0,d1
        exthu d1
        sub 7900,d1
        cmp 0,d1
        blt .Ltext_stock
        cmp 111,d1
        bgt .Ltext_stock
        asl2 d1
        mov lut_ui_captions,a0
        mov (d1,a0),a0
        retf [],0
.Ltext_stock:
        mov d0,d1
        exthu d1
        cmp 0x1e5d,d1
        jmp stock_text_continue

lut_ui_code_end:
        .balign 2
.Lwidget_ids:
        .hword 0x1604,0x1605,0x1606,0x1607,0x160f,0x1610,0x1609

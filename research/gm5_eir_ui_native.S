/* Private live-table integration, layered on the verified EIR core prototype.
 * No pixel-pipeline implementation is supplied by these UI helpers.
 */
        .text
        .am33_2
        .global eir_ui_style_supported
        .global eir_ui_parameter_visibility
        .global eir_ui_widget_visibility
        .global eir_ui_code_end
        .global eir_ui_numeric_options
        .extern gm5_stock_style_supported_body
        .extern gm5_stock_parameter_visibility
        .extern gm5_stock_widget_visibility
        .extern gm5_row_state

/* Native list callbacks use CALLS and create their own four-byte frame.
 * Non-EIR choices retain the exact original capability membership check.
 */
eir_ui_style_supported:
        add -4,sp
        cmp 7,d0
        bne .Lstock_supported
        mov 1,d0
        ret [],4
.Lstock_supported:
        jmp gm5_stock_style_supported_body

/* Same automatic CALL frame as original400a8778: [d2,a2,a3],16. */
eir_ui_parameter_visibility:
        mov d1,a2
        call gm5_stock_parameter_visibility,[d2,a2,a3],16
        mov a2,d0
        cmp 7,d0
        bne .Lparameter_done
        movbu (0x70a0ddf2),d1
        mov 4,d0
        mov 0x70a0de48,a0
        call gm5_row_state,[d2,d3],8
.Lparameter_done:
        ret [d2,a2,a3],16

/* Enable the existing fifth-row touch target for EIR calibration. */
eir_ui_widget_visibility:
        mov d0,a2
        call gm5_stock_widget_visibility,[d2,a2,a3],16
        mov a2,d0
        cmp 7,d0
        bne .Lwidget_done
        movbu (0x70a0ddf2),d2
        cmp 4,d2
        beq .Lwidget_state_ready
        mov 1,d2
.Lwidget_state_ready:
        mov 0x160f,d0
        mov d2,d1
        mov 0x70a12630,a0
        call gm5_row_state,[d2,d3],8
        mov 0x160f,d0
        mov d2,d1
        mov 0x70a12698,a0
        call gm5_row_state,[d2,d3],8
.Lwidget_done:
        ret [d2,a2,a3],16

eir_ui_code_end:
        .balign 4
/* Relocated fixed 0..10 options. Selection/Quick Menu code must only read
 * this object; the emulator guards ROM against any attempted mutation.
 */
eir_ui_numeric_options:
        .irp value,0,1,2,3,4,5,6,7,8,9,10
        .hword \value
        .byte 4,1
        .long 0
        .endr
        .hword 65535
        .byte 0,0
        .long 0

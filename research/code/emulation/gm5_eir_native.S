/* Private EIR arithmetic prototype, NOT connected to the GM5 pixel pipeline.
 * GNU AM33 syntax. Values are linear 12-bit RGB before any display transfer.
 * Calibration: five unsigned Q12 halfwords, each 0..4.0:
 *   IR leakage into R, IR leakage into G, IR gain, visible-R gain, visible-G gain.
 * Blue is an assumed IR proxy for the owner's full-spectrum/yellow setup.
 * This assumption requires sensor/filter measurement before camera use.
 */
        .text
        .am33_2
        .global eir_pixel
        .global eir_adjust
        .global eir_array
        .global eir_menu_event
        .global eir_code_end
        .global eir_calibration_menu
        .global eir_style_menu
        .global eir_calibration_validate
        .global eir_calibration_reset
        .global eir_calibration_init
        .global eir_select_style_hook
        .global eir_reset_style_hook_1
        .global eir_reset_style_hook_2
        .global eir_reset_style_hook_3
        .extern gm5_list_next
        .extern gm5_list_previous
        .extern gm5_select_continue
        .extern gm5_reset_continue_1
        .extern gm5_reset_continue_2
        .extern gm5_reset_continue_3

/* A0=input[3] uint16, A1=output[3] uint16, D0=calibration pointer.
 * Caller uses call eir_pixel,[d2,d3,a2,a3],20. D0=0 success, -1 invalid.
 * All inputs/calibration are checked before any output write.
 */
eir_pixel:
        mov d0,a2
        movhu (a2),d0
        cmp 16384,d0
        bgt .Lpixel_invalid
        movhu (2,a2),d0
        cmp 16384,d0
        bgt .Lpixel_invalid
        movhu (4,a2),d0
        cmp 16384,d0
        bgt .Lpixel_invalid
        movhu (6,a2),d0
        cmp 16384,d0
        bgt .Lpixel_invalid
        movhu (8,a2),d0
        cmp 16384,d0
        bgt .Lpixel_invalid
        movhu (a0),d2
        cmp 4095,d2
        bgt .Lpixel_invalid
        movhu (2,a0),d3
        cmp 4095,d3
        bgt .Lpixel_invalid
        movhu (4,a0),d0
        cmp 4095,d0
        bgt .Lpixel_invalid
        mov d0,a3

        /* EIR red = IR * IR gain. */
        movhu (4,a2),d1
        mul d1,d0
        add 2048,d0
        asr 12,d0
        cmp 4095,d0
        ble .Lstore_ir
        mov 4095,d0
.Lstore_ir:
        movhu d0,(a1)

        /* EIR green = visible-R gain * (R - R-leakage * B).
         * Compose gain*leakage in Q12 first, avoiding a 64-bit pixel product.
         */
        movhu (6,a2),d1
        mul d1,d2
        movhu (a2),d0
        mul d1,d0
        add 2048,d0
        asr 12,d0
        mov a3,d1
        mul d1,d0
        sub d0,d2
        mov d2,d0
        add 2048,d0
        asr 12,d0
        cmp 0,d0
        bge .Lred_nonnegative
        clr d0
.Lred_nonnegative:
        cmp 4095,d0
        ble .Lstore_red
        mov 4095,d0
.Lstore_red:
        movhu d0,(2,a1)

        /* EIR blue = visible-G gain * (G - G-leakage * B). */
        movhu (8,a2),d1
        mul d1,d3
        movhu (2,a2),d0
        mul d1,d0
        add 2048,d0
        asr 12,d0
        mov a3,d1
        mul d1,d0
        sub d0,d3
        mov d3,d0
        add 2048,d0
        asr 12,d0
        cmp 0,d0
        bge .Lgreen_nonnegative
        clr d0
.Lgreen_nonnegative:
        cmp 4095,d0
        ble .Lstore_green
        mov 4095,d0
.Lstore_green:
        movhu d0,(4,a1)
        clr d0
        ret [d2,d3,a2,a3],20
.Lpixel_invalid:
        mov -1,d0
        ret [d2,d3,a2,a3],20

/* A0=calibration record, D0=field index 0..4, D1=signed increment.
 * Direct values, no profile IDs. The UI can supply a fine or coarse increment.
 * Bounded -4096..4096 increment, saturating at 0..16384 Q12.
 * call eir_adjust,[],4. D0=new value, or -1 without writes on invalid input.
 */
eir_adjust:
        cmp 0,d0
        blt .Ladjust_invalid
        cmp 4,d0
        bgt .Ladjust_invalid
        cmp -4096,d1
        blt .Ladjust_invalid
        cmp 4096,d1
        bgt .Ladjust_invalid
        add d0,d0
        mov d0,a1
        add a0,a1
        movhu (a1),d0
        cmp 16384,d0
        bgt .Ladjust_invalid
        add d1,d0
        cmp 0,d0
        bge .Ladjust_nonnegative
        clr d0
.Ladjust_nonnegative:
        cmp 16384,d0
        ble .Ladjust_store
        mov 16384,d0
.Ladjust_store:
        movhu d0,(a1)
        ret [],4
.Ladjust_invalid:
        mov -1,d0
        ret [],4

/* A0=input array, A1=output array, D0=calibration, D1=count (0..4096).
 * call eir_array,[d2,d3,a2,a3],20; D0=0, or -1 at first invalid pixel.
 * An invalid later pixel leaves the preceding valid prefix transformed.
 */
eir_array:
        cmp 0,d1
        blt .Larray_invalid
        cmp 4096,d1
        bgt .Larray_invalid
        mov a0,a2
        mov a1,a3
        mov d0,d2
        mov d1,d3
.Larray_loop:
        cmp 0,d3
        beq .Larray_done
        mov a2,a0
        mov a3,a1
        mov d2,d0
        call eir_pixel,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Larray_invalid
        add 6,a2
        add 6,a3
        add -1,d3
        bra .Larray_loop
.Larray_done:
        clr d0
        ret [d2,d3,a2,a3],20
.Larray_invalid:
        mov -1,d0
        ret [d2,d3,a2,a3],20

/* Logical calibration-menu controller prototype, not a screen renderer/hook.
 * A0=calibration, A1=uint16 selected field, D0=event, D1=positive step.
 * Events:0 next row,1 previous row,2 decrease value,3 increase value.
 * Uses the firmware's actual bounded list navigation. No parameter presets.
 * call eir_menu_event,[d2,d3,a2,a3],20. D0=0 success, -1 invalid.
 */
eir_menu_event:
        mov a0,a2
        mov a1,a3
        mov d0,d3
        mov d1,d2
        cmp 0,d3
        blt .Lmenu_invalid
        cmp 3,d3
        bgt .Lmenu_invalid
        cmp 1,d2
        blt .Lmenu_invalid
        cmp 4096,d2
        bgt .Lmenu_invalid
        movhu (a3),d0
        cmp 4,d0
        bgt .Lmenu_invalid
        cmp 0,d3
        beq .Lmenu_next
        cmp 1,d3
        beq .Lmenu_previous
        mov d2,d1
        cmp 3,d3
        beq .Lmenu_adjust
        clr d1
        sub d2,d1
.Lmenu_adjust:
        mov a2,a0
        call eir_adjust,[],4
        cmp -1,d0
        beq .Lmenu_invalid
        bra .Lmenu_done
.Lmenu_next:
        mov eir_calibration_menu,a0
        mov 1,d1
        call gm5_list_next,[d2,d3,a2],16
        bra .Lmenu_selected
.Lmenu_previous:
        mov eir_calibration_menu,a0
        mov 1,d1
        call gm5_list_previous,[d2,d3,a2,a3],20
.Lmenu_selected:
        movhu d0,(a3)
.Lmenu_done:
        clr d0
        ret [d2,d3,a2,a3],20
.Lmenu_invalid:
        mov -1,d0
        ret [d2,d3,a2,a3],20

/* Provisional settings-tail record: five Q12 halfwords and tag0xe1c1.
 * A0=12-byte record. Existing/unknown bytes are accepted only with that tag
 * and all five valid ranges. No flash is written by these functions.
 */
eir_calibration_validate:
        movhu (10,a0),d0
        cmp 0xe1c1,d0
        bne .Lrecord_invalid
        movhu (a0),d0
        cmp 16384,d0
        bgt .Lrecord_invalid
        movhu (2,a0),d0
        cmp 16384,d0
        bgt .Lrecord_invalid
        movhu (4,a0),d0
        cmp 16384,d0
        bgt .Lrecord_invalid
        movhu (6,a0),d0
        cmp 16384,d0
        bgt .Lrecord_invalid
        movhu (8,a0),d0
        cmp 16384,d0
        bgt .Lrecord_invalid
        clr d0
        ret [],4
.Lrecord_invalid:
        mov -1,d0
        ret [],4

eir_calibration_reset:
        clr d0
        movhu d0,(a0)
        movhu d0,(2,a0)
        mov 4096,d0
        movhu d0,(4,a0)
        movhu d0,(6,a0)
        movhu d0,(8,a0)
        mov 0xe1c1,d0
        movhu d0,(10,a0)
        clr d0
        ret [],4

/* call eir_calibration_init,[a2],8: return0 unchanged,1 initialized. */
eir_calibration_init:
        mov a0,a2
        call eir_calibration_validate,[],4
        cmp 0,d0
        beq .Lrecord_ready
        mov a2,a0
        call eir_calibration_reset,[],4
        mov 1,d0
.Lrecord_ready:
        ret [a2],8

/* Replays the displaced seven bytes of native401f3cda. Its existing caller
 * frame/return is retained. Only EIR's new style identifier initializes the
 * provisional record. D1 is the native temporary/persistent selection flag.
 */
eir_select_style_hook:
        cmp 7,d0
        bne .Lselect_replay
        add -8,sp
        /* CALL writes its return address at the pre-decrement SP. Keep the
         * saved native selection flag at SP+4, beyond that return slot. */
        mov d1,(4,sp)
        mov 0x7bfb263c,a0
        call eir_calibration_init,[a2],8
        mov (4,sp),d1
        add 8,sp
        mov 7,d0
.Lselect_replay:
        mov d0,d3
        movbu d0,(0x701af0d5)
        jmp gm5_select_continue

/* Each native reset begins with the same seven displaced bytes. Reset the
 * new active record, replay them, then run the original ten-style loop.
 */
eir_reset_style_hook_1:
        mov 0x7bfb263c,a0
        call eir_calibration_reset,[],4
        clr d0
        mov 0x7bfb2600,a0
        jmp gm5_reset_continue_1
eir_reset_style_hook_2:
        mov 0x7bfb263c,a0
        call eir_calibration_reset,[],4
        clr d0
        mov 0x7bfb2600,a0
        jmp gm5_reset_continue_2
eir_reset_style_hook_3:
        mov 0x7bfb263c,a0
        call eir_calibration_reset,[],4
        clr d0
        mov 0x7bfb2600,a0
        jmp gm5_reset_continue_3

eir_code_end:
        .balign 4
/* Constant navigation fixtures. These are not passed to a native routine
 * that mutates visibility flags. Real Photo Style table allocation and text
 * rendering must be implemented before these become camera menu resources.
 */
eir_calibration_menu:
        .irp field,0,1,2,3,4
        .hword \field
        .byte 4,1
        .long 0
        .endr
        .hword 65535
        .byte 0,0
        .long 0
eir_style_menu:
        .irp style,0,1,2,3,4,5,6,7
        .hword \style
        .byte 4,1
        .long 0
        .endr
        .hword 65535
        .byte 0,0
        .long 0

/* Follow-up to the camera-confirmed mode7/color build.
 * CALLS Library callback: native Language touch normalization, then the
 * existing manager's key actions. Switch to Standard at explicit Load from
 * SD activation, before the manager allocates/scans and before file choice.
 * No startup, SD insertion, filesystem or processing implementation changes.
 * Leaf text/classifier wrappers correct the actual parameter caption (25),
 * and restore stock interpretation of the Contrast row's bitmap (4158).
 */
        .text
        .am33_2
        .global lut_library_interaction,lut_parameter_caption_text
        .global lut_parameter_caption_is_text,lut_library_interaction_end
        .extern previous_library_event,native_screen,native_context
        .extern native_set_style,native_touch_result,native_refresh
        .extern native_page_previous,native_page_next
        .extern previous_text,previous_is_text,stock_icon_text,stock_icon_is_text
        .extern label_opacity
        .equ S,0x70a0e978

lut_parameter_caption_text:
        cmp 4158,d0
        beq .Lstock_icon_text
        cmp 25,d0
        bne .Lprevious_text
        movhu (0x702d2316),d1
        cmp 0x1003,d1
        beq .Lcaption_style
        cmp 0x1004,d1
        bne .Lprevious_text
.Lcaption_style:
        movbu (0x702d23c6),d1
        cmp 7,d1
        blt .Lprevious_text
        cmp 16,d1
        bgt .Lprevious_text
        mov label_opacity,a0
        retf [],0
.Lstock_icon_text:
        jmp stock_icon_text
.Lprevious_text:
        jmp previous_text

lut_parameter_caption_is_text:
        cmp 4158,d0
        beq .Lstock_icon_class
        jmp previous_is_text
.Lstock_icon_class:
        jmp stock_icon_is_text

lut_library_interaction:
        movm [d2,d3,a2,a3],(sp)
        add -16,sp
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov a0,(12,sp)
        mov (S),d0
        cmp 0x31534d4c,d0
        bne .Ldelegate
        mov (S+4),d0
        cmp 1,d0
        bne .Ldelegate
        call native_screen,[],0
        cmp 0x10f0,d0
        bne .Ldelegate
        mov (S+76),d3
        mov (4,sp),d0
        cmp 0x0f000010,d0
        beq .Ltouch
        cmp 0x0f000002,d0
        bne .Ldelegate
        mov (8,sp),d2
        bra .Lkey

.Ltouch:
        mov (12,sp),a2
        cmp 0,a2
        beq .Ldone
        mov (8,sp),d0
        cmp 0,d0
        beq .Ltouch_payload
        cmp 1,d0
        beq .Ltouch_payload
        cmp 7,d0
        bne .Ldone
.Ltouch_payload:
        /* Actual native Language row target; no coordinate arithmetic.
         * Validate its row before native normalization changes selection. */
        movhu (16,a2),d0
        cmp 0x100e,d0
        bne .Ltouch_normalize
        mov (20,a2),d1
        cmp 0,d1
        blt .Ldone
        mov 10,d0
        cmp 0,d3
        beq .Ltouch_bound
        mov 2,d0
        cmp 1,d3
        beq .Ltouch_bound
        cmp 3,d3
        beq .Ltouch_bound
        cmp 2,d3
        bne .Ldone
        mov (S+72),a0
        cmp 0,a0
        beq .Ldone
        mov (2452,a0),d0
        cmp 64,d0
        bhi .Ldone
.Ltouch_bound:
        cmp d0,d1
        bcc .Ldone
.Ltouch_normalize:
        mov (8,sp),d0
        mov a2,a0
        call native_touch_result,[d2],8
        cmp 0x1011,d0
        beq .Ltouch_selected
        mov 7,d2
        cmp 0x1002,d0
        beq .Lkey
        cmp 0x100e,d0
        beq .Lkey
        mov 10,d2
        cmp 0x1004,d0
        beq .Lkey
        cmp 0x1008,d0
        beq .Ltouch_previous_page
        cmp 0x1009,d0
        bne .Ldone
        call native_page_next,[d2,d3],12
        bra .Ltouch_selected
.Ltouch_previous_page:
        call native_page_previous,[d2,d3],12
.Ltouch_selected:
        mov (S+76),d3
        movhu (0x701aeebe),d0
        cmp 0,d3
        bne .Ltouch_file_selection
        cmp 10,d0
        bcc .Ldone
        mov d0,(S+8)
        bra .Lrefresh
.Ltouch_file_selection:
        cmp 2,d3
        bne .Lrefresh
        mov d0,(S+80)
.Lrefresh:
        call native_refresh,[d2],8
        bra .Ldone

.Lkey:
        cmp 7,d2
        bne .Ldispatch_key
        mov (S+76),d3
        cmp 1,d3
        bne .Ldispatch_key
        movhu (0x701aeebe),d0
        cmp 0,d0
        bne .Ldispatch_key
        mov (0x8050),d0
        cmp 0,d0
        bne .Ldone
        call native_context,[],0
        extbu d0
        cmp 0,d0
        bne .Ldone
        /* This precedes even the original session/scan submission. The
         * normal file-choice/confirmation interaction follows in Standard.
         * It is not a guessed wait or a claimed hardware drain fence. */
        clr d0
        call native_set_style,[d2,d3,a2],16
        movbu (0x701ad636),d0
        cmp 0,d0
        bne .Ldone
.Ldispatch_key:
        mov 0x0f000002,d0
        mov d2,d1
        mov (12,sp),a0
        mov previous_library_event,a1
        calls (a1)
        bra .Ldone
.Ldelegate:
        mov (4,sp),d0
        mov (8,sp),d1
        mov (12,sp),a0
        mov previous_library_event,a1
        calls (a1)
.Ldone:
        ret [d2,d3,a2,a3],32

lut_library_interaction_end:

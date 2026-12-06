/* Preserve all original inputs, including r12, across the custom text lookup.
 * Both original leaf bodies leave r12 untouched. A24-byte save keeps the
 * caller's stack alignment at the C call. Stock fallback replays MOVW r1,#bound
 * and loads PC directly, without consuming another native scratch register.
 */
.syntax unified
.thumb
.text
.global gx9_lut_render_is_text
.type gx9_lut_render_is_text,%function
.thumb_func
gx9_lut_render_is_text:
    push.w {r0,r1,r2,r3,r12,lr}
#ifdef GX9_LUT_LINKED_BUILD
    ldr r12,=gx9_lut_render_resource_ready
#else
    movw r12,#(GX9_LUT_RENDER_RESOURCE_READY_ENTRY & 0xffff)
    movt r12,#(GX9_LUT_RENDER_RESOURCE_READY_ENTRY >> 16)
#endif
    blx r12
    cbnz r0,.Lprivate_is_text
    pop.w {r0,r1,r2,r3,r12,lr}
    movw r1,#0xbb3
    ldr pc,=0x048d2ff7
.Lprivate_is_text:
    add sp,#4
    pop.w {r1,r2,r3,r12,pc}
.size gx9_lut_render_is_text,.-gx9_lut_render_is_text

.global gx9_lut_render_text
.type gx9_lut_render_text,%function
.thumb_func
gx9_lut_render_text:
    push.w {r0,r1,r2,r3,r12,lr}
#ifdef GX9_LUT_LINKED_BUILD
    ldr r12,=gx9_lut_render_custom_text
#else
    movw r12,#(GX9_LUT_RENDER_CUSTOM_TEXT_ENTRY & 0xffff)
    movt r12,#(GX9_LUT_RENDER_CUSTOM_TEXT_ENTRY >> 16)
#endif
    blx r12
    cbnz r0,.Lprivate_text
    pop.w {r0,r1,r2,r3,r12,lr}
    movw r1,#0x29b3
    ldr pc,=0x0490d44f
.Lprivate_text:
    add sp,#4
    pop.w {r1,r2,r3,r12,pc}
.size gx9_lut_render_text,.-gx9_lut_render_text
#ifdef GX9_LUT_LINKED_BUILD
.global gx9_lut_profile_restore_entry
.type gx9_lut_profile_restore_entry,%function
.thumb_func
gx9_lut_profile_restore_entry:
    /* Only the three mode/profile call sites bind this wrapper. Original
     * profile-copy code runs once, at its original address. Preserve all its
     * return registers while restoring LUT state afterwards. There is no
     * Reset hook or replacement of the profile routine's entry.
     */
    push {r4,lr}
    ldr r12,=0x0401357b
    blx r12
    push.w {r0,r1,r2,r3,r12,lr}
    /* A native USER-profile transition ends any previous editing session.
     * Never let its later Cancel restore values from a different profile.
     */
    bl gx9_lut_style_session_discard
    movs r0,#1
    bl gx9_lut_settings_restore
    pop.w {r0,r1,r2,r3,r12,lr}
    pop {r4,pc}
.size gx9_lut_profile_restore_entry,.-gx9_lut_profile_restore_entry

.global gx9_lut_dual_caption_entry
.type gx9_lut_dual_caption_entry,%function
.thumb_func
gx9_lut_dual_caption_entry:
    push.w {r0,r1,r2,r3,r12,lr}
    bl gx9_lut_render_dual_caption_resource
    cbz r0,.Ldual_caption_native
    add sp,#4
    pop.w {r1,r2,r3,r12,pc}
.Ldual_caption_native:
    pop.w {r0,r1,r2,r3,r12,lr}
    push {r4,r5,r6,lr}
    mov r6,r0
    ldr pc,=0x048d8253
.size gx9_lut_dual_caption_entry,.-gx9_lut_dual_caption_entry

.global gx9_lut_grid_entry
.type gx9_lut_grid_entry,%function
.thumb_func
gx9_lut_grid_entry:
    /* Preserve every argument and incoming stack argument. Only saved r2 is
     * adjusted for our Photo Style list. Replay the complete original PUSH
     * before returning to its unchanged body; no native routine is moved.
     */
    push.w {r0,r1,r2,r3,r12,lr}
    mov r0,sp
    bl gx9_lut_render_grid_arguments
    pop.w {r0,r1,r2,r3,r12,lr}
    push.w {r0,r1,r2,r4,r5,r6,r7,r8,r9,r10,r11,lr}
    ldr pc,=0x04924d77
.size gx9_lut_grid_entry,.-gx9_lut_grid_entry

.global gx9_lut_native_option_descriptor
.type gx9_lut_native_option_descriptor,%function
.thumb_func
gx9_lut_native_option_descriptor:
    push {r4,r5,r6,r7,lr}
    sub sp,#0x16c
    ldr pc,=0x04911f97
.size gx9_lut_native_option_descriptor,.-gx9_lut_native_option_descriptor

.global gx9_lut_render_caption
.type gx9_lut_render_caption,%function
.thumb_func
gx9_lut_render_caption:
    push.w {r0,r1,r2,r3,r12,lr}
    mov r2,lr
    bl gx9_lut_render_caption_resource
    cbz r0,.Lcaption_native
    add sp,#4
    pop.w {r1,r2,r3,r12,pc}
.Lcaption_native:
    /* All stock values replay the complete native prefix with the original
     * caller LR, table and scratch registers. The continuation uses LDR PC so
     * native r1/r12 preservation needs no outer wrapper or copied native body.
     */
    pop.w {r0,r1,r2,r3,r12,lr}
    push {r4,r5,lr}
    movw r5,#0xffff
    ldr pc,=0x048d6649
.size gx9_lut_render_caption,.-gx9_lut_render_caption

.global gx9_lut_parameter_caption_entry
.type gx9_lut_parameter_caption_entry,%function
.thumb_func
gx9_lut_parameter_caption_entry:
    ldr ip,=gx9_lut_parameter_captions
    mov r0,r7
    str r2,[sp,#0x18]
    ldr pc,=0x0494b971
.size gx9_lut_parameter_caption_entry,.-gx9_lut_parameter_caption_entry

.global gx9_lut_parameter_value_entry
.type gx9_lut_parameter_value_entry,%function
.thumb_func
gx9_lut_parameter_value_entry:
    push.w {r0,r1,r2,r3,r12,lr}
    mov r0,sp
    bl gx9_lut_render_parameter_arguments
    pop.w {r0,r1,r2,r3,r12,lr}
    ldr pc,=0x0494baa3
.size gx9_lut_parameter_value_entry,.-gx9_lut_parameter_value_entry

.global gx9_lut_parameter_slider_entry
.type gx9_lut_parameter_slider_entry,%function
.thumb_func
gx9_lut_parameter_slider_entry:
    ldrh r1,[r7]
    push.w {r0,r1,r2,r3,r12,lr}
    mov r0,r1
    bl gx9_lut_render_parameter_value
    mov r4,r0
    pop.w {r0,r1,r2,r3,r12,lr}
    mov r2,r6
    ldr pc,=0x0494b71b
.size gx9_lut_parameter_slider_entry,.-gx9_lut_parameter_slider_entry

.global gx9_lut_parameter_touch_entry
.type gx9_lut_parameter_touch_entry,%function
.thumb_func
gx9_lut_parameter_touch_entry:
    push.w {r0,r1,r2,r3,r12,lr}
    bl gx9_lut_menu_parameter_touch
    cbz r0,.Lparameter_touch_native
    add sp,#4
    movs r0,#0
    pop.w {r1,r2,r3,r12,pc}
.Lparameter_touch_native:
    pop.w {r0,r1,r2,r3,r12,lr}
    push {r4,r5,r6,lr}
    cbz r0,.Lparameter_touch_zero
    ldr pc,=0x042dd46d
.Lparameter_touch_zero:
    ldr pc,=0x042dd497
.size gx9_lut_parameter_touch_entry,.-gx9_lut_parameter_touch_entry

.global gx9_lut_menu_step_entry
.type gx9_lut_menu_step_entry,%function
.thumb_func
gx9_lut_menu_step_entry:
    push {r4,lr}
    mov r0,r5
    bl gx9_lut_menu_step
    pop.w {r4,lr}
    movs r0,#0x1f
    movw r12,#0x7c7b
    movt r12,#0x042b
    bx r12
.size gx9_lut_menu_step_entry,.-gx9_lut_menu_step_entry

/* Each entry below replaces two complete two-byte native instructions.
 * Stock fallback replays those exact register/stack effects and branches to
 * original+4. The existing owned entries dispatch LUT tuning/Opacity before
 * that fallback; no additional native instruction or entry is changed.
 */
.macro opacity_guard name, action
.global \name
.type \name,%function
.thumb_func
\name:
    push.w {r0,r1,r2,r3,r12,lr}
    mov r1,r0
    movs r0,#\action
    bl gx9_lut_menu_parameter_action
    cmp r0,#0
.endm

opacity_guard gx9_lut_menu_opacity_previous_entry, 0
    blt .Lprevious_native
    str r0,[sp]
    pop.w {r0,r1,r2,r3,r12,pc}
.Lprevious_native:
    pop.w {r0,r1,r2,r3,r12,lr}
    push {r4,lr}
    ldr r4,=0x0613b0e2
    ldr pc,=0x042dd35d
.size gx9_lut_menu_opacity_previous_entry,.-gx9_lut_menu_opacity_previous_entry

opacity_guard gx9_lut_menu_opacity_next_entry, 1
    blt .Lnext_native
    str r0,[sp]
    pop.w {r0,r1,r2,r3,r12,pc}
.Lnext_native:
    pop.w {r0,r1,r2,r3,r12,lr}
    push {r4,lr}
    ldr r4,=0x0613b0e2
    ldr pc,=0x042dd3b7
.size gx9_lut_menu_opacity_next_entry,.-gx9_lut_menu_opacity_next_entry

opacity_guard gx9_lut_menu_opacity_set_entry, 2
    blt .Lset_native
    str r0,[sp]
    pop.w {r0,r1,r2,r3,r12,pc}
.Lset_native:
    pop.w {r0,r1,r2,r3,r12,lr}
    mov r2,r0
    ldr r0,=0x0613b0e4
    ldr pc,=0x042dd439
.size gx9_lut_menu_opacity_set_entry,.-gx9_lut_menu_opacity_set_entry

/* Quick's category-value initializer aliases17 and50 to the same native
 * Photo Style byte. It rewrites the auxiliary selected value after opening.
 * Project that CONTROL value through the existing menu adapter, before the
 * native input/drawing snapshot consumers. Keep every original register,
 * stack word and condition flag at the common continuation. No drawing
 * snapshot/settings byte is edited here, and no SD or selection mutation runs.
 */
.section .text.gx9_lut_quick_value_entry,"ax",%progbits
.global gx9_lut_quick_value_entry
.type gx9_lut_quick_value_entry,%function
.thumb_func
gx9_lut_quick_value_entry:
    push.w {r0,r1,r2,r3,r12,lr}
    mrs r2,APSR
    push {r2,r3}
    mov r0,r7
    mov r1,r4
    bl gx9_lut_menu_value_current
    strh r0,[r4]
    pop {r2,r3}
    msr APSR_nzcvq,r2
    pop.w {r0,r1,r2,r3,r12,lr}
    ldr pc,=0x042cc303
.size gx9_lut_quick_value_entry,.-gx9_lut_quick_value_entry
.ltorg

/* Same private-resource mode adaptation as the C form. A direct native tail
 * branch leaves ALL original stack arguments in place, avoiding an authored
 * forwarding frame. No shared painter or width entry changes.
 */
.section .text.gx9_lut_label_width,"ax",%progbits
.global gx9_lut_label_width
.type gx9_lut_label_width,%function
.thumb_func
gx9_lut_label_width:
    movw r2,#0xf100
    subs r2,r0,r2
    cmp r2,#22
    bhs .Llabel_width_native
    movs r1,#4
    cmp r2,#11
    it hs
    movhs r1,#13
.Llabel_width_native:
    b.w gx9_lut_original_resource_width
.size gx9_lut_label_width,.-gx9_lut_label_width

.section .text.gx9_lut_label_paint,"ax",%progbits
.global gx9_lut_label_paint
.type gx9_lut_label_paint,%function
.thumb_func
gx9_lut_label_paint:
    movw r12,#0xf100
    sub r12,r2,r12
    cmp r12,#22
    bhs .Llabel_paint_native
    cmp r12,#11
    bhs gx9_lut_opacity_number_paint
    movs r3,#4
.Llabel_paint_native:
    b.w gx9_lut_original_caption_paint
.size gx9_lut_label_paint,.-gx9_lut_label_paint

/* The direct popup has its own native painter. Argument5 is the resource,
 * argument6 its draw mode. At the one bound call, that outgoing mode word is
 * overwritten before its next use. Keep the original clipping/palette/layer.
 */
.section .text.gx9_lut_popup_label_paint,"ax",%progbits
.global gx9_lut_popup_label_paint
.type gx9_lut_popup_label_paint,%function
.thumb_func
gx9_lut_popup_label_paint:
    ldr r12,[sp]
    sub.w r12,r12,#0xf100
    cmp r12,#22
    bhs .Lpopup_label_native
    mov.w r12,#4
    str r12,[sp,#4]
.Lpopup_label_native:
    b.w gx9_lut_original_popup_paint
.size gx9_lut_popup_label_paint,.-gx9_lut_popup_label_paint

.section .text.gx9_lut_popup_title_paint,"ax",%progbits
.global gx9_lut_popup_title_paint
.type gx9_lut_popup_title_paint,%function
.thumb_func
gx9_lut_popup_title_paint:
    movw r12,#0xf100
    sub r12,r2,r12
    cmp r12,#22
    it lo
    movlo r3,#4
    b.w gx9_lut_original_simple_paint
.size gx9_lut_popup_title_paint,.-gx9_lut_popup_title_paint

#endif
.ltorg
.section .note.GNU-stack,"",%progbits

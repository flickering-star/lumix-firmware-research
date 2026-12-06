/* Preserve native arguments/results; resume original bodies in place. No
 * native routine is copied or moved. The only replayed PC-relative load and
 * CBNZ are materialized explicitly from qualified original literals/targets.
 */
.syntax unified
.thumb
.text
.global gx9_lut_style_begin_entry
.type gx9_lut_style_begin_entry,%function
.thumb_func
gx9_lut_style_begin_entry:
    push.w {r0,r1,r2,r3,r12,lr}
    bl gx9_lut_style_session_begin
    pop.w {r0,r1,r2,r3,r12,lr}
    push.w {r4,r5,r6,r7,r8,lr}
    ldr pc,=0x042dc907
.size gx9_lut_style_begin_entry,.-gx9_lut_style_begin_entry

.global gx9_lut_style_cancel_entry
.type gx9_lut_style_cancel_entry,%function
.thumb_func
gx9_lut_style_cancel_entry:
    push {r4,lr}
    bl .Lnative_style_cancel
    push.w {r0,r1,r2,r3,r12,lr}
    bl gx9_lut_style_session_cancel
    pop.w {r0,r1,r2,r3,r12,lr}
    pop {r4,pc}
.Lnative_style_cancel:
    ldr r0,=0x05ec1108
    push {r4,r5,r6,r7}
    ldr pc,=0x042dca83
.size gx9_lut_style_cancel_entry,.-gx9_lut_style_cancel_entry

.global gx9_lut_style_finish_entry
.type gx9_lut_style_finish_entry,%function
.thumb_func
gx9_lut_style_finish_entry:
    push.w {r0,r1,r2,r3,r12,lr}
    bl gx9_lut_style_session_finish
    pop.w {r0,r1,r2,r3,r12,lr}
    push {r4,lr}
    cbnz r1,.Lnative_style_finish_nonzero
    ldr pc,=0x042dca3f
.Lnative_style_finish_nonzero:
    ldr pc,=0x042dca47
.size gx9_lut_style_finish_entry,.-gx9_lut_style_finish_entry
.section .note.GNU-stack,"",%progbits

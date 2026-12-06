/* Owned Setup/Photo Style descriptors. Preserve stock arguments/r12 and replay whole
 * native prefixes before direct-PC continuation; no original body is moved.
 */
    .syntax unified
    .thumb
    .section .text.gx9_lut_setup_enter_entry,"ax",%progbits
    .balign 2
    .global gx9_lut_setup_enter_entry
    .type gx9_lut_setup_enter_entry,%function
    .thumb_func
gx9_lut_setup_enter_entry:
    push.w {r0-r3,r12,lr}
    bl gx9_lut_setup_enter
    cmp r0,#0
    beq 1f
    pop.w {r0-r3,r12,lr}
    bx lr
1:
    pop.w {r0-r3,r12,lr}
    push.w {r4-r8,lr}
    ldr.w pc,2f
    .balign 4
2:  .word 0x0426eb4f
    .size gx9_lut_setup_enter_entry,.-gx9_lut_setup_enter_entry

    .section .text.gx9_lut_setup_descriptor_entry,"ax",%progbits
    .balign 2
    .global gx9_lut_setup_descriptor_entry
    .type gx9_lut_setup_descriptor_entry,%function
    .thumb_func
gx9_lut_setup_descriptor_entry:
    push.w {r0-r3,r12,lr}
    bl gx9_lut_setup_descriptor
    cmp r0,#0
    beq 3f
    add sp,#4
    pop.w {r1-r3,r12,lr}
    bx lr
3:
    pop.w {r0-r3,r12,lr}
    push {r4,r5,lr}
    mov r5,r0
    ldr.w pc,4f
    .balign 4
4:  .word 0x0493460f
    .size gx9_lut_setup_descriptor_entry,.-gx9_lut_setup_descriptor_entry
    .section .note.GNU-stack,"",%progbits

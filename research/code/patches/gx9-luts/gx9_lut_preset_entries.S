/* PRESET-only UI dispatch client. The native screen callback DATA selects
 * this entry; no original function instruction is changed. The generated
 * parent retains the original screen composition and calls the narrow
 * seven-column prefix below for the owned Photo Style child only.
 */
.syntax unified
.thumb
.section .text.gx9_lut_preset_draw,"ax",%progbits
.global gx9_lut_preset_draw
.type gx9_lut_preset_draw,%function
.thumb_func
gx9_lut_preset_draw:
    push.w {r0,r1,r2,r3,r12,lr}
    bl gx9_lut_preset_owned
    cbz r0,.Lpreset_stock
    pop.w {r0,r1,r2,r3,r12,lr}
    b.w gx9_lut_preset_parent
.Lpreset_stock:
    pop.w {r0,r1,r2,r3,r12,lr}
    ldr pc,=0x0492468d
.size gx9_lut_preset_draw,.-gx9_lut_preset_draw
.ltorg
.section .note.GNU-stack,"",%progbits

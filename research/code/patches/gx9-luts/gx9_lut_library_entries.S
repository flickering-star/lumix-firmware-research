/* Bind the reviewed main-screen lookup CALLS. The original lookup entry
 * has an internal branch into its first four bytes and must stay untouched.
 * Stock fallback restores original r0/r1/r2/r3/r12/LR before tail-calling it.
 */
.syntax unified
.thumb
.text
.global gx9_lut_library_draw_lookup_entry
.type gx9_lut_library_draw_lookup_entry,%function
.thumb_func
gx9_lut_library_draw_lookup_entry:
    push.w {r0,r1,r2,r3,r12,lr}
    bl gx9_lut_library_find_draw
    cbz r0,.Lnative_lookup
    add sp,#4
    pop.w {r1,r2,r3,r12,pc}
.Lnative_lookup:
    pop.w {r0,r1,r2,r3,r12,lr}
    ldr pc,=0x04877c71
.size gx9_lut_library_draw_lookup_entry,.-gx9_lut_library_draw_lookup_entry

/* The native pre-draw pass asks0493311c whether a MenuID is a list BEFORE
 * deriving selected/page indices. Our two IDs are absent from its stock cases.
 * Its complete first instruction is MOVW r3,#4003; no internal edge enters
 * those four bytes. Keep native stock classification and its return tails.
 */
.global gx9_lut_library_list_classifier_entry
.type gx9_lut_library_list_classifier_entry,%function
.thumb_func
gx9_lut_library_list_classifier_entry:
    push.w {r0,r1,r2,r3,r12,lr}
    bl gx9_lut_library_is_list
    cbz r0,.Lnative_list_class
    pop.w {r0,r1,r2,r3,r12,lr}
    /* Original success tail setsr2=1, thenr0=r2, preserving its flags/ABI. */
    ldr pc,=0x04933533
.Lnative_list_class:
    pop.w {r0,r1,r2,r3,r12,lr}
    movw r3,#0x4003
    ldr pc,=0x04933121
.size gx9_lut_library_list_classifier_entry,.-gx9_lut_library_list_classifier_entry
.section .note.GNU-stack,"",%progbits

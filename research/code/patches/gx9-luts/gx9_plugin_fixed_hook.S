/* Fixed post-UPD wrapper. Preserve all original integer inputs, flags, SP/LR,
 * call the fixed entry with no configuration dependency, then invoke stock.
 * The entry ignores its first argument. No original boot routine is moved.
 */
#ifndef GX9_PLUGIN_FIXED_ENTRY
#error GX9_PLUGIN_FIXED_ENTRY must name the reviewed fixed-entry code
#endif
.syntax unified
.arch armv7-a
.thumb
.text
.global gx9_plugin_fixed_hook
.type gx9_plugin_fixed_hook,%function
.thumb_func
gx9_plugin_fixed_hook:
    push.w {r0-r12,lr}
    mrs r0,apsr
    push {r0,r1}
    ldr r3,.Lentry
    blx r3
    pop {r0,r1}
    msr APSR_nzcvqg,r0
    pop.w {r0-r12,lr}
    ldr.w pc,.Loriginal
    .balign 4
.Lentry: .word GX9_PLUGIN_FIXED_ENTRY
.Loriginal: .word 0x03f78571
.size gx9_plugin_fixed_hook,.-gx9_plugin_fixed_hook

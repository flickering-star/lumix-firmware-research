/* Post-UPD call wrapper. No boot routine is moved or replaced. Its final
 * transfer invokes the original function with its original inputs/LR.
 * Required addresses belong to the builder's reviewed ownership plan; this
 * source intentionally has no default camera code/data placement.
 */
#ifndef GX9_PLUGIN_PLATFORM_ADDRESS
#error GX9_PLUGIN_PLATFORM_ADDRESS must name owned platform data
#endif
#ifndef GX9_PLUGIN_BOOTSTRAP_ENTRY
#error GX9_PLUGIN_BOOTSTRAP_ENTRY must name the reviewed platform code
#endif
.syntax unified
.arch armv7-a
.thumb
.text
.global gx9_plugin_hook
.type gx9_plugin_hook,%function
.thumb_func
gx9_plugin_hook:
    push.w {r0-r12,lr}
    mrs r0,apsr
    push {r0,r1}
    ldr r0,.Lplatform
    ldr r3,.Lbootstrap
    blx r3
    pop {r0,r1}
    msr APSR_nzcvqg,r0
    pop.w {r0-r12,lr}
    ldr.w pc,.Loriginal
    .balign 4
.Lplatform: .word GX9_PLUGIN_PLATFORM_ADDRESS
.Lbootstrap: .word GX9_PLUGIN_BOOTSTRAP_ENTRY
.Loriginal: .word 0x03f78571
.size gx9_plugin_hook,.-gx9_plugin_hook

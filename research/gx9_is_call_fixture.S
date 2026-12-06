/* Authored emulator caller, never installed in camera firmware.
 * Enables CPU floating-point access only when explicitly requested, then
 * calls the unchanged weight producer and/or control caller. This is not a
 * replacement firmware function, initialization reply or board model.
 */
.syntax unified
.cpu cortex-a7
.fpu neon-vfpv4
.thumb
.text
.balign 4
.global fixture_entry
.type fixture_entry, %function
.thumb_func
fixture_entry:
    push {r4, lr}
#if ENABLE_FP
    mrc p15, 0, r0, c1, c0, 2
    orr r0, r0, #0x00f00000
    mcr p15, 0, r0, c1, c0, 2
    isb
    mov.w r0, #0x40000000
    vmsr fpexc, r0
    movs r0, #0
    vmsr fpscr, r0
#endif
#if CALL_WEIGHT
    ldr r4, =WEIGHT_ENTRY
    blx r4
#endif
#if CALL_PACKET
    ldr r0, =CALLBACK
    ldr r4, =PACKET_ENTRY
    blx r4
#endif
    pop {r4, pc}
    .ltorg
.size fixture_entry, .-fixture_entry

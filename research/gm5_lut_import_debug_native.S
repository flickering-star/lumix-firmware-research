/* Diagnostic CALL F0/20 wrappers, instantiated only at private LUT CALLs.
 * Original history writer: four words(TAG,phase,context,entrySP/result).
 * No startup/shared-filesystem hook, new global buffer, SD or NOR write.
 * Preserve all four volatile argument/result registers around each marker.
 * The original writer serializes its record with the original IRQ guard.
 */
        .text
        .am33_2
        .extern native_history
        .macro lut_trace_function name,target,phase
        .global \name
\name:
        add -24,sp
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov a0,(12,sp)
        mov a1,(16,sp)
        mov 0x3154554c,d0
        mov 0x10000+\phase,d1
        mov (12,sp),a0
        mov sp,a1
        add 24,a1
        call native_history,[d2,d3,a2],12
        mov (4,sp),d0
        mov (8,sp),d1
        mov (12,sp),a0
        mov (16,sp),a1
        call \target,[d2,d3,a2,a3],20
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov a0,(12,sp)
        mov a1,(16,sp)
        mov 0x3154554c,d0
        mov 0x20000+\phase,d1
        mov (12,sp),a0
        mov (4,sp),a1
        call native_history,[d2,d3,a2],12
        mov (4,sp),d0
        mov (8,sp),d1
        mov (12,sp),a0
        mov (16,sp),a1
        ret [d2,d3,a2,a3],44
        .endm

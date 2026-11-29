/* Only the current native-owned GM1 session may use a shared view. Imports,
 * tables and all other leases keep their original exclusive-view contract.
 * F0/20, no allocation, mutation, reference change or native function hook.
 */
        .text
        .am33_2
        .global lut_gm1_session_view,lut_gm1_session_view_end
        .extern lut_gm1_control_get,lut_session_view_shared,original_exclusive_view
lut_gm1_session_view:
        mov a0,a3
        call lut_gm1_control_get,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lexclusive
        add 32,d0
        cmp a3,d0
        bne .Lexclusive
        mov a3,a0
        jmp lut_session_view_shared
.Lexclusive:
        mov a3,a0
        jmp original_exclusive_view
lut_gm1_session_view_end:

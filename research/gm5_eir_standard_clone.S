/* Diagnostic: EIR uses a relocated copy of the original table selector.
 * Metadata is already mapped to Standard by the tested UI-only encoder.
 * Both paths retain the original F0/20 caller frame; no nested CALL here.
 */
        .text
        .am33_2
        .global eir_standard_selector
        .global eir_standard_selector_end
        .extern gm5_standard_clone
        .extern gm5_standard_selector_continue

eir_standard_selector:
        movbu (0x701ad636),d0
        cmp 7,d0
        bne .Loriginal
        jmp gm5_standard_clone
.Loriginal:
        movbu (4,a0),d0
        mov a0,d2
        mov (a0),d1
        jmp gm5_standard_selector_continue
eir_standard_selector_end:

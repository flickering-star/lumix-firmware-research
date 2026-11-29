/* Both original layers in the native display-object constructor carry an
 * explicit numerator/denominator pair. Add65:24 to those two selectors, and
 * retain the native copy, centering, rotation and eligibility predicates.
 * There is no global enum rewrite, startup edit or graphics-asset substitute.
 */
        .text
        .am33_2
        .global xpan_layer_primary_ratio,xpan_layer_secondary_ratio
        .global xpan_layer_ratio_end
        .extern primary_four_three,primary_next_case,primary_denominator_store
        .extern secondary_four_three,secondary_next_case,secondary_denominator_store

xpan_layer_primary_ratio:
        cmp 0x0500,d0
        bne .Lprimary_original
        mov 40,a0
        add a2,a0
        mov 65,d0
        mov d0,(a0)
        mov 24,d0
        jmp primary_denominator_store
.Lprimary_original:
        cmp 0x0100,d0
        beq .Lprimary_four_three
        jmp primary_next_case
.Lprimary_four_three:
        jmp primary_four_three

xpan_layer_secondary_ratio:
        cmp 0x0500,d0
        bne .Lsecondary_original
        mov 40,a0
        add a1,a0
        mov 65,d0
        mov d0,(a0)
        mov 24,d0
        jmp secondary_denominator_store
.Lsecondary_original:
        cmp 0x0100,d0
        beq .Lsecondary_four_three
        jmp secondary_next_case
.Lsecondary_four_three:
        jmp secondary_four_three
xpan_layer_ratio_end:

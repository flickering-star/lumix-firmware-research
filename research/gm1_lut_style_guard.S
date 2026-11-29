/* GM1 selected custom-style availability and native override isolation.
 * normalize(D0style) CALL F0/20 -> originalD0 or Standard0. Pure reads;
 * no allocation, native context/kernel call, file, flash or startup hook.
 * Kind2 at native descriptor700fcec8 owns internal override parameters.
 * Preserve that kind even when its numeric style overlaps custom IDs7..16.
 */
        .text
        .am33_2
        .global lut_gm1_style_normalize,lut_gm1_style_setter,lut_gm1_style_restore
        .global lut_gm1_style_effective,lut_gm1_style_opacity_loaded
        .global lut_gm1_style_claim_read,lut_gm1_ui_values,lut_gm1_ui_values_end
        .global lut_gm1_style_guard_end
        .extern native_mode_descriptor,native_setter_continue,native_restore_continue
        .extern native_effective_continue,native_values_continue
        .extern native_opacity_loaded_continue,native_claim_read_continue

lut_gm1_style_normalize:
        mov d0,d3
        mov d0,d2
        extbu d2
        cmp 7,d2
        bcs .Lkeep
        cmp 16,d2
        bhi .Lkeep
        mov (0x700fcec8),d1
        cmp 2,d1
        beq .Lkeep
        mov (0x708f47a4),a0
        mov a0,d0
        and 3,d0
        bne .Lmissing
        mov a0,d0
        cmp 0x70789490,d0
        bcs .Lmissing
        cmp 0x708e172c,d0
        bhi .Lmissing
        mov (-4,a0),d0
        cmp 356,d0
        bne .Lmissing
        mov (-12,a0),d0
        mov (-8,a0),d1
        or d1,d0
        bne .Lmissing
        mov (a0),d0
        cmp 0x3149544c,d0
        bne .Lmissing
        mov (4,a0),d0
        cmp a0,d0
        bne .Lmissing
        mov (8,a0),d0
        cmp 336,d0
        bne .Lmissing
        mov (12,a0),d0
        cmp 288,d0
        bne .Lmissing
        movhu (304,a0),d1
        sub 7,d2
        lsr d2,d1
        and 1,d1
        beq .Lmissing
.Lkeep:
        mov d3,d0
        ret [d2,d3,a2,a3],20
.Lmissing:
        clr d0
        ret [d2,d3,a2,a3],20

/* Preserve all original volatile/loop/MDR/PSW state except normalized D0.
 * The original public setter's C0/12 frame remains on entry. */
lut_gm1_style_setter:
        movm [other],(sp)
        add -8,sp
        mov psw,d1
        mov d1,(4,sp)
        call lut_gm1_style_normalize,[d2,d3,a2,a3],20
        mov d0,(36,sp)
        mov (4,sp),d1
        mov d1,psw
        add 8,sp
        movm (sp),[other]
        mov d0,d3
        movbu d3,(0x70102b4e)
        jmp native_setter_continue

/* Saved-choice resolver C0/12. Replay first two MOVs and original context
 * accessor, then its untouched body. Only the returned choice is normalized. */
lut_gm1_style_restore:
        call .Lrestore_replay,[d2,d3],12
        movm [other],(sp)
        add -8,sp
        mov psw,d1
        mov d1,(4,sp)
        call lut_gm1_style_normalize,[d2,d3,a2,a3],20
        mov d0,(36,sp)
        mov (4,sp),d1
        mov d1,psw
        add 8,sp
        movm (sp),[other]
        ret [d2,d3],12
.Lrestore_replay:
        mov d0,d2
        mov d1,d3
        call native_mode_descriptor,[],0
        jmp native_restore_continue

/* Internal IDs stay native unless they refer to the actual UI selection. */
lut_gm1_style_effective:
        movm [other],(sp)
        add -8,sp
        mov psw,d1
        mov d1,(4,sp)
        mov d0,d1
        extbu d1
        movbu (0x70101252),d0
        cmp d1,d0
        bne .Leffective_keep
        mov (36,sp),d0
        call lut_gm1_style_normalize,[d2,d3,a2,a3],20
        mov d0,(36,sp)
.Leffective_keep:
        mov (4,sp),d1
        mov d1,psw
        add 8,sp
        movm (sp),[other]
        mov d0,d2
        call native_mode_descriptor,[],0
        /* The normal branch can return without another call. Recreate the
         * original accessor's MDR link before entering its old continuation. */
        mov native_effective_continue,d0
        mov d0,mdr
        mov d2,d0
        jmp native_effective_continue

/* Inline private F0/20 Opacity eligibility prefix. Replay its CMP flags
 * exactly for every normal/stock path; override kind2 refuses custom use. */
lut_gm1_style_opacity_loaded:
        mov d0,d3
        mov d0,d2
        extbu d2
        cmp 7,d2
        bcs .Lopacity_native
        cmp 16,d2
        bhi .Lopacity_native
        mov (0x700fcec8),d0
        cmp 2,d0
        bne .Lopacity_native
        mov d3,d0
        mov 0,a0
        ret [d2,d3,a2,a3],20
.Lopacity_native:
        mov d3,d0
        cmp 7,d2
        jmp native_opacity_loaded_continue

/* Inline selected-style read inside Claim's masked critical section. No
 * call/loop/allocator is introduced. Only override-kind custom IDs become
 * the stock sentinel0; native source metadata keeps its original values. */
lut_gm1_style_claim_read:
        movm [other],(sp)
        add -8,sp
        mov psw,d1
        mov d1,(4,sp)
        movbu (0x70101252),d0
        cmp 7,d0
        bcs .Lclaim_store
        cmp 16,d0
        bhi .Lclaim_store
        mov (0x700fcec8),d1
        cmp 2,d1
        bne .Lclaim_store
        clr d0
.Lclaim_store:
        mov d0,(36,sp)
        mov (4,sp),d1
        mov d1,psw
        add 8,sp
        movm (sp),[other]
        jmp native_claim_read_continue

/* Replacement E0/16 getter. Loaded matching normal LUTs get neutral values;
 * unavailable matching selections use original Standard parameters. Kind2,
 * unrelated internal IDs and all stock cases keep the original getter. */
lut_gm1_ui_values:
        mov d0,d3
        mov a0,a2
        mov d1,d2
        extbu d2
        cmp 7,d2
        bcs .Lvalues_native
        cmp 16,d2
        bhi .Lvalues_native
        movbu (0x70101252),d0
        cmp d2,d0
        bne .Lvalues_native
        mov (0x700fcec8),d0
        cmp 2,d0
        beq .Lvalues_native
        add -16,sp
        mov a1,(4,sp)
        mov mdr,d0
        mov d0,(8,sp)
        mov d1,(12,sp)
        mov d2,d0
        call lut_gm1_style_normalize,[d2,d3,a2,a3],20
        mov (4,sp),a1
        mov (8,sp),d1
        mov d1,mdr
        mov (12,sp),d1
        add 16,sp
        cmp 0,d0
        beq .Lvalues_standard
        mov 5,d0
        movbu d0,(a2)
        movbu d0,(1,a2)
        movbu d0,(2,a2)
        movbu d0,(3,a2)
        clr d0
        movbu d0,(4,a2)
        mov 5,d0
        ret [d2,d3,a2],16
.Lvalues_standard:
        clr d2
.Lvalues_native:
        mov a2,a0
        mov d3,d0
        cmp 19,d2
        jmp native_values_continue
lut_gm1_ui_values_end:
lut_gm1_style_guard_end:

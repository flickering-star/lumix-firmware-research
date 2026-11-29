/* Guide lines use native line primitives and (top,bottom,left,right) bounds.
 * The fifth aspect must not use the original special/absent0500 rectangles.
 * Only a0500 request in a snapshot whose still aspect is0500 takes this path.
 * All other inputs replay the original load and complete original function.
 * Native startup's rectangle initialization is unchanged. No RAM owner,
 * graphics asset, SD callback or image-processing hook is added here.
 */
        .text
        .am33_2
        .global xpan_guide_rectangle
        .global xpan_guide_code_end
        .global xpan_guide_bounds
        .global xpan_guide_module_end
        .extern snapshot_output_context,snapshot_selected_aspect
        .extern original_guide_resume,original_guide_copy,original_panel_context

/* Same original [d2,a2]/12 caller. A0 is the destination for four halfwords;
 * D1 carries the effective display aspect. D3/A1 and the caller's frame are
 * retained. The native panel helper supplies its real context decision. */
xpan_guide_rectangle:
        mov d1,d0
        exthu d0
        cmp 0x0500,d0
        bne .Loriginal
        movhu (snapshot_selected_aspect),d0
        cmp 0x0500,d0
        bne .Loriginal
        mov a0,a2
        movbu (snapshot_output_context),d2
        call original_panel_context,[],0
        cmp 1,d2
        beq .Loutput_one
        cmp 1,d0
        beq .Lcontext_two
        mov xpan_guide_bounds,a0
        jmp original_guide_copy
.Lcontext_two:
        mov xpan_guide_bounds+16,a0
        jmp original_guide_copy
.Loutput_one:
        cmp 1,d0
        beq .Lcontext_three
        mov xpan_guide_bounds+8,a0
        jmp original_guide_copy
.Lcontext_three:
        mov xpan_guide_bounds+24,a0
        jmp original_guide_copy
.Loriginal:
        movbu (snapshot_output_context),d0
        jmp original_guide_resume
xpan_guide_code_end:
        .balign 2,0xff
xpan_guide_bounds:
        /* Model-specific rows follow, derived from original16:9 bounds. */

/* Bind the same owned fifth-aspect list when a native parent menu opens.
 * Original binder CALL D2/A2,12, displaced prefix and continuation unchanged.
 * The existing list helper performs all ownership/CPU/heap checks. It changes
 * only its reviewed descriptor children; A2 remains the original parent.
 */
        .text
        .am33_2
        .global xpan_parent_list_bind,xpan_parent_bind_end
        .extern native_screen_set,native_list_helper,native_bind_resume
xpan_parent_list_bind:
        mov a0,a2
        mov d1,d2
        exthu d0
        call native_screen_set,[],0
        cmp ORIGINAL_LIST,a2
        beq .Ldirect
        /* Generated exact parent identities precede the common parent path. */
PARENT_CHECKS
        jmp native_bind_resume
.Ldirect:
        mov a2,a0
        call native_list_helper,[d2,d3,a2,a3],20
        mov a0,a2
        jmp native_bind_resume
.Lparent:
        mov ORIGINAL_LIST,a0
        call native_list_helper,[d2,d3,a2,a3],20
        jmp native_bind_resume
xpan_parent_bind_end:

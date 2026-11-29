/* The magnification library has its own packed-aspect dimensions lookup.
 * Its native0500 fallback is not the new selected0500 still aspect. Reuse the
 * existing selected-aspect/native-preset guard and the chosen4160x1536 crop.
 * Model bindings preserve the different native call frames and displaced
 * prefixes. No global geometry, startup or filesystem initializer is edited.
 */
        .text
        .am33_2
        .global xpan_magnifier_dimensions,xpan_magnifier_end
        .extern native_magnifier_resume

xpan_magnifier_dimensions:
        /* MODEL_PREFIX */
        require_xpan .Lmagnifier_native
        mov 4160,d0
        mov d0,(a0)
        mov 1536,d0
        mov d0,(4,a0)
        /* MODEL_RETURN */
.Lmagnifier_native:
        /* MODEL_NATIVE_COMPARE */
        jmp native_magnifier_resume
xpan_magnifier_end:

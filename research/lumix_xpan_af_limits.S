/* Still-AF selection limits in the native320x240 canvas. Standard native
 * bounds inset four vertical pixels from each aspect viewport and32 pixels
 * horizontally. For the320x118 XPAN viewport at top61, preserve those insets.
 * The original model-specific0500 preset remains native through require_xpan.
 * This appends to the existing coordinate module, without startup/SD changes.
 */
        .text
        .am33_2
        .global xpan_af_limits,xpan_af_limits_end
        .extern native_af_limits_resume

xpan_af_limits:
        exthu d0
        require_xpan .Llimits_native
        mov 65,d0
        mov d0,(a0)
        mov 32,d0
        mov d0,(4,a0)
        mov 174,d0
        mov d0,(8,a0)
        mov 287,d0
        mov d0,(12,a0)
        retf [],0
.Llimits_native:
        cmp 0x0200,d0
        jmp native_af_limits_resume
xpan_af_limits_end:

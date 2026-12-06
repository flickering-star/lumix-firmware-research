/* Original GX9 list opening/configuration/child binding FIRST. GM5's working
 * Library supplies the save/rebind/restore pattern. No authored hit testing,
 * touch task, coordinate table, allocation or startup hook.
 */
#include "gx9_lut_library_touch.h"
#define TARGETS ((volatile struct gx9_lut_option *)0x05ebbfc8u)

/* Same kind0 template as native Language's descriptor table at04a0b55c.
 * Keep immutable cell descriptors with this adapter in the existing import
 * code window. No original caption table or settings record is moved.
 */
#define CAPTION(n) {n,0xf100u+n,4u,0x049fc1a0u,0,0,0}
const struct gx9_lut_list_caption gx9_lut_library_cell_captions[GX9_LUT_CELLS+1u]={
    CAPTION(0),CAPTION(1),CAPTION(2),CAPTION(3),CAPTION(4),
    CAPTION(5),CAPTION(6),CAPTION(7),CAPTION(8),CAPTION(9),{0xffffu,0,0,0,0,0,0}
};
#undef CAPTION

void gx9_lut_library_touch_bind(struct gx9_lut_library_touch_state *state,
        u32 menu,u32 selected,const struct gx9_lut_option *rows) {
    if (!state->active) {
        state->saved_children[0]=TARGETS[3].child;
        state->saved_children[1]=TARGETS[4].child;
        state->active=1;
    }
    /* Original042f064c: leaf bind, mode-enable, Language's(92,1,1) input
     * configuration, native transient clear, model200 and both100e/100f
     * child setters. This replaces the former authored two-row model39.
     */
    ((void (*)(u32,u32,const struct gx9_lut_option *))0x042f064du)(menu,selected,rows);
    state->rows=(u32)rows;
}

void gx9_lut_library_touch_restore(struct gx9_lut_library_touch_state *state) {
    u32 i;
    if (!state->active) return;
    for (i=0;i<2u;++i) {
        /* A later native opener may already own the shared target. Never
         * overwrite its newer child while retiring a stale Library route.
         */
        if (TARGETS[3u+i].child==state->rows)
            ((void (*)(volatile struct gx9_lut_option *,u32,u32))0x0413cc8bu)(
                TARGETS,0x100eu+i,state->saved_children[i]);
    }
    state->active=0;
}

u32 gx9_lut_library_touch_result(u32 phase,const void *packet,u32 count) {
    const u16 *fields=packet;
    u32 target;
    if (!packet || (phase!=0u && phase!=1u && phase!=7u)) return 0;
    target=fields[9];
    /* Same GM5 rule: reject an invalid logical row BEFORE the original
     * normalizer can publish it. GX9 uses halfwords at+12/+14, not GM5's
     * packet offsets. Hit testing and phase semantics remain native.
     */
    if ((target==0x100eu || target==0x100fu) && fields[10]>=count) return 0;
    return ((u32 (*)(u32,const void *))0x0414de07u)(phase,packet);
}

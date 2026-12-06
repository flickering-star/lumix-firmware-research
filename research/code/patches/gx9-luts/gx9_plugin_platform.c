/* GX9 1.5 native-service binding for the post-updater plugin loader.
 * Not a firmware hook or an allocation proof. All pointers below were traced
 * in GX9 1.5; none are inherited from S5. Preserve native services throughout
 * this function. OS teardown belongs to the loaded plugin.
 */
#include "gx9_plugin_platform.h"
#define INLINE static __attribute__((always_inline)) inline

INLINE int span(u32 start,u32 bytes,u32 *end) {
    *end=start+bytes;return bytes && *end>start;
}
INLINE int overlap(u32 a,u32 ae,u32 b,u32 be) {return a<be && b<ae;}

u32 gx9_plugin_platform_start(struct gx9_plugin_platform *p) {
    struct gx9_native_plugin_loader *b;
    u32 pe,be,se,we,drive=0x18dcd3d8u;
    if (!p || ((u32)p&3u) || !span((u32)p,sizeof(*p),&pe)
            || p->abi!=GX9_PLUGIN_PLATFORM_ABI || p->bytes!=sizeof(*p)
            || !p->load || !p->dma_sync || !p->code_sync) return 0;
    b=p->loader;
    if (!b || ((u32)b&63u) || !span((u32)b,sizeof(*b),&be)
            || b->abi!=GX9_NATIVE_PLUGIN_LOADER_ABI
            || !span(b->api.image_address,b->staging_bytes,&se)
            || !span(b->api.workspace_address,b->api.workspace_bytes,&we)
            || overlap((u32)p,pe,(u32)b,be)
            || overlap((u32)p,pe,b->api.image_address,se)
            || overlap((u32)p,pe,b->api.workspace_address,we)) return 0;
    /* Existing layout guards, checked before calling native entry points. */
    if (*(const volatile u32 *)0x04027808u!=0x8b40486au
            || *(const volatile u32 *)0x040279b4u!=0x03f18000u
            || *(const volatile u32 *)0x04200494u!=0x1651f240u) return 0;
    p->phase=1;p->prepare_status=p->ready_status=0;
    p->card_present=((u32 (*)(u32))0x040ebc85u)(0);
    if (p->card_present!=1) return 0;
    p->ready_status=((u32 (*)(u32,u32))0x04177b0fu)(drive,1);
    if (p->ready_status) {
        p->phase=2;
        p->prepare_status=((u32 (*)(u32 *,u32,u32))0x04179d07u)(&drive,0,0);
        /* Preparation has several informational/error statuses. A status
         * alone never stands in for the original drive readiness check.
         */
        p->phase=3;
        if (drive!=0x18dcd3d8u) return 0;
        p->ready_status=((u32 (*)(u32,u32))0x04177b0fu)(drive,1);
        if (p->ready_status) return 0;
    }
    p->ops.parse_path=(void *)0x040ebb49u;
    p->ops.open=(void *)0x0409a0a5u;
    p->ops.read=(void *)0x03fef621u;
    p->ops.close=(void *)0x04098137u;
    p->ops.dma_sync=p->dma_sync;p->ops.code_sync=p->code_sync;
    b->ops=&p->ops;
    p->phase=4;
    return p->load(b);
}

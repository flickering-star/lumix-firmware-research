/* Bind original GX9 1.5 cache operations, with completion barriers. The native
 * range loops advance64bytes without aligning the input; align here so a
 * four-byte-aligned plugin also includes its first/last partial cache lines.
 * LumiMod's S5 loader is a reference for instruction-cache broadcast, not a
 * source of GX9 addresses. Original GX9 cache instructions/ABIs are pinned in
 * the accompanying probe. Physical DMA/cache behavior still needs a camera.
 */
#include "gx9_plugin_cache.h"
#define INLINE static __attribute__((always_inline)) inline

INLINE int range(u32 *address,u32 *bytes) {
    u32 end=*address+*bytes,offset=*address&63u;
    if (!*bytes || end<=*address) return 0;
    *address-=offset;*bytes+=offset;
    return 1;
}

void gx9_plugin_dma_sync(void *pointer,u32 bytes) {
    u32 address=(u32)pointer;
    if (!range(&address,&bytes)) return;
    __asm__ volatile("dsb sy" ::: "memory");
    ((void (*)(u32,u32))0x04326778u)(address,bytes);
    __asm__ volatile("dsb sy" ::: "memory");
}

void gx9_plugin_code_sync(void *pointer,u32 bytes) {
    u32 address=(u32)pointer,zero=0;
    if (!range(&address,&bytes)) return;
    __asm__ volatile("dsb sy" ::: "memory");
    ((void (*)(u32,u32))0x0432688cu)(address,bytes);
    __asm__ volatile("dsb sy" ::: "memory");
    ((void (*)(void))0x043269a0u)();
    /* ICIALLUIS: original native helper above also handles the local branch
     * predictor. Other cores must not execute/publish this image before the
     * completion barrier; this does not stop peers or quiesce their DMA.
     */
    __asm__ volatile("mcr p15,0,%0,c7,c1,0\n\tdsb sy\n\tisb sy"
                     :: "r"(zero) : "memory");
}

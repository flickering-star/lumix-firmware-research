#ifndef GX9_PLUGIN_CACHE_H
#define GX9_PLUGIN_CACHE_H
#include "gx9_native_plugin_loader.h"

/* GX9 1.5 Cortex-A7, live native environment. These callbacks require ordinary
 * RAM with exclusive ownership of every affected64-byte cache line. They do
 * not make an allocation, DMA address or memory alias valid.
 */
void gx9_plugin_dma_sync(void *address,u32 bytes);
void gx9_plugin_code_sync(void *address,u32 bytes);
#endif

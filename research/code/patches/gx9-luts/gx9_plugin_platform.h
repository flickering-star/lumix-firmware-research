#ifndef GX9_PLUGIN_PLATFORM_H
#define GX9_PLUGIN_PLATFORM_H
#include "gx9_native_plugin_loader.h"

#define GX9_PLUGIN_PLATFORM_ABI 0x31423947u

/* This object and the loader/image/workspace must have separately established
 * ownership. No camera address is allocated by this interface. The hook and
 * resident placement are deliberately not installed by this research source.
 */
struct gx9_plugin_platform {
    u32 abi,bytes;
    struct gx9_native_plugin_loader *loader;
    u32 (*load)(struct gx9_native_plugin_loader *loader);
    void (*dma_sync)(void *address,u32 bytes);
    void (*code_sync)(void *address,u32 bytes);
    u32 phase,card_present,prepare_status,ready_status;
    struct gx9_native_plugin_ops ops;
};
typedef char gx9_plugin_platform_layout[sizeof(struct gx9_plugin_platform)==64 ? 1 : -1];

/* Phase1:no card;2:media preparation;3:not ready;4:loader returned.
 * Native media preparation can block and change driver/volume state. Its
 * physical early-startup behavior is not established by this adapter alone.
 */
u32 gx9_plugin_platform_start(struct gx9_plugin_platform *platform);
#endif

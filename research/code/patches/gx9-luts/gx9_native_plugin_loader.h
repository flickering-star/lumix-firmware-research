#ifndef GX9_NATIVE_PLUGIN_LOADER_H
#define GX9_NATIVE_PLUGIN_LOADER_H
#include "gx9_sd_plugin.h"

#define GX9_NATIVE_PLUGIN_LOADER_ABI 0x314e3947u

/* Native1.5 file service ABI, independently traced in GX9. The platform
 * supplies the real cache operations and native service function addresses.
 * Loading must precede native-core/DMA teardown. No write API is exposed.
 */
struct gx9_native_plugin_ops {
    u32 (*parse_path)(const char *path,u32 *drive,const char **relative,u16 *index);
    u32 (*open)(u32 drive,u32 *descriptor,const char *relative,u32 flags);
    u32 (*read)(u32 descriptor,void *buffer,u32 flags,u32 bytes,u32 zero,u32 *status);
    u32 (*close)(u32 descriptor,u32 flags);
    void (*dma_sync)(void *address,u32 bytes);
    void (*code_sync)(void *address,u32 bytes);
};

/* The caller reserves this whole object, ops, image and API workspace as
 * disjoint ordinary RAM, outside its stack/code/native live objects.
 * api.image_address/workspace/cookie/read_sector are platform inputs.
 * 2048-byte I/O area has exclusive cache lines; DMA never targets code/stack.
 */
struct gx9_native_plugin_loader {
    u32 abi,staging_bytes;
    const struct gx9_native_plugin_ops *ops;
    struct gx9_sd_plugin_api api;
    u32 error,loaded_bytes,entry;
    int plugin_status;
    u8 io[2048] __attribute__((aligned(64)));
};

typedef char gx9_native_plugin_loader_layout[
    sizeof(struct gx9_native_plugin_loader)==2176 &&
    __builtin_offsetof(struct gx9_native_plugin_loader,api)==12 &&
    __builtin_offsetof(struct gx9_native_plugin_loader,error)==60 &&
    __builtin_offsetof(struct gx9_native_plugin_loader,io)==128 ? 1 : -1];

/* 0: stock/no plugin or load failure;2: plugin called and returned. Loader
 * error/returned plugin status are separate. The function never chooses an OS.
 */
u32 gx9_native_plugin_load(struct gx9_native_plugin_loader *loader);
#endif

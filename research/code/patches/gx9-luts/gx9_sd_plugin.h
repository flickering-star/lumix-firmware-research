#ifndef GX9_SD_PLUGIN_H
#define GX9_SD_PLUGIN_H
#include "gx9_sd_boot_router.h"

/* Proposed minimal platform ABI for the1.5 firmware plugin caller.
 * The camera binding is not installed. OS selection, shutdown, RAM clearing
 * and any final handoff live in the SD plugin, not the firmware loader.
 */
#define GX9_SD_PLUGIN_ABI 0x31503947u
#define GX9_SD_PLUGIN_PROFILE_15 0x105u
#define GX9_SD_PLUGIN_NATIVE_SERVICES_ACTIVE 1u

struct gx9_sd_plugin_api {
    u32 abi,bytes,firmware_profile,flags;
    u32 image_address,image_bytes;
    u32 card_sectors;
    int (*read_sector)(void *cookie,u32 lba,u8 *sector);
    void *cookie;
    void (*sync_code)(void *cookie,void *address,u32 bytes);
    u32 workspace_address,workspace_bytes;
};

/* ARM EABI: zero return continues stock startup; nonzero records an error and
 * still continues. A plugin must preserve the native environment and callee
 * ABI if it returns. After committing to native-core/DMA shutdown it must
 * never return, and must not call native-service pointers after teardown.
 * Code/stacks/control data needed during RAM clearing must remain protected.
 */
typedef int (*gx9_sd_plugin_entry)(struct gx9_sd_plugin_api *api);
typedef char gx9_sd_plugin_api_must_be_48_bytes[
    sizeof(struct gx9_sd_plugin_api)==48 ? 1 : -1];
#endif

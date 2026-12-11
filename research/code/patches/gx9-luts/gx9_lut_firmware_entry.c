/* Baked-form delivery initializes the firmware's own linked LUT image and
 * internal B: library. It has no SD startup dependency. The separate plugin
 * delivery still uses exactly this shared LUT implementation with SD storage.
 * No LUT/menu implementation is duplicated or original routine relocated.
 */
#include "gx9_lut_core.h"
#include "gx9_lut_ui.h"

u32 gx9_lut_firmware_entry(void *unused) {
    struct gx9_sd_plugin_api api;
    u32 i;
    (void)unused;
    for (i=0;i<sizeof(api)/4u;++i) ((u32 *)&api)[i]=0;
    api.abi=GX9_SD_PLUGIN_ABI;api.bytes=sizeof(api);
    api.firmware_profile=GX9_SD_PLUGIN_PROFILE_15;
    api.flags=GX9_SD_PLUGIN_NATIVE_SERVICES_ACTIVE|GX9_LUT_START_NO_SD;
    api.image_address=GX9_LUT_IMAGE_ADDRESS;api.image_bytes=GX9_LUT_IMAGE_BYTES;
    api.sync_code=(void *)0x0475a7c1u;
    api.workspace_address=0x0475b900u;api.workspace_bytes=64;
    ((gx9_sd_plugin_entry)(GX9_LUT_IMAGE_ADDRESS|1u))(&api);
    return 0;
}

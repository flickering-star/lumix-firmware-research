/* Baked-form DELIVERY glue. Initialize the firmware's own linked LUT image;
 * do not run an older SD LUT installer over it before this initializer.
 * The separate plugin delivery still uses exactly this shared LUT patch.
 * Mount preparation/release mirrors the fixed native-file loader. No LUT/menu
 * implementation is duplicated here and no original routine is relocated.
 */
#include "gx9_lut_core.h"
#include "gx9_lut_ui.h"

u32 gx9_lut_firmware_entry(void *unused) {
    struct gx9_sd_plugin_api api;
    u32 drive=0x18dcd3d8u,owned=0,media=0,i;
    (void)unused;
    if (((u32 (*)(u32))0x040ebc85u)(0)!=1u) goto initialize;
    if (((u32 (*)(u32,u32))0x04177b0fu)(drive,1u)) {
        ((u32 (*)(u32 *,u32,u32))0x04179d07u)(&drive,0,0);
        if (drive==0x18dcd3d8u) owned=drive;
        if (drive!=0x18dcd3d8u || ((u32 (*)(u32,u32))0x04177b0fu)(drive,1u)) goto initialize;
    }
    media=1;
initialize:
    for (i=0;i<sizeof(api)/4u;++i) ((u32 *)&api)[i]=0;
    api.abi=GX9_SD_PLUGIN_ABI;api.bytes=sizeof(api);
    api.firmware_profile=GX9_SD_PLUGIN_PROFILE_15;
    api.flags=GX9_SD_PLUGIN_NATIVE_SERVICES_ACTIVE|(media?0u:GX9_LUT_START_NO_SD);
    api.image_address=GX9_LUT_IMAGE_ADDRESS;api.image_bytes=GX9_LUT_IMAGE_BYTES;
    api.sync_code=(void *)0x0475a7c1u;
    api.workspace_address=0x0475b900u;api.workspace_bytes=64;
    ((gx9_sd_plugin_entry)(GX9_LUT_IMAGE_ADDRESS|1u))(&api);
    if (owned) ((u32 (*)(u32))0x04179e73u)(owned);
    return 0;
}

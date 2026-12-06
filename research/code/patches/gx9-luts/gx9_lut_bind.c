/* Bounded early-startup native drawing bindings. The builder supplies a fixed
 * immutable plan, computes its post-link branch words and CRC, and compares
 * every original source preimage. The full runtime preflight precedes writes.
 * This is not a live hot-patch API and accepts no caller-supplied destinations.
 * It remains uncalled until the full native menu integration gate is complete.
 */
#include "gx9_lut_bind.h"
#include "gx9_lut_calls.h"
#include "gx9_lut_setup.h"
#define INLINE static __attribute__((always_inline)) inline
INLINE u32 read_word(u32 address) {
    const volatile u16 *p=(void *)address;
    return (u32)p[0]|((u32)p[1]<<16);
}
int gx9_lut_bind_render(struct gx9_sd_plugin_api *api) {
    const struct gx9_lut_binding_header *header=&gx9_lut_render_binding_header;
    const struct gx9_lut_binding_word *records=gx9_lut_render_binding_words;
    const u8 *bytes=(const u8 *)records;
    u32 i,crc,value,address;
    if (!api || !api->sync_code || api->abi!=GX9_SD_PLUGIN_ABI || api->bytes!=sizeof(*api) ||
        api->firmware_profile!=GX9_SD_PLUGIN_PROFILE_15 ||
        !(api->flags&GX9_SD_PLUGIN_NATIVE_SERVICES_ACTIVE) ||
        api->image_address!=GX9_LUT_IMAGE_ADDRESS || api->image_bytes!=GX9_LUT_IMAGE_BYTES ||
        !((int (*)(void))GX9_LUT_READY_ENTRY)() ||
        header->magic!=GX9_LUT_BIND_MAGIC || header->profile!=GX9_SD_PLUGIN_PROFILE_15 ||
        !header->count || header->count>112u ||
        ((const struct gx9_lut_render_state *)GX9_LUT_RENDER_ADDRESS)->abi!=GX9_LUT_MAGIC ||
        ((const struct gx9_lut_render_state *)GX9_LUT_RENDER_ADDRESS)->prepared!=1u) return 15;
    crc=gx9_lut_crc32_update(0xffffffffu,bytes,header->count*sizeof(*records));
    if (~crc!=header->records_crc) return 15;
    for (i=0;i<header->count;++i) {
        address=records[i].address;
        if ((address&1u) || !records[i].after ||
            !((address>=0x03e80000u && address<=0x0556fffcu) ||
              (address>=0x05eb0000u && address<=0x05ed8d78u) ||
              (address>=0x07df0000u && address<=0x07e67c48u))) return 15;
        value=read_word(address);
        if (value!=records[i].before && value!=records[i].after) return 16;
    }
    if (gx9_lut_setup_prepare()) return 17;
    for (i=0;i<header->count;++i) {
        address=records[i].address;value=records[i].after;
        if (read_word(address)==value) continue;
        if (!(address&3u)) *(volatile u32 *)address=value;
        else {
            *(volatile u16 *)address=(u16)value;
            *(volatile u16 *)(address+2u)=(u16)(value>>16);
        }
        api->sync_code(api->cookie,(void *)address,4);
    }
    return 0;
}

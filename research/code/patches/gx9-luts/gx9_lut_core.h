#ifndef GX9_LUT_CORE_H
#define GX9_LUT_CORE_H
#include "gx9_sd_plugin.h"
#include "gx9_lut_layout.h"

#define GX9_LUT_MAGIC 0x314c3947u
#define GX9_LUT_PAYLOAD 2188u
/* Shared LUT entry hint only: baked delivery can initialize menus without a
 * mounted card. Returning SD plugins still receive the unchanged platform ABI.
 */
#define GX9_LUT_START_NO_SD 2u
/* Set by the SD LUT installer, never by the baked entry. The shared LUT code
 * keeps all custom selection, opacity and tuning persistence on SD. */
#define GX9_LUT_START_SD_ONLY 4u

/* Both delivery forms use one proposed canonical RAM reservation, separate
 * from generic SD-plugin staging. No settings record, boot code or allocator
 * is moved. Physical ownership/lifetime still needs qualification.
 * Three immutable payload slots use the shared lease/publication state. The
 * original per-request loader owns expanded output and channel staging; no
 * shared blended table is rewritten under an active native reader.
 */
struct gx9_lut_context {
    u32 magic,profile,generation,selected,library_crc,mask;
    /* Published Library text view. Snapshot.control is the sole active-slot
     * authority; the previous write-only active_buffer copy was redundant.
     */
    u32 library_files;
    u8 opacity[GX9_LUT_CELLS];
    u8 suspended,library_loaded;
    u32 cache_hits,cache_builds,error;
    u8 payload[3][GX9_LUT_PAYLOAD];
    u32 channel_epoch[2];
};
typedef char gx9_lut_context_layout_must_match[sizeof(struct gx9_lut_context)==6624u?1:-1];
typedef char gx9_lut_cells_complete_menu[GX9_LUT_CELLS+GX9_LUT_STOCK_STYLES==GX9_LUT_MENU_TOTAL?1:-1];
typedef char gx9_lut_context_must_fit_before_UI[
    sizeof(struct gx9_lut_context)<=GX9_LUT_UI_OFFSET-GX9_LUT_CONTEXT_OFFSET?1:-1];

int gx9_lut_payload_valid(const u8 *payload);
int gx9_lut_expand(u16 *pairs,const u8 *payload,u32 opacity);
u32 gx9_lut_native_hook(void *request);
u32 gx9_lut_crc32_update(u32 value,const u8 *bytes,u32 count);
#endif

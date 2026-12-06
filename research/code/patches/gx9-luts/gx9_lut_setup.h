#ifndef GX9_LUT_SETUP_H
#define GX9_LUT_SETUP_H
#include "gx9_lut_library_controller.h"

/* Same unused item ID as the working GM5 Setup entry. Original GX9's complete
 * 308-row descriptor catalog and32-entry Setup root contain no item182.
 * The original arrays, including Reset, stay at their original addresses.
 */
#define GX9_LUT_SETUP_ITEM 182u
#define GX9_LUT_SETUP_STOCK_ROWS 32u
#define GX9_LUT_SETUP_NATIVE_ROOT 0x05eb3610u
#define GX9_LUT_SETUP_NATIVE_DESCRIPTORS 0x04a089d4u
typedef char gx9_lut_setup_rows_fit[
    (GX9_LUT_SETUP_STOCK_ROWS+2u)*sizeof(struct gx9_lut_option)==GX9_LUT_SETUP_ROWS_BYTES?1:-1];

/* Called by the existing early binding installer AFTER its complete preflight,
 * before any native root points to the owned copy. No startup/settings API.
 */
int gx9_lut_setup_prepare(void);
/* Original renderer task: refresh native row availability, then delegate the
 * unchanged E8 handler. This is not a renderer release barrier or a UI event.
 */
void gx9_lut_setup_render(void *message);
/* Existing common descriptor adapter also supplies the active Photo Style
 * value catalog; native titles, help and all other item lookups stay native. */
u32 gx9_lut_setup_enter(void);
const void *gx9_lut_setup_descriptor(u32 item,const void *catalog);
void gx9_lut_setup_enter_entry(void);
void gx9_lut_setup_descriptor_entry(void);
#endif

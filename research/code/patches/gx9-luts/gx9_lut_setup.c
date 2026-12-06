/* Original GX9 Setup tree/descriptor/opener/painter first, working GM5's
 * appended Setup item second. No replacement native menu, descriptor catalog
 * relocation, Reset edit, copied routine body or settings record is added.
 */
#include "gx9_lut_setup.h"
#include "gx9_lut_render.h"
#define ROWS ((struct gx9_lut_option *)GX9_LUT_SETUP_ROWS_ADDRESS)
#define STOCK ((const struct gx9_lut_option *)GX9_LUT_SETUP_NATIVE_ROOT)
#define UI ((const struct gx9_lut_ui_state *)GX9_LUT_UI_ADDRESS)

static u32 enabled(void) {
    return gx9_lut_ready() && (UI->native_bindings_published&GX9_LUT_LIBRARY_BINDINGS_FLAG);
}
static void refresh(void) {
    /* Copy only the32 permanent stock rows. Never transiently copy their
     * sentinel over the new row while a native UI reader can see this array.
     * Stock IDs/children stay constant; original per-row availability is
     * refreshed through the same native aligned-copy service as native OSD.
     */
    ((void (*)(void *,const void *,u32))0x041b4d0cu)(ROWS,STOCK,
        GX9_LUT_SETUP_STOCK_ROWS*sizeof(*ROWS));
    ROWS[GX9_LUT_SETUP_STOCK_ROWS].state=enabled()?4u:1u;
}
int gx9_lut_setup_prepare(void) {
    u32 i;
    if (!gx9_lut_ready() || STOCK[GX9_LUT_SETUP_STOCK_ROWS].identifier!=0xffffu) return 1;
    for (i=0;i<GX9_LUT_SETUP_STOCK_ROWS;++i)
        if (STOCK[i].identifier==GX9_LUT_SETUP_ITEM || STOCK[i].identifier==0xffffu) return 1;
    /* The builder qualifies this unused part of the EXISTING resident RW
     * page. Runtime initialization occurs before native pointer publication.
     */
    ROWS[GX9_LUT_SETUP_STOCK_ROWS]=(struct gx9_lut_option){GX9_LUT_SETUP_ITEM,1,1,0};
    ROWS[GX9_LUT_SETUP_STOCK_ROWS+1u]=(struct gx9_lut_option){0xffffu,0,0,0};
    refresh();
    /* Full binding preflight has succeeded, but parent pointers still name
     * stock rows. Make the owned row available BEFORE publication: native
     * pre-draw builds visible indices before our paint-time refresh runs.
     */
    ROWS[GX9_LUT_SETUP_STOCK_ROWS].state=4u;
    return 0;
}
void gx9_lut_setup_render(void *message) {
    if (gx9_lut_ready() && ROWS[GX9_LUT_SETUP_STOCK_ROWS].identifier==GX9_LUT_SETUP_ITEM &&
        ROWS[GX9_LUT_SETUP_STOCK_ROWS+1u].identifier==0xffffu) refresh();
    ((void (*)(void *))0x04878c91u)(message);
}
u32 gx9_lut_setup_enter(void) {
    if (!enabled() || *(const volatile u16 *)0x0613b0e2u!=GX9_LUT_SETUP_ITEM ||
        *(const volatile u32 *)0x0613b0ecu!=(u32)ROWS) return 0;
    /* Original Setup dispatcher0426eb4a reads the selected IDENTIFIER from
     *0613b0e2; its callers dispatch on parent group2, not individual item IDs.
     * Keep its native busy refusal. Match only our appended row in our owned
     * root; a native/hidden stock use of182 must retain its original action.
     * This is the GM5 Setup interception, not the recording-option opener.
     */
    if (!((u32 (*)(void))0x0413f8bfu)()) gx9_lut_library_open();
    return 1;
}
/* Native32-byte schema, with the existing no-value descriptor and original
 * text formatter. Only the new key/title/help resources differ from the
 * original Version Display action template. All stock lookups stay native.
 */
static const u32 descriptor[8]={GX9_LUT_SETUP_ITEM,0x049f4d74u,0x0002ffffu,
    0x049fc1a0u,0x0004f240u,0x049fc1a0u,0x0004f240u,0x049fc1a0u};

/* The main-menu Photo Style row uses a DIFFERENT24-byte value catalog from
 * the Quick Menu's8-byte widget descriptor. Its common32-byte descriptor
 * lookup is already bound for the Library item. Reuse that owned dispatcher,
 * original title/help, two native formatting modes and palette pointers.
 * The original Standard value and every virtual LUT value select the small
 * LUT mark while a LUT is active. Native styles keep their complete catalog.
 * 13f8 is the same empty secondary caption as the original Standard entry.
 */
#define LUT_MENU_VALUE(id) {((id)|((GX9_LUT_ICON_FIRST+1u)<<16)),2u,0x049fc1a0u, \
    0x13f80000u,4u,0x049fc1a0u}
static const u32 lut_style_values[][6]={
    LUT_MENU_VALUE(0u),
    LUT_MENU_VALUE(GX9_LUT_UI_FIRST+0u),LUT_MENU_VALUE(GX9_LUT_UI_FIRST+1u),
    LUT_MENU_VALUE(GX9_LUT_UI_FIRST+2u),LUT_MENU_VALUE(GX9_LUT_UI_FIRST+3u),
    LUT_MENU_VALUE(GX9_LUT_UI_FIRST+4u),LUT_MENU_VALUE(GX9_LUT_UI_FIRST+5u),
    LUT_MENU_VALUE(GX9_LUT_UI_FIRST+6u),LUT_MENU_VALUE(GX9_LUT_UI_FIRST+7u),
    LUT_MENU_VALUE(GX9_LUT_UI_FIRST+8u),LUT_MENU_VALUE(GX9_LUT_UI_FIRST+9u),
    {0xffffu,0,0,0,0,0}
};
#undef LUT_MENU_VALUE
static const u32 lut_style_descriptor[8]={50u,(u32)lut_style_values,0x0002ffffu,
    0x049fc1a0u,0x000402ccu,0x049fc1a0u,0x0004039fu,0x049fc1a0u};
const void *gx9_lut_setup_descriptor(u32 item,const void *catalog) {
    u32 cell;
    if ((u32)catalog!=GX9_LUT_SETUP_NATIVE_DESCRIPTORS || !enabled()) return (void *)0;
    if (item==GX9_LUT_SETUP_ITEM) return descriptor;
    cell=gx9_lut_selected_cell();
    if (item==50u && cell && cell<=GX9_LUT_CELLS &&
        (((const struct gx9_lut_context *)GX9_LUT_CONTEXT_ADDRESS)->mask&(1u<<(cell-1u))) &&
        !*(const volatile u8 *)(0x07fd3ca0u+0x4c8u)) return lut_style_descriptor;
    return (void *)0;
}

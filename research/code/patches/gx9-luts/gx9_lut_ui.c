/* Shared GX9 1.5 menu-state preparation. The owner's eleven stock choices plus
 *ten LUTs make21 choices for7 columns by3 rows. The twelfth internal record
 * (ID14) is disabled by the original initializer's constant-false feature gate.
 * All original native option arrays retain their layout. Six adjustment
 * rows and11 numeric values are retained. No native setting record is enlarged
 * or relocated. Native root publication/drawing/events remain a separate gate;
 * preparing these arrays does NOT expose unbound selectable values.
 */
#include "gx9_lut_ui.h"
#include "gx9_lut_style_session.h"

int gx9_lut_ready(void) {
    const struct gx9_lut_context *c=(void *)GX9_LUT_CONTEXT_ADDRESS;
    const struct gx9_lut_ui_state *ui=(void *)GX9_LUT_UI_ADDRESS;
    return c->magic==GX9_LUT_MAGIC && c->profile==GX9_SD_PLUGIN_PROFILE_15 && ui->prepared==1u;
}

u32 gx9_lut_ui_cell(u32 style) {
    return style>=GX9_LUT_UI_FIRST && style<GX9_LUT_UI_FIRST+10u?style-GX9_LUT_UI_FIRST+1u:0;
}
u32 gx9_lut_ui_style(u32 cell) {
    return cell && cell<=10u?GX9_LUT_UI_FIRST+cell-1u:0xffffu;
}
u32 gx9_lut_ui_opacity_tick(u32 cell) {
    const struct gx9_lut_context *c=(void *)GX9_LUT_CONTEXT_ADDRESS;
    if (!cell || cell>10u || c->magic!=GX9_LUT_MAGIC || !(c->mask&(1u<<(cell-1u)))) return 10u;
    return ((u32)c->opacity[cell-1u]+5u)/10u;
}

int gx9_lut_ui_prepare(void) {
    const struct gx9_lut_context *c=(void *)GX9_LUT_CONTEXT_ADDRESS;
    struct gx9_lut_ui_state *ui=(void *)GX9_LUT_UI_ADDRESS;
    struct gx9_lut_snapshot_state *snapshot=(void *)GX9_LUT_SNAPSHOT_ADDRESS;
    const struct gx9_lut_option *styles=(void *)0x05eb2a90u;
    const struct gx9_lut_option *parameters=(void *)0x05eb2af8u;
    u32 i;
    if (c->magic!=GX9_LUT_MAGIC || c->profile!=GX9_SD_PLUGIN_PROFILE_15 ||
        styles[12].identifier!=0xffffu || parameters[6].identifier!=0xffffu ||
        styles[11].identifier!=14u) return 1;
    ui->prepared=0;ui->native_bindings_published=0;
    GX9_LUT_STYLE_SESSION->valid=0;
    for (i=0;i<GX9_LUT_STOCK_STYLES;++i) ui->styles[i]=styles[i];
    for (i=0;i<GX9_LUT_CELLS;++i) {
        ui->styles[GX9_LUT_STOCK_STYLES+i].identifier=(u16)(GX9_LUT_UI_FIRST+i);
        ui->styles[GX9_LUT_STOCK_STYLES+i].state=(c->mask&(1u<<i))?styles[0].state:1u;
        ui->styles[GX9_LUT_STOCK_STYLES+i].flags=1;ui->styles[GX9_LUT_STOCK_STYLES+i].child=0;
        if (!ui->names[i][0]) {
            ui->names[i][0]='L';ui->names[i][1]='U';ui->names[i][2]='T';ui->names[i][3]=' ';
            ui->names[i][4]=(u16)('0'+(i+1u<10u?i+1u:(i+1u)/10u));
            ui->names[i][5]=i+1u<10u?0:(u16)('0'+(i+1u)%10u);ui->names[i][6]=0;
        }
    }
    ui->styles[GX9_LUT_MENU_TOTAL]=styles[GX9_LUT_NATIVE_STYLE_ROWS];
    for (i=0;i<GX9_LUT_OPACITY_ROW;++i) ui->parameters[i]=parameters[i];
    /* Native Down starts its wrapped search AFTER identifier6, the final
     * Grain row. Keep that native last-row contract in our owned list too;
     * appending Opacity after it made Down enter Opacity instead of row0.
     */
    ui->parameters[GX9_LUT_GRAIN_ROW]=parameters[5];
    ui->parameters[GX9_LUT_OPACITY_ROW].identifier=GX9_LUT_OPACITY_PARAMETER;
    ui->parameters[GX9_LUT_OPACITY_ROW].state=c->selected?parameters[0].state:1u;
    ui->parameters[GX9_LUT_OPACITY_ROW].flags=1;
    ui->parameters[GX9_LUT_OPACITY_ROW].child=0;
    ui->parameters[7]=parameters[6];
    ui->opacity_caption[0]='O';ui->opacity_caption[1]='p';ui->opacity_caption[2]='a';
    ui->opacity_caption[3]='c';ui->opacity_caption[4]='i';ui->opacity_caption[5]='t';
    ui->opacity_caption[6]='y';ui->opacity_caption[7]=0;
    ui->abi=GX9_LUT_MAGIC;
    for (i=0;i<3u;++i) {
        snapshot->leases[i]=0;snapshot->generation[i]=0;snapshot->cell[i]=0;snapshot->opacity[i]=0;
    }
    snapshot->writer_gate=0;
    snapshot->generation[0]=c->generation;snapshot->cell[0]=c->selected;
    snapshot->opacity[0]=c->selected?c->opacity[c->selected-1u]:0u;
    __atomic_store_n(&snapshot->control,4u,__ATOMIC_RELEASE);
    __asm__ volatile("dmb sy" ::: "memory");ui->prepared=1;
    return 0;
}

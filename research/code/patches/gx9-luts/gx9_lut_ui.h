#ifndef GX9_LUT_UI_H
#define GX9_LUT_UI_H
#include "gx9_lut_core.h"
#include "gx9_lut_snapshot.h"
#define GX9_LUT_UI_FIRST 32u
#define GX9_LUT_OPACITY_PARAMETER 32u
#define GX9_LUT_OPACITY_ROW 5u
#define GX9_LUT_GRAIN_ROW 6u
struct gx9_lut_option {u16 identifier;u8 state,flags;u32 child;};
struct gx9_lut_ui_state {
    struct gx9_lut_option styles[GX9_LUT_MENU_TOTAL+1u];
    struct gx9_lut_option parameters[8];
    u16 names[GX9_LUT_CELLS][16];
    u16 opacity_caption[8];
    u32 abi,prepared,native_bindings_published,settings_enabled;
};
typedef char gx9_lut_ui_layout_must_match[sizeof(struct gx9_lut_ui_state)==592u?1:-1];
typedef char gx9_lut_menu_count_must_match[
    GX9_LUT_STOCK_STYLES+GX9_LUT_CELLS==GX9_LUT_MENU_TOTAL &&
    GX9_LUT_MENU_COLUMNS==7u && GX9_LUT_MENU_ROWS==3u &&
    GX9_LUT_MENU_COLUMNS*GX9_LUT_MENU_ROWS==GX9_LUT_MENU_TOTAL?1:-1];
typedef char gx9_lut_ui_must_fit_before_snapshot[
    sizeof(struct gx9_lut_ui_state)<=GX9_LUT_SNAPSHOT_ADDRESS-GX9_LUT_UI_ADDRESS?1:-1];
int gx9_lut_ui_prepare(void);
int gx9_lut_ready(void);
u32 gx9_lut_selected_cell(void);
u32 gx9_lut_ui_cell(u32 style);
u32 gx9_lut_ui_style(u32 cell);
u32 gx9_lut_ui_opacity_tick(u32 cell);
/* Read staging occupies separate cache lines after the maximum2KiB transfer.
 * Its metadata is committed only after full file/record CRC checks and close.
 * The single nonblocking writer gate protects this I/O area too.
 */
struct gx9_lut_pending {
    u32 selected,generation,mask,library_crc;
    u8 opacity[GX9_LUT_CELLS],reserved[2],names[GX9_LUT_CELLS][16];
};
#define GX9_LUT_PENDING_ADDRESS (GX9_LUT_IO_ADDRESS+2048u)
typedef char gx9_lut_pending_must_fit_IO[sizeof(struct gx9_lut_pending)<=GX9_LUT_IO_BYTES-2048u?1:-1];
int gx9_lut_read_cell(u32 cell,u32 buffer);
void gx9_lut_commit_library(void);
int gx9_lut_select(u32 cell);
int gx9_lut_set_opacity(u32 percent);
int gx9_lut_menu_commit(u32 style,u32 alternate);
u32 gx9_lut_menu_current(u32 native_style);
u32 gx9_lut_menu_value_current(u32 native_style,const volatile u16 *value);
const u16 *gx9_lut_menu_label(u32 style);
int gx9_lut_menu_opacity(u32 tick);
void gx9_lut_menu_options(u32 mode);
void gx9_lut_menu_parameters(u32 mode,u32 style);
u32 gx9_lut_menu_parameter_value(u32 parameter);
int gx9_lut_menu_parameter_commit(u32 style,u32 parameter,u32 value);
int gx9_lut_menu_parameter_action(u32 action,u32 supplied);
int gx9_lut_menu_step(u32 direction);
u32 gx9_lut_menu_quick_model(u32 style);
int gx9_lut_menu_opacity_step(u32 forward);
u32 gx9_lut_menu_next(const struct gx9_lut_option *options,u32 current,u32 step,u32 wrap);
u32 gx9_lut_menu_previous(const struct gx9_lut_option *options,u32 current,u32 step,u32 wrap);
u32 gx9_lut_menu_begin(u32 menu,u32 current,const struct gx9_lut_option *root);
int gx9_lut_menu_parameter_touch(u32 event,const void *packet);
#endif

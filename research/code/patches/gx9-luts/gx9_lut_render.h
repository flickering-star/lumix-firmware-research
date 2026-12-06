#ifndef GX9_LUT_RENDER_H
#define GX9_LUT_RENDER_H
#include "gx9_lut_ui.h"
#define GX9_LUT_RESOURCE_FIRST 0xf100u
#define GX9_LUT_RESOURCE_COUNT (GX9_LUT_CELLS+12u)
#define GX9_LUT_OPACITY_PROPERTY 511u
#define GX9_LUT_ICON_FIRST 0xf180u
#define GX9_LUT_ICON_COUNT 2u
struct gx9_lut_caption {u16 value,resource;};
extern const u32 gx9_lut_style_caption_tables[6];
struct gx9_lut_parameter_caption {u16 parameter,resource;u8 mode,reserved;u16 event;};
extern const struct gx9_lut_parameter_caption gx9_lut_parameter_captions[9];
struct gx9_lut_render_state {
    struct gx9_lut_caption percentages[12];
    u16 percentage_names[11][5];
    u32 current_option[2];
    u32 abi,prepared;
};
typedef char gx9_lut_render_layout_must_match[sizeof(struct gx9_lut_render_state)==176u?1:-1];
typedef char gx9_lut_render_must_follow_snapshot[
    GX9_LUT_RENDER_ADDRESS>=GX9_LUT_SNAPSHOT_ADDRESS+sizeof(struct gx9_lut_snapshot_state)?1:-1];
typedef char gx9_lut_render_must_fit_before_IO[
    sizeof(struct gx9_lut_render_state)<=GX9_LUT_IO_ADDRESS-GX9_LUT_RENDER_ADDRESS?1:-1];
int gx9_lut_render_prepare(void);
u32 gx9_lut_render_property(u32 property);
u32 gx9_lut_render_is_text(u32 resource);
const u16 *gx9_lut_render_text(u32 resource);
u32 gx9_lut_render_resource_ready(u32 resource);
const u16 *gx9_lut_render_custom_text(u32 resource);
u32 gx9_lut_render_caption_resource(u32 value,u32 table,u32 return_address);
u32 gx9_lut_render_dual_caption_resource(u32 value,u32 table,u32 variant);
u32 gx9_lut_icon_variant(u32 resource,u32 variant);
u32 gx9_lut_icon_height_variant(u32 resource,u32 variant);
const void *gx9_lut_icon_descriptor(u32 image,u32 mode);
u32 gx9_lut_label_width(u32 resource,u32 mode);
u32 gx9_lut_label_paint(u32 x,u32 y,u32 resource,u32 mode,
    u32 family,u32 state,u32 layer);
u32 gx9_lut_render_parameter_value(u32 parameter);
void gx9_lut_render_parameter_arguments(u32 *registers);
void gx9_lut_render_grid_arguments(u32 *registers);
const u32 *gx9_lut_render_option_descriptor(const u16 *widget,u32 state);
const u32 *gx9_lut_native_option_descriptor(const u16 *widget,u32 state);
#endif

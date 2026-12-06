#ifndef GX9_LUT_BIND_H
#define GX9_LUT_BIND_H
#include "gx9_lut_render.h"
#define GX9_LUT_BIND_MAGIC 0x31423947u
struct gx9_lut_binding_header {u32 magic,profile,count,records_crc;};
struct gx9_lut_binding_word {u32 address,before,after;};
extern const struct gx9_lut_binding_header gx9_lut_render_binding_header;
extern const struct gx9_lut_binding_word gx9_lut_render_binding_words[];
int gx9_lut_bind_render(struct gx9_sd_plugin_api *api);
#endif

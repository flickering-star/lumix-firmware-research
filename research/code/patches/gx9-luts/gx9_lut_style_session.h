#ifndef GX9_LUT_STYLE_SESSION_H
#define GX9_LUT_STYLE_SESSION_H
#include "gx9_lut_settings.h"

struct gx9_lut_style_session {
    struct gx9_lut_settings_record saved;
    u32 valid;
};
#define GX9_LUT_STYLE_SESSION ((struct gx9_lut_style_session *)GX9_LUT_STYLE_SESSION_ADDRESS)
typedef char gx9_lut_style_session_size[
    sizeof(struct gx9_lut_style_session)==GX9_LUT_STYLE_SESSION_BYTES?1:-1];
typedef char gx9_lut_style_session_fits_gap[
    GX9_LUT_STYLE_SESSION_OFFSET>=GX9_LUT_RENDER_OFFSET+176u &&
    GX9_LUT_STYLE_SESSION_OFFSET+GX9_LUT_STYLE_SESSION_BYTES<=GX9_LUT_IO_OFFSET?1:-1];
void gx9_lut_style_session_begin(void);
void gx9_lut_style_session_cancel(void);
void gx9_lut_style_session_finish(void);
void gx9_lut_style_session_discard(void);
int gx9_lut_style_session_active(void);
#endif

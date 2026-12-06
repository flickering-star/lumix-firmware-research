#ifndef GX9_LUT_LIBRARY_TOUCH_H
#define GX9_LUT_LIBRARY_TOUCH_H
#include "gx9_lut_library.h"

/* Replaces the controller's old two-row parent table, at the same address
 * and size. The native shared-list opener owns the actual target table.
 */
struct gx9_lut_library_touch_state {
    u32 saved_children[2],rows,active;
};
void gx9_lut_library_touch_bind(struct gx9_lut_library_touch_state *state,
    u32 menu,u32 selected,const struct gx9_lut_option *rows);
void gx9_lut_library_touch_restore(struct gx9_lut_library_touch_state *state);
u32 gx9_lut_library_touch_result(u32 phase,const void *packet,u32 count);
#endif

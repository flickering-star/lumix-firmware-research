#ifndef GX9_LUT_CALLS_H
#define GX9_LUT_CALLS_H
#include "gx9_lut_render.h"
#include "gx9_lut_settings.h"

/* Same original 1.5 APIs, resolved as named Thumb imports by the linked build.
 * Isolated compilation retains its existing numeric-call form.
 */
#ifdef GX9_LUT_LINKED_BUILD
void gx9_lut_original_style_options(u32 mode);
void gx9_lut_original_style_parameters(u32 mode,u32 style);
void gx9_lut_original_menu_begin(u32 menu,u32 current,const struct gx9_lut_option *root);
u32 gx9_lut_original_style_quick_model(u32 style);
u32 gx9_lut_original_style_parameter_value(u32 parameter);
void gx9_lut_original_style_apply(u32 style,u32 alternate);
void gx9_lut_original_style_parameter_apply(u32 style,u32 parameter,u32 value);
u32 gx9_lut_original_menu_child_get(const void *root,u32 selected);
u32 gx9_lut_original_menu_next(const struct gx9_lut_option *root,u32 current,u32 step,u32 wrap);
u32 gx9_lut_original_menu_previous(const struct gx9_lut_option *root,u32 current,u32 step,u32 wrap);
u32 gx9_lut_original_resource_width(u32 resource,u32 mode);
#else
#define gx9_lut_original_style_options ((void (*)(u32))0x04132181u)
#define gx9_lut_original_style_parameters ((void (*)(u32,u32))0x04132229u)
#define gx9_lut_original_menu_begin ((void (*)(u32,u32,const struct gx9_lut_option *))0x0414db9du)
#define gx9_lut_original_style_quick_model ((u32 (*)(u32))0x042dc7dfu)
#define gx9_lut_original_style_parameter_value ((u32 (*)(u32))0x0427f305u)
#define gx9_lut_original_style_apply ((void (*)(u32,u32))0x0427f271u)
#define gx9_lut_original_style_parameter_apply ((void (*)(u32,u32,u32))0x0427f37fu)
#define gx9_lut_original_menu_child_get ((u32 (*)(const void *,u32))0x0413c7f3u)
#define gx9_lut_original_menu_next ((u32 (*)(const struct gx9_lut_option *,u32,u32,u32))0x0413c9a5u)
#define gx9_lut_original_menu_previous ((u32 (*)(const struct gx9_lut_option *,u32,u32,u32))0x0413ca3bu)
#define gx9_lut_original_resource_width ((u32 (*)(u32,u32))0x048d2e67u)
#endif

/* The linked common image resolves these through ordinary ARM ELF symbols.
 * Existing isolated compile probes can still supply exact numeric bindings.
 * This changes only authored code organization, never native settings layout.
 */
#ifndef GX9_LUT_READY_ENTRY
#define GX9_LUT_READY_ENTRY ((u32)gx9_lut_ready)
#endif
#ifndef GX9_LUT_VALID_ENTRY
#define GX9_LUT_VALID_ENTRY ((u32)gx9_lut_payload_valid)
#endif
#ifndef GX9_LUT_EXPAND_ENTRY
#define GX9_LUT_EXPAND_ENTRY ((u32)gx9_lut_expand)
#endif
#ifndef GX9_LUT_READ_ENTRY
#define GX9_LUT_READ_ENTRY ((u32)gx9_lut_read_cell)
#endif
#ifndef GX9_LUT_UI_PREPARE_ENTRY
#define GX9_LUT_UI_PREPARE_ENTRY ((u32)gx9_lut_ui_prepare)
#endif
#ifndef GX9_LUT_RENDER_PREPARE_ENTRY
#define GX9_LUT_RENDER_PREPARE_ENTRY ((u32)gx9_lut_render_prepare)
#endif
#ifndef GX9_LUT_SELECT_ENTRY
#define GX9_LUT_SELECT_ENTRY ((u32)gx9_lut_select)
#endif
#ifndef GX9_LUT_SET_OPACITY_ENTRY
#define GX9_LUT_SET_OPACITY_ENTRY ((u32)gx9_lut_set_opacity)
#endif
#ifndef GX9_LUT_SNAPSHOT_ACQUIRE_ENTRY
#define GX9_LUT_SNAPSHOT_ACQUIRE_ENTRY ((u32)gx9_lut_snapshot_acquire)
#endif
#ifndef GX9_LUT_SNAPSHOT_RELEASE_ENTRY
#define GX9_LUT_SNAPSHOT_RELEASE_ENTRY ((u32)gx9_lut_snapshot_release)
#endif
#ifndef GX9_LUT_SNAPSHOT_BEGIN_ENTRY
#define GX9_LUT_SNAPSHOT_BEGIN_ENTRY ((u32)gx9_lut_snapshot_begin)
#endif
#ifndef GX9_LUT_SNAPSHOT_COMMIT_ENTRY
#define GX9_LUT_SNAPSHOT_COMMIT_ENTRY ((u32)gx9_lut_snapshot_commit)
#endif
#ifndef GX9_LUT_SNAPSHOT_ABORT_ENTRY
#define GX9_LUT_SNAPSHOT_ABORT_ENTRY ((u32)gx9_lut_snapshot_abort)
#endif
#ifndef GX9_LUT_CALL_BEFORE
#define GX9_LUT_CALL_BEFORE 0xfb37f7ffu
#endif
#ifndef GX9_LUT_CALL_AFTER
static __attribute__((always_inline)) inline u32 gx9_lut_frame_branch_word(void) {
    u32 delta=(((u32)gx9_lut_native_hook)&~1u)-0x0403f31eu-4u;
    u32 s=(delta>>24)&1u,j1=1u^s^((delta>>23)&1u),j2=1u^s^((delta>>22)&1u);
    return (0xf000u|(s<<10)|((delta>>12)&1023u)) |
        ((0xd000u|(j1<<13)|(j2<<11)|((delta>>1)&2047u))<<16);
}
#define GX9_LUT_CALL_AFTER gx9_lut_frame_branch_word()
#endif
#endif

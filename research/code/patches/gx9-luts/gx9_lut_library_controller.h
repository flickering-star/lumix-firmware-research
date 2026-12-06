#ifndef GX9_LUT_LIBRARY_CONTROLLER_H
#define GX9_LUT_LIBRARY_CONTROLLER_H
#include "gx9_lut_library.h"

#define GX9_LUT_LIBRARY_MENU_CELLS 0x10e0u
#define GX9_LUT_LIBRARY_MENU_FILES 0x10e1u
#define GX9_LUT_LIBRARY_BINDINGS_FLAG 2u
#define GX9_LUT_LIBRARY_STATIC_RESOURCE_FIRST 0xf240u
#define GX9_LUT_LIBRARY_STATIC_RESOURCES 9u

enum gx9_lut_library_operation {
    GX9_LUT_LIBRARY_NO_REQUEST, GX9_LUT_LIBRARY_LIST_REQUEST,
    GX9_LUT_LIBRARY_LOAD_REQUEST,
    GX9_LUT_LIBRARY_REFRESH_REQUEST=4, GX9_LUT_LIBRARY_CLEAR_REQUEST=5
};
struct gx9_lut_library_request {u32 operation,cell,file;};
struct gx9_lut_draw_callback {u16 identifier,reserved;u32 callback,metadata;};

/* UI task only: enter explicitly, retain the parent menu, and leave through
 * the original route/MenuID/model interfaces. No scan, allocation, LUT apply
 * or persistence runs in these handlers. The Library binding bit remains
 * clear until its entry, backend and render-completion callers are bound.
 */
/* Early-startup owner only, before native Library callbacks are published.
 * Never reuse controller/worker pointers retained from an earlier boot.
 */
void gx9_lut_library_prepare(void);
void gx9_lut_library_retry(void);
int gx9_lut_library_open(void);
int gx9_lut_library_close(void);
void gx9_lut_library_update(void);
/* Original UI task's B4 renderer acknowledgement, before its timer phase.
 * Delegates the stock handler first and accepts only a completed full draw
 * that no longer references the retired file view. It never frees image RAM.
 */
void gx9_lut_library_draw_ack(const u32 *message);
u32 gx9_lut_library_files_visible(void);
u32 gx9_lut_library_request_pending(void);
void gx9_lut_library_event(u32 event,u32 value,u32 packet);
void gx9_lut_library_lifecycle(u32 notification);
void gx9_lut_library_draw_cells(void);
void gx9_lut_library_draw_files(void);
const struct gx9_lut_draw_callback *gx9_lut_library_find_draw(
    const struct gx9_lut_draw_callback *table,u32 identifier,u32 limit);
/* Extend the original list classifier only for our enabled MenuIDs. Native
 * pre-draw code then derives selection/page indices through its own helpers.
 */
u32 gx9_lut_library_is_list(u32 identifier);
const u16 *gx9_lut_library_static_text(u32 resource);

/* A serialized job owner claims one request before native submission. The
 * actual worker retains every returned
 * file view until the UI owner explicitly retires/releases it. Completion
 * only publishes a result; it must not call native menu/drawing APIs.
 */
int gx9_lut_library_take_request(struct gx9_lut_library_request *request);
int gx9_lut_library_complete_request(u32 status,struct gx9_lut_library_files *files);
u32 gx9_lut_library_cancelled(void);

/* UI completion owner only, AFTER native drawing has stopped referencing
 * the retired view. This API does not establish quiescence or free memory.
 * Never call it just because close(), a menu switch or a pointer clear ran.
 * An in-flight worker also prevents releasing the view.
 */
int gx9_lut_library_release_view(struct gx9_lut_library_files **released);
#endif

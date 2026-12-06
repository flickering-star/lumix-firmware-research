#ifndef GX9_LUT_LIBRARY_H
#define GX9_LUT_LIBRARY_H
#include "gx9_lut_directory.h"
#include "gx9_lut_ui.h"

#define GX9_LUT_LIBRARY_FILE_RESOURCE_FIRST 0xf200u
#define GX9_LUT_LIBRARY_NAME_UNITS 64u
/* Original Language/shared-list descriptors have a24-byte stride, not the
 * four-byte pairs used by other camera menus. Preserve its native kind0
 * template and auxiliary data pointer; only key/resource vary per Library row.
 */
struct gx9_lut_list_caption {
    u16 value,resource;
    u32 native_flags,native_auxiliary,kind,argument0,argument1;
};
typedef char gx9_lut_list_caption_size[sizeof(struct gx9_lut_list_caption)==24u?1:-1];
/* Native rows and list descriptors, followed by native-format UTF16 captions.
 * This is temporary caller-owned storage, not a new fixed RAM reservation.
 */
struct gx9_lut_library_files {
    u32 count,native_status;
    struct gx9_lut_option rows[GX9_LUT_DIRECTORY_CAPACITY+1u];
    struct gx9_lut_list_caption captions[GX9_LUT_DIRECTORY_CAPACITY+1u];
    u16 names[GX9_LUT_DIRECTORY_CAPACITY][GX9_LUT_LIBRARY_NAME_UNITS];
};
typedef char gx9_lut_library_files_size[sizeof(struct gx9_lut_library_files)==10280u?1:-1];
extern const struct gx9_lut_option gx9_lut_library_cells[GX9_LUT_CELLS+1u];
extern const struct gx9_lut_list_caption gx9_lut_library_cell_captions[GX9_LUT_CELLS+1u];

/* Worker-side preparation AFTER a successful native query and cursor close.
 * Both inputs must remain exclusively owned/stable until this returns. Never
 * rebuild or release a previously displayed list before native UI/render
 * quiescence. Like the GM5 controller, a retired list keeps captions alive.
 * The late selectable Library entry is linked but unapplied. Controller
 * publication and conditional native ACK retirement are implemented; physical
 * lifetime and inactive stale-root retirement remain unfinished.
 * A zero-count result needs an information dialog, not an empty native list.
 */
int gx9_lut_library_files_prepare(const struct gx9_lut_directory *directory,
    struct gx9_lut_library_files *files);
const u16 *gx9_lut_library_file_text(const struct gx9_lut_library_files *files,u32 resource);
/* Publish one immutable view before binding its native screen/root. Never
 * swap a live view. Retain its entire allocation while native drawing may
 * reference it. Only the UI completion path may unpublish after quiescence;
 * clearing the pointer does not itself establish quiescence or free memory.
 */
int gx9_lut_library_publish_files(const struct gx9_lut_library_files *files);
int gx9_lut_library_unpublish_files(const struct gx9_lut_library_files *files);
const u16 *gx9_lut_library_published_text(u32 resource);
#endif

/* Bridge dynamic Library captions into the EXISTING native text hooks.
 * The UI caller owns storage and renderer quiescence, as in the working GM5
 * controller. No allocation/free, native-code patch, new painter or boot work.
 * The Library controller publishes before binding the file screen; its
 * selectable entry remains disabled until the complete backend is ready.
 */
#include "gx9_lut_library_controller.h"
#define CONTEXT ((struct gx9_lut_context *)GX9_LUT_CONTEXT_ADDRESS)

int gx9_lut_library_publish_files(const struct gx9_lut_library_files *files) {
    u32 expected=0,count;
    if (!files || ((u32)files&3u) || !gx9_lut_ready() ||
        !((const struct gx9_lut_ui_state *)GX9_LUT_UI_ADDRESS)->native_bindings_published) return 1;
    count=__atomic_load_n(&files->count,__ATOMIC_ACQUIRE);
    if (!count || count>GX9_LUT_DIRECTORY_CAPACITY || files->native_status ||
        files->rows[count].identifier!=0xffffu) return 1;
    if (!__atomic_compare_exchange_n(&CONTEXT->library_files,&expected,(u32)files,0,
        __ATOMIC_RELEASE,__ATOMIC_RELAXED)) return 2;
    return 0;
}

int gx9_lut_library_unpublish_files(const struct gx9_lut_library_files *files) {
    u32 expected=(u32)files;
    if (!files || !gx9_lut_ready()) return 1;
    return __atomic_compare_exchange_n(&CONTEXT->library_files,&expected,0u,0,
        __ATOMIC_RELEASE,__ATOMIC_RELAXED)?0:2;
}

const u16 *gx9_lut_library_published_text(u32 resource) {
    if (resource==0x5au || resource-GX9_LUT_LIBRARY_STATIC_RESOURCE_FIRST<GX9_LUT_LIBRARY_STATIC_RESOURCES)
        return gx9_lut_library_static_text(resource);
    /* Retiring a screen forbids NEW heap-backed caption requests. Existing
     * native reads retain the view until the qualified full-frame reply.
     */
    if (!gx9_lut_library_files_visible()) return (void *)0;
    const struct gx9_lut_library_files *files=(const void *)
        __atomic_load_n(&CONTEXT->library_files,__ATOMIC_ACQUIRE);
    return gx9_lut_library_file_text(files,resource);
}

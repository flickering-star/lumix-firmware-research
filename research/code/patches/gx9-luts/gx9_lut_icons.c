/* Native GX9 vector drawing and GM5's working LUT mark. Three local lookup
 * calls recognize two owned resources. Original variant/table bodies and
 * every native resource remain in place; no GUI table/cache is cloned.
 */
#include "gx9_lut_render.h"
extern const u8 gx9_lut_icon_large[],gx9_lut_icon_small[];
extern u32 gx9_lut_original_icon_variant(u32 resource,u32 variant);
extern const void *gx9_lut_original_image_descriptor(u32 image,u32 mode);

u32 gx9_lut_icon_variant(u32 resource,u32 variant) {
    u32 index=resource-GX9_LUT_ICON_FIRST;
    return index<GX9_LUT_ICON_COUNT?0x10000u+index:
        gx9_lut_original_icon_variant(resource,variant);
}
const void *gx9_lut_icon_descriptor(u32 image,u32 mode) {
    if (image==0x10000u) return gx9_lut_icon_large;
    if (image==0x10001u) return gx9_lut_icon_small;
    return gx9_lut_original_image_descriptor(image,mode);
}
u32 gx9_lut_icon_height_variant(u32 resource,u32 variant) {
    /* Native height first validates an internal image index in32..8332.
     * For an owned icon,32 admits its unchanged descriptor/height path. The
     * later descriptor call still receives the ORIGINAL resource and obtains
     * the owned vector. No stock image index is redefined or returned to draw.
     */
    if (resource-GX9_LUT_ICON_FIRST<GX9_LUT_ICON_COUNT) return 32u;
    return gx9_lut_original_icon_variant(resource,variant);
}

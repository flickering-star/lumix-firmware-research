/* Reviewed source translation of the two original GM5 HD-source converters.
 * 7bd7faee..7bd7fba7 and7bd7fba7..7bd7fc60;185 bytes each.
 * ROM7be2e1c4 contains the original pairs3:2,16:9,1:1.
 * Positive65:24 matches none, so BOTH choose0100 (4:3). This C documents
 * that native behavior; the scoped authored adapter fixes it separately.
 * No camera execution or physical-display equivalence is claimed.
 */
#include "gm5_native_hd_source.h"

static uint32_t native_class(struct gm5_hd_source_ratio r)
{
    if ((uint32_t)r.numerator * 2u == (uint32_t)r.denominator * 3u)
        return 0x0200u;
    if ((uint32_t)r.numerator * 9u == (uint32_t)r.denominator * 16u)
        return 0x0300u;
    if (r.numerator == r.denominator)
        return 0x0400u;
    return 0x0100u;
}

void gm5_native_hd_source_large(struct gm5_hd_source_ratio ratio,
    uint16_t output[2], gm5_native_pixel_dimensions dimensions, void *context)
{
    uint32_t result[2];
    dimensions(context, native_class(ratio) | UINT32_C(0x80000000), result);
    output[0] = (uint16_t)result[0];
    output[1] = (uint16_t)result[1];
}

void gm5_native_hd_source_small(struct gm5_hd_source_ratio ratio,
    uint16_t output[2], gm5_native_pixel_dimensions dimensions, void *context)
{
    uint32_t result[2];
    dimensions(context, native_class(ratio) | UINT32_C(0x40000000), result);
    output[0] = (uint16_t)result[0];
    output[1] = (uint16_t)result[1];
}

#include "gm5_display_fit.h"

static uint32_t multiply_low(uint32_t a, uint32_t b)
{
    return (uint32_t)((uint64_t)a * b);
}

bool gm5_display_fit_window(struct gm5_display_fit_rect input,
    struct gm5_display_fit_ratio base, struct gm5_display_fit_ratio image,
    struct gm5_display_fit_rect *output)
{
    if (base.horizontal == 0 || base.vertical == 0 ||
        image.horizontal == 0 || image.vertical == 0)
        return false;

    uint32_t base_fixed = ((uint32_t)base.horizontal << 10) / base.vertical;
    uint32_t image_fixed = ((uint32_t)image.horizontal << 10) / image.vertical;
    if (image_fixed > base_fixed) {
        uint32_t scaled_image = multiply_low(input.width, image.vertical) / image.horizontal;
        uint32_t scaled_base = multiply_low(input.width, base.vertical) / base.horizontal;
        if (scaled_base == 0)
            return false;
        uint32_t height = multiply_low(input.height, scaled_image) / scaled_base;
        height = (height + UINT32_C(2)) & UINT32_C(0xfffffffc);
        output->x = input.x;
        output->y = (uint16_t)(input.y + (((uint32_t)input.height - height) >> 1));
        output->width = input.width;
        output->height = (uint16_t)height;
    } else {
        uint32_t scaled_image = multiply_low(input.height, image.horizontal) / image.vertical;
        uint32_t scaled_base = multiply_low(input.height, base.horizontal) / base.vertical;
        if (scaled_base == 0)
            return false;
        uint32_t width = multiply_low(input.width, scaled_image) / scaled_base;
        width &= UINT32_C(0xfffffffe);
        output->x = (uint16_t)(input.x + (((uint32_t)input.width - width) >> 1));
        output->y = input.y;
        output->width = (uint16_t)width;
        output->height = input.height;
    }
    return true;
}

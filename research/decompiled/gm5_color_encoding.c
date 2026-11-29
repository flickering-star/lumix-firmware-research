/* Reviewed reconstruction of original GM5 routine4023c5e0..4023c658.
 * Not Panasonic source. Compare against original CPU execution with
 * tools/gm5_color_encoding.py. This covers one software helper, not the ISP.
 *
 * Input: Y unsigned8, Cb/Cr signed8 in their raw byte representation.
 * Output: RGB unsigned8. The routine reads all inputs before writing output,
 * so exact in-place conversion has the same behavior as disjoint buffers.
 */
#include <stdint.h>

static int32_t signed_byte(uint8_t value)
{
    return value < 128u ? (int32_t)value : (int32_t)value - 256;
}

static uint8_t clip_q10(int32_t value)
{
    /* Clip before shifting, as in the original. The shift then uses an
     * unsigned operand and does not depend on C's negative-shift behavior. */
    if (value < 0)
        value = 0;
    if (value > 255 * 1024)
        value = 255 * 1024;
    return (uint8_t)((uint32_t)value >> 10);
}

void gm5_ycbcr_to_rgb(const uint8_t input[3], uint8_t output[3])
{
    int32_t y = (int32_t)input[0] * 1024;
    int32_t cb = signed_byte(input[1]);
    int32_t cr = signed_byte(input[2]);
    output[0] = clip_q10(y + 1435 * cr);
    output[1] = clip_q10(y - 352 * cb - 731 * cr);
    output[2] = clip_q10(y + 1814 * cb);
}

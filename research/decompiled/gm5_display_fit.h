#ifndef GM5_DISPLAY_FIT_H
#define GM5_DISPLAY_FIT_H

#include <stdbool.h>
#include <stdint.h>

struct gm5_display_fit_ratio { uint16_t horizontal, vertical; };
struct gm5_display_fit_rect { uint16_t x, y, width, height; };

/* Original7bd875f2, positive division domain. Preserve low32 multiply,
 * successive integer division and final halfword writes. Return false for a
 * zero divisor without claiming to emulate the native division exception.
 * Inputs are values; partial overlapping pointer arguments are not modeled. */
bool gm5_display_fit_window(struct gm5_display_fit_rect input,
    struct gm5_display_fit_ratio base, struct gm5_display_fit_ratio image,
    struct gm5_display_fit_rect *output);

#endif

#include "gm5_display_fit.h"
#include <stdio.h>
#include <stdlib.h>

int main(int argc, char **argv)
{
    if (argc != 9)
        return 2;
    uint16_t v[8];
    for (unsigned i = 0; i < 8; ++i)
        v[i] = (uint16_t)strtoul(argv[i + 1], NULL, 0);
    struct gm5_display_fit_rect output;
    if (!gm5_display_fit_window((struct gm5_display_fit_rect){v[0],v[1],v[2],v[3]},
            (struct gm5_display_fit_ratio){v[4],v[5]},
            (struct gm5_display_fit_ratio){v[6],v[7]}, &output))
        return 3;
    printf("[%u,%u,%u,%u]\n", output.x, output.y, output.width, output.height);
    return 0;
}

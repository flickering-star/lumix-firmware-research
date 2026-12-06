#include "gm5_startup_upd_select.h"
#include <string.h>

static void put32le(uint8_t *out, uint32_t value)
{
    for (unsigned i = 0; i < 4; ++i)
        out[i] = (uint8_t)(value >> (8 * i));
}

uint32_t gm5_startup_upd_select(uint32_t extended_found, uint32_t normal_found,
    uint32_t extended_path, uint32_t normal_path, uint8_t request[24])
{
    if (extended_found == 0 && normal_found == 0)
        return 0;
    memset(request, 0, 24);
    put32le(request, extended_found != 0 ? extended_path : normal_path);
    put32le(request + 4, extended_found != 0 ? 3 : 2);
    request[8] = 1;
    request[9] = 1;
    return 1;
}

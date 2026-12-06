/* Reviewed translation of original GM5 0111 function4021b1ce..4021b36b.
 * Width aliases come from its three checked hash tables and16:9 branches.
 * The original default011b applies to unknown aspect AND unknown width.
 */
#include "gm5_picture_id.h"

static int member(uint16_t width,const uint16_t values[4],unsigned count)
{
    for (unsigned i=0; i<count; ++i) if (width==values[i]) return 1;
    return 0;
}

uint16_t gm5_build_picture_id(uint32_t aspect_word,uint32_t width_word,uint32_t flags)
{
    static const uint16_t aliases[4][3][4]={
        {{4864,4608,4592,4112},{3456,3264,3232,2976},{2432,2336,2272,2048}},
        {{5472,4608,4592,4272},{3888,3264,3232,3120},{2736,2336,2272,2112}},
        {{5472,4608,4592,4480},{3840,3264,3232},{1920}},
        {{3648,3456,3424,3088},{2592,2448,2416,2240},{1824,1744,1712,1536}}
    };
    static const uint16_t ids[4][3]={
        {0x011b,0x0114,0x010a},{0x021c,0x0212,0x0208},
        {0x0310,0x030b,0x0302},{0x0413,0x040d,0x0406}
    };
    static const unsigned counts[4][3]={{4,4,4},{4,4,4},{4,3,1},{4,4,4}};
    uint16_t aspect=(uint16_t)aspect_word,width=(uint16_t)width_word;
    if (aspect!=0x0100 && aspect!=0x0200 && aspect!=0x0300 && aspect!=0x0400)
        return 0x011b;
    unsigned index=(aspect>>8)-1;
    if (flags & UINT32_C(0x00100000)) return ids[index][0];
    for (unsigned size=0; size<3; ++size)
        if (member(width,aliases[index][size],counts[index][size])) return ids[index][size];
    return 0x011b;
}

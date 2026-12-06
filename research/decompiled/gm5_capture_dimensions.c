/* Reviewed translation of original GM5 0111 function7bd72014..7bd7257f.
 * Literal rows independently extracted from the checked branch targets.
 * No JPEG engine, image pixels, hardware crop or display is modeled. */
#include "gm5_capture_dimensions.h"

static const struct gm5_picture_dimensions sizes0[31] = {
    {320,240},
    {640,480},
    {1280,960},
    {1472,1104},
    {1600,1200},
    {1760,1320},
    {1824,1368},
    {1920,1440},
    {2016,1512},
    {2048,1536},
    {2272,1704},
    {2304,1728},
    {2336,1752},
    {2432,1824},
    {2560,1920},
    {2592,1944},
    {2816,2112},
    {2976,2232},
    {2880,2160},
    {3136,2352},
    {3232,2424},
    {3264,2448},
    {3456,2592},
    {3648,2736},
    {4000,3000},
    {4112,3088},
    {4576,3432},
    {4592,3448},
    {4608,3456},
    {4864,3648},
    {4896,3672},
};

static const struct gm5_picture_dimensions sizes1[33] = {
    {1520,1016},
    {1600,1064},
    {1824,1216},
    {1840,1224},
    {1920,1280},
    {2048,1360},
    {2064,1376},
    {2112,1408},
    {2272,1520},
    {2336,1560},
    {2400,1600},
    {2560,1712},
    {2736,1824},
    {2816,1880},
    {2928,1952},
    {2048,1536},
    {3120,2080},
    {3136,2080},
    {3232,2160},
    {3248,2160},
    {3264,2176},
    {3360,2240},
    {3648,2432},
    {3888,2592},
    {4000,2672},
    {4128,2752},
    {4272,2856},
    {4576,3056},
    {4592,3064},
    {4608,3072},
    {4752,3168},
    {4896,3264},
    {5472,3648},
};

static const struct gm5_picture_dimensions sizes2[21] = {
    {1600,904},
    {1824,1024},
    {1920,1080},
    {2560,1440},
    {2816,1584},
    {3072,1728},
    {3136,1760},
    {3232,1824},
    {3264,1840},
    {3520,1984},
    {3648,2056},
    {3840,2160},
    {4000,2248},
    {4352,2448},
    {4480,2520},
    {4576,2576},
    {4592,2584},
    {4608,2592},
    {4896,2754},
    {4976,2800},
    {5472,3080},
};

static const struct gm5_picture_dimensions sizes3[23] = {
    {1296,1296},
    {1440,1440},
    {1504,1504},
    {1536,1536},
    {1552,1552},
    {1600,1600},
    {1712,1712},
    {1744,1744},
    {1792,1792},
    {1824,1824},
    {1920,1920},
    {2112,2112},
    {2240,2240},
    {2416,2416},
    {2448,2448},
    {2544,2544},
    {2592,2592},
    {2992,2992},
    {3088,3088},
    {3424,3424},
    {3456,3456},
    {3648,3648},
    {640,640},
};

static const struct gm5_picture_dimensions large_mode[4] = {
    {1920,1440},
    {1920,1280},
    {1920,1080},
    {1920,1920},
};

static const struct gm5_picture_dimensions medium_mode[4] = {
    {1440,1080},
    {1620,1080},
    {1920,1080},
    {1080,1080},
};

void gm5_capture_dimensions(uint32_t picture_id, uint16_t extra_enabled,
                            uint16_t extra_x, uint16_t extra_y,
                            struct gm5_picture_dimensions *out)
{
    uint32_t code=(uint16_t)picture_id & 0x3fff;
    uint32_t aspect=code & 0x0f00;
    struct gm5_picture_dimensions result={2048,1536};
    if (picture_id & UINT32_C(0x80000000)) {
        if (aspect>=0x0100 && aspect<=0x0400) result=large_mode[(aspect>>8)-1];
    } else if (picture_id & UINT32_C(0x40000000)) {
        if (aspect>=0x0100 && aspect<=0x0400) result=medium_mode[(aspect>>8)-1];
    } else if (picture_id & UINT32_C(0x10000000)) {
        result=(struct gm5_picture_dimensions){1920,1080};
    } else if (picture_id & UINT32_C(0x20000000)) {
        if (picture_id==UINT32_C(0x20000000)) result=(struct gm5_picture_dimensions){2176,1224};
        else if (picture_id==UINT32_C(0x20000001)) result=(struct gm5_picture_dimensions){2488,1400};
    } else {
        if (code>=0x0100 && code<0x011f) result=sizes0[code-0x0100];
        else if (code>=0x0200 && code<0x0221) result=sizes1[code-0x0200];
        else if (code>=0x0300 && code<0x0315) result=sizes2[code-0x0300];
        else if (code>=0x0400 && code<0x0417) result=sizes3[code-0x0400];
    }
    if (extra_enabled) {
        result.width+=2u*extra_x;
        result.height+=2u*extra_y;
    }
    *out=result;
}

#include "gm5_aspect_geometry.h"

_Static_assert(sizeof(struct gm5_picture_size_row) == 6, "Native row stride");

/* 403a04a0..403a0560. Rows are S/M/L, followed by five zero entries. */
const struct gm5_picture_size_row gm5_stock_aspect_tables[4][8] = {
    {{2272,1704,0x010a}, {3232,2424,0x0114}, {4592,3448,0x011b}},
    {{2272,1520,0x0208}, {3232,2160,0x0212}, {4592,3064,0x021c}},
    {{1920,1080,0x0302}, {3840,2160,0x030b}, {4592,2584,0x0310}},
    {{1712,1712,0x0406}, {2416,2416,0x040d}, {3424,3424,0x0413}}
};

unsigned gm5_aspect_table_index(uint32_t aspect)
{
    switch ((uint16_t)aspect) {
    case 0x0200: return 1;
    case 0x0300: return 2;
    case 0x0400: return 3;
    default: return 0;
    }
}

unsigned gm5_aspect_size_index(uint32_t size)
{
    /* Actual byte tokens at403a0560 are 02/01/0c, not 02/01/00. */
    static const uint8_t tokens[3] = {2,1,12};
    for (unsigned i=0; i<3; ++i)
        if (tokens[i] == (uint8_t)size) return i;
    return 8;
}

void gm5_aspect_dimensions(uint32_t size, uint32_t aspect,
                          struct gm5_picture_dimensions *out)
{
    out->width=out->height=0;
    unsigned index=gm5_aspect_size_index(size);
    if (index>=8) return;
    const struct gm5_picture_size_row *row=&gm5_stock_aspect_tables[gm5_aspect_table_index(aspect)][index];
    out->width=row->width;
    out->height=row->height;
}

uint32_t gm5_aspect_default_width(uint16_t aspect)
{
    static const uint16_t largest_ids[4] = {0x011b,0x021c,0x0310,0x0413};
    if (aspect!=0x0100 && aspect!=0x0200 && aspect!=0x0300 && aspect!=0x0400)
        return 0;
    unsigned index=gm5_aspect_table_index(aspect);
    /* Original4012c233 scans all eight rows for the selected largest ID. */
    for (unsigned i=0; i<8; ++i)
        if (gm5_stock_aspect_tables[index][i].picture_id==largest_ids[index])
            return gm5_stock_aspect_tables[index][i].width;
    return 0;
}

unsigned gm5_picture_aspect_index(uint32_t picture_id)
{
    /* Separate program2 decoder: masks a packed ID rather than truncating
     * an aspect word. Unknown values fall back to4:3 independently. */
    switch (picture_id & 0x0f00) {
    case 0x0300: return 2;
    case 0x0200: return 1;
    case 0x0400: return 3;
    default: return 0;
    }
}

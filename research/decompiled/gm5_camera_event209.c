#include "gm5_camera_event209.h"

#include <string.h>

static uint16_t read16(const uint8_t *p)
{
    return (uint16_t)((uint16_t)p[0] | (uint16_t)p[1] << 8);
}

static uint32_t read32(const uint8_t *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 |
           (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static void write16(uint8_t *p, uint16_t value)
{
    p[0] = (uint8_t)value;
    p[1] = (uint8_t)(value >> 8);
}

static void write32(uint8_t *p, uint32_t value)
{
    p[0] = (uint8_t)value;
    p[1] = (uint8_t)(value >> 8);
    p[2] = (uint8_t)(value >> 16);
    p[3] = (uint8_t)(value >> 24);
}

void gm5_camera_event209_ratio(uint32_t width, uint16_t ratio[2])
{
    switch (width) {
    case 1920: ratio[0] = 16; ratio[1] = 9; break;
    case 1620: ratio[0] = 3; ratio[1] = 2; break;
    case 1080: ratio[0] = 1; ratio[1] = 1; break;
    default:   ratio[0] = 4; ratio[1] = 3; break;
    }
}

void gm5_camera_event209_descriptor(const uint8_t source[112], uint32_t pool4,
    const uint8_t primary_rectangle[8], const uint8_t secondary_rectangle[8],
    int secondary_present, uint8_t descriptor[160])
{
    memset(descriptor, 0, 160);
    write32(descriptor, 4);
    write32(descriptor + 4, 1);
    write32(descriptor + 8, read32(source + 80));
    write32(descriptor + 12, 1);
    write32(descriptor + 16, read32(source + 84));
    write32(descriptor + 20, read32(source + 88));
    write32(descriptor + 24, read32(source + 92));
    write16(descriptor + 28, (uint16_t)read32(source + 96));
    write16(descriptor + 30, (uint16_t)read32(source + 100));
    write16(descriptor + 36, read16(descriptor + 28));
    write16(descriptor + 38, read16(descriptor + 30));
    write32(descriptor + 40, 1);
    write16(descriptor + 44, read16(primary_rectangle + 4));
    write16(descriptor + 46, read16(primary_rectangle + 6));
    write32(descriptor + 60, pool4);
    if (secondary_present) {
        descriptor[120] = 1;
        write32(descriptor + 80, 1);
        write16(descriptor + 84, read16(secondary_rectangle + 4));
        write16(descriptor + 86, read16(secondary_rectangle + 6));
        write32(descriptor + 100, pool4);
    }
}

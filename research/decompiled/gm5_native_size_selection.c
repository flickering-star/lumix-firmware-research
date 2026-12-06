/* Original GM5 1.1 function logic, reconstructed from the native instructions.
 * These are native originals, not the added65:24 implementation. The caller
 * and component pins are recorded by gm5_native_size_selection_inventory.py.
 * No hardware emulation, assumed successful API, or added validation here.
 */
#include <stdint.h>

struct gm5_u16_resource_row {
    uint16_t key;
    uint16_t resource;
};
_Static_assert(sizeof(struct gm5_u16_resource_row)==4,"native row stride");

/* 401e9a5d..401e9a92, exclusive: D0=previous aspect, D1=full size ID.
 * The native Quick size commit401e9969 calls this at401e9976 and stores the
 * returned halfword at701ad60e. An unrecognized0500 family retains D0.
 */
uint16_t gm5_native_aspect_from_size(uint32_t previous_aspect,uint32_t size_id) {
    uint16_t family=(uint16_t)(size_id&0x0f00u);
    switch(family) {
    case 0x0100u:return 0x0100u;
    case 0x0200u:return 0x0200u;
    case 0x0300u:return 0x0300u;
    case 0x0400u:return 0x0400u;
    default:return (uint16_t)previous_aspect;
    }
}

/* 402ec33b..402ec367, exclusive: D0=key,A0=4-byte row table.
 * Preserve the original8-bit index/wrap and sentinel behavior. The repeated
 * key reads correspond to separate native MOVHU instructions. No fabricated
 * array bound or fallback resource is added. Valid native callers supply a
 * terminator; an unterminated256-row table would loop in the original too.
 */
uint16_t gm5_native_u16_resource_lookup(uint32_t key,
        const volatile struct gm5_u16_resource_row *rows) {
    uint8_t index=0;
    uint16_t current=rows[0].key;
    if(current==0xffffu)return 0xffffu;
    key=(uint16_t)key;
    do {
        current=rows[index].key;
        if(current==key)return rows[index].resource;
        index=(uint8_t)(index+1u);
        current=rows[index].key;
    } while(current!=0xffffu);
    return 0xffffu;
}

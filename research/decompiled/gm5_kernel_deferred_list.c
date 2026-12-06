#include "gm5_kernel_deferred_list.h"

/* Original7be06eea..7be06f2b selects CPU configuration at93f0003c[index],
 * reads the list pointer at config+372 and count through config+376, then
 * performs these stores. CPU index/config/count are stable in this bounded
 * reconstruction; lookup, whole startup and interrupt timing are external. */
void gm5_deferred_list_initialize(struct gm5_deferred_list_slot *slots,
                                  uint32_t native_address, uint32_t count)
{
    slots[0].link = native_address;
    slots[0].flags = 0;
    for (uint32_t i = 1; i < count; ++i) {
        slots[i].link = 0;
        slots[i].flags = 0;
    }
}

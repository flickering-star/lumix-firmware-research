#ifndef GX9_LUT_IMAGE_LEASE_H
#define GX9_LUT_IMAGE_LEASE_H
#include "gx9_sd_boot_router.h"

/* Same ownership rule as the working GM5 lease: retain the original child
 * descriptor and its constructor's parent reference until the UI and worker
 * have both finished. The bus address is never treated as a CPU pointer.
 * Native APIs own allocation, descriptor construction, mapping and release.
 */
struct gx9_lut_image_lease {
    u32 child,pool,cpu,capacity,bus,requested,status,state;
};
typedef char gx9_lut_image_lease_bytes[sizeof(struct gx9_lut_image_lease)==32u?1:-1];

/* Serialized late application owner, fresh zero record, native task context.
 * Allocation failure is ordinary failure; no native initializer is called.
 */
int gx9_lut_image_lease_open(struct gx9_lut_image_lease *lease,u32 bytes);
/* Requires exclusive child ownership and actual UI/worker quiescence.
 * Refuses shared or changed descriptors; never drops someone else's ref.
 */
int gx9_lut_image_lease_close(struct gx9_lut_image_lease *lease);
#endif

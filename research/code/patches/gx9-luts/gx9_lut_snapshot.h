#ifndef GX9_LUT_SNAPSHOT_H
#define GX9_LUT_SNAPSHOT_H
#include "gx9_sd_boot_router.h"
#include "gx9_lut_layout.h"
#define GX9_LUT_SNAPSHOT_WRITER 0x80000000u
#define GX9_LUT_SNAPSHOT_NONE 3u

/* Three caller-owned full-strength payloads. Readers lease immutable data;
 * an importer claims only a noncurrent, unleased buffer. The writer gate and
 * per-buffer writer bit are nonblocking. No RTOS object or ISR spinlock is
 * introduced. Payload storage and actual frame/UI call sites remain separate.
 */
struct gx9_lut_snapshot_state {
    volatile u32 control,writer_gate,leases[3];
    u32 generation[3],cell[3],opacity[3];
};
struct gx9_lut_snapshot_lease {u32 control,index,generation,cell,opacity;};
int gx9_lut_snapshot_acquire(struct gx9_lut_snapshot_state *,struct gx9_lut_snapshot_lease *);
void gx9_lut_snapshot_release(struct gx9_lut_snapshot_state *,u32 index);
int gx9_lut_snapshot_begin(struct gx9_lut_snapshot_state *,u32 *index);
/* Successful publication keeps writer_gate held until the caller finishes
 * its live metadata and releases that gate with an atomic release store.
 */
int gx9_lut_snapshot_commit(struct gx9_lut_snapshot_state *,u32 index,u32 generation,u32 cell,u32 opacity);
void gx9_lut_snapshot_abort(struct gx9_lut_snapshot_state *,u32 index);
#endif

#ifndef GX9_LUT_LIBRARY_WORKER_H
#define GX9_LUT_LIBRARY_WORKER_H
#include "gx9_lut_library_controller.h"

#define GX9_LUT_LIBRARY_WORKSPACE_BYTES 18820u
typedef char gx9_lut_library_workspace_fits_retired_installer[
    GX9_LUT_LIBRARY_WORKSPACE_BYTES<=GX9_LUT_LIBRARY_WORKSPACE_CAPACITY?1:-1];
/* Late UI owner only. The buffer must be a real owned allocation, retained
 * through native work and all renderer use. This layer does not guess an
 * allocator, borrow a native pool backing, allocate on an8KiB worker stack,
 * or free the caller's memory. Production reuses the already-owned, retired
 *20KiB installer load area; it does not map a live-view image pool. Completion uses
 * GX9's original UI timers, following the GM5 completion adapter. Native
 * renderer quiescence remains separate. Directory8448B + view10280B + import
 * ownership record92B. No reservation grows and no native state is moved.
 * The extra1300B holds65 complete native24-byte caption descriptors, replacing
 * four-byte caption pairs; this is an owned heap request, not native relocation.
 */
int gx9_lut_library_workspace_attach(void *allocation,u32 bytes);
/* After the actual UI owner obtains released_view from controller.release:
 * clear its backend lease for reuse, or detach and return the original base.
 * A failed, never-published query can use null when its cursor is closed.
 */
int gx9_lut_library_workspace_release(const struct gx9_lut_library_files *released_view,
    void **allocation);
/* UI owner preflight for a completed view: changes nothing and releases no
 * descriptor. The caller must separately establish native render quiescence.
 */
int gx9_lut_library_workspace_can_release(const struct gx9_lut_library_files *view);
/* UI owner only, after the same release/quiescence requirements. Release a
 * workspace acquired from the native image allocator, including its retained
 * descriptor and constructor parent reference. External allocations must be
 * detached with workspace_release and freed by their original owner instead.
 */
int gx9_lut_library_workspace_close(const struct gx9_lut_library_files *released_view);
/* Called by the serialized UI request producer. Claims a LIST request before
 * native submission, so cancellation cannot reuse its storage prematurely.
 * LOAD prepares private output through original file APIs and the GM5 parser
 * port, then saves/verifies the inactive SD copy. Only original UI completion
 * publishes its metadata; native worker tasks never apply a Photo Style.
 */
int gx9_lut_library_schedule(void);
void gx9_lut_library_worker(u32 argument,u32 group);
/* Original UI timer callback, r0=timer ID. Runs on task232's dispatch loop;
 * never on a worker or a kernel/interrupt timer. Releases no file buffer.
 */
void gx9_lut_library_completion_tick(u32 identifier);
/* Original UI completion only, after worker result publication. Finishes a
 * durable LOAD before honoring dismissal; any retained image lease is cleaned
 * through the original task route, not freed on the UI callback.
 */
int gx9_lut_library_finish_import(void);
int gx9_lut_library_finish_refresh(void);
/* Retry a retained query cursor on the same native task route, without UI
 * calls or freeing the lease. Caller waits for cleanup to become idle.
 */
int gx9_lut_library_worker_cleanup(void);
/* Distinguishes a native empty search from records rejected by the LUT filter.
 * Called only for the completed empty LIST result on its original UI owner.
 */
u32 gx9_lut_library_worker_scan_count(void);
#endif

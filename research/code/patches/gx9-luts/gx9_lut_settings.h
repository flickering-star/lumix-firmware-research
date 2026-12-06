#ifndef GX9_LUT_SETTINGS_H
#define GX9_LUT_SETTINGS_H
#include "gx9_lut_core.h"

#define GX9_LUT_SETTINGS_MAGIC 0x31533947u
#define GX9_LUT_SETTINGS_ADDRESS 0x03eb2088u
#define GX9_LUT_SETTINGS_TAIL_BYTES 56u
struct gx9_lut_settings_record {
    u32 magic,generation,library_crc;
    u8 selected,schema,opacity[GX9_LUT_CELLS];
    u32 crc;
};
typedef char gx9_lut_settings_record_size[sizeof(struct gx9_lut_settings_record)==28u?1:-1];
typedef char gx9_lut_settings_fits_candidate_tail[
    sizeof(struct gx9_lut_settings_record)<=GX9_LUT_SETTINGS_TAIL_BYTES?1:-1];

/* settings_enabled:0 disabled,1 historical USER,2 plugin SD,3 baked internal.
 * The existing28-byte selection/opacity record retains its address and ABI.
 * Policies2/3 save selection, opacity and per-LUT tuning separately and never
 * use or enlarge this historical native USER record.
 */
int gx9_lut_settings_restore(u32 live);
/* Startup or background worker, holding the snapshot writer gate. Restore
 * against validated PENDING metadata before publishing a late-mounted card.
 * Native UI completion performs the later publication without filesystem I/O.
 */
int gx9_lut_settings_pending(u32 slot);
void gx9_lut_settings_save(void);
/* Shared RAM-state snapshot/restore, also used by native Photo Style Cancel.
 * Neither function reads or writes the proposed native settings tail.
 */
void gx9_lut_settings_capture(struct gx9_lut_settings_record *record);
int gx9_lut_settings_restore_record(const struct gx9_lut_settings_record *record,u32 live);
#endif

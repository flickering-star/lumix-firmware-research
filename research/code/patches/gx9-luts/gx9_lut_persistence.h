#ifndef GX9_LUT_PERSISTENCE_H
#define GX9_LUT_PERSISTENCE_H
#include "gx9_lut_settings.h"

/* The directory/view/import workspace ends at+4984. These small records use
 * its existing, retired installer reservation, after+4c00. Native settings,
 * code, allocations and the original32-byte Cancel snapshot do not move.
 */
#define GX9_LUT_TUNING_BYTES 20u
#define GX9_LUT_PERSIST_ADDRESS (GX9_LUT_LIBRARY_WORKSPACE_ADDRESS+0x4c00u)
struct gx9_lut_persistence {
    u32 sequence,dirty,error;
    u8 tuning[GX9_LUT_TUNING_BYTES],saved[GX9_LUT_TUNING_BYTES];
};
#define GX9_LUT_PERSIST ((struct gx9_lut_persistence *)GX9_LUT_PERSIST_ADDRESS)
typedef char gx9_lut_persistence_fits_workspace[
    18820u<=0x4c00u && 0x4c00u+sizeof(struct gx9_lut_persistence)<=
    GX9_LUT_LIBRARY_WORKSPACE_CAPACITY?1:-1];

void gx9_lut_persistence_prepare(void);
/* Four native0..10 adjustment values per cell, packed as four nibbles.
 * Opacity retains the original0..100 representation in the settings record.
 */
u32 gx9_lut_tuning_value(u32 cell,u32 parameter);
int gx9_lut_tuning_set(u32 cell,u32 parameter,u32 value);
void gx9_lut_tuning_clear(u32 cell);
void gx9_lut_tuning_apply(void);
void gx9_lut_tuning_snapshot(u32 restore);
/* Shared64-byte settings format. Plugin uses CF0/CF1 on SD; baked uses the
 * native internal B: volume. Neither policy uses native USER.
 * Called with the existing writer gate, including startup.
 */
int gx9_lut_settings_sd_read(struct gx9_lut_settings_record *record,u32 generation,u32 crc);
int gx9_lut_settings_sd_write(void);
int gx9_lut_library_schedule_settings(void);

int gx9_lut_internal_available(void);
int gx9_lut_internal_prepare(void);
#endif

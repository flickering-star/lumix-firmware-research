#ifndef GX9_LUT_SD_H
#define GX9_LUT_SD_H
#include "gx9_lut_ui.h"
#include "gx9_native_file_modes.h"

/* Same pointer-free ten-cell image as the host GX9V15.LUT seed. Camera-owned
 * LU0/LU1 copies alternate; the currently valid copy is never truncated.
 * Native GX9 services own paths, filesystem dispatch, locks and file handles.
 */
#define GX9_LUT_SD_HEADER 64u
#define GX9_LUT_SD_RECORD (32u+GX9_LUT_PAYLOAD)
#define GX9_LUT_SD_BYTES (GX9_LUT_SD_HEADER+GX9_LUT_CELLS*GX9_LUT_SD_RECORD)
/* CRC32 of the22200 zero bytes in a ten-empty-cell body. The offline builder
 * compares this literal with the canonical library encoder before linking.
 */
#define GX9_LUT_EMPTY_BODY_CRC 0x77e50ef2u
struct gx9_lut_sd_source {u32 file,generation,crc;};
/* Original fopen path sequence: CRT path -> index -> registered SDK drive.
 * A low-level path-parser drive value is not the SDK registration lookup.
 * Optional expected_drive binds an import to its native directory session.
 */
u32 gx9_lut_file_open(const char *path,u32 mode,u32 create,u32 *fd,u32 expected_drive);
/* Saved custom data: A: for plugin, native B: for baked. Imports above remain
 * scoped to A: and their original native-directory drive identity. */
u32 gx9_lut_store_open(const char *name,u32 mode,u32 create,u32 *fd);
u32 gx9_lut_sd_open(u32 file,u32 mode,u32 create,u32 *fd);
u32 gx9_lut_sd_close(u32 fd);
int gx9_lut_sd_transfer(u32 fd,u32 write,u32 count);
void gx9_lut_sd_header(u8 *image,u32 generation);
/* Caller holds the existing snapshot writer gate (or owns early startup).
 * Optional image is caller-owned GX9_LUT_SD_BYTES storage; no allocation or
 * live publication occurs here. Fully validates candidates before selection.
 */
int gx9_lut_sd_read(u32 cell,u32 buffer,u8 *image,struct gx9_lut_sd_source *source);
/* Retry a failed early read on the native worker after normal UI startup.
 * Prepare retains the existing snapshot writer gate; UI publish finishes it.
 * No image-pool allocation and no SD write are required for this retry.
 */
int gx9_lut_sd_refresh_prepare(u32 *slot);
int gx9_lut_sd_refresh_publish(u32 slot);
struct gx9_lut_import;
/* Original callback task: save/verify an inactive SD copy. Retains the claimed
 * snapshot slot and shared pending metadata for the original UI completion.
 */
int gx9_lut_sd_stage(struct gx9_lut_import *job);
/* UI owner only, RAM publication after successful SD readback. No file I/O,
 * allocation, native style apply or descriptor release runs here.
 */
int gx9_lut_sd_publish(struct gx9_lut_import *job);
#endif

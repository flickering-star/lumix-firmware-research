#ifndef GX9_LUT_IMPORT_H
#define GX9_LUT_IMPORT_H
#include "gx9_lut_directory.h"
#include "gx9_lut_image_lease.h"
#include "gx9_lut_text_convert.h"

/* Worker-owned staging only. It is retained until the original source file
 * closes and the storage/publication owner has consumed or discarded payload.
 * Original close can recycle a handle before reporting failure: each fd is
 * closed once. A retained image lease can be retried on the native task route;
 * a failed-close raw fd is never retried or assumed still owned.
 * Nothing in this record is a live cell, saved settings record or UI resource.
 */
struct gx9_lut_import {
    struct gx9_lut_image_lease lease;
    u32 fd,fd_open,status,close_status,format,source_bytes,source_crc,payload,cell;
    char title[16];
    u32 phase,slot;
};
#define GX9_LUT_IMPORT_PUBLISH 1u
typedef char gx9_lut_import_state_bytes[sizeof(struct gx9_lut_import)==92u?1:-1];

/* Completed native listing, selected index, cell1..10; caller owns job and
 * directory through the request.0 means prepared PRIVATE payload, not an
 * installed/persisted cell. Storage/publication integration must still finish.
 */
int gx9_lut_import_prepare(struct gx9_lut_import *job,const struct gx9_lut_directory *directory,
    u32 index,u32 cell,u32 explicit_standard);
int gx9_lut_import_discard(struct gx9_lut_import *job);
int gx9_lut_clear_prepare(struct gx9_lut_import *job,u32 cell);
u32 gx9_lut_import_retained(const struct gx9_lut_import *job);
#endif

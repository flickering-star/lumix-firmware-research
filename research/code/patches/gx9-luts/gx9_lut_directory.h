#ifndef GX9_LUT_DIRECTORY_H
#define GX9_LUT_DIRECTORY_H
#include "gx9_sd_boot_router.h"

/* Late application/task client, never the startup/frame hook. The native
 * service owns traversal, format dispatch, synchronization and record creation.
 * Caller supplies ordinary owned RAM; no fixed image/DMA/settings RAM is used.
 * Match the working GM5 client's64-entry batch and explicit cursor cleanup.
 */
#define GX9_LUT_DIRECTORY_MAGIC 0x31513947u
#define GX9_LUT_DIRECTORY_CAPACITY 64u
#define GX9_LUT_DIRECTORY_MAX_FILE 0x800000u
enum gx9_lut_directory_phase {
    GX9_LUT_DIRECTORY_IDLE, GX9_LUT_DIRECTORY_QUERYING,
    GX9_LUT_DIRECTORY_READY, GX9_LUT_DIRECTORY_ERROR,
    GX9_LUT_DIRECTORY_CLEANUP
};
enum gx9_lut_directory_result {
    GX9_LUT_DIRECTORY_OK=0, GX9_LUT_DIRECTORY_BAD=-1,
    GX9_LUT_DIRECTORY_BUSY=-2, GX9_LUT_DIRECTORY_IO=-5,
    GX9_LUT_DIRECTORY_CANCELLED=-12, GX9_LUT_DIRECTORY_CLOSE=-30
};
struct gx9_native_directory_query {
    const char *path;
    u16 flags,limit;
    u32 reserved;
    void *callback,*userdata;
};
/* Native03f9bf9c converts the original entry into this record. The native
 * append helper03f9d432 advances128 bytes, unlike the GM5 client's124 bytes.
 * Alias and path are native narrow strings, not UTF16 menu resource strings.
 */
struct gx9_native_directory_record {
    char alias[13],path[64];
    u8 padding[3];
    u32 size_low,size_high,attributes;
    u16 timestamps[16];
    u32 reserved;
};
struct gx9_lut_directory {
    u32 magic,gate,phase,native_status,cursor,owner,drive;
    u32 native_count,count,close_status,cancel,at_capacity;
    struct gx9_native_directory_query query;
    u8 padding[60];
    struct gx9_native_directory_record records[GX9_LUT_DIRECTORY_CAPACITY];
    u16 indices[GX9_LUT_DIRECTORY_CAPACITY];
};
typedef char gx9_native_directory_query_size[sizeof(struct gx9_native_directory_query)==20u?1:-1];
typedef char gx9_native_directory_record_size[sizeof(struct gx9_native_directory_record)==128u?1:-1];
typedef char gx9_native_directory_record_size_offset[
    __builtin_offsetof(struct gx9_native_directory_record,size_low)==80u?1:-1];
typedef char gx9_native_directory_record_attributes_offset[
    __builtin_offsetof(struct gx9_native_directory_record,attributes)==88u?1:-1];
typedef char gx9_lut_directory_records_offset[__builtin_offsetof(struct gx9_lut_directory,records)==128u?1:-1];
typedef char gx9_lut_directory_workspace_size[sizeof(struct gx9_lut_directory)==8448u?1:-1];

/* init/reuse requires renderer quiescence. Rows can reference original records
 * only after READY, and must detach before close/init/requery/free. Scan and
 * close have a nonblocking owner gate. request_cancel never closes an in-flight
 * native call. Failed close retains its opaque cursor and cleanup obligation.
 */
int gx9_lut_directory_init(struct gx9_lut_directory *d,u32 bytes);
int gx9_lut_directory_scan(struct gx9_lut_directory *d);
int gx9_lut_directory_close(struct gx9_lut_directory *d);
void gx9_lut_directory_request_cancel(struct gx9_lut_directory *d);
const struct gx9_native_directory_record *gx9_lut_directory_record(const struct gx9_lut_directory *d,u32 index);
u32 gx9_lut_directory_kind(const struct gx9_native_directory_record *record);
const char *gx9_lut_directory_name(const struct gx9_native_directory_record *record);
/* Uses a complete native root name or alias, never a fabricated .CUBE suffix.
 * Kind1=VLT,2=Cube(.CUBE/.CUB). Returned names are ASCII, bounded by the native
 * fields. A63-byte full path is ambiguous with native truncation and rejected.
 * This cannot recover a filename the native service omitted or truncated.
 */
int gx9_lut_directory_path(const struct gx9_lut_directory *d,u32 index,char *out,u32 bytes);
#endif

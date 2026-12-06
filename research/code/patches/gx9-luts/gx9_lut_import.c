/* Selected-file client of ORIGINAL GX9 parse/open/read/close and image APIs.
 * Reuse working GM5 import order: owned staging -> bounded chunks/cancel ->
 * close source -> parser finish -> Standard policy -> convert private payload.
 * No raw FAT, shared filesystem hook, direct flash, UI or active LUT writes.
 */
#include "gx9_lut_import.h"
#include "gx9_lut_library_controller.h"
#include "gx9_native_file_modes.h"
#include "gx9_lut_sd.h"
#define BAD 0x20009u
#define SOURCE_IO 0x2000au
#define SOURCE_CLOSE 0x2000bu
typedef u32 (*read_fn)(u32,void *,u32,u32 *,u32,u32);
typedef u32 (*close_fn)(u32,u32);

static void sync(void *address,u32 bytes) {
    __asm__ volatile("dsb sy" ::: "memory");
    ((void (*)(u32,u32))0x04326778u)((u32)address,bytes);
    __asm__ volatile("dsb sy" ::: "memory");
}
static u32 close_source(struct gx9_lut_import *job) {
    if (job->fd_open) {
        job->close_status=((close_fn)0x04178837u)(job->fd,0);
        /* Native4098262 releases/recycles the handle before several error
         * returns. An error is NOT proof that this fd remains owned. Never
         * retry that raw address or let cleanup close a later native reuse.
         */
        job->fd_open=0;job->fd=0;
        if (job->close_status) return SOURCE_CLOSE;
    }
    return 0;
}
u32 gx9_lut_import_retained(const struct gx9_lut_import *job) {
    return job && (job->phase || job->fd_open || job->lease.child || job->lease.pool);
}
/* Clearing follows the same inactive-bank transaction as import, on the
 * native worker. No source file/parser or active LUT buffer is touched. */
int gx9_lut_clear_prepare(struct gx9_lut_import *job,u32 cell) {
    if (!job || gx9_lut_import_retained(job) || !cell || cell>GX9_LUT_CELLS) return BAD;
    ((void *(*)(void *,u32,u32))0x04177185u)(job,0,sizeof(*job));
    job->cell=cell;
    return (int)(job->status=(u32)gx9_lut_image_lease_open(&job->lease,GX9_LUT_SD_BYTES));
}
int gx9_lut_import_discard(struct gx9_lut_import *job) {
    u32 status;
    if (!job || job->phase) return BAD;
    status=close_source(job);
    if (!status) status=(u32)gx9_lut_image_lease_close(&job->lease);
    if (!status) job->payload=0;
    job->status=status;return (int)status;
}
int gx9_lut_import_prepare(struct gx9_lut_import *job,const struct gx9_lut_directory *directory,
        u32 index,u32 cell,u32 explicit_standard) {
    const struct gx9_native_directory_record *record;
    const char *name;
    struct gx9_lut_text_parser *parser;
    u32 format,bytes,expected,count,result,i;
    char path[68];u8 *io;
    if (!job || gx9_lut_import_retained(job) || !cell || cell>GX9_LUT_CELLS || explicit_standard>1u) return BAD;
    record=gx9_lut_directory_record(directory,index);format=gx9_lut_directory_kind(record);
    if (!format || gx9_lut_directory_path(directory,index,path,sizeof(path))) return BAD;
    name=gx9_lut_directory_name(record);expected=record->size_low;
    ((void *(*)(void *,u32,u32))0x04177185u)(job,0,sizeof(*job));
    job->cell=cell;job->format=format;
    for (i=0;i<15u && name[i];++i) job->title[i]=name[i];
    if (gx9_lut_library_cancelled()) return (int)(job->status=(u32)-12);
    bytes=format==1u?GX9_LUT_TEXT_VLT_BYTES:GX9_LUT_TEXT_CUBE_BYTES;
    result=(u32)gx9_lut_image_lease_open(&job->lease,bytes+2048u+GX9_LUT_PAYLOAD);
    if (result) return (int)(job->status=result);
    parser=(void *)job->lease.cpu;io=(void *)(job->lease.cpu+bytes);
    result=(u32)gx9_lut_text_init(parser,bytes,format==1u?GX9_LUT_TEXT_VLT:GX9_LUT_TEXT_CUBE);
    if (result) goto failed;
    result=SOURCE_IO;
    if (gx9_lut_file_open(path,GX9_SDK_FILE_READ,GX9_SDK_FILE_EXISTING,
            &job->fd,directory->drive)) goto failed;
    job->fd_open=1;job->source_crc=0xffffffffu;
    for (;;) {
        result=(u32)-12;if (gx9_lut_library_cancelled()) goto failed;
        count=0;sync(io,2048u);
        result=((read_fn)0x04178929u)(job->fd,io,2048u,&count,0u,0u);sync(io,2048u);
        if (!count && result==GX9_NATIVE_FILE_EOF) result=0;
        if (result || count>2048u ||
            job->source_bytes>GX9_LUT_DIRECTORY_MAX_FILE-count) {result=SOURCE_IO;goto failed;}
        if (!count) break;
        job->source_bytes+=count;
        if (job->source_bytes>expected) {result=SOURCE_IO;goto failed;}
        job->source_crc=gx9_lut_crc32_update(job->source_crc,io,count);
        result=(u32)gx9_lut_text_feed(parser,io,count);if (result) goto failed;
    }
    result=SOURCE_IO;if (job->source_bytes!=expected) goto failed;
    result=close_source(job);if (result) goto failed;
    result=(u32)-12;if (gx9_lut_library_cancelled()) goto failed;
    result=(u32)gx9_lut_text_finish(parser);if (result) goto failed;
    result=(u32)gx9_lut_text_convert(parser,io+2048u,GX9_LUT_PAYLOAD,explicit_standard);
    if (result) goto failed;
    result=(u32)-12;if (gx9_lut_library_cancelled()) goto failed;
    job->payload=(u32)(io+2048u);job->source_crc=~job->source_crc;job->status=0;return 0;
failed:
    /* A close is attempted once; retain only a native image lease that could
     * not be discarded. No failed-close raw fd is reused. There is no
     * publication on this error route.
     */
    i=(u32)gx9_lut_import_discard(job);job->status=i?i:result;
    return (int)job->status;
}

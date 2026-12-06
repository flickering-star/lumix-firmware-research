/* Working GM5 transaction order: owned candidate -> save/verify inactive bank
 * -> publish on original UI completion -> release retired staging. GX9 native
 * SDK Open/Read/Write/Close own card operations; no native NOR/settings writer.
 */
#include "gx9_lut_sd.h"
#include "gx9_lut_import.h"
#include "gx9_lut_library_controller.h"
#include "gx9_lut_settings.h"
#include "gx9_lut_persistence.h"
#define IO ((u8 *)GX9_LUT_IO_ADDRESS)
#define PENDING ((const struct gx9_lut_pending *)GX9_LUT_PENDING_ADDRESS)
#define CONTEXT ((struct gx9_lut_context *)GX9_LUT_CONTEXT_ADDRESS)
#define STATE ((struct gx9_lut_snapshot_state *)GX9_LUT_SNAPSHOT_ADDRESS)
#define BAD 0x20009u
#define STORE_IO 0x2000cu
#define STORE_CLOSE 0x2000du
#define STALE 0x2000eu
#define BUSY 0x20002u
static void copy(u8 *to,const u8 *from,u32 n) {
    ((void (*)(void *,const void *,u32))0x041b4d0cu)(to,from,n);
}
static int write_image(u32 file,const u8 *image,u32 commit) {
    u32 fd=0,offset=0,n,i,result=STORE_IO,check;
    /* Original fopen "w+" maps to SDK mode2/policy3. Header commit uses
     * original "r+", mode2/policy2, at offset0 on a fresh handle without
     * truncation or a custom seek. Never use SDK policy0 for existing reads.
     */
    if(gx9_lut_sd_open(file,GX9_SDK_FILE_READ_WRITE,
            commit?GX9_SDK_FILE_EXISTING:GX9_SDK_FILE_REPLACE,&fd))return STORE_IO;
    while(offset<(commit?64u:GX9_LUT_SD_BYTES)) {
        n=GX9_LUT_SD_BYTES-offset;if(n>2048u)n=2048u;if(commit)n=64u;
        copy(IO,image+offset,n);
        if(!commit && !offset)for(i=0;i<64u;++i)IO[i]=0;
        if(!gx9_lut_sd_transfer(fd,1u,n))goto close;
        offset+=n;
    }
    result=0;
close:
    check=gx9_lut_sd_close(fd);return check?STORE_CLOSE:(int)result;
}
static int verify_image(u32 file,const u8 *image,u32 commit) {
    u32 fd=0,offset=0,n,i,result=STORE_IO,check;
    if(gx9_lut_sd_open(file,GX9_SDK_FILE_READ,GX9_SDK_FILE_EXISTING,&fd))return STORE_IO;
    while(offset<GX9_LUT_SD_BYTES) {
        n=GX9_LUT_SD_BYTES-offset;if(n>2048u)n=2048u;
        if(!gx9_lut_sd_transfer(fd,0u,n))goto close;
        for(i=0;i<n;++i)if(IO[i]!=(commit || offset || i>=64u?image[offset+i]:0u))goto close;
        offset+=n;
    }
    result=0;
close:
    check=gx9_lut_sd_close(fd);return check?STORE_CLOSE:(int)result;
}
int gx9_lut_sd_stage(struct gx9_lut_import *job) {
    struct gx9_lut_sd_source source;u32 slot,result,i,file,check;u8 *image,*record;
    if(!job || job->phase || job->status || !job->cell || job->cell>GX9_LUT_CELLS ||
        job->format>2u || !gx9_lut_ready() ||
        ((job->lease.cpu|job->payload)&3u) || job->lease.capacity<GX9_LUT_SD_BYTES ||
        (job->format && (!job->payload || !gx9_lut_payload_valid((void *)job->payload))))return BAD;
    if(!gx9_lut_snapshot_begin(STATE,&slot))return BUSY;
    result=BUSY;
    if((__atomic_load_n(&STATE->control,__ATOMIC_RELAXED)>>2)==0x3fffffffu)goto abort;
    image=(void *)job->lease.cpu;
    result=(u32)gx9_lut_sd_read(0u,slot,image,&source);if(result)goto abort;
    result=STALE;
    if(source.generation!=CONTEXT->generation || source.crc!=CONTEXT->library_crc || source.generation==0xffffffffu)goto abort;
    result=(u32)-12;if(gx9_lut_library_cancelled())goto abort;
    /* Preserve current per-cell opacity while the existing writer gate blocks
     * slider/selection mutations; only the replaced cell starts at100.
     */
    for(i=0;i<GX9_LUT_CELLS;++i)if(((u32 *)(image+64u+i*GX9_LUT_SD_RECORD))[0])
        ((u32 *)(image+64u+i*GX9_LUT_SD_RECORD))[1]=CONTEXT->opacity[i];
    record=image+64u+(job->cell-1u)*GX9_LUT_SD_RECORD;
    ((void *(*)(void *,u32,u32))0x04177185u)(record,0,GX9_LUT_SD_RECORD);
    if(job->format) {
    ((u32 *)record)[0]=1u;((u32 *)record)[1]=100u;
    ((u32 *)record)[2]=~gx9_lut_crc32_update(0xffffffffu,(void *)job->payload,GX9_LUT_PAYLOAD);
    /* Directory kind1=VLT/2=CUBE; existing SD format1=CUBE/2=VLT. */
    ((u32 *)record)[3]=job->format==1u?2u:1u;copy(record+16,(void *)job->title,16u);
    copy(record+32,(void *)job->payload,GX9_LUT_PAYLOAD);
    }
    gx9_lut_sd_header(image,source.generation+1u);file=source.file==0u?1u:0u;
    result=write_image(file,image,0u);if(result)goto abort;
    result=verify_image(file,image,0u);if(result)goto abort;
    /* Cancellation can still leave an invalid inactive file, never a newly
     * committed library. After the header write begins, finish publication.
     */
    result=(u32)-12;if(gx9_lut_library_cancelled())goto abort;
    result=write_image(file,image,1u);if(result)goto abort;
    result=verify_image(file,image,1u);if(result)goto abort;
    result=(u32)gx9_lut_sd_read(0u,slot,(void *)0,&source);if(result)goto abort;
    if(source.file!=file || source.generation!=CONTEXT->generation+1u || source.crc!=((const u32 *)image)[10]){
        result=STALE;goto abort;
    }
    /* Fixed pending metadata and claimed slot outlive parser staging. Keep
     * the writer gate until original UI completion publishes that metadata.
     */
    job->slot=slot;job->phase=GX9_LUT_IMPORT_PUBLISH;job->payload=0;job->status=0;
    check=(u32)gx9_lut_image_lease_close(&job->lease);
    job->close_status=check; /* Retain an actual refused lease for cleanup. */
    return 0;
abort:
    gx9_lut_snapshot_abort(STATE,slot);job->status=result;
    return (int)result;
}
int gx9_lut_sd_publish(struct gx9_lut_import *job) {
    if(!job || job->phase!=GX9_LUT_IMPORT_PUBLISH || job->slot>=3u)return BAD;
    /* Import does not select a Photo Style on a filesystem task. The UI
     * already applied Standard before confirmation. The new cell is now
     * available for the normal Photo Style selector, like GM5's Library.
     */
    if(!gx9_lut_snapshot_commit(STATE,job->slot,PENDING->generation,0u,0u))return BUSY;
    gx9_lut_commit_library();CONTEXT->selected=0u;CONTEXT->error=0;
    gx9_lut_tuning_clear(job->cell);
    __atomic_store_n(&CONTEXT->suspended,0u,__ATOMIC_RELAXED);
    gx9_lut_settings_save();job->phase=0u;
    __atomic_store_n(&STATE->writer_gate,0u,__ATOMIC_RELEASE);return 0;
}

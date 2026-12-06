/* One tuning implementation, two settings policies. Native parameter apply
 * accepts17 as a transient adjustment target; its saved-record store rejects
 * style>=17 BEFORE either USER path. It still updates the original control
 * bytes and posts the normal native processing notification. Thus Standard's
 * saved tuning never receives a LUT's independent values.
 */
#include "gx9_lut_persistence.h"
#include "gx9_lut_calls.h"
#include "gx9_lut_sd.h"
#include "gx9_lut_style_session.h"
#define P GX9_LUT_PERSIST
#define CONTEXT ((struct gx9_lut_context *)GX9_LUT_CONTEXT_ADDRESS)
#define IO ((u8 *)GX9_LUT_IO_ADDRESS)
#define MAGIC 0x32433947u
struct disk_record {u32 magic,sequence;struct gx9_lut_settings_record settings;u8 tuning[20];u32 reserved,crc;};
typedef char disk_record_is_64_bytes[sizeof(struct disk_record)==64u?1:-1];
static const char files[2][16]={"A:\\GX9V15.CF0","A:\\GX9V15.CF1"};
static u32 crc(const void *p,u32 n) {return ~gx9_lut_crc32_update(0xffffffffu,p,n);}
static void copy(void *to,const void *from,u32 n) {
    u32 i;for(i=0;i<n;++i)((u8 *)to)[i]=((const u8 *)from)[i];
}
static int valid_tuning(const u8 *p) {
    u32 i;for(i=0;i<20u;++i)if((p[i]&15u)>10u || (p[i]>>4)>10u)return 0;return 1;
}
void gx9_lut_persistence_prepare(void) {
    u32 i;P->sequence=P->dirty=P->error=0;
    for(i=0;i<20u;++i)P->tuning[i]=P->saved[i]=0x55u;
}
u32 gx9_lut_tuning_value(u32 cell,u32 parameter) {
    if(!cell || cell>10u || parameter>=4u)return 5u;
    return (P->tuning[(cell-1u)*2u+parameter/2u]>>((parameter&1u)*4u))&15u;
}
int gx9_lut_tuning_set(u32 cell,u32 parameter,u32 value) {
    u32 i,shift;
    if(!cell || cell>10u || parameter>=4u || value>10u)return 1;
    i=(cell-1u)*2u+parameter/2u;shift=(parameter&1u)*4u;
    P->tuning[i]=(u8)((P->tuning[i]&~(15u<<shift))|(value<<shift));return 0;
}
void gx9_lut_tuning_clear(u32 cell) {
    if(cell && cell<=10u)P->tuning[(cell-1u)*2u]=P->tuning[(cell-1u)*2u+1u]=0x55u;
}
void gx9_lut_tuning_apply(void) {
    const volatile u8 *control=(void *)0x06138149u;
    u32 i,value,cell=gx9_lut_selected_cell();
    if(!cell || !gx9_lut_ready() || *(const volatile u8 *)0x06138148u)return;
    for(i=0;i<4u;++i) {
        value=gx9_lut_tuning_value(cell,i);
        if(control[i]!=value)gx9_lut_original_style_parameter_apply(17u,i,value);
    }
}
void gx9_lut_tuning_snapshot(u32 restore) {
    if(restore)copy(P->tuning,P->saved,20u);else copy(P->saved,P->tuning,20u);
}
static int valid_disk(const struct disk_record *d,u32 generation,u32 body) {
    const struct gx9_lut_settings_record *r=&d->settings;
    u32 i;
    if(d->magic!=MAGIC || !d->sequence || d->reserved || d->crc!=crc(d,60u) ||
       r->magic!=GX9_LUT_SETTINGS_MAGIC || r->schema!=1u || r->selected>10u ||
       r->generation!=generation || r->library_crc!=body || r->crc!=crc(r,24u) || !valid_tuning(d->tuning))return 0;
    for(i=0;i<10u;++i)if(r->opacity[i]>100u)return 0;
    return 1;
}
int gx9_lut_settings_sd_read(struct gx9_lut_settings_record *record,u32 generation,u32 body) {
    struct disk_record disk;u32 i,fd,sequence=0;int found=0;
    for(i=0;i<2u;++i) {
        if(gx9_lut_store_open(files[i],GX9_SDK_FILE_READ,GX9_SDK_FILE_EXISTING,&fd))continue;
        if(gx9_lut_sd_transfer(fd,0u,64u)) {
            copy(&disk,IO,64u);
            if(valid_disk(&disk,generation,body) && disk.sequence>sequence) {
                sequence=disk.sequence;copy(record,&disk.settings,28u);copy(P->tuning,disk.tuning,20u);found=1;
            }
        }
        if(gx9_lut_sd_close(fd))return -10;
    }
    P->sequence=sequence;return found;
}
static int disk_io(u32 file,const struct disk_record *record,u32 operation) {
    u32 fd,result=0,close,i,n=operation==2u?4u:64u;
    if(gx9_lut_store_open(files[file],operation==3u?GX9_SDK_FILE_READ:GX9_SDK_FILE_READ_WRITE,
         operation==1u?GX9_SDK_FILE_REPLACE:GX9_SDK_FILE_EXISTING,&fd))return 1;
    copy(IO,record,64u);
    if(operation==1u)for(i=0;i<4u;++i)IO[i]=0;
    if(!gx9_lut_sd_transfer(fd,operation==3u?0u:1u,n))result=1;
    if(!result && operation==3u)for(i=0;i<64u;++i)if(IO[i]!=((const u8 *)record)[i])result=1;
    close=gx9_lut_sd_close(fd);return (int)(close?10u:result);
}
int gx9_lut_settings_sd_write(void) {
    struct disk_record disk;u32 zero=0,file;int error;
    struct gx9_lut_snapshot_state *state=(void *)GX9_LUT_SNAPSHOT_ADDRESS;
    if(((const struct gx9_lut_ui_state *)GX9_LUT_UI_ADDRESS)->settings_enabled<2u ||
       gx9_lut_style_session_active())return 2;
    if(!__atomic_compare_exchange_n(&state->writer_gate,&zero,1u,0,__ATOMIC_ACQUIRE,__ATOMIC_RELAXED))return 2;
    if(P->sequence==0xffffffffu){error=17;goto done;}
    disk.magic=MAGIC;disk.sequence=P->sequence+1u;disk.reserved=0;
    gx9_lut_settings_capture(&disk.settings);copy(disk.tuning,P->tuning,20u);disk.crc=crc(&disk,60u);
    file=disk.sequence&1u;error=disk_io(file,&disk,1u);
    /* The previous CF file is retained. Commit only the tag after the new
     * file has been closed. A complete CRC readback precedes acknowledgement.
     */
    if(!error)error=disk_io(file,&disk,2u);
    if(!error)error=disk_io(file,&disk,3u);
    if(!error){P->sequence=disk.sequence;P->dirty=0;}
done:
    __atomic_store_n(&state->writer_gate,0u,__ATOMIC_RELEASE);return error;
}

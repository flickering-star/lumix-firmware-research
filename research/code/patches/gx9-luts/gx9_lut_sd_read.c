/* Native GX9 file APIs first; working GM5 bank recovery/CRC contract second.
 * No FAT implementation, filesystem hooks, new task or mutable reservation.
 */
#include "gx9_lut_sd.h"
#include "gx9_lut_settings.h"
#include "gx9_lut_persistence.h"
#define IO ((u8 *)GX9_LUT_IO_ADDRESS)
#define PENDING ((struct gx9_lut_pending *)GX9_LUT_PENDING_ADDRESS)
#define CONTEXT ((struct gx9_lut_context *)GX9_LUT_CONTEXT_ADDRESS)
typedef u32 (*open_fn)(u32,u32 *,const char *,u32,u32,u32);
typedef u32 (*transfer_fn)(u32,void *,u32,u32 *,u32,u32);
static const char paths[3][16]={"A:\\GX9V15.LU0","A:\\GX9V15.LU1","A:\\GX9V15.LUT"};
static u32 le32(const u8 *p) {return (u32)p[0]|((u32)p[1]<<8)|((u32)p[2]<<16)|((u32)p[3]<<24);}
static void put32(u8 *p,u32 v) {p[0]=(u8)v;p[1]=(u8)(v>>8);p[2]=(u8)(v>>16);p[3]=(u8)(v>>24);}
static u32 crc(const u8 *p,u32 n) {return ~gx9_lut_crc32_update(0xffffffffu,p,n);}
static void copy(u8 *to,const u8 *from,u32 n) {
    /* Original ARM aligned-copy entry, used by native03f9de6e. All callers
     * here have word-aligned image/IO/metadata/payload backing, not strings
     * at arbitrary offsets. Its return value is not a memcpy pointer ABI.
     */
    ((void (*)(void *,const void *,u32))0x041b4d0cu)(to,from,n);
}
static void sync(u32 n) {
    __asm__ volatile("dsb sy" ::: "memory");
    ((void (*)(u32,u32))0x04326778u)(GX9_LUT_IO_ADDRESS,n);
    __asm__ volatile("dsb sy" ::: "memory");
}
static u32 open_index(const char *path,u32 mode,u32 create,u32 *fd,u32 expected_drive,u32 wanted) {
    u32 drive=0;int index;const char *relative=0;
    if (!path || !fd) return 4;
    /* Match ORIGINAL fopen03f9dc88: its helper03f9dc58 returns a drive INDEX
     * and relative path;04179b28 supplies the registered drive consumed by
     * SDK Open.040ebb48 is a different, low-level parser and bypasses the
     * registration lookup. Do not assume its computed value is the current
     * registered SDK drive; original fopen obtains that value explicitly.
     */
    index=((int (*)(const char *,const char **))0x03f9dc59u)(path,&relative);
    if (index!=(int)wanted || !relative || ((u32 (*)(u32,u32 *))0x04179b29u)((u32)index,&drive) ||
        !drive || (expected_drive && drive!=expected_drive)) return 4;
    return ((open_fn)0x04178701u)(drive,fd,relative,mode,create,0u);
}
u32 gx9_lut_file_open(const char *path,u32 mode,u32 create,u32 *fd,u32 expected_drive) {
    return open_index(path,mode,create,fd,expected_drive,0u);
}
u32 gx9_lut_store_open(const char *name,u32 mode,u32 create,u32 *fd) {
    char path[16];u32 i,internal;
    if(!name)return 4;
    for(i=0;i<sizeof(path);++i){path[i]=name[i];if(!name[i])break;}
    if(i==sizeof(path) || i<3u || path[0]!='A' || path[1]!=':' || path[2]!='\\')return 4;
    internal=((const struct gx9_lut_ui_state *)GX9_LUT_UI_ADDRESS)->settings_enabled==3u;
    if(internal) {
        if(!gx9_lut_internal_prepare())return 4;
        path[0]='B';
    }
    return open_index(path,mode,create,fd,0u,internal);
}
u32 gx9_lut_sd_open(u32 file,u32 mode,u32 create,u32 *fd) {
    return file<3u?gx9_lut_store_open(paths[file],mode,create,fd):4u;
}
u32 gx9_lut_sd_close(u32 fd) {
    /* Original SDK Close balances its Open bookkeeping. Native Close may
     * consume/recycle a handle even on error. Invoke it once, never retry fd.
     */
    return ((u32 (*)(u32,u32))0x04178837u)(fd,0u);
}
int gx9_lut_sd_transfer(u32 fd,u32 write,u32 count) {
    u32 actual=0,result;
    if (count>2048u || write>1u) return 0;
    sync(count);
    result=((transfer_fn)(write?0x041789ebu:0x04178929u))(fd,IO,count,&actual,0u,0u);
    sync(count);
    return !result && actual==count;
}
static int end(u32 fd) {
    u32 actual=0,result;sync(1u);
    result=((transfer_fn)0x04178929u)(fd,IO,1u,&actual,0u,0u);sync(1u);
    return (!result || result==GX9_NATIVE_FILE_EOF) && !actual;
}
static int header(void) {
    u32 i;
    if (le32(IO)!=0x4c395847u || le32(IO+4)!=0x00325455u || le32(IO+8)!=64u ||
        le32(IO+12)!=0x00395847u || le32(IO+16)!=0x105u || le32(IO+20)!=10u ||
        le32(IO+24)>10u || !le32(IO+28) || le32(IO+32)!=GX9_LUT_SD_RECORD ||
        le32(IO+36)!=GX9_LUT_CELLS*GX9_LUT_SD_RECORD || crc(IO,44)!=le32(IO+44)) return 0;
    for (i=48;i<64u;++i) if (IO[i]) return 0;
    return 1;
}
void gx9_lut_sd_header(u8 *image,u32 generation) {
    put32(image+24,0u);put32(image+28,generation);
    put32(image+40,crc(image+64,GX9_LUT_CELLS*GX9_LUT_SD_RECORD));put32(image+44,crc(image,44));
}
static int read_file(const struct gx9_lut_sd_source *source,u32 cell,u32 buffer,u8 *image) {
    struct gx9_lut_pending *p=PENDING;u32 fd=0,i,j,flag,percent,kind,wanted,got;
    u32 selected,requested,body=0xffffffffu,left,n,offset,error=6,check;
    if (gx9_lut_sd_open(source->file,GX9_SDK_FILE_READ,GX9_SDK_FILE_EXISTING,&fd)) return 5;
    if (!gx9_lut_sd_transfer(fd,0u,64u) || !header() ||
        le32(IO+28)!=source->generation || le32(IO+40)!=source->crc) goto close;
    selected=le32(IO+24);requested=cell==0xffffffffu?selected:cell;
    ((void *(*)(void *,u32,u32))0x04177185u)(p,0,sizeof(*p));
    p->selected=requested;p->generation=source->generation;p->library_crc=source->crc;
    if (image) copy(image,IO,64u);
    for (i=0;i<GX9_LUT_CELLS;++i) {
        if (!gx9_lut_sd_transfer(fd,0u,32u)) goto close;
        body=gx9_lut_crc32_update(body,IO,32u);
        flag=le32(IO);percent=le32(IO+4);wanted=le32(IO+8);kind=le32(IO+12);
        if (flag>1u || percent>100u || kind>2u) goto close;
        if (!flag) {for(j=0;j<32u;++j)if(IO[j])goto close;}
        else {
            for(j=16;j<32u && IO[j];++j)if(IO[j]<32u || IO[j]>126u)goto close;
            if(j==16u || j==32u)goto close;
            for(;j<32u;++j)if(IO[j])goto close;
            p->mask|=1u<<i;p->opacity[i]=(u8)percent;
            copy(p->names[i],IO+16,16u);
        }
        if(image)copy(image+64u+i*GX9_LUT_SD_RECORD,IO,32u);
        got=0xffffffffu;left=GX9_LUT_PAYLOAD;offset=0;
        while(left) {
            n=left>2048u?2048u:left;
            if(!gx9_lut_sd_transfer(fd,0u,n))goto close;
            got=gx9_lut_crc32_update(got,IO,n);body=gx9_lut_crc32_update(body,IO,n);
            if(!flag){for(j=0;j<n;++j)if(IO[j])goto close;}
            if(image)copy(image+96u+i*GX9_LUT_SD_RECORD+offset,IO,n);
            if(flag && requested==i+1u)copy(CONTEXT->payload[buffer]+offset,IO,n);
            offset+=n;left-=n;
        }
        if(flag && (~got!=wanted || (image && !gx9_lut_payload_valid(image+96u+i*GX9_LUT_SD_RECORD))))goto close;
    }
    if(~body!=source->crc || (selected && !(p->mask&(1u<<(selected-1u)))) || !end(fd))goto close;
    /* Missing requested cell is a selection error, not a corrupt bank. Never
     * resurrect a cell cleared in the newest valid library from an older copy.
     */
    error=11;
    if(!requested || ((p->mask&(1u<<(requested-1u))) && gx9_lut_payload_valid(CONTEXT->payload[buffer])))error=0;
close:
    check=gx9_lut_sd_close(fd);if(check)return 10;
    return (int)error;
}
int gx9_lut_sd_read(u32 cell,u32 buffer,u8 *image,struct gx9_lut_sd_source *source) {
    struct gx9_lut_sd_source candidates[3],swap;u32 i,j,count=0,opened=0,missing=0,fd=0,ok;int result;
    if(buffer>=3u || (cell>GX9_LUT_CELLS && cell!=0xffffffffu) || ((u32)image&3u))return 4;
    for(i=0;i<3u;++i) {
        ok=gx9_lut_sd_open(i,GX9_SDK_FILE_READ,GX9_SDK_FILE_EXISTING,&fd);
        /* Original SDK Open explicitly retries A405 with CREATE for its
         * append policy. Here it means a missing saved file, independently
         * of permissions, mount, media or transfer errors. Only three exact
         * missing-file results initialize a fresh library. This applies to
         * plugin SD storage as well as baked internal storage; requiring an
         * existing SD seed otherwise prevents a plugin's first import.
         */
        if(ok){if(ok==0xa405u)++missing;continue;}
        ++opened;
        ok=gx9_lut_sd_transfer(fd,0u,64u) && header();
        if(ok){candidates[count].file=i;candidates[count].generation=le32(IO+28);candidates[count].crc=le32(IO+40);}
        if(gx9_lut_sd_close(fd))return 10;
        if(ok)++count;
    }
    for(i=0;i<count;++i)for(j=i+1u;j<count;++j) {
        if(candidates[i].generation==candidates[j].generation && candidates[i].crc!=candidates[j].crc)return 12;
        if(candidates[j].generation>candidates[i].generation){swap=candidates[i];candidates[i]=candidates[j];candidates[j]=swap;}
    }
    for(i=0;i<count;++i) {
        result=read_file(&candidates[i],cell,buffer,image);
        if(!result || result==11){if(source)*source=candidates[i];return result;}
        if(result==10)return result;
    }
    /* Each failed Open already resolved and checked the selected native
     * registration. A missing/unmounted drive returns4, not A405. Do not
     * substitute empty data for corrupt/opened files or other I/O errors.
     * This synthesizes RAM metadata only; import/Clear owns the first write.
     */
    if(!count && !opened && missing==3u &&
       (((const struct gx9_lut_ui_state *)GX9_LUT_UI_ADDRESS)->settings_enabled==2u ||
        ((const struct gx9_lut_ui_state *)GX9_LUT_UI_ADDRESS)->settings_enabled==3u)) {
        ((void *(*)(void *,u32,u32))0x04177185u)(PENDING,0,sizeof(*PENDING));
        PENDING->generation=1u;PENDING->library_crc=GX9_LUT_EMPTY_BODY_CRC;
        if(source){source->file=2u;source->generation=1u;source->crc=GX9_LUT_EMPTY_BODY_CRC;}
        if(image) {
            ((void *(*)(void *,u32,u32))0x04177185u)(image,0,GX9_LUT_SD_BYTES);
            ((u32 *)image)[0]=0x4c395847u;((u32 *)image)[1]=0x00325455u;
            ((u32 *)image)[2]=64u;((u32 *)image)[3]=0x00395847u;
            ((u32 *)image)[4]=0x105u;((u32 *)image)[5]=10u;
            ((u32 *)image)[8]=GX9_LUT_SD_RECORD;((u32 *)image)[9]=GX9_LUT_CELLS*GX9_LUT_SD_RECORD;
            gx9_lut_sd_header(image,1u);
        }
        return cell && cell!=0xffffffffu?11:0;
    }
    return 6;
}
int gx9_lut_read_cell(u32 cell,u32 buffer) {return gx9_lut_sd_read(cell,buffer,(void *)0,(void *)0);}

int gx9_lut_sd_refresh_prepare(u32 *slot) {
    struct gx9_lut_snapshot_state *state=(void *)GX9_LUT_SNAPSHOT_ADDRESS;
    int error;
    if (!slot || !gx9_lut_ready() || CONTEXT->mask || CONTEXT->selected ||
        !gx9_lut_snapshot_begin(state,slot)) return 2;
    error=gx9_lut_sd_read(0xffffffffu,*slot,(void *)0,(void *)0);
    if (!error) error=gx9_lut_settings_pending(*slot);
    if (error) gx9_lut_snapshot_abort(state,*slot);
    return error;
}
int gx9_lut_sd_refresh_publish(u32 slot) {
    struct gx9_lut_snapshot_state *state=(void *)GX9_LUT_SNAPSHOT_ADDRESS;
    struct gx9_lut_ui_state *ui=(void *)GX9_LUT_UI_ADDRESS;
    u32 cell=PENDING->selected;
    if (!gx9_lut_snapshot_commit(state,slot,PENDING->generation,cell,
            cell?PENDING->opacity[cell-1u]:0u)) return 2;
    gx9_lut_commit_library();CONTEXT->selected=cell;CONTEXT->error=0;
    ui->parameters[GX9_LUT_OPACITY_ROW].state=cell?ui->parameters[0].state:1u;
    __atomic_store_n(&CONTEXT->suspended,0u,__ATOMIC_RELAXED);
    __atomic_store_n(&state->writer_gate,0u,__ATOMIC_RELEASE);
    return 0;
}

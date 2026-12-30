/* Fixed GX9 1.5 native-file plugin entry, authored from the reviewed GX9
 * bindings. LumiMod's S5 loader is a design reference. Placement is supplied
 * by the builder; no original boot code is relocated. OS policy stays in the
 * SD plugin. This is an offline prototype, not an installed firmware patch.
 */
#include "gx9_native_plugin_loader.h"
#include "gx9_native_file_modes.h"
#if !defined(GX9_FIXED_CONTEXT) || !defined(GX9_FIXED_PHASE) || \
    !defined(GX9_FIXED_STAGE) || !defined(GX9_FIXED_CAPACITY) || \
    !defined(GX9_FIXED_WORK) || !defined(GX9_FIXED_DMA_SYNC) || \
    !defined(GX9_FIXED_CODE_SYNC) || !defined(GX9_FIXED_PLUGIN_SYNC)
#error Fixed placement/cache bindings must be supplied by the reviewed builder
#endif
#define INLINE static __attribute__((always_inline)) inline
#define CONTEXT ((struct gx9_native_plugin_loader *)GX9_FIXED_CONTEXT)
#define IO (CONTEXT->io)
#define PHASE (*(volatile u32 *)GX9_FIXED_PHASE)
#define DIAG_PREP_RC (*(volatile u32 *)(GX9_FIXED_PHASE + 4u))
#define DIAG_OPEN_RC (*(volatile u32 *)(GX9_FIXED_PHASE + 8u))

typedef u32 (*parse_fn)(const char *,u32 *,const char **,u16 *);
typedef u32 (*open_fn)(u32,u32 *,const char *,u32);
typedef u32 (*read_fn)(u32,void *,u32,u32,u32,u32 *);
typedef u32 (*close_fn)(u32,u32);

INLINE u32 le32(const u8 *p) {
    return (u32)p[0]|((u32)p[1]<<8)|((u32)p[2]<<16)|((u32)p[3]<<24);
}
INLINE int read_exact(u32 fd,u32 count) {
    u32 status[2]={0,0},result;
    ((void (*)(void *,u32))GX9_FIXED_DMA_SYNC)(IO,count);
    result=((read_fn)0x03fef621u)(fd,IO,0,count,0,status);
    ((void (*)(void *,u32))GX9_FIXED_DMA_SYNC)(IO,count);
    return !result && (!(status[0]>>16) || (status[0]>>16)==0xa006u) && status[1]==count;
}

u32 gx9_plugin_fixed_start(void *unused) {
    struct gx9_native_plugin_loader *b=CONTEXT;
    u32 drive=0x18dcd3d8u,prepared_drive=0,route=0;
    u32 fd=0,payload,entry,flags,wanted,offset,i,crc;
    const char *relative=0;
    u16 index=0xffffu;
    volatile u32 path[4];
    u8 *dst=(u8 *)GX9_FIXED_STAGE;
    (void)unused;
    b->error=b->loaded_bytes=b->entry=0;b->plugin_status=0;b->api.image_bytes=0;
    PHASE=0;DIAG_PREP_RC=0;DIAG_OPEN_RC=0;
    if (*(const volatile u32 *)0x04027808u!=0x8b40486au ||
        *(const volatile u32 *)0x040279b4u!=0x03f18000u ||
        *(const volatile u32 *)0x04200494u!=0x1651f240u) return 0;
    PHASE=1;
    if (((u32 (*)(u32))0x040ebc85u)(0)!=1) return 0;
    if (((u32 (*)(u32,u32))0x04177b0fu)(drive,1)) {
        u32 attempt;
        for (attempt=0;attempt<2u;++attempt) {
            drive=0x18dcd3d8u;
            PHASE=2;
            DIAG_PREP_RC=((u32 (*)(u32 *,u32,u32))0x04179d07u)(&drive,0,0);
            PHASE=3;
            if (drive==0x18dcd3d8u) prepared_drive=drive;
            if (drive==0x18dcd3d8u && !((u32 (*)(u32,u32))0x04177b0fu)(drive,1)) break;
            if (prepared_drive) {
                ((u32 (*)(u32))0x04179e73u)(prepared_drive);
                prepared_drive=0;
            }
            if (!attempt) ((void (*)(u32))0x041b2f35u)(30u);
        }
        b->error=1;
        if (drive!=0x18dcd3d8u || ((u32 (*)(u32,u32))0x04177b0fu)(drive,1)) goto out;
    }
    PHASE=4;
    /* A:\\GX9V15.PLG. A different camera/version must use its own name and
     * matching header identifiers; a filename change alone is insufficient. */
    path[0]=0x475c3a41u;path[1]=0x31563958u;path[2]=0x4c502e35u;path[3]=0x00000047u;
    b->error=2;
    if (((parse_fn)0x040ebb49u)((const char *)path,&drive,&relative,&index) ||
        !drive || !relative || index) goto out;
    b->error=3;
    DIAG_OPEN_RC=((open_fn)0x0409a0a5u)(drive,&fd,relative,GX9_NATIVE_FILE_READ_EXISTING);
    if (DIAG_OPEN_RC) goto out;
    b->error=4;
    if (!read_exact(fd,64)) goto close;
    b->error=5;
    payload=le32(IO+16);entry=le32(IO+20);wanted=le32(IO+40);flags=le32(IO+44);
    if (le32(IO)!=0x53395847u || le32(IO+4)!=0x31303044u ||
        le32(IO+8)!=2u || le32(IO+12)!=64u || flags>1u ||
        payload<(flags?2u:4u) || payload>GX9_FIXED_CAPACITY ||
        entry>payload-(flags?2u:4u) || (entry&(flags?1u:3u)) ||
        le32(IO+24)!=GX9_SD_PLUGIN_PROFILE_15 || le32(IO+28)!=0x00395847u ||
        le32(IO+32) || le32(IO+36) ||
        (le32(IO+48) && le32(IO+48)!=GX9_FIXED_STAGE)) goto close;
    for (i=52;i<64;++i) if (IO[i]) goto close;
    b->error=4;
    for (offset=0;offset<payload;) {
        u32 count=payload-offset;
        if (count>sizeof(b->io)) count=sizeof(b->io);
        if (!read_exact(fd,count)) goto close;
        for (i=0;i<count;++i) dst[offset+i]=IO[i];
        offset+=count;
    }
    crc=0xffffffffu;
    for (offset=0;offset<payload;++offset) {
        crc^=dst[offset];
        for (i=0;i<8;++i) crc=(crc>>1)^(0xedb88320u&((u32)0-(crc&1u)));
    }
    b->error=(~crc==wanted)?0u:6u;
close:
    if (((close_fn)0x04098137u)(fd,0) && !b->error) b->error=7;
    if (b->error) goto out;
    /* Fixed destinations/capacity are compile-time constants. SD header
     * bounds/CRC stay runtime checks; immutable layout relationships are
     * checked by the builder. Recreate all plugin API fields before entry.
     */
    b->api.abi=GX9_SD_PLUGIN_ABI;b->api.bytes=sizeof(b->api);
    b->api.firmware_profile=GX9_SD_PLUGIN_PROFILE_15;b->api.flags=1;
    b->api.image_address=GX9_FIXED_STAGE;b->api.image_bytes=b->loaded_bytes=payload;
    b->api.card_sectors=0;b->api.read_sector=0;b->api.cookie=0;
    b->api.sync_code=(void *)GX9_FIXED_PLUGIN_SYNC;
    b->api.workspace_address=GX9_FIXED_WORK;b->api.workspace_bytes=64;
    b->entry=(GX9_FIXED_STAGE+entry)|flags;
    ((void (*)(void *,u32))GX9_FIXED_CODE_SYNC)(dst,payload);
    /* Wait for postboot1 (0x047f0000..0x04c30000) to finish loading from NAND
     * before entering the plugin so LUT plugins can safely check/bind postboot1
     * addresses. 0x0407e49c(2, -1) uses TWF_ANDW (mode 0, non-clearing), so
     * stock boot's later wait in 0x0407e4e4 still sees bit 2 set.
     */
    PHASE=5;
    ((u32 (*)(u32,u32))0x0407e49du)(2u,0xffffffffu);
    PHASE=6;
    b->plugin_status=((gx9_sd_plugin_entry)b->entry)(&b->api);
    route=GX9_SD_BOOT_PLUGIN;
out:
    /* Mirror the original updater's prepare/release pair. Keep native file
     * services alive while the plugin runs; release only our preparation if
     * it returns. A drive that was already ready belongs to stock startup.
     * The original updater also releases its output drive on preparation or
     * file failure. Never use the path parser's output as ownership state.
     */
    if (prepared_drive && ((u32 (*)(u32))0x04179e73u)(prepared_drive) && !b->error)
        b->error=8;
    return route;
}

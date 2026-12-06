/* Minimal file-service-based GX9 SD plugin loader, not wired into firmware.
 * LumiMod's S5 resident loader is a design reference; native addresses and
 * ABIs here are independently traced in GX9 1.5. See gx9-lumimod-reference.md.
 * Container layout is our existing64-byte GX9SD001 plugin format. This code
 * has no FAT implementation, OS filename, settings write or shutdown policy.
 */
#include "gx9_native_plugin_loader.h"
#define INLINE static __attribute__((always_inline)) inline

INLINE u32 le32(const u8 *p) {
    return (u32)p[0]|((u32)p[1]<<8)|((u32)p[2]<<16)|((u32)p[3]<<24);
}
INLINE int end(u32 start,u32 bytes,u32 *result) {
    *result=start+bytes;
    return bytes && *result>start;
}
INLINE int overlap(u32 a,u32 ae,u32 b,u32 be) {return a<be && b<ae;}
INLINE u32 crc32(const u8 *p,u32 bytes) {
    u32 value=0xffffffffu,i;
    while (bytes--) {
        value^=*p++;
        for (i=0;i<8;++i) value=(value>>1)^(0xedb88320u&((u32)0-(value&1u)));
    }
    return ~value;
}

INLINE int read_exact(struct gx9_native_plugin_loader *b,u32 fd,u32 bytes) {
    u32 status[2]={0,0},result;
    b->ops->dma_sync(b->io,bytes);
    result=b->ops->read(fd,b->io,0,bytes,0,status);
    b->ops->dma_sync(b->io,bytes);
    /* FAT read may report its normal end-of-file detailA006 even when the
     * requested final bytes were all delivered. Result and exact count remain
     * mandatory; the low status halfword contains separate operation flags.
     */
    return !result && (!(status[0]>>16) || (status[0]>>16)==0xa006u) && status[1]==bytes;
}

u32 gx9_native_plugin_load(struct gx9_native_plugin_loader *b) {
    u32 self_end,stage_end,work_end,ops_end,drive=0,fd=0,payload,offset,entry,flags,wanted,i;
    u16 index=0xffffu;
    const char *relative=0;
    const struct gx9_native_plugin_ops *ops;
    u8 *dst;
    /* Explicit volatile words keep the only path in this caller's stack;
     * there is no external literal-string pool or memcpy dependency.
     */
    volatile u32 path[4];
    if (!b || ((u32)b&63u) || !end((u32)b,sizeof(*b),&self_end)
            || b->abi!=GX9_NATIVE_PLUGIN_LOADER_ABI) return 0;
    b->error=b->loaded_bytes=b->entry=0;b->plugin_status=0;
    b->api.image_bytes=0;
    ops=b->ops;dst=(u8 *)b->api.image_address;
    if (b->api.abi!=GX9_SD_PLUGIN_ABI || b->api.bytes!=sizeof(b->api)
            || b->api.firmware_profile!=GX9_SD_PLUGIN_PROFILE_15
            || !(b->api.flags&GX9_SD_PLUGIN_NATIVE_SERVICES_ACTIVE)
            || !ops || ((u32)ops&3u) || !end((u32)ops,sizeof(*ops),&ops_end)
            || !ops->parse_path || !ops->open || !ops->read || !ops->close
            || !ops->dma_sync || !ops->code_sync
            || !dst || ((u32)dst&3u) || b->staging_bytes<4
            || !end((u32)dst,b->staging_bytes,&stage_end)
            || !b->api.workspace_address || (b->api.workspace_address&3u)
            || b->api.workspace_bytes<16
            || !end(b->api.workspace_address,b->api.workspace_bytes,&work_end)
            || overlap((u32)b,self_end,(u32)dst,stage_end)
            || overlap((u32)b,self_end,b->api.workspace_address,work_end)
            || overlap((u32)dst,stage_end,b->api.workspace_address,work_end)
            || overlap((u32)ops,ops_end,(u32)b,self_end)
            || overlap((u32)ops,ops_end,(u32)dst,stage_end)
            || overlap((u32)ops,ops_end,b->api.workspace_address,work_end)) {b->error=1;return 0;}
    path[0]=0x4c5c3a41u;path[1]=0x58494d55u;path[2]=0x2e474c50u;path[3]=0x004e4942u;
    if (ops->parse_path((const char *)path,&drive,&relative,&index) || !drive || !relative || index!=0) {
        b->error=2;return 0;
    }
    /* Existing/read-only: no create, truncate, append or media-write mode. */
    if (ops->open(drive,&fd,relative,0x0401u)) {b->error=3;return 0;}
    b->error=4;
    if (!read_exact(b,fd,64)) goto close;
    b->error=5;
    payload=le32(b->io+16);entry=le32(b->io+20);flags=le32(b->io+44);
    wanted=le32(b->io+40);
    if (le32(b->io)!=0x53395847u || le32(b->io+4)!=0x31303044u
            || le32(b->io+8)!=2u || le32(b->io+12)!=64u
            || flags>1u || payload<(flags?2u:4u) || payload>b->staging_bytes
            || entry>payload-(flags?2u:4u) || (entry&(flags?1u:3u))
            || le32(b->io+24) || le32(b->io+28) || le32(b->io+32) || le32(b->io+36)
            || (le32(b->io+48) && le32(b->io+48)!=(u32)dst)) goto close;
    for (i=52;i<64;++i) if (b->io[i]) goto close;
    b->error=4;
    for (offset=0;offset<payload;) {
        u32 bytes=payload-offset;
        if (bytes>sizeof(b->io)) bytes=sizeof(b->io);
        if (!read_exact(b,fd,bytes)) goto close;
        for (i=0;i<bytes;++i) dst[offset+i]=b->io[i];
        offset+=bytes;
    }
    b->error=6;
    if (crc32(dst,payload)!=wanted) goto close;
    b->error=0;
close:
    /* Close and release the native filesystem operation before plugin entry,
     * including nonreturning OS takeover. Never leave a file open across it.
     */
    if (ops->close(fd,0) && !b->error) b->error=7;
    if (b->error) return 0;
    b->api.image_bytes=b->loaded_bytes=payload;
    b->entry=((u32)dst+entry)|flags;
    ops->code_sync(dst,payload);
    b->plugin_status=((gx9_sd_plugin_entry)b->entry)(&b->api);
    return GX9_SD_BOOT_PLUGIN;
}

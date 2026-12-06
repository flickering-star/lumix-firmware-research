/* LUT-specific SD delivery, using ORIGINAL GX9 file APIs. The unchanged
 * resident boot loader loads/CRCs only this4KiB prefix, then closes its file
 * before entering here. Shared code follows as a fixed, CRC-bound trailer.
 * First pass checks ALL source CRCs and all destination preimages before any
 * write. Second pass rechecks each chunk against the first pass before copy.
 * File/read/close failure leaves only inactive authored padding; original LUT
 * call sites and UI stay untouched unless the complete install closes cleanly.
 * Both baked and plugin forms carry the SAME linked sections. On success a
 * required tail call retires this temporary code before shared initialization:
 * the initializer returns directly to the resident loader. The API descriptor
 * belongs to that resident loader, never this prefix's stack or workspace.
 * No native boot routine is moved, and no allocator or FAT parser is added.
 */
#include "gx9_lut_core.h"
#include "gx9_native_file_modes.h"
#if !defined(GX9_PATCH_BLOB_BYTES) || !defined(GX9_PATCH_BLOB_CRC) || \
    !defined(GX9_PATCH_SLICE_COUNT) || !defined(GX9_PATCH_MAIN_SLICES) || \
    !defined(GX9_PATCH_LIBRARY_SLICES) || !defined(GX9_PATCH_IMPORT_SLICES) || \
    !defined(GX9_PATCH_ASSET_SLICES) || !defined(GX9_LUT_INSTALL_API_ADDRESS)
#error Fixed code slices, trailer length and CRC are required
#endif
#if GX9_PATCH_MAIN_SLICES < 1 || GX9_PATCH_MAIN_SLICES > 3 || \
    GX9_PATCH_LIBRARY_SLICES < 1 || GX9_PATCH_LIBRARY_SLICES > 2 || \
    GX9_PATCH_IMPORT_SLICES < 1 || GX9_PATCH_IMPORT_SLICES > 2 || \
    GX9_PATCH_ASSET_SLICES < 1 || GX9_PATCH_ASSET_SLICES > 2 || \
    GX9_PATCH_SLICE_COUNT != GX9_PATCH_MAIN_SLICES+1+GX9_PATCH_LIBRARY_SLICES+GX9_PATCH_IMPORT_SLICES+GX9_PATCH_ASSET_SLICES
#error Only bounded main/directory/Library/import/readonly-asset slices may be installed
#endif
#define INLINE static __attribute__((always_inline)) inline
#define STAGE 0x04773000u
#define PREFIX 4096u
#define IO ((u8 *)(STAGE+PREFIX))
#define IO_BYTES 2048u
#define HEADER_WORDS (4u+4u*GX9_PATCH_SLICE_COUNT)
#define MAX_CHUNKS (GX9_PATCH_SLICE_COUNT*2u)
typedef u32 (*parse_fn)(const char *,u32 *,const char **,u16 *);
typedef u32 (*open_fn)(u32,u32 *,const char *,u32);
typedef u32 (*read_fn)(u32,void *,u32,u32,u32,u32 *);
typedef u32 (*close_fn)(u32,u32);

INLINE u32 crc(u32 value,const u8 *p,u32 count) {
    u32 i;
    while (count--) {
        value^=*p++;
        for (i=0;i<8u;++i) value=(value>>1)^(0xedb88320u&((u32)0-(value&1u)));
    }
    return value;
}
INLINE int read_exact(u32 fd,u32 count) {
    u32 status[2]={0,0},result;
    __asm__ volatile("dsb sy" ::: "memory");
    ((void (*)(u32,u32))0x04326778u)((u32)IO,count);
    result=((read_fn)0x03fef621u)(fd,IO,0,count,0,status);
    ((void (*)(u32,u32))0x04326778u)((u32)IO,count);
    __asm__ volatile("dsb sy" ::: "memory");
    return !result && (!(status[0]>>16) || (status[0]>>16)==0xa006u) && status[1]==count;
}
INLINE int record_valid(const u32 *r,u32 i,u32 offset) {
    u32 start=GX9_LUT_IMAGE_ADDRESS,capacity=GX9_LUT_CODE_BYTES,index=i;
    if (i==GX9_PATCH_MAIN_SLICES) {start=GX9_LUT_DIRECTORY_CODE_ADDRESS;capacity=GX9_LUT_DIRECTORY_CODE_BYTES;index=0;}
    else if (i>GX9_PATCH_MAIN_SLICES) {
        index=i-GX9_PATCH_MAIN_SLICES-1u;
        start=GX9_LUT_LIBRARY_CODE_ADDRESS;capacity=GX9_LUT_LIBRARY_CODE_BYTES;
        if (index>=GX9_PATCH_LIBRARY_SLICES) {
            index-=GX9_PATCH_LIBRARY_SLICES;
            start=GX9_LUT_IMPORT_CODE_ADDRESS;capacity=GX9_LUT_IMPORT_CODE_BYTES;
            if (index>=GX9_PATCH_IMPORT_SLICES) {
                index-=GX9_PATCH_IMPORT_SLICES;
                start=GX9_LUT_ASSETS_ADDRESS;capacity=GX9_LUT_ASSETS_BYTES;
            }
        }
    }
    return r[0]==start+index*4096u && r[1]==offset && r[2] && r[2]<=4096u &&
        index*4096u<capacity && r[2]<=capacity-index*4096u &&
        offset<=GX9_PATCH_BLOB_BYTES && r[2]<=GX9_PATCH_BLOB_BYTES-offset;
}
int gx9_lut_install(struct gx9_sd_plugin_api *api) {
    u32 head[HEADER_WORDS],chunk_crc[MAX_CHUNKS];
    u32 pass,drive=0,fd=0,offset,count,i,j,k,all_ff,equal,whole,part,prefix_crc,chunk=0;
    u32 running_crc,error;
    const char *relative=0;u16 path_index=0xffffu;
    volatile u32 path[4];
    if ((u32)api!=GX9_LUT_INSTALL_API_ADDRESS ||
        api->abi!=GX9_SD_PLUGIN_ABI || api->bytes!=sizeof(*api) ||
        api->firmware_profile!=GX9_SD_PLUGIN_PROFILE_15 ||
        !(api->flags&GX9_SD_PLUGIN_NATIVE_SERVICES_ACTIVE) || !api->sync_code ||
        api->image_address!=STAGE || api->image_bytes!=PREFIX) return 1;
    if (*(const volatile u32 *)0x04027808u!=0x8b40486au ||
        *(const volatile u32 *)0x04200494u!=0x1651f240u ||
        *(const volatile u32 *)0x04693254u!=0x046851d4u ||
        *(const volatile u16 *)0x0403e87eu!=0xe92du ||
        *(const volatile u16 *)0x0403e880u!=0x41f0u ||
        *(const volatile u32 *)0x04046828u!=0x43f0e92du) return 2;
    running_crc=~crc(0xffffffffu,(const u8 *)STAGE,PREFIX);
    path[0]=0x475c3a41u;path[1]=0x31563958u;path[2]=0x4c502e35u;path[3]=0x00000047u;
    if (((parse_fn)0x040ebb49u)((const char *)path,&drive,&relative,&path_index) ||
        !drive || !relative || path_index) return 3;
    for (pass=0;pass<2u;++pass) {
        if (((open_fn)0x0409a0a5u)(drive,&fd,relative,GX9_NATIVE_FILE_READ_EXISTING)) return 4;
        error=5;if (!read_exact(fd,64u)) goto close;
        error=6;
        if (((u32 *)IO)[0]!=0x53395847u || ((u32 *)IO)[1]!=0x31303044u ||
            ((u32 *)IO)[2]!=2u || ((u32 *)IO)[3]!=64u || ((u32 *)IO)[4]!=PREFIX ||
            ((u32 *)IO)[5] || ((u32 *)IO)[6]!=GX9_SD_PLUGIN_PROFILE_15 ||
            ((u32 *)IO)[7]!=0x00395847u || ((u32 *)IO)[8] || ((u32 *)IO)[9] ||
            ((u32 *)IO)[10]!=running_crc || ((u32 *)IO)[11]!=1u || ((u32 *)IO)[12]!=STAGE) goto close;
        for (i=52u;i<64u;++i) if (IO[i]) goto close;
        prefix_crc=0xffffffffu;
        for (i=0;i<PREFIX;i+=IO_BYTES) {
            error=5;if (!read_exact(fd,IO_BYTES)) goto close;
            prefix_crc=crc(prefix_crc,IO,IO_BYTES);
        }
        error=6;if (~prefix_crc!=running_crc) goto close;
        error=5;if (!read_exact(fd,HEADER_WORDS*4u)) goto close;
        error=7;
        if (((u32 *)IO)[0]!=0x31503947u || ((u32 *)IO)[1]!=GX9_SD_PLUGIN_PROFILE_15 ||
            ((u32 *)IO)[2]!=GX9_PATCH_SLICE_COUNT || ((u32 *)IO)[3]!=GX9_PATCH_BLOB_BYTES) goto close;
        for (i=0;i<HEADER_WORDS;++i) {
            if (!pass) head[i]=((u32 *)IO)[i];
            else if (head[i]!=((u32 *)IO)[i]) goto close;
        }
        whole=crc(0xffffffffu,IO,HEADER_WORDS*4u);offset=HEADER_WORDS*4u;chunk=0;
        for (i=0;i<GX9_PATCH_SLICE_COUNT;++i) {
            const u32 *r=head+4u+i*4u;
            error=7;if (!record_valid(r,i,offset)) goto close;
            part=0xffffffffu;
            for (j=0;j<r[2];j+=count) {
                count=r[2]-j;if (count>IO_BYTES) count=IO_BYTES;
                error=5;if (!read_exact(fd,count)) goto close;
                part=crc(part,IO,count);whole=crc(whole,IO,count);
                error=8;if (chunk>=MAX_CHUNKS) goto close;
                if (!pass) {
                    all_ff=equal=1u;
                    for (k=0;k<count;++k) {
                        u8 before=((const volatile u8 *)(r[0]+j))[k];
                        if (before!=0xffu) all_ff=0;
                        if (before!=IO[k]) equal=0;
                    }
                    if (!all_ff && !equal) goto close;
                    chunk_crc[chunk]=~crc(0xffffffffu,IO,count);
                } else {
                    if (chunk_crc[chunk]!=~crc(0xffffffffu,IO,count)) goto close;
                    for (k=0;k<count;++k) ((volatile u8 *)(r[0]+j))[k]=IO[k];
                    api->sync_code(api->cookie,(void *)(r[0]+j),count);
                }
                ++chunk;
            }
            error=9;if (~part!=r[3]) goto close;
            offset+=r[2];
        }
        error=9;if (offset!=GX9_PATCH_BLOB_BYTES || ~whole!=GX9_PATCH_BLOB_CRC) goto close;
        error=0;
close:
        if (((close_fn)0x04098137u)(fd,0) && !error) error=10;
        if (error) return (int)error;
    }
    /* The resident loader does not consume these two API fields after return;
     * its separate loaded_bytes/entry diagnostics keep the prefix provenance.
     * Reuse its stable descriptor instead of passing a local object and leaving
     * an LR in code that the late Library workspace will overwrite. musttail
     * makes a compiler that cannot restore SP/LR before branching fail the build.
     */
    api->image_address=GX9_LUT_IMAGE_ADDRESS;api->image_bytes=GX9_LUT_IMAGE_BYTES;
    api->flags|=GX9_LUT_START_SD_ONLY;
    __attribute__((musttail)) return ((gx9_sd_plugin_entry)(GX9_LUT_IMAGE_ADDRESS|1u))(api);
}

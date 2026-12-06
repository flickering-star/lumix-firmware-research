/* Delivery glue only: copy the SAME code slices embedded by the firmware
 * builder. LUT/file/UI logic stays in the shared patch at canonical addresses.
 * No policy, bootloader, calibration or arbitrary address write is exposed.
 */
#include "gx9_lut_core.h"
#if !defined(GX9_PATCH_BLOB_BYTES) || !defined(GX9_PATCH_BLOB_CRC) || !defined(GX9_PATCH_SLICE_COUNT) || \
    !defined(GX9_PATCH_MAIN_SLICES) || !defined(GX9_PATCH_LIBRARY_SLICES)
#error Exact shared patch blob length and CRC are required
#endif
#if GX9_PATCH_MAIN_SLICES < 1 || GX9_PATCH_MAIN_SLICES > 3 || \
    GX9_PATCH_LIBRARY_SLICES < 1 || GX9_PATCH_LIBRARY_SLICES > 2 || \
    GX9_PATCH_SLICE_COUNT != GX9_PATCH_MAIN_SLICES+1+GX9_PATCH_LIBRARY_SLICES
#error Only the fixed main, directory and separately bounded Library slices may be installed
#endif
#define INLINE static __attribute__((always_inline)) inline
#define STAGE 0x04773000u
#define BLOB_OFFSET 0x800u

INLINE u32 crc(const u8 *p,u32 n) {
    u32 value=0xffffffffu,i;
    while (n--) {
        value^=*p++;
        for (i=0;i<8u;++i) value=(value>>1)^(0xedb88320u&((u32)0-(value&1u)));
    }
    return ~value;
}

int gx9_lut_install(struct gx9_sd_plugin_api *api) {
    const u8 *blob=(const u8 *)(STAGE+BLOB_OFFSET);
    const u32 *head=(const u32 *)blob;
    struct gx9_sd_plugin_api shared;
    u32 i,j,destination,offset,bytes,all_ff,equal,expected,start,capacity;
    if (!api || api->abi!=GX9_SD_PLUGIN_ABI || api->bytes!=sizeof(*api) ||
        api->firmware_profile!=GX9_SD_PLUGIN_PROFILE_15 ||
        !(api->flags&GX9_SD_PLUGIN_NATIVE_SERVICES_ACTIVE) || !api->sync_code ||
        api->image_address!=STAGE || api->image_bytes>BLOB_OFFSET+GX9_PATCH_BLOB_BYTES+64u ||
        api->image_bytes<BLOB_OFFSET+GX9_PATCH_BLOB_BYTES) return 1;
    if (*(const volatile u32 *)0x04027808u!=0x8b40486au ||
        *(const volatile u32 *)0x04200494u!=0x1651f240u ||
        *(const volatile u16 *)0x0403e87eu!=0xe92du ||
        *(const volatile u16 *)0x0403e880u!=0x41f0u ||
        *(const volatile u32 *)0x04046828u!=0x43f0e92du) return 2;
    if (head[0]!=0x31503947u || head[1]!=GX9_SD_PLUGIN_PROFILE_15 || head[2]!=GX9_PATCH_SLICE_COUNT ||
        head[3]!=GX9_PATCH_BLOB_BYTES || crc(blob,GX9_PATCH_BLOB_BYTES)!=GX9_PATCH_BLOB_CRC) return 3;
    /* Validate ALL complete preimages before the first write. Only the fixed
     * main pages, resident slot and reviewed Library window are accepted. Identical bytes are idempotent;
     * different or partial patches are refused.
     */
    for (i=0;i<GX9_PATCH_SLICE_COUNT;++i) {
        const u32 *record=head+4u+4u*i;
        destination=record[0];offset=record[1];bytes=record[2];
        start=GX9_LUT_IMAGE_ADDRESS;capacity=GX9_LUT_CODE_BYTES;expected=start+0x1000u*i;
        if (i==GX9_PATCH_MAIN_SLICES) {
            start=expected=GX9_LUT_DIRECTORY_CODE_ADDRESS;capacity=GX9_LUT_DIRECTORY_CODE_BYTES;
        } else if (i>GX9_PATCH_MAIN_SLICES) {
            start=GX9_LUT_LIBRARY_CODE_ADDRESS;capacity=GX9_LUT_LIBRARY_CODE_BYTES;
            expected=start+0x1000u*(i-GX9_PATCH_MAIN_SLICES-1u);
        }
        if (destination!=expected || !bytes || bytes>0x1000u ||
            destination>start+capacity || bytes>start+capacity-destination ||
            offset<16u+16u*GX9_PATCH_SLICE_COUNT || offset>GX9_PATCH_BLOB_BYTES || bytes>GX9_PATCH_BLOB_BYTES-offset ||
            crc(blob+offset,bytes)!=record[3]) return 4;
        all_ff=equal=1u;
        for (j=0;j<bytes;++j) {
            u8 original=((const volatile u8 *)destination)[j];
            if (original!=0xffu) all_ff=0;
            if (original!=blob[offset+j]) equal=0;
        }
        if (!all_ff && !equal) return 5;
    }
    for (i=0;i<GX9_PATCH_SLICE_COUNT;++i) {
        const u32 *record=head+4u+4u*i;
        destination=record[0];offset=record[1];bytes=record[2];
        for (j=0;j<bytes;++j) ((volatile u8 *)destination)[j]=blob[offset+j];
        api->sync_code(api->cookie,(void *)destination,bytes);
    }
    for (i=0;i<sizeof(shared)/4u;++i) ((u32 *)&shared)[i]=((const u32 *)api)[i];
    shared.image_address=GX9_LUT_IMAGE_ADDRESS;shared.image_bytes=GX9_LUT_IMAGE_BYTES;
    return ((gx9_sd_plugin_entry)(GX9_LUT_IMAGE_ADDRESS|1u))(&shared);
}

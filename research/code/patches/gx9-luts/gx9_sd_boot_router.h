#ifndef GX9_SD_BOOT_ROUTER_H
#define GX9_SD_BOOT_ROUTER_H

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

#define GX9_SD_BOOT_ABI 0x31423947u
#define GX9_SD_BOOT_STOCK 0u
#define GX9_SD_BOOT_LINUX 1u
#define GX9_SD_BOOT_PLUGIN 2u
#define GX9_SD_BOOT_STANDALONE 3u

/* ARM EABI32. The platform owns this object and a disjoint staging interval.
 * read_sector reads exactly one 512-byte sector and returns zero on success.
 * sync_code must perform the platform's actual data/instruction-cache work.
 * A plugin receives plugin_api, preserves the ARM ABI and returns zero.
 * Linux and standalone return plans without executing the payload. Standalone
 * entry's low bit selects Thumb state. Core selection, stopping the native
 * RTOS/DMA, owned memory and the actual handoff belong to the platform adapter.
 */
struct gx9_sd_boot {
    u32 abi;
    int (*read_sector)(void *cookie,u32 lba,u8 *sector);
    void *cookie;
    u8 *staging;
    u32 staging_bytes;
    u32 card_sectors;
    u32 io_budget;
    void (*sync_code)(void *cookie,void *address,u32 bytes);
    void *plugin_api;
    u32 route,error,loaded_bytes,entry,dtb,dtb_bytes,initrd,initrd_bytes;
    u32 reads;
    u8 sector[512];
};

u32 gx9_sd_boot_route(struct gx9_sd_boot *boot);
#endif

/* First plugin integration test: GX9 1.5 live RAM policy0<->1, then return.
 * No settings-bank/flash operation. The original updater consumes a HALFWORD
 * at native03f1801a; the USB service alias83f1801a is not used as a C pointer.
 * The real SD loader/hook/API binding must be finished before a camera test.
 */
#include "gx9_sd_plugin.h"
#define INLINE static __attribute__((always_inline)) inline
#define POLICY 0x03f1801au
#define RESULT_MAGIC 0x31545047u /* GPT1 */

struct result {u32 magic,before,after,status;};

INLINE int overlap(u32 a,u32 end,u32 b,u32 bend) {return a<bend && b<end;}
INLINE void publish_policy(void) {
    u32 address=POLICY;
    __asm__ volatile("dsb sy\n\tmcr p15,0,%0,c7,c10,1\n\tdsb sy" :: "r"(address) : "memory");
}

int gx9_policy_toggle_plugin(struct gx9_sd_plugin_api *api) {
    u32 api_end,image_end,log_end;
    volatile u16 *policy=(volatile u16 *)POLICY;
    struct result *log;
    u16 before,after;
    if (!api || ((u32)api&3u) || (u32)api>0xffffffffu-sizeof(*api)) return 1;
    api_end=(u32)api+sizeof(*api);
    if (api->abi!=GX9_SD_PLUGIN_ABI || api->bytes!=sizeof(*api)
            || api->firmware_profile!=GX9_SD_PLUGIN_PROFILE_15
            || !(api->flags&GX9_SD_PLUGIN_NATIVE_SERVICES_ACTIVE)
            || !api->image_bytes || api->image_address>0xffffffffu-api->image_bytes
            || !api->workspace_address || (api->workspace_address&3u)
            || api->workspace_bytes<sizeof(*log)
            || api->workspace_address>0xffffffffu-sizeof(*log)) return 1;
    image_end=api->image_address+api->image_bytes;
    log_end=api->workspace_address+sizeof(*log);
    if (overlap(api->workspace_address,log_end,(u32)api,api_end)
            || overlap(api->workspace_address,log_end,api->image_address,image_end)
            || overlap(api->workspace_address,log_end,POLICY,POLICY+2u)) return 1;
    /* Exact reviewed1.5 policy-load/CMP instructions, their actual literal,
     * and the1.5 rootfs-cache marker. Refuse a different native layout.
     */
    if (*(const volatile u32 *)0x04027808u!=0x8b40486au
            || *(const volatile u32 *)0x0402780cu!=0xd0212801u
            || *(const volatile u32 *)0x040279b4u!=0x03f18000u
            || *(const volatile u32 *)0x04200494u!=0x1651f240u) return 2;
    before=*policy;
    if (before>1u) return 3;
    after=before^1u;
    *policy=after;
    publish_policy();
    if (*policy!=after) {
        *policy=before;
        publish_policy();
        return 4;
    }
    log=(struct result *)api->workspace_address;
    log->before=before;log->after=after;log->status=0;
    __asm__ volatile("dmb sy" ::: "memory");
    log->magic=RESULT_MAGIC;
    __asm__ volatile("dsb sy" ::: "memory");
    return 0;
}

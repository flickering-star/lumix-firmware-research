/* Shared GX9 1.5 initializer and transactional SD-library reader. Both baked
 * and plugin forms call this exact code. An inactive full-strength payload is
 * filled while native readers retain their old immutable slot. Native tuning
 * records and the original table-directory pointer retain their layout.
 */
#include "gx9_lut_calls.h"
#include "gx9_lut_style_session.h"
#include "gx9_lut_bind.h"
#include "gx9_lut_library_controller.h"
#include "gx9_lut_sd.h"
#include "gx9_lut_persistence.h"
#ifndef GX9_LUT_ENABLE_NATIVE_UI
#define GX9_LUT_ENABLE_NATIVE_UI 0
#endif
#ifndef GX9_LUT_ENABLE_SETTINGS
#define GX9_LUT_ENABLE_SETTINGS 0
#endif
#if GX9_LUT_ENABLE_SETTINGS && !GX9_LUT_ENABLE_NATIVE_UI
#error Saved LUT settings require the native UI integration
#endif
#define INLINE static __attribute__((always_inline)) inline
#define CONTEXT ((struct gx9_lut_context *)GX9_LUT_CONTEXT_ADDRESS)
#define IO ((u8 *)GX9_LUT_IO_ADDRESS)
#define PENDING ((struct gx9_lut_pending *)GX9_LUT_PENDING_ADDRESS)
#define CALL_SITE 0x0403f31eu
#if !defined(GX9_LUT_READ_ENTRY) || !defined(GX9_LUT_CALL_BEFORE) || !defined(GX9_LUT_CALL_AFTER) || !defined(GX9_LUT_RENDER_PREPARE_ENTRY)
#error Shared reader and exact original/replacement native-call bytes required
#endif

INLINE u32 le32(const u8 *p) {return (u32)p[0]|((u32)p[1]<<8)|((u32)p[2]<<16)|((u32)p[3]<<24);}
INLINE void sync(void *p,u32 n,u32 entry) {
    u32 address=(u32)p,offset=address&63u;
    __asm__ volatile("dsb sy" ::: "memory");
    ((void (*)(u32,u32))entry)(address-offset,n+offset);
    __asm__ volatile("dsb sy" ::: "memory");
}

int gx9_lut_start(struct gx9_sd_plugin_api *api) {
    struct gx9_lut_context *c=CONTEXT;
    struct gx9_lut_ui_state *ui=(void *)GX9_LUT_UI_ADDRESS;
    u32 i,before,library_error,after=GX9_LUT_CALL_AFTER;
    if (!api || api->abi!=GX9_SD_PLUGIN_ABI || api->bytes!=sizeof(*api) ||
        api->firmware_profile!=GX9_SD_PLUGIN_PROFILE_15 ||
        !(api->flags&GX9_SD_PLUGIN_NATIVE_SERVICES_ACTIVE) || !api->sync_code ||
        api->image_address!=GX9_LUT_IMAGE_ADDRESS || api->image_bytes!=GX9_LUT_IMAGE_BYTES) return 1;
    if (*(const volatile u32 *)0x04027808u!=0x8b40486au ||
        *(const volatile u32 *)0x04200494u!=0x1651f240u ||
        *(const volatile u32 *)0x04693254u!=0x046851d4u) return 2;
    before=le32((const u8 *)CALL_SITE);
    if (before!=GX9_LUT_CALL_BEFORE && before!=after) return 3;
    /* Both supported deliveries enter here ONLY at the post-UPD startup
     * boundary, before native image/menu consumers start. A retained frame
     * hook does not mean native initialized-data/menu roots survived a warm
     * boot. Rebuild startup-owned state and reapply the complete preflighted
     * binding plan for either accepted frame word. This is not a live API.
     */
    ui->prepared=0;
    ui->settings_enabled=api->flags&GX9_LUT_START_SD_ONLY?2u:(GX9_LUT_ENABLE_SETTINGS?3u:0u);
    gx9_lut_persistence_prepare();
    for (i=0;i<sizeof(*c);++i) ((u8 *)c)[i]=0;
    library_error=(api->flags&GX9_LUT_START_NO_SD) && ui->settings_enabled!=3u?6u:
        (u32)((int (*)(u32,u32))GX9_LUT_READ_ENTRY)(0xffffffffu,0);
    if (!library_error) library_error=(u32)gx9_lut_settings_pending(0u);
    if (library_error) {
        /* A missing/corrupt library must not hide the Library menu needed to
         * import LUTs. Only startup-owned RAM is reset; no file is created,
         * truncated or repaired here. A partial payload is never selected.
         * This is the exact metadata for the pointer-free empty seed format.
         */
        for (i=0;i<sizeof(*PENDING);++i) ((u8 *)PENDING)[i]=0;
        PENDING->generation=1u;PENDING->library_crc=GX9_LUT_EMPTY_BODY_CRC;
    }
    gx9_lut_commit_library();
    c->profile=GX9_SD_PLUGIN_PROFILE_15;c->selected=PENDING->selected;
    c->library_loaded=!library_error;
    __asm__ volatile("dmb sy" ::: "memory");c->magic=GX9_LUT_MAGIC;
    if (((int (*)(void))GX9_LUT_UI_PREPARE_ENTRY)()) {c->magic=0;c->error=12;return 12;}
    if (((int (*)(void))GX9_LUT_RENDER_PREPARE_ENTRY)()) {c->magic=0;ui->prepared=0;c->error=14;return 14;}
    gx9_lut_library_prepare();
    sync(c,sizeof(*c),0x0432688cu);
    sync(ui,sizeof(*ui),0x0432688cu);
    sync((void *)GX9_LUT_SNAPSHOT_ADDRESS,sizeof(struct gx9_lut_snapshot_state),0x0432688cu);
    sync((void *)GX9_LUT_RENDER_ADDRESS,sizeof(struct gx9_lut_render_state),0x0432688cu);
    sync(GX9_LUT_STYLE_SESSION,sizeof(struct gx9_lut_style_session),0x0432688cu);
#if GX9_LUT_ENABLE_NATIVE_UI
    /* Private LUT candidate: install the complete preflighted native plan
     * during this same early entry. Persistence is a separate build option.
     * Failure before native binding leaves the original frame call in place.
     */
    c->error=(u32)gx9_lut_bind_render(api);
    if (c->error) {c->magic=0;ui->prepared=0;return (int)c->error;}
#endif
    /* This integration is EARLY-STARTUP ONLY, before image/menu callers run.
     * The reviewed Thumb BL straddles a word boundary, so this is not offered
     * as a live hot patch. Physical early-core/lifetime qualification remains
     * necessary before either development delivery is camera-ready.
     */
    *(volatile u16 *)CALL_SITE=(u16)after;
    *(volatile u16 *)(CALL_SITE+2u)=(u16)(after>>16);
    api->sync_code(api->cookie,(void *)CALL_SITE,4);
#if GX9_LUT_ENABLE_NATIVE_UI
    __atomic_store_n(&ui->native_bindings_published,
        1u|GX9_LUT_LIBRARY_BINDINGS_FLAG,__ATOMIC_RELEASE);
    sync(&ui->native_bindings_published,sizeof(ui->native_bindings_published),0x0432688cu);
#endif
    c->error=library_error;
    return 0;
}

/* The reader changes only staging metadata and the claimed inactive payload.
 * Runtime callers publish a valid snapshot before committing live menu data;
 * an unsuccessful read/close/publication leaves ALL live metadata intact.
 * Names have one UTF16 backing instead of a redundant160B ASCII context copy.
 */
void gx9_lut_commit_library(void) {
    struct gx9_lut_context *c=CONTEXT;
    const struct gx9_lut_pending *pending=PENDING;
    struct gx9_lut_ui_state *ui=(void *)GX9_LUT_UI_ADDRESS;
    u32 i,j;
    if (!c->library_loaded || c->magic!=GX9_LUT_MAGIC ||
        c->generation!=pending->generation || c->library_crc!=pending->library_crc)
        for (i=0;i<10u;++i) c->opacity[i]=pending->opacity[i];
    c->mask=pending->mask;c->generation=pending->generation;c->library_crc=pending->library_crc;
    c->library_loaded=1u;
    for (i=0;i<GX9_LUT_CELLS;++i) {
        for (j=0;j<16u;++j) ui->names[i][j]=pending->names[i][j];
        if (!ui->names[i][0]) {
            ui->names[i][0]='L';ui->names[i][1]='U';ui->names[i][2]='T';ui->names[i][3]=' ';
            ui->names[i][4]=(u16)(i==9u?'1':'1'+i);
            ui->names[i][5]=(u16)(i==9u?'0':0);ui->names[i][6]=0;
        }
        if (ui->prepared==1u)
            ui->styles[GX9_LUT_STOCK_STYLES+i].state=(c->mask&(1u<<i))?ui->styles[0].state:1u;
    }
}

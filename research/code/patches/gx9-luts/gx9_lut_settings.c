/* GX9 custom persistence: native internal B: files for the baked build,
 * SD-only for the plugin. Policy1 retains the historical28-byte USER record;
 * the new delivery policies2/3 do not access that tail or enlarge it.
 */
#include "gx9_lut_calls.h"
#include "gx9_lut_style_session.h"
#include "gx9_lut_persistence.h"
#define CONTEXT ((struct gx9_lut_context *)GX9_LUT_CONTEXT_ADDRESS)
#define UI ((const struct gx9_lut_ui_state *)GX9_LUT_UI_ADDRESS)
#define STORED ((volatile struct gx9_lut_settings_record *)GX9_LUT_SETTINGS_ADDRESS)
#define STATE ((struct gx9_lut_snapshot_state *)GX9_LUT_SNAPSHOT_ADDRESS)

static int valid(const struct gx9_lut_settings_record *record) {
    u32 i;
    if (record->magic!=GX9_LUT_SETTINGS_MAGIC || record->schema!=1u ||
        !record->generation || record->selected>GX9_LUT_CELLS ||
        record->crc!=~gx9_lut_crc32_update(0xffffffffu,(const u8 *)record,24u)) return 0;
    for (i=0;i<GX9_LUT_CELLS;++i) if (record->opacity[i]>100u) return 0;
    return 1;
}

static void read_record(struct gx9_lut_settings_record *record) {
    u32 i;
    for (i=0;i<sizeof(*record);++i) ((u8 *)record)[i]=((const volatile u8 *)STORED)[i];
}

int gx9_lut_settings_pending(u32 slot) {
    struct gx9_lut_settings_record record;
    struct gx9_lut_pending *pending=(void *)GX9_LUT_PENDING_ADDRESS;
    u32 cell,i;int error;
    if (!UI->settings_enabled) return 0;
    if (UI->settings_enabled>=2u) {
        error=gx9_lut_settings_sd_read(&record,pending->generation,pending->library_crc);
        if(error<=0)return error<0?-error:0;
    } else read_record(&record);
    if (!valid(&record) || record.generation!=pending->generation ||
        record.library_crc!=pending->library_crc ||
        (record.selected && !(pending->mask&(1u<<(record.selected-1u))))) return 0;
    cell=*(const volatile u8 *)0x03eaf077u?0u:record.selected;
    if (cell && cell!=pending->selected) {
        error=gx9_lut_read_cell(cell,slot);
        if (error) return error;
        if (record.generation!=pending->generation || record.library_crc!=pending->library_crc) return 17;
    }
    pending->selected=cell;
    for (i=0;i<GX9_LUT_CELLS;++i) pending->opacity[i]=record.opacity[i];
    return 0;
}

int gx9_lut_settings_restore(u32 live) {
    struct gx9_lut_settings_record record;
    int result;
    if (!UI->settings_enabled) return 0;
    /* A native mode/profile change does not replace the plugin's SD-owned
     * custom settings with another USER tail or issue an unguarded file read.
     */
    if(UI->settings_enabled>=2u)gx9_lut_settings_capture(&record);
    else read_record(&record);
    result=gx9_lut_settings_restore_record(&record,live);
    if(!result && live)gx9_lut_tuning_apply();
    return result;
}

int gx9_lut_settings_restore_record(const struct gx9_lut_settings_record *record,u32 live) {
    struct gx9_lut_context *c=CONTEXT;
    const struct gx9_lut_pending *pending=(void *)GX9_LUT_PENDING_ADDRESS;
    u32 cell,i,slot=0,error=0,matched;
    if (live && (!UI->native_bindings_published || !gx9_lut_ready())) return 0;
    matched=valid(record) && record->generation==c->generation && record->library_crc==c->library_crc &&
        (!record->selected || (c->mask&(1u<<(record->selected-1u))));
    if (!live && !matched) return 0;
    /* A different native Photo Style saved by the camera takes precedence.
     * Stored virtual LUT IDs never enter the native style byte.
     */
    cell=matched && !*(const volatile u8 *)0x03eaf077u?record->selected:0u;
    if (live) {
        /* Suspend the old profile's LUT while reading the new profile. A busy
         * writer leaves native rendering active until an explicit selection
         * succeeds; it cannot keep applying the previous profile's cell.
         */
        __atomic_store_n(&c->suspended,1u,__ATOMIC_RELAXED);
        __asm__ volatile("dmb sy" ::: "memory");
        if (!gx9_lut_snapshot_begin(STATE,&slot)) return 2;
    }
    if (cell && (live || cell!=c->selected)) {
        error=(u32)gx9_lut_read_cell(cell,slot);
        if (!error && (pending->generation!=record->generation || pending->library_crc!=record->library_crc)) error=17;
        if (error) {
            if (!live) return (int)error;
            cell=0;
        }
    }
    if (live && !gx9_lut_snapshot_commit(STATE,slot,c->generation,cell,cell?record->opacity[cell-1u]:0u)) {
        gx9_lut_snapshot_abort(STATE,slot);return 13;
    }
    for (i=0;i<GX9_LUT_CELLS;++i) c->opacity[i]=matched?record->opacity[i]:100u;
    c->selected=cell;
    if (live) {
        c->error=error;
        __atomic_store_n(&c->suspended,0u,__ATOMIC_RELAXED);
        __atomic_store_n(&STATE->writer_gate,0,__ATOMIC_RELEASE);
    }
    /* Loading a profile never overwrites its saved record, including on an
     * SD error. Native Reset entry points/call sites are left untouched.
     */
    return (int)error;
}

void gx9_lut_settings_capture(struct gx9_lut_settings_record *record) {
    const struct gx9_lut_context *c=CONTEXT;
    u32 i;
    record->magic=GX9_LUT_SETTINGS_MAGIC;record->schema=1;
    record->generation=c->generation;record->library_crc=c->library_crc;
    record->selected=(u8)gx9_lut_selected_cell();
    for (i=0;i<GX9_LUT_CELLS;++i) record->opacity[i]=c->opacity[i];
    record->crc=~gx9_lut_crc32_update(0xffffffffu,(const u8 *)record,24u);
}

void gx9_lut_settings_save(void) {
    struct gx9_lut_settings_record record;
    u32 i,blank=1u;
    if (!UI->settings_enabled || !UI->native_bindings_published || !gx9_lut_ready() ||
        !CONTEXT->library_loaded ||
        gx9_lut_style_session_active()) return;
    if(UI->settings_enabled>=2u) {
        GX9_LUT_PERSIST->dirty=1u;GX9_LUT_PERSIST->error=0;
        (void)gx9_lut_library_schedule_settings();return;
    }
    read_record(&record);
    for (i=0;i<sizeof(record);++i) if (((const u8 *)&record)[i]) blank=0;
    /* Unknown nonzero contents, including a damaged authored record, are not
     * silently overwritten. A matching authored record or zero defaults are
     * the only accepted preimages; no reset behavior is assumed here.
     */
    if (!blank && !valid(&record)) return;
    gx9_lut_settings_capture(&record);
    STORED->magic=0;
    __asm__ volatile("dmb sy" ::: "memory");
    for (i=4u;i<sizeof(record);++i) ((volatile u8 *)STORED)[i]=((const u8 *)&record)[i];
    __asm__ volatile("dmb sy" ::: "memory");STORED->magic=record.magic;
    /* Match native Photo Style apply's dirty countdown. Ordinary native save
     * policy decides when to commit USER A/B. The slider does not call a raw
     * flash writer or force a bank commit per adjustment.
     */
    *(volatile u8 *)0x0613ba2cu=0x1f;
    *(volatile u8 *)0x03eaf514u=0x1f;
}

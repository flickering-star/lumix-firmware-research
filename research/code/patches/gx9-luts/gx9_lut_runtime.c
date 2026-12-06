/* Shared GX9 1.5 selection/opacity transactions. SD work belongs to a later
 * UI/task caller, never the frame loader. The single writer gate is nonblocking;
 * read/CRC/close failure aborts the inactive slot and preserves active pixels.
 * No SDK/image pool or library-format migration is used. Optional compact
 * native-shadow settings remain disabled until their placement is qualified.
 */
#include "gx9_lut_calls.h"
#include "gx9_lut_library_controller.h"
#include "gx9_lut_persistence.h"
#define CONTEXT ((struct gx9_lut_context *)GX9_LUT_CONTEXT_ADDRESS)
#define STATE ((struct gx9_lut_snapshot_state *)GX9_LUT_SNAPSHOT_ADDRESS)
#define PENDING ((const struct gx9_lut_pending *)GX9_LUT_PENDING_ADDRESS)
#define INLINE static __attribute__((always_inline)) inline
#if !defined(GX9_LUT_READY_ENTRY) || !defined(GX9_LUT_READ_ENTRY) || !defined(GX9_LUT_SNAPSHOT_BEGIN_ENTRY) || \
    !defined(GX9_LUT_SNAPSHOT_COMMIT_ENTRY) || !defined(GX9_LUT_SNAPSHOT_ABORT_ENTRY)
#error Exact shared read/publication entries are required
#endif
INLINE int ready(void) {
    return ((int (*)(void))GX9_LUT_READY_ENTRY)();
}

/* Menu/drawing projections must agree with the frame adapter during a profile
 * switch or failed/busy restore. The immutable snapshot may still describe
 * the old cell while rendering is suspended; expose native Standard then.
 */
u32 gx9_lut_selected_cell(void) {
    return __atomic_load_n(&CONTEXT->suspended,__ATOMIC_RELAXED)?0u:CONTEXT->selected;
}

int gx9_lut_select(u32 cell) {
    struct gx9_lut_context *c=CONTEXT;
    u32 slot,error,generation,percent=0;
    if (!ready() || cell>10u) return 1;
    if (!((int (*)(struct gx9_lut_snapshot_state *,u32 *))GX9_LUT_SNAPSHOT_BEGIN_ENTRY)(STATE,&slot)) return 2;
    generation=c->generation;
    if (cell) {
        error=((int (*)(u32,u32))GX9_LUT_READ_ENTRY)(cell,slot);
        if (error) goto abort;
        generation=PENDING->generation;
        percent=c->generation==generation && c->library_crc==PENDING->library_crc?
            c->opacity[cell-1u]:PENDING->opacity[cell-1u];
    }
    if (!((int (*)(struct gx9_lut_snapshot_state *,u32,u32,u32,u32))GX9_LUT_SNAPSHOT_COMMIT_ENTRY)(
            STATE,slot,generation,cell,percent)) {error=13;goto abort;}
    if (cell) gx9_lut_commit_library();
    c->selected=cell;c->error=0;
    __atomic_store_n(&c->suspended,0u,__ATOMIC_RELAXED);
    gx9_lut_settings_save();
    __atomic_store_n(&STATE->writer_gate,0,__ATOMIC_RELEASE);
    return 0;
abort:
    ((void (*)(struct gx9_lut_snapshot_state *,u32))GX9_LUT_SNAPSHOT_ABORT_ENTRY)(STATE,slot);
    c->error=error;return (int)error;
}

int gx9_lut_set_opacity(u32 percent) {
    struct gx9_lut_context *c=CONTEXT;
    u32 slot,from,cell,i;
    if (!ready() || __atomic_load_n(&c->suspended,__ATOMIC_RELAXED) || percent>100u) return 1;
    if (!((int (*)(struct gx9_lut_snapshot_state *,u32 *))GX9_LUT_SNAPSHOT_BEGIN_ENTRY)(STATE,&slot)) return 2;
    from=__atomic_load_n(&STATE->control,__ATOMIC_ACQUIRE)&3u;
    if (from>=3u || !(cell=STATE->cell[from]) || cell>10u) goto abort;
    for (i=0;i<GX9_LUT_PAYLOAD;++i) c->payload[slot][i]=c->payload[from][i];
    if (!((int (*)(struct gx9_lut_snapshot_state *,u32,u32,u32,u32))GX9_LUT_SNAPSHOT_COMMIT_ENTRY)(
            STATE,slot,STATE->generation[from],cell,percent)) goto abort;
    c->opacity[cell-1u]=(u8)percent;c->error=0;
    gx9_lut_settings_save();
    __atomic_store_n(&STATE->writer_gate,0,__ATOMIC_RELEASE);
    return 0;
abort:
    ((void (*)(struct gx9_lut_snapshot_state *,u32))GX9_LUT_SNAPSHOT_ABORT_ENTRY)(STATE,slot);
    c->error=13;return 13;
}

/* Native menu adapters are compiled with the shared code, but their call sites
 * and list roots must remain unpublished until text/drawing and parameter
 * dispatch are all bound. Virtual IDs live in menu values only: the original
 * apply API and its settings bytes always receive native Standard(0).
 */
#if !defined(GX9_LUT_SELECT_ENTRY) || !defined(GX9_LUT_SET_OPACITY_ENTRY)
#error Exact shared selection/opacity entries required by menu adapters
#endif
int gx9_lut_menu_commit(u32 style,u32 alternate) {
    struct gx9_lut_ui_state *ui=(void *)GX9_LUT_UI_ADDRESS;
    u32 cell=style>=GX9_LUT_UI_FIRST && style<GX9_LUT_UI_FIRST+10u?style-GX9_LUT_UI_FIRST+1u:0;
    int error;
    if (!ready() || !ui->native_bindings_published) {
        if (cell) return 1;
        gx9_lut_original_style_apply(style,alternate);return 0;
    }
    error=((int (*)(u32))GX9_LUT_SELECT_ENTRY)(cell);
    if (error) return error;
    gx9_lut_original_style_apply(cell?0u:style,alternate);
    if(cell)gx9_lut_tuning_apply();
    return 0;
}

u32 gx9_lut_menu_current(u32 native_style) {
    u32 cell=gx9_lut_selected_cell();
    if (!native_style && ready() &&
        ((const struct gx9_lut_ui_state *)GX9_LUT_UI_ADDRESS)->native_bindings_published &&
        cell && cell<=10u && (CONTEXT->mask&(1u<<(cell-1u)))) return GX9_LUT_UI_FIRST+cell-1u;
    return native_style;
}

/* The native Quick value case is shared by two category aliases. Extend a
 * value only if the ORIGINAL child lookup resolves to our extended styles.
 * Preserve native-only lists, including another use of that shared case.
 */
u32 gx9_lut_menu_value_current(u32 native_style,const volatile u16 *value) {
    u32 selected=value[-1];
    const struct gx9_lut_option *root=
        (const void *)*(const volatile u32 *)((const u8 *)value+8u);
    if (gx9_lut_original_menu_child_get(root,selected)==GX9_LUT_UI_ADDRESS)
        return gx9_lut_menu_current(native_style);
    return native_style;
}

const u16 *gx9_lut_menu_label(u32 style) {
    u32 cell=style>=GX9_LUT_UI_FIRST && style<GX9_LUT_UI_FIRST+10u?style-GX9_LUT_UI_FIRST:10u;
    if (!ready() || cell>=10u) return (void *)0;
    return ((const struct gx9_lut_ui_state *)GX9_LUT_UI_ADDRESS)->names[cell];
}

int gx9_lut_menu_opacity(u32 tick) {
    int error;
    if (tick>10u || !ready() ||
        !((const struct gx9_lut_ui_state *)GX9_LUT_UI_ADDRESS)->native_bindings_published) return 1;
    error=((int (*)(u32))GX9_LUT_SET_OPACITY_ENTRY)(tick*10u);
    if (!error) {
        *(volatile u8 *)(0x06137c90u+0x4c1u)=(u8)tick;
        ((void (*)(void))0x041afe5fu)();
    }
    return error;
}

void gx9_lut_menu_options(u32 mode) {
    const struct gx9_lut_option *native=(void *)0x05eb2a90u;
    struct gx9_lut_ui_state *ui=(void *)GX9_LUT_UI_ADDRESS;
    u32 i;
    gx9_lut_original_style_options(mode);
    if (!ready() || native[12].identifier!=0xffffu) return;
    for (i=0;i<GX9_LUT_STOCK_STYLES;++i) ui->styles[i]=native[i];
    for (i=0;i<10u;++i) {
        ui->styles[GX9_LUT_STOCK_STYLES+i].state=(CONTEXT->mask&(1u<<i))?native[0].state:1u;
    }
    /* Card readiness can lag the post-UPD entry, especially on exFAT. Reuse
     * the SAME native background refresh as Library opening; no SD read or
     * mount runs on this UI initializer and no Library screen is opened.
     */
    gx9_lut_library_retry();
    gx9_lut_tuning_apply();
}

void gx9_lut_menu_parameters(u32 mode,u32 style) {
    const struct gx9_lut_option *native=(void *)0x05eb2af8u;
    struct gx9_lut_ui_state *ui=(void *)GX9_LUT_UI_ADDRESS;
    u32 i,cell=gx9_lut_selected_cell();
    if (style>=GX9_LUT_UI_FIRST && style<GX9_LUT_UI_FIRST+10u) style=0;
    gx9_lut_original_style_parameters(mode,style);
    gx9_lut_tuning_apply();
    if (!ready() || native[6].identifier!=0xffffu) return;
    for (i=0;i<GX9_LUT_OPACITY_ROW;++i) ui->parameters[i]=native[i];
    ui->parameters[GX9_LUT_GRAIN_ROW]=native[5];
    ui->parameters[GX9_LUT_OPACITY_ROW].state=!style && cell && cell<=10u?native[0].state:1u;
}

u32 gx9_lut_menu_parameter_value(u32 parameter) {
    u32 cell=gx9_lut_selected_cell();
    if (parameter==GX9_LUT_OPACITY_PARAMETER) {
        if (!ready() || !cell || cell>10u) return 0xffu;
        return ((u32)CONTEXT->opacity[cell-1u]+5u)/10u;
    }
    return gx9_lut_original_style_parameter_value(parameter);
}

int gx9_lut_menu_parameter_commit(u32 style,u32 parameter,u32 value) {
    u32 cell=gx9_lut_selected_cell(),zero=0;
    if (parameter==GX9_LUT_OPACITY_PARAMETER) {
        if (value>10u || !ready() || !cell || cell>10u ||
            !((const struct gx9_lut_ui_state *)GX9_LUT_UI_ADDRESS)->native_bindings_published) return 1;
        return gx9_lut_menu_opacity(value);
    }
    if(cell && parameter<4u && ready() &&
       ((const struct gx9_lut_ui_state *)GX9_LUT_UI_ADDRESS)->native_bindings_published) {
        if(value>10u || !__atomic_compare_exchange_n(&STATE->writer_gate,&zero,1u,0,
                __ATOMIC_ACQUIRE,__ATOMIC_RELAXED))return 2;
        (void)gx9_lut_tuning_set(cell,parameter,value);
        gx9_lut_original_style_parameter_apply(17u,parameter,value);
        gx9_lut_settings_save();
        __atomic_store_n(&STATE->writer_gate,0u,__ATOMIC_RELEASE);return 0;
    }
    if (style>=GX9_LUT_UI_FIRST && style<GX9_LUT_UI_FIRST+10u) style=0;
    gx9_lut_original_style_parameter_apply(style,parameter,value);
    return 0;
}

/* Existing authored previous/next/set entry adapters all reach this dispatch.
 * Negative means replay their original native prefixes. Only a selected LUT's
 * four independent tuning fields and Opacity are handled here. */
int gx9_lut_menu_parameter_action(u32 action,u32 supplied) {
    u32 parameter=*(const volatile u16 *)0x0613b0e4u;
    u32 cell=gx9_lut_selected_cell(),value;
    if(!ready() || !cell || cell>10u ||
       !((const struct gx9_lut_ui_state *)GX9_LUT_UI_ADDRESS)->native_bindings_published ||
       (parameter>=4u && parameter!=GX9_LUT_OPACITY_PARAMETER))return -1;
    value=parameter==GX9_LUT_OPACITY_PARAMETER?
        gx9_lut_menu_parameter_value(parameter):gx9_lut_tuning_value(cell,parameter);
    if(action==2u)value=supplied;
    else if(action==1u){if(value<10u)++value;}
    else if(!action){if(value)--value;}
    else return 1;
    return gx9_lut_menu_parameter_commit(GX9_LUT_UI_FIRST+cell-1u,parameter,value);
}

/* The native previous/next/set handlers reject parameter IDs above6 before
 * they reach commit. Their small entry shims dispatch ONLY our parameter32
 * here and replay the untouched native prologue for every original parameter.
 * Opacity never indexes native adjustment bytes or saved tuning records.
 */
int gx9_lut_menu_opacity_step(u32 forward) {
    u32 tick=gx9_lut_menu_parameter_value(GX9_LUT_OPACITY_PARAMETER);
    if (tick>10u) return 1;
    if (forward) {if (tick<10u) ++tick;}
    else if (tick) --tick;
    return gx9_lut_menu_opacity(tick);
}

int gx9_lut_menu_parameter_touch(u32 event,const void *packet) {
    u32 cell=gx9_lut_selected_cell();
    if (event || !packet || !ready() ||
        !((const struct gx9_lut_ui_state *)GX9_LUT_UI_ADDRESS)->native_bindings_published ||
        !cell || cell>GX9_LUT_CELLS ||
        *(const u16 *)((const u8 *)packet+0x12u)!=0x1613u) return 0;
    ((void (*)(u32))0x042dcc45u)(GX9_LUT_OPACITY_PARAMETER);
    return 1;
}

u32 gx9_lut_menu_next(const struct gx9_lut_option *options,u32 current,u32 step,u32 wrap) {
    if (options==((const struct gx9_lut_ui_state *)GX9_LUT_UI_ADDRESS)->styles)
        current=gx9_lut_menu_current(current);
    return gx9_lut_original_menu_next(options,current,step,wrap);
}

u32 gx9_lut_menu_previous(const struct gx9_lut_option *options,u32 current,u32 step,u32 wrap) {
    if (options==((const struct gx9_lut_ui_state *)GX9_LUT_UI_ADDRESS)->styles)
        current=gx9_lut_menu_current(current);
    return gx9_lut_original_menu_previous(options,current,step,wrap);
}

u32 gx9_lut_menu_begin(u32 menu,u32 current,const struct gx9_lut_option *root) {
    if (root==((const struct gx9_lut_ui_state *)GX9_LUT_UI_ADDRESS)->styles)
        current=gx9_lut_menu_current(current);
    gx9_lut_original_menu_begin(menu,current,root);
    return current;
}

/* The original direct-arrow case briefly stores its proposed style in the
 * native staged byte before calling apply. Virtual IDs must not use that
 * path. Keep navigation local and publish only through the LUT/native adapter.
 */
int gx9_lut_menu_step(u32 direction) {
    const struct gx9_lut_option *options=(void *)0x05eb2a90u;
    const struct gx9_lut_ui_state *ui=(void *)GX9_LUT_UI_ADDRESS;
    u32 current=*(const volatile u8 *)0x0613b58fu,next,cell=gx9_lut_selected_cell();
    if (ready() && ui->native_bindings_published) {
        options=ui->styles;
        if (!*(const volatile u8 *)(0x06137c90u+0x4b8u) && cell && cell<=10u)
            current=GX9_LUT_UI_FIRST+cell-1u;
        next=((u32 (*)(const struct gx9_lut_option *,u32,u32,u32))
            (direction==1u?0x0413ca3bu:0x0413c9a5u))(options,current,1u,0);
        return ((int (*)(u32,u32))((u32)gx9_lut_menu_commit))(next&255u,0);
    }
    next=((u32 (*)(const struct gx9_lut_option *,u32,u32,u32))
        (direction==1u?0x0413ca3bu:0x0413c9a5u))(options,current,1u,0);
    ((void (*)(u32,u32))0x0427f271u)(next&255u,0);
    return 0;
}

/* Keep native descriptors/processing on their supported style, and calculate
 * only the two drawing counters from the extended menu list. No virtual ID is
 * put into the native UI style byte or persistent tuning records.
 */
u32 gx9_lut_menu_quick_model(u32 style) {
    const struct gx9_lut_ui_state *ui=(void *)GX9_LUT_UI_ADDRESS;
    volatile u8 *native=(void *)0x06137c90u;
    u32 cell=gx9_lut_selected_cell(),virtual_style=style,native_style=style,result,i,count=0,ordinal=0;
    if (style>=GX9_LUT_UI_FIRST && style<GX9_LUT_UI_FIRST+10u) native_style=0;
    else if (!style && cell && cell<=10u) virtual_style=GX9_LUT_UI_FIRST+cell-1u;
    result=gx9_lut_original_style_quick_model(native_style);
    if (!ready() || !ui->native_bindings_published) return result;
    for (i=0;i<GX9_LUT_MENU_TOTAL;++i) {
        if (ui->styles[i].state==4u) ++count;
        if (ui->styles[i].identifier==virtual_style) ordinal=count;
    }
    native[0x4c8]=(u8)count;native[0x4c9]=(u8)(ordinal?ordinal:1u);
    return result;
}

/* Shared GX9 1.5 native-caption adapters. Original drawing code uses its
 * snapshot at07fd3ca0; control/settings use06137c90. New virtual values are
 * exposed through the drawing property API, never written to either native
 * settings bank. Native glyph/width/height code remains responsible for font
 * rendering. Drawing property50 is its Photo Style ID. Control+4c8 is a
 * count, so it must not be treated as the same field in the drawing snapshot.
 * Recognizes22 fixed resources and the explicitly published Library names.
 *
 * The assembly adapters preserve the original leaf helpers' r2/r3 behavior
 * and use explicit fallback continuations AFTER the first MOVW. Neither
 * native body is copied elsewhere. The installer must verify those complete
 * preimages before binding.
 * Menu roots/text call sites remain a separate unpublished integration gate.
 */
#include "gx9_lut_calls.h"
#include "gx9_lut_library.h"
#include "gx9_lut_library_controller.h"
#define CONTEXT ((const struct gx9_lut_context *)GX9_LUT_CONTEXT_ADDRESS)
#define UI ((const struct gx9_lut_ui_state *)GX9_LUT_UI_ADDRESS)
#define RENDER ((struct gx9_lut_render_state *)GX9_LUT_RENDER_ADDRESS)
#ifndef GX9_LUT_READY_ENTRY
#error Exact common readiness entry required
#endif

/* Reuse one readiness check across drawing adapters inside the fixed authored
 * code reservation. This does not cache readiness or change any guard.
 */
static __attribute__((noinline)) int ready(void) {
    return ((int (*)(void))GX9_LUT_READY_ENTRY)() && RENDER->abi==GX9_LUT_MAGIC && RENDER->prepared==1u;
}

int gx9_lut_render_prepare(void) {
    const struct gx9_lut_caption *original=(void *)0x04a922b0u;
    struct gx9_lut_render_state *r=RENDER;
    u32 i;
    r->prepared=0;
    if (CONTEXT->magic!=GX9_LUT_MAGIC || CONTEXT->profile!=GX9_SD_PLUGIN_PROFILE_15 ||
        UI->prepared!=1u || original[0].value || original[0].resource!=0x0cd2u ||
        original[14].value!=0xffffu || original[14].resource) return 1;
    for (i=0;i<11u;++i) {
        r->percentages[i].value=(u16)i;
        r->percentages[i].resource=(u16)(GX9_LUT_RESOURCE_FIRST+11u+i);
        r->percentage_names[i][0]=(u16)(i==10u?'1':'0'+i);
        r->percentage_names[i][1]=(u16)(i?'0':0);
        r->percentage_names[i][2]=(u16)(i==10u?'0':0);
        r->percentage_names[i][3]=0;
        r->percentage_names[i][4]=0;
    }
    r->percentages[11].value=0xffffu;r->percentages[11].resource=0;
    r->abi=GX9_LUT_MAGIC;
    __asm__ volatile("dmb sy" ::: "memory");r->prepared=1;
    return 0;
}

u32 gx9_lut_render_property(u32 property) {
    u32 native,cell=gx9_lut_selected_cell();
    if (property==GX9_LUT_OPACITY_PROPERTY) {
        if (!ready() || !UI->native_bindings_published || !cell || cell>10u) return 0xffffu;
        return ((u32)CONTEXT->opacity[cell-1u]+5u)/10u;
    }
    native=((u32 (*)(u32))0x0493fe1du)(property);
    if (property==50u && !native && ready() && UI->native_bindings_published &&
        cell && cell<=10u && (CONTEXT->mask&(1u<<(cell-1u)))) return GX9_LUT_UI_FIRST+cell-1u;
    return native;
}

/* Preserve native caption tables, pointers and relative-offset arithmetic.
 * New virtual values return their private resource directly for the six
 * verified Photo Style families. All stock values execute native lookup.
 * Current-style projection is limited to four exact header/status call sites;
 * the Standard picker row keeps its own caption. No copied extension tables
 * are needed, avoiding duplicate native/virtual pair metadata.
 */
u32 gx9_lut_render_caption_resource(u32 value,u32 table,u32 return_address) {
    u32 i,cell=gx9_lut_selected_cell();
    if (!ready() || !UI->native_bindings_published) return 0;
    for (i=0;i<6u;++i) {
        if (table!=gx9_lut_style_caption_tables[i]) continue;
        if (!value && cell && cell<=GX9_LUT_CELLS &&
            (CONTEXT->mask&(1u<<(cell-1u))) &&
            (return_address==0x048a63f3u || return_address==0x048a96cfu ||
             return_address==0x0492792bu || return_address==0x0494bcbdu))
            value=GX9_LUT_UI_FIRST+cell-1u;
        if (value>=GX9_LUT_UI_FIRST && value<GX9_LUT_UI_FIRST+GX9_LUT_CELLS)
            return i==1u || i==5u?GX9_LUT_RESOURCE_FIRST+value-GX9_LUT_UI_FIRST:
                GX9_LUT_ICON_FIRST+(i==2u?0u:1u);
        break;
    }
    return 0;
}

/* The native popup uses a shared writable caption buffer, selected by its
 * original drawing code. Accept that buffer ONLY with our Photo Style root.
 * Checking only the readonly template omitted the actual popup cell lookup.
 * Both virtual variants use owned text; local bitmap-only painters below are
 * adapted separately. Original values/tables retain their native resources.
 */
u32 gx9_lut_render_dual_caption_resource(u32 value,u32 table,u32 variant) {
    /* Native04950050 draws the temporary top-left parameter title. Its
     * 04a90fba table has one pair per parameter and is independent of the
     * Photo Style name/header tables. Reuse that exact native path, including
     * its 0419e808 two-second notification, metrics, palette and painter.
     */
    if (table==0x04a90fbau && value==GX9_LUT_OPACITY_PARAMETER &&
        ready() && UI->native_bindings_published && gx9_lut_selected_cell())
        return GX9_LUT_RESOURCE_FIRST+10u;
    if ((table==0x04a8b8c0u || (table==0x07e5ff9eu &&
         *(const volatile u32 *)0x07fd710cu==GX9_LUT_UI_ADDRESS)) && value>=GX9_LUT_UI_FIRST &&
        value<GX9_LUT_UI_FIRST+GX9_LUT_CELLS && ready() && UI->native_bindings_published)
        return variant?GX9_LUT_RESOURCE_FIRST+value-GX9_LUT_UI_FIRST:GX9_LUT_ICON_FIRST;
    return 0;
}

/* Working GM5 reference: gm5_lut_quick_labels_native.S redirects local Quick
 * bitmap calls for its own text IDs. GX9's value painter likewise selects
 * mode2 (bitmap descriptor) for these native icon tables. Its mode4 takes the
 * ORIGINAL text branch048d0e66; classification/lookup alone cannot change a
 * bitmap-only draw. The Photo Style title/value calls have the same issue
 * for Opacity and percentages. Adapt only the reviewed local calls, keeping stock
 * resources, coordinates, palette, availability state and layer unchanged.
 */
#ifndef GX9_LUT_LINKED_BUILD
u32 gx9_lut_label_width(u32 resource,u32 mode) {
    if (resource-GX9_LUT_RESOURCE_FIRST<GX9_LUT_RESOURCE_COUNT)
        mode=resource-GX9_LUT_RESOURCE_FIRST>=11u?13u:4u;
    return ((u32 (*)(u32,u32))0x048d2e67u)(resource,mode);
}

u32 gx9_lut_label_paint(u32 x,u32 y,u32 resource,u32 mode,
        u32 family,u32 state,u32 layer) {
    if (resource-GX9_LUT_RESOURCE_FIRST<GX9_LUT_RESOURCE_COUNT) mode=4u;
    return ((u32 (*)(u32,u32,u32,u32,u32,u32,u32))0x048c06e9u)(
        x,y,resource,mode,family,state,layer);
}
#endif

/* Native font13 is font4's same36px metrics with its emphasis attribute set.
 * The outer native caption helper accepts only modes0..10; passing13 to that
 * helper would invalidate its palette. Resolve the SAME native palette first,
 * then use its original plain/outlined text painters with font13. No glyphs,
 * font tables, pixel loop or global font entry is replaced. */
u32 gx9_lut_opacity_number_paint(u32 x,u32 y,u32 resource,u32 mode,
        u32 family,u32 state,u32 layer) {
    const u16 *palette=((const u16 *(*)(u32,u32))0x048c0675u)(family,state);
    u32 color=palette?palette[9]:0xecu,edge=palette?palette[10]:0u;
    u32 right=((u32 (*)(void))0x048d306bu)()-6u;
    u32 width=gx9_lut_original_resource_width(resource,13u);
    (void)mode;
    /* The native strip is118px wide, starting at right-124. Its icon is at
     * strip-4 and ordinary signed values start at strip+32. A bold three
     * digit value needs the strip's right edge, rather than that fixed start.
     * Keep native right-edge metrics, palette, y and layer. */
    if (width<=right) x=right-width;
    if(edge==0xecu) edge=0u;
    if(color==0x171u) color=1u;
    else if(color==0x172u) color=0xecu;
    else if(color==0x176u) color=6u;
    if(edge) return ((u32 (*)(u32,u32,u32,u32,u32,u32,u32))0x048d0fdbu)(
        x,y,resource,13u,color,edge,layer);
    return ((u32 (*)(u32,u32,u32,u32,u32,u32))0x048d0f03u)(x,y,resource,13u,color,layer);
}

u32 gx9_lut_render_parameter_value(u32 parameter) {
    u32 cell=gx9_lut_selected_cell();
    if (parameter==GX9_LUT_OPACITY_PARAMETER) {
        if (!ready() || !UI->native_bindings_published || !cell || cell>GX9_LUT_CELLS) return 0;
        return ((u32)CONTEXT->opacity[cell-1u]+5u)/10u;
    }
    return ((const volatile u8 *)0x07fd4169u)[parameter];
}

/* The original row painter indexes the drawing tuning-byte array directly.
 * Parameter32 gets its own value and percentage map BEFORE that array load;
 * original parameters retain the exact native byte and -5..5 caption map.
 */
void gx9_lut_render_parameter_arguments(u32 *registers) {
    u32 parameter=registers[0];
    registers[0]=gx9_lut_render_parameter_value(parameter);
    registers[1]=parameter==GX9_LUT_OPACITY_PARAMETER?(u32)RENDER->percentages:0x04a90e2cu;
}

/* A current-value panel uses an8-byte formatting descriptor rather than the
 * caption-pair lookup. Clone the original Standard descriptor's formatting
 * word and change only its value/resource pair. The panel immediately consumes
 * these words; neither its native table nor the Standard picker row is edited.
 */
const u32 *gx9_lut_render_option_descriptor(const u16 *widget,u32 state) {
    const u32 *original=gx9_lut_native_option_descriptor(widget,state);
    u32 cell=gx9_lut_selected_cell();
    if (widget[0]!=50u || !ready() || !UI->native_bindings_published ||
        !cell || cell>GX9_LUT_CELLS || !(CONTEXT->mask&(1u<<(cell-1u))) ||
        (*(const u16 *)original)) return original;
    RENDER->current_option[1]=original[1];
    RENDER->current_option[0]=(GX9_LUT_UI_FIRST+cell-1u)|((GX9_LUT_ICON_FIRST+1u)<<16);
    return RENDER->current_option;
}

/* CUSTOM's native paged choice grid. The owner confirmed that this is the
 * path widened by the earlier seven-column override. Preserve its original
 * capacity/balancing and adapt only the existing page-crossing redraw.
 */
static __attribute__((noinline)) void quick_page_redraw(
        const struct gx9_lut_option *row,u32 capacity) {
    const struct gx9_lut_option *rows;
    u32 count,current,previous;
    /* This original renderer falls back to four-cell pages above three rows.
     * Its value-only redraw shortcut does not compare pages. Invalidate that
     * shortcut on a page crossing; native cell and page painters do the work.
     */
    if ((row->identifier!=2u && row->identifier!=50u) || !capacity ||
        *(const volatile u8 *)0x07fd7108u!=2u) return;
    rows=(const void *)row->child;
    count=((u32 (*)(const void *,u32))0x04934341u)(rows,255u);
    if (count==255u || count<=capacity*3u || !((u32 (*)(u32))0x0492775bu)(2u)) return;
    current=((u32 (*)(const void *,u32))0x04934305u)(rows,*(const volatile u16 *)0x07fd7104u);
    if (current==255u) return;
    previous=((const volatile u16 *)0x07e602e4u)[((u32 (*)(void))0x048cfed7u)()==1u];
    previous=((u32 (*)(const void *,u32))0x04934305u)(rows,previous);
    capacity=4u;
    if (previous==255u || current/capacity!=previous/capacity)
        ((void (*)(u32,u32))0x04927749u)(2u,0u);
}

void gx9_lut_render_grid_arguments(u32 *registers) {
    const struct gx9_lut_option *root;
    u32 index=registers[0];
    if (index>=255u) return;
    root=*(const struct gx9_lut_option * const volatile *)0x07fd710cu;
    if (!root || !root[index].child) return;
    quick_page_redraw(&root[index],registers[2]);
}

/* Actual PRESET screen10d8, independently of CUSTOM's grid entry. All other
 * screen/category combinations keep their original callback. The native
 * selected category and control/drawing roots are never rewritten to fake
 * another style kind for its hardcoded column case.
 */
u32 gx9_lut_preset_owned(void) {
    u32 category=*(const volatile u16 *)0x07fd7102u;
    const struct gx9_lut_option *root=*(const struct gx9_lut_option * const volatile *)0x07fd710cu;
    return (category==17u || category==50u) && ready() && UI->native_bindings_published &&
        gx9_lut_original_menu_child_get(root,category)==GX9_LUT_UI_ADDRESS;
}

u32 gx9_lut_render_resource_ready(u32 resource) {
    return gx9_lut_render_custom_text(resource)!=(void *)0;
}

const u16 *gx9_lut_render_custom_text(u32 resource) {
    u32 index=resource-GX9_LUT_RESOURCE_FIRST;
    if (index<GX9_LUT_RESOURCE_COUNT && ready()) {
        if (index<10u) return UI->names[index];
        if (index==10u) return UI->opacity_caption;
        return RENDER->percentage_names[index-11u];
    }
    if ((resource==0x5au || resource-GX9_LUT_LIBRARY_FILE_RESOURCE_FIRST<
        GX9_LUT_DIRECTORY_CAPACITY+GX9_LUT_LIBRARY_STATIC_RESOURCES) && ready())
        return gx9_lut_library_published_text(resource);
    return (void *)0;
}

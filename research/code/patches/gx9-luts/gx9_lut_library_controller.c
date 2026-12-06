/* Native GX9 event/model APIs first; GM5's working Library supplies parent
 * restoration, deferred work and separately retained list ownership. Only
 * the Library-specific state/layout is authored here. No original routine,
 * callback catalog, settings or boot record is copied or relocated.
 */
#include "gx9_lut_library_controller.h"
#include "gx9_lut_library_worker.h"
#include "gx9_lut_library_touch.h"
#define STATE_MAGIC 0x314d3947u
#define WORKING 0xffffffffu
#define DONE 0xfffffffeu
#define CLOSED 0u
#define CELLS 1u
#define FILES 2u
#define RETIRED 3u
#define CLOSING 4u
#define NO_FILES 0x10000u
#define VIEW_RETIRED 1u
#define VIEW_DRAW_ACK 2u

struct library_state {
    u32 magic,phase,cell,pending,operation,file,view,result_view,status,cancel;
    u32 parent_route,parent_menu,parent_mode;
    u8 parent_leaf[32],parent_model[16],parent_input[24];
    struct gx9_lut_library_touch_state touch;
    u32 view_retired;
};
typedef char library_state_fits[sizeof(struct library_state)<=GX9_LUT_LIBRARY_STATE_BYTES?1:-1];
typedef char library_worker_is_separate[sizeof(struct library_state)==GX9_LUT_LIBRARY_WORKER_OFFSET?1:-1];
#define S ((struct library_state *)GX9_LUT_LIBRARY_STATE_ADDRESS)
#define UI ((const struct gx9_lut_ui_state *)GX9_LUT_UI_ADDRESS)
#define FN0(a) (((void (*)(void))(a))())
#define GET0(a) (((u32 (*)(void))(a))())
#define FN1(a,v) (((void (*)(u32))(a))(v))
#define FN3(a,x,y,z) (((void (*)(u32,u32,u32))(a))(x,y,z))

static void copy(void *to,const void *from,u32 bytes) {
    /* The original input-record restore calls this ARM entry with BLX. */
    ((void *(*)(void *,const void *,u32))0x041b4d0cu)(to,from,bytes);
}
static int enabled(void) {
    return gx9_lut_ready() && (UI->native_bindings_published&GX9_LUT_LIBRARY_BINDINGS_FLAG);
}
static u32 phase(void) {return __atomic_load_n(&S->phase,__ATOMIC_ACQUIRE);}
static void set_phase(u32 value) {__atomic_store_n(&S->phase,value,__ATOMIC_RELEASE);}
static void refresh(void) {FN0(0x0426570bu);}
static void bind(u32 menu,u32 selected,const struct gx9_lut_option *rows) {
    gx9_lut_library_touch_bind(&S->touch,menu,selected,rows);
}
static void request(u32 operation,u32 file);

void gx9_lut_library_prepare(void) {
    /* Early initializer only, before image/menu consumers start this boot.
     * Old pointer/token/lease state is not a current native allocation merely
     * because its magic matches. Initialize our entire256 bytes, including
     * the separate worker tail. Native tasks, pools and Reset stay native.
     */
    ((void *(*)(void *,u32,u32))0x04177185u)(S,0,GX9_LUT_LIBRARY_STATE_BYTES);
    S->magic=STATE_MAGIC;
}

int gx9_lut_library_open(void) {
    if (!enabled()) return 1;
    if (S->magic!=STATE_MAGIC || phase()!=CLOSED || S->view || S->result_view ||
        __atomic_load_n(&S->pending,__ATOMIC_ACQUIRE)) return 2;
    S->parent_route=GET0(0x041a0201u);S->parent_menu=GET0(0x041b2eb5u);
    if (S->parent_route>=239u || S->parent_menu==GX9_LUT_LIBRARY_MENU_CELLS ||
        S->parent_menu==GX9_LUT_LIBRARY_MENU_FILES) return 1;
    S->parent_mode=*(const volatile u32 *)0x05ec0b68u;
    copy(S->parent_leaf,(const void *)0x0613b0e0u,sizeof(S->parent_leaf));
    copy(S->parent_model,(const void *)0x0613b484u,sizeof(S->parent_model));
    copy(S->parent_input,(const void *)0x05f17d18u,sizeof(S->parent_input));
    if (S->cell>=GX9_LUT_CELLS) S->cell=0;
    S->status=S->cancel=S->view_retired=0;
    /* Same native notifications as the normal option opener. Do not call
     * that large opener with an invented option kind or change its kind.
     */
    FN1(0x041a0037u,83u);
    FN0(0x0414a58fu);
    FN1(0x041ab3c5u,1u);
    bind(GX9_LUT_LIBRARY_MENU_CELLS,S->cell,gx9_lut_library_cells);
    set_phase(CELLS);refresh();
    /* Early SD/SDK readiness can differ from normal application readiness.
     * Retry a failed seed read on the original worker, then publish its names
     * and available styles on this UI owner. No native initialization runs.
     */
    /* Standard selection and native profile restoration clear the general
     * operation error. That does not make a failed startup library available.
     * Retry according to actual availability, including a valid empty library.
     */
    gx9_lut_library_retry();
    return 0;
}

void gx9_lut_library_retry(void) {
    const struct gx9_lut_context *c=(void *)GX9_LUT_CONTEXT_ADDRESS;
    u32 p=phase();
    if (enabled() && S->magic==STATE_MAGIC && (p==CLOSED || p==CELLS) &&
        !c->mask && !c->selected) request(GX9_LUT_LIBRARY_REFRESH_REQUEST,0u);
}

static void retire(void) {
    if (S->view) S->view_retired|=VIEW_RETIRED;
    __atomic_store_n(&S->cancel,1u,__ATOMIC_RELEASE);
    /* Cancel only a queued request. A claimed worker retains ownership. */
    u32 expected=GX9_LUT_LIBRARY_LIST_REQUEST;
    __atomic_compare_exchange_n(&S->pending,&expected,0,0,__ATOMIC_ACQ_REL,__ATOMIC_RELAXED);
    expected=GX9_LUT_LIBRARY_LOAD_REQUEST;
    __atomic_compare_exchange_n(&S->pending,&expected,0,0,__ATOMIC_ACQ_REL,__ATOMIC_RELAXED);
    expected=GX9_LUT_LIBRARY_REFRESH_REQUEST;
    __atomic_compare_exchange_n(&S->pending,&expected,0,0,__ATOMIC_ACQ_REL,__ATOMIC_RELAXED);
}

static void completion(void);
static void release_retired_view(void);

int gx9_lut_library_close(void) {
    u32 p=phase();
    if (S->magic!=STATE_MAGIC || (p!=CELLS && p!=FILES)) return 1;
    set_phase(CLOSING);retire();
    gx9_lut_library_touch_restore(&S->touch);
    FN1(0x041a0037u,S->parent_route);
    /* The originals bind model/index/root first; restore their auxiliary
     * selection, scroll and input bytes afterwards, following GM5's order.
     */
    ((void (*)(u32,u32,const struct gx9_lut_option *))0x0414db9du)(S->parent_menu,
        *(const u16 *)(S->parent_leaf+2),*(const struct gx9_lut_option * const *)(S->parent_leaf+12));
    ((void (*)(u32,u32))0x042fa775u)(*(const u16 *)S->parent_model,
        *(const u32 *)(S->parent_model+4));
    copy((void *)0x0613b0e0u,S->parent_leaf,sizeof(S->parent_leaf));
    copy((void *)0x0613b48cu,S->parent_model+8,8);
    FN1(0x041ab3c5u,S->parent_mode);
    ((void (*)(const void *))0x0414c141u)(S->parent_input);
    set_phase(S->view || S->result_view || __atomic_load_n(&S->pending,__ATOMIC_ACQUIRE)?RETIRED:CLOSED);
    refresh();return 0;
}

static void request(u32 operation,u32 file) {
    if (S->view_retired || S->result_view || __atomic_load_n(&S->pending,__ATOMIC_ACQUIRE)) return;
    S->operation=operation;S->file=file;S->status=0;
    __atomic_store_n(&S->cancel,0u,__ATOMIC_RELEASE);
    /* Queue first. The UI scheduler selects Standard only after an earlier
     * calibration job releases the worker and this request is claimed.
     */
    __atomic_store_n(&S->pending,operation,__ATOMIC_RELEASE);
    gx9_lut_library_schedule();
    /* The UI producer can consume immediate errors or a very fast native
     * result here. Accepted asynchronous work uses the original UI timer.
     */
    completion();
    refresh();
}

static void files_to_cells(void) {
    S->view_retired=S->view!=0;
    bind(GX9_LUT_LIBRARY_MENU_CELLS,S->cell,gx9_lut_library_cells);
    set_phase(CELLS);refresh();
}

static void completion(void) {
    struct gx9_lut_library_files *files;
    if (__atomic_load_n(&S->pending,__ATOMIC_ACQUIRE)!=DONE) return;
    files=(void *)S->result_view;
    /* SD commit is already complete. Finish its RAM metadata on this native
     * UI owner even if Back/dismissal arrived meanwhile. A refused publication
     * keeps DONE and its actual claimed slot for the next UI completion.
     */
    if (!S->status && (S->operation==GX9_LUT_LIBRARY_LOAD_REQUEST ||
        S->operation==GX9_LUT_LIBRARY_CLEAR_REQUEST) && gx9_lut_library_finish_import()) return;
    if (!S->status && S->operation==GX9_LUT_LIBRARY_REFRESH_REQUEST && gx9_lut_library_finish_refresh()) return;
    /* A late result is retained for its owner, never shown after dismissal. */
    if (__atomic_load_n(&S->cancel,__ATOMIC_ACQUIRE) || (phase()!=CELLS && phase()!=FILES)) {
        if (files) S->view_retired=1;
        __atomic_store_n(&S->pending,0u,__ATOMIC_RELEASE);
        if (!S->status && S->operation==GX9_LUT_LIBRARY_REFRESH_REQUEST) refresh();
        return;
    }
    if (!S->status && S->operation==GX9_LUT_LIBRARY_LIST_REQUEST) {
        if (!files || !files->count) S->status=files?NO_FILES:1u;
        else if (gx9_lut_library_publish_files(files)) S->status=2;
        else {
            S->view=(u32)files;S->result_view=0;
            bind(GX9_LUT_LIBRARY_MENU_FILES,0,files->rows);set_phase(FILES);
        }
    } else if (!S->status && S->operation==GX9_LUT_LIBRARY_LOAD_REQUEST) files_to_cells();
    __atomic_store_n(&S->pending,0u,__ATOMIC_RELEASE);refresh();
}

void gx9_lut_library_update(void) {
    if (enabled() && S->magic==STATE_MAGIC) {completion();release_retired_view();}
}
u32 gx9_lut_library_files_visible(void) {
    return enabled() && S->magic==STATE_MAGIC && phase()==FILES;
}
static int in_view(u32 pointer) {
    return S->view && pointer>=S->view && pointer-S->view<sizeof(struct gx9_lut_library_files);
}
static int roots_retired(void) {
    /* Native UI control root and ACTUAL native OSD root have different
     * layouts/addresses.04936e7c loads07fd710c before reading its row pointer;
     * never infer that drawing offset from the control structure.
     */
    return GET0(0x041b2eb5u)!=GX9_LUT_LIBRARY_MENU_FILES &&
        *(const volatile u16 *)(0x07fd3ca0u+8u)!=GX9_LUT_LIBRARY_MENU_FILES &&
        !in_view(*(const volatile u32 *)0x0613b0ecu) &&
        !in_view(*(const volatile u32 *)0x07fd710cu);
}
static void release_retired_view(void) {
    struct gx9_lut_library_files *view,*released;
    u32 p=phase();
    if (S->magic!=STATE_MAGIC || (p!=CELLS && p!=RETIRED && p!=CLOSED) ||
        __atomic_load_n(&S->pending,__ATOMIC_ACQUIRE)) return;
    if (S->view) {
        if (!(S->view_retired&VIEW_DRAW_ACK) || !roots_retired()) return;
        view=(void *)S->view;
    } else {
        /* A result never bound to the native screen needs no draw fence. */
        view=(void *)S->result_view;if (!view) return;
    }
    if (gx9_lut_library_workspace_can_release(view)) return;
    if (gx9_lut_library_release_view(&released) || released!=view) return;
    /* Reuse the native-owned session workspace, as in GM5. This only clears
     * its logical view. Image close remains a separate native-owner operation.
     */
    gx9_lut_library_workspace_release(released,(void *)0);
}
void gx9_lut_library_draw_ack(const u32 *message) {
    ((void (*)(const u32 *))0x042657b9u)(message);
    if (!enabled() || S->magic!=STATE_MAGIC || !S->view ||
        !(S->view_retired&VIEW_RETIRED) ||
        message[0]!=174u || message[1]!=0xb4u || message[2]!=0xb4000u ||
        message[3]!=0x07fd3ca0u || message[4]!=1u || !roots_retired()) return;
    /* Original task180 finished the full frame's row/text reads. Its two
     * post-reply tails only update fixed scalar/schedule records; no view
     * pointer is read there. Keep this proof if a worker still owns the job;
     * the original UI completion timer can release it after that job ends.
     */
    S->view_retired|=VIEW_DRAW_ACK;release_retired_view();
}
u32 gx9_lut_library_request_pending(void) {
    return S->magic==STATE_MAGIC && __atomic_load_n(&S->pending,__ATOMIC_ACQUIRE)!=0u;
}

void gx9_lut_library_event(u32 event,u32 value,u32 packet) {
    u32 menu,p,current,next,count;const struct gx9_lut_option *rows;
    if (!enabled() || S->magic!=STATE_MAGIC) goto stock;
    completion();p=phase();menu=GET0(0x041b2eb5u);
    if ((p!=CELLS && p!=FILES) ||
        menu!=(p==CELLS?GX9_LUT_LIBRARY_MENU_CELLS:GX9_LUT_LIBRARY_MENU_FILES)) {
        if (p==CELLS || p==FILES) {
            gx9_lut_library_touch_restore(&S->touch);retire();set_phase(RETIRED);
        }
        goto stock;
    }
    if (event==0x0f000010u) {
        count=p==CELLS?GX9_LUT_CELLS:((const struct gx9_lut_library_files *)S->view)->count;
        value=gx9_lut_library_touch_result(value,(const void *)packet,count);
        if (value==0x1004u) value=10u;
        else {
            if (__atomic_load_n(&S->pending,__ATOMIC_ACQUIRE)) return;
            if (value==0x1002u || value==0x100eu) value=7u;
            else {
                if (value==0x1008u) GET0(0x0414dd2fu);
                else if (value==0x1009u) GET0(0x0414dcffu);
                else if (value!=0x1015u && value!=0x1013u && value!=0x1014u) return;
                current=*(const volatile u16 *)0x0613b0e2u;
                if (current<count) {if (p==CELLS) S->cell=current;S->status=0;refresh();}
                return;
            }
        }
    } else if (event!=0x0f000002u) {
        /* Keep generic power/status/dialog processing in its original
         * parent. Do not run the stock option-specific key/touch actions
         * against a Library list.
         */
        FN3(0x041554c1u,event,value,packet);
        return;
    }
    if (value>=0x10003u && value<=0x10006u) value-=0x10000u;
    if (value<=2u) {
        gx9_lut_library_close();FN3(0x0419fc47u,event,value,packet);return;
    }
    if (value==8u || value==11u || value==10u) {
        if (__atomic_load_n(&S->pending,__ATOMIC_ACQUIRE)) {
            __atomic_store_n(&S->cancel,1u,__ATOMIC_RELEASE);
            gx9_lut_library_close();
        } else if (p==FILES) files_to_cells();
        else gx9_lut_library_close();
        return;
    }
    if (__atomic_load_n(&S->pending,__ATOMIC_ACQUIRE)) return;
    current=*(const volatile u16 *)0x0613b0e2u;
    rows=p==CELLS?gx9_lut_library_cells:((const struct gx9_lut_library_files *)S->view)->rows;
    count=p==CELLS?GX9_LUT_CELLS:((const struct gx9_lut_library_files *)S->view)->count;
    if (current>=count) return;
    if (value==7u || value==18u) {
        if (p==CELLS) {S->cell=current;request(GX9_LUT_LIBRARY_LIST_REQUEST,0);}
        else request(GX9_LUT_LIBRARY_LOAD_REQUEST,current);
        return;
    }
    /* Native Photo Style DISP/Reset uses logical key9. Only our cell screen
     * interprets it as Clear; native Photo Style/factory Reset is untouched. */
    if (value==9u && p==CELLS) {
        S->cell=current;request(GX9_LUT_LIBRARY_CLEAR_REQUEST,0);return;
    }
    if (value==3u || value==5u || value==14u || value==16u || value==30u)
        next=((u32 (*)(const struct gx9_lut_option *,u32,u32,u32))0x0413ca3bu)(rows,current,1u,0u);
    else if (value==4u || value==6u || value==15u || value==17u || value==31u)
        next=((u32 (*)(const struct gx9_lut_option *,u32,u32,u32))0x0413c9a5u)(rows,current,1u,0u);
    else return;
    if (next>=count) return;
    *(volatile u16 *)0x0613b0e2u=(u16)next;
    if (p==CELLS) S->cell=next;
    S->status=0;refresh();return;
stock:
    FN3(0x042a7d9bu,event,value,packet);
}

void gx9_lut_library_lifecycle(u32 notification) {
    FN1(0x042a806fu,notification);
    if (S->magic==STATE_MAGIC && notification==2u && (phase()==CELLS || phase()==FILES)) {
        gx9_lut_library_touch_restore(&S->touch);retire();set_phase(RETIRED);
    }
}

int gx9_lut_library_take_request(struct gx9_lut_library_request *out) {
    u32 expected;
    if (!out || S->magic!=STATE_MAGIC) return 1;
    expected=__atomic_load_n(&S->pending,__ATOMIC_ACQUIRE);
    if (expected!=GX9_LUT_LIBRARY_LIST_REQUEST && expected!=GX9_LUT_LIBRARY_LOAD_REQUEST &&
        expected!=GX9_LUT_LIBRARY_REFRESH_REQUEST && expected!=GX9_LUT_LIBRARY_CLEAR_REQUEST) return 2;
    if (!__atomic_compare_exchange_n(&S->pending,&expected,WORKING,0,__ATOMIC_ACQ_REL,__ATOMIC_RELAXED)) return 2;
    out->operation=S->operation;out->cell=S->cell+1u;out->file=S->file;
    return 0;
}
int gx9_lut_library_complete_request(u32 status,struct gx9_lut_library_files *files) {
    if (S->magic!=STATE_MAGIC || __atomic_load_n(&S->pending,__ATOMIC_ACQUIRE)!=WORKING ||
        (files && (S->operation!=GX9_LUT_LIBRARY_LIST_REQUEST || S->result_view || S->view ||
            ((u32)files&3u)))) return 1;
    S->status=status;S->result_view=(u32)files;
    __atomic_store_n(&S->pending,DONE,__ATOMIC_RELEASE);return 0;
}
u32 gx9_lut_library_cancelled(void) {return __atomic_load_n(&S->cancel,__ATOMIC_ACQUIRE);}

int gx9_lut_library_release_view(struct gx9_lut_library_files **released) {
    u32 p=phase();
    if (S->magic==STATE_MAGIC && (p==RETIRED || p==CLOSED)) completion();
    if (!released || S->magic!=STATE_MAGIC || (p!=CELLS && p!=RETIRED && p!=CLOSED) ||
        __atomic_load_n(&S->pending,__ATOMIC_ACQUIRE)) return 2;
    if (S->view) {
        if (!S->view_retired || gx9_lut_library_workspace_can_release((void *)S->view) ||
            gx9_lut_library_unpublish_files((void *)S->view)) return 2;
        *released=(void *)S->view;S->view=0;
    } else {*released=(void *)S->result_view;S->result_view=0;}
    S->view_retired=0;
    if (p==RETIRED && !S->result_view) set_phase(CLOSED);
    return 0;
}

static void draw(u32 file_list) {
    const struct gx9_lut_library_files *files;
    const struct gx9_lut_option *rows;
    u32 count,selected,index;
    if (!enabled() || S->magic!=STATE_MAGIC || phase()!=(file_list?FILES:CELLS)) return;
    files=(void *)S->view;
    if (file_list && (!files || !files->count || files->count>GX9_LUT_DIRECTORY_CAPACITY)) return;
    rows=file_list?files->rows:gx9_lut_library_cells;
    count=file_list?files->count:GX9_LUT_CELLS;
    selected=*(const volatile u16 *)0x07fd7102u;
    index=*(const volatile u16 *)0x07e5bf30u;
    /* This native renderer's FIRST load uses the derived physical index.
     * Call it only with our expected immutable root and a successful native
     * prepass. Do not expose an old modal/snapshot root or an invalid index.
     * The indices and page geometry are still calculated entirely by GX9.
     */
    if (!GET0(0x04933783u) || *(const volatile u32 *)0x07fd710cu!=(u32)rows ||
        selected>=count || index>=count || rows[index].identifier!=selected) return;
    /* Original Language callback048795ae calls this renderer with resource5a
     * and native24-byte descriptors. It owns layout, row iteration, palette,
     * selected/page state AND100e hit rectangles via049531b2. Keep its known
     * layout key5a; the existing text bridge projects only our screen's title.
     * In particular, native selected-ID is07fd7102, not the former adapter's
     * mistaken07fd7104 auxiliary selection. No custom row loop remains.
     */
    ((void (*)(u32,const struct gx9_lut_list_caption *))0x0493c10du)(0x5au,
        file_list?files->captions:gx9_lut_library_cell_captions);
}
void gx9_lut_library_draw_cells(void) {
    u32 width,x,y;
    draw(0);
    if(!enabled() || phase()!=CELLS ||
        *(const volatile u32 *)0x07fd710cu!=(u32)gx9_lut_library_cells) return;
    /* Same native DISP icon, footer renderer, font and display-origin/bottom
     * queries as Photo Style0494b4b0's DISP/Reset hint. Only the label and
     * owned hit ID differ; no second menu or extra cell/action is added. */
    width=28u+((u32 (*)(u32,u32))0x048d2e67u)(0x183cu,2u)+
        ((u32 (*)(u32,u32))0x048d2e67u)(GX9_LUT_LIBRARY_STATIC_RESOURCE_FIRST+2u,4u);
    /* Native Photo Style's same hint starts after its64px Back reservation
     * plus16px spacing (0494b50e..0494b514). Preserve that spacing here. */
    x=((u32 (*)(void))0x048d3e9bu)()+64u+16u;
    y=((u32 (*)(u32))0x048d3e3bu)(0u)-4u;
    ((void (*)(u32,u32,u32,u32,u32,u32,u32,u32,u32,u32,u32,u32,u32))0x04945315u)(
        x,y,width,64u,0x10e2u,0u,0x183cu,2u,GX9_LUT_LIBRARY_STATIC_RESOURCE_FIRST+2u,4u,0u,1u,0u);
}
void gx9_lut_library_draw_files(void) {draw(1);}

static const struct gx9_lut_draw_callback callbacks[2]={
    {GX9_LUT_LIBRARY_MENU_CELLS,0,(u32)gx9_lut_library_draw_cells,1},
    {GX9_LUT_LIBRARY_MENU_FILES,0,(u32)gx9_lut_library_draw_files,1}
};
const struct gx9_lut_draw_callback *gx9_lut_library_find_draw(
        const struct gx9_lut_draw_callback *table,u32 identifier,u32 limit) {
    if ((u32)table!=0x04a2142cu || limit!=0xffffu ||
        identifier-GX9_LUT_LIBRARY_MENU_CELLS>=2u || !enabled()) return (void *)0;
    return &callbacks[identifier-GX9_LUT_LIBRARY_MENU_CELLS];
}
u32 gx9_lut_library_is_list(u32 identifier) {
    if (identifier-GX9_LUT_LIBRARY_MENU_CELLS>=2u || !enabled()) return 0;
    /* A native return record can outlive a File screen. After unpublication,
     * its old MenuID must not cause the native prepass to read a reused view.
     * The cells table is permanent; a file list requires its actual immutable
     * publication, retained through the qualified renderer/worker boundary.
     */
    return identifier==GX9_LUT_LIBRARY_MENU_CELLS || __atomic_load_n(
        &((const struct gx9_lut_context *)GX9_LUT_CONTEXT_ADDRESS)->library_files,
        __ATOMIC_ACQUIRE)!=0u;
}

static const u16 title_cells[]={'L','U','T',' ','L','i','b','r','a','r','y',0};
static const u16 title_files[]={'L','o','a','d',' ','L','U','T',' ','(','S','t','a','n','d','a','r','d',')',0};
static const u16 hint_cells[]={'C','l','e','a','r',0};
static const u16 hint_files[]={'S','E','T',':',' ','l','o','a','d',' ','S','t','a','n','d','a','r','d',' ',' ','B','a','c','k',0};
static const u16 empty[]={'E','m','p','t','y',0};
static const u16 loaded[]={'L','o','a','d','e','d',0};
static const u16 busy[]={'W','o','r','k','i','n','g','.','.','.',0};
static const u16 error[]={'C','o','u','l','d',' ','n','o','t',' ','l','o','a','d',' ','L','U','T',0};
static const u16 no_files[]={'N','o',' ','L','U','T',' ','f','i','l','e','s',0};
static const u16 no_card_files[]={'N','o',' ','f','i','l','e','s',0};
const u16 *gx9_lut_library_static_text(u32 resource) {
    static const u16 * const text[GX9_LUT_LIBRARY_STATIC_RESOURCES]={
        title_cells,title_files,hint_cells,hint_files,empty,loaded,busy,error,no_files};
    u32 index=resource-GX9_LUT_LIBRARY_STATIC_RESOURCE_FIRST;
    if (resource==0x5au && enabled()) {
        index=*(const volatile u16 *)(0x07fd3ca0u+8u)-GX9_LUT_LIBRARY_MENU_CELLS;
        if (index>=2u) return (void *)0;
        if (__atomic_load_n(&S->pending,__ATOMIC_ACQUIRE)) index=6;
        else if (S->status) {
            index=S->status==NO_FILES?8u:7u;
            if (index==8u && !gx9_lut_library_worker_scan_count()) return no_card_files;
        }
    }
    return index<GX9_LUT_LIBRARY_STATIC_RESOURCES && enabled()?text[index]:(void *)0;
}

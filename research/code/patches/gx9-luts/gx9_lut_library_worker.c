/* Use ORIGINAL GX9 callback tasks49..56, not a new task or shared FS hook.
 * The native submitter is void and can drop a full-pool request. Acceptance
 * is established by our started-token or a matching live native record.
 * Tokens use private, nondereferenced addresses in the final32 owned state
 * bytes; avoid every live native token before reuse, including worker57.
 * No request/workspace access follows final controller result publication.
 */
#include "gx9_lut_library_worker.h"
#include "gx9_lut_image_lease.h"
#include "gx9_lut_import.h"
#include "gx9_lut_sd.h"
#include "gx9_lut_persistence.h"
#include "gx9_lut_style_session.h"
#define W_ADDRESS (GX9_LUT_LIBRARY_STATE_ADDRESS+GX9_LUT_LIBRARY_WORKER_OFFSET)
#define TOKENS (GX9_LUT_LIBRARY_STATE_ADDRESS+GX9_LUT_LIBRARY_STATE_BYTES-32u)
#define IDLE 0u
#define QUEUED 1u
#define RUNNING 2u
#define HELD 3u
#define FAILED 4u
#define CLEANUP 3u
#define SAVE_SETTINGS 6u
#define BUSY 0x20002u
#define NO_WORKSPACE 0x20003u
#define NO_STORAGE 0x20004u
#define NO_TIMER 0x20008u

struct library_worker {
    u32 phase,token,started,base,capacity,view,status,command;
    struct gx9_lut_library_request request;
    struct gx9_lut_image_lease lease;
    u32 timer;
};
struct native_callback_record {u32 callback,busy,argument,group;};
struct native_UI_timer {u32 flags,identifier,period_low,period_high,time_low,time_high,callback,padding;};
typedef char worker_layout_fits[sizeof(struct library_worker)<=GX9_LUT_LIBRARY_WORKER_BYTES-32u?1:-1];
typedef char worker_workspace_size[sizeof(struct gx9_lut_directory)+sizeof(struct gx9_lut_library_files)+sizeof(struct gx9_lut_import)==GX9_LUT_LIBRARY_WORKSPACE_BYTES?1:-1];
typedef char worker_tokens_do_not_overlap[W_ADDRESS+sizeof(struct library_worker)<=TOKENS?1:-1];
#define W ((struct library_worker *)W_ADDRESS)
#define NATIVE ((const volatile struct native_callback_record *)0x0634cc70u)

static u32 phase(void) {return __atomic_load_n(&W->phase,__ATOMIC_ACQUIRE);}
static void set_phase(u32 value) {__atomic_store_n(&W->phase,value,__ATOMIC_RELEASE);}
static struct gx9_lut_import *import_job(void) {
    return (void *)(W->base+sizeof(struct gx9_lut_directory)+sizeof(struct gx9_lut_library_files));
}
static const struct native_UI_timer *timer_lookup(void) {
    return ((const struct native_UI_timer *(*)(u32))0x042627cfu)(W_ADDRESS);
}
static int own_timer(const struct native_UI_timer *timer) {
    return timer && (u32)timer==W->timer && (timer->flags&1u) &&
        timer->identifier==W_ADDRESS && timer->callback==(u32)gx9_lut_library_completion_tick;
}
static u32 arm_completion(void) {
    const struct native_UI_timer *timer=timer_lookup();
    if (W->timer) return own_timer(timer)?0u:NO_TIMER;
    /* Native Start replaces an existing ID. Refuse a collision instead of
     * altering another UI owner's timer. Reserve a timer BEFORE native Submit.
     */
    if (timer || ((int (*)(u32,u32,u32,void (*)(u32)))0x042626b3u)(
            W_ADDRESS,50u,1u,gx9_lut_library_completion_tick)) return NO_TIMER;
    timer=timer_lookup();W->timer=(u32)timer;
    return own_timer(timer)?0u:NO_TIMER;
}
void gx9_lut_library_completion_tick(u32 identifier) {
    u32 p;
    if (identifier!=W_ADDRESS || !own_timer(timer_lookup())) return;
    gx9_lut_library_update();
    /* A calibration save can already own this worker when a Library request
     * arrives. Keep that request queued and submit it after the save finishes.
     * Neither operation may overwrite the other's command or completion.
     */
    (void)gx9_lut_library_schedule();
    (void)gx9_lut_library_schedule_settings();p=phase();
    /* Worker phase can change before its final controller publication. Do
     * not stop between those two stores, or that result could lose its wake.
     * The fixed worker/controller state outlives the image-buffer allocation.
     */
    if (p!=QUEUED && p!=RUNNING && !gx9_lut_library_request_pending() && own_timer(timer_lookup())) {
        ((void (*)(u32))0x0426269bu)(W_ADDRESS);W->timer=0;
    }
}
static int choose_token(void) {
    u32 candidate,i,j;
    for (i=0;i<8u;++i) {
        candidate=TOKENS+i*4u;
        for (j=0;j<9u;++j) if (NATIVE[j].busy==1u && NATIVE[j].group==candidate) break;
        if (j==9u) {W->token=candidate;return 1;}
    }
    return 0;
}
static int submitted(void) {
    u32 i;
    if (__atomic_load_n(&W->started,__ATOMIC_ACQUIRE)==W->token) return 1;
    for (i=0;i<9u;++i)
        if (NATIVE[i].busy==1u && NATIVE[i].callback==(u32)gx9_lut_library_worker &&
            NATIVE[i].argument==W_ADDRESS && NATIVE[i].group==W->token) return 1;
    return 0;
}
static int submit(void) {
    if (!choose_token()) return 0;
    __atomic_store_n(&W->started,0u,__ATOMIC_RELAXED);set_phase(QUEUED);
    ((void (*)(void (*)(u32,u32),u32,u32))0x042b5b9du)(
        gx9_lut_library_worker,W_ADDRESS,W->token);
    return submitted();
}

int gx9_lut_library_schedule_settings(void) {
    u32 p=phase();
    if(((const struct gx9_lut_ui_state *)GX9_LUT_UI_ADDRESS)->settings_enabled<2u ||
       !GX9_LUT_PERSIST->dirty || GX9_LUT_PERSIST->error || gx9_lut_style_session_active() ||
       p==QUEUED || p==RUNNING || gx9_lut_library_request_pending() ||
       (W->base && import_job()->phase))return 2;
    if(arm_completion())return 2;
    /* Selection/opacity/publication call settings_save while they still own
     * the shared I/O writer gate. Arm the existing UI timer, but defer the
     * settings job until that owner has completed its metadata publication.
     */
    if(__atomic_load_n(&((struct gx9_lut_snapshot_state *)GX9_LUT_SNAPSHOT_ADDRESS)->writer_gate,
            __ATOMIC_ACQUIRE))return 2;
    W->command=SAVE_SETTINGS;
    if(submit())return 0;
    set_phase(W->view?HELD:IDLE);return 2;
}

int gx9_lut_library_workspace_attach(void *allocation,u32 bytes) {
    u32 base=(u32)allocation,p=phase();
    if (!gx9_lut_ready() || !allocation || (base&3u) || bytes<GX9_LUT_LIBRARY_WORKSPACE_BYTES ||
        base>0xffffffffu-bytes || W->base || W->lease.child || W->lease.pool ||
        (p!=IDLE && p!=FAILED)) return 1;
    /* A fresh native lease may contain stale bytes. Initialize only its
     * directory header here; the native worker initializes the full query
     * and file view. No previous allocation's cursor is interpreted as live.
     */
    ((void *(*)(void *,u32,u32))0x04177185u)(allocation,0,128u);
    W->base=base;W->capacity=bytes;
    ((void *(*)(void *,u32,u32))0x04177185u)(import_job(),0,sizeof(struct gx9_lut_import));
    W->view=0;W->status=0;set_phase(IDLE);return 0;
}
int gx9_lut_library_workspace_can_release(const struct gx9_lut_library_files *released) {
    struct gx9_lut_directory *directory=(void *)W->base;
    u32 p=phase();
    if (p==QUEUED || p==RUNNING || !W->base || directory->cursor || gx9_lut_import_retained(import_job()) ||
        (W->view && (u32)released!=W->view) || (!W->view && released)) return 2;
    return 0;
}
int gx9_lut_library_workspace_release(const struct gx9_lut_library_files *released,void **allocation) {
    if (gx9_lut_library_workspace_can_release(released) ||
        (allocation && (W->lease.child || W->lease.pool ||
            W->base==GX9_LUT_LIBRARY_WORKSPACE_ADDRESS))) return 2;
    /* The caller establishes UI quiescence and supplies the controller's
     * actual released view. A cleared publication pointer is NOT that proof.
     */
    W->view=0;W->status=0;set_phase(IDLE);
    if (allocation) {*allocation=(void *)W->base;W->base=W->capacity=0;}
    return 0;
}
int gx9_lut_library_workspace_close(const struct gx9_lut_library_files *released) {
    int status;
    if (!W->lease.child || W->base!=W->lease.cpu ||
        gx9_lut_library_workspace_release(released,(void *)0)) return 2;
    status=gx9_lut_image_lease_close(&W->lease);
    if (!W->lease.cpu) W->base=W->capacity=0;
    if (status) {W->status=(u32)status;set_phase(FAILED);}
    return status;
}
static u32 acquire_workspace(void) {
    if (W->base) return 0;
    /* The early LUT installer has returned; no callable/shared LUT code is
     * retained in its load area. This is already our reserved20KiB, not a
     * new fixed RAM claim or a native image-buffer allocation/mapping.
     * Keep it until the existing renderer/worker retirement permits reuse.
     */
    W->base=GX9_LUT_LIBRARY_WORKSPACE_ADDRESS;
    W->capacity=GX9_LUT_LIBRARY_WORKSPACE_CAPACITY;
    ((void *(*)(void *,u32,u32))0x04177185u)((void *)W->base,0,128u);
    ((void *(*)(void *,u32,u32))0x04177185u)(import_job(),0,sizeof(struct gx9_lut_import));
    return 0;
}

int gx9_lut_library_schedule(void) {
    struct gx9_lut_library_request request;
    u32 p=phase(),error=0;
    if (p==QUEUED || p==RUNNING) return 2;
    if (gx9_lut_library_take_request(&request)) return 1;
    if (request.operation!=GX9_LUT_LIBRARY_LIST_REQUEST && request.operation!=GX9_LUT_LIBRARY_LOAD_REQUEST &&
        request.operation!=GX9_LUT_LIBRARY_REFRESH_REQUEST && request.operation!=GX9_LUT_LIBRARY_CLEAR_REQUEST) error=NO_STORAGE;
    /* This scheduler runs on the original UI owner. Claiming the request
     * before Standard selection prevents its dirty calibration save from
     * stealing the shared worker. An earlier save has already finished.
     * The filesystem worker never applies a native Photo Style itself.
     */
    if (!error && (request.operation==GX9_LUT_LIBRARY_LOAD_REQUEST ||
        request.operation==GX9_LUT_LIBRARY_CLEAR_REQUEST)) error=(u32)gx9_lut_menu_commit(0,0);
    /* UI owner only reserves its completion timer and submits the request.
     * Native allocation/mapping can wait on image services; keep it with
     * directory/import work on the original background callback task.
     */
    if (!error) error=arm_completion();
    if (error) {W->status=error;gx9_lut_library_complete_request(error,(void *)0);return 1;}
    W->request=request;W->command=request.operation;W->status=0;
    if (submit()) return 0;
    W->status=BUSY;set_phase(FAILED);
    gx9_lut_library_complete_request(BUSY,(void *)0);return 2;
}

void gx9_lut_library_worker(u32 argument,u32 group) {
    struct gx9_lut_directory *directory;
    struct gx9_lut_library_files *files;
    u32 result;
    if (argument!=W_ADDRESS || group!=W->token || phase()!=QUEUED) return;
    __atomic_store_n(&W->started,group,__ATOMIC_RELEASE);set_phase(RUNNING);
    if(W->command==SAVE_SETTINGS) {
        result=(u32)gx9_lut_settings_sd_write();
        /* Busy is retried by our existing UI timer; an actual I/O failure is
         * retained until a later explicit adjustment asks for another save.
         * There is no Library request/completion associated with this job.
         */
        if(result!=2u) {
            GX9_LUT_PERSIST->error=result;
            ((struct gx9_lut_context *)GX9_LUT_CONTEXT_ADDRESS)->error=result;
        }
        set_phase(W->view?HELD:IDLE);return;
    }
    directory=(void *)W->base;
    if (W->command==CLEANUP) {
        W->status=gx9_lut_import_discard(import_job());
        if (!W->status && directory->cursor) W->status=gx9_lut_directory_close(directory);
        set_phase(W->status?FAILED:W->view?HELD:IDLE);return;
    }
    if (W->command==GX9_LUT_LIBRARY_REFRESH_REQUEST) {
        result=W->view?BUSY:(u32)gx9_lut_sd_refresh_prepare(&W->request.file);
        W->status=result;set_phase(result?FAILED:IDLE);
        gx9_lut_library_complete_request(result,(void *)0);return;
    }
    result=acquire_workspace();
    if (!result && (!W->base || W->capacity<GX9_LUT_LIBRARY_WORKSPACE_BYTES)) result=NO_WORKSPACE;
    if (!result && (gx9_lut_import_retained(import_job()) ||
        (W->command==GX9_LUT_LIBRARY_LIST_REQUEST && W->view) ||
        (W->command==GX9_LUT_LIBRARY_LOAD_REQUEST && !W->view) ||
        ((const struct gx9_lut_directory *)W->base)->cursor)) result=BUSY;
    if (result) {
        W->status=result;set_phase(FAILED);
        gx9_lut_library_complete_request(result,(void *)0);return;
    }
    directory=(void *)W->base;
    if (W->command==GX9_LUT_LIBRARY_LOAD_REQUEST || W->command==GX9_LUT_LIBRARY_CLEAR_REQUEST) {
        result=(u32)(W->command==GX9_LUT_LIBRARY_CLEAR_REQUEST?
            gx9_lut_clear_prepare(import_job(),W->request.cell):
            gx9_lut_import_prepare(import_job(),directory,W->request.file,W->request.cell,1u));
        if (!result) result=(u32)gx9_lut_sd_stage(import_job());
        if (import_job()->phase!=GX9_LUT_IMPORT_PUBLISH) {
            u32 cleanup=(u32)gx9_lut_import_discard(import_job());
            if (!result) result=cleanup;
        }
        W->status=result;set_phase(import_job()->phase==GX9_LUT_IMPORT_PUBLISH || W->view?HELD:FAILED);
        gx9_lut_library_complete_request(result,(void *)0);return;
    }
    files=(void *)(W->base+sizeof(*directory));
    result=gx9_lut_library_cancelled()?GX9_LUT_DIRECTORY_CANCELLED:
        gx9_lut_directory_init(directory,sizeof(*directory));
    if (!result) result=gx9_lut_directory_scan(directory);
    if (!result && gx9_lut_library_cancelled()) result=GX9_LUT_DIRECTORY_CANCELLED;
    if (!result) result=gx9_lut_library_files_prepare(directory,files);
    W->status=result;
    if (!result) {W->view=(u32)files;set_phase(HELD);}
    else {files=(void *)0;set_phase(FAILED);}
    /* The UI may retire/release/reuse this lease as soon as completion is
     * observed. Touch neither W nor directory/files after this call.
     */
    gx9_lut_library_complete_request(result,files);
}

int gx9_lut_library_worker_cleanup(void) {
    u32 p=phase();
    if (p==QUEUED || p==RUNNING || !W->base || import_job()->phase) return 2;
    if (!((const struct gx9_lut_directory *)W->base)->cursor && !gx9_lut_import_retained(import_job())) {
        set_phase(W->view?HELD:IDLE);return 0;
    }
    if (W->view && ((const struct gx9_lut_directory *)W->base)->cursor) return 2;
    if ((W->status=arm_completion())) {set_phase(FAILED);return 2;}
    W->command=CLEANUP;
    if (submit()) return 0;
    W->status=BUSY;set_phase(FAILED);return 2;
}
int gx9_lut_library_finish_import(void) {
    u32 result;
    if (phase()!=HELD || (W->command!=GX9_LUT_LIBRARY_LOAD_REQUEST &&
        W->command!=GX9_LUT_LIBRARY_CLEAR_REQUEST) || !W->base || W->status) return 2;
    result=(u32)gx9_lut_sd_publish(import_job());
    if (result) return (int)result;
    /* A durable import stays successful if retired staging needs cleanup.
     * The workspace retains its actual descriptor; no raw fd is retried.
     */
    if (gx9_lut_import_retained(import_job())) gx9_lut_library_worker_cleanup();
    return 0;
}
int gx9_lut_library_finish_refresh(void) {
    if (phase()!=IDLE || W->command!=GX9_LUT_LIBRARY_REFRESH_REQUEST || W->status) return 2;
    return gx9_lut_sd_refresh_publish(W->request.file);
}
u32 gx9_lut_library_worker_scan_count(void) {
    return W->base?((const struct gx9_lut_directory *)W->base)->native_count:0u;
}

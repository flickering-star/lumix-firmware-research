/* Complete original GM transfer RPC bodies. Ordinary C parameters describe
 * native register/stack arguments; this is not a replacement native ABI.
 * The mapper binds every instruction and CALL frame on GM5, GM1 and GM1S.
 * OS delivery, allocator internals and device execution remain imported.
 * Syntax compilation only; no execution equivalence claim.
 */
#include <stddef.h>
#include <stdint.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef int16_t s16;
typedef uint32_t u32;
typedef int32_t s32;
#define PTR32(v) ((void *)(uintptr_t)(u32)(v))
#define RPC_INIT_RESULT 1

struct rpc_context {
    u32 flags,control4,control8,allocator12,allocator16;
};
struct rpc_message {
    u16 state,unspecified2;
    u32 allocator,context,completion_argument,completion_callback;
    u32 request_id,request_bytes;
    u8 payload[];
};
struct rpc_completion {
    u16 handle,unspecified2;
    u32 mask,result,output,output_bytes;
};
_Static_assert(offsetof(struct rpc_message,payload)==28u,"native message header");
_Static_assert(sizeof(struct rpc_completion)==20u,"native completion size");
_Static_assert(offsetof(struct rpc_completion,result)==8u,"native result word");
_Static_assert(offsetof(struct rpc_completion,output)==12u,"native output word");

extern s32 gm5_native_7bd4e9e7(u32 bytes,void *allocator,u32 *output_address);
extern s32 gm5_native_7bd4ea56(void *allocator,volatile struct rpc_message *message);
extern void gm5_native_7bd4e3df(u32 bytes,void *destination,const void *source);
extern void gm5_native_7bd4e3ca(void);
extern u32 gm5_native_7bd4ea93(void); /* original PSW low half */
extern s32 gm5_native_7be02067(u16 *task_id);
extern s32 gm5_native_7be02390(s16 endpoint,volatile struct rpc_message *message);
extern s32 gm5_native_7be046bb(s16 endpoint,volatile struct rpc_message *message);
extern s32 gm5_native_7be063ce(s16 endpoint,volatile struct rpc_message *message);
extern s32 gm5_native_7be015be(s16 handle,u32 inverted_mask);
extern s32 gm5_native_7be08138(s16 handle,u32 mask,u32 *observed,u32 zero_a1);
extern s32 gm5_native_7be06199(s16 handle,u32 mask);

/* 7bd4e097..7bd4e0fa. A0=context, A1=completion argument; the callback
 * and request pointer arrive through original stack words. Allocate 28+size,
 * initialize the listed header fields and copy only when request is nonnull.
 * Header halfword2 and a null request's payload remain unspecified.
 */
volatile struct rpc_message *gm5_rpc_allocate(u32 request_id,u32 request_bytes,
    const volatile struct rpc_context *context,u32 completion_argument,
    u32 completion_callback,const void *request)
{
    if (context==NULL) return NULL;
    u32 allocated;
    if (gm5_native_7bd4e9e7(28u+request_bytes,PTR32(context->allocator12),&allocated)!=0)
        return NULL;
    volatile struct rpc_message *message=PTR32(allocated);
    message->state=0u;
    message->allocator=context->allocator12;
    message->context=(u32)(uintptr_t)context;
    message->completion_argument=completion_argument;
    message->completion_callback=completion_callback;
    message->request_id=request_id;
    message->request_bytes=request_bytes;
    if (request!=NULL)
        gm5_native_7bd4e3df(request_bytes,PTR32(allocated+28u),request);
    return message;
}

/* 7bd4e180..7bd4e196. Allocation-release failure maps to 80000001. */
s32 gm5_rpc_free(volatile struct rpc_message *message)
{
    return gm5_native_7bd4ea56(PTR32(message->allocator),message)==0
        ?0:(s32)0x80000001u;
}

/* 7bd4e226..7bd4e2dd. Original context/PSW routing is retained, including
 * the separate current-task-ID query and bit15 test in the flag0/PSW700 arm.
 * Endpoint IDs come from context control halfword6, not from request_id.
 * No transport or hardware completion follows merely from a zero post return.
 */
s32 gm5_rpc_post(volatile struct rpc_message *message)
{
    if (message->state!=0u) return (s32)0x80000001u;
    gm5_native_7bd4e3ca();
    u32 psw=gm5_native_7bd4ea93();
    const volatile struct rpc_context *context=PTR32(message->context);
    s32 status;
    if (context->flags&1u) {
        const volatile u16 *control=PTR32(context->control8);
        s16 endpoint=(s16)control[3];
        if (((u16)psw&0x700u)!=0x700u)
            status=gm5_native_7be02390(endpoint,message);
        else
            status=gm5_native_7be046bb(endpoint,message);
    } else if (((u16)psw&0x700u)!=0x700u) {
        message->state|=16u;
        context=PTR32(message->context);
        const volatile u16 *control=PTR32(context->control4);
        status=gm5_native_7be02390((s16)control[3],message);
    } else {
        u16 task_id;
        s32 task_status=gm5_native_7be02067(&task_id);
        if (task_status==0 && (task_id&0x8000u)!=0u) {
            context=PTR32(message->context);
            const volatile u16 *control=PTR32(context->control8);
            status=gm5_native_7be063ce((s16)control[3],message);
        } else {
            message->state|=16u;
            context=PTR32(message->context);
            const volatile u16 *control=PTR32(context->control4);
            status=gm5_native_7be046bb((s16)control[3],message);
        }
    }
    return status==0?0:(s32)0x800000c9u;
}

/* 7bd4e39c..7bd4e3ca. Null allocation maps to80000004. A post failure
 * frees the allocation, ignoring that cleanup result and returning the post
 * status. Success leaves the allocation to its recipient/completion path.
 */
s32 gm5_rpc_enqueue(u32 request_id,u32 request_bytes,
    const volatile struct rpc_context *context,const void *request,
    u32 completion_argument,u32 completion_callback)
{
    volatile struct rpc_message *message=gm5_rpc_allocate(request_id,request_bytes,
        context,completion_argument,completion_callback,request);
    if (message==NULL) return (s32)0x80000004u;
    s32 result=gm5_rpc_post(message);
    if (result!=0) (void)gm5_rpc_free(message);
    return result;
}

/* 7bd4e31f..7bd4e343. Native D0=result, A0=completion, A1=reply.
 * Result is stored first, then output_bytes are copied, then the saved event
 * mask is signalled. Neither copy nor signal return is inspected here.
 */
void gm5_rpc_signal(u32 result,volatile struct rpc_completion *completion,
    const void *reply)
{
    completion->result=result;
    gm5_native_7bd4e3df(completion->output_bytes,PTR32(completion->output),reply);
    (void)gm5_native_7be06199((s16)completion->handle,completion->mask);
}

/* 7bd4e343..7bd4e39c. GM1 omits the two instructions that initialize
 * completion.result, an explicit source variant retained by RPC_INIT_RESULT.
 * Clear-event and wait returns are ignored. A zero enqueue return therefore
 * leads to the original wait and result-word read, without an invented extra
 * readiness/error gate. The pointed completion object stays on this stack.
 */
s32 gm5_rpc_submit(u32 request_id,u32 request_bytes,
    const volatile struct rpc_context *context,const void *request,
    void *output,u32 output_bytes,s16 handle,u32 mask)
{
    struct rpc_completion completion;
    completion.output=(u32)(uintptr_t)output;
    completion.output_bytes=output_bytes;
    completion.handle=(u16)handle;
    completion.mask=mask;
#if RPC_INIT_RESULT
    completion.result=0u;
#endif
    (void)gm5_native_7be015be(handle,~mask);
    s32 result=gm5_rpc_enqueue(request_id,request_bytes,context,request,
        (u32)(uintptr_t)&completion,(u32)(uintptr_t)gm5_rpc_signal);
    if (result!=0) return result;
    u32 observed;
    (void)gm5_native_7be08138(handle,mask,&observed,0u);
    return (s32)completion.result;
}

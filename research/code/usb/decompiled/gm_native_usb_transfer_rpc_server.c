/* Complete original GM transfer-RPC server, reply-receiver, cache-coherency
 * and storage-driver wrapper bodies on GM5. Ordinary C parameters describe
 * native register/stack arguments; this is not a replacement native ABI.
 * The mapper binds every instruction, scalar and CALL frame on GM5, GM1 and
 * GM1S. Low-level RTOS mailbox delivery, allocator internals and block-device
 * I/O remain imported. Syntax compilation only; no execution parity claim.
 */
#include <stddef.h>
#include <stdint.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef int16_t s16;
typedef uint32_t u32;
typedef int32_t s32;

#define PTR32(v) ((void *)(uintptr_t)(u32)(v))
#define HALF(a) (*(volatile u16 *)(uintptr_t)(u32)(a))
#define WORD(a) (*(volatile u32 *)(uintptr_t)(u32)(a))
#define RPC_REQ_BASE 40u

struct rpc_context {
    u32 flags,control4,control8,allocator12,allocator16;
};
struct rpc_message {
    u16 state,unspecified2;
    u32 allocator,context,completion_argument,completion_callback;
    u32 result_or_id,request_bytes;
    u8 payload[];
};
struct rpc_transfer_request {
    u8 unspecified0[12];
    u32 buffer12,count16,lba20;
    u8 unspecified24[4];
    u16 kind28,selector30;
    u8 unspecified32[4];
};
struct storage_arg5 {
    u32 buffer;
    u8 flag;
};
struct storage_vtable {
    u32 reserved[5];
    u32 read_fn;
    u32 write_fn;
};

typedef void (*rpc_completion_fn)(u32 result,void *argument,const void *payload);
typedef u32 (*storage_vtable_fn)(void *handle,void *buf_or_arg,u32 count,u32 lba,u32 *raw_status);

_Static_assert(offsetof(struct rpc_message,payload)==28u,"native rpc message header");
_Static_assert(offsetof(struct rpc_transfer_request,buffer12)==12u,"request buffer");
_Static_assert(offsetof(struct rpc_transfer_request,kind28)==28u,"request kind");
_Static_assert(offsetof(struct rpc_transfer_request,selector30)==30u,"request selector");
_Static_assert(sizeof(struct rpc_transfer_request)==36u,"request size");

extern s32 gm5_native_7bd4e9e7(u32 bytes,void *allocator,u32 *output_address);
extern s32 gm5_native_7bd4ea56(void *allocator,volatile struct rpc_message *message);
extern void gm5_native_7bd4e3df(u32 bytes,void *destination,const void *source);
extern s32 gm5_native_7bd4e180(volatile struct rpc_message *message); /* rpc_free */
extern s32 gm5_native_7bd4e226(volatile struct rpc_message *message); /* rpc_post */
extern u32 gm5_native_7bd4e091(void); /* current MN103 core ID */
extern u32 gm5_native_7bd4ea9e(void); /* disable IRQ, return saved PSW */
extern void gm5_native_7bd4eaaa(u16 saved_psw); /* restore PSW */
extern void gm5_native_7bc814c4(u32 cpu_id);
extern void gm5_native_7bc814d1(const u32 *sync_args);
extern void gm5_native_7bc814de(void);
extern s32 gm5_native_7be02067(u16 *task_id);
extern s32 gm5_native_7be046bb(s16 endpoint,volatile struct rpc_message *message);
extern s32 gm5_native_7be05113(s16 endpoint,volatile struct rpc_message **message_out);
extern s32 gm5_native_7be063ce(s16 endpoint,volatile struct rpc_message *message);
extern void gm5_native_401dc855(void); /* Core 0 reply-task init hook (empty retf) */
extern void gm5_native_7be71fa3(void); /* Core 1 server-task init hook (empty retf) */
extern s32 gm5_native_7be71fa6(const void *req,void *rep);
extern s32 gm5_native_7be7203b(const void *req,void *rep);
extern s32 gm5_native_7be7206e(const void *req,void *rep);
extern s32 gm5_native_7be7209b(const void *req,void *rep);
extern s32 gm5_native_7be72123(const void *req,void *rep);
extern s32 gm5_native_7be72150(const void *req,void *rep);
extern s32 gm5_native_7bdc3503(void *handle,const struct storage_arg5 *arg,u32 count,u32 lba);
extern s32 gm5_native_7bdc3803(void *handle,const struct storage_arg5 *arg,u32 count,u32 lba);

/* 7bd4e3ca..7bd4e3df. Reads core ID at 0x00008050 and invokes 7bc814d1({core,2}). */
void gm5_rpc_srv_cache_sync(void)
{
    u32 args[2];
    args[0]=WORD(0x00008050u);
    args[1]=2u;
    gm5_native_7bc814d1(args);
}

/* 7bd4e4ea..7bd4e5b2. Bitmask cache/coherency helper. Transfer paths pass 48 (0x30). */
void gm5_rpc_srv_cache_op(u32 mask)
{
    if (mask&1u) {
        u32 p0=0x70000000u,p1=0x70001000u,p2=0x70002000u,p3=0x70003000u;
        for (s32 i=0;i<32;i++) {
            u32 saved=gm5_native_7bd4ea9e();
            const volatile u32 *w0=PTR32(p0),*w1=PTR32(p1),*w2=PTR32(p2),*w3=PTR32(p3);
            for (u32 j=0;j<4u;j++) {
                (void)*w0;(void)*w1;(void)*w2;(void)*w3;
                w0+=4;w1+=4;w2+=4;w3+=4;
            }
            gm5_native_7bd4eaaa((u16)saved);
            p0+=64u;p1+=64u;p2+=64u;p3+=64u;
        }
    }
    if (mask&4u) gm5_native_7bc814de();
    u32 cpu=gm5_native_7bd4e091();
    if (mask&8u) gm5_native_7bc814c4(cpu);
    u32 sub=mask&48u;
    if (sub!=0u) {
        u32 args[2];
        args[0]=cpu;
        args[1]=0u;
        if (sub==16u) args[1]=0u;
        else if (sub==32u) args[1]=1u;
        else if (sub==48u) args[1]=2u;
        gm5_native_7bc814d1(args);
    }
}

/* 7bd4e0fa..7bd4e15e. Allocates 28+reply_bytes from context->allocator16,
 * marks state=1, copies completion_argument/completion_callback from request.
 */
volatile struct rpc_message *gm5_rpc_srv_allocate_reply(
    const volatile struct rpc_message *request,u32 reply_bytes,const void *payload)
{
    if (request==NULL) return NULL;
    const volatile struct rpc_context *context=PTR32(request->context);
    u32 allocator=context->allocator16;
    u32 allocated;
    if (gm5_native_7bd4e9e7(28u+reply_bytes,PTR32(allocator),&allocated)!=0)
        return NULL;
    volatile struct rpc_message *reply=PTR32(allocated);
    reply->state=1u;
    reply->allocator=allocator;
    reply->context=request->context;
    reply->completion_argument=request->completion_argument;
    reply->completion_callback=request->completion_callback;
    reply->request_bytes=reply_bytes;
    if (payload!=NULL)
        gm5_native_7bd4e3df(reply_bytes,PTR32(allocated+28u),payload);
    return reply;
}

/* 7bd4e15e..7bd4e180. Null returns 80000002; release failure maps to 80000001. */
s32 gm5_rpc_srv_free_checked(volatile struct rpc_message *message)
{
    if (message==NULL) return (s32)0x80000002u;
    return gm5_native_7bd4ea56(PTR32(message->allocator),message)==0
        ?0:(s32)0x80000001u;
}

/* 7bd4e1ab..7bd4e226. Posts state-1 reply to ctrl0[3] (0x9006 GM5/GM1S, 0x9008 GM1)
 * or sets relay bit 16 and forwards via ctrl1[3] when flags&1 is clear and not core-1 task.
 */
s32 gm5_rpc_srv_post_reply(volatile struct rpc_message *message)
{
    if (message->state!=1u) return (s32)0x80000001u;
    gm5_rpc_srv_cache_sync();
    const volatile struct rpc_context *context=PTR32(message->context);
    s32 status;
    if (context->flags&1u) {
        const volatile u16 *control=PTR32(context->control4);
        status=gm5_native_7be046bb((s16)control[3],message);
    } else {
        u16 task_id;
        s32 task_status=gm5_native_7be02067(&task_id);
        if (task_status==0 && (task_id&0x8000u)!=0u) {
            const volatile u16 *control=PTR32(context->control4);
            status=gm5_native_7be063ce((s16)control[3],message);
        } else {
            message->state|=16u;
            const volatile u16 *control=PTR32(context->control8);
            status=gm5_native_7be046bb((s16)control[3],message);
        }
    }
    return status==0?0:(s32)0x800000c9u;
}

/* 7bd4e196..7bd4e1ab. Dispatches state-0 to rpc_post, other states to post_reply. */
s32 gm5_rpc_srv_dispatch_post(volatile struct rpc_message *message)
{
    if (message->state==0u) return gm5_native_7bd4e226(message);
    return gm5_rpc_srv_post_reply(message);
}

/* 7be00ec9..7be00f29. Direct storage-driver block read wrapper (selector==3, kind==1). */
u32 gm5_rpc_srv_read_drv1(void *handle,const struct storage_arg5 *arg,
    u32 count,u32 lba,u32 *raw_status)
{
    if (handle==NULL) return 257u;
    if (arg==NULL || arg->buffer==0u || raw_status==NULL) return 4u;
    if (gm5_native_7bd4e091()!=2u) WORD(0x98e3f2f4u)+=1u;
    s32 rc=gm5_native_7bdc3503(handle,arg,count,lba);
    *raw_status=(u32)rc;
    if (rc==0) return 0u;
    if (rc==13 || rc==12) return 260u;
    return 258u;
}

/* 7be00f2e..7be00f8e. Direct storage-driver block write wrapper (selector==3, kind==1). */
u32 gm5_rpc_srv_write_drv1(void *handle,const struct storage_arg5 *arg,
    u32 count,u32 lba,u32 *raw_status)
{
    if (handle==NULL) return 257u;
    if (arg==NULL || arg->buffer==0u || raw_status==NULL) return 4u;
    if (gm5_native_7bd4e091()!=2u) WORD(0x98e3f2f4u)+=1u;
    s32 rc=gm5_native_7bdc3803(handle,arg,count,lba);
    *raw_status=(u32)rc;
    if (rc==0) return 0u;
    if (rc==13 || rc==12) return 260u;
    return 258u;
}

/* 7be00d49..7be00d4e. Stub read driver for selector 0/1 with kind==1; returns 5. */
u32 gm5_rpc_srv_read_drv2(void *handle,void *buf,u32 count,u32 lba,u32 *raw_status)
{
    (void)handle;(void)buf;(void)count;(void)lba;(void)raw_status;
    return 5u;
}

/* 7be00d4e..7be00d53. Stub write driver for selector 0/1 with kind==1; returns 5. */
u32 gm5_rpc_srv_write_drv2(void *handle,void *buf,u32 count,u32 lba,u32 *raw_status)
{
    (void)handle;(void)buf;(void)count;(void)lba;(void)raw_status;
    return 5u;
}

/* 7be72159..7be72202. Server READ handler (req ID 46 GM5, 45 GM1, 41 GM1S).
 * Runs cache_op(48) AFTER a zero device return; stores 0 (ok) or 1 (fail) in *out_status.
 */
s32 gm5_rpc_srv_read_handler(const struct rpc_transfer_request *req,u32 *out_status)
{
    u32 raw_status=0u;
    u32 ret=255u;
    u16 selector=req->selector30;
    if (selector==3u) {
        struct storage_arg5 arg={req->buffer12,0u};
        if (req->kind28==1u) {
            ret=gm5_rpc_srv_read_drv1(PTR32(0x98e5b014u),&arg,req->count16,req->lba20,&raw_status);
        } else {
            const volatile struct storage_vtable *vt=PTR32(WORD(0x70d0880cu));
            storage_vtable_fn fn=(storage_vtable_fn)(uintptr_t)vt->read_fn;
            ret=fn(PTR32(WORD(0x70d08810u)),&arg,req->count16,req->lba20,&raw_status);
        }
    } else if (selector==1u || selector==0u) {
        if (req->kind28==1u) {
            ret=gm5_rpc_srv_read_drv2(PTR32(0x7be3e2b0u),PTR32(req->buffer12),
                req->count16,req->lba20,&raw_status);
        } else {
            const volatile struct storage_vtable *vt=PTR32(WORD(0x70d0880cu));
            storage_vtable_fn fn=(storage_vtable_fn)(uintptr_t)vt->read_fn;
            ret=fn(PTR32(WORD(0x70d08810u)),PTR32(req->buffer12),req->count16,req->lba20,&raw_status);
        }
    }
    u32 status=1u;
    if ((u16)ret==0u) {
        gm5_rpc_srv_cache_op(48u);
        status=0u;
    }
    *out_status=status;
    return 0;
}

/* 7be72202..7be722af. Server WRITE handler (req ID 47 GM5, 46 GM1, 42 GM1S).
 * Runs cache_op(48) BEFORE device write; stores 0 (ok) or 1 (fail) in *out_status.
 */
s32 gm5_rpc_srv_write_handler(const struct rpc_transfer_request *req,u32 *out_status)
{
    u32 raw_status=0u;
    gm5_rpc_srv_cache_op(48u);
    u32 ret=255u;
    u16 selector=req->selector30;
    if (selector==3u) {
        struct storage_arg5 arg={req->buffer12,0u};
        if (req->kind28==1u) {
            ret=gm5_rpc_srv_write_drv1(PTR32(0x98e5b014u),&arg,req->count16,req->lba20,&raw_status);
        } else {
            const volatile struct storage_vtable *vt=PTR32(WORD(0x70d0880cu));
            storage_vtable_fn fn=(storage_vtable_fn)(uintptr_t)vt->write_fn;
            ret=fn(PTR32(WORD(0x70d08810u)),&arg,req->count16,req->lba20,&raw_status);
        }
    } else if (selector==1u || selector==0u) {
        if (req->kind28==1u) {
            ret=gm5_rpc_srv_write_drv2(PTR32(0x7be3e2b0u),PTR32(req->buffer12),
                req->count16,req->lba20,&raw_status);
        } else {
            const volatile struct storage_vtable *vt=PTR32(WORD(0x70d0880cu));
            storage_vtable_fn fn=(storage_vtable_fn)(uintptr_t)vt->write_fn;
            ret=fn(PTR32(WORD(0x70d08810u)),PTR32(req->buffer12),req->count16,req->lba20,&raw_status);
        }
    }
    *out_status=((u16)ret==0u)?0u:1u;
    return 0;
}

/* 401dc858..401dc8fd. Core 0 task 0x8051 (GM5/GM1S) / 0x805e (GM1).
 * Receives replies on ctrl0[3] (0x9006 / 0x9008), invokes completion_callback
 * (gm5_rpc_signal) and releases reply via free_checked.
 */
void gm5_rpc_srv_reply_receiver(void)
{
    s16 endpoint=(s16)HALF(0x7be27eaeu);
    gm5_native_401dc855();
    for (;;) {
        volatile struct rpc_message *message=NULL;
        if (gm5_native_7be05113(endpoint,&message)!=0) continue;
        gm5_rpc_srv_cache_sync();
        s16 state=(s16)message->state;
        if (state==2) {
            (void)gm5_native_7bd4e180(message);
        } else if ((state&16)!=0) {
            message->state=(u16)(state&~16);
            (void)gm5_rpc_srv_dispatch_post(message);
        } else if (state==1) {
            if (message->completion_callback!=0u) {
                rpc_completion_fn cb=(rpc_completion_fn)(uintptr_t)message->completion_callback;
                cb(message->result_or_id,PTR32(message->completion_argument),
                    (const void *)message->payload);
            }
            (void)gm5_rpc_srv_free_checked(message);
        } else if (message->completion_callback==0u) {
            (void)gm5_native_7bd4e180(message);
        } else {
            message->state=1u;
            message->result_or_id=0x800000c8u;
            message->request_bytes=0u;
            (void)gm5_rpc_srv_post_reply(message);
        }
    }
}

/* 7be722af..7be7261e. Core 1 task 0x9011 (GM5/GM1S) / 0x9013 (GM1).
 * Receives requests on ctrl1[3] (0x8064 / 0x806a), dispatches 8 consecutive
 * internal request IDs (40..47 GM5, 39..46 GM1, 35..42 GM1S), posts replies
 * back to ctrl0[3] and always frees the incoming request message.
 */
void gm5_rpc_srv_server_loop(void)
{
    s16 endpoint=(s16)HALF(0x7be27eb6u);
    gm5_native_7be71fa3();
    for (;;) {
        volatile struct rpc_message *message=NULL;
        if (gm5_native_7be05113(endpoint,&message)!=0) continue;
        gm5_rpc_srv_cache_sync();
        s16 state=(s16)message->state;
        if (state==2) {
            (void)gm5_native_7bd4e180(message);
            continue;
        }
        if ((state&16)!=0) {
            message->state=(u16)(state&~16);
            (void)gm5_rpc_srv_dispatch_post(message);
            continue;
        }
        if (state==1) {
            if (message->completion_callback!=0u) {
                rpc_completion_fn cb=(rpc_completion_fn)(uintptr_t)message->completion_callback;
                cb(message->result_or_id,PTR32(message->completion_argument),
                    (const void *)message->payload);
            }
            (void)gm5_rpc_srv_free_checked(message);
            continue;
        }
        u32 req_id=message->result_or_id;
        if (req_id<RPC_REQ_BASE || req_id>RPC_REQ_BASE+7u) {
            if (message->completion_callback==0u) {
                (void)gm5_native_7bd4e180(message);
            } else {
                message->state=1u;
                message->result_or_id=0x800000c8u;
                message->request_bytes=0u;
                (void)gm5_rpc_srv_post_reply(message);
            }
            continue;
        }
        u32 slot=req_id-RPC_REQ_BASE;
        u32 reply_bytes=(slot==3u)?36u:4u;
        volatile struct rpc_message *reply=gm5_rpc_srv_allocate_reply(message,reply_bytes,NULL);
        if (reply==NULL) {
            if (message->completion_callback==0u) {
                (void)gm5_native_7bd4e180(message);
            } else {
                message->state=1u;
                message->result_or_id=0x80000004u;
                message->request_bytes=0u;
                (void)gm5_rpc_srv_post_reply(message);
            }
            continue;
        }
        s32 rc=0;
        const void *in_payload=(const void *)message->payload;
        void *out_payload=(void *)reply->payload;
        switch (slot) {
        case 0u: rc=gm5_native_7be71fa6(in_payload,out_payload); break;
        case 1u: rc=gm5_native_7be7203b(in_payload,out_payload); break;
        case 2u: rc=gm5_native_7be7206e(in_payload,out_payload); break;
        case 3u: rc=gm5_native_7be7209b(in_payload,out_payload); break;
        case 4u: rc=gm5_native_7be72123(in_payload,out_payload); break;
        case 5u: rc=gm5_native_7be72150(in_payload,out_payload); break;
        case 6u: rc=gm5_rpc_srv_read_handler((const struct rpc_transfer_request *)in_payload,
                     (u32 *)out_payload); break;
        case 7u: rc=gm5_rpc_srv_write_handler((const struct rpc_transfer_request *)in_payload,
                     (u32 *)out_payload); break;
        default: break;
        }
        reply->result_or_id=(u32)rc;
        if (message->completion_callback!=0u)
            (void)gm5_rpc_srv_post_reply(reply);
        else
            (void)gm5_native_7bd4e180(reply);
        (void)gm5_native_7bd4e180(message);
    }
}

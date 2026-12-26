/* Complete original GM addressing-mode-1 remote-memory IPC bodies on GM5.
 * Resolves opcode 06 mode 1 (used by 48/4a/75/9b/9c) end-to-end across the
 * dual-core MN103 boundary: Core 0 semaphore-guarded 64 KiB shared-DRAM bounce
 * buffer -> RPC wrappers (req IDs 2/3) -> Core 1 server task (0x900f/0x9010)
 * executing memcpy in Core 1 address space -> Core 0 reply task (0x804f/0x805b).
 * Also completes the final gap in the shared RPC library (reply_inline 7bd4e2dd).
 * Syntax compilation only; no execution or hardware parity claim.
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

struct rpc_message {
    u16 state,unspecified2;
    u32 allocator,context,completion_argument,completion_callback;
    u32 result_or_id,request_bytes;
    u8 payload[];
};
struct mode1_mem_req {
    u32 shared_buffer;
    u32 capacity;
    u32 target_address;
    u32 byte_count;
};
typedef void (*rpc_completion_fn)(u32 result,void *argument,const void *payload);

_Static_assert(sizeof(struct mode1_mem_req)==16u,"mode1 IPC request size");
_Static_assert(offsetof(struct rpc_message,payload)==28u,"rpc header size");

extern void gm5_native_7bc78fe0(void *dst,const void *src,u32 bytes); /* memcpy */
extern s32 gm5_native_7be0826e(s16 sem_id); /* wai_sem */
extern s32 gm5_native_7be0629d(s16 sem_id); /* sig_sem */
extern s32 gm5_native_7be05113(s16 endpoint,volatile struct rpc_message **msg_out); /* rcv_mbx */
extern s32 gm5_native_7bd4e343(u32 req_id,u32 req_bytes,const void *ctx,const void *req,
    void *out,u32 out_bytes,s16 flg_id,u32 mask); /* rpc_submit */
extern volatile struct rpc_message *gm5_native_7bd4e0fa(
    const volatile struct rpc_message *req,u32 reply_bytes,const void *payload);
extern s32 gm5_native_7bd4e15e(volatile struct rpc_message *msg); /* rpc_free_checked */
extern s32 gm5_native_7bd4e180(volatile struct rpc_message *msg); /* rpc_free */
extern s32 gm5_native_7bd4e196(volatile struct rpc_message *msg); /* rpc_dispatch_post */
extern s32 gm5_native_7bd4e1ab(volatile struct rpc_message *msg); /* rpc_post_reply */
extern void gm5_native_7bd4e3ca(void); /* rpc_cache_sync */
extern void gm5_native_7bd4e4ea(u32 mask); /* rpc_cache_op */
extern void gm5_native_7bd1bb5b(void); /* Core 0 task init hook */
extern void gm5_native_7be71cef(void); /* Core 1 task init hook */
extern s32 gm5_native_7be7273d(void); /* Core 1 IRQ/task resume */
extern s32 gm5_native_7be727d1(void); /* Core 1 IRQ/task suspend + cache_op(57) */

/* 7bd4e2dd..7bd4e31f. Allocates reply with payload, frees request, posts reply;
 * if completion_callback==0 simply frees request; on reply alloc failure reuses
 * request with result=0x80000004 and len=0.
 */
s32 gm5_mode1_reply_inline(volatile struct rpc_message *request,s32 result,
    u32 reply_bytes,const void *payload)
{
    if (request->completion_callback==0u) {
        (void)gm5_native_7bd4e15e(request);
        return 0;
    }
    volatile struct rpc_message *reply=gm5_native_7bd4e0fa(request,reply_bytes,payload);
    if (reply==NULL) {
        request->result_or_id=0x80000004u;
        request->request_bytes=0u;
        return gm5_native_7bd4e1ab(request);
    }
    reply->result_or_id=(u32)result;
    (void)gm5_native_7bd4e15e(request);
    return gm5_native_7bd4e1ab(reply);
}

/* 7bd1bb5e..7bd1bb6f. Core 0 incoming req ID 1 handler: sends 4-byte zero reply. */
s32 gm5_mode1_core0_req1(volatile struct rpc_message *request)
{
    u32 zero=0u;
    return gm5_mode1_reply_inline(request,0,4u,&zero);
}

/* 7bd1c03f..7bd1c05e. Submits 16-byte mode-1 WRITE request (ID 2) to ctx 0x7be27ee0. */
s32 gm5_mode1_wrap_write(s16 flg_id,u32 mask,const struct mode1_mem_req *req,void *out)
{
    return gm5_native_7bd4e343(2u,16u,PTR32(0x7be27ee0u),req,out,16u,flg_id,mask);
}

/* 7bd1c05e..7bd1c07d. Submits 16-byte mode-1 READ request (ID 3) to ctx 0x7be27ee0. */
s32 gm5_mode1_wrap_read(s16 flg_id,u32 mask,const struct mode1_mem_req *req,void *out)
{
    return gm5_native_7bd4e343(3u,16u,PTR32(0x7be27ee0u),req,out,16u,flg_id,mask);
}

/* 7bd4e6a7..7bd4e727. Semaphore-guarded mode-1 remote write (<=64 KiB via shared DRAM). */
s32 gm5_mode1_alt_write(u32 target_addr,u32 count,const void *src,u32 mode)
{
    if (count>65536u) return (s32)0x80000001u;
    if (gm5_native_7be0826e((s16)HALF(0x7be3e526u))!=0) return (s32)0x8000000au;
    s32 rc=(s32)0x80000001u;
    if (mode==1u) {
        void *shared=PTR32(0x98e485acu);
        gm5_native_7bc78fe0(shared,src,count);
        struct mode1_mem_req req={0x98e485acu,65536u,target_addr,count};
        u32 reply_buf[4];
        rc=gm5_mode1_wrap_write((s16)HALF(0x7be3e5e6u),1u,&req,reply_buf);
    }
    (void)gm5_native_7be0629d((s16)HALF(0x7be3e526u));
    return rc;
}

/* 7bd4e727..7bd4e7ac. Semaphore-guarded mode-1 remote read + copyback from shared DRAM. */
s32 gm5_mode1_alt_read(u32 target_addr,u32 count,void *dst,u32 mode)
{
    if (count>65536u) return (s32)0x80000001u;
    if (gm5_native_7be0826e((s16)HALF(0x7be3e526u))!=0) return (s32)0x8000000au;
    s32 rc=(s32)0x80000001u;
    if (mode==1u) {
        void *shared=PTR32(0x98e485acu);
        struct mode1_mem_req req={0x98e485acu,65536u,target_addr,count};
        u32 reply_buf[4];
        rc=gm5_mode1_wrap_read((s16)HALF(0x7be3e5e6u),1u,&req,reply_buf);
        if (rc==0) gm5_native_7bc78fe0(dst,shared,count);
    }
    (void)gm5_native_7be0629d((s16)HALF(0x7be3e526u));
    return rc;
}

/* 7be71cf2..7be71d06. Core 1 req ID 2: writes shared DRAM bounce buffer to Core 1 memory. */
s32 gm5_mode1_srv_write(const struct mode1_mem_req *req,void *rep)
{
    (void)rep;
    gm5_native_7bc78fe0(PTR32(req->target_address),PTR32(req->shared_buffer),req->byte_count);
    return 0;
}

/* 7be71d06..7be71d1a. Core 1 req ID 3: reads Core 1 memory into shared DRAM bounce buffer. */
s32 gm5_mode1_srv_read(const struct mode1_mem_req *req,void *rep)
{
    (void)rep;
    gm5_native_7bc78fe0(PTR32(req->shared_buffer),PTR32(req->target_address),req->byte_count);
    return 0;
}

/* 7be71d1a..7be71d26. Core 1 req ID 4: runs cache_op(mask) on Core 1. */
s32 gm5_mode1_srv_cache(const u32 *mask_req,void *rep)
{
    (void)rep;
    gm5_native_7bd4e4ea(*mask_req);
    return 0;
}

/* 7be71d26..7be71d31. Core 1 req ID 5: enables Core 1 IRQs and resumes tasks. */
s32 gm5_mode1_srv_h4(const void *req,u32 *out_status)
{
    (void)req;
    *out_status=(u32)gm5_native_7be7273d();
    return 0;
}

/* 7be71d31..7be71d3c. Core 1 req ID 6: disables Core 1 IRQs, suspends tasks, cache_op(57). */
s32 gm5_mode1_srv_h5(const void *req,u32 *out_status)
{
    (void)req;
    *out_status=(u32)gm5_native_7be727d1();
    return 0;
}

/* 7bd1bb6f..7bd1bc3b. Core 0 task 0x804f (GM5/GM1S) / 0x805b (GM1), mailbox 0x8062/0x8067. */
void gm5_mode1_reply_rx(void)
{
    s16 endpoint=(s16)HALF(0x7be27e8eu);
    gm5_native_7bd1bb5b();
    for (;;) {
        volatile struct rpc_message *message=NULL;
        if (gm5_native_7be05113(endpoint,&message)!=0) continue;
        gm5_native_7bd4e3ca();
        s16 state=(s16)message->state;
        if (state==2) {
            (void)gm5_native_7bd4e180(message);
        } else if ((state&16)!=0) {
            message->state=(u16)(state&~16);
            (void)gm5_native_7bd4e196(message);
        } else if (state==1) {
            if (message->completion_callback!=0u) {
                rpc_completion_fn cb=(rpc_completion_fn)(uintptr_t)message->completion_callback;
                cb(message->result_or_id,PTR32(message->completion_argument),
                    (const void *)message->payload);
            }
            (void)gm5_native_7bd4e15e(message);
        } else if (message->result_or_id==1u) {
            s32 rc=gm5_mode1_core0_req1(message);
            if (rc!=0) {
                if (message->completion_callback==0u) {
                    (void)gm5_native_7bd4e180(message);
                } else {
                    message->state=1u;
                    message->result_or_id=(u32)rc;
                    message->request_bytes=0u;
                    (void)gm5_native_7bd4e1ab(message);
                }
            }
        } else if (message->completion_callback==0u) {
            (void)gm5_native_7bd4e180(message);
        } else {
            message->state=1u;
            message->result_or_id=0x800000c8u;
            message->request_bytes=0u;
            (void)gm5_native_7bd4e1ab(message);
        }
    }
}

/* 7be71d3c..7be71fa3. Core 1 task 0x900f (GM5/GM1S) / 0x9010 (GM1), mailbox 0x9004/0x9005. */
void gm5_mode1_server(void)
{
    s16 endpoint=(s16)HALF(0x7be27e96u);
    gm5_native_7be71cef();
    for (;;) {
        volatile struct rpc_message *message=NULL;
        if (gm5_native_7be05113(endpoint,&message)!=0) continue;
        gm5_native_7bd4e3ca();
        s16 state=(s16)message->state;
        if (state==2) {
            (void)gm5_native_7bd4e180(message);
            continue;
        }
        if ((state&16)!=0) {
            message->state=(u16)(state&~16);
            (void)gm5_native_7bd4e196(message);
            continue;
        }
        if (state==1) {
            if (message->completion_callback!=0u) {
                rpc_completion_fn cb=(rpc_completion_fn)(uintptr_t)message->completion_callback;
                cb(message->result_or_id,PTR32(message->completion_argument),
                    (const void *)message->payload);
            }
            (void)gm5_native_7bd4e15e(message);
            continue;
        }
        u32 req_id=message->result_or_id;
        if (req_id<2u || req_id>6u) {
            if (message->completion_callback==0u) {
                (void)gm5_native_7bd4e180(message);
            } else {
                message->state=1u;
                message->result_or_id=0x800000c8u;
                message->request_bytes=0u;
                (void)gm5_native_7bd4e1ab(message);
            }
            continue;
        }
        u32 reply_bytes=(req_id==2u || req_id==3u)?16u:4u;
        volatile struct rpc_message *reply=gm5_native_7bd4e0fa(message,reply_bytes,NULL);
        if (reply==NULL) {
            if (message->completion_callback==0u) {
                (void)gm5_native_7bd4e180(message);
            } else {
                message->state=1u;
                message->result_or_id=0x80000004u;
                message->request_bytes=0u;
                (void)gm5_native_7bd4e1ab(message);
            }
            continue;
        }
        s32 rc=0;
        const void *in_p=(const void *)message->payload;
        void *out_p=(void *)reply->payload;
        switch (req_id) {
        case 2u: rc=gm5_mode1_srv_write((const struct mode1_mem_req *)in_p,out_p); break;
        case 3u: rc=gm5_mode1_srv_read((const struct mode1_mem_req *)in_p,out_p); break;
        case 4u: rc=gm5_mode1_srv_cache((const u32 *)in_p,out_p); break;
        case 5u: rc=gm5_mode1_srv_h4(in_p,(u32 *)out_p); break;
        case 6u: rc=gm5_mode1_srv_h5(in_p,(u32 *)out_p); break;
        default: break;
        }
        reply->result_or_id=(u32)rc;
        if (message->completion_callback!=0u)
            (void)gm5_native_7bd4e1ab(reply);
        else
            (void)gm5_native_7bd4e180(reply);
        (void)gm5_native_7bd4e180(message);
    }
}

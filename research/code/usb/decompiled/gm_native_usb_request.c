/* Original GM5 USB request callback/registry and pool3 event-post API.
 * The source mapper binds six complete bodies to GM1 and GM1S as well.
 * Research C only: no firmware replacement or execution parity claim.
 */
#include <stdint.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef int32_t s32;
#define BYTE(a) (*(volatile u8 *)(uintptr_t)(a))
#define WORD(a) (*(volatile u32 *)(uintptr_t)(a))
#define REQUEST_TASK 8u
#define REQUEST_SENDER 18u
#define REQUEST_MODULE 20u
#define REQUEST_EVENT 0x8202u
#define REQUEST_COPY_EVENT 0x8203u
#define REQUEST_FAMILY 0x14000u
#define CALLBACK_TABLE 0x702fdb04u
#define CALLBACK_INSTALLED 0x70a6827cu
#define MAIN_CALLBACK 0x4022ba09u
struct usb_request_event {u16 sender,module;u32 event,payload,flags;};
_Static_assert(sizeof(struct usb_request_event)==16,"native event");
extern s32 gm5_native_7be0780d(u32 pool,s32 ticks,struct usb_request_event **out);
extern s32 gm5_native_7be07bf4(s32 task,struct usb_request_event *event,s32 ticks);
extern s32 gm5_native_7be05b12(u32 pool,void *object);
extern void gm5_native_4022bb9c(u32 task,u16 sender,u32 pointer,u16 module,
                               u32 flags,u32 event,u32 count);

/* 40362ea3..40362ec8, A0=callback, []/0. Return is one-based slot or zero.
 * Available=1, occupied=0. Registration does not copy or own any payload. */
u32 gm5_usb_register_callback(u32 callback) {
    if (callback) {
        for (u16 i=0;i<2;i++) {
            u32 slot=CALLBACK_TABLE+8u*i;
            if (BYTE(slot)==1) {
                WORD(slot+4)=callback;BYTE(slot)=0;return (u32)i+1u;
            }
        }
    }
    return 0;
}

/* 40362ec8..40362ee2, [d2]/4. Pointers remain, flags mark both slots free. */
void gm5_usb_reset_callbacks(void) {
    for (u16 i=0;i<2;i++) BYTE(CALLBACK_TABLE+8u*i)=1;
}

/* 40362ee2..40362f0d, D0=reason,D1=payload, [d2,d3]/20. The slots are read
 * during iteration, not snapshotted before callbacks. No payload copy, pool
 * allocation/free or reference increment occurs in this broadcaster. */
void gm5_usb_broadcast_callbacks(u32 reason,u32 payload) {
    for (u16 i=0;i<2;i++) {
        u32 slot=CALLBACK_TABLE+8u*i;
        if (BYTE(slot)==0)
            ((void (*)(u32,u32))(uintptr_t)WORD(slot+4))(reason,payload);
    }
}

/* 4022b51f..4022b541, []/4. The original sets the installed byte even if
 * registry insertion returns zero; do not invent a successful registration. */
void gm5_usb_register_main_callback(void) {
    if (!BYTE(CALLBACK_INSTALLED)) {
        (void)gm5_usb_register_callback(MAIN_CALLBACK);
        BYTE(CALLBACK_INSTALLED)=1;
    }
}

/* 7bc8866b..7bc88700, [d2,d3,a2,a3]/32.
 * D0=destination task, D1=sender, A0=module, A1 lowbyte=flags.
 * Entry SP+36=event,+40=payload,+44=unused,+48=timeout milliseconds.
 * Pool3 owns ONLY the16-byte envelope. The payload word is copied unchanged;
 * this routine never allocates, copies, retains or frees its pointed object.
 */
s32 gm5_usb_pool3_post_event(u16 task,u16 sender,u16 module,u8 flags,
                           u32 event,u32 payload,u32 unused,s32 timeout_ms) {
    (void)unused;
    s32 ticks=timeout_ms==0?0:timeout_ms==-1?-1:timeout_ms/10+1;
    struct usb_request_event *envelope;
    s32 status=gm5_native_7be0780d(3,ticks,&envelope);
    if (status==-50) return -2;
    if (status!=0) return -1;
    envelope->sender=sender;envelope->module=module;
    envelope->event=event;envelope->payload=payload;envelope->flags=flags;
    status=gm5_native_7be07bf4((int16_t)task,envelope,ticks);
    if (status==-50) {
        (void)gm5_native_7be05b12(3,envelope);return -2;
    }
    if (status!=0) {
        (void)gm5_native_7be05b12(3,envelope);return -1;
    }
    return 0;
}

static u32 le32(u32 pointer) {
    const u8 *p=(const u8 *)(uintptr_t)pointer;
    return p[0]|((u32)p[1]<<8)|((u32)p[2]<<16)|((u32)p[3]<<24);
}

/* 4022ba09..4022bb37, registered CALLS ABI. Explicit MOVM/ADD creates its
 * 28-byte frame. Reason18 submits REQUEST_EVENT to REQUEST_TASK. The later
 * ACK return uses a different USB-task event and a different posting API.
 * Four reasons copy/dereference one pointed word, others pass the pointer.
 * Case12 remains an explicit imported helper, not claimed to be a raw post.
 */
void gm5_usb_request_callback(u32 reason,u32 payload) {
    u32 event;u8 flags=0;
    switch (reason) {
    case 1:event=REQUEST_FAMILY+3;flags=1;break;
    case 2:case 4:event=REQUEST_FAMILY;flags=1;break;
    case 5:event=REQUEST_COPY_EVENT;payload=le32(payload);break;
    case 6:event=REQUEST_FAMILY+0x1f;break;
    case 7:event=REQUEST_FAMILY+0x33;payload=le32(payload);break;
    case 8:event=REQUEST_FAMILY+0x2f;payload=le32(payload);break;
    case 9:event=REQUEST_FAMILY+0x2d;break;
    case 10:event=REQUEST_FAMILY+0x2b;break;
    case 11:event=REQUEST_FAMILY+0x35;break;
    case 12:
        gm5_native_4022bb9c(REQUEST_TASK,REQUEST_SENDER,payload,REQUEST_MODULE,
                           0,REQUEST_FAMILY+0x30,12);return;
    case 13:event=REQUEST_FAMILY+0x34;break;
    case 14:event=REQUEST_FAMILY+0x31;payload=le32(payload);break;
    case 17:event=REQUEST_FAMILY+0x2c;break;
    case 18:event=REQUEST_EVENT;break;
    default:return;
    }
    (void)gm5_usb_pool3_post_event(REQUEST_TASK,REQUEST_SENDER,REQUEST_MODULE,
                                 flags,event,payload,0,-1);
}

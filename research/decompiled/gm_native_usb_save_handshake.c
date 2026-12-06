/* Original GM5 save preparation/finish handshake, with separately bound
 * GM1/GM1S views. Research C only. Native controller predicates, timer helpers
 * and queue APIs remain opaque; no successful delivery is supplied here. */
#include <stdint.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
#define BYTE(a) (*(volatile u8 *)(uintptr_t)(a))
#define HALF(a) (*(volatile u16 *)(uintptr_t)(a))
#define WORD(a) (*(volatile u32 *)(uintptr_t)(a))
#define PREPARE_EVENT 0x1a303u
#define FINISH_EVENT 0x1a304u
#define MAIN_TASK 8u
#define CAMERA_TASK 26u
#define CAMERA_QUEUE 38u

struct save_event {u16 source,module;u32 event,payload,flags;};
extern u32 gm5_native_40221e37(struct save_event *);
extern u32 gm5_native_40222472(struct save_event *);
extern void gm5_native_40222885(void);

/* 40221e1b..40221e37. Flags0 and1 use different original dispatchers;
 * other flags return the original default0. */
u32 gm5_usb_save_return_bridge(struct save_event *event) {
    if (event->flags==0) return gm5_native_40221e37(event);
    if (event->flags==1) return gm5_native_40222472(event);
    return 0;
}

/* 40222966..40222991. The finish response clears bit1. A pending retry
 * re-enters preparation, with the retry byte cleared BEFORE the call. */
void gm5_usb_save_finish_retry(void) {
    WORD(0x701b708cu)=WORD(0x701b708cu)&~2u;
    if (BYTE(0x70a6824du)) {
        BYTE(0x70a6824du)=0;gm5_native_40222885();
    }
}

extern u32 gm5_native_7bd4ea9e(void);
extern void gm5_native_7bd4eaaa(u32);
extern u8 gm5_native_7be06602(void);
extern u32 gm5_native_7be02390(u32,volatile struct save_event *);
extern u32 gm5_native_7be046bb(u32,volatile struct save_event *);
extern void gm5_native_7bd6cd16(u32);

/* 7bd6cf5a..7bd6cfd4. A native128-slot event ring is selected under the
 * original enter/leave pair. The first helper's low16-bit D0 result survives
 * until the second helper's D0 input. Record writes follow that pair.
 * No additional allocator, refcount or copy is invented for either queue API. */
u32 gm5_usb_save_post_main(u32 event,u32 flags,u32 payload) {
    u16 prior=(u16)gm5_native_7bd4ea9e();
    u32 offset=WORD(0x70a9379cu)<<4;
    volatile struct save_event *record=(void *)(uintptr_t)(0x7038d7e4u+offset);
    WORD(0x70a9379cu)=(WORD(0x70a9379cu)+1u)&127u;
    gm5_native_7bd4eaaa(prior);
    record->source=CAMERA_QUEUE;record->module=CAMERA_TASK;
    record->event=event;record->flags=flags;record->payload=payload;
    u32 result=gm5_native_7be06602()
        ?gm5_native_7be02390(MAIN_TASK,record)
        :gm5_native_7be046bb(MAIN_TASK,record);
    if (result) gm5_native_7bd6cd16(0x100f);
    return result;
}

extern u8 gm5_native_7bd16f66(void);
extern void gm5_native_7bd9fcdd(u32);
extern void gm5_native_7bda7953(u32,u32);
extern void gm5_native_7bd16f91(void);
/* BEGIN GM5_PREPARE_CALLBACK */
extern void gm5_native_7bd17076(void);
/* END GM5_PREPARE_CALLBACK */
extern void gm5_native_7bd1705d(void);

/* 7bd52dde..7bd52f22. D0 is the local transition event0/1/2/3, not a
 * USB opcode. GM1 has no extra callback in the phase1/post-success branch.
 * Early phase0 posts do not check submission success. Phases1/3 advance only
 * when the post API returns0. Native predicates/hardware effects stay opaque. */
u8 gm5_usb_save_controller(u32 event) {
    u8 handled=0;
    switch (WORD(0x70382468u)) {
    case 0:
        if (event==0) {
            if (!gm5_native_7bd16f66()) {
                (void)gm5_usb_save_post_main(PREPARE_EVENT,1,0);
            } else {
                gm5_native_7bd9fcdd(1);HALF(0x7038246cu)=0;
                gm5_native_7bda7953(26,1);WORD(0x70382468u)=1;
            }
            handled=1;
        } else if (event==2) {
            (void)gm5_usb_save_post_main(FINISH_EVENT,1,0);
            gm5_native_7bd16f91();handled=1;
        }
        break;
    case 1:
        if (event==1) {
            u32 result=gm5_usb_save_post_main(PREPARE_EVENT,1,0);handled=1;
            if (!result) {
                HALF(0x7038246cu)=0;
                /* BEGIN GM5_PREPARE_CALLBACK_CALL */
                gm5_native_7bd17076();
                /* END GM5_PREPARE_CALLBACK_CALL */
                WORD(0x70382468u)=2;
            }
        }
        break;
    case 2:
        if (event==2) {
            gm5_native_7bd9fcdd(0);gm5_native_7bd1705d();
            HALF(0x7038246cu)=0;WORD(0x70382468u)=3;handled=1;
        }
        break;
    case 3:
        if (event==3) {
            u32 result=gm5_usb_save_post_main(FINISH_EVENT,1,0);handled=1;
            if (!result) {
                HALF(0x7038246cu)=0;gm5_native_7bda7953(26,0);
                WORD(0x70382468u)=0;
            }
        }
        break;
    default:break;
    }
    if (!handled) {
        gm5_native_7bd6cd16(0x1121);
        gm5_native_7bd6cd16((WORD(0x70382468u)&255u)|0x1f00u);
        gm5_native_7bd6cd16((event&255u)|0x1f00u);
    }
    return handled;
}

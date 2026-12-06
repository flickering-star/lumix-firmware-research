/* Reviewed original GM5 deferred-save path, with separately checked GM1/GM1S
 * bindings. Research C, not replacement firmware or a native-ABI implementation.
 * Opaque functions retain their original addresses. Processor/callee effects,
 * concurrent scheduling and hardware persistence are not supplied by this C.
 */
#include <stdint.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
#define BYTE(a) (*(volatile u8 *)(uintptr_t)(a))
#define HALF(a) (*(volatile u16 *)(uintptr_t)(a))
#define WORD(a) (*(volatile u32 *)(uintptr_t)(a))
#define SAVE_SENDER 8u
#define SAVE_MODULE 8u
#define SAVE_QUEUE 38u
#define SAVE_START_EVENT 0x1a303u
#define SAVE_FINISH_EVENT 0x1a304u
#define SAVE_LOG_HEADER 0x26000000u

extern void gm5_native_401ea292(u32);
extern void gm5_native_40247a7d(u32,u32,u32,u32);
extern void gm5_native_7bc8866b(u32,u32,u32,u32,u32,u32,u32,u32);

void gm5_usb_save_prepare(void);
void gm5_usb_save_finish(void);
u32 gm5_usb_save_action_drain(void);
void gm5_usb_save_core(void);
u8 gm5_usb_save_validate(const volatile u16 *);
void gm5_usb_save_adjustments(void);
void gm5_usb_save_settings(void);

/* 40222885..402228f5. These are a flag gate and a camera-queue request,
 * not an immediate invocation of the flash writers. */
void gm5_usb_save_prepare(void) {
    u32 flags=WORD(0x701b708cu);
    if (flags&2u) {BYTE(0x70a6824du)=1;return;}
    if (flags&1u) return;
    gm5_native_401ea292(1);
    WORD(0x701b708cu)=WORD(0x701b708cu)|1u;
    gm5_native_40247a7d(SAVE_LOG_HEADER,SAVE_START_EVENT,0,WORD(0x702ffcecu));
    gm5_native_7bc8866b(SAVE_QUEUE,SAVE_SENDER,SAVE_MODULE,0,
                      SAVE_START_EVENT,0,0,0xffffffffu);
}

/* 40222919..40222966. No local check of queue submission's return. */
void gm5_usb_save_finish(void) {
    WORD(0x701b708cu)=WORD(0x701b708cu)|2u;
    gm5_native_40247a7d(SAVE_LOG_HEADER,SAVE_FINISH_EVENT,0,WORD(0x702ffcecu));
    gm5_native_7bc8866b(SAVE_QUEUE,SAVE_SENDER,SAVE_MODULE,0,
                      SAVE_FINISH_EVENT,0,0,0xffffffffu);
}

/* 402228f5..40222919. A separate continuation; its delivery is not assumed. */
void gm5_usb_save_run_pending(void) {
    WORD(0x701b708cu)=WORD(0x701b708cu)&~1u;
    (void)gm5_usb_save_action_drain();
    gm5_native_401ea292(0);
}

/* 401f533d..401f535b. One pending action slot, not a FIFO. A busy slot
 * rejects the new action without replacing it or returning a status. */
void gm5_usb_save_action_request(u32 action) {
    u32 prior=WORD(0x701a8dd4u);
    if (prior==action || prior!=0) return;
    gm5_usb_save_prepare();
    WORD(0x701a8dd4u)=action;
}

/* BEGIN GM5_SAVE_DELAYED_REPLY */
extern void gm5_native_40201047(u32,u32,u8 *);
void gm5_usb_save_reply(void);

/* 40200a9c..40200aae. The pointer store precedes the action-slot gate.
 * This function neither allocates/copies the message nor frees an older one. */
void gm5_usb_save_request(u8 *message) {
    WORD(0x701a8ec0u)=(u32)(uintptr_t)message;
    gm5_usb_save_action_request(7);
}

/* 40200aae..40200abf. The saved pointer is read without a null check;
 * marker1/status0 does not depend on either settings writer's result. */
void gm5_usb_save_reply(void) {
    gm5_native_40201047(1,0,(u8 *)(uintptr_t)WORD(0x701a8ec0u));
}
/* END GM5_SAVE_DELAYED_REPLY */

/* BEGIN GM5_SAVE_DRAIN */
extern void gm5_native_40127e69(u32,u32,u32);
extern void gm5_native_401e32e4(void);
extern void gm5_native_40220f7d(void);
/* 401f535b..401f53ca. The final ==3 check reads the live slot again.
 * The function returns its initial action, not a flash-operation status. */
u32 gm5_usb_save_action_drain(void) {
    u32 action=WORD(0x701a8dd4u);
    switch (action) {
    case 1:case 2:case 3:case 4:case 5:case 6:
        gm5_usb_save_core();break;
    case 7:
        gm5_usb_save_core();gm5_usb_save_reply();break;
    case 8:case 9:case 10:case 11:case 12:case 13:case 14:
        gm5_native_40127e69(0x0f050004u,action,0);break;
    case 15:gm5_native_401e32e4();break;
    default:break;
    }
    if (WORD(0x701a8dd4u)==3) gm5_native_40220f7d();
    gm5_usb_save_finish();
    WORD(0x701a8dd4u)=0;
    return action;
}
/* END GM5_SAVE_DRAIN */

/* 401f53ca..401f53db. No return value from either writer is inspected. */
void gm5_usb_save_core(void) {
    gm5_usb_save_adjustments();gm5_usb_save_settings();
}

/* 401e31b7..401e31e8. Twenty-one fixed halfword comparisons. The last
 * table index 0xfff is checked before it terminates the loop. This is not a
 * checksum over the shadow's remaining contents, or a firmware signature. */
u8 gm5_usb_save_validate(const volatile u16 *shadow) {
    const u16 *index=(const u16 *)(uintptr_t)0x40466ca8u;
    const u16 *expected=(const u16 *)(uintptr_t)0x40466cd2u;
    u16 i=0;
    for (;;) {
        if (shadow[index[i]]!=expected[i]) return 0;
        if (index[i]==0xfffu) return 1;
        i=(u16)(i+1u);
    }
}

/* BEGIN GM5_SAVE_WRITERS */
extern void gm5_native_7bd469fd(void);
extern u32 gm5_native_402763bc(u32,u32);
/* Native getter40282bb4 returns the source in A0; 40282bbc returns length
 * in D0. These declarations express their values, not their machine ABI. */
extern u32 gm5_native_40282bb4(void);
extern u32 gm5_native_40282bbc(void);
extern u32 gm5_native_7bd1b610(u32,u32,u32,u32);
extern void gm5_native_4027d4c5(u32,u32);

/* 401e31f6..401e3214. Bank2 is skipped if fixed marker validation fails. */
void gm5_usb_save_adjustments(void) {
    if (gm5_usb_save_validate((const volatile u16 *)(uintptr_t)0x7bfb0000u))
        (void)gm5_native_402763bc(2,1);
}

/* 401e3214..401e32e4. The second writer validates again, updates one
 * halfword if >=2, then performs both copies in their original order.
 * Bank/NOR returns do not gate later calls. The metadata helper receives
 * A0/A1 only; its D0/D1 scratch values are not claimed to be parameters. */
void gm5_usb_save_settings(void) {
    BYTE(0x70a67470u)=0;
    gm5_native_7bd469fd();
    if (!gm5_usb_save_validate((const volatile u16 *)(uintptr_t)0x7bfb0000u)) return;
    if (HALF(0x7bfb032eu)>=2) HALF(0x7bfb032eu)=HALF(0x701a7b76u);
    (void)gm5_native_402763bc(1,1);
    (void)gm5_native_402763bc(4,0);
    u32 source=gm5_native_40282bb4();
    u32 count=gm5_native_40282bbc();
    (void)gm5_native_7bd1b610(source,0x81fc4800u,count,440000);
    gm5_native_4027d4c5(0x41fc6800u,0x401e358fu);
    (void)gm5_native_402763bc(0,1);
    (void)gm5_native_402763bc(3,0);
    source=gm5_native_40282bb4();count=gm5_native_40282bbc();
    (void)gm5_native_7bd1b610(source,0x81fa4800u,count,440000);
    gm5_native_4027d4c5(0x41fa6800u,0x401e358fu);
}
/* END GM5_SAVE_WRITERS */

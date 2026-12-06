/* Complete original GM5 status-event body403776ba..4037797c. Research C only.
 * The mapper binds every original instruction, scalar and CALL mask/frame to
 * GM1 and GM1S. Ordinary C ABI is descriptive, not a native replacement.
 * Imported controller/queue calls remain opaque. No execution parity claim.
 */
#include <stdint.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef int16_t s16;
typedef int32_t s32;
#define BYTE(a) (*(volatile u8 *)(uintptr_t)(a))
#define HALF(a) (*(volatile u16 *)(uintptr_t)(a))
#define WORD(a) (*(volatile u32 *)(uintptr_t)(a))
#define PTR(a) ((void *)(uintptr_t)(a))
#define PHASE HALF(0x702fe74eu)
#define SAVED_PHASE HALF(0x702ff588u)
#define STATUS_LOW HALF(0x702ff4a4u)
#define STATUS_HIGH HALF(0x702ff4a6u)

extern void gm5_native_40363289(void); /* existing status classifier/dispatch */
extern void gm5_native_403630a1(void); /* transfer-kind-dependent cleanup */
extern void gm5_native_40362ee2(u32 reason,u32 borrowed_payload);
extern u32 gm5_native_403663e4(void);
extern void gm5_native_40365e66(u32);
extern void gm5_native_4036990d(void);
extern void gm5_native_7bd4e4ea(u32);
extern void gm5_native_40378504(u32 callback,void *descriptor);
extern void gm5_native_40363222(void *reply);
extern void gm5_native_40365e2f(u32);
extern void gm5_native_7be013c5(u32,s16);
extern s32 gm5_native_403761d9(u32 queue,u16 sender,u16 module,void *envelope,
                              u32 event,u32 flags,u32 payload);

/* 403776ba..4037797c. Native event status is entrySP+36, i.e. the original
 * event envelope's word+8 after the worker copies it to its outgoing frame.
 * A high-only status is stored but returns without running the classifier.
 * Each pass RELOADS phase AFTER cleanup; it is not the incoming phase.
 */
void gm5_usb_status_event(u32 status)
{
    if (PHASE==8u) return;
    STATUS_HIGH=(u16)(status>>16);
    STATUS_LOW=(u16)status;
    if (!STATUS_LOW) return;
    for (;;) {
        gm5_native_40363289();
        if (HALF(0x702ff586u)) {
            gm5_native_403630a1();
            u16 phase=PHASE;
            u32 event=0,queue=18u,payload=0;
            int post=0;
            switch (phase) {
            case 6:
                PHASE=SAVED_PHASE;
                gm5_native_40362ee2(18u,WORD(0x702ff4acu));
                break;
            case 9:
                PHASE=SAVED_PHASE;event=0x00014008u;post=1;
                break;
            case 10: case 15:
                if (phase==15u) gm5_native_7bd4e4ea(48u);
                PHASE=SAVED_PHASE;
                WORD(0x702ffb08u)=WORD(0x702ff360u);
                WORD(0x702ffb0cu)=WORD(0x702ff364u);
                if (WORD(0x702fe75cu)==1u) WORD(0x702ffb10u)=0xb1485c00u;
                else WORD(0x702ffb10u)=
                    (gm5_native_403663e4()&0x0fffffffu)+0xb0000000u;
                gm5_native_40378504(phase==10u?0x4037851fu:0x40378597u,
                    PTR(0x702ffb04u));
                break;
            case 11:
                PHASE=SAVED_PHASE;
                if (BYTE(0x702fe75au)==2u) {event=0x00014009u;post=1;}
                else {
                    gm5_native_40365e66(0u);
                    BYTE(0x702ff837u)=1;
                    gm5_native_4036990d();
                }
                break;
            case 12:
                PHASE=SAVED_PHASE;event=0x0001400au;post=1;
                break;
            case 13:
                PHASE=SAVED_PHASE;BYTE(0x702fe8e0u)=0;
                event=0x00014011u;post=1;
                break;
            case 16:
                PHASE=SAVED_PHASE;
                gm5_native_40363222(PTR(0x702fe964u));
                if (BYTE(0x702ff4e2u)==2u) HALF(0x7bfb0338u)=1;
                gm5_native_40365e2f(0u);
                if (BYTE(0x70a841b6u)==1u) {
                    gm5_native_7be013c5(20u,(s16)HALF(0x70a841b4u));
                    BYTE(0x70a841b6u)=0;
                }
                payload=WORD(0x702ff4d8u);event=0x0001e005u;queue=28u;post=1;
                break;
            case 17:
                PHASE=SAVED_PHASE;
                event=WORD(0x702ff4b0u);payload=WORD(0x702ff4acu);
                queue=38u;post=1;
                break;
            default:
                break;
            }
            if (post) (void)gm5_native_403761d9(queue,18u,20u,PTR(0x702ffa8cu),
                event,0u,payload);
        }
        if ((!STATUS_HIGH && !STATUS_LOW) || PHASE==8u || BYTE(0x702ff837u)) return;
        /* Original tail retries the classifier with the remaining globals.
         * No new polling bound, forced success or status clearing is added.
         */
    }
}

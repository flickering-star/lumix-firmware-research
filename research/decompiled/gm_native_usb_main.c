/* Original GM5 main-mailbox receive and dispatch logic. The source mapper
 * binds GM1S and the shared GM1 portions, with two separate GM1 event bodies.
 * Ordinary C views, not native ABI replacements. Imported native callees stay
 * opaque; C compilation is not execution equivalence or hardware completion.
 */
#include <stdint.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef int16_t s16;
typedef uint32_t u32;
typedef int32_t s32;
struct gm_usb_event {u16 sender,module;u32 event,payload,flags;};
struct gm_usb_hash {u32 key,target;};
_Static_assert(sizeof(struct gm_usb_event)==16,"native event envelope");
#define PTR(value) ((void *)(uintptr_t)(value))
#define MEM8(address) (*(volatile u8 *)(uintptr_t)(address))
#define MEM16(address) (*(volatile u16 *)(uintptr_t)(address))
#define MEM32(address) (*(volatile u32 *)(uintptr_t)(address))
#define MAIN_MODULE_MIN 7
#define MAIN_MODULE_BIAS 6u
#define MAIN_TABLE 0x40496624u
#define MAIN_NORMAL_TABLE 0x40494ec8u
#define MAIN_NORMAL_MIN 22u
#define MAIN_NORMAL_BIAS 21u
#define MAIN_NORMAL_MAX 0x14035u
#define MAIN_FAMILY 0x14000u
#define MAIN_REQUEST_BASE 0x8200u
#define MAIN_EXTRA_MIN 0x841bu
#define MAIN_EXTRA_MAX 0x8424u
#define MAIN_EXTRA_SINGLE 0x8425u

static u32 find_target(u32 address,u32 mask,u32 key)
{
    const struct gm_usb_hash *table=PTR(address);
    u32 slot=key&mask;
    for (;;) {
        if (table[slot].key==key) return table[slot].target;
        if (!table[slot].key) return 0;
        slot=(slot+1u)&mask;
    }
}

extern s32 gm5_native_7be07978(s16 mailbox,s32 timeout,struct gm_usb_event **event);
extern s32 gm5_native_7be05b12(u32 pool,void *allocation);
u32 gm5_usb_main_normal(struct gm_usb_event *event);
u32 gm5_usb_main_urgent(struct gm_usb_event *event);

/* 7bc88749..7bc8878f, [d2,a2]/16. D0=mailbox, D1=milliseconds, A0=output.
 * Success copies four words then frees ONLY the pool3 transport envelope.
 * Payload ownership does not transfer/free here. Output is untouched on error.
 */
s32 gm5_usb_main_receive(u16 mailbox,s32 milliseconds,struct gm_usb_event *output)
{
    s32 ticks=milliseconds;
    if (milliseconds!=0 && milliseconds!=-1) ticks=milliseconds/10+1;
    struct gm_usb_event *event;
    s32 result=gm5_native_7be07978((s16)mailbox,ticks,&event);
    if (result==-50) return -2;
    if (result) return -1;
    const u32 *source=(const void *)event;
    u32 *destination=(void *)output;
    for (u32 i=0;i<4u;++i) destination[i]=source[i];
    (void)gm5_native_7be05b12(3,event);
    return 0;
}

/* 4022b077..4022b093, []/4. Unknown flags return0. */
u32 gm5_usb_main_flags(struct gm_usb_event *event)
{
    if (event->flags==0u) return gm5_usb_main_normal(event);
    if (event->flags==1u) return gm5_usb_main_urgent(event);
    return 0;
}

/* BEGIN GM5_EVENT_NORMAL */
extern u32 gm5_native_4022b1b7(struct gm_usb_event *);
extern u32 gm5_native_4022b204(struct gm_usb_event *);
extern u32 gm5_native_4022b285(struct gm_usb_event *);
extern u32 gm5_native_4022b291(struct gm_usb_event *);
extern u32 gm5_native_4022b2e7(struct gm_usb_event *);
extern u32 gm5_native_4022b370(struct gm_usb_event *);
extern u32 gm5_native_4022b379(struct gm_usb_event *);
extern u32 gm5_native_4022b394(struct gm_usb_event *);
extern u32 gm5_native_4022b3aa(struct gm_usb_event *);
extern u32 gm5_native_4022b3fd(struct gm_usb_event *);
extern u32 gm5_native_4022b40b(struct gm_usb_event *);
extern u32 gm5_native_4022b483(struct gm_usb_event *);
extern u32 gm5_native_4022b495(struct gm_usb_event *);
extern u32 gm5_native_4022b49e(struct gm_usb_event *);
extern u32 gm5_native_4022b4b0(struct gm_usb_event *);
extern u32 gm5_native_4022b4be(struct gm_usb_event *);
extern u32 gm5_native_4022b513(struct gm_usb_event *);
extern u32 gm5_native_4022b516(struct gm_usb_event *);
extern u32 gm5_native_4022b519(struct gm_usb_event *);
extern u32 gm5_native_4022b51c(struct gm_usb_event *);
void gm5_usb_main_message(struct gm_usb_event *event);

/* 4022b093..4022b171, [d2,d3,a2]/16; all21 immutable hash cases.
 * Some native cases discard their child's return; preserve that distinction.
 */
u32 gm5_usb_main_normal(struct gm_usb_event *event)
{
    u32 code=event->event;
    if (code<MAIN_NORMAL_MIN || code>MAIN_NORMAL_MAX ||
        !find_target(MAIN_NORMAL_TABLE,31u,code-MAIN_NORMAL_BIAS)) return 0;
    switch (code) {
    case MAIN_FAMILY+0x1d: (void)gm5_native_4022b1b7(event); break;
    case MAIN_FAMILY+0x1e: (void)gm5_native_4022b204(event); break;
    case MAIN_REQUEST_BASE+2: gm5_usb_main_message(event); break;
    case MAIN_REQUEST_BASE+4: (void)gm5_native_4022b285(event); break;
    case MAIN_FAMILY+0x0f: (void)gm5_native_4022b291(event); break;
    case MAIN_REQUEST_BASE+1: (void)gm5_native_4022b2e7(event); break;
    case MAIN_REQUEST_BASE+3: return gm5_native_4022b370(event);
    case MAIN_FAMILY+0x1f: return gm5_native_4022b379(event);
    case MAIN_FAMILY+0x34: return gm5_native_4022b394(event);
    case MAIN_FAMILY+0x33: return gm5_native_4022b3aa(event);
    case MAIN_FAMILY+0x2f: return gm5_native_4022b3fd(event);
    case MAIN_FAMILY+0x30: return gm5_native_4022b40b(event);
    case MAIN_FAMILY+0x31: return gm5_native_4022b483(event);
    case MAIN_FAMILY+0x2b: return gm5_native_4022b495(event);
    case MAIN_FAMILY+0x2d: return gm5_native_4022b49e(event);
    case MAIN_FAMILY+0x35: return gm5_native_4022b4b0(event);
    case MAIN_FAMILY+0x2c: return gm5_native_4022b4be(event);
    case 22: (void)gm5_native_4022b513(event); break;
    case 23: (void)gm5_native_4022b516(event); break;
    case 24: (void)gm5_native_4022b519(event); break;
    case 25: (void)gm5_native_4022b51c(event); break;
    }
    return 0;
}
/* END GM5_EVENT_NORMAL */

/* BEGIN GM5_EVENT_URGENT */
extern u32 gm5_native_4022b4c7(struct gm_usb_event *);
extern u32 gm5_native_4022b4eb(struct gm_usb_event *);
extern void gm5_native_4022b502(struct gm_usb_event *);
/* 4022b171..4022b1b7, [d2]/8. Unmatched cases return the event ID;
 * family+10 also discards its child's return and returns the original ID. */
u32 gm5_usb_main_urgent(struct gm_usb_event *event)
{
    u32 code=event->event;
    switch (code) {
    case MAIN_FAMILY+3: case MAIN_FAMILY+4: case MAIN_FAMILY+5:
        return gm5_native_4022b4c7(event);
    case MAIN_FAMILY: return gm5_native_4022b4eb(event);
    case MAIN_FAMILY+0x10: gm5_native_4022b502(event); break;
    }
    return code;
}
/* END GM5_EVENT_URGENT */

/* BEGIN GM5_EVENT_MESSAGE */
extern void gm5_native_402006ed(u8 *message);
/* 4022b278..4022b285, []/4: unwrap the borrowed maintenance payload. */
void gm5_usb_main_message(struct gm_usb_event *event)
{
    gm5_native_402006ed(PTR(event->payload));
}
/* END GM5_EVENT_MESSAGE */

/* BEGIN GM5_EVENT_IDLE */
/* 40235b62..40235b7d, []/0: overwrite ALL16 bytes after a receive error. */
void gm5_usb_main_idle(struct gm_usb_event *event)
{
    event->sender=8;event->module=8;
    event->flags=0;event->event=0x8003u;event->payload=0;
}
/* END GM5_EVENT_IDLE */

extern u8 gm5_native_402359b2(struct gm_usb_event *);
extern u32 gm5_native_40210d9e(struct gm_usb_event *);
extern u32 gm5_native_401f688d(struct gm_usb_event *);
extern u32 gm5_native_40221e1b(struct gm_usb_event *);
extern u32 gm5_native_401f6969(struct gm_usb_event *);
extern u32 gm5_native_4022bf54(struct gm_usb_event *);
extern u32 gm5_native_4020054a(struct gm_usb_event *);
extern u32 gm5_native_4022fe2b(struct gm_usb_event *);
extern u32 gm5_native_401e9e46(struct gm_usb_event *);
extern void gm5_native_4022bbfc(void *);
extern void gm5_native_40133c3b(u32 first[4],u32 second[4]);
extern u8 gm5_native_4022c647(u32,u32,u32);
extern void gm5_native_403617b9(u32,u32);
extern u32 gm5_native_401ee53b(u32 event,u32 payload);
extern void gm5_native_401f75ac(void);
extern void gm5_native_40127e69(u32 result,u32 payload,u32 tag);
extern void gm5_native_401ec3e3(void);

/* 4023583f..402359b2, [d2,d3,a2,a3]/56. All12 immutable module cases.
 * The native filter is a separate imported function; source mapping proves
 * 8202/9202 reaches its default0 path, not an assumed successful API return.
 */
void gm5_usb_main_group(struct gm_usb_event *event)
{
    u32 payload=event->payload,result=0,tag=0;
    if (!gm5_native_402359b2(event)) {
        s32 module=(s16)event->module;
        int handled=0;
        if (module>=MAIN_MODULE_MIN && module<=0x3006 &&
            find_target(MAIN_TABLE,15u,(u32)module-MAIN_MODULE_BIAS)) {
            handled=1;
            switch ((u32)module) {
            case MAIN_MODULE_BIAS+8: (void)gm5_native_40210d9e(event); break;
            case MAIN_MODULE_BIAS+14: result=gm5_usb_main_flags(event); break;
            case MAIN_MODULE_BIAS+3: result=gm5_native_401f688d(event); break;
            case MAIN_MODULE_BIAS+20: case MAIN_MODULE_BIAS+24: case MAIN_MODULE_BIAS+29:
                result=gm5_native_40221e1b(event); break;
            case MAIN_MODULE_BIAS+15: (void)gm5_native_401f6969(event); break;
            case MAIN_MODULE_BIAS+17: (void)gm5_native_4022bf54(event); break;
            case MAIN_MODULE_BIAS+1: result=gm5_native_4020054a(event); break;
            case MAIN_MODULE_BIAS+4: result=gm5_native_4022fe2b(event); break;
            case MAIN_MODULE_BIAS+33: (void)gm5_native_401e9e46(event); break;
            case 0x3006: {
                u32 first[4],second[4];
                const u32 *input=PTR(event->payload);
                for (u32 i=0;i<4u;++i) first[i]=input[i];
                for (u32 i=0;i<4u;++i) second[i]=first[i];
                gm5_native_4022bbfc(PTR(event->payload));
                if ((first[0]&255u)==0u) {
                    gm5_native_40133c3b(first,second);
                    result=second[1];tag=second[3];
                    if (gm5_native_4022c647(result,second[2],tag)) result=0;
                } else if ((first[0]&255u)==1u) {
                    gm5_native_403617b9(first[1],first[2]);
                }
                break;
            }
            default: handled=0; break;
            }
        }
        if (!handled) {
            if (event->event>=MAIN_EXTRA_MIN && event->event<=MAIN_EXTRA_MAX)
                result=gm5_native_401ee53b(event->event,event->payload);
            if (event->event==MAIN_EXTRA_SINGLE) gm5_native_401f75ac();
        }
    }
    if (result) gm5_native_40127e69(result,payload,tag);
    gm5_native_401ec3e3();
}

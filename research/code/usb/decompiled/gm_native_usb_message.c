/* Five complete original GM5 USB message constructors. The source mapper
 * checks/binds the same bodies on GM1/GM1S. Research C only, not installed. */
#include <stdint.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef int32_t s32;
#define BYTE(a) (*(volatile u8 *)(uintptr_t)(a))
#define HALF(a) (*(volatile u16 *)(uintptr_t)(a))
#define WORD(a) (*(volatile u32 *)(uintptr_t)(a))
#define MESSAGE (*(u8 * volatile *)(uintptr_t)0x702ff4acu)
#define PHASE HALF(0x702fe74eu)
#define IO_STATE HALF(0x702fe750u)
#define PREVIOUS_PHASE HALF(0x702ff588u)
#define PENDING BYTE(0x702ff58au)
#define WORK WORD(0x702ff4b0u)
struct hash_entry {u32 key,target;};
#define HASH ((const struct hash_entry *)(uintptr_t)0x4061e864u)
extern s32 gm5_native_7be04033(u32 pool,u8 **output);
extern s32 gm5_native_7be05b12(u32 pool,void *object);
extern void gm5_native_7bc79020(u32 value,u32 count,void *destination);
extern void gm5_native_7bc79096(void *destination,const char *source);
extern u32 gm5_usb_reply_ack(u32 status);
extern u32 gm5_native_4036f2e2(const u8 *frame);

static void half(u8 *p,u16 v) {p[0]=(u8)v;p[1]=(u8)(v>>8);}
static void word(u8 *p,u32 v) {
    p[0]=(u8)v;p[1]=(u8)(v>>8);p[2]=(u8)(v>>16);p[3]=(u8)(v>>24);
}

/* 4036d1c1..4036d3af, [d2,a2,a3]/24. Local allocation result is zeroed;
 * it replaces the global only after success. ANY initial failure retries;
 * exactly-50 additionally frees the OLD global pointer before retrying. */
u32 gm5_usb_prepare_generic(const u8 *frame) {
    u8 *message=0;
    s32 status=gm5_native_7be04033(4,&message);
    if (status!=0) {
        if (status==-50) (void)gm5_native_7be05b12(4,MESSAGE);
        status=gm5_native_7be04033(4,&message);
        if (status!=0) {IO_STATE=2;return gm5_usb_reply_ack(5);}
    }
    MESSAGE=message;
    gm5_native_7bc79020(0,248,message);
    gm5_native_7bc79096(message,(const char *)(uintptr_t)0x4061e48cu);
    u32 opcode=frame[3];message[8]=(u8)opcode;
    if (opcode<2 || opcode>0xa1) goto refused;
    u32 key=opcode-1,slot=key&63;
    while (HASH[slot].key!=key) {
        if (HASH[slot].key==0) goto refused;
        slot=(slot+1)&63;
    }
    switch (HASH[slot].target) {
    case 0x4036d272u: WORK=WORD(0x70a841a8u);break;
    case 0x4036d280u: WORK=WORD(0x70a841a4u);message[7]=1;break;
    case 0x4036d292u:
        HALF(0x7bfb187eu)=1;
        /* fall through */
    case 0x4036d290u: WORK=WORD(0x70a841a4u);message[7]=2;break;
    default: __builtin_unreachable(); /* All64 native hash records pinned. */
    }
    u16 count;
    switch (opcode) {
    case 0x62:case 0x64:case 0xa0:case 0xa1:case 0x53:case 2:case 0x2a:
        count=2;half(message+10,count);
        message[12]=frame[4];message[13]=frame[5];break;
    case 0x63:case 0x65:
        count=4;half(message+10,count);
        for (u32 i=0;i<4;i++) message[12+i]=frame[4+i];break;
    case 0x3d:case 0x37:case 0x5f:case 0x5b:case 0x72:case 0x77:
    case 0x78:case 8:case 0x7b:
        half(message+10,0);message[12]=0;break;
    default: half(message+10,1);message[12]=frame[4];break;
    }
    PREVIOUS_PHASE=PHASE;PENDING=1;PHASE=6;IO_STATE=4;return 4;
refused:
    (void)gm5_native_7be05b12(4,MESSAGE);
    /* Native code leaves MESSAGE pointing at the released object. */
    return gm5_native_4036f2e2(frame);
}

/* 4036dbd5..4036dc81. Same retry policy, dedicated opcode28 route. It sets
 * a retained control flag and frame4 selector, but does NOT set PENDING/WORK.
 * On success its return is the raw selector byte, not constant status4. */
u32 gm5_usb_prepare_control28(const u8 *frame) {
    u8 *message=0;
    s32 status=gm5_native_7be04033(4,&message);
    if (status!=0) {
        if (status==-50) (void)gm5_native_7be05b12(4,MESSAGE);
        status=gm5_native_7be04033(4,&message);
        if (status!=0) {IO_STATE=2;return gm5_usb_reply_ack(5);}
    }
    MESSAGE=message;
    gm5_native_7bc79020(0,248,message);
    gm5_native_7bc79096(message,(const char *)(uintptr_t)0x4061e48cu);
    message[7]=1;message[8]=frame[3];half(message+10,0);message[12]=0;
    PREVIOUS_PHASE=PHASE;HALF(0x7bfb0338u)=1;PHASE=6;IO_STATE=4;
    u8 selector=frame[4];BYTE(0x702fe834u)=selector;
    return selector;
}

/* 4036dc81..4036dd25. Opcode2b keeps opcode28's flag untouched. */
u32 gm5_usb_prepare_control2b(const u8 *frame) {
    u8 *message=0;
    s32 status=gm5_native_7be04033(4,&message);
    if (status!=0) {
        if (status==-50) (void)gm5_native_7be05b12(4,MESSAGE);
        status=gm5_native_7be04033(4,&message);
        if (status!=0) {IO_STATE=2;return gm5_usb_reply_ack(5);}
    }
    MESSAGE=message;
    gm5_native_7bc79020(0,248,message);
    gm5_native_7bc79096(message,(const char *)(uintptr_t)0x4061e48cu);
    message[7]=1;message[8]=frame[3];half(message+10,0);message[12]=0;
    PREVIOUS_PHASE=PHASE;PHASE=6;IO_STATE=4;
    u8 selector=frame[4];BYTE(0x702fe834u)=selector;
    return selector;
}

/* 4036eeac..4036ef35. Allocation writes directly to MESSAGE; one attempt,
 * no retry or previous-message release. Failure goes straight to ACK5 and
 * does not explicitly set IO_STATE2. The external pointer is NOT an inline
 * payload or proof of a completed storage/transfer operation. */
u32 gm5_usb_prepare_b4(const u8 *frame) {
    s32 status=gm5_native_7be04033(4,(u8 **)(uintptr_t)0x702ff4acu);
    if (status!=0) return gm5_usb_reply_ack(5);
    u8 *message=MESSAGE;
    gm5_native_7bc79020(0,248,message);
    gm5_native_7bc79096(message,(const char *)(uintptr_t)0x4061e48cu);
    message[8]=frame[3];WORK=0x0001a40du;message[7]=3;
    PREVIOUS_PHASE=PHASE;PHASE=0x11;
    word(message+236,0xb1485c00u);half(message+10,0);
    PENDING=1;IO_STATE=4;return 4;
}

/* 4036f415..4036f536. Direct-to-global, single allocation. Only C0/C2 with
 * kind14 are accepted. Actions1/2 copy6/8 bytes; EVERY other action copies99.
 * The event/class fields are stored before the inner kind refusal. */
u32 gm5_usb_prepare_class3_extended(const u8 *frame) {
    s32 status=gm5_native_7be04033(4,(u8 **)(uintptr_t)0x702ff4acu);
    if (status!=0) return gm5_usb_reply_ack(5);
    u8 *message=MESSAGE;
    gm5_native_7bc79020(0,248,message);
    gm5_native_7bc79096(message,(const char *)(uintptr_t)0x4061e48cu);
    u8 opcode=frame[3];message[8]=opcode;
    if (opcode==0xc0 || opcode==0xc2) {
        WORK=0x0001a40eu;message[7]=3;
        if (frame[5]==14) {
            u16 count=frame[4]==1?6:frame[4]==2?8:99;
            half(message+10,count);message[12]=frame[4];message[13]=frame[5];
            for (u16 i=0;i<count;i++) message[14+i]=frame[6+i];
            u16 previous=PHASE;WORK=0x0001a40eu;PREVIOUS_PHASE=previous;
            PENDING=1;PHASE=0x11;IO_STATE=4;return 4;
        }
    }
    (void)gm5_native_7be05b12(4,MESSAGE);
    return gm5_native_4036f2e2(frame);
}

/* Reviewed original GM5 USB service routines. Research reconstruction only.
 * Model-specific instruction inventories also cover GM1 and GM1S. The C below
 * uses GM5 addresses; it is not installed firmware, nor a host USB client.
 * GM1 marker3 spells DSCA; GM5/GM1S spell DSCB. The model binding inventory
 * retains that constant difference rather than claiming byte-identical logic.
 * Original MN103 register/stack arguments are recorded by the static mapper.
 * Opaque calls remain opaque. Compilation does not prove execution equivalence.
 */
#include <stdint.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
#define BYTE(a) (*(volatile u8 *)(uintptr_t)(a))
#define HALF(a) (*(volatile u16 *)(uintptr_t)(a))
#define WORD(a) (*(volatile u32 *)(uintptr_t)(a))

static u16 le16(const u8 *p) {return (u16)(p[0]|((u16)p[1]<<8));}
static u32 le32(const u8 *p) {
    return p[0]|((u32)p[1]<<8)|((u32)p[2]<<16)|((u32)p[3]<<24);
}
extern void gm5_native_40362f6c(void); /* controller reset + software reset */
extern void gm5_native_40366aac(void); /* phase1/2 cleanup */
extern void gm5_native_4036ca12(void); /* phase3/4 cleanup */
extern void gm5_native_40365e2f(u8);   /* software interrupt gate */
extern void gm5_native_7be05b12(u32,void *); /* D0=pool4, A0=object */
extern u8 gm5_native_40375751(u8);
extern void gm5_native_403782a4(void *);
extern void gm5_native_4037823e(void *);
extern void gm5_native_4036ee69(void *);
extern u16 gm5_native_403638b1(u16);
extern void gm5_native_40365c84(void);
extern void gm5_native_40365e66(u8);

/* 4036d04d..4036d065. A0=buffer,D0=type,D1=sequence,A1=marker;
 * caller stack argument supplies the final byte index. */
void gm5_usb_reply_header(u8 *buffer,u8 type,u8 sequence,u8 marker,u16 last) {
    buffer[0]=type;buffer[1]=sequence;buffer[2]=(u8)~sequence;
    buffer[3]=marker;buffer[last]=0;
}

/* 4036d065..4036d07e. Original16-bit subtraction/wrap is intentional.
 * This helper does not validate that payload fits the chosen packet class. */
void gm5_usb_reply_padding(u8 *buffer,u16 payload_bytes,u16 last) {
    u32 start=(u32)payload_bytes+4u;
    u16 count=(u16)((u32)last-start);
    u8 *p=buffer+(u16)start;
    for (u16 i=0;i<count;++i) *p++=0;
}

/* 4036d07e..4036d0b6. D0=index,D1=count,A0=buffer,A1=write flag.
 * The native checksum excludes byte0, the checksum byte and final zero. */
u32 gm5_usb_reply_checksum(u8 *buffer,u16 index,u16 count,u8 write) {
    u8 sum=0;
    for (u16 i=0;i<count;++i) sum=(u8)(sum+buffer[1u+i]);
    if (write) {buffer[index]=sum;return 1;}
    return buffer[index]==sum;
}

/* 4036cf97..4036d04d. Builds a RAM packet; does not transmit it.
 * D0=type,D1=sequence,A0=destination,A1=payload, stack marker/length.
 * No local length/capacity guard is added to the recovered behavior. */
void gm5_usb_reply_build(u8 *buffer,u8 type,u8 sequence,const u8 *payload,
                         u8 marker,u16 payload_bytes) {
    u16 total;
    switch (type) {
    case 1:total=1030;break;
    case 16:total=262;break;
    case 3:total=8198;break;
    case 4:total=4102;break;
    case 5:total=106;break;
    case 2:total=32774;break;
    default:total=16;break;
    }
    WORD(0x702fe8bcu)=total;
    gm5_usb_reply_header(buffer,type,sequence,marker,(u16)(total-1u));
    for (u16 i=0;i<payload_bytes;++i) buffer[4u+i]=payload[i];
    gm5_usb_reply_padding(buffer,payload_bytes,(u16)(total-1u));
    (void)gm5_usb_reply_checksum(buffer,(u16)(total-2u),(u16)(total-3u),1);
}

/* 4036d0b6..4036d0cd. One status byte in a normal16-byte packet, marker1. */
void gm5_usb_reply_ack(u8 *buffer,u8 status) {
    gm5_usb_reply_build(buffer,8,0,&status,1,1);
}

/* 4036d9a3..4036d9eb, service5a. Input is LE16(start word,count words)
 * pairs from f4; a zero count terminates. No local record-count bound. */
void gm5_usb_preserve_ranges(u8 *frame) {
    const u8 *source=frame+4;
    volatile u16 *destination=(void *)(uintptr_t)0xb1485c00u;
    WORD(0x702fe8c4u)=0;
    while (le16(source+2)!=0) {
        *destination++=le16(source);*destination++=le16(source+2);
        WORD(0x702fe8c4u)=WORD(0x702fe8c4u)+1u;
        source+=4;
    }
    destination[0]=0;destination[1]=0;
    gm5_usb_reply_ack(frame,0);
}

/* 4036d9eb..4036dab0, service5b. Page!=3 ACKs; exactly3 publishes
 * phase6/pending1. The input page byte itself is not capped to0..3.
 * Neither this routine nor5a calls a flash erase/program operation. */
void gm5_usb_upload_page(u8 *frame) {
    HALF(0x702fe74eu)=3;HALF(0x702fe750u)=2;
    u16 page=frame[1];
    volatile u8 *destination=(void *)(uintptr_t)(0xb1486c00u+((u32)page<<10));
    for (u16 i=0;i<1024u;i=(u16)(i+2u)) {
        destination[i]=frame[4u+i];destination[1u+i]=frame[5u+i];
    }
    if (page!=3) {gm5_usb_reply_ack(frame,0);return;}
    const volatile u16 *ranges=(void *)(uintptr_t)0xb1485c00u;
    for (u32 i=0;i<WORD(0x702fe8c4u);++i) {
        u16 start=*ranges++,count=*ranges++;
        const volatile u16 *source=(void *)(uintptr_t)(0x7bfb0000u+2u*start);
        volatile u16 *target=(void *)(uintptr_t)(0xb1486c00u+2u*start);
        for (u16 j=0;j<count;++j) target[j]=source[j];
    }
    HALF(0x702ff588u)=HALF(0x702fe74eu);
    HALF(0x702fe74eu)=6;HALF(0x702fe750u)=2;BYTE(0x702ff58au)=1;
}

/* 4036d3af..4036d4d2. D0=allocated248-byte message.
 * Marker84 retains the object and skips the interrupt-gate call. */
void gm5_usb_shared_reply(u8 *message) {
    u16 state=HALF(0x702fe750u);
    HALF(0x702ff586u)=1;
    if (state==4) HALF(0x702fe750u)=2;
    u8 *reply=(void *)(uintptr_t)0x702fe964u;
    u8 marker=message[122];
    switch (marker) {
    case 3:
        message[123]='D';message[124]='S';message[125]='C';message[126]='B';
        gm5_usb_reply_build(reply,8,0,message+123,3,4);break;
    case 0x79:case 0xb5:
        for (u8 i=0;i<4u;++i) message[123u+i]=message[236u+i];
        for (u8 i=0;i<4u;++i) message[127u+i]=message[240u+i];
        gm5_usb_reply_build(reply,8,0,message+123,marker,le16(message+10));break;
    case 0x36:
        gm5_usb_reply_build(reply,8,0,message+123,marker,le16(message+10));break;
    case 0x84:
        WORD(0x702fef48u)=le32(message+236);
        gm5_usb_reply_build(reply,8,0,message+123,marker,le16(message+10));return;
    case 0xb1:case 0xb3:
        gm5_usb_reply_build(reply,5,0,message+123,marker,le16(message+10));break;
    default:gm5_usb_reply_ack(reply,message[123]);break;
    }
    gm5_native_7be05b12(4,message);
    gm5_native_40365e2f(0);
}

/* 40362fa8..40363060. Software reset only; controller reset wrapper is
 * a separate original routine, left opaque above. */
void gm5_usb_clear_state(void) {
    HALF(0x702ff4a8u)=0;HALF(0x702fe74cu)=0;HALF(0x702fe750u)=0;
    HALF(0x702fe752u)=0;BYTE(0x702fe754u)=0;HALF(0x702fe74eu)=0;
    WORD(0x702fe8bcu)=0;WORD(0x702fe8c0u)=0;
    HALF(0x702fe8b6u)=0;HALF(0x702fe8b4u)=0;HALF(0x702fdb74u)=0;
    BYTE(0x702fe760u)=0;BYTE(0x702fe761u)=0;
    HALF(0x702fe762u)=0;HALF(0x702fe764u)=0;HALF(0x702fe766u)=0;
    HALF(0x702ff368u)=16;HALF(0x702ff36au)=0;HALF(0x702ff36cu)=0;
    BYTE(0x702ff4d2u)=0;
    WORD(0x702ff360u)=0;WORD(0x702ff364u)=0;WORD(0x702ff390u)=0;
    WORD(0x702ff394u)=0;WORD(0x702ff398u)=0;
    HALF(0x702ff382u)=0;HALF(0x702ff384u)=0;HALF(0x702ff58cu)=4;
    BYTE(0x702ff85du)=0;
}

/* 40363060..403630a1. Phase6 survives this partial cleanup. */
void gm5_usb_partial_cleanup(void) {
    HALF(0x702ff586u)=0;
    u16 phase=HALF(0x702fe74eu);
    if (phase==1 || phase==2) gm5_native_40366aac();
    else if (phase==3 || phase==4) gm5_native_4036ca12();
    if (HALF(0x702fe750u)==0x56) HALF(0x702fe750u)=0;
}

/* 403630a1..403630c0. Transfer kind12 is a full controller/software reset;
 * kind20 is the partial path. Other values do nothing in this function. */
void gm5_usb_cleanup_selected(void) {
    u16 kind=HALF(0x702fe74cu);
    if (kind==0x12) gm5_native_40362f6c();
    else if (kind==0x20) gm5_usb_partial_cleanup();
}

/* 403630c0..403630cf. Wrapper for pending1. */
void gm5_usb_pending_one(u8 *message) {
    gm5_usb_shared_reply(message);gm5_usb_cleanup_selected();
}

/* 4037838e..403783fb. D0=message. Special request opcodes28/2b bypass
 * ordinary pending cleanup. An unrecognized pending value need not free it. */
void gm5_usb_route_reply(u8 *message) {
    if (!gm5_native_40375751(1)) {gm5_native_7be05b12(4,message);return;}
    if (message[8]==0x28) {gm5_native_403782a4(message);return;}
    if (message[8]==0x2b) {gm5_native_4037823e(message);return;}
    u8 pending=BYTE(0x702ff58au);
    if (pending==1) gm5_usb_pending_one(message);
    else if (pending==2) gm5_native_4036ee69(message);
    if (HALF(0x702fe750u)!=4) BYTE(0x702ff58au)=0;
}

/* 40365acf..40365b30. A0=low status,A1=high status. High half always
 * clears BOTH halves; low bits are consumed by the separate I/O dispatcher. */
u16 gm5_usb_classify_status(volatile u16 *low,volatile u16 *high) {
    if (*high!=0) {
        u16 bits=*high,result=0;
        if (bits&0x2000) result=1;
        else if (bits&0x4000) result=2;
        else if (bits&0x8000) {gm5_native_40362f6c();result=3;}
        *low=0;*high=0;return result;
    }
    u16 bits=*low;
    if (bits&1) return 4;
    if (bits&2) return 5;
    if (bits&4) return 6;
    if (bits&8) return 7;
    if (bits&16) return 8;
    if (bits&0x1000) return 9;
    return 0;
}

/* 40363289..403632dd. No I/O dispatcher call for classifier9. */
void gm5_usb_apply_status(void) {
    u16 result=gm5_usb_classify_status((void *)(uintptr_t)0x702ff4a4u,
                                      (void *)(uintptr_t)0x702ff4a6u);
    if (result>=1 && result<=3) HALF(0x702fe74cu)=(u16)(result+15u);
    else if (result>=4 && result<=8)
        (void)gm5_native_403638b1(HALF(0x702ff4a4u));
}

/* 4036c9cf..4036ca12. Service transfer begins with kind20, phase3.
 * This function does not create a maintenance message. */
u8 gm5_usb_service_transfer_begin(void) {
    u8 pending=BYTE(0x702ff58au);
    HALF(0x702fe74cu)=0x20;HALF(0x702fe74eu)=3;
    if (!pending) HALF(0x702ff586u)=1;
    gm5_native_40365c84();
    if (HALF(0x702fe750u)==4) gm5_native_40365e66(0);
    WORD(0x702fe8c0u)=0;return 1;
}

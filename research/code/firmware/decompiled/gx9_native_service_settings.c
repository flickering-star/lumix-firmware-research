/* Complete native GX9 1.5 settings service helpers, recovered statically.
 * Existing protocol-map evidence establishes the dispatcher. These C bodies
 * are research only: not installed, executed or native/C parity-compared.
 * RAM-shadow access is not a physical flash programming demonstration.
 */
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

static u32 le16(const u8 *p) {return (u32)p[0]|((u32)p[1]<<8);}
static void service_state(void) {
    *(volatile u16 *)0x08aa7b6au=3;
    *(volatile u16 *)0x08aa7b6cu=2;
}

/* Complete053fb98e..053fb9b6. SDK capacity lookup initializes its output to
 * zero and ignores the original API status, just as the native caller does.
 */
u32 gx9_native_service_settings_capacity(u32 area,u32 as_words) {
    u32 bytes=0;
    u32 native=((u32 (*)(u32,u32))0x053fa87bu)(area,1u);
    if (native==255u) return 0;
    (void)((u32 (*)(u32,u32 *))0x048b0509u)(native,&bytes);
    return as_words?bytes>>1:bytes;
}

/* Complete053fb9b6..053fba3e, opcode35. Area10/11 share A's live shadow;
 *21/22 select adjustment/fixed shadows.60..63 are rejected. ALL other area
 * bytes use the separate3072-word fallback buffer, not a claimed USER bank.
 */
u32 gx9_native_service_settings_read(u8 *frame) {
    const volatile u8 *bank=(void *)0x06126b28u;
    u32 index,area,limit=3072u;
    u8 reply[2];
    service_state();
    index=le16(frame+4);area=frame[6];
    switch (area) {
    case 0x10:case 0x11:bank=(void *)0x03ea0000u;break;
    case 0x21:bank=(void *)0x03ee0000u;break;
    case 0x22:bank=(void *)0x03f00000u;break;
    case 0x60:case 0x61:case 0x62:case 0x63:goto rejected;
    default:break;
    }
    if (area==0x10u || area==0x11u || area==0x21u || area==0x22u)
        limit=gx9_native_service_settings_capacity(area,1u);
    if (index>=limit) goto rejected;
    bank+=index*2u;
    reply[0]=bank[0];
    reply[1]=(u8)(*(const volatile u16 *)bank>>8);
    return ((u32 (*)(u8 *,u32,u32,u32,u32,const void *))0x053fa58du)(
        frame,8u,0u,0x36u,2u,reply);
rejected:
    return ((u32 (*)(u8 *,u32))0x053fa649u)(frame,3u);
}

/* Complete053fbaf4..053fbb74, opcode34. The one protected address is skipped
 * with a SUCCESS ACK; do not turn that native no-op into an error or a write.
 * No raw-storage writer or settings-commit call occurs in this handler.
 */
u32 gx9_native_service_settings_write(u8 *frame) {
    volatile u8 *bank=(void *)0x06126b28u;
    u32 index,setting,area,limit=3072u;
    service_state();
    index=le16(frame+4);setting=le16(frame+6);area=frame[8];
    switch (area) {
    case 0x10:case 0x11:bank=(void *)0x03ea0000u;break;
    case 0x21:bank=(void *)0x03ee0000u;break;
    case 0x22:bank=(void *)0x03f00000u;break;
    case 0x60:case 0x61:case 0x62:case 0x63:goto rejected;
    default:break;
    }
    if (area==0x10u || area==0x11u || area==0x21u || area==0x22u)
        limit=gx9_native_service_settings_capacity(area,1u);
    if (index>=limit || !bank) goto rejected;
    bank+=index*2u;
    if ((u32)bank!=0x03eb5c28u) *(volatile u16 *)bank=(u16)setting;
    return ((u32 (*)(u8 *,u32))0x053fa649u)(frame,0u);
rejected:
    return ((u32 (*)(u8 *,u32))0x053fa649u)(frame,3u);
}

/* Complete053fc464..053fc494. This service compare uses a16-bit halfword
 * index into the complete USER shadow, with no per-field ownership check.
 * The original dispatcher determines this handler's opcode.
 */
u32 gx9_native_service_settings_compare(u8 *frame) {
    u32 index,expected,status=10u;
    service_state();
    index=le16(frame+4);expected=le16(frame+6);
    if (*(const volatile u16 *)(0x03ea0000u+index*2u)==expected) status=11u;
    return ((u32 (*)(u8 *,u32))0x053fa649u)(frame,status);
}

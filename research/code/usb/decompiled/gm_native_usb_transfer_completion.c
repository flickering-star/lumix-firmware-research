/* Complete original GM USB-task transfer-completion, Bulk IN/OUT DMA & PIO,
 * 13-byte USBS CSW, endpoint-stall and USB-IRQ bodies on GM5. Ordinary C
 * parameters describe native register/stack arguments; this is not a
 * replacement native ABI. The mapper binds every instruction, address and
 * CALL frame across GM5, GM1 and GM1S. Low-level DMA/USB controller helpers
 * remain imported. Syntax compilation only; no execution or wire claim.
 */
#include <stddef.h>
#include <stdint.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef int32_t s32;

#define BYTE(a) (*(volatile u8 *)(uintptr_t)(u32)(a))
#define HALF(a) (*(volatile u16 *)(uintptr_t)(u32)(a))
#define WORD(a) (*(volatile u32 *)(uintptr_t)(u32)(a))
#define PTR(a) ((void *)(uintptr_t)(u32)(a))

/* MN103 PSW interrupt-enable bit (0x0800) manipulation in irq_enable/disable. */
extern void gm5_native_psw_cli(void); /* and 0xf7ff, psw; nop; nop */
extern void gm5_native_psw_sti(void); /* or  0x0800, psw */

extern u8 gm5_native_40375735(void);
extern u8 gm5_native_40375706(void);
extern u8 gm5_native_40375723(void);
extern u8 gm5_native_40365ff5(void);
extern void gm5_native_40363756(u8 endpoint);
extern void gm5_native_40365e09(u16 endpoint,u16 mask);
extern void gm5_native_40365dd4(u16 endpoint,u16 mask);
extern void gm5_native_7bc79096(void *dst,const char *src); /* strcpy */
extern void gm5_native_7bc79020(void *dst,u32 value,u32 bytes); /* memset */
extern u16 gm5_native_40366372(u32 endpoint); /* endpoint max packet size */
extern u32 gm5_native_403663e4(void); /* transfer staging buffer address */
extern u16 gm5_native_40365dc5(u32 endpoint); /* endpoint busy status */
extern u8 gm5_native_403644ea(u16 bytes,const void *src,u16 *written_out); /* EP2 FIFO write */
extern void gm5_native_40365b8f(u32 endpoint);
extern void gm5_native_40365b7e(void);
extern void gm5_native_40365b41(u32 endpoint);
extern void gm5_native_40365bbf(u32 endpoint);
extern void gm5_native_40366558(u32 mode);
extern void gm5_native_403665c7(void);
extern u32 gm5_native_7bc84eca(u32 channel); /* bus-window acquire/poll */
extern void gm5_native_7bc84ede(const u32 *window_cfg); /* bus-window setup */
extern u32 gm5_native_7bc81a70(u32 channel); /* DMA-channel acquire/poll */
extern void gm5_native_7bc81a9c(const u32 *dma_cfg); /* DMA-channel config */
extern void gm5_native_7bc81b45(const u32 *xfer_cfg); /* DMA transfer start */

/* 40375751..40375777. USB subsystem active gate (called with 1 by completion events). */
u8 gm5_usb_xfer_active_check(u32 mode)
{
    u8 ret=0u;
    if (mode==0u) ret=gm5_native_40375735();
    else if (mode==1u) ret=gm5_native_40375706();
    else if (mode==2u) ret=gm5_native_40375723();
    return ret;
}

/* 40365e2f..40365e66. Enables USB controller IRQ bit 8 in MN103 MMIO 0x0000895c. */
void gm5_usb_xfer_irq_enable(u8 from_isr)
{
    if (gm5_native_40365ff5()!=0u) return;
    if (from_isr==0u) {
        gm5_native_psw_cli();
        HALF(0x0000895cu)=(u16)(HALF(0x0000895cu)|0x0100u);
        gm5_native_psw_sti();
    } else {
        HALF(0x0000895cu)=(u16)(HALF(0x0000895cu)|0x0100u);
    }
}

/* 40365e66..40365e94. Disables USB controller IRQ bit 8 in MN103 MMIO 0x0000895c. */
void gm5_usb_xfer_irq_disable(u8 from_isr)
{
    if (from_isr==0u) {
        gm5_native_psw_cli();
        HALF(0x0000895cu)=(u16)(HALF(0x0000895cu)&~0x0100u);
        gm5_native_psw_sti();
    } else {
        HALF(0x0000895cu)=(u16)(HALF(0x0000895cu)&~0x0100u);
    }
}

/* 40365e94..40365ec3. Stalls/halts a USB endpoint (EP1 via 40365e09, EP2..4 via 40365dd4). */
void gm5_usb_xfer_ep_stall(u16 endpoint)
{
    gm5_native_40363756((u8)endpoint);
    if (endpoint==1u) gm5_native_40365e09(endpoint,16u);
    else if (endpoint==2u || endpoint==3u || endpoint==4u)
        gm5_native_40365dd4(endpoint,16u);
}

/* 40366dd6..40366e69. Builds 13-byte USB BOT CSW ("USBS" + tag + residue + status).
 * Status code mapping: 1 -> 0 (Passed), 3 -> 3, other (e.g. 0) -> 1 (Failed).
 */
void gm5_usb_xfer_csw_build(u32 tag,u32 residue,u8 *dst,u8 status_code)
{
    gm5_native_7bc79096(PTR(0x702fe7e8u),(const char *)PTR(0x4061e0f4u));
    const volatile u8 *sig=(const volatile u8 *)PTR(0x702fe7e8u);
    for (u16 i=0u;i<4u;i++) *dst++=sig[i];
    WORD(0x702fe7f0u)=tag;
    const volatile u8 *tag_bytes=(const volatile u8 *)PTR(0x702fe7f0u);
    for (u16 i=0u;i<4u;i++) *dst++=tag_bytes[i];
    WORD(0x702fe7f4u)=residue;
    const volatile u8 *res_bytes=(const volatile u8 *)PTR(0x702fe7f4u);
    for (u16 i=0u;i<4u;i++) *dst++=res_bytes[i];
    u8 wire_status=1u;
    if (status_code==1u) wire_status=0u;
    else if (status_code==3u) wire_status=3u;
    BYTE(0x702fe7f8u)=wire_status;
    *dst=BYTE(0x702fe7f8u);
    WORD(0x702fe8bcu)=13u;
    WORD(0x702fe8c0u)=0u;
}

/* 40366a27..40366aac. Transmits CSW bytes to EP2 FIFO via 403644ea and kicks 40365b8f. */
u8 gm5_usb_xfer_csw_send(const u8 *csw_buf)
{
    u32 sent=WORD(0x702fe8c0u);
    u32 total=WORD(0x702fe8bcu);
    u8 ok=1u;
    u32 remaining=(total>=sent)?(total-sent):0u;
    u32 double_mps=(u32)gm5_native_40366372(2u)*2u;
    u32 chunk=remaining;
    if (chunk>double_mps) chunk=(u32)gm5_native_40366372(2u)*2u;
    u32 aligned_offset=(WORD(0x702fe8c0u)>>1)<<1;
    u16 written=0u;
    if ((s32)(u16)chunk>0)
        ok=gm5_native_403644ea((u16)chunk,csw_buf+aligned_offset,&written);
    if (HALF(0x702fe750u)==7u) {
        gm5_native_40365b8f(0u);
        WORD(0x702fe8bcu)=0u;
        WORD(0x702fe8c0u)=0u;
    }
    gm5_native_40365b8f(2u);
    gm5_native_40365b8f(1u);
    gm5_native_40365b8f(0u);
    return ok;
}

/* 403663ed..40366558. Arms Bulk IN DMA (RAM window 0x9c011400 -> USB FIFO 0x9c007800). */
u8 gm5_usb_xfer_bulk_in_dma_core(u32 phys_addr,u32 bytes)
{
    u32 win_cfg[3],dma_cfg[10],xfer_cfg[5];
    gm5_native_7bc79020(win_cfg,0u,12u);
    gm5_native_7bc79020(dma_cfg,0u,40u);
    gm5_native_7bc79020(xfer_cfg,0u,20u);
    gm5_native_403665c7();
    HALF(0x9c007002u)=(u16)(HALF(0x9c007002u)|2u);
    HALF(0x9c007004u)=(u16)(HALF(0x9c007004u)|1u);
    if ((bytes&1u)!=0u) HALF(0x9c007004u)=(u16)(HALF(0x9c007004u)|2u);
    gm5_native_40365bbf(2u);
    HALF(0x9c007440u)=34u;
    HALF(0x9c007422u)=(u16)(HALF(0x9c007422u)|33u);
    for (;;) {
        u32 st=gm5_native_7bc84eca(3u);
        if (st==1800u || st==1802u) break;
        if (st==1801u) return 1u;
    }
    BYTE(0x702fdb92u)=3u;
    win_cfg[0]=3u;
    win_cfg[1]=phys_addr;
    *(u16 *)&win_cfg[2]=(u16)(phys_addr>>28);
    gm5_native_7bc84ede(win_cfg);
    for (;;) {
        u32 st=gm5_native_7bc81a70(3u);
        BYTE(0x702fdb93u)=3u;
        if (st==800u || st==802u) break;
        if (st==801u) return 0u;
    }
    dma_cfg[0]=3u;
    dma_cfg[1]=0u;
    dma_cfg[2]=1u;
    dma_cfg[3]=1u;
    dma_cfg[4]=0u;
    if ((phys_addr&3u)==0u && (bytes&3u)==0u) dma_cfg[5]=0u;
    else if ((phys_addr&1u)==0u && (bytes&1u)==0u) dma_cfg[5]=1u;
    else dma_cfg[5]=2u;
    dma_cfg[6]=1u;
    dma_cfg[8]=0u;
    gm5_native_7bc81a9c(dma_cfg);
    xfer_cfg[0]=BYTE(0x702fdb93u);
    xfer_cfg[1]=0x9c011400u&0x03ffffffu;
    xfer_cfg[2]=0x9c007800u&0x03ffffffu;
    xfer_cfg[3]=1u;
    xfer_cfg[4]=bytes;
    BYTE(0x702ff837u)=1u;
    gm5_native_40365b7e();
    gm5_native_40365b41(0u);
    gm5_native_40365b41(2u);
    gm5_usb_xfer_irq_enable(0u);
    gm5_native_7bc81b45(xfer_cfg);
    return 1u;
}

/* 40368f04..40368f3e. Computes staging address and byte count, then calls bulk_in_dma_core. */
u8 gm5_usb_xfer_bulk_in_dma(void)
{
    u32 addr=(WORD(0x702fe75cu)==1u)?0x11485c00u:gm5_native_403663e4();
    u32 bytes=WORD(0x702ff364u)*WORD(0x702ff4bcu);
    return gm5_usb_xfer_bulk_in_dma_core(addr,bytes);
}

/* 40368e0e..40368f04. Mode-2 Bulk IN PIO pump writing uncached staging bytes into EP2 FIFO. */
u8 gm5_usb_xfer_bulk_in_pio(void)
{
    u32 sent=WORD(0x702fe8c0u);
    u32 total=WORD(0x702fe8bcu);
    u8 ok=1u;
    u16 written=0u;
    u32 remaining=(total>sent)?(total-sent):0u;
    u32 double_mps=(u32)gm5_native_40366372(2u)*2u;
    u32 chunk=remaining;
    if (chunk>double_mps) chunk=(u32)gm5_native_40366372(2u)*2u;
    if ((gm5_native_40365dc5(2u)&1u)!=0u) return 1u;
    u32 mps=gm5_native_40366372(2u);
    if ((WORD(0x702fe8c0u)%262144u)>=(262144u-mps))
        chunk=gm5_native_40366372(2u);
    u32 src_addr;
    if (WORD(0x702fe75cu)==1u)
        src_addr=0xb1485c00u+(WORD(0x702fe8c0u)%262144u);
    else
        src_addr=0xb0000000u+(gm5_native_403663e4()&0x0fffffffu)+(WORD(0x702fe8c0u)%262144u);
    if (chunk>0u)
        ok=gm5_native_403644ea((u16)chunk,PTR(src_addr),&written);
    WORD(0x702ff398u)+=(u32)written;
    gm5_native_40365b8f(2u);
    gm5_native_40365b8f(1u);
    gm5_native_40365b8f(0u);
    return ok;
}

/* 4036990d..40369a90. Arms Bulk OUT DMA (USB FIFO 0x9c007800 -> RAM window 0x9c011400). */
u8 gm5_usb_xfer_bulk_out_dma(void)
{
    u32 bytes=WORD(0x702ff364u)*WORD(0x702ff4bcu);
    u32 phys_addr=(WORD(0x702fe75cu)==1u)?0x11485c00u:gm5_native_403663e4();
    u32 win_cfg[3],dma_cfg[10],xfer_cfg[5];
    gm5_native_7bc79020(win_cfg,0u,12u);
    gm5_native_7bc79020(dma_cfg,0u,40u);
    gm5_native_7bc79020(xfer_cfg,0u,20u);
    HALF(0x702ff386u)=1u;
    HALF(0x702fe750u)=80u;
    HALF(0x702ff36cu)=2u;
    for (;;) {
        u32 st=gm5_native_7bc84eca(3u);
        if (st==1800u || st==1802u) break;
        if (st==1801u) return 1u;
    }
    BYTE(0x702fdb92u)=3u;
    win_cfg[0]=3u;
    win_cfg[1]=phys_addr;
    *(u16 *)&win_cfg[2]=(u16)(phys_addr>>28);
    gm5_native_7bc84ede(win_cfg);
    for (;;) {
        u32 st=gm5_native_7bc81a70(3u);
        BYTE(0x702fdb93u)=3u;
        if (st==800u || st==802u) break;
        if (st==801u) return 0u;
    }
    dma_cfg[0]=3u;
    dma_cfg[1]=0u;
    dma_cfg[2]=1u;
    dma_cfg[3]=1u;
    dma_cfg[4]=0u;
    dma_cfg[5]=1u;
    if ((phys_addr&3u)==0u && (bytes&3u)==0u) dma_cfg[6]=0u;
    else if ((phys_addr&1u)==0u && (bytes&1u)==0u) dma_cfg[6]=1u;
    else dma_cfg[6]=2u;
    dma_cfg[8]=0u;
    gm5_native_7bc81a9c(dma_cfg);
    xfer_cfg[0]=BYTE(0x702fdb93u);
    xfer_cfg[1]=0x9c007800u&0x03ffffffu;
    xfer_cfg[2]=0x9c011400u&0x03ffffffu;
    xfer_cfg[3]=1u;
    xfer_cfg[4]=bytes;
    BYTE(0x702ff837u)=1u;
    gm5_usb_xfer_irq_disable(0u);
    gm5_native_40366558(0u);
    gm5_native_7bc81b45(xfer_cfg);
    HALF(0x9c007002u)=(u16)(HALF(0x9c007002u)|1u);
    gm5_native_40365bbf(1u);
    HALF(0x9c007440u)=17u;
    HALF(0x9c007440u)=33u;
    HALF(0x9c007422u)=(u16)(HALF(0x9c007422u)|1u);
    return 1u;
}

/* 4036916b..40369298. Handles read RPC completion: sets sense 03/11/00 + failing CSW
 * on error, or advances 512-sector chunk counters and starts Bulk IN DMA/PIO.
 */
void gm5_usb_xfer_read_finish(u32 ok)
{
    u8 *csw_buf=(u8 *)PTR(0x702fe964u);
    if (ok==0u) {
        HALF(0x702ff38au)=3u;
        HALF(0x702ff38cu)=17u;
        HALF(0x702ff38eu)=0u;
        gm5_usb_xfer_ep_stall(2u);
        gm5_usb_xfer_csw_build(WORD(0x702fe778u),0u,csw_buf,0u);
        HALF(0x702fe750u)=83u;
        WORD(0x702ff360u)=0u;
        WORD(0x702ff364u)=0u;
        gm5_usb_xfer_irq_enable(0u);
        return;
    }
    if (WORD(0x702ff390u)!=0u) {
        WORD(0x702ff390u)-=1u;
        WORD(0x702ff364u)=512u;
    } else if (WORD(0x702ff394u)!=0u) {
        WORD(0x702ff364u)=WORD(0x702ff394u);
        WORD(0x702ff394u)=0u;
    }
    WORD(0x702fe8bcu)=WORD(0x702ff364u)*WORD(0x702ff4bcu);
    HALF(0x702fdb90u)=HALF(0x702ff36cu);
    HALF(0x702ff36cu)=1u;
    WORD(0x702fe8c0u)=0u;
    u8 tx_ok;
    if (BYTE(0x702fe75au)!=2u) {
        gm5_usb_xfer_irq_disable(0u);
        BYTE(0x702ff837u)=1u;
        tx_ok=gm5_usb_xfer_bulk_in_dma();
    } else {
        tx_ok=gm5_usb_xfer_bulk_in_pio();
    }
    if (tx_ok==0u) {
        gm5_usb_xfer_ep_stall(2u);
        gm5_usb_xfer_csw_build(WORD(0x702fe778u),0u,csw_buf,0u);
        HALF(0x702fe750u)=83u;
        WORD(0x702ff360u)=0u;
        WORD(0x702ff364u)=0u;
        HALF(0x702ff36cu)=HALF(0x702fdb90u);
        BYTE(0x702ff837u)=0u;
        gm5_usb_xfer_irq_enable(0u);
    } else {
        HALF(0x702ff36cu)=1u;
    }
}

/* 4036900a..4036916b. Handles write RPC completion: advances 512-sector chunks,
 * sets sense 03/03/00 on error, or transmits passing CSW / arms next chunk.
 */
u8 gm5_usb_xfer_write_finish(u32 ok)
{
    u8 *csw_buf=(u8 *)PTR(0x702fe964u);
    if (WORD(0x702ff390u)!=0u) {
        WORD(0x702ff390u)-=1u;
    } else if (WORD(0x702ff394u)!=0u) {
        WORD(0x702ff394u)=0u;
    }
    if (WORD(0x702fe8bcu)<=WORD(0x702fe8c0u) &&
        WORD(0x702ff390u)==0u && WORD(0x702ff394u)==0u) {
        BYTE(0x702ff4d2u)=1u;
        HALF(0x702ff4d4u)=1u;
        HALF(0x702fe750u)=88u;
        HALF(0x702ff36cu)=0u;
    } else if (WORD(0x702ff398u)==262144u) {
        WORD(0x702ff360u)+=512u;
        WORD(0x702ff364u)=512u;
        WORD(0x702ff398u)=0u;
        if (WORD(0x702ff390u)==0u)
            WORD(0x702ff364u)=WORD(0x702ff394u);
    }
    if (ok==0u) {
        HALF(0x702ff38au)=3u;
        HALF(0x702ff38cu)=3u;
        HALF(0x702ff38eu)=0u;
        return 0u;
    }
    if (BYTE(0x702ff4d2u)==1u) {
        WORD(0x702ff398u)=0u;
        BYTE(0x702ff4d2u)=0u;
        gm5_usb_xfer_csw_build(WORD(0x702fe778u),0u,csw_buf,1u);
        if (gm5_usb_xfer_csw_send(csw_buf)==1u) {
            HALF(0x702fe750u)=0u;
            HALF(0x702ff36cu)=0u;
        } else {
            HALF(0x702ff588u)=HALF(0x702fe74eu);
            HALF(0x702fe74eu)=9u;
        }
    } else {
        HALF(0x702ff588u)=HALF(0x702fe74eu);
        HALF(0x702fe74eu)=1u;
        WORD(0x702fe8bcu)=WORD(0x702ff364u)*WORD(0x702ff4bcu);
        HALF(0x702ff36cu)=2u;
        HALF(0x702fe750u)=88u;
        WORD(0x702fe8c0u)=0u;
    }
    return 1u;
}

/* 4037830a..4037833e. USB-task read completion consumer (event 0xf12e GM5/GM1S, 0x1012e GM1). */
void gm5_usb_xfer_read_event(u32 ok)
{
    if (gm5_usb_xfer_active_check(1u)==0u) return;
    if (BYTE(0x702fe75au)!=2u) {
        gm5_usb_xfer_read_finish(ok);
    } else {
        gm5_usb_xfer_read_finish(ok);
        gm5_usb_xfer_irq_enable(0u);
    }
}

/* 4037833e..4037838e. USB-task write completion consumer (event 0xf12f GM5/GM1S, 0x1012f GM1). */
void gm5_usb_xfer_write_event(u32 ok)
{
    if (gm5_usb_xfer_active_check(1u)==0u) return;
    (void)gm5_usb_xfer_write_finish(ok);
    if (BYTE(0x702fe75au)==2u) {
        gm5_usb_xfer_irq_enable(0u);
    } else if (BYTE(0x702ff4d2u)!=0u || HALF(0x702fe74eu)==11u) {
        (void)gm5_usb_xfer_bulk_out_dma();
    } else {
        HALF(0x702ff386u)=0u;
        gm5_usb_xfer_irq_enable(0u);
    }
}

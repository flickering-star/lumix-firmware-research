/* Complete original GM USB hardware ISR, DMA completion ISR, USB task loop,
 * and SCSI E5 variable-packet delivery/completion bodies on GM5.
 * Ordinary C parameters describe native register/stack arguments; this is not
 * a replacement native ABI. The mapper binds every instruction, address,
 * GM1 queue/module/event scalar and CALL frame across GM5, GM1 and GM1S.
 * Syntax compilation only; no execution or wire-delivery parity claim.
 */
#include <stddef.h>
#include <stdint.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef int16_t s16;
typedef uint32_t u32;
typedef int32_t s32;

#define BYTE(a) (*(volatile u8 *)(uintptr_t)(u32)(a))
#define HALF(a) (*(volatile u16 *)(uintptr_t)(u32)(a))
#define WORD(a) (*(volatile u32 *)(uintptr_t)(u32)(a))
#define PTR(a) ((void *)(uintptr_t)(u32)(a))

#define USB_QUEUE_ID 18u
#define USB_MODULE_ID 20u
#define USB_EV_BASE 0x00014000u

struct usb_event_msg {
    u16 halfword0,halfword2;
    u32 event,payload,flags;
};
_Static_assert(sizeof(struct usb_event_msg)==16u,"usb event envelope size");

extern s32 gm5_native_7be05113(s16 mbx_id,struct usb_event_msg **msg_out); /* rcv_mbx */
extern s32 gm5_native_7be02390(s16 mbx_id,void *msg); /* isnd_mbx */
extern s32 gm5_native_7be04033(u32 pool_id,void **out_ptr); /* get_mpf */
extern s32 gm5_native_7be05b12(u32 pool_id,void *ptr); /* rel_mpf */
extern void gm5_native_7bc79020(void *dst,u32 value,u32 bytes); /* memset */
extern void gm5_native_7bc79096(void *dst,const char *src); /* strcpy */
extern void gm5_native_7bc81c02(u8 channel,u32 *dma_status_out);
extern void gm5_native_40365b30(void);
extern void gm5_native_40365b3d(void);
extern void gm5_native_40362fa0(void);
extern void gm5_native_40362f6c(void);
extern void gm5_native_40365a7f(void);
extern void gm5_native_40366014(u32);
extern void gm5_native_40362ec8(void);
extern void gm5_native_40362ee2(u32 reason,u32 payload);
extern void gm5_native_403756f0(void);
extern void gm5_native_40376f96(struct usb_event_msg msg);
extern void gm5_native_403772b3(struct usb_event_msg msg);
extern u16 gm5_native_40365dfa(u32 ep);
extern u16 gm5_native_40365bc8(u32 ep);
extern u16 gm5_native_40365dc5(u32 ep);
extern u16 gm5_native_40366372(u32 ep);
extern void gm5_native_40365e09(u32 ep,u32 mask);
extern void gm5_native_40365e2f(u8 from_isr);
extern void gm5_native_40365e66(u8 from_isr);
extern void gm5_native_40365b41(u32);
extern void gm5_native_40365b8f(u32 ep);
extern void gm5_native_40366597(u32);
extern void gm5_native_4036411b(void);
extern void gm5_native_40369298(u32 status_word);
extern void gm5_native_40363f8f(u32,void *);
extern void gm5_native_403642bb(void);
extern u8 gm5_native_403644ea(u16 bytes,const void *src,u16 *written);
extern u16 gm5_native_40364718(void *dst);
extern void gm5_native_40366dd6(u32 tag,u32 residue,void *csw_buf,u8 status_code);
extern u8 gm5_native_40366a27(void *csw_buf);
extern void gm5_native_403630fd(void);
extern s32 gm5_native_403761d9(u32 queue,u16 sender,u16 module,void *env,
    u32 event,u32 flags,u32 payload);
extern u8 gm5_native_4036f607(void);
extern void gm5_native_4036f5c7(u8 mode,u8 val);

/* 40376f35..40376f96. USB task startup init; zeroes retained USBMNT pointer 0x702ff4ac. */
void gm5_usb_isr_e5_usb_task_init(void)
{
    gm5_native_40365b30();
    gm5_native_40365b3d();
    gm5_native_40362fa0();
    gm5_native_40362f6c();
    gm5_native_40365a7f();
    BYTE(0x702fe755u)=0u;
    gm5_native_40366014(1u);
    gm5_native_40362ec8();
    gm5_native_40362ee2(0u,0u);
    HALF(0x702ffa8au)=255u;
    HALF(0x702ffa88u)=255u;
    WORD(0x702ff4acu)=0u;
    gm5_native_403756f0();
}

/* 40376ecb..40376f35. Main USB RTOS task loop (task 0x14 GM5/GM1S, 0x15 GM1). */
void gm5_usb_isr_e5_usb_task_entry(void)
{
    gm5_usb_isr_e5_usb_task_init();
    for (;;) {
        struct usb_event_msg *incoming=NULL;
        (void)gm5_native_7be05113((s16)USB_QUEUE_ID,&incoming);
        struct usb_event_msg copy=*incoming;
        if (copy.halfword2==0u && HALF(0x702ff386u)==0u && BYTE(0x702fe755u)!=0u)
            gm5_native_40376f96(copy);
        else
            gm5_native_403772b3(copy);
    }
}

/* 40369734..403697c0. E5 variable-packet Bulk IN FIFO transmitter. */
u8 gm5_usb_isr_e5_e5_tx(void)
{
    u32 sent=WORD(0x702fe8c0u);
    u32 total=WORD(0x702fe8bcu);
    u8 ok=1u;
    u16 written=0u;
    u32 remaining=(total>sent)?(total-sent):0u;
    u32 double_mps=(u32)gm5_native_40366372(2u)*2u;
    u32 chunk=remaining;
    if (chunk>double_mps) chunk=(u32)gm5_native_40366372(2u)*2u;
    if ((gm5_native_40365dc5(2u)&1u)!=0u) {
        HALF(0x702ff586u)=1u;
        return 1u;
    }
    const void *src=PTR(WORD(0x702fdb7cu)+WORD(0x702fe8c0u));
    if (chunk>0u) ok=gm5_native_403644ea((u16)chunk,src,&written);
    gm5_native_40365b8f(2u);
    gm5_native_40365b8f(1u);
    gm5_native_40365b8f(0u);
    HALF(0x702ff586u)=1u;
    return ok;
}

/* 4036e83e..4036e8f5. E5 Bulk IN ISR callback; posts 0x1410c/0x1510c when complete. */
void gm5_usb_isr_e5_e5_tx_cb(void)
{
    if (HALF(0x702ff36cu)!=4u) return;
    if (WORD(0x702fe8bcu)>WORD(0x702fe8c0u)) (void)gm5_usb_isr_e5_e5_tx();
    if (WORD(0x702fe8bcu)>WORD(0x702fe8c0u)) return;
    gm5_native_40365e66(1u);
    struct usb_event_msg *ring=(struct usb_event_msg *)PTR(0x702ff4e4u);
    u16 idx=HALF(0x702ff584u);
    ring[idx].halfword0=0u;
    ring[idx].halfword2=0u;
    ring[idx].event=USB_EV_BASE+0x10cu;
    ring[idx].flags=4u;
    ring[idx].payload=0u;
    (void)gm5_native_7be02390((s16)USB_QUEUE_ID,&ring[idx]);
    HALF(0x702ff584u)=(u16)(HALF(0x702ff584u)+1u);
}

/* 4036eb15..4036ebd1. E5 variable-packet Bulk OUT FIFO reader (128 KiB chunking). */
u8 gm5_usb_isr_e5_e5_rx(void)
{
    u8 ret=1u;
    if ((gm5_native_40365dfa(1u)&1u)==0u) return ret;
    void *dst=PTR(WORD(0x702fdb7cu)+WORD(0x702fe8c0u));
    u32 mps=gm5_native_40366372(2u);
    if ((WORD(0x702fe8c0u)%131072u)>=(131072u-mps)) HALF(0x702fef44u)=1u;
    u16 got=gm5_native_40364718(dst);
    u32 new_pos=WORD(0x702fe8c0u)+(u32)got;
    WORD(0x702fe8c0u)=new_pos;
    if ((new_pos%131072u)==0u && new_pos!=0u) {
        HALF(0x702fef44u)=0u;
        if (WORD(0x702fe8bcu)>new_pos) ret=2u;
    }
    WORD(0x702ff398u)+=(u32)got;
    gm5_native_40365b8f(2u);
    gm5_native_40365b8f(1u);
    gm5_native_40365b8f(0u);
    return ret;
}

/* 4036e9fe..4036eb15. E5 Bulk OUT ISR callback; posts 0x1410e (chunk) or 0x1410d (done). */
void gm5_usb_isr_e5_e5_rx_cb(void)
{
    if (HALF(0x702ff36cu)!=5u) return;
    u8 st=gm5_usb_isr_e5_e5_rx();
    struct usb_event_msg *ring=(struct usb_event_msg *)PTR(0x702ff4e4u);
    if (st==2u) {
        gm5_native_40365e66(1u);
        u16 idx=HALF(0x702ff584u);
        ring[idx].halfword0=0u;
        ring[idx].halfword2=0u;
        ring[idx].event=USB_EV_BASE+0x10eu;
        ring[idx].flags=4u;
        ring[idx].payload=0u;
        (void)gm5_native_7be02390((s16)USB_QUEUE_ID,&ring[idx]);
        HALF(0x702ff584u)=(u16)(HALF(0x702ff584u)+1u);
        return;
    }
    u32 total=WORD(0x702fe8bcu);
    if (total>WORD(0x702fe8c0u) || total==0u) return;
    gm5_native_40365e66(1u);
    u16 idx=HALF(0x702ff584u);
    ring[idx].halfword0=0u;
    ring[idx].halfword2=0u;
    ring[idx].event=USB_EV_BASE+0x10du;
    ring[idx].flags=4u;
    ring[idx].payload=0u;
    (void)gm5_native_7be02390((s16)USB_QUEUE_ID,&ring[idx]);
    HALF(0x702ff584u)=(u16)(HALF(0x702ff584u)+1u);
}

/* 4036ebd1..4036ec3a. E5 CSW builder and transmitter. */
u8 gm5_usb_isr_e5_e5_status(void)
{
    void *csw=PTR(0x702fe964u);
    gm5_native_40366dd6(WORD(0x702fe778u),0u,csw,(u8)HALF(0x702ff4d4u));
    u8 ok=gm5_native_40366a27(csw);
    if (ok==1u) {
        u8 mode=BYTE(0x702fe75au);
        HALF(0x702fe750u)=0u;
        HALF(0x702ff36cu)=0u;
        if (mode==2u || mode==4u) gm5_native_403630fd();
    } else {
        ok=0u;
        HALF(0x702ff588u)=HALF(0x702fe74eu);
        HALF(0x702fe74eu)=9u;
    }
    return ok;
}

/* 4036ec3a..4036ec8d. E5 read completion (event 0x1410c / 0x1510c). */
void gm5_usb_isr_e5_e5_read_done(void)
{
    if (gm5_usb_isr_e5_e5_status()==0u) {
        HALF(0x702fe74eu)=HALF(0x702ff588u);
        (void)gm5_native_403761d9(USB_QUEUE_ID,USB_QUEUE_ID,USB_MODULE_ID,
            PTR(0x702fdc8cu),USB_EV_BASE+0x008u,4u,0u);
    }
    if (gm5_native_4036f607()==1u) gm5_native_4036f5c7(3u,2u);
    gm5_native_40365e2f(0u);
}

/* 4036eda7..4036ee69. E5 pool-4 USBMNT producer (stores 0x702ff4ac, broadcasts reason 18). */
u8 gm5_usb_isr_e5_e5_producer(void)
{
    HALF(0x7bfb0330u)=HALF(0x702ffcf2u);
    void **slot=(void **)PTR(0x702ff4acu);
    s32 rc=gm5_native_7be04033(4u,slot);
    if (rc!=0) {
        if (rc==-50) (void)gm5_native_7be05b12(4u,*slot);
        if (gm5_native_7be04033(4u,slot)!=0) {
            HALF(0x702ff4d4u)=0u;
            return 0u;
        }
    }
    u8 *msg=(u8 *)*slot;
    gm5_native_7bc79020(msg,0u,248u);
    gm5_native_7bc79096(msg,(const char *)PTR(0x4061e48cu));
    msg[8]=(u8)HALF(0x702fdc8au);
    *(u16 *)(msg+10)=0u;
    msg[12]=0u;
    HALF(0x702ff588u)=HALF(0x702fe74eu);
    BYTE(0x702ff58au)=2u;
    WORD(0x702fe8c0u)=0u;
    WORD(0x702fe8bcu)=0u;
    WORD(0x702ff4b0u)=WORD(0x70a841a4u);
    HALF(0x702fe750u)=4u;
    gm5_native_40362ee2(18u,WORD(0x702ff4acu));
    return 1u;
}

/* 4036ec8d..4036eda7. E5 write completion (event 0x1410d / 0x1510d). */
void gm5_usb_isr_e5_e5_write_done(void)
{
    if (HALF(0x702ff4d4u)==0u) {
        if (gm5_usb_isr_e5_e5_status()==0u) {
            HALF(0x702fe74eu)=HALF(0x702ff588u);
            (void)gm5_native_403761d9(USB_QUEUE_ID,USB_QUEUE_ID,USB_MODULE_ID,
                PTR(0x702fdc8cu),USB_EV_BASE+0x008u,4u,0u);
        }
        HALF(0x702ff4d4u)=1u;
    } else if (HALF(0x702fdc8au)==61u) {
        if (gm5_native_4036f607()==1u) {
            if (gm5_usb_isr_e5_e5_status()==0u) {
                HALF(0x702fe74eu)=HALF(0x702ff588u);
                (void)gm5_native_403761d9(USB_QUEUE_ID,USB_QUEUE_ID,USB_MODULE_ID,
                    PTR(0x702fdc8cu),USB_EV_BASE+0x008u,0u,0u);
            }
            HALF(0x702ff4d4u)=1u;
        } else {
            if (gm5_usb_isr_e5_e5_producer()!=0u) return;
            if (gm5_usb_isr_e5_e5_status()==0u) {
                HALF(0x702fe74eu)=HALF(0x702ff588u);
                (void)gm5_native_403761d9(USB_QUEUE_ID,USB_QUEUE_ID,USB_MODULE_ID,
                    PTR(0x702fdc8cu),USB_EV_BASE+0x008u,4u,0u);
            }
            HALF(0x702ff4d4u)=1u;
        }
    } else {
        if (gm5_usb_isr_e5_e5_status()==0u) {
            HALF(0x702fe74eu)=HALF(0x702ff588u);
            (void)gm5_native_403761d9(USB_QUEUE_ID,USB_QUEUE_ID,USB_MODULE_ID,
                PTR(0x702fdc8cu),USB_EV_BASE+0x008u,4u,0u);
        }
    }
    gm5_native_40365e2f(0u);
}

/* 4036ee69..4036ee9c. E5 deferred-reply consumer: frees pool-4 message, sends CSW. */
void gm5_usb_isr_e5_e5_reply_done(u32 msg_ptr)
{
    u8 *msg=(u8 *)PTR(msg_ptr);
    if (HALF(0x702fe750u)==4u) HALF(0x702fe750u)=0u;
    HALF(0x702ff4d4u)=(msg[123]==0u)?1u:0u;
    (void)gm5_native_7be05b12(4u,msg);
    gm5_usb_isr_e5_e5_read_done();
}

/* 4036352f..40363689. USB DMA channel completion ISR; posts 0x14109/0x1410a/0x1410f. */
void gm5_usb_isr_e5_dma_isr_cb(void)
{
    u32 dma_info[8];
    gm5_native_7bc81c02(BYTE(0x702fdb93u),dma_info);
    u32 xferred=dma_info[2];
    u8 mode=BYTE(0x702fe755u);
    u32 expected;
    if (mode==1u) {
        expected=WORD(0x702ff4bcu)*WORD(0x702ff364u);
    } else if (mode==3u) {
        u32 mps1=gm5_native_40366372(2u);
        u32 mps2=gm5_native_40366372(2u);
        expected=(WORD(0x702fddb0u)/mps1)*mps2;
    } else {
        return;
    }
    if (xferred!=expected) return;
    mode=BYTE(0x702fe755u);
    if (mode==1u) {
        if (HALF(0x702ff36cu)==1u) {
            gm5_native_40365e66(1u);
            gm5_native_40365b41(31u);
            gm5_native_40366597(1u);
            HALF(0x702ff586u)=1u;
            struct usb_event_msg *m=(struct usb_event_msg *)PTR(0x702ffac8u);
            m->halfword0=0u;m->halfword2=0u;
            m->event=USB_EV_BASE+0x109u;
            m->payload=0u;m->flags=0u;
            (void)gm5_native_7be02390((s16)USB_QUEUE_ID,m);
        } else {
            gm5_native_40365e66(1u);
            gm5_native_40366597(1u);
            HALF(0x702ff586u)=1u;
            HALF(0x702ff386u)=0u;
            struct usb_event_msg *m=(struct usb_event_msg *)PTR(0x702ffad8u);
            m->halfword0=0u;m->halfword2=0u;
            m->event=USB_EV_BASE+0x10au;
            m->payload=0u;m->flags=0u;
            (void)gm5_native_7be02390((s16)USB_QUEUE_ID,m);
        }
    } else if (mode==3u && HALF(0x702fe750u)==93u) {
        gm5_native_40365e66(1u);
        gm5_native_40365b41(31u);
        gm5_native_40366597(1u);
        WORD(0x702fe8d4u)+=xferred;
        struct usb_event_msg *m=(struct usb_event_msg *)PTR(0x702ffac8u);
        m->halfword0=0u;m->halfword2=0u;
        m->event=USB_EV_BASE+0x10fu;
        m->payload=0u;m->flags=0u;
        (void)gm5_native_7be02390((s16)USB_QUEUE_ID,m);
    }
}

/* 40363339..4036352f. Hardware USB controller ISR (reads/acks 0x9c007402, dispatches
 * bus reset, CBW IRQ gate, active Bulk/E5 callbacks, or posts event 2 to USB task).
 */
void gm5_usb_isr_e5_usb_isr_core(void)
{
    u16 raw_st=HALF(0x9c007402u);
    u32 high=raw_st&0xf000u;
    u32 low=raw_st&0x001fu;
    HALF(0x9c007402u)=raw_st;
    if ((high&0x8000u)!=0u) {
        gm5_native_40362f6c();
        high&=~0x8000u;
    }
    u32 status_word=(high<<16)|low;
    if (HALF(0x702ff584u)>=9u) HALF(0x702ff584u)=0u;
    u32 ep1_bit=low&2u;
    if (ep1_bit==2u) {
        u16 ep1_st=gm5_native_40365dfa(1u);
        u16 rx_len=gm5_native_40365bc8(1u);
        if (BYTE(0x702fe755u)==3u) {
            if (rx_len!=0u) {
                gm5_native_4036411b();
                if ((low&8u)!=8u) return;
            } else if ((ep1_st&3u)!=0u) {
                gm5_native_40365e09(1u,0u);
                if (ep1_st!=0u) {
                    gm5_native_4036411b();
                    if ((low&8u)!=8u) return;
                }
            }
        } else if ((ep1_st&3u)!=0u) {
            s32 mps=(s32)gm5_native_40366372(1u);
            s32 rem1=(s32)rx_len%mps;
            if (rem1==31 || ((s32)rx_len%(s32)gm5_native_40366372(1u))==32)
                gm5_native_40365e66(1u);
        }
    }
    u16 st=HALF(0x702ff36cu);
    if ((st==1u && (low&4u)==4u) || (st==2u && ep1_bit==2u) || (st==3u && (low&4u)==4u)) {
        gm5_native_40369298(status_word);
        return;
    }
    if (HALF(0x702fe750u)==93u && (low&4u)==4u) {
        gm5_native_40363f8f(1u,PTR(0x702fdda8u));
        if ((low&8u)!=8u) return;
    } else if (st==4u && (low&4u)==4u) {
        gm5_usb_isr_e5_e5_tx_cb();
        return;
    } else if (st==5u && ep1_bit==2u) {
        gm5_usb_isr_e5_e5_rx_cb();
        return;
    }
    if (BYTE(0x702fe755u)==3u && (low&8u)==8u) {
        gm5_native_403642bb();
        return;
    }
    u8 mode=BYTE(0x702fe755u);
    if ((mode==1u || mode==3u || mode==2u) && status_word==0u) return;
    if (HALF(0x702fe750u)==94u && (low&4u)==4u) return;
    if (BYTE(0x702fe755u)==3u && (low&6u)!=0u) return;
    struct usb_event_msg *ring=(struct usb_event_msg *)PTR(0x702ff4e4u);
    u16 idx=HALF(0x702ff584u);
    ring[idx].halfword0=0u;
    ring[idx].halfword2=0u;
    ring[idx].event=2u;
    ring[idx].flags=0u;
    ring[idx].payload=status_word;
    (void)gm5_native_7be02390((s16)USB_QUEUE_ID,&ring[idx]);
    HALF(0x702ff584u)=(u16)(HALF(0x702ff584u)+1u);
}

/* 403632dd..40363339. Top-level MN103 USB IRQ entry (called from program2 vector). */
void gm5_usb_isr_e5_usb_irq_dispatch(void)
{
    if (BYTE(0x702ff837u)!=0u) {
        u16 st=HALF(0x9c007402u);
        if ((st&4u)==4u) {
            HALF(0x9c007402u)=4u;
            gm5_usb_isr_e5_dma_isr_cb();
        }
        if ((st&1u)!=1u && (st&8u)!=8u) return;
    }
    u8 mode=BYTE(0x702fe755u);
    if (mode==3u || mode==2u || mode==1u || mode==4u)
        gm5_usb_isr_e5_usb_isr_core();
    else
        HALF(0x9c007402u)=HALF(0x9c007402u);
}

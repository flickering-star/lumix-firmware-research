/* Complete original GX9 ARM/Thumb Class-3 lens-bridge & lens-firmware state
 * machine (program.plaintext.bin: 0406c7b8..0406cd90 & 0406dcc4..0406de50),
 * mailbox reply posters (040eb318/040eb440/040eb4a2 -> queues 0xc1/0x76/0x59),
 * and postboot5.plaintext.bin USB tasks 0x6b/0x6c, queue 0x76 return receiver,
 * pool-0x28 buffer release, final USB reply framing, and Bulk IN submission
 * (054036e0..0540374a, 053f7958..053f7e64, 053fbf64..053fc344).
 * Syntax compilation only; no execution or physical hardware parity claim.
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

typedef void (*gx9_void_fn)(void);
typedef void (*gx9_fmt_fn)(u8 *msg,void *desc);
typedef void *(*gx9_sub_prep_fn)(u8 *msg,u8 *sub_payload);

struct gx9_c3_sub_entry {
    u16 sub_code;
    u16 pad;
    u32 prep_fn;
    u32 fmt_fn;
};
struct gx9_c3_fwupd_req {
    u8 kind;
    u8 pad[3];
    u32 image_ptr;
    u32 image_bytes;
    u32 pct_min;
    u32 pct_max;
};
struct gx9_mbx_envelope {
    u32 tag;
    u32 sender;
    u32 event;
    u32 payload;
    u32 flags;
};
struct gx9_usb_cmd_msg {
    u8 kind;
    u8 pad1;
    u8 code;
    u8 pad3;
    u32 param;
};
struct gx9_usb_xfer_desc {
    u32 buffer;
    u32 length;
    u32 field8;
    u8 flag12;
    u8 pad[3];
    u32 field16;
};
_Static_assert(sizeof(struct gx9_c3_sub_entry)==12u,"GX9 0x0e07 entry size");
_Static_assert(sizeof(struct gx9_mbx_envelope)==20u,"GX9 mailbox envelope size");
_Static_assert(sizeof(struct gx9_usb_cmd_msg)==8u,"GX9 mbx 0x77 command size");

/* Native program.plaintext.bin externs. */
extern u8 gx9_native_04063398(void); /* lens ready / attached check */
extern void gx9_native_040a2464(u32 a,u32 b);
extern u8 gx9_native_040a24ea(u32 a);
extern void gx9_native_040bf3e0(u8 *req_payload,u8 *reply_payload,u16 *len_field);
extern u32 gx9_native_040e8618(void); /* in-ISR check */
extern s32 gx9_native_040e8fac(u32 mbx_id,void *msg); /* isnd_mbx */
extern s32 gx9_native_0411c760(u32 op_id,gx9_void_fn ok_cb,gx9_void_fn err_cb);
extern void gx9_native_0417351c(u32 err_code); /* diagnostic log */
extern u32 gx9_native_041b1b4c(void); /* irq lock */
extern void gx9_native_041b1b58(u32 saved); /* irq unlock */
extern void gx9_native_041b1cb0(void *dst,const void *src,u32 bytes); /* memcpy */
extern void gx9_native_041b4cb4(void *dst,u32 bytes); /* bzero */
extern s32 gx9_native_041d4de4(u32 mbx_id,void *msg); /* snd_mbx */
extern s32 gx9_native_04326ab4(const void *a,const void *b); /* strcmp */
extern void gx9_native_047f3978(u8 pct); /* fwupd progress report */

/* Native postboot1/postboot5 externs. */
extern s32 gx9_native_048b08c4(u32 mbx_id,void *msg); /* postboot5 snd_mbx */
extern s32 gx9_native_048b0908(u32 mbx_id,void **msg_out); /* postboot5 rcv_mbx */
extern s32 gx9_native_048b0924(u32 pool_id,void *ptr); /* postboot5 rel_mpf */
extern void gx9_native_053ea848(void *dst,const void *src,u32 bytes); /* memcpy */
extern void gx9_native_053ea84c(void *dst,const void *src,u32 bytes); /* memcpy alt */
extern void gx9_native_053f77b6(void);
extern void gx9_native_053f77e0(u32 v);
extern void gx9_native_053f7ada(void *env);
extern void gx9_native_053f7b4c(u32 state);
extern void gx9_native_053f7baa(void *buf,u32 len);
extern void gx9_native_053f7c24(void);
extern void gx9_native_053f7c48(void);
extern void gx9_native_053f7f18(void *env);
extern void gx9_native_053f83c8(void *env);
extern void gx9_native_053f8516(void *env);
extern void gx9_native_053f89f2(void *env);
extern void gx9_native_053f8d56(void *env);
extern void gx9_native_053f8fc8(void);
extern u32 gx9_native_053f8fe6(void); /* current USB mode 0..9 */
extern void gx9_native_053f9006(void);
extern void gx9_native_053f9036(void);
extern u32 gx9_native_053f9052(void);
extern void gx9_native_053f90b0(void);
extern u32 gx9_native_053f9e8c(void);
extern void gx9_native_053f9eae(void);
extern void gx9_native_053fa58c(void *out_buf,u32 type,u32 zero,u8 marker,u16 len,const void *src);
extern void gx9_native_053fa648(void *out_buf,u8 status);
extern u32 gx9_native_053fbf22(u8 head_byte);
extern void gx9_native_053fbf7c(void **buf_out,u32 *len_out);
extern void gx9_native_053fbf9a(void *payload);
extern void gx9_native_053fbfb8(void *payload);
extern u32 gx9_native_053fbfe4(void *dst,u32 cap,u32 *len_out);
extern void gx9_native_053fc0d0(void *out_buf,u32 tag,u32 residue,u8 status);
extern void gx9_native_053fde64(void);
extern void gx9_native_053fde80(void);
extern void gx9_native_053fde9c(void);
extern void gx9_native_05401182(void);
extern void gx9_native_054011ac(void *msg);
extern void gx9_native_0540120a(void);

/* Forward declarations within this module. */
void gx9_c3_c0c2_ok_cb(void);
void gx9_c3_c0c2_err_cb(void);
void gx9_c3_b4_ok_cb(void);
void gx9_c3_b4_err_cb(void);
void gx9_c3_fwupd_ok_cb(void);
void gx9_c3_fwupd_err_cb(void);
void gx9_c3_fwupd_prog(u32 done_bytes);
void gx9_c3_reply_fmt1(u8 *msg,void *desc);
void gx9_c3_reply_fmt2(u8 *msg,void *desc);
void *gx9_c3_setup(u8 *msg);
void gx9_c3_reply_invoke(u8 *msg,void *desc);
s32 gx9_mbx_post_c1(u32 event,u32 flag,void *payload);
s32 gx9_mbx_post_76(u32 event,u32 flag,void *payload);
s32 gx9_mbx_post_59(u32 event,u32 flag,void *payload);
u32 gx9_usb_post_mbx77(u8 code,void *param);
u32 gx9_usb_submit_bulk_in(void *buf,u32 len);
void gx9_usb_reply_e5_done(u8 *msg);
void gx9_usb_reply_main_done(u8 *msg);
void gx9_usb_reply_28_2b_ack(void);
void gx9_usb_reply_b4_or_main(u8 *msg);
void gx9_usb_reply_c0c2_done(u8 *msg);
u32 gx9_usb_reply_is_e5_mode(void);
void gx9_usb_reply_get_buf(void **buf_out,u32 *len_out);
u32 gx9_usb_return_dispatch(const struct gx9_mbx_envelope *env);
void gx9_usb_mbx_dispatch_6c(void *env);
void gx9_usb_mbx_dispatch_2c(void *env);
void gx9_usb_task_init(void);

/* ===== Cluster A & B: program.plaintext.bin Class-3 state machine & formatters ===== */

/* 0406c7b8..0406c812. Posts Class-3 completion: 0->0x2c40f (mbx 0x59), 2->0x2c410 / 3->0x2c411 (mbx 0x76). */
void gx9_c3_send_reply(u32 mode)
{
    if (mode==0u) {
        if (gx9_mbx_post_59(0x0002c40fu,1u,PTR(0x05ece2a0u))!=0)
            gx9_native_0417351c(0x1235u);
    } else if (mode==2u) {
        if (gx9_mbx_post_76(0x0002c410u,1u,PTR(WORD(0x05ece2a8u)))!=0)
            gx9_native_0417351c(0x122cu);
    } else if (mode==3u) {
        if (gx9_mbx_post_76(0x0002c411u,1u,PTR(WORD(0x05ece2a8u)))!=0)
            gx9_native_0417351c(0x122du);
    }
}

/* 0406c812..0406c82e. Sets msg[0x7a]: ok==0 -> 0x05; ok!=0 -> (msg[8]==0xc2 ? 0xc3 : 0xc1). */
void gx9_c3_marker(u32 ok)
{
    u8 *msg=(u8 *)(uintptr_t)WORD(0x05ece2a8u);
    if (ok==0u) msg[0x7a]=0x05u;
    else msg[0x7a]=(msg[8]==0xc2u)?0xc3u:0xc1u;
}

/* 0406c82e..0406c8ac. Entry for B4 (mode 2 -> phase 6) and C0/C2 (mode 3 -> phase 9). */
void gx9_c3_request(u32 mode,u8 *msg)
{
    if (msg==NULL) { gx9_native_0417351c(0x1230u); return; }
    WORD(0x05ece2a8u)=(u32)(uintptr_t)msg;
    if (gx9_native_04063398()==0u) {
        gx9_native_0417351c(0x5201u);
    } else if (WORD(0x05ece2a4u)!=0u) {
        gx9_native_0417351c(0x122fu);
    } else {
        WORD(0x05ece298u)=0u;
        if (mode==2u || mode==3u) {
            void *desc=gx9_c3_setup((u8 *)(uintptr_t)WORD(0x05ece2a8u));
            if (desc!=NULL) {
                WORD(0x05ece2a4u)=(mode==2u)?6u:9u;
                WORD(0x05ece298u)=WORD(0x0621a374u);
                return;
            }
            gx9_c3_marker(1u);
            gx9_c3_send_reply(mode);
            return;
        }
        gx9_native_0417351c(0x122eu);
    }
    if (mode==2u || mode==3u) {
        gx9_c3_marker(0u);
        gx9_c3_send_reply(mode);
    }
}

/* 0406c8ac..0406c902. Entry for lens firmware update (kind 2/3/4 -> phase 1). */
void gx9_c3_fwupd_start(struct gx9_c3_fwupd_req *req)
{
    if (req==NULL) { gx9_native_0417351c(0x1234u); return; }
    WORD(0x05ece29cu)=(u32)(uintptr_t)req;
    if (gx9_native_04063398()==0u) {
        gx9_native_0417351c(0x1233u);
    } else if (WORD(0x05ece2a4u)!=0u) {
        gx9_native_0417351c(0x1232u);
    } else {
        u8 k=req->kind;
        if (k==2u || k==3u || k==4u) {
            WORD(0x05ece2a4u)=1u;
            return;
        }
        gx9_native_0417351c(0x1231u);
    }
    WORD(0x05ece2a0u)=1u;
    gx9_c3_send_reply(0u);
}

/* 0406c902..0406c974. Entry for B0 local lens pairs: (08,02)->4, (0b,07)->12, (01,07)->14, else 16. */
void gx9_c3_b0_request(u8 *msg)
{
    if (msg==NULL) { gx9_native_0417351c(0x1238u); return; }
    WORD(0x05ece2a8u)=(u32)(uintptr_t)msg;
    if (gx9_native_04063398()==0u) { gx9_native_0417351c(0x1239u); return; }
    if (WORD(0x05ece2a4u)!=0u) { gx9_native_0417351c(0x123au); return; }
    if (msg[8]!=0xb0u) { gx9_native_0417351c(0x123bu); return; }
    msg[0x7a]=0xb1u;
    u8 grp=msg[0x0c],sub=msg[0x0d];
    if (grp==8u && sub==2u) WORD(0x05ece2a4u)=4u;
    else if (grp==0x0bu && sub==7u) WORD(0x05ece2a4u)=12u;
    else if (grp==1u && sub==7u) WORD(0x05ece2a4u)=14u;
    else WORD(0x05ece2a4u)=16u;
}

/* 0406c974..0406c992. Validates "USBMNT" prefix against embedded literal 0406cbc4. */
u32 gx9_c3_validator(const void *msg)
{
    if (msg==NULL) { gx9_native_0417351c(0x123fu); return 0u; }
    return (gx9_native_04326ab4(msg,PTR(0x0406cbc4u))==0)?1u:0u;
}

/* 0406c992..0406c9bc. C0/C2 op-0x3a success callback: phase 10 -> 11, marker ok, continuation. */
void gx9_c3_c0c2_ok_cb(void)
{
    if (WORD(0x05ece2a4u)!=10u) gx9_native_0417351c(0x1240u);
    gx9_c3_marker(1u);
    WORD(0x05ece2a4u)=11u;
    gx9_void_fn cont=(gx9_void_fn)(uintptr_t)WORD(0x05ece298u);
    if (cont!=NULL) cont();
}

/* 0406c9bc..0406c9e6. B4 op-0x3a success callback: phase 7 -> 8, marker ok, continuation. */
void gx9_c3_b4_ok_cb(void)
{
    if (WORD(0x05ece2a4u)!=7u) gx9_native_0417351c(0x1242u);
    gx9_c3_marker(1u);
    WORD(0x05ece2a4u)=8u;
    gx9_void_fn cont=(gx9_void_fn)(uintptr_t)WORD(0x05ece298u);
    if (cont!=NULL) cont();
}

/* 0406c9e6..0406ca06. Lens firmware update op-0x38 success callback: status=0, phase 2 -> 3. */
void gx9_c3_fwupd_ok_cb(void)
{
    if (WORD(0x05ece2a4u)!=2u) gx9_native_0417351c(0x1244u);
    WORD(0x05ece2a0u)=0u;
    WORD(0x05ece2a4u)=3u;
}

/* 0406ca06..0406ca5e. Computes lens firmware update percentage and notifies 047f3978. */
void gx9_c3_fwupd_prog(u32 done_bytes)
{
    struct gx9_c3_fwupd_req *req=(struct gx9_c3_fwupd_req *)(uintptr_t)WORD(0x05ece29cu);
    if (req->pct_min>=req->pct_max) { gx9_native_0417351c(0x1237u); return; }
    u32 ph=WORD(0x05ece2a4u);
    u32 pct=req->pct_min;
    if (ph==1u) {
        WORD(0x05ece294u)=pct;
    } else if (ph==2u) {
        u32 step=req->image_bytes/(req->pct_max-req->pct_min);
        pct=req->pct_min+(done_bytes/step);
        if (pct>req->pct_max) pct=req->pct_max;
        if (WORD(0x05ece294u)==pct) return;
        WORD(0x05ece294u)=pct;
    } else if (ph==3u) {
        pct=req->pct_max;
    } else {
        gx9_native_0417351c(0x1236u);
        return;
    }
    gx9_native_047f3978((u8)pct);
}

/* 0406ca5e..0406cc38. Main 17-phase Class-3 state machine (TBB at 0406ca98). */
void gx9_c3_machine(void)
{
    u32 ph=WORD(0x05ece2a4u);
    u32 cnt=WORD(0x05ece290u);
    u8 *msg=(u8 *)(uintptr_t)WORD(0x05ece2a8u);
    if (ph>=17u) return;
    switch (ph) {
    case 1u: {
        struct gx9_c3_fwupd_req *req=(struct gx9_c3_fwupd_req *)(uintptr_t)WORD(0x05ece29cu);
        u8 k=req->kind;
        if (k==2u || k==3u || k==4u) BYTE(0x06350935u)=k;
        WORD(0x0635090cu)=req->image_ptr;
        WORD(0x06350910u)=req->image_bytes;
        gx9_c3_fwupd_prog(0u);
        s32 rc=gx9_native_0411c760(0x38u,&gx9_c3_fwupd_ok_cb,&gx9_c3_fwupd_err_cb);
        WORD(0x05ece2a4u)=2u;
        if (rc==1) gx9_c3_fwupd_err_cb();
        break;
    }
    case 4u:
        HALF(0x06350c7cu)=*(u16 *)(msg+0x0eu);
        HALF(0x06350c7eu)=*(u16 *)(msg+0x10u);
        gx9_native_040a2464(2u,1u);
        msg[0x7b]=8u;msg[0x7c]=2u;
        *(u16 *)(msg+0x0au)=6u;
        WORD(0x05ece2a4u)=5u;
        break;
    case 6u: {
        WORD(0x05ece290u)=0u;
        WORD(0x0621a358u)=5u;
        s32 rc=gx9_native_0411c760(0x3au,&gx9_c3_b4_ok_cb,&gx9_c3_b4_err_cb);
        WORD(0x05ece2a4u)=7u;
        if (rc==1) gx9_c3_b4_err_cb();
        break;
    }
    case 7u: {
        u16 lim=HALF(0x03f189b6u);
        if (cnt<lim) {
            WORD(0x05ece290u)=cnt+1u;
            if (cnt+1u==lim) gx9_native_0417351c(0x123du);
        }
        break;
    }
    case 9u: {
        WORD(0x05ece290u)=0u;
        WORD(0x0621a358u)=5u;
        s32 rc=gx9_native_0411c760(0x3au,&gx9_c3_c0c2_ok_cb,&gx9_c3_c0c2_err_cb);
        WORD(0x05ece2a4u)=10u;
        if (rc==1) gx9_c3_c0c2_err_cb();
        break;
    }
    case 10u: {
        u16 lim=HALF(0x03f189b6u);
        if (cnt<lim) {
            WORD(0x05ece290u)=cnt+1u;
            if (cnt+1u==lim) gx9_native_0417351c(0x123eu);
        }
        break;
    }
    case 12u: {
        u16 st=(gx9_native_040a24ea(2u)!=0u)?1u:15u;
        msg[0x7b]=0x0bu;msg[0x7c]=7u;
        msg[0x7d]=(u8)st;msg[0x7e]=(u8)(st>>8);
        msg[0x7f]=BYTE(0x06350c80u);
        msg[0x80]=BYTE(0x06350c81u);
        *(u16 *)(msg+0x0au)=6u;
        WORD(0x05ece2a4u)=13u;
        break;
    }
    case 14u:
        msg[0x7b]=1u;msg[0x7c]=7u;
        msg[0x7d]=BYTE(0x06350848u);
        msg[0x7e]=BYTE(0x0635084au);
        msg[0x7f]=BYTE(0x063501aeu);
        msg[0x80]=BYTE(0x063501afu);
        *(u16 *)(msg+0x0au)=6u;
        WORD(0x05ece2a4u)=15u;
        break;
    case 16u:
        gx9_native_040bf3e0(msg+0x0cu,msg+0x7bu,(u16 *)(msg+0x0au));
        WORD(0x05ece2a4u)=17u;
        break;
    default: break;
    }
}

/* 0406cc38..0406ccb2. Post-step completion dispatcher (TBB at 0406cc4e). */
void gx9_c3_post_step(void)
{
    u32 ph=WORD(0x05ece2a4u);
    u8 *msg=(u8 *)(uintptr_t)WORD(0x05ece2a8u);
    if (ph>=18u) return;
    if (ph==2u) {
        struct gx9_c3_fwupd_req *req=(struct gx9_c3_fwupd_req *)(uintptr_t)WORD(0x05ece29cu);
        u32 rem=WORD(0x06350910u);
        gx9_c3_fwupd_prog((rem<req->image_bytes)?(req->image_bytes-rem):0u);
        return;
    }
    if (ph==3u) {
        gx9_c3_fwupd_prog(0u);
        gx9_c3_send_reply(0u);
    } else if (ph==8u) {
        gx9_c3_reply_invoke(msg,PTR(0x0621a358u));
        gx9_c3_send_reply(2u);
    } else if (ph==11u) {
        gx9_c3_reply_invoke(msg,PTR(0x0621a358u));
        gx9_c3_send_reply(3u);
    } else if (ph==5u || ph==13u || ph==15u || ph==17u) {
        if (gx9_mbx_post_c1(0x0002c20au,1u,msg)!=0)
            gx9_native_0417351c(0x123cu);
    } else {
        return;
    }
    WORD(0x05ece2a4u)=0u;
}

/* 0406ccb2..0406ccda. Returns 1 when idle or in non-blocking B0 phase (0,4,5,12..15). */
u32 gx9_c3_query_ready(void)
{
    u32 ph=WORD(0x05ece2a4u);
    return (ph==0u || ph==4u || ph==5u || ph==12u || ph==13u || ph==14u || ph==15u)?1u:0u;
}

/* 0406ccda..0406cd1c. Aborts active fwupd (1..3), B4 (6..8) or C0/C2 (9..11) (TBB 0406ccea). */
void gx9_c3_abort(void)
{
    u32 ph=WORD(0x05ece2a4u);
    if (ph>=12u) return;
    if (ph>=1u && ph<=3u) {
        WORD(0x05ece2a0u)=1u;
        gx9_c3_send_reply(0u);
    } else if (ph>=6u && ph<=8u) {
        gx9_c3_marker(0u);
        gx9_c3_send_reply(2u);
    } else if (ph>=9u) {
        gx9_c3_marker(0u);
        gx9_c3_send_reply(3u);
    } else {
        return;
    }
    WORD(0x05ece2a4u)=0u;
}

/* 0406cd1c..0406cd34. Returns 1 during lens firmware update phases 1..3. */
u32 gx9_c3_is_fwupd(void)
{
    u32 ph=WORD(0x05ece2a4u);
    return (ph==1u || ph==2u || ph==3u)?1u:0u;
}

/* 0406cd34..0406cd52. C0/C2 op-0x3a error callback: phase 10 -> 11, marker 0x05. */
void gx9_c3_c0c2_err_cb(void)
{
    if (WORD(0x05ece2a4u)!=10u) gx9_native_0417351c(0x1241u);
    gx9_c3_marker(0u);
    WORD(0x05ece2a4u)=11u;
}

/* 0406cd52..0406cd70. B4 op-0x3a error callback: phase 7 -> 8, marker 0x05. */
void gx9_c3_b4_err_cb(void)
{
    if (WORD(0x05ece2a4u)!=7u) gx9_native_0417351c(0x1243u);
    gx9_c3_marker(0u);
    WORD(0x05ece2a4u)=8u;
}

/* 0406cd70..0406cd90. Lens firmware update op-0x38 error callback: status=1, phase 2 -> 3. */
void gx9_c3_fwupd_err_cb(void)
{
    if (WORD(0x05ece2a4u)!=2u) gx9_native_0417351c(0x1245u);
    WORD(0x05ece2a0u)=1u;
    WORD(0x05ece2a4u)=3u;
}

/* 0406dcc4..0406dd1a. Packs USB msg+0x0c into lens-serial descriptor 0621a358. */
void gx9_c3_pack_frame(u8 *msg,u16 serial_cmd,u8 frame_len)
{
    HALF(0x05ecb460u)=0u;
    gx9_native_041b4cb4(PTR(0x0621a358u),0x28u);
    BYTE(0x0621a380u)=msg[8];
    gx9_native_041b1cb0(PTR(0x0621a381u),msg+0x0cu,(u32)(u8)(frame_len-1u));
    HALF(0x0621a35cu)=serial_cmd;
    HALF(0x0621a35eu)=frame_len;
    HALF(0x0621a36au)=frame_len;
    WORD(0x0621a36cu)=0x0621a380u;
    HALF(0x05ecb460u)=(serial_cmd==0xf1d3u)?2u:31u;
    WORD(0x0621a360u)=0x05ecb460u;
    WORD(0x0621a364u)=0x0621a380u;
}

/* 0406dd1a..0406dd4a. Reply formatter for 0x0e03/0x0e04: up to 45 bytes + marker 0xc3. */
void gx9_c3_reply_fmt1(u8 *msg,void *desc)
{
    if (msg==NULL || desc==NULL) return;
    u16 n=HALF(0x05ecb460u);
    if (n>0x2du) n=0x2du;
    *(u16 *)(msg+0x0au)=(u16)(n-1u);
    gx9_native_041b1cb0(msg+0x7bu,PTR(0x0621a381u),n);
    msg[0x7a]=0xc3u;
}

/* 0406dd4a..0406ddba. Default reply formatter: inline (<90 B) or 0xffff + ptr + len (>=90 B). */
void gx9_c3_reply_fmt2(u8 *msg,void *desc)
{
    if (msg==NULL || desc==NULL) return;
    u16 payload_len=(u16)(HALF(0x05ecb460u)-1u);
    u8 *dst=msg+0x7bu;
    if (payload_len<0x5au) {
        *(u16 *)(msg+0x0au)=payload_len;
        gx9_native_041b1cb0(dst,PTR(0x0621a381u),payload_len);
    } else {
        u32 buf_addr=*(u32 *)((u8 *)desc+0x0cu);
        u32 len_word=payload_len;
        dst[0]=0xffu;dst[1]=0xffu;
        *(u16 *)(msg+0x0au)=0x0eu;
        gx9_native_041b1cb0(dst+2,&buf_addr,4u);
        gx9_native_041b1cb0(dst+6,&len_word,4u);
        u8 *buf=(u8 *)(uintptr_t)buf_addr;
        for (u16 i=0u;i<payload_len;i++) buf[i]=buf[i+1u];
    }
    msg[0x7a]=0xc3u;
}

/* 0406ddba..0406de44. Dispatches u16_le(msg+0x0c): 0x0e03, 0x0e04, 0x0e07 sub-table, or default. */
void *gx9_c3_setup(u8 *msg)
{
    WORD(0x05ecb464u)=0u;
    u16 cmd=(u16)((u16)msg[0x0c]|((u16)msg[0x0d]<<8));
    if (cmd==0x0e03u) {
        gx9_c3_pack_frame(msg,0xf1d3u,0x0bu);
        WORD(0x05ecb464u)=(u32)(uintptr_t)&gx9_c3_reply_fmt1;
        return PTR(0x0621a358u);
    }
    if (cmd==0x0e04u) {
        u8 extra=(u8)((msg[0x12]&0x7fu)<<1);
        if (extra>0x27u) extra=0x27u;
        gx9_c3_pack_frame(msg,0xf1d3u,(u8)(extra+0x0bu));
        WORD(0x05ecb464u)=(u32)(uintptr_t)&gx9_c3_reply_fmt1;
        return PTR(0x0621a358u);
    }
    if (cmd==0x0e07u) {
        u16 sub=(u16)((u16)msg[0x0e]|((u16)msg[0x0f]<<8));
        const struct gx9_c3_sub_entry *ent=(const struct gx9_c3_sub_entry *)PTR(0x05ecb474u);
        while (ent->sub_code!=0u) {
            if (ent->sub_code==sub) {
                gx9_sub_prep_fn prep=(gx9_sub_prep_fn)(uintptr_t)ent->prep_fn;
                void *desc=prep(msg,msg+0x10u);
                WORD(0x05ecb464u)=ent->fmt_fn;
                return desc;
            }
            ent++;
        }
        return NULL;
    }
    gx9_c3_pack_frame(msg,0xf0d2u,0x1eu);
    WORD(0x05ecb464u)=(u32)(uintptr_t)&gx9_c3_reply_fmt2;
    return PTR(0x0621a358u);
}

/* 0406de44..0406de50. Invokes stored reply-formatting continuation at 05ecb464. */
void gx9_c3_reply_invoke(u8 *msg,void *desc)
{
    gx9_fmt_fn fn=(gx9_fmt_fn)(uintptr_t)WORD(0x05ecb464u);
    if (fn!=NULL) fn(msg,desc);
}

/* ===== Cluster C: program.plaintext.bin mailbox reply posters ===== */

/* 040eb318..040eb37c. Posts 20-byte {0x5a,0x2c,event,payload,flag} to mailbox 0xc1 (128-slot ring). */
s32 gx9_mbx_post_c1(u32 event,u32 flag,void *payload)
{
    u32 saved=gx9_native_041b1b4c();
    u32 idx=WORD(0x05eccb3cu);
    WORD(0x05eccb3cu)=(idx+1u)&0x7fu;
    struct gx9_mbx_envelope *slot=((struct gx9_mbx_envelope *)PTR(0x06294314u))+idx;
    gx9_native_041b1b58(saved);
    slot->tag=0x5au;slot->sender=0x2cu;slot->event=event;
    slot->payload=(u32)(uintptr_t)payload;slot->flags=flag;
    s32 rc=(gx9_native_040e8618()!=0u)?gx9_native_040e8fac(0xc1u,slot):gx9_native_041d4de4(0xc1u,slot);
    if (rc!=0) gx9_native_0417351c(0x100fu);
    return rc;
}

/* 040eb440..040eb4a2. Posts 20-byte {0x5a,0x2c,event,payload,flag} to USB mailbox 0x76 (2-slot ring). */
s32 gx9_mbx_post_76(u32 event,u32 flag,void *payload)
{
    u32 saved=gx9_native_041b1b4c();
    u32 idx=WORD(0x05eccb48u);
    WORD(0x05eccb48u)=idx^1u;
    struct gx9_mbx_envelope *slot=((struct gx9_mbx_envelope *)PTR(0x06294ea4u))+idx;
    gx9_native_041b1b58(saved);
    slot->tag=0x5au;slot->sender=0x2cu;slot->event=event;
    slot->payload=(u32)(uintptr_t)payload;slot->flags=flag;
    s32 rc=(gx9_native_040e8618()!=0u)?gx9_native_040e8fac(0x76u,slot):gx9_native_041d4de4(0x76u,slot);
    if (rc!=0) gx9_native_0417351c(0x1012u);
    return rc;
}

/* 040eb4a2..040eb504. Posts 20-byte {0x5a,0x2c,event,payload,flag} to mailbox 0x59 (2-slot ring). */
s32 gx9_mbx_post_59(u32 event,u32 flag,void *payload)
{
    u32 saved=gx9_native_041b1b4c();
    u32 idx=WORD(0x05eccb4cu);
    WORD(0x05eccb4cu)=idx^1u;
    struct gx9_mbx_envelope *slot=((struct gx9_mbx_envelope *)PTR(0x06294eccu))+idx;
    gx9_native_041b1b58(saved);
    slot->tag=0x5au;slot->sender=0x2cu;slot->event=event;
    slot->payload=(u32)(uintptr_t)payload;slot->flags=flag;
    s32 rc=(gx9_native_040e8618()!=0u)?gx9_native_040e8fac(0x59u,slot):gx9_native_041d4de4(0x59u,slot);
    if (rc!=0) gx9_native_0417351c(0x1013u);
    return rc;
}

/* ===== Cluster D: postboot5.plaintext.bin USB tasks 0x6b/0x6c, queue 0x76 return & pool-0x28 release ===== */

/* 054036e0..05403710. Lower USB task 0x6c (stack 0x4200): blocks on mbx 0x77 ([0458ffec]). */
void gx9_usb_task_6c(void)
{
    gx9_native_05401182();
    for (;;) {
        void *msg=NULL;
        (void)gx9_native_048b0908(WORD(0x0458ffecu),&msg);
        WORD(0x089b87a4u)=(u32)(uintptr_t)msg;
        WORD(0x089b87a8u)=(u32)(uintptr_t)msg;
        if (gx9_native_053f9e8c()!=0u) {
            gx9_native_053f9eae();
            gx9_native_0540120a();
        } else {
            gx9_native_054011ac(msg);
        }
    }
}

/* 05403718..0540374a. Upper USB task 0x6b (stack 0x5e00): blocks on mbx 0x76, routes by sender. */
void gx9_usb_task_6b(void)
{
    gx9_usb_task_init();
    for (;;) {
        struct gx9_mbx_envelope *incoming=NULL;
        struct gx9_mbx_envelope copy;
        (void)gx9_native_048b0908(0x76u,(void **)&incoming);
        gx9_native_053ea848(&copy,incoming,sizeof(copy));
        if (copy.sender==WORD(0x0458fb04u))
            gx9_usb_mbx_dispatch_6c(incoming);
        else
            gx9_usb_mbx_dispatch_2c(incoming);
    }
}

/* 053f7958..053f797c. Task 0x6b startup initialization. */
void gx9_usb_task_init(void)
{
    gx9_native_053f77b6();
    gx9_native_053f8fc8();
    gx9_native_053f9006();
    gx9_native_053f90b0();
    HALF(0x089b8600u)=0u;
    HALF(0x089b8602u)=0u;
    gx9_native_053f77e0(0u);
}

/* 053f797c..053f79ca. Dispatches sender==0x6c envelopes by current USB mode (TBB 053f798e). */
void gx9_usb_mbx_dispatch_6c(void *env)
{
    u32 mode=gx9_native_053f8fe6();
    if (mode>=10u) return;
    if (mode==0u || mode==6u) gx9_native_053f8516(env);
    else if (mode==1u || mode==2u) gx9_native_053f8d56(env);
    else if (mode==4u) gx9_native_053f7f18(env);
    else if (mode==9u) {
        struct gx9_mbx_envelope tmp;
        gx9_native_053ea848(&tmp,env,sizeof(tmp));
    }
}

/* 053f79ca..053f7a0e. Dispatches camera-side envelopes (sender!=0x6c) by mode (TBB 053f79da). */
void gx9_usb_mbx_dispatch_2c(void *env)
{
    u32 mode=gx9_native_053f8fe6();
    if (mode>=10u) return;
    if (mode==0u || mode==6u) gx9_native_053f83c8(env);
    else if (mode==1u || mode==2u) gx9_native_053f89f2(env);
    else if (mode==4u) (void)gx9_usb_return_dispatch((const struct gx9_mbx_envelope *)env);
    else if (mode==9u) gx9_native_053f7ada(env);
}

/* 053f7a0e..053f7a4c. Posts 8-byte command {2,0,code,0,param} to mbx 0x77 via 10-slot ring. */
u32 gx9_usb_post_mbx77(u8 code,void *param)
{
    u16 idx=HALF(0x089b8600u);
    struct gx9_usb_cmd_msg *slot=((struct gx9_usb_cmd_msg *)PTR(0x08aa7108u))+idx;
    slot->kind=2u;slot->pad1=0u;slot->code=code;slot->pad3=0u;
    slot->param=(u32)(uintptr_t)param;
    s32 rc=gx9_native_048b08c4(WORD(0x0458ffecu),slot);
    idx=(u16)(idx+1u);
    HALF(0x089b8600u)=(idx>=10u)?0u:idx;
    return (rc==0)?1u:0u;
}

/* 053f7b8c..053f7baa. Arms Bulk IN descriptor (code 9) to lower USB task 0x6c (mbx 0x77). */
u32 gx9_usb_submit_bulk_in(void *buf,u32 len)
{
    struct gx9_usb_xfer_desc *d=(struct gx9_usb_xfer_desc *)PTR(0x08aa7290u);
    d->buffer=(u32)(uintptr_t)buf;
    d->length=len;
    d->field8=0u;d->flag12=0u;d->field16=0u;
    (void)gx9_usb_post_mbx77(9u,d);
    return 0u;
}

/* 053f7d30..053f7e64. Mode-4 USB return dispatcher for 0x2c410 (B4), 0x2c411 (C0/C2) and 0x6b048. */
u32 gx9_usb_return_dispatch(const struct gx9_mbx_envelope *env)
{
    struct gx9_mbx_envelope copy;
    gx9_native_053ea848(&copy,env,sizeof(copy));
    u32 ev=copy.event;
    void *payload=(void *)(uintptr_t)copy.payload;
    void *stage=PTR(0x1940ac00u);
    void *buf=NULL;
    u32 len=0u;
    if (ev==0x0002c410u) {
        gx9_usb_reply_b4_or_main((u8 *)payload);
        gx9_usb_reply_get_buf(&buf,&len);
        gx9_native_053ea84c(stage,buf,len);
        (void)gx9_usb_submit_bulk_in(stage,len);
    } else if (ev==0x0002c411u) {
        gx9_usb_reply_c0c2_done((u8 *)payload);
        gx9_usb_reply_get_buf(&buf,&len);
        gx9_native_053ea84c(stage,buf,len);
        (void)gx9_usb_submit_bulk_in(stage,len);
    } else if (ev==0x0006b048u) {
        gx9_usb_reply_b4_or_main((u8 *)payload);
        if (gx9_usb_reply_is_e5_mode()!=0u) {
            gx9_native_053fbf7c(&buf,&len);
            gx9_native_053ea84c(stage,buf,len);
            gx9_native_053fde64();
            gx9_native_053f7c24();
        } else {
            gx9_usb_reply_get_buf(&buf,&len);
            gx9_native_053ea84c(stage,buf,len);
            (void)gx9_usb_submit_bulk_in(stage,len);
        }
    } else if (ev==0x0006b044u) {
        HALF(0x089b8620u)=0u;
        WORD(0x089b8624u)=0u;
        if (gx9_usb_post_mbx77(2u,PTR(0x089b8620u))!=0u) gx9_native_053f9036();
    } else if (ev==0x0006b046u) {
        if (gx9_native_053f9052()!=0u) {
            HALF(0x089b8620u)=1u;
            WORD(0x089b8624u)=0u;
            if (gx9_usb_post_mbx77(2u,PTR(0x089b8620u))!=0u) gx9_native_053f9036();
        }
    } else if (ev==0x0006b00cu) {
        gx9_native_053fbf9a(payload);
    } else if (ev==0x0006b00eu) {
        gx9_native_053fbfb8(payload);
        if (gx9_native_053fbfe4(PTR(0x19402400u),0x400u,&len)!=0u)
            gx9_native_053f7baa(PTR(0x19402400u),len);
    } else if (ev==0x0001d128u) {
        gx9_native_053fde80();
        gx9_native_053f7c48();
        gx9_native_053f7b4c(8u);
    } else if (ev==0x0001d129u) {
        gx9_native_053fde9c();
        gx9_native_053f7c24();
        gx9_native_053f7b4c(0x0bu);
    } else if (ev==1u && copy.payload==2u) {
        (void)gx9_usb_post_mbx77(0x15u,(void *)(uintptr_t)copy.payload);
    }
    return 1u;
}

/* 053fbf64..053fbf7c. Returns formatted USB reply buffer 08aa7c08 and computed wire length. */
void gx9_usb_reply_get_buf(void **buf_out,u32 *len_out)
{
    u32 len=gx9_native_053fbf22(BYTE(0x08aa7c08u));
    *buf_out=PTR(0x08aa7c08u);
    *len_out=len;
}

/* 053fc14c..053fc18c. E5 deferred-reply handler: frees msg to pool 0x28 and builds CSW. */
void gx9_usb_reply_e5_done(u8 *msg)
{
    if (HALF(0x08aa7b6cu)==4u) HALF(0x08aa7b6cu)=0u;
    u16 ok=(msg[0x7b]==0u)?1u:0u;
    HALF(0x08aa81ecu)=ok;
    (void)gx9_native_048b0924(0x28u,msg);
    gx9_native_053fc0d0(PTR(0x08aa7c08u),WORD(0x08aa7b84u),0u,(u8)HALF(0x08aa81ecu));
}

/* 053fc18c..053fc284. Main/B4 reply framer by msg[0x7a] marker; frees pool 0x28 except on 0x84. */
void gx9_usb_reply_main_done(u8 *msg)
{
    if (HALF(0x08aa7b6cu)==4u) HALF(0x08aa7b6cu)=2u;
    u8 marker=msg[0x7a];
    if (marker==0x03u) {
        msg[0x7b]='D';msg[0x7c]='S';msg[0x7d]='C';msg[0x7e]='C';
        gx9_native_053fa58c(PTR(0x08aa7c08u),8u,0u,3u,4u,msg+0x7bu);
    } else if (marker==0x36u) {
        gx9_native_053fa58c(PTR(0x08aa7c08u),8u,0u,marker,*(u16 *)(msg+0x0au),msg+0x7bu);
    } else if (marker==0x79u || marker==0xb5u) {
        for (u32 i=0u;i<4u;i++) msg[0x7bu+i]=msg[0xecu+i];
        for (u32 i=0u;i<4u;i++) msg[0x7fu+i]=msg[0xf0u+i];
        gx9_native_053fa58c(PTR(0x08aa7c08u),8u,0u,marker,*(u16 *)(msg+0x0au),msg+0x7bu);
    } else if (marker==0x84u) {
        WORD(0x089b86ecu)=*(u32 *)(msg+0xecu);
        gx9_native_053fa58c(PTR(0x08aa7c08u),8u,0u,marker,*(u16 *)(msg+0x0au),msg+0x7bu);
        return;
    } else if (marker==0xb1u || marker==0xb3u) {
        gx9_native_053fa58c(PTR(0x08aa7c08u),5u,0u,marker,*(u16 *)(msg+0x0au),msg+0x7bu);
    } else if (marker==0xc9u) {
        if (*(u16 *)(msg+0x7bu)==0x0105u)
            gx9_native_053fa58c(PTR(0x08aa7c08u),5u,0u,marker,*(u16 *)(msg+0x0au),msg+0x7bu);
    } else {
        gx9_native_053fa648(PTR(0x08aa7c08u),msg[0x7b]);
    }
    (void)gx9_native_048b0924(0x28u,msg);
}

/* 053fc284..053fc2b0. Builds immediate type-8 ACK frame for opcodes 28/2B. */
void gx9_usb_reply_28_2b_ack(void)
{
    u8 zero=0u;
    gx9_native_053fa58c(PTR(0x08aa7c08u),8u,0u,1u,1u,&zero);
}

/* 053fc2b0..053fc2f8. Routes B4 / main / E5 return messages; releases pool 0x28 on 28/2B. */
void gx9_usb_reply_b4_or_main(u8 *msg)
{
    WORD(0x089b870cu)=0u;
    u8 op=msg[8];
    if (op==0x28u || op==0x2bu) {
        (void)gx9_native_048b0924(0x28u,msg);
        gx9_usb_reply_28_2b_ack();
        return;
    }
    u8 kind=BYTE(0x089b86d1u);
    if (kind==1u) {
        gx9_usb_reply_main_done(msg);
    } else if (kind==2u) {
        WORD(0x089b870cu)=1u;
        gx9_usb_reply_e5_done(msg);
    }
    if (HALF(0x08aa7b6cu)!=4u) BYTE(0x089b86d1u)=0u;
}

/* 053fc2f8..053fc33e. C0/C2 return framer: packs type-5 frame into 08aa7c08, frees pool 0x28. */
void gx9_usb_reply_c0c2_done(u8 *msg)
{
    u8 head=msg[0x7b];
    u16 len=*(u16 *)(msg+0x0au);
    u8 marker=msg[0x7a];
    if (head==1u) len=(u16)(len+2u);
    gx9_native_053fa58c(PTR(0x08aa7c08u),5u,0u,marker,len,msg+0x7bu);
    (void)gx9_native_048b0924(0x28u,msg);
}

/* 053fc33e..053fc344. Returns E5 completion flag word 089b870c. */
u32 gx9_usb_reply_is_e5_mode(void)
{
    return WORD(0x089b870cu);
}

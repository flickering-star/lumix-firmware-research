/* Complete original GM Class-3 lens-bridge & lens-firmware state machine and
 * serial-frame setup/reply formatters in program2 on GM5 (and GM1/GM1S).
 * This module is the MN103 twin of the GX9 ARM module at 0x0406c7b8..0x0406e0c8:
 * identical 18 phases (0..17), identical diagnostic codes (0x122c..0x1245,
 * 0x5201), identical B0 local lens pairs ((08,02),(0b,07),(01,07)), and
 * identical B4/C0/C2 lens-serial framing (0x0e03/0x0e04 -> 0xf1d3, 0x0e07 ->
 * sub-table, default -> 0xf0d2) with direct/indirect reply formatting.
 * Syntax compilation only; no execution or hardware parity claim.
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

typedef void (*c3_void_fn)(void);
typedef void (*c3_reply_fmt_fn)(u8 *msg,void *desc);
typedef void *(*c3_sub_prep_fn)(u8 *msg,u8 *sub_payload);

struct c3_sub_entry {
    u16 sub_code;
    u16 pad;
    u32 prep_fn;
    u32 fmt_fn;
};
struct c3_fwupd_req {
    u8 kind;
    u8 pad[3];
    u32 image_ptr;
    u32 image_bytes;
    u32 pct_min;
    u32 pct_max;
};
_Static_assert(sizeof(struct c3_sub_entry)==12u,"0x0e07 sub-table entry size");
_Static_assert(sizeof(struct c3_fwupd_req)==20u,"fwupd request size");

/* Native program2 callees outside this module (bound per model by the mapper). */
extern void gm5_native_7bc78fe0(void *dst,const void *src,u32 bytes); /* memcpy */
extern void gm5_native_7bc79020(void *dst,u32 value,u32 bytes); /* memset */
extern s32 gm5_native_7bc79077(const void *a,const void *b); /* strcmp */
extern void gm5_native_7bcb5391(u8 *req_payload,u8 *reply_payload,u16 *len_field);
extern void gm5_native_7bd27f2b(u8 pct); /* firmware update progress report */
extern s32 gm5_native_7bd4c0e1(u32 op_id,c3_void_fn ok_cb,c3_void_fn err_cb);
extern void gm5_native_7bd6cd16(u32 err_code); /* diagnostic log */
extern s32 gm5_native_7bd6cf5a(u32 ev,u32 flag,void *msg); /* post B0 reply 0x1a208 */
extern s32 gm5_native_7bd6d04e(u32 ev,u32 flag,void *msg); /* post B4/C0/C2 reply 0x1a40d/e */
extern s32 gm5_native_7bd6d0c8(u32 ev,u32 flag,void *status); /* post fwupd reply 0x1a40c */
extern void gm5_native_7bd99f93(u32 a,u32 b);
extern u8 gm5_native_7bd9a059(u32 a);
extern u8 gm5_native_7bd9ff41(void); /* lens ready / attached check */

/* Forward declarations for internal callbacks and helpers. */
void gm5_c3_c0c2_ok_cb(void);
void gm5_c3_c0c2_err_cb(void);
void gm5_c3_b4_ok_cb(void);
void gm5_c3_b4_err_cb(void);
void gm5_c3_fwupd_ok_cb(void);
void gm5_c3_fwupd_err_cb(void);
void gm5_c3_send_reply(u32 mode);
void gm5_c3_send_b0_reply(void);
void gm5_c3_fwupd_prog(u32 done_bytes);

/* 7bd4b72f..7bd4b7b2. Packs a Class-3 USB payload into the lens-serial descriptor at 70380974. */
void gm5_c3_pack_frame(u8 *msg,u16 serial_cmd,u8 frame_len)
{
    HALF(0x70380a30u)=0u;
    gm5_native_7bc79020(PTR(0x70380974u),0u,40u);
    BYTE(0x703809a8u)=msg[8];
    gm5_native_7bc78fe0(PTR(0x703809a9u),msg+12,(u32)(u8)(frame_len-1u));
    HALF(0x70380978u)=serial_cmd;
    HALF(0x7038097au)=frame_len;
    HALF(0x70380986u)=frame_len;
    WORD(0x70380988u)=0x703809a8u;
    HALF(0x70380a30u)=(serial_cmd==61907u)?2u:31u;
    WORD(0x7038097cu)=0x70380a30u;
    WORD(0x70380980u)=0x703809a8u;
}

/* 7bd4b7b2..7bd4b7c8. Builds 0x0e03 -> lens-serial command 0xf1d3 (11 bytes). */
void *gm5_c3_build_0e03(u8 *msg)
{
    gm5_c3_pack_frame(msg,61907u,11u);
    return PTR(0x70380974u);
}

/* 7bd4b7c8..7bd4b7ec. Builds 0x0e04 -> lens-serial command 0xf1d3 (min(msg[18]*2,39)+11 bytes). */
void *gm5_c3_build_0e04(u8 *msg)
{
    u8 extra=(u8)(msg[18]*2u);
    if (extra>39u) extra=39u;
    gm5_c3_pack_frame(msg,61907u,(u8)(extra+11u));
    return PTR(0x70380974u);
}

/* 7bd4b7ec..7bd4b829. Reply formatter for 0x0e03/0x0e04: copies up to 45 bytes + marker 0xc3. */
void gm5_c3_reply_fmt1(u8 *msg,void *desc)
{
    if (msg==NULL || desc==NULL) return;
    u16 n=HALF(0x70380a30u);
    if (n>45u) n=45u;
    *(u16 *)(msg+10)=(u16)(n-1u);
    gm5_native_7bc78fe0(msg+123,PTR(0x703809a9u),n);
    msg[122]=195u;
}

/* 7bd4b829..7bd4b83f. Default Class-3 frame builder: lens-serial command 0xf0d2 (30 bytes). */
void *gm5_c3_build_default(u8 *msg)
{
    gm5_c3_pack_frame(msg,61650u,30u);
    return PTR(0x70380974u);
}

/* 7bd4b83f..7bd4b8d5. Default reply formatter: inline (<90 B) or 0xffff + ptr + len (>=90 B). */
void gm5_c3_reply_fmt2(u8 *msg,void *desc)
{
    if (msg==NULL || desc==NULL) return;
    u16 payload_len=(u16)(HALF(0x70380a30u)-1u);
    u8 *dst=msg+123;
    if (payload_len<90u) {
        *(u16 *)(msg+10)=payload_len;
        gm5_native_7bc78fe0(dst,PTR(0x703809a9u),payload_len);
    } else {
        u32 buf_addr=*(u32 *)((u8 *)desc+12);
        u32 len_word=payload_len;
        dst[0]=255u;
        dst[1]=255u;
        *(u16 *)(msg+10)=14u;
        gm5_native_7bc78fe0(dst+2,&buf_addr,4u);
        gm5_native_7bc78fe0(dst+6,&len_word,4u);
        u8 *buf=(u8 *)(uintptr_t)buf_addr;
        for (u16 i=0u;i<payload_len;i++) buf[i]=buf[i+1u];
    }
    msg[122]=195u;
}

/* 7bd4b8d5..7bd4b964. Dispatches u16_le(msg+12): 0x0e03, 0x0e04, 0x0e07 sub-table, or default. */
void *gm5_c3_setup(u8 *msg)
{
    WORD(0x70a91d10u)=0u;
    u16 cmd=(u16)((u16)msg[12]|((u16)msg[13]<<8));
    void *desc=NULL;
    if (cmd==3587u) {
        desc=gm5_c3_build_0e03(msg);
        WORD(0x70a91d10u)=(u32)(uintptr_t)&gm5_c3_reply_fmt1;
    } else if (cmd==3588u) {
        desc=gm5_c3_build_0e04(msg);
        WORD(0x70a91d10u)=(u32)(uintptr_t)&gm5_c3_reply_fmt1;
    } else if (cmd==3591u) {
        u16 sub=(u16)((u16)msg[14]|((u16)msg[15]<<8));
        const struct c3_sub_entry *ent=(const struct c3_sub_entry *)PTR(0x70a91cc8u);
        if (ent->sub_code!=0u) {
            do {
                if (ent->sub_code==sub) {
                    c3_sub_prep_fn prep=(c3_sub_prep_fn)(uintptr_t)ent->prep_fn;
                    desc=prep(msg,msg+16);
                    WORD(0x70a91d10u)=ent->fmt_fn;
                    break;
                }
                ent++;
            } while (ent->sub_code!=0u);
        }
    } else {
        desc=gm5_c3_build_default(msg);
        WORD(0x70a91d10u)=(u32)(uintptr_t)&gm5_c3_reply_fmt2;
    }
    return desc;
}

/* 7bd4b964..7bd4b973. Invokes stored reply-formatting continuation at 70a91d10. */
void gm5_c3_reply_invoke(u8 *msg,void *desc)
{
    c3_reply_fmt_fn fn=(c3_reply_fmt_fn)(uintptr_t)WORD(0x70a91d10u);
    if (fn!=NULL) fn(msg,desc);
}

/* 7bda4518..7bda4541. Validates "USBMNT" prefix in program2 (tag 7be2f308). */
u8 gm5_c3_validator(const void *msg)
{
    if (msg==NULL) {
        gm5_native_7bd6cd16(4671u);
        return 0u;
    }
    return (gm5_native_7bc79077(msg,PTR(0x7be2f308u))==0)?1u:0u;
}

/* 7bda4541..7bda456d. Sets msg[122]: ok==0 -> 0x05; ok!=0 -> (msg[8]==0xc2 ? 0xc3 : 0xc1). */
void gm5_c3_marker(u8 ok)
{
    u8 *msg=(u8 *)(uintptr_t)WORD(0x7040a8ecu);
    if (ok==0u) {
        msg[122]=5u;
    } else {
        msg[122]=(msg[8]==194u)?195u:193u;
    }
}

/* 7bda4364..7bda4411. Entry for B4 (mode 2 -> phase 6) and C0/C2 (mode 3 -> phase 9). */
void gm5_c3_request(u32 mode,u8 *msg)
{
    u8 accepted=0u;
    if (msg==NULL) {
        gm5_native_7bd6cd16(4656u);
        return;
    }
    WORD(0x7040a8ecu)=(u32)(uintptr_t)msg;
    if (gm5_native_7bd9ff41()==0u) {
        gm5_native_7bd6cd16(20993u);
    } else if (WORD(0x7040a8e8u)!=0u) {
        gm5_native_7bd6cd16(4655u);
    } else {
        WORD(0x7040cd50u)=0u;
        if (mode==2u || mode==3u) {
            void *desc=gm5_c3_setup((u8 *)(uintptr_t)WORD(0x7040a8ecu));
            if (desc!=NULL) {
                WORD(0x7040a8e8u)=(mode==2u)?6u:9u;
                WORD(0x7040cd50u)=WORD(0x70380990u);
                accepted=1u;
            } else {
                gm5_c3_marker(1u);
                gm5_c3_send_reply(mode);
                return;
            }
        } else {
            gm5_native_7bd6cd16(4654u);
        }
    }
    if (accepted==0u && (mode==2u || mode==3u)) {
        gm5_c3_marker(0u);
        gm5_c3_send_reply(mode);
    }
}

/* 7bda4411..7bda4482. Entry for lens firmware update (kind 2/3/4 -> phase 1). */
void gm5_c3_fwupd_start(struct c3_fwupd_req *req)
{
    u8 accepted=0u;
    if (req==NULL) {
        gm5_native_7bd6cd16(4660u);
        return;
    }
    WORD(0x7040a938u)=(u32)(uintptr_t)req;
    if (gm5_native_7bd9ff41()==0u) {
        gm5_native_7bd6cd16(4659u);
    } else if (WORD(0x7040a8e8u)!=0u) {
        gm5_native_7bd6cd16(4658u);
    } else {
        u8 k=req->kind;
        if (k==2u || k==3u || k==4u) {
            WORD(0x7040a8e8u)=1u;
            accepted=1u;
        } else {
            gm5_native_7bd6cd16(4657u);
        }
    }
    if (accepted==0u) {
        WORD(0x7040a934u)=1u;
        gm5_c3_send_reply(0u);
    }
}

/* 7bda4482..7bda4518. Entry for B0 local lens pairs: (08,02)->4, (0b,07)->12, (01,07)->14, else 16. */
void gm5_c3_b0_request(u8 *msg)
{
    if (msg==NULL) { gm5_native_7bd6cd16(4664u); return; }
    WORD(0x7040a8ecu)=(u32)(uintptr_t)msg;
    if (gm5_native_7bd9ff41()==0u) { gm5_native_7bd6cd16(4665u); return; }
    if (WORD(0x7040a8e8u)!=0u) { gm5_native_7bd6cd16(4666u); return; }
    if (msg[8]!=176u) { gm5_native_7bd6cd16(4667u); return; }
    msg[122]=177u;
    u8 grp=msg[12],sub=msg[13];
    if (grp==8u && sub==2u) WORD(0x7040a8e8u)=4u;
    else if (grp==11u && sub==7u) WORD(0x7040a8e8u)=12u;
    else if (grp==1u && sub==7u) WORD(0x7040a8e8u)=14u;
    else WORD(0x7040a8e8u)=16u;
}

/* 7bda456d..7bda4838. Main 16-state lens-bridge state machine (table 7be2f310). */
void gm5_c3_machine(void)
{
    u32 ph=WORD(0x7040a8e8u);
    if ((s32)ph<1 || (s32)ph>16) return;
    switch (ph) {
    case 1u: {
        struct c3_fwupd_req *req=(struct c3_fwupd_req *)(uintptr_t)WORD(0x7040a938u);
        u8 k=req->kind;
        if (k==2u || k==3u || k==4u) BYTE(0x7040a2d9u)=k;
        WORD(0x7040a2b0u)=req->image_ptr;
        WORD(0x7040a2b4u)=req->image_bytes;
        gm5_c3_fwupd_prog(0u);
        s32 rc=gm5_native_7bd4c0e1(50u,&gm5_c3_fwupd_ok_cb,&gm5_c3_fwupd_err_cb);
        WORD(0x7040a8e8u)=2u;
        if (rc==1) gm5_c3_fwupd_err_cb();
        break;
    }
    case 4u: {
        u8 *msg=(u8 *)(uintptr_t)WORD(0x7040a8ecu);
        gm5_native_7bc78fe0(PTR(0x7040a908u),msg+14,2u);
        gm5_native_7bc78fe0(PTR(0x7040a90au),msg+16,2u);
        gm5_native_7bd99f93(2u,1u);
        msg[123]=8u;msg[124]=2u;
        *(u16 *)(msg+10)=6u;
        WORD(0x7040a8e8u)=5u;
        break;
    }
    case 6u: {
        WORD(0x7040cd48u)=0u;
        WORD(0x70380974u)=5u;
        s32 rc=gm5_native_7bd4c0e1(52u,&gm5_c3_b4_ok_cb,&gm5_c3_b4_err_cb);
        WORD(0x7040a8e8u)=7u;
        if (rc==1) gm5_c3_b4_err_cb();
        break;
    }
    case 7u: {
        u32 limit=HALF(0x7bfdd5b6u);
        u32 cnt=WORD(0x7040cd48u);
        if (cnt<limit) {
            cnt++;
            WORD(0x7040cd48u)=cnt;
            if (cnt==limit) gm5_native_7bd6cd16(4669u);
        }
        break;
    }
    case 9u: {
        WORD(0x7040cd48u)=0u;
        WORD(0x70380974u)=5u;
        s32 rc=gm5_native_7bd4c0e1(52u,&gm5_c3_c0c2_ok_cb,&gm5_c3_c0c2_err_cb);
        WORD(0x7040a8e8u)=10u;
        if (rc==1) gm5_c3_c0c2_err_cb();
        break;
    }
    case 10u: {
        u32 limit=HALF(0x7bfdd5b6u);
        u32 cnt=WORD(0x7040cd48u);
        if (cnt<limit) {
            cnt++;
            WORD(0x7040cd48u)=cnt;
            if (cnt==limit) gm5_native_7bd6cd16(4670u);
        }
        break;
    }
    case 12u: {
        u16 status=(gm5_native_7bd9a059(2u)!=0u)?1u:15u;
        u8 *msg=(u8 *)(uintptr_t)WORD(0x7040a8ecu);
        msg[123]=11u;msg[124]=7u;
        gm5_native_7bc78fe0(msg+125,&status,2u);
        gm5_native_7bc78fe0(msg+127,PTR(0x7040a90cu),2u);
        *(u16 *)(msg+10)=6u;
        WORD(0x7040a8e8u)=13u;
        break;
    }
    case 14u: {
        u8 *msg=(u8 *)(uintptr_t)WORD(0x7040a8ecu);
        msg[125]=(u8)HALF(0x7040a1d0u);
        msg[126]=(u8)HALF(0x7040a1d2u);
        gm5_native_7bc78fe0(msg+127,PTR(0x7040a01cu),2u);
        msg[123]=1u;msg[124]=7u;
        *(u16 *)(msg+10)=6u;
        WORD(0x7040a8e8u)=15u;
        break;
    }
    case 16u: {
        u8 *msg=(u8 *)(uintptr_t)WORD(0x7040a8ecu);
        gm5_native_7bcb5391(msg+12,msg+123,(u16 *)(msg+10));
        WORD(0x7040a8e8u)=17u;
        break;
    }
    default: break;
    }
}

/* 7bda4838..7bda48ca. Post-step completion/reply dispatcher for phases 2,3,5,8,11,13,15,17. */
void gm5_c3_post_step(void)
{
    u32 ph=WORD(0x7040a8e8u);
    if (ph==3u) {
        gm5_c3_fwupd_prog(0u);
        gm5_c3_send_reply(0u);
        WORD(0x7040a8e8u)=0u;
    } else if (ph==8u) {
        gm5_c3_reply_invoke((u8 *)(uintptr_t)WORD(0x7040a8ecu),PTR(0x70380974u));
        gm5_c3_send_reply(2u);
        WORD(0x7040a8e8u)=0u;
    } else if (ph==11u) {
        gm5_c3_reply_invoke((u8 *)(uintptr_t)WORD(0x7040a8ecu),PTR(0x70380974u));
        gm5_c3_send_reply(3u);
        WORD(0x7040a8e8u)=0u;
    } else if (ph==2u) {
        struct c3_fwupd_req *req=(struct c3_fwupd_req *)(uintptr_t)WORD(0x7040a938u);
        u32 rem=WORD(0x7040a2b4u);
        u32 done=(rem<req->image_bytes)?(req->image_bytes-rem):0u;
        gm5_c3_fwupd_prog(done);
    } else if (ph==5u || ph==13u || ph==15u || ph==17u) {
        gm5_c3_send_b0_reply();
        WORD(0x7040a8e8u)=0u;
    }
}

/* 7bda48ca..7bda48f2. Returns 1 when idle or in a non-blocking B0 phase (0,4,5,12..15). */
u8 gm5_c3_query_ready(void)
{
    u32 ph=WORD(0x7040a8e8u);
    return (ph==0u || ph==4u || ph==5u || ph==12u || ph==13u || ph==14u || ph==15u)?1u:0u;
}

/* 7bda48f2..7bda4945. Aborts active phases 1..3 (fwupd), 6..8 (B4) or 9..11 (C0/C2). */
void gm5_c3_abort(void)
{
    u32 ph=WORD(0x7040a8e8u);
    if ((s32)ph<1 || (s32)ph>11) return;
    if (ph<=3u) {
        WORD(0x7040a934u)=1u;
        gm5_c3_send_reply(0u);
        WORD(0x7040a8e8u)=0u;
    } else if (ph>=6u && ph<=8u) {
        gm5_c3_marker(0u);
        gm5_c3_send_reply(2u);
        WORD(0x7040a8e8u)=0u;
    } else if (ph>=9u) {
        gm5_c3_marker(0u);
        gm5_c3_send_reply(3u);
        WORD(0x7040a8e8u)=0u;
    }
}

/* 7bda4945..7bda495f. Returns 1 when a lens firmware update is active (phases 1..3). */
u8 gm5_c3_is_fwupd(void)
{
    u32 ph=WORD(0x7040a8e8u);
    return (ph==1u || ph==2u || ph==3u)?1u:0u;
}

/* 7bda495f..7bda49d0. Posts completion event: 0->0x1a40c (fwupd), 2->0x1a40d (B4), 3->0x1a40e (C0/C2). */
void gm5_c3_send_reply(u32 mode)
{
    if (mode==0u) {
        if (gm5_native_7bd6d0c8(107532U,1u,PTR(0x7040a934u))!=0)
            gm5_native_7bd6cd16(4661u);
    } else if (mode==2u) {
        if (gm5_native_7bd6d04e(107533U,1u,PTR(WORD(0x7040a8ecu)))!=0)
            gm5_native_7bd6cd16(4652u);
    } else if (mode==3u) {
        if (gm5_native_7bd6d04e(107534U,1u,PTR(WORD(0x7040a8ecu)))!=0)
            gm5_native_7bd6cd16(4653u);
    }
}

/* 7bda49d0..7bda49f6. Posts local B0 lens completion event 0x1a208. */
void gm5_c3_send_b0_reply(void)
{
    if (gm5_native_7bd6cf5a(107016U,1u,PTR(WORD(0x7040a8ecu)))!=0)
        gm5_native_7bd6cd16(4668u);
}

/* 7bda49f6..7bda4a9b. Computes lens firmware update percentage and notifies 7bd27f2b. */
void gm5_c3_fwupd_prog(u32 done_bytes)
{
    struct c3_fwupd_req *req=(struct c3_fwupd_req *)(uintptr_t)WORD(0x7040a938u);
    u8 send=0u;
    u32 pct=0u;
    if (req->pct_min>=req->pct_max) {
        gm5_native_7bd6cd16(4663u);
        return;
    }
    u32 ph=WORD(0x7040a8e8u);
    if (ph==1u) {
        pct=req->pct_min;
        WORD(0x7040cd4cu)=pct;
        send=1u;
    } else if (ph==2u) {
        u32 step=req->image_bytes/(req->pct_max-req->pct_min);
        pct=req->pct_min+(done_bytes/step);
        if (pct>=req->pct_max) pct=req->pct_max;
        if (WORD(0x7040cd4cu)!=pct) {
            WORD(0x7040cd4cu)=pct;
            send=1u;
        }
    } else if (ph==3u) {
        pct=req->pct_max;
        send=1u;
    } else {
        gm5_native_7bd6cd16(4662u);
    }
    if (send!=0u) gm5_native_7bd27f2b((u8)pct);
}

/* 7bda4a9b..7bda4ad0. C0/C2 op-52 success callback: phase 10 -> 11, marker ok, invoke continuation. */
void gm5_c3_c0c2_ok_cb(void)
{
    if (WORD(0x7040a8e8u)!=10u) gm5_native_7bd6cd16(4672u);
    gm5_c3_marker(1u);
    WORD(0x7040a8e8u)=11u;
    c3_void_fn cont=(c3_void_fn)(uintptr_t)WORD(0x7040cd50u);
    if (cont!=NULL) cont();
}

/* 7bda4ad0..7bda4af8. C0/C2 op-52 error callback: phase 10 -> 11, marker 0x05. */
void gm5_c3_c0c2_err_cb(void)
{
    if (WORD(0x7040a8e8u)!=10u) gm5_native_7bd6cd16(4673u);
    gm5_c3_marker(0u);
    WORD(0x7040a8e8u)=11u;
}

/* 7bda4af8..7bda4b2d. B4 op-52 success callback: phase 7 -> 8, marker ok, invoke continuation. */
void gm5_c3_b4_ok_cb(void)
{
    if (WORD(0x7040a8e8u)!=7u) gm5_native_7bd6cd16(4674u);
    gm5_c3_marker(1u);
    WORD(0x7040a8e8u)=8u;
    c3_void_fn cont=(c3_void_fn)(uintptr_t)WORD(0x7040cd50u);
    if (cont!=NULL) cont();
}

/* 7bda4b2d..7bda4b55. B4 op-52 error callback: phase 7 -> 8, marker 0x05. */
void gm5_c3_b4_err_cb(void)
{
    if (WORD(0x7040a8e8u)!=7u) gm5_native_7bd6cd16(4675u);
    gm5_c3_marker(0u);
    WORD(0x7040a8e8u)=8u;
}

/* 7bda4b55..7bda4b7e. Lens firmware update op-50 success callback: status=0, phase 2 -> 3. */
void gm5_c3_fwupd_ok_cb(void)
{
    if (WORD(0x7040a8e8u)!=2u) gm5_native_7bd6cd16(4676u);
    WORD(0x7040a934u)=0u;
    WORD(0x7040a8e8u)=3u;
}

/* 7bda4b7e..7bda4ba8. Lens firmware update op-50 error callback: status=1, phase 2 -> 3. */
void gm5_c3_fwupd_err_cb(void)
{
    if (WORD(0x7040a8e8u)!=2u) gm5_native_7bd6cd16(4677u);
    WORD(0x7040a934u)=1u;
    WORD(0x7040a8e8u)=3u;
}

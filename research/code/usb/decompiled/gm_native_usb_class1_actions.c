/* Complete original GM Class-1 main USB consumer dispatcher, 29 standalone
 * action handlers, and shared key/mode table lookup on GM5 (and GM1S; GM1
 * shares table_lookup directly while inlining the action handlers into its
 * switch body). Ordinary C parameters describe native register/stack inputs;
 * this is not a replacement native ABI. Syntax compilation only; no execution
 * or physical hardware parity claim.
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

struct kv_pair {
    u32 key;
    u32 value;
};
struct hash_slot {
    u32 key;
    u32 target;
};

/* Native callees outside this module (bound per model by the static mapper). */
extern s32 gm5_native_7bc79077(const void *a,const void *b); /* strcmp */
extern void gm5_native_7bc8866b(u32 a,u32 b,u32 c,u32 d,u32 ev,void *msg,u32 z,s32 flag);
extern u8 gm5_native_7bcc33bd(void); /* returns 8 */
extern void gm5_native_400be624(u32 mode);
extern void gm5_native_400be647(s32 mask);
extern void gm5_native_400c090a(u32 flag);
extern void gm5_native_400c2995(void);
extern u8 gm5_native_401281b2(u8 code);
extern void gm5_native_401282b2(u32 a,u32 b);
extern void gm5_native_40128378(u8 a,u8 b,void *p);
extern void gm5_native_4014476d(void);
extern void gm5_native_401447e1(u32 v);
extern void gm5_native_40144854(void);
extern void gm5_native_40148eb3(void);
extern void gm5_native_401c079c(void); /* RTC reset 2013-12-10 10:10:00 */
extern void gm5_native_401e94e4(u16 aspect_nibble);
extern void gm5_native_401e97a1(u8 cur_mode,u16 aspect_nibble);
extern u8 gm5_native_401ec62f(void);
extern void gm5_native_401eeab7(void);
extern void gm5_native_401eeb8b(void); /* mark settings dirty */
extern void gm5_native_401efbf0(u16 mode);
extern u8 gm5_native_401efc54(void);
extern void gm5_native_401f298b(u8 val);
extern void gm5_native_401f32a7(u8 val);
extern void gm5_native_401f3cda(u32 style,u32 flag); /* photo style select */
extern void gm5_native_401f5006(u32 mode);
extern u32 gm5_native_401fdb4b(void);
extern u8 gm5_native_401fdd8d(void);
extern void gm5_native_401fddc9(u32 key_mask,u32 state); /* key/button injector */
extern void gm5_native_40200a9c(void *msg); /* save_request (37/3d, indexed in save pass) */
extern void gm5_native_40201047(void *msg,u8 marker,u8 status); /* ack_message (indexed in return pass) */
extern void gm5_native_402017d0(u32 ms);
extern void gm5_native_40201c04(void);
extern void gm5_native_4020242f(u16 cur,u16 a,u16 b,s16 *out_x,s16 *out_y);
extern u32 gm5_native_4020b531(u16 aspect_word);
extern u32 gm5_native_4020e374(void);
extern void gm5_native_4020ec2a(u32 a,u32 b);
extern void gm5_native_40210dfe(void); /* refresh/apply UI & settings */
extern void gm5_native_40217138(void *msg); /* post sys event 0xf001001f */
extern u32 gm5_native_4021d9ec(void);
extern void gm5_native_40220afd(u8 code,u32 a,void *p);
extern void gm5_native_40222cdd(u32 a,u16 b,u32 c,s32 x,s32 y);
extern void gm5_native_4022b92c(void *msg); /* return_main */
extern void gm5_native_40247a7d(u32 flags,u32 ev,void *msg,u32 target);
extern void gm5_native_402535f1(u8 v);
extern void gm5_native_402535fa(u8 v);
extern void gm5_native_40358fa4(u8 mode,u8 *out_a,u8 *out_b);
extern void gm5_native_40360722(u8 sub);
extern void gm5_native_40360785(u8 sub);
extern void gm5_native_403607e9(u8 sub);
extern void gm5_native_4036f257(const void *in_pair,u8 *out_hi,u8 *out_lo);
extern u16 gm5_native_4036f265(u8 hi,u8 lo);
extern void gm5_native_4036f270(const void *src,void *dst,u32 len);
extern void gm5_native_4036f299(const void *src,void *dst,u32 len);

/* TABLE_LOOKUP_BEGIN */
/* 40201162..4020117e. Linear search of (key, value) table; sets *out=0 on miss. */
u8 gm5_class1_table_lookup(u32 key,s32 count,u32 *out,const struct kv_pair *table)
{
    *out=0u;
    if (count<=0) return 0u;
    for (s32 i=0;i<count;i++) {
        if (table[i].key==key) {
            *out=table[i].value;
            return 1u;
        }
    }
    return 0u;
}
/* TABLE_LOOKUP_END */

/* 402008cd..402009b1. Opcode B2 sub-commands (4,1) and (4,2); returns marker 0xb3. */
void gm5_class1_opb2_sub4_12(u8 *msg)
{
    u8 grp=0u,sub=0u;
    u16 arg=0u;
    msg[122]=179u;
    gm5_native_4036f257(msg+12,&grp,&sub);
    if (grp==4u) {
        if (sub==1u) {
            gm5_native_4036f270(msg+14,&arg,2u);
            HALF(0x702ffd20u)=arg;
            *(u16 *)(msg+10)=2u;
            gm5_native_400be624(arg==1u ? 22u : 0u);
            gm5_native_40210dfe();
        } else if (sub==2u) {
            gm5_native_4036f270(msg+14,&arg,2u);
            *(u16 *)(msg+10)=2u;
            gm5_native_401f3cda(arg==1u ? 3u : 0u,1u);
            gm5_native_401eeb8b();
            gm5_native_400be624(22u);
            gm5_native_40210dfe();
        }
    }
    *(u16 *)(msg+10)=(u16)(*(u16 *)(msg+10)+2u);
    u16 packed=gm5_native_4036f265(grp,sub);
    gm5_native_4036f299(&packed,msg+123,2u);
    gm5_native_4022b92c(msg);
}

/* 402009b1..40200a28. Opcode B0 local (3,1) handler; returns marker 0xb1. */
void gm5_class1_opb0_sub3_1(u8 *msg)
{
    u8 grp=0u,sub=0u;
    msg[122]=177u;
    gm5_native_4036f257(msg+12,&grp,&sub);
    if (grp==3u && sub==1u) {
        u8 v=gm5_native_7bcc33bd();
        *(u16 *)(msg+10)=2u;
        gm5_native_401f298b(v);
    }
    *(u16 *)(msg+10)=(u16)(*(u16 *)(msg+10)+2u);
    u16 packed=gm5_native_4036f265(grp,sub);
    gm5_native_4036f299(&packed,msg+123,2u);
    gm5_native_4022b92c(msg);
}

/* 40200a28..40200a84. Opcode 02 session open; returns marker 3 and ASCII "DSCA". */
void gm5_class1_op02_session_open(u8 *msg)
{
    u16 arg=0u;
    gm5_native_40148eb3();
    gm5_native_4036f270(msg+12,&arg,2u);
    HALF(0x702ffcfcu)=(arg==1u)?1u:0u;
    BYTE(0x70a6827du)=2u;
    msg[122]=3u;
    msg[123]='D';msg[124]='S';msg[125]='C';msg[126]='A';
    gm5_native_4022b92c(msg);
}

/* 40200a84..40200a9c. Opcode 1F session close; resets mode flag and ACKs (1,0). */
void gm5_class1_op1f_session_close(u8 *msg)
{
    HALF(0x702ffcfcu)=0u;
    BYTE(0x70a6827du)=1u;
    gm5_native_40201047(msg,1u,0u);
}

/* 40200abf..40200c37. Opcode 2A virtual key/dial injector & calibration sub-modes. */
void gm5_class1_op2a_key_inject(u8 *msg)
{
    u8 code=msg[12];
    if (code==161u) {
        gm5_native_401fddc9(67108864U,3u);
    } else if (code==162u) {
        gm5_native_401fddc9(134217728U,3u);
    } else {
        u32 mask=0u;
        if (gm5_class1_table_lookup(code,19,&mask,(const struct kv_pair *)PTR(0x4048d200u))!=0u) {
            if (mask==512u && HALF(0x7bfd4a1au)==1u) {
                BYTE(0x701ad609u)=3u;
                gm5_native_401eeb8b();
                gm5_native_401eeab7();
                gm5_native_40210dfe();
            }
            if (mask==16u) {
                u16 mode=HALF(0x702ffd70u);
                s16 ox=0,oy=0;
                if (mode==0u) {
                    gm5_native_401fddc9(16u,msg[13]);
                } else if (mode==1u || mode==2u) {
                    gm5_native_401f5006(mode==1u ? 2u : (u32)mode);
                    gm5_native_402017d0(mode==1u ? 500u : 1000u);
                    gm5_native_4020242f(HALF(0x701af12cu),HALF(0x702ffd6cu),HALF(0x702ffd6eu),&ox,&oy);
                    gm5_native_40222cdd(0u,HALF(0x701af12cu),2u,ox,oy);
                } else if (mode==3u) {
                    gm5_native_401f5006(2u);
                    gm5_native_402017d0(400u);
                    gm5_native_4020242f(HALF(0x701af12cu),HALF(0x702ffd6cu),HALF(0x702ffd6eu),&ox,&oy);
                    gm5_native_40222cdd(0u,HALF(0x701af12cu),3u,ox,oy);
                } else if (mode==4u) {
                    gm5_native_401f5006(gm5_native_401fdd8d());
                    gm5_native_40222cdd(0u,HALF(0x701af12cu),0u,0,0);
                    HALF(0x702ffd70u)=0u;
                }
            } else {
                gm5_native_401fddc9(mask,msg[13]);
            }
        }
    }
    gm5_native_40201047(msg,1u,0u);
}

/* 40200c37..40200c83. Opcode 31 clears display mask and maps 0..4 -> 1,2,3,23,24. */
void gm5_class1_op31_display_mode(u8 *msg)
{
    gm5_native_400be647(-1);
    u8 v=msg[12];
    u32 out=0u;
    if (v==0u) out=1u;
    else if (v==1u) out=2u;
    else if (v==2u) out=3u;
    else if (v==3u) out=23u;
    else if (v==4u) out=24u;
    gm5_native_400be624(out);
    gm5_native_40201047(msg,1u,0u);
}

/* 40200c83..40200cc1. Opcode 28 injects button mask 512 (state 3). */
void gm5_class1_op28_button_512(u8 *msg)
{
    if (HALF(0x7bfd4a1au)==1u) {
        BYTE(0x701ad609u)=3u;
        gm5_native_401eeb8b();
        gm5_native_401eeab7();
        gm5_native_40210dfe();
    }
    gm5_native_401fddc9(512u,3u);
    gm5_native_40201047(msg,1u,0u);
}

/* 40200cc1..40200cd7. Opcode 2B injects button mask 256 (state 0). */
void gm5_class1_op2b_button_256(u8 *msg)
{
    gm5_native_401fddc9(256u,0u);
    gm5_native_40201047(msg,1u,0u);
}

/* 40200cd7..40200ce2. Opcode 2C immediate ACK (1,0). */
void gm5_class1_op2c_noop_ack(u8 *msg)
{
    gm5_native_40201047(msg,1u,0u);
}

/* 40200ce2..40200ced. Opcode 44 immediate ACK (1,0). */
void gm5_class1_op44_noop_ack(u8 *msg)
{
    gm5_native_40201047(msg,1u,0u);
}

/* 40200ced..40200d59. Opcode 45 guarded service/capture trigger (ACK 0 on run, 2 on reject). */
void gm5_class1_op45_service_exec(u8 *msg)
{
    u8 status=2u;
    if (gm5_native_401ec62f()!=0u &&
        HALF(0x7bfd481eu)==65535u &&
        gm5_native_401fdb4b()==11u &&
        HALF(0x7bfb0310u)==1u) {
        u8 code=msg[12];
        if (gm5_native_401281b2(code)!=0u) {
            HALF(0x702ffd72u)=0u;
            gm5_native_400c2995();
            gm5_native_40220afd(code,1u,NULL);
            status=0u;
        }
    }
    gm5_native_40201047(msg,1u,status);
}

/* 40200d59..40200dd6. Opcode 53 aspect/size update (7bfb004e/701af0ce + 701ad60a/701af0e4). */
void gm5_class1_op53_aspect_set(u8 *msg)
{
    u16 word=(u16)(((u16)msg[13]<<8)|msg[12]);
    u16 nibble=(u16)(word&0x0f00u);
    gm5_native_401e94e4(nibble);
    gm5_native_401e97a1(BYTE(0x701ad604u),nibble);
    HALF(0x701ad60au)=word;
    u32 bit=gm5_native_4020b531(HALF(0x701ad60eu))&1u;
    WORD(0x701af0e4u)=(WORD(0x701af0e4u)&~0x08000000U)|(bit<<27);
    gm5_native_401eeb8b();
    gm5_native_40210dfe();
    gm5_native_40201047(msg,1u,0u);
}

/* 40200dd6..40200e06. Opcode 54 updates settings byte +0x47 (7bfb0047/701af0c7/701ad60c). */
void gm5_class1_op54_setting_47(u8 *msg)
{
    u8 v=msg[12];
    BYTE(0x7bfb0047u)=v;
    BYTE(0x701af0c7u)=v;
    BYTE(0x701ad60cu)=v;
    gm5_native_401eeb8b();
    gm5_native_40210dfe();
    gm5_native_40201047(msg,1u,0u);
}

/* 40200e06..40200e23. Opcode 55 updates active parameter 701ad610 and marks dirty. */
void gm5_class1_op55_active_10(u8 *msg)
{
    BYTE(0x701ad610u)=msg[12];
    gm5_native_401eeb8b();
    gm5_native_40201047(msg,1u,0u);
}

/* 40200e23..40200e2e. Opcode 56 immediate ACK (1,0). */
void gm5_class1_op56_noop_ack(u8 *msg)
{
    gm5_native_40201047(msg,1u,0u);
}

/* 40200e2e..40200e4f. Opcode 57 writes 701ad630 & 701af220 and applies via 40201c04. */
void gm5_class1_op57_active_30(u8 *msg)
{
    u8 v=msg[12];
    BYTE(0x701ad630u)=v;
    BYTE(0x701af220u)=v;
    gm5_native_40201c04();
    gm5_native_40201047(msg,1u,0u);
}

/* 40200e4f..40200e97. Opcode 58 updates bit 6 of settings word +0x298 (7bfb0298/701af318). */
void gm5_class1_op58_setting_298_b6(u8 *msg)
{
    u32 bit=(u32)(msg[12]&1u)<<6;
    u32 w=(WORD(0x7bfb0298u)&~64U)|bit;
    WORD(0x7bfb0298u)=w;
    WORD(0x701af318u)=(WORD(0x701af318u)&~64U)|(((w>>6)&1u)<<6);
    (void)gm5_native_401efc54();
    gm5_native_40201047(msg,1u,0u);
}

/* 40200e97..40200ec3. Opcode 2D toggles external subsystem (0 -> 40144854+4014476d; else 401447e1). */
void gm5_class1_op2d_ext_ctrl(u8 *msg)
{
    if (msg[12]==0u) {
        gm5_native_40144854();
        gm5_native_4014476d();
    } else {
        gm5_native_401447e1(0u);
    }
    gm5_native_40201047(msg,1u,0u);
}

/* 40200ec3..40200efd. Opcode 71 writes settings +0x328 (7bfb0328) and applies mode 1/2. */
void gm5_class1_op71_setting_328(u8 *msg)
{
    u8 v=msg[12];
    HALF(0x7bfb0328u)=v;
    gm5_native_401efbf0(v==0u ? 1u : 2u);
    (void)gm5_native_401efc54();
    gm5_native_40210dfe();
    gm5_native_40201047(msg,1u,0u);
}

/* 40200efd..40200f11. Opcode 72 resets camera RTC clock to 2013-12-10 10:10:00. */
void gm5_class1_op72_rtc_reset(u8 *msg)
{
    gm5_native_401c079c();
    gm5_native_40201047(msg,1u,0u);
}

/* 40200f11..40200f2f. Opcode 77 calls 400c090a(1) and posts system event 0xf0000007. */
void gm5_class1_op77_sys_event_07(u8 *msg)
{
    gm5_native_400c090a(1u);
    gm5_native_401f32a7(0u);
    gm5_native_40201047(msg,1u,0u);
}

/* 40200f2f..40200f39. Opcode 78 directly invokes 40217138 (posts system event 0xf001001f). */
void gm5_class1_op78_sys_event_1f(u8 *msg)
{
    gm5_native_40217138(msg);
}

/* 40200f73..40200f9e. Opcode 7B clears/releases buttons (-1, state 2) when unguarded. */
void gm5_class1_op7b_button_clear(u8 *msg)
{
    if (gm5_native_4021d9ec()==0u || HALF(0x7bfde678u)==0u)
        gm5_native_401fddc9((u32)-1,2u);
    gm5_native_40201047(msg,1u,0u);
}

/* 40200f9e..40200fc4. Opcode 95 sets/clears flag 702ffd20 and refreshes via 40210dfe. */
void gm5_class1_op95_flag_ffd20(u8 *msg)
{
    HALF(0x702ffd20u)=(msg[12]==1u)?1u:0u;
    gm5_native_40210dfe();
    gm5_native_40201047(msg,1u,0u);
}

/* 40200fc4..40201005. Opcode 4C writes state pair 70a68fbb/70a68fba for values 0..3. */
void gm5_class1_op4c_flag_pair(u8 *msg)
{
    u8 v=msg[12];
    if (v==0u || v==1u) {
        gm5_native_402535fa(v);
        gm5_native_402535f1(0u);
    } else if (v==2u || v==3u) {
        gm5_native_402535fa(v==2u ? 0u : 1u);
        gm5_native_402535f1(1u);
    }
    gm5_native_40201047(msg,1u,0u);
}

/* 40201005..40201010. Opcode 4D immediate ACK (1,0). */
void gm5_class1_op4d_noop_ack(u8 *msg)
{
    gm5_native_40201047(msg,1u,0u);
}

/* 40201010..40201047. Opcode A0 dispatches sub-commands 1 (-> 40360722) and 2/3 (-> 40360785). */
void gm5_class1_opa0_cal_cmd(u8 *msg)
{
    u8 k=msg[12];
    if (k==1u) gm5_native_40360722(msg[13]);
    else if (k==2u || k==3u) gm5_native_40360785(msg[13]);
    gm5_native_40201047(msg,1u,0u);
}

/* 4020106b..4020109b. Opcode A1 unpacks pair and calls 403607e9(sub). */
void gm5_class1_opa1_cal_subcmd(u8 *msg)
{
    u8 hi=0u,lo=0u;
    gm5_native_4036f257(msg+12,&hi,&lo);
    gm5_native_403607e9(lo);
    gm5_native_40201047(msg,1u,0u);
}

/* 4020109b..40201162. Opcode 10 camera mode switch (40-entry table 4048d298); ACKs before transition. */
void gm5_class1_op10_mode_select(u8 *msg)
{
    u32 target_mode=11u;
    u8 sub_a=11u,sub_b=1u;
    u8 req=msg[12];
    if (req==20u || req==21u) {
        target_mode=20u;
    } else {
        if (gm5_class1_table_lookup(req,40,&target_mode,(const struct kv_pair *)PTR(0x4048d298u))==0u)
            target_mode=req;
        gm5_native_40358fa4((u8)target_mode,&sub_a,&sub_b);
    }
    if (target_mode!=20u || gm5_native_401ec62f()!=0u || BYTE(0x701b82b0u)==(u8)target_mode)
        HALF(0x7bfb0338u)=0u;
    BYTE(0x701b82b0u)=(u8)target_mode;
    msg[122]=1u;
    msg[123]=0u;
    gm5_native_4022b92c(msg);
    if (target_mode==20u || target_mode==21u) {
        gm5_native_4020ec2a(2u,0u);
    } else if (gm5_native_4020e374()==1u) {
        gm5_native_40128378(sub_a,sub_b,NULL);
    } else {
        gm5_native_401282b2(1u,0u);
    }
}

/* 402006ed..402008cd. Top-level Class-1/Class-2 main consumer hash dispatcher.
 * Verifies "USBMNT", forwards Class-2 (msg[7]==2) except B0 (3,1) to the camera
 * consumer via event 0x1a208, and probes the 32-slot open-addressing hash table
 * at 0x4048d3e0..0x4048d4e0 on (msg[8]-1) for Class-1 opcodes 0x02..0xb2.
 */
void gm5_class1_main_consumer(u8 *msg)
{
    u8 grp=0u,sub=0u;
    WORD(0x701a8ebcu)=(u32)(uintptr_t)msg;
    if (gm5_native_7bc79077(msg,PTR(0x4048d3d8u))!=0) {
        gm5_native_40201047(msg,1u,0u);
        return;
    }
    gm5_native_4036f257(msg+12,&grp,&sub);
    if (msg[7]==2u && !(grp==3u && sub==1u)) {
        HALF(0x70a8370cu)=1u;
        gm5_native_40247a7d(637534208U,107016U,msg,WORD(0x702ffcecu));
        gm5_native_7bc8866b(38u,8u,8u,0u,107016U,msg,0u,-1);
        return;
    }
    u8 op=msg[8];
    if (op<2u || op>178u) return;
    u32 key=(u32)op-1u;
    const struct hash_slot *base=(const struct hash_slot *)PTR(0x4048d3e0u);
    const struct hash_slot *end=(const struct hash_slot *)PTR(0x4048d4e0u);
    const struct hash_slot *slot=base+(key&31u);
    for (;;) {
        u32 sk=slot->key;
        if (sk==key) break;
        if (sk==0u) return;
        slot++;
        if (slot>=end) slot=base;
    }
    switch (op) {
    case 0x02u: gm5_class1_op02_session_open(msg); break;
    case 0x10u: gm5_class1_op10_mode_select(msg); break;
    case 0x1fu: gm5_class1_op1f_session_close(msg); break;
    case 0x28u: gm5_class1_op28_button_512(msg); break;
    case 0x2au: gm5_class1_op2a_key_inject(msg); break;
    case 0x2bu: gm5_class1_op2b_button_256(msg); break;
    case 0x2cu: gm5_class1_op2c_noop_ack(msg); break;
    case 0x2du: gm5_class1_op2d_ext_ctrl(msg); break;
    case 0x31u: gm5_class1_op31_display_mode(msg); break;
    case 0x37u:
    case 0x3du: gm5_native_40200a9c(msg); break;
    case 0x44u: gm5_class1_op44_noop_ack(msg); break;
    case 0x45u: gm5_class1_op45_service_exec(msg); break;
    case 0x4cu: gm5_class1_op4c_flag_pair(msg); break;
    case 0x4du: gm5_class1_op4d_noop_ack(msg); break;
    case 0x53u: gm5_class1_op53_aspect_set(msg); break;
    case 0x54u: gm5_class1_op54_setting_47(msg); break;
    case 0x55u: gm5_class1_op55_active_10(msg); break;
    case 0x56u: gm5_class1_op56_noop_ack(msg); break;
    case 0x57u: gm5_class1_op57_active_30(msg); break;
    case 0x58u: gm5_class1_op58_setting_298_b6(msg); break;
    case 0x71u: gm5_class1_op71_setting_328(msg); break;
    case 0x72u: gm5_class1_op72_rtc_reset(msg); break;
    case 0x77u: gm5_class1_op77_sys_event_07(msg); break;
    case 0x78u: gm5_class1_op78_sys_event_1f(msg); break;
    case 0x7bu: gm5_class1_op7b_button_clear(msg); break;
    case 0x95u: gm5_class1_op95_flag_ffd20(msg); break;
    case 0xa0u: gm5_class1_opa0_cal_cmd(msg); break;
    case 0xa1u: gm5_class1_opa1_cal_subcmd(msg); break;
    case 0xb0u: gm5_class1_opb0_sub3_1(msg); break;
    case 0xb2u: gm5_class1_opb2_sub4_12(msg); break;
    default: break;
    }
}

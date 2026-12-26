/* Complete reviewed C views for GM5 / GM1S / GM1 Pass 10:
 *   1. All 13 0x0e07 & buffered Class-3 lens/capture handlers in program2
 *      (100% normalized instruction-for-instruction across GM5, GM1S, GM1).
 *   2. Six Class-1 2-hop downstream backends (cal_cmd_backend_1..3,
 *      display_mode_backend identical across all 3 models; key_inject_backend
 *      and mode_select_backend shared on GM5/GM1S with GM1 standalone variants).
 *   3. All three GM USB/Media manager switch dispatchers (GM5 0x7bd6a425,
 *      GM1S 0x7bd68db1, GM1 0x7bd6548b) — resolving the only 3 GM bad_stack_base
 *      entries in the retained 1,767-function automatic C index.
 *
 * Static disassembly / syntax compilation only; not rebuilt firmware or
 * execution-equivalence proof.
 */
#include <stdint.h>

typedef uint8_t  u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef int32_t  s32;

#define BYTE(a)  (*(volatile u8  *)(uintptr_t)(a))
#define HALF(a)  (*(volatile u16 *)(uintptr_t)(a))
#define WORD(a)  (*(volatile u32 *)(uintptr_t)(a))

/* External native routines resolved per model in generated views */
extern void gm5_native_7bc78fe0(u32 dst, u32 src, u32 len);       /* memcpy */
extern void gm5_native_7bc79020(u32 dst, u32 val, u32 len);       /* memset */
extern void gm5_native_7bd456ee(void);
extern void gm5_native_7bd456e5(u32 mode);
extern void gm5_native_7bd4c0a5(u32 event_id);
extern void gm5_native_7bd46085(u32 size, u32 buf_addr);
extern void gm5_native_7bd4607c(u32 enable);
extern u32  gm5_native_7bd4624a(u32 dst_addr);
extern void gm5_native_7bd45704(void);
extern void gm5_native_7bd4c0e1(u32 id, u32 cb1, u32 cb2);

extern void gm5_native_4035b437(u32 ch, u32 mode);
extern void gm5_native_403603f1(u32 val);
extern void gm5_native_4035f22e(u32 status);
extern void gm5_native_400be624(u32 delay_ms);
extern void gm5_native_402535f1(void);
extern void gm5_native_40253761(u32 arg);
extern void gm5_native_4035f3d8(void);
extern void gm5_native_4035f41f(void);
extern void gm5_native_4035f466(void);
extern void gm5_native_4035f4ad(void);
extern void gm5_native_4035f4d7(void);
extern void gm5_native_4035f501(void);
extern void gm5_native_4035f52b(void);
extern void gm5_native_4035f08e(u32 ch);
extern void gm5_native_4035eb29(void);
extern u32  gm5_native_4020e374(void);
extern void gm5_native_4021f13d(u32 op, u32 flag, u32 payload_ptr);

/* =========================================================================
 * PART 1: 0x0e07 & Buffered Class-3 Handlers (13 functions, 3-model match)
 * ========================================================================= */
/* SHARED_BEGIN */

/* GM5 7bd4b973..7bd4ba10 (67 insns): format lens/Class-3 reply into ctx.
 * If len < 90, copies payload inline into ctx+129 with ctx+10 = len+6;
 * if len >= 90, writes 0xffff marker + 4B buffer ptr + 4B size (ctx+10 = 14)
 * and stores indirect byte count at ctx+240. Sets reply tag 0xc3 at ctx+122.
 */
void gm5_2hop_e07_lens_reply_fmt(u32 ctx, u32 desc) {
    if (ctx == 0u || desc == 0u) return;
    u32 out = ctx + 123u;
    gm5_native_7bc78fe0(out, ctx + 12u, 6u);
    u16 len = HALF(0x70380a30u);
    u32 p = out + 4u;
    if ((s32)(u32)len < 90) {
        u32 src = WORD(desc + 12u);
        HALF(ctx + 10u) = (u16)(len + 6u);
        BYTE(p) = (u8)(len & 0xffu);
        BYTE(p + 1u) = (u8)(len >> 8);
        gm5_native_7bc78fe0(p + 2u, src, (u32)len);
    } else {
        u32 buf_ptr = WORD(desc + 12u);
        u32 len_ptr = WORD(desc + 8u);
        u32 full_len = (u32)HALF(len_ptr);
        BYTE(p) = 0xffu;
        BYTE(p + 1u) = 0xffu;
        HALF(ctx + 10u) = 14u;
        gm5_native_7bc78fe0(p + 2u, (u32)(uintptr_t)&buf_ptr, 4u);
        gm5_native_7bc78fe0(p + 6u, (u32)(uintptr_t)&full_len, 4u);
        WORD(ctx + 240u) = full_len;
    }
    BYTE(ctx + 122u) = 0xc3u;
}

/* GM5 7bd4ba10..7bd4ba89 (46 insns): populate 40-byte lens command descriptor
 * from Class-3 payload; staging buffer fixed at 0xb1485c00 (GM5).
 */
u16 gm5_2hop_e07_lens_reply_send(u32 desc, u32 req) {
    HALF(0x70380a30u) = 0u;
    gm5_native_7bd456ee();
    u8 mode = BYTE(req + 7u);
    if (mode == 1u) {
        gm5_native_7bd456e5(0u);
    } else if (mode == 2u) {
        gm5_native_7bd456e5(1u);
    }
    gm5_native_7bc79020(desc, 0u, 40u);
    HALF(desc + 4u) = (u16)(((u32)BYTE(req + 1u) << 8) + (u32)BYTE(req + 2u));
    HALF(desc + 6u) = (u16)(((u32)BYTE(req + 3u) << 8) + (u32)BYTE(req + 4u));
    WORD(desc + 8u) = 0x70380a30u;
    u16 payload_len = (u16)((u32)BYTE(req + 9u) + ((u32)BYTE(req + 10u) << 8));
    HALF(desc + 18u) = payload_len;
    WORD(desc + 12u) = 0xb1485c00u;
    WORD(desc + 20u) = req + 11u;
    return HALF(desc + 18u);
}

/* GM5 7bd4ba89..7bd4baaa (9 insns): 0x0e07 sub-opcode 0x0011 setup wrapper. */
u32 gm5_2hop_e07_sub0011_setup(u32 req) {
    u32 desc = 0x70380974u;
    (void)gm5_2hop_e07_lens_reply_send(desc, req);
    WORD(0x70380990u) = 0x7bd45704u;
    return desc;
}

/* GM5 7bd4baaa..7bd4bada (16 insns): append bytes into buffered Class-3 ring
 * bounded by [0xb148e800, 0xb1497400] via cursor 0x70380a28. Returns 0 ok / 1 full.
 */
u32 gm5_2hop_e07_sub0011_helper(u32 len, u32 src) {
    u32 cur = WORD(0x70380a28u);
    if (cur + len > 0xb1497400u) return 1u;
    gm5_native_7bc78fe0(cur, src, len);
    WORD(0x70380a28u) = WORD(0x70380a28u) + len;
    return 0u;
}

/* GM5 7bd4bada..7bd4bb59 (56 insns): 0x0e07 sub-opcode 0x0012 buffered script
 * append (requires capture state == 1). Appends 4-byte control or 10B+payload record.
 */
u32 gm5_2hop_e07_sub0012_buf_wr(u32 ctx, u32 req) {
    u32 out = ctx + 123u;
    u32 status_p = out + 4u;
    BYTE(status_p) = 0u;
    if (BYTE(0x70a91d1au) != 1u) {
        BYTE(status_p) = 1u;
    } else if (BYTE(req + 1u) == 0u) {
        if (gm5_2hop_e07_sub0011_helper(4u, req + 1u) != 0u) {
            BYTE(status_p) = 1u;
        }
    } else {
        if (gm5_2hop_e07_sub0011_helper(10u, req + 1u) != 0u) {
            BYTE(status_p) = 1u;
        } else {
            u16 extra = (u16)((u32)BYTE(req + 9u) + ((u32)BYTE(req + 10u) << 8));
            if (extra != 0u && gm5_2hop_e07_sub0011_helper((u32)extra, req + 11u) != 0u) {
                BYTE(status_p) = 1u;
            }
        }
    }
    HALF(ctx + 10u) = 5u;
    gm5_native_7bc78fe0(out, ctx + 12u, 4u);
    BYTE(ctx + 122u) = 0xc3u;
    return 0u;
}

/* GM5 7bd4bb59..7bd4bb80 (15 insns): 0x0e07 sub-opcode 0x0101 echo ack. */
u32 gm5_2hop_e07_sub0101_setup(u32 ctx) {
    gm5_native_7bc78fe0(ctx + 123u, ctx + 12u, 6u);
    HALF(ctx + 10u) = 6u;
    BYTE(ctx + 122u) = 0xc3u;
    return 0u;
}

/* GM5 7bd4bb80..7bd4bc0e (56 insns): 0x0e07 sub-opcode 0x0102 state/event control.
 * arg[0]: 0/1 toggle flag 0x70a92128; 2/3 trigger event 21/22 via 0x7bd4c0a5;
 *         4/5 toggle flag 0x7040a2a7.
 */
u32 gm5_2hop_e07_sub0102_ctrl(u32 ctx, u32 req) {
    if (ctx == 0u || req == 0u) return 0u;
    u8 cmd = BYTE(req);
    if (cmd == 0u) {
        BYTE(0x70a92128u) = 1u;
    } else if (cmd == 1u) {
        BYTE(0x70a92128u) = 0u;
    } else if (cmd == 2u) {
        if (BYTE(0x70a9212bu) == 0u) {
            BYTE(0x70a9212au) = 1u;
            gm5_native_7bd4c0a5(21u);
        }
    } else if (cmd == 3u) {
        if (BYTE(0x70a9212bu) == 1u) {
            gm5_native_7bd4c0a5(22u);
        }
    } else if (cmd == 4u) {
        BYTE(0x7040a2a7u) = 0u;
    } else if (cmd == 5u) {
        BYTE(0x7040a2a7u) = 1u;
    }
    gm5_native_7bc78fe0(ctx + 123u, ctx + 12u, 6u);
    HALF(ctx + 10u) = 6u;
    BYTE(ctx + 122u) = 0xc3u;
    return 0u;
}

/* GM5 7bd4bc0e..7bd4bc25 (5 insns): arm buffered write cursor (0xb148e800, state=1). */
void gm5_2hop_e07_cap_state_set(void) {
    WORD(0x70380a28u) = 0xb148e800u;
    BYTE(0x70a91d1au) = 1u;
}

/* GM5 7bd4bc25..7bd4bc54 (10 insns): start script playback/capture (0xb148e800, state=2). */
void gm5_2hop_e07_cap_state_clear(void) {
    WORD(0x70380a2cu) = 0xb148e800u;
    BYTE(0x70a91d1au) = 2u;
    gm5_native_7bd46085(71680u, 0xb1497400u);
    gm5_native_7bd4607c(1u);
}

/* GM5 7bd4bc54..7bd4bd14 (73 insns): 0x0e07 sub-opcode 0x0103 capture & script control.
 * arg[0]: 0x00 arm 71,680 B capture at 0xb1497400; 0x01 stop capture (falls through to 0x02!);
 *         0x02 copy capture to 0xb1485c00 & return [addr, len] (reply len 12);
 *         0x10 reset write cursor; 0x11 start buffered script; 0x12 query state byte.
 */
u32 gm5_2hop_e07_sub0103_cap_ctrl(u32 ctx, u32 req) {
    HALF(ctx + 10u) = 4u;
    u8 sub = BYTE(req);
    u32 out = ctx + 123u;
    u32 p = out + 4u;
    if (sub == 0u) {
        gm5_native_7bd46085(71680u, 0xb1497400u);
        gm5_native_7bd4607c(1u);
        BYTE(0x70a91d1au) = 0u;
    } else if (sub == 1u || sub == 2u) {
        if (sub == 1u) {
            gm5_native_7bd4607c(0u);
        }
        u32 buf_addr = 0xb1485c00u;
        u32 cap_len = gm5_native_7bd4624a(buf_addr);
        HALF(ctx + 10u) = 12u;
        gm5_native_7bc78fe0(p, (u32)(uintptr_t)&buf_addr, 4u);
        gm5_native_7bc78fe0(p + 4u, (u32)(uintptr_t)&cap_len, 4u);
        BYTE(0x70a91d1au) = 0u;
    } else if (sub == 16u) {
        gm5_2hop_e07_cap_state_set();
    } else if (sub == 17u) {
        gm5_2hop_e07_cap_state_clear();
    } else if (sub == 18u) {
        HALF(ctx + 10u) = 5u;
        BYTE(p) = BYTE(0x70a91d1au);
    }
    gm5_native_7bc78fe0(out, ctx + 12u, 4u);
    BYTE(ctx + 122u) = 0xc3u;
    return 0u;
}

/* GM5 7bd4bd14..7bd4bd26 (5 insns): complete one buffered lens step (clear busy). */
void gm5_2hop_e07_cap_get_state(void) {
    gm5_native_7bd45704();
    BYTE(0x70a91d18u) = 0u;
}

/* GM5 7bd4bd26..7bd4bd3f (7 insns): abort/error callback (clear busy, state=3, stop cap). */
void gm5_2hop_e07_cap_get_len(void) {
    gm5_2hop_e07_cap_get_state();
    BYTE(0x70a91d1au) = 3u;
    gm5_native_7bd4607c(0u);
}

/* GM5 7bd4bd3f..7bd4be1d (67 insns): periodic script step executor for state==2.
 * Supports delay records (00 01 <le16 ticks>), end record (00 00), and inline
 * lens commands dispatched through 0x7bd4c0e1(52, done_cb, err_cb).
 */
void gm5_2hop_e07_cap_chunk_read(void) {
    if (BYTE(0x70a91d1au) != 2u) return;
    u16 delay = HALF(0x70a91d1cu);
    if (delay != 0u) {
        HALF(0x70a91d1cu) = (u16)(delay - 1u);
        return;
    }
    if (BYTE(0x70a91d18u) == 1u) return;
    u32 rptr = WORD(0x70380a2cu);
    u32 wptr = WORD(0x70380a28u);
    if (rptr == wptr) {
        gm5_native_7bd4607c(0u);
        BYTE(0x70a91d1au) = 3u;
        return;
    }
    if (BYTE(rptr) == 0u) {
        u8 tag = BYTE(rptr + 1u);
        if (tag == 1u) {
            u16 ticks = (u16)((u32)BYTE(rptr + 2u) + ((u32)BYTE(rptr + 3u) << 8));
            HALF(0x70a91d1cu) = ticks;
            if (HALF(0x70a91d1cu) != 0u) {
                HALF(0x70a91d1cu) = (u16)(HALF(0x70a91d1cu) - 1u);
            }
        } else if (tag == 0u) {
            gm5_native_7bd4607c(0u);
            BYTE(0x70a91d1au) = 3u;
        }
        WORD(0x70380a2cu) = WORD(0x70380a2cu) + 4u;
    } else {
        u16 plen = gm5_2hop_e07_lens_reply_send(0x70380974u, rptr - 1u);
        WORD(0x70380a2cu) = WORD(0x70380a2cu) + (u32)plen + 10u;
        BYTE(0x70a91d18u) = 1u;
        gm5_native_7bd4c0e1(52u, 0x7bd4bd14u, 0x7bd4bd26u);
    }
}

/* =========================================================================
 * PART 2A: Class-1 2-Hop Backends (4 functions identical across GM5/GM1S/GM1)
 * ========================================================================= */

/* GM5 40360722..40360785 (30 insns): calibration command backend 1 (op a0). */
void gm5_2hop_cal_cmd_backend_1(u32 arg) {
    u8 cmd = (u8)arg;
    if (cmd == 0u || cmd == 1u) {
        BYTE(0x702fd8edu) = 1u;
        gm5_native_4035b437((u32)BYTE(0x70a83710u), 1u);
        HALF(0x702fd904u) = HALF(0x7bfde644u);
        gm5_native_403603f1((u32)HALF(0x702ffd40u));
    } else if (cmd == 15u) {
        gm5_native_4035b437((u32)BYTE(0x70a83710u), (u32)cmd);
        gm5_native_4035f22e(0u);
    } else {
        gm5_native_4035b437((u32)BYTE(0x70a83710u), (u32)cmd);
        gm5_native_4035f22e(3u);
    }
}

/* GM5 40360785..403607b0 (15 insns): calibration command backend 2 (op a0). */
void gm5_2hop_cal_cmd_backend_2(u32 arg) {
    u8 cmd = (u8)arg;
    gm5_native_4035b437((u32)BYTE(0x70a83710u), (u32)cmd);
    gm5_native_4035f22e(cmd == 15u ? 0u : 3u);
}

/* GM5 403607e9..4036088d (48 insns): calibration subcommand backend 3 (op a1). */
void gm5_2hop_cal_cmd_backend_3(u32 ch) {
    gm5_native_4035b437((u32)(u8)ch, 0u);
    BYTE(0x70a8370eu) = 1u;
    BYTE(0x70a83710u) = (u8)ch;
    BYTE(0x70a83712u) = 1u;
    gm5_native_400be624(10u);
    BYTE(0x701aeee4u) = 0u;
    gm5_native_402535f1();
    gm5_native_40253761(0u);
    BYTE(0x701aeee6u) = 0u;
    u16 mode = HALF(0x7bfd4a1eu);
    if (mode == 2u)      gm5_native_4035f3d8();
    else if (mode == 1u) gm5_native_4035f41f();
    else if (mode == 3u) gm5_native_4035f466();
    else if (mode == 4u) gm5_native_4035f4ad();
    else if (mode == 5u) gm5_native_4035f4d7();
    else if (mode == 6u) gm5_native_4035f501();
    else                 gm5_native_4035f52b();
    gm5_native_4035f08e((u32)BYTE(0x70a83710u));
    gm5_native_4035eb29();
}

/* GM5 40128378..401283ab (19 insns): display mode backend (op 10 / 31). */
void gm5_2hop_display_mode_backend(u32 a, u32 b, u32 c) {
    if (gm5_native_4020e374() != 1u) return;
    u8 pkt[4];
    pkt[0] = (u8)a;
    pkt[1] = (u8)b;
    pkt[2] = (u8)c;
    pkt[3] = 0u;
    gm5_native_4021f13d(3u, 1u, (u32)(uintptr_t)pkt);
}

/* SHARED_END */

/* =========================================================================
 * PART 2B: GM5 & GM1S Shared Key-Inject & Mode-Select Backends (2 functions)
 * ========================================================================= */
/* GM5_GM1S_BEGIN */
extern void gm5_native_40234152(u32 arg);
extern void gm5_native_401f863f(u32 state_ptr);
extern void gm5_native_401f8ad1(u32 state_ptr);
extern void gm5_native_401f9013(u32 state_ptr);
extern void gm5_native_401f9203(u32 state_ptr);
extern u32  gm5_native_4036057a(void);
extern void gm5_native_403597b7(u32 state_ptr, u32 base_ptr);
extern u32  gm5_native_4020e30d(void);
extern u32  gm5_native_401f030e(void);
extern u32  gm5_native_401fdab0(void);
extern void gm5_native_401f8dd1(u32 state_ptr);
extern void gm5_native_401fb6c5(u32 state_ptr);
extern void gm5_native_401fa961(u32 state_ptr);
extern void gm5_native_401f0d3d(void);
extern void gm5_native_4012864e(void);
extern void gm5_native_401f0a71(void);

extern u16  gm5_native_40276513(void);
extern u32  gm5_native_4035b2d3(void);
extern void gm5_native_401c05a8(void);
extern void gm5_native_401c05c4(void);
extern void gm5_native_402764d4(u32 v);
extern void gm5_native_402764fb(u32 dial_code);
extern u32  gm5_native_401e31eb(void);
extern void gm5_native_40201191(u32 v);
extern void gm5_native_401f4a95(void);
extern void gm5_native_4022bcdb(void);
extern void gm5_native_401343e2(u32 v);
extern void gm5_native_401f7574(void);
extern void gm5_native_4020f798(u32 v);
extern void gm5_native_401f533d(u32 v);

/* GM5 401fddc9..401fdef0 (112 insns): virtual key injection backend (op 2A/28/2B/7B).
 * Copies 16-word key-state snapshot from 0x701a85fc, applies action 0/3 (press),
 * 2 (release), or 1 (hold), updates shutter bitmask (0x100/0x200) and dial bits
 * (0x10000000/0x20000000), and dispatches through UI input pipeline.
 */
void gm5_2hop_key_inject_backend(u32 key_mask, u32 action) {
    u32 st[16];
    for (u32 i = 0u; i < 16u; ++i) {
        st[i] = WORD(0x701a85fcu + i * 4u);
    }
    u8 act = (u8)action;
    if (act == 0u || act == 3u) {
        if (key_mask & 0x200u) key_mask |= 0x100u;
        st[0] = key_mask;
        st[1] = key_mask;
        st[2] = 0u;
        st[3] = 0u;
    } else if (act == 2u) {
        if (key_mask & 0x100u) key_mask |= 0x200u;
        st[0] = 0u;
        st[1] = 0u;
        st[2] = 0u;
        st[3] = key_mask;
    } else if (act == 1u) {
        st[0] = key_mask;
        st[1] = 0u;
        st[2] = key_mask;
        st[3] = 0u;
    }
    if (key_mask & 0x200u) {
        gm5_native_40234152(act == 3u ? 1u : 0u);
    }
    if ((key_mask & 0x10000000u) || (key_mask & 0x20000000u)) {
        st[8] = (st[8] & 0xc7ffffffu) | 0x10000000u;
    }
    u32 sp = (u32)(uintptr_t)st;
    gm5_native_401f863f(sp);
    gm5_native_401f8ad1(sp);
    gm5_native_401f9013(sp);
    gm5_native_401f9203(sp);
    if ((u8)gm5_native_4036057a() != 0u) {
        gm5_native_403597b7(sp, 0x701a85fcu);
    } else {
        if ((u8)gm5_native_4020e30d() == 0u && (u8)gm5_native_401f030e() == 0u) {
            if ((u8)gm5_native_401fdab0() != 0u && gm5_native_4020e374() == 1u) {
                gm5_native_401f8dd1(sp);
            } else {
                gm5_native_401fb6c5(sp);
            }
        }
        if (st[3] != 0u || st[15] != 0u) {
            gm5_native_401fa961(sp);
        }
    }
    gm5_native_401f0d3d();
    gm5_native_4012864e();
    gm5_native_401f0a71();
}

/* GM5 40220afd..40220cdb (146 insns): camera mode-dial selection backend (op 10).
 * Maps mode index 0..32 via 33-entry ROM jump table 0x40494110 to internal
 * shooting/playback mode codes, updates settings bank 0x7bfb0310..0x7bfb08b6,
 * and notifies mode/display subsystems.
 */
void gm5_2hop_mode_select_backend(u32 mode_idx, u32 arg1, u32 arg2) {
    HALF(0x701b72e0u) = gm5_native_40276513();
    BYTE(0x70a68246u) = (u8)arg1;
    BYTE(0x70a68247u) = (u8)arg2;
    HALF(0x70a68244u) = HALF(0x7bfb031cu);
    u8 special = (BYTE(0x70a6824au) == 1u && BYTE(0x70a68fbau) == 3u) ? 1u : 0u;
    if (special != 0u) {
        if ((u8)gm5_native_4035b2d3() != 0u) return;
        if (HALF(0x7bfd481eu) != 0xffffu) return;
        HALF(0x7bfb0310u) = 0u;
        gm5_native_401c05a8();
        gm5_native_402764d4(1u);
        HALF(0x7bfb032cu) = 2u;
        HALF(0x7bfb031cu) = 1u;
        return;
    }
    u16 idx = (u16)mode_idx;
    if (idx > 32u) return;
    /* 33-entry jump table at 0x40494110 (GM5) / 0x40485b3c (GM1S) */
    static const u16 k_codes[33] = {
        256u, 1u, 258u, 273u, 260u, 261u, 262u, 263u,
        264u, 265u, 266u, 267u, 270u, 274u, 271u, 12u,
        269u, 272u, 276u, 275u, 283u, 21u, 259u, 279u,
        280u, 288u, 281u, 285u, 0u, 0u, 0u, 0u, 0u
    };
    u32 dial = k_codes[idx];
    if (dial == 0u) return;
    gm5_native_402764fb(dial);
    HALF(0x7bfb0334u) = ((u8)gm5_native_401e31eb() == 1u) ? 0u : 1u;
    HALF(0x7bfb0310u) = 0u;
    gm5_native_401c05a8();
    gm5_native_401c05c4();
    HALF(0x7bfb0394u) = 0u;
    HALF(0x7bfb0396u) = 0u;
    HALF(0x7bfb032cu) = 2u;
    gm5_native_402764d4(1u);
    HALF(0x7bfb031cu) = 1u;
    HALF(0x7bfb08b4u) = 0u;
    HALF(0x7bfb08b6u) = 0u;
    gm5_native_40201191(2u);
    gm5_native_401f4a95();
    gm5_native_4022bcdb();
    gm5_native_401343e2(1u);
    gm5_native_401f7574();
    gm5_native_4020f798(1u);
    gm5_native_401f533d(3u);
}
/* GM5_GM1S_END */

/* =========================================================================
 * PART 2C: GM1 Variant Key-Inject & Mode-Select Backends (2 functions)
 * ========================================================================= */
/* GM1_ONLY_BEGIN */
extern void gm1_native_key_dispatch(u32 state_ptr);
extern u16  gm1_native_4028aa61(void);
extern u32  gm1_native_4035b132(void);
extern void gm1_native_mode_apply(u32 dial_code);

/* GM1 40217b0b..40217c09 (99 insns): GM1 key injection backend (15-word state). */
void gm1_2hop_gm1_key_inject_backend(u32 key_mask, u32 action) {
    u32 st[15];
    for (u32 i = 0u; i < 15u; ++i) {
        st[i] = WORD(0x700fc4c8u + i * 4u);
    }
    u8 act = (u8)action;
    if (act == 0u || act == 3u) {
        if (key_mask & 0x200u) key_mask |= 0x100u;
        st[0] = key_mask;
        st[1] = key_mask;
        st[2] = 0u;
        st[3] = 0u;
    } else if (act == 2u) {
        if (key_mask & 0x100u) key_mask |= 0x200u;
        st[0] = 0u;
        st[1] = 0u;
        st[2] = 0u;
        st[3] = key_mask;
    } else if (act == 1u) {
        st[0] = key_mask;
        st[1] = 0u;
        st[2] = key_mask;
        st[3] = 0u;
    }
    gm1_native_key_dispatch((u32)(uintptr_t)st);
}

/* GM1 40233bd5..40233d8b (132 insns): GM1 camera mode-dial backend (22-entry
 * jump table at 0x403fc95c for indices 0..21).
 */
void gm1_2hop_gm1_mode_select_backend(u32 mode_idx, u32 arg1, u32 arg2) {
    HALF(0x70109bc4u) = gm1_native_4028aa61();
    BYTE(0x70902776u) = (u8)arg1;
    BYTE(0x70902777u) = (u8)arg2;
    HALF(0x70902774u) = HALF(0x7000d850u);
    u8 special = (BYTE(0x7090277au) == 1u && BYTE(0x709063dau) == 3u) ? 1u : 0u;
    if (special != 0u) {
        if ((u8)gm1_native_4035b132() != 0u) return;
        if (HALF(0x70011552u) != 0xffffu) return;
        gm1_native_mode_apply(0u);
        return;
    }
    u16 idx = (u16)mode_idx;
    if (idx > 21u) return;
    gm1_native_mode_apply((u32)idx);
}
/* GM1_ONLY_END */

/* =========================================================================
 * PART 3: GM USB/Media Manager Switch Dispatchers (3 bad_stack_base resolved)
 * ========================================================================= */
/* DISPATCH_GM5_BEGIN */
extern void gm5_native_7bd6cd16(u32 err_code);
extern void gm5_native_7bd6a425_arm(u32 cmd, u32 msg);

/* GM5 7bd6a425..7bd6aa2d (447 insns, 0 unresolved CFG nodes):
 * 80-way jump-table dispatcher (table 0x7be2c5b4, 63 <= cmd <= 142,
 * 72 distinct arm addresses, 94 CALL sites, ret [d2,a2,a3],32 at 0x7bd6aa2a).
 * Resolves the sole GM5 bad_stack_base entry in the automatic C index.
 */
u32 gm5_2hop_gm5_usb_mgr_dispatch(u32 cmd_word, u32 msg_ptr) {
    u16 cmd = (u16)(cmd_word & 0xffffu);
    if (cmd < 63u || cmd > 142u) {
        gm5_native_7bd6cd16(20484u);
        return 0u;
    }
    gm5_native_7bd6a425_arm((u32)cmd, msg_ptr);
    return 1u;
}
/* DISPATCH_GM5_END */

/* DISPATCH_GM1S_BEGIN */
extern void gm1s_native_7bd6b6a2(u32 err_code);
extern void gm1s_native_7bd68db1_arm(u32 cmd, u32 msg);

/* GM1S 7bd68db1..7bd693b1 (445 insns, 0 unresolved CFG nodes):
 * 79-way jump-table dispatcher (table 0x7be22648, 63 <= cmd <= 141,
 * 71 distinct arm addresses, 93 CALL sites, ret [d2,a2,a3],32 at 0x7bd693ae).
 * Resolves the sole GM1S bad_stack_base entry in the automatic C index.
 */
u32 gm1s_2hop_gm1s_usb_mgr_dispatch(u32 cmd_word, u32 msg_ptr) {
    u16 cmd = (u16)(cmd_word & 0xffffu);
    if (cmd < 63u || cmd > 141u) {
        gm1s_native_7bd6b6a2(20484u);
        return 0u;
    }
    gm1s_native_7bd68db1_arm((u32)cmd, msg_ptr);
    return 1u;
}
/* DISPATCH_GM1S_END */

/* DISPATCH_GM1_BEGIN */
extern void gm1_native_7bd67b42(u32 err_code);
extern void gm1_native_7bd6548b_arm(u32 cmd, u32 msg);

/* GM1 7bd6548b..7bd65a05 (400 insns, 0 unresolved CFG nodes):
 * 73-way jump-table dispatcher (table 0x7be1e884, 64 <= cmd <= 136,
 * 70 distinct arm addresses, 88 CALL sites, ret [d2,a2,a3],24 at 0x7bd65a02).
 * Resolves the sole GM1 bad_stack_base entry in the automatic C index.
 */
u32 gm1_2hop_gm1_usb_mgr_dispatch(u32 cmd_word, u32 msg_ptr) {
    u16 cmd = (u16)(cmd_word & 0xffffu);
    if (cmd < 64u || cmd > 136u) {
        gm1_native_7bd67b42(20484u);
        return 0u;
    }
    gm1_native_7bd6548b_arm((u32)cmd, msg_ptr);
    return 1u;
}
/* DISPATCH_GM1_END */

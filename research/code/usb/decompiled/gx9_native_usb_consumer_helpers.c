/* Reviewed original GX9 1.4 ARM/Thumb queued USBMNT consumer, action helpers,
 * direct USB/EEPROM helpers, and camera-queue root C reconstruction.
 *
 * Covers 29 complete functions in program.plaintext.bin (0x03e80000):
 * - Cluster A (1 function, 0x0416fa08..0x0416fa76):
 *     Camera-queue USB root (GX9's sole bad_stack_base entry in the automatic
 *     C export, caused by tail-branching to the shared epilogue pop {r4-r8,pc}
 *     at 0x0416f4f0).
 * - Cluster B (21 functions, 0x041f04cc..0x041f14d8, 0x041f2db6, 0x041fdebe):
 *     Complete GX9 USBMNT queued consumer suite: key/mode table_lookup, op 10
 *     mode select, op 2a key inject & sub-helper, local B0 (03/01, 08/08,
 *     08/09, 08/0d, 09/1c p1..p6), op B2 (kinds 04/0f with 0x00ffffff sentinel
 *     after sync gate 0x042601c6), main 34-branch opcode consumer (0x041f0efe),
 *     A9 save-done callback, op 79 reply callback, flag-16 check callback,
 *     context state getter, marker/status reply wrapper, op 45 service exec,
 *     op A9 gate (count==2 && sel==1), op 53 aspect/format set, op 7f helper,
 *     IRQ-masked 4096-word trace-ring writer, and B0 (03,01) query helper.
 * - Cluster C (7 functions, 0x041ff9de..0x041ffeca):
 *     Semaphore-0xcc-guarded direct USB/EEPROM command/register/transfer
 *     helpers (commands 0xf1/0xf2/0xf3/0xf4 over shared command block).
 *
 * Static Capstone disassembly and C11 syntax compilation only; not rebuildable
 * firmware and not a claim of runtime or hardware execution equivalence.
 */
#include <stdint.h>

typedef uint8_t  u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef int32_t  s32;

typedef struct { u32 key; u32 value; } gx9_kv_t;

/* External GX9 program / RTOS callees */
extern u32  gx9_cam_check_18dfde(void);                                /* 0x0418dfde */
extern void gx9_cam_route_16ef98(void);                                /* 0x0416ef98 */
extern void gx9_usb_reply_complete(u8 *msg);                           /* 0x042604e6 */
extern void gx9_usb_flag16_action(void);                               /* 0x04260490 */
extern void gx9_usb_sync_gate(void);                                   /* 0x042601c6 */
extern void gx9_usb_sync_post_e003(u32 dst, u32 src, u32 mod, u32 ev,
                                   void *payload);                     /* 0x0421acec */
extern u32  gx9_rtos_sem_wait(u32 sem_id);                             /* 0x041b1da8 */
extern u32  gx9_rtos_sem_sig(u32 sem_id);                              /* 0x041b4c70 */
extern void gx9_rtos_memzero_or_lock(u32 a, u32 b);                    /* 0x048b08d8 */
extern void gx9_rtos_event_post_a(u32 a, void *b);                     /* 0x048b08e0 */
extern void gx9_rtos_event_post_b(u32 a, u32 b);                       /* 0x048b08e4 */
extern void gx9_rtos_event_post_c(u32 a, u32 b);                       /* 0x048b08e8 */
extern u32  gx9_mode_apply_00e7b6(u32 mode);                           /* 0x0400e7b6 */
extern u32  gx9_mode_commit_1b204c(u32 v);                             /* 0x041b204c */
extern u32  gx9_key_state_144da6(void);                                /* 0x04144da6 */
extern void gx9_key_dispatch_144e0c(u32 a, u32 b);                     /* 0x04144e0c */
extern void gx9_ui_refresh_265702(void);                               /* 0x04265702 */
extern u32  gx9_b0_query_002bfe(void);                                 /* 0x04002bfe */
extern void gx9_b0_act_17086e(u32 v);                                  /* 0x0417086e */
extern void gx9_b0_act_170884(void);                                   /* 0x04170884 */
extern void gx9_b2_act_246c2e(u32 v);                                  /* 0x04246c2e */
extern void gx9_b2_act_27f268(u32 a, u32 b);                           /* 0x0427f268 */
extern u32  gx9_b2_kind0f_api(u32 rw, u32 sub, u32 arg);               /* 0x04171d48 */
extern u32  gx9_deferred_action_7(u32 a, u32 b);                       /* 0x0409f4a4 */
extern u32  gx9_service_exec_2f2274(u32 a);                            /* 0x042f2274 */
extern void gx9_service_post_237448(u32 a);                            /* 0x04237448 */
extern void gx9_aspect_set_015e72(u32 mask, u32 val);                  /* 0x04015e72 */
extern u32  gx9_op7f_query_25b32a(u32 id);                             /* 0x0425b32a */
extern u32  gx9_b0_cond_1a59be(u8 a, u32 b);                           /* 0x041a59be */
extern u32  gx9_b0_cond_1a5988(void);                                  /* 0x041a5988 */
extern u32  gx9_b0_cond_1a7d18(u32 v);                                 /* 0x041a7d18 */
extern u32  gx9_b0_cond_1a6214(u8 a, u32 b);                           /* 0x041a6214 */
extern void gx9_b0_commit_025ab0(void);                                /* 0x04025ab0 */
extern void gx9_irq_disable_3faffae(void);                             /* 0x03faffae */
extern void gx9_irq_enable_3fb4154(void);                              /* 0x03fb4154 */
extern u32  gx9_direct_low_init(void);                                 /* 0x041ff876 */
extern void gx9_direct_low_gate(u32 en);                               /* 0x041ff868 */
extern u32  gx9_direct_low_read(u32 a, u32 b, u32 c);                  /* 0x041ff894 */
extern u32  gx9_direct_low_write(u32 a, u32 b, u32 c);                 /* 0x041ff95a */
extern u32  gx9_direct_low_wait(void);                                 /* 0x03fb43b0 */
extern u32  gx9_memcmp_usbmnt(const void *a, const void *b, u32 n);    /* 0x04326ab4 */

/* Shared GX9 RAM state */
extern u8   g_cam_usb_ctx[0x80];             /* 0x05ece344 */
extern u8   g_cons_ctx[0x40];                /* 0x05ec6ff0 (+0x0c=state, +0x10=op79_msg, +0x14=a9/save_msg, +0x18=b0_08, +0x1c=b0_09, +0x20=evt_buf) */
extern u8   g_sys_mode_block[0x40];          /* 0x06126b28 (+0x00=tick, +0x16=flag16, +0x34=mode_95) */
extern u32  g_sys_tick_word;                 /* 0x06126b28 */
extern u16  g_sys_mode_95;                   /* 0x06126b5c */
extern u16  g_eep_a9_word;                   /* 0x03ef88cc */
extern u16  g_eep_shutter_28;                /* 0x03ef88c4 */
extern u8   g_eep_54_a;                      /* 0x03eaf065 */
extern u32  g_eep_58_a;                      /* 0x03eaf498 */
extern u16  g_eep_71_word;                   /* 0x03eab822 */
extern u16  g_trace_ring_idx;                /* _DAT_041f2f3c */
extern u32 *g_trace_ring_base;               /* _DAT_041f2f40 */
extern u8   g_direct_usb_inited;             /* _DAT_041ffc70 */
extern u32  g_direct_usb_cmd[4];             /* _DAT_041ffc6c */
extern u8   g_b0_state_a[0x80];              /* _DAT_041fe148 */
extern u8   g_b0_state_b[0x40];              /* _DAT_041fe14c */
extern u8   g_b0_state_c[0x900];             /* _DAT_041fe150 */
extern u32  g_b0_flag_4ac;                   /* _DAT_041aff1c + 0x4ac */
extern u16  g_aspect_word_a;                 /* _DAT_040160f0 */
extern u16  g_aspect_word_b;                 /* _DAT_040160f8 + 0x70 */
extern u16  g_op7f_result;                   /* _DAT_041f1500 */

/* Forward declarations */
u32  gx9_cons_get_ctx_state(void);
void gx9_cons_event_complete(u32 code);
void gx9_cons_reply_marker_st(u8 *msg, u8 marker, u8 status);
void gx9_cons_trace_ring_write(u32 a0, u32 a1, u32 a2, u32 a3);

/* =========================================================================
 * Cluster A: Camera-Queue USB Root (0416fa08..0416fa76) — fixes bad_stack_base
 * ========================================================================= */

/* 0416fa08..0416fa76 (tails to shared pop {r4-r8, pc} at 0x0416f4f0) */
void gx9_cam_q_usb_root_416fa08(u8 *pair) {
    u8 *dst = g_cam_usb_ctx + 0x3c;
    if (pair != 0) {
        g_cam_usb_ctx[0x3c] = pair[0];
        g_cam_usb_ctx[0x3d] = pair[1];
    } else {
        dst[0] = 0x0fu;
        dst[1] = 0u;
    }
    if (g_cam_usb_ctx[0x1b] != 1u) {
        if (gx9_cons_get_ctx_state() != 0u) {
            gx9_cons_event_complete(dst[0]);
            return;
        }
        gx9_usb_reply_complete(pair);
        return;
    }
    if (gx9_cam_check_18dfde() == 0u) {
        gx9_cam_route_16ef98();
        return;
    }
    if (g_cam_usb_ctx[0x1d] == 0x51u && dst[1] == 2u) {
        *(u32 *)(g_cam_usb_ctx + 0x60) = 0u;
    }
    g_cam_usb_ctx[0x21] = 1u;
    /* Returns through shared epilogue at 0x0416f4f0: pop {r4-r8, pc} */
}

/* =========================================================================
 * Cluster B: GX9 Queued USBMNT Consumer & Action Helpers (041f04cc..041fdf16)
 * ========================================================================= */

/* 041f04cc..041f04ee */
u32 gx9_cons_table_lookup(u32 key, u32 *out_val, const gx9_kv_t *tbl, s32 count) {
    for (s32 i = 0; i < count; ++i) {
        if (tbl[i].key == key) {
            *out_val = tbl[i].value;
            return 1u;
        }
    }
    return 0u;
}

/* 041f04ee..041f0598 */
void gx9_cons_op10_mode_select(u8 *msg, const gx9_kv_t *mode_tbl, s32 n) {
    u32 mapped = 0u;
    u32 raw = *(u16 *)(msg + 12);
    if (gx9_cons_table_lookup(raw, &mapped, mode_tbl, n) != 0u) {
        gx9_mode_apply_00e7b6(mapped);
        gx9_mode_commit_1b204c(mapped);
    }
    gx9_usb_reply_complete(msg);
}

/* 041f0598..041f06d2 (5-way TBB @ 041f0634) */
void gx9_cons_op2a_key_inject(u8 *msg) {
    u8 sub = msg[12];
    if (gx9_key_state_144da6() == 0u) {
        gx9_cons_reply_marker_st(msg, 1u, 3u);
        return;
    }
    switch (sub) {
    case 0u: case 1u: case 2u: case 3u: case 4u:
        gx9_key_dispatch_144e0c(sub, *(u16 *)(msg + 14));
        gx9_ui_refresh_265702();
        break;
    default:
        break;
    }
    gx9_usb_reply_complete(msg);
}

/* 041f06d2..041f07ee (5-way TBB @ 041f0746) */
void gx9_cons_op2a_sub_helper(u8 *msg, const gx9_kv_t *key_tbl, s32 n) {
    u32 code = 0u;
    u32 sel = msg[12];
    if (gx9_cons_table_lookup(sel, &code, key_tbl, n) != 0u && sel < 5u) {
        gx9_key_dispatch_144e0c(code, *(u16 *)(msg + 14));
        gx9_ui_refresh_265702();
    }
    gx9_usb_reply_complete(msg);
}

/* 041f07ee..041f0890 (B0 kind 0x09 / action 0x1c payload 5) */
void gx9_cons_b0_09_1c_p5(u32 arg) {
    u8 *msg = (u8 *)(uintptr_t)*(u32 *)(g_cons_ctx + 0x1c);
    gx9_rtos_memzero_or_lock(arg, 0u);
    gx9_rtos_event_post_b(arg, 0u);
    gx9_rtos_event_post_c(arg, 0u);
    if (msg) gx9_usb_reply_complete(msg);
}

/* 041f0890..041f09ce (B0 kind 0x09 / action 0x1c payload 2) */
void gx9_cons_b0_09_1c_p2(u32 arg) {
    u8 *msg = (u8 *)(uintptr_t)*(u32 *)(g_cons_ctx + 0x1c);
    gx9_rtos_memzero_or_lock(arg, 1u);
    gx9_rtos_event_post_b(arg, 1u);
    gx9_rtos_event_post_c(arg, 1u);
    if (msg) gx9_usb_reply_complete(msg);
}

/* 041f09ce..041f0aba (8-way TBB @ 041f0a42, 6-way TBB @ 041f0a88) */
void gx9_cons_event_complete(u32 code) {
    *(u32 *)(g_cons_ctx + 0x0c) = 0u;
    u8 *msg = (u8 *)(uintptr_t)*(u32 *)(g_cons_ctx + 0x18);
    if (msg) {
        u8 act = msg[12];
        u16 pay = *(u16 *)(msg + 14);
        if (act == 8u && pay < 8u) {
            gx9_rtos_event_post_a(code, msg);
        } else if (act == 9u && pay < 6u) {
            gx9_rtos_event_post_a(code, msg);
        }
        gx9_usb_reply_complete(msg);
    }
}

/* 041f0aba..041f0cf0 (TBBs @ 041f0b70[8], 041f0bf4[6], 041f0c86[7]) */
void gx9_cons_local_b0(u8 *msg) {
    msg[122] = 0xb1u;
    u8 act = msg[12], kind = msg[13];
    u16 pay = *(u16 *)(msg + 14);
    if (kind == 0x03u && act == 0x01u) {
        u32 v = gx9_b0_query_002bfe();
        msg[123] = (u8)v; msg[124] = (u8)(v >> 8);
        gx9_usb_reply_complete(msg);
        return;
    }
    if (kind == 0x08u && (act == 0x08u || act == 0x09u)) {
        *(u32 *)(g_cons_ctx + 0x18) = (u32)(uintptr_t)msg;
        u8 *ev = g_cons_ctx + 0x20;
        ev[0] = 0x30u; ev[1] = 0xdbu; ev[2] = 0x00u; ev[5] = 0u; ev[6] = 0u;
        if (act == 0x08u && pay >= 1u && pay <= 6u) {
            *(u32 *)(g_cons_ctx + 0x0c) = 1u;
            ev[3] = (u8)((pay <= 2u) ? 2u : (pay <= 4u) ? 3u : 4u);
            gx9_cons_trace_ring_write(0x08000000u, 0x0000e003u, (u32)(uintptr_t)ev, g_sys_tick_word);
            gx9_usb_sync_post_e003(8u, 0xc1u, 0xe8u, 0x0000e003u, ev);
            return;
        }
        if (act == 0x08u && pay == 7u) { gx9_cons_event_complete(15u); return; }
        if (act == 0x09u && pay >= 1u && pay <= 4u) {
            *(u32 *)(g_cons_ctx + 0x0c) = 1u;
            ev[3] = (u8)((pay <= 2u) ? 0u : 1u);
            gx9_cons_trace_ring_write(0x08000000u, 0x0000e003u, (u32)(uintptr_t)ev, g_sys_tick_word);
            gx9_usb_sync_post_e003(8u, 0xc1u, 0xe8u, 0x0000e003u, ev);
            return;
        }
        if (act == 0x09u && pay == 5u) { gx9_cons_event_complete(15u); return; }
    } else if (kind == 0x08u && act == 0x0du && pay == 3u) {
        gx9_b0_act_170884();
        return;
    } else if (kind == 0x09u && act == 0x1cu) {
        *(u32 *)(g_cons_ctx + 0x1c) = (u32)(uintptr_t)msg;
        switch (pay) {
        case 1u: g_cons_ctx[0] = 1u; gx9_b0_act_17086e(255u); return;
        case 2u: gx9_cons_b0_09_1c_p2(255u); return;
        case 3u: if (g_cons_ctx[0] == 1u) { g_cons_ctx[0] = 255u; gx9_key_dispatch_144e0c(0x0100u, 0u); return; } break;
        case 4u: g_cons_ctx[1] = 1u; break;
        case 5u: gx9_cons_b0_09_1c_p5(255u); return;
        case 6u: g_cons_ctx[1] = 255u; break;
        default: break;
        }
    }
    *(u16 *)(msg + 10) = (u16)(*(u16 *)(msg + 10) + 2u);
    msg[123] = act; msg[124] = kind;
    gx9_usb_reply_complete(msg);
}

/* 041f0d00..041f0efe (TBBs @ 041f0e04[5], 041f0e88[5]) */
void gx9_cons_opb2_dispatch(u8 *msg) {
    gx9_usb_sync_gate();
    msg[122] = 0xb3u;
    u8 act = msg[12], kind = msg[13];
    if (kind == 0x04u) {
        u16 val = *(u16 *)(msg + 14);
        *(u16 *)(msg + 10) = 2u;
        if (act == 0x01u) {
            g_sys_mode_95 = val;
            gx9_b2_act_246c2e((val == 1u) ? 0x16u : 0u);
        } else if (act == 0x02u) {
            gx9_b2_act_27f268((val == 1u) ? 3u : 0u, 0u);
        }
        gx9_ui_refresh_265702();
        *(u16 *)(msg + 10) = 4u;
        msg[123] = act; msg[124] = kind;
        gx9_usb_reply_complete(msg);
        return;
    }
    if (kind == 0x0fu && (act == 0x01u || act == 0x02u)) {
        *(u16 *)(msg + 10) = 7u;
        for (u32 i = 0; i < 7u; ++i) msg[123u + i] = 0u;
        u8 sub = msg[14];
        msg[123] = act; msg[124] = kind; msg[125] = sub;
        u32 r = 0x00ffffffu;
        if (act == 0x01u) {
            if (sub == 0u || sub == 2u) r = gx9_b2_kind0f_api(0u, sub, 0u);
            else if (sub == 1u)         r = gx9_b2_kind0f_api(0u, 1u, 0u);
            else if (sub == 3u)         r = gx9_b2_kind0f_api(0u, 3u, *(u16 *)(msg + 15));
            else if (sub == 4u) {
                u16 sel = *(u16 *)(msg + 15); u8 p = msg[17];
                if (sel == 1u && p == 0u) r = gx9_b2_kind0f_api(0u, 4u, 1u);
                else if (sel == 2u && p >= 2u && p <= 15u) r = gx9_b2_kind0f_api(0u, 4u, p & 0x0fu);
                else { gx9_cons_reply_marker_st(msg, 1u, 3u); return; }
                if (r != 1u && r != 2u) { gx9_cons_reply_marker_st(msg, 1u, 2u); return; }
            } else { gx9_cons_reply_marker_st(msg, 1u, 3u); return; }
            if (r == 0x00ffffffu) { gx9_cons_reply_marker_st(msg, 1u, 2u); return; }
            msg[126] = (u8)r; msg[127] = (u8)(r >> 8);
            if (sub == 1u) { msg[128] = (u8)(r >> 16); msg[129] = (u8)(r >> 24); }
        } else {
            u8 b15 = msg[15], b16 = msg[16];
            if (sub == 0u && b15 <= 1u) r = gx9_b2_kind0f_api(1u, 0u, b15);
            else if (sub == 1u && ((b15 == 0u && b16 >= 2u && b16 <= 15u) || ((b15 == 1u || b15 == 2u) && b16 == 0u)))
                r = gx9_b2_kind0f_api(1u, 1u, ((u32)b15 << 8) | b16);
            else if (sub == 2u || sub == 3u) r = gx9_b2_kind0f_api(1u, sub, 0u);
            else { gx9_cons_reply_marker_st(msg, 1u, 3u); return; }
            if (r == 0x00ffffffu) { gx9_cons_reply_marker_st(msg, 1u, 2u); return; }
            msg[126] = (u8)r;
            if (sub >= 2u) msg[127] = (u8)(r >> 8);
            if (sub == 3u) { msg[128] = (u8)(r >> 16); msg[129] = (u8)(r >> 24); }
        }
        gx9_usb_reply_complete(msg);
        return;
    }
    gx9_cons_reply_marker_st(msg, 1u, 3u);
}

/* 041f0efe..041f130e (34-branch main USBMNT queued consumer) */
void gx9_cons_main_dispatch(u8 *msg) {
    *(u32 *)(g_cons_ctx + 0x00) = (u32)(uintptr_t)msg;
    if (gx9_memcmp_usbmnt(msg, "USBMNT", 7u) != 0u) {
        gx9_cons_reply_marker_st(msg, 1u, 0u);
        return;
    }
    u8 cls = msg[7], op = msg[8];
    if (cls == 2u) {
        u8 act = msg[12], kind = msg[13];
        u16 pay = *(u16 *)(msg + 14);
        int local = (kind == 0x03u && act == 0x01u) ||
                    (kind == 0x08u && (act == 0x08u || act == 0x09u || (act == 0x0du && pay == 3u))) ||
                    (kind == 0x09u && act == 0x1cu);
        if (!local) {
            *(u32 *)(g_cons_ctx + 0x0c) = 0u;
            gx9_cons_trace_ring_write(0x5a000000u, 0x0002c20au, (u32)(uintptr_t)msg, g_sys_tick_word);
            gx9_usb_sync_post_e003(0x5au, 0xc1u, 0xe8u, 0x0002c20au, msg);
            return;
        }
    }
    switch (op) {
    case 0x02u: msg[122] = 0x02u; msg[123] = 'D'; msg[124] = 'S'; msg[125] = 'C'; msg[126] = 'A'; gx9_usb_reply_complete(msg); break;
    case 0x54u: g_eep_54_a = msg[12]; gx9_usb_reply_complete(msg); break;
    case 0x58u: g_eep_58_a = (g_eep_58_a & ~(1u << 14)) | ((u32)(msg[12] & 1u) << 14); gx9_usb_reply_complete(msg); break;
    case 0x71u: g_eep_71_word = msg[12]; gx9_usb_reply_complete(msg); break;
    case 0x95u: g_sys_mode_95 = (msg[12] == 1u) ? 1u : 0u; gx9_usb_reply_complete(msg); break;
    case 0xb0u: gx9_cons_local_b0(msg); break;
    case 0xb2u: gx9_cons_opb2_dispatch(msg); break;
    default:    gx9_usb_reply_complete(msg); break;
    }
}

/* 041f130e..041f1324 */
void gx9_cons_a9_save_done_cb(void) {
    u8 *msg = (u8 *)(uintptr_t)*(u32 *)(g_cons_ctx + 0x14);
    if (msg[8] == 0xa9u) gx9_usb_reply_complete(msg);
    else gx9_cons_reply_marker_st(msg, 1u, 0u);
}

/* 041f1324..041f133c */
void gx9_cons_op79_reply_cb(u32 w0, u32 w1) {
    u8 *msg = (u8 *)(uintptr_t)*(u32 *)(g_cons_ctx + 0x10);
    msg[122] = 0x79u;
    *(u16 *)(msg + 10) = 8u;
    *(u32 *)(msg + 0xec) = w0;
    *(u32 *)(msg + 0xf0) = w1;
    gx9_usb_reply_complete(msg);
}

/* 041f133c..041f134a */
void gx9_cons_flag16_check_cb(void) {
    if (*(u16 *)(g_sys_mode_block + 0x16) != 0u) gx9_usb_flag16_action();
}

/* 041f134a..041f1350 */
u32 gx9_cons_get_ctx_state(void) {
    return *(u32 *)(g_cons_ctx + 0x0c);
}

/* 041f1350..041f135c */
void gx9_cons_reply_marker_st(u8 *msg, u8 marker, u8 status) {
    msg[122] = marker;
    msg[123] = status;
    gx9_usb_reply_complete(msg);
}

/* 041f135c..041f13d6 */
void gx9_cons_op45_service_exec(u8 *msg) {
    gx9_usb_sync_gate();
    u32 r = gx9_service_exec_2f2274(msg[12]);
    gx9_service_post_237448(r);
    gx9_usb_reply_complete(msg);
}

/* 041f13d6..041f141c */
void gx9_cons_opa9_gate(u8 *msg) {
    if (*(u16 *)(msg + 10) != 2u || *(u16 *)(msg + 12) != 1u) {
        gx9_cons_reply_marker_st(msg, 1u, 3u);
        return;
    }
    msg[122] = msg[8];
    u16 w = g_eep_a9_word;
    msg[123] = (u8)w;
    msg[124] = (u8)(w >> 8);
    *(u32 *)(g_cons_ctx + 0x14) = (u32)(uintptr_t)msg;
    gx9_deferred_action_7(7u, 0u);
}

/* 041f141c..041f1484 */
void gx9_cons_op53_aspect_set(u8 *msg) {
    u16 raw = *(u16 *)(msg + 12);
    u16 masked = (u16)(raw & 0x0f00u);
    gx9_aspect_set_015e72(masked, raw);
    g_aspect_word_a = masked;
    g_aspect_word_b = masked;
    gx9_ui_refresh_265702();
    gx9_usb_reply_complete(msg);
}

/* 041f1484..041f14d8 */
void gx9_cons_op7f_helper(u8 *msg) {
    u32 v = gx9_op7f_query_25b32a(2u);
    g_op7f_result = (u16)v;
    gx9_usb_reply_complete(msg);
}

/* 041f2db6..041f2dee */
void gx9_cons_trace_ring_write(u32 a0, u32 a1, u32 a2, u32 a3) {
    gx9_irq_disable_3faffae();
    u32 *slot = g_trace_ring_base + g_trace_ring_idx;
    slot[0] = a0; slot[1] = a1; slot[2] = a2; slot[3] = a3;
    u16 next = (u16)(g_trace_ring_idx + 4u);
    g_trace_ring_idx = (next > 0x0fffu) ? 0u : next;
    gx9_irq_enable_3fb4154();
}

/* 041fdebe..041fdf16 */
u32 gx9_cons_b0_03_01_query(u8 v) {
    g_b0_state_a[0x68] = v;
    g_b0_state_b[0] = v;
    u32 bits = (*(u16 *)(g_b0_state_b + 0x18) & 0x07ffu) >> 10;
    u8  arg  = g_b0_state_c[0x47c];
    if (((gx9_b0_cond_1a59be(arg, bits) != 0u || gx9_b0_cond_1a5988() == 1u) &&
         gx9_b0_cond_1a7d18(0u) != 0u) ||
        gx9_b0_cond_1a6214(arg, bits) != 0u) {
        g_b0_state_c[0x811] = v;
    }
    gx9_b0_commit_025ab0();
    g_b0_flag_4ac = 1u;
    return 1u;
}

/* =========================================================================
 * Cluster C: Direct USB / EEPROM Register & Command Helpers (041ff9de..041ffeca)
 * ========================================================================= */

/* 041ff9de..041ffa02 */
u32 gx9_direct_usb_reg_read(u32 woff, u32 wlen, u32 dst) {
    gx9_rtos_sem_wait(0xccu);
    u32 r = gx9_direct_low_read(woff << 2, wlen << 2, dst);
    gx9_rtos_sem_sig(0xccu);
    return r;
}

/* 041ffa02..041ffa26 */
u32 gx9_direct_usb_reg_write(u32 woff, u32 wlen, u32 src) {
    gx9_rtos_sem_wait(0xccu);
    u32 r = gx9_direct_low_write(woff << 2, wlen << 2, src);
    gx9_rtos_sem_sig(0xccu);
    return r;
}

/* 041ffa26..041ffaa8 */
u32 gx9_direct_usb_blk_op_a(u32 a0, u32 a1) {
    if (g_direct_usb_inited == 0u) { gx9_direct_low_init(); g_direct_usb_inited = 1u; }
    gx9_rtos_sem_wait(0xccu);
    gx9_direct_low_gate(0u);
    ((u8 *)&g_direct_usb_cmd[3])[0] = 0xf1u;
    g_direct_usb_cmd[0] = a1;
    g_direct_usb_cmd[1] = a0;
    while (g_direct_usb_cmd[0] != 0u) { gx9_direct_low_wait(); }
    gx9_direct_low_gate(1u);
    gx9_rtos_sem_sig(0xccu);
    return 0u;
}

/* 041ffaa8..041ffb16 */
u32 gx9_direct_usb_blk_op_b(u32 a0, u32 a1) {
    if (g_direct_usb_inited == 0u) { gx9_direct_low_init(); g_direct_usb_inited = 1u; }
    gx9_rtos_sem_wait(0xccu);
    gx9_direct_low_gate(0u);
    ((u8 *)&g_direct_usb_cmd[3])[0] = 0xf2u;
    g_direct_usb_cmd[0] = a1;
    g_direct_usb_cmd[1] = a0;
    while (g_direct_usb_cmd[0] != 0u) { gx9_direct_low_wait(); }
    gx9_direct_low_gate(1u);
    gx9_rtos_sem_sig(0xccu);
    return 0u;
}

/* 041ffb16..041ffb58 */
u32 gx9_direct_usb_ctl_op_c(u32 a0, u32 a1) {
    if (g_direct_usb_inited == 0u) { gx9_direct_low_init(); g_direct_usb_inited = 1u; }
    gx9_direct_low_gate(0u);
    ((u8 *)&g_direct_usb_cmd[3])[0] = 0xf4u;
    g_direct_usb_cmd[0] = a1;
    g_direct_usb_cmd[1] = a0;
    gx9_irq_enable_3fb4154();
    gx9_direct_low_gate(1u);
    return 0u;
}

/* 041ffbc4..041ffc1e */
u32 gx9_direct_usb_ctl_op_d(u32 a0, u32 a1) {
    if (g_direct_usb_inited == 0u) { gx9_direct_low_init(); g_direct_usb_inited = 1u; }
    gx9_rtos_sem_wait(0xccu);
    gx9_direct_low_gate(0u);
    ((u8 *)&g_direct_usb_cmd[3])[0] = 0xf3u;
    g_direct_usb_cmd[0] = a1;
    g_direct_usb_cmd[1] = a0;
    gx9_irq_enable_3fb4154();
    gx9_direct_low_gate(1u);
    gx9_rtos_sem_sig(0xccu);
    return 0u;
}

/* 041ffdba..041ffeca */
u32 gx9_direct_usb_xfer_core(u32 a0, u32 a1, u32 a2) {
    if (g_direct_usb_inited == 0u) { gx9_direct_low_init(); g_direct_usb_inited = 1u; }
    gx9_rtos_sem_wait(0xccu);
    u32 r = gx9_direct_low_read(a0, a1, a2);
    if (r == 0u) r = gx9_direct_low_write(a0, a1, a2);
    gx9_rtos_sem_sig(0xccu);
    return r;
}

/* Refactored readable C11 module: Panasonic Lumix GX9 1.4 USB / Lens Transfer
 * Operation Callbacks and Workers (Cluster B).
 *
 * Covers all 87 GX9 1.4 entries assigned to `gx9_transfer_workers_b`:
 *   - Lens command descriptor builders (0xB1E8, 0xE0FC, 0x81FE, 0x60FE) and
 *     packed weight reader (0x0403a940..0x0403aa4c)
 *   - USBMNT Class-3 reply frame formatter (0x0406de50)
 *   - Operation scheduler active-slot lifecycle, step cursor execution, and
 *     lens capability bitmask checks (0x0411c614..0x0411e286)
 *   - Hardware timer arming helpers (0x0417f244..0x0417f274)
 *   - Step-sequence navigation, lens probe/power-state polling, control-packet
 *     packing, and drive-rate/mode negotiation callbacks (0x04180342..0x041825bc)
 *   - Dual I.S. / stabilization activation gates and auxiliary step workers
 *     (0x0418391e..0x04186084)
 *   - Low-level uITRON RTOS IRQ mask/ack and event-flag primitives
 *     (0x040e676c, 0x041b1c0a, 0x041d1688, 0x041d90f4)
 *
 * All ROM PC-relative literal pool references from GX9 1.4
 * `program.plaintext.bin` (base 0x03e80000) have been resolved to their
 * underlying camera RAM/ROM addresses and Thumb step-callback pointers.
 *
 * Descriptive protocol-analysis C11 only; not rebuildable camera firmware.
 */
#include "lumix_usb_common.h"

/* ========================================================================== */
/* GX9 1.4 Camera RAM, ROM Table, and Step-Callback Address Definitions       */
/* ========================================================================== */

/* ROM configuration and step-sequence tables (program.plaintext.bin) */
#define GX9_ROM_TABLE_BASE              0x03f00000u
#define GX9_ROM_DUALIS_MODE_FLAGS       0x03f069e4u
#define GX9_ROM_APERTURE_GATE_CFG       0x03f0acacu
#define GX9_ROM_APERTURE_THRESH_A_OFF   0x0000ac1au
#define GX9_ROM_APERTURE_THRESH_B_OFF   0x0000ac1cu

/* Step-sequence tables in ROM (NULL-terminated arrays of Thumb callbacks) */
#define GX9_STEP_TABLE_EMPTY_END        0x0461b3d4u
#define GX9_STEP_TABLE_INIT_BASE        0x0461b3e4u
#define GX9_STEP_TABLE_POWER_SEQ        0x0461b5ecu

/* Thumb step-callback entry addresses (LSB=1) referenced by step cursors */
#define GX9_THUMB_STEP_ABORT_CB         0x0411c889u /* gx9_xfer_on_transfer_abort */
#define GX9_THUMB_STEP_DISPATCH_NEXT    0x0411c8efu /* gx9_xfer_dispatch_next_step */
#define GX9_THUMB_STEP_TIMER_ISR_CB     0x0417f2c9u /* transfer wait timer expiry cb */
#define GX9_THUMB_STEP_PROBE_CMD        0x0418070du /* gx9_xfer_build_lens_probe_cmd */
#define GX9_THUMB_STEP_INVOKE_NEXT      0x04180ee1u /* gx9_xfer_invoke_next_callback */
#define GX9_THUMB_STEP_ARM_WAIT_TIMER   0x04180ee9u /* gx9_xfer_arm_lens_wait_timer */
#define GX9_THUMB_STEP_WAIT_OR_BYPASS   0x04180f0fu /* gx9_xfer_arm_lens_wait_or_bypass */
#define GX9_THUMB_STEP_CTRL_OR_SYNC     0x041811bfu /* gx9_xfer_send_lens_ctrl_or_sync */
#define GX9_THUMB_STEP_REWIND_PROBE     0x04181283u /* gx9_xfer_rewind_to_probe_step */
#define GX9_THUMB_STEP_GATE_READY       0x041814a9u /* gx9_xfer_gate_lens_ready_or_finish */
#define GX9_THUMB_STEP_TELE_SKIP_TARGET 0x04039c79u /* post-tele-check step target */
#define GX9_THUMB_PARSE_81FE_REPLY      0x0403a97fu /* 0x81FE reply parser */

/* Hardware timer / RTOS kernel globals */
#define GX9_HW_TIMER_REG_TABLE_ADDR     0x05eca9f0u
#define GX9_RTOS_FLG_MAX_ID_ADDR        0x05ecab4cu
#define GX9_RTOS_DISPATCH_LOCK_ADDR     0x05ed1be0u
#define GX9_RTOS_DISP_PENDING_ADDR      0x05ed1c1cu
#define GX9_RTOS_DISP_DISABLED_ADDR     0x05ed1c20u
#define GX9_RTOS_FLG_TABLE_ADDR         0x06213060u

/* Transfer / lens driver state block (0x05ecb200..0x05ecb5ff) */
#define GX9_XFER_READY_FLAG_ADDR        0x05ecb208u
#define GX9_XFER_DRIVER_BUSY_ADDR       0x05ecb209u
#define GX9_XFER_MODE_HOOK_PTR_ADDR     0x05ecb26cu
#define GX9_XFER_CTRL_STATE_ADDR        0x05ecb280u
#define GX9_XFER_B1E8_TX_BUF_ADDR       0x05ecb290u
#define GX9_XFER_PACKED_WEIGHT_ADDR     0x05ecb2b4u
#define GX9_IS_STATE_BLOCK_ADDR         0x05ecb300u
#define GX9_XFER_SUBMODE_BLOCK_ADDR     0x05ecb380u
#define GX9_XFER_LENS_VER_PTR_ADDR      0x05ecb3f4u
#define GX9_USBMNT_REPLY_META_ADDR      0x05ecb45cu
#define GX9_OP_STATE_BLOCK_ADDR         0x05ecb4c0u
#define GX9_XFER_RATE_ACTIVE_FLAG_ADDR  0x05ecb4c1u
#define GX9_XFER_MODE_FALLBACK_ADDR     0x05ecb4c2u
#define GX9_XFER_SEQ_CONTINUE_FLAG_ADDR 0x05ecb4c4u
#define GX9_XFER_FAST_PATH_FLAG_ADDR    0x05ecb4c7u
#define GX9_XFER_MODE_HOLD_FLAG_ADDR    0x05ecb4c9u
#define GX9_XFER_MODE_SWITCH_REQ_ADDR   0x05ecb4cbu
#define GX9_XFER_STEP_CURSOR_ADDR       0x05ecb4d8u
#define GX9_XFER_POWER_STATE_ADDR       0x05ecb4dcu

/* Transfer command descriptor, payload, and active operation slot buffers */
#define GX9_XFER_DESC_ADDR              0x06219478u
#define GX9_XFER_PAYLOAD_BUF_ADDR       0x062194a0u
#define GX9_XFER_AUX_CTX_ADDR           0x062195c4u
#define GX9_LENS_CAPS_PTR_SLOT_ADDR     0x0621a1a8u
#define GX9_XFER_STATUS_BUF_ADDR        0x0621a2b8u
#define GX9_OP_ACTIVE_SLOTS_ADDR        0x0621a400u

/* Camera / lens subsystem state blocks */
#define GX9_LENS_STATE_ADDR             0x0634fcb8u
#define GX9_LENS_DRIVE_CTX_ADDR         0x063509b4u
#define GX9_LENS_EXPOSURE_CTX_ADDR      0x06350cb8u
#define GX9_UI_STABILIZER_STATE_ADDR    0x06352e08u

/* uITRON RTOS error codes */
#define GX9_E_OK                        0x00000000u
#define GX9_E_ID                        0xffffffeeu /* -18 */
#define GX9_E_CTX                       0xffffffe7u /* -25 */
#define GX9_E_NOEXS                     0xffffffd6u /* -42 */

/* ========================================================================== */
/* External Firmware Callees                                                  */
/* ========================================================================== */

/* Camera mode & UI queries */
extern u32  gx9_cam_check_mode_enabled(void);                                     /* 0x03ff44ce */
extern u32  gx9_cam_get_mode_class(void);                                         /* 0x03ff4fd0 */
extern u32  gx9_cam_get_submode(void);                                            /* 0x03ff4fd8 */
extern u32  gx9_sys_check_busy_status(u32 timeout_ms);                            /* 0x040b1f4a */
extern u32  gx9_lens_get_drive_rate(u32 drive_ctx_addr);                          /* 0x041aedbe */
extern u32  gx9_is_query_ready(void);                                             /* 0x041c29a4 */
extern u32  gx9_is_publish_state(u32 state);                                      /* 0x041c4354 */

/* Transfer command builders & bus control (Cluster A / lower bus layer) */
extern u32  gx9_xfer_write_bus_ctrl_masked(const u16 *val_and_mask);              /* 0x04037f80 */
extern void gx9_xfer_reset_descriptor(void);                                      /* 0x04038028 */
extern void gx9_xfer_stop_bus_engine(void);                                       /* 0x04038082 */
extern u32  gx9_xfer_submit_descriptor(u32 desc_addr);                            /* 0x04038466 */
extern u32  gx9_xfer_abort_on_timeout(u32 reason);                                /* 0x040387a4 */
extern u32  gx9_xfer_apply_fallback_mode(u32 mode_arg);                           /* 0x04038912 */
extern u32  gx9_xfer_apply_primary_mode(u32 mode_arg);                            /* 0x04038928 */
extern void gx9_xfer_bus_pre_reset(u32 arg);                                      /* 0x04038942 */
extern u32  gx9_xfer_setup_fallback_mode(u32 mode);                               /* 0x040389b4 */
extern u32  gx9_xfer_setup_primary_mode(u32 mode);                                /* 0x04038a5c */
extern void gx9_xfer_finalize_sequence(u32 flags);                                /* 0x04038cd8 */
extern void gx9_xfer_log_error(u32 err_code);                                     /* 0x04038d22 */
extern u32  gx9_xfer_build_cmd_a0b0(u32 next_cb);                                 /* 0x040391d4 */
extern u32  gx9_xfer_build_cmd_a0b1(u32 next_cb);                                 /* 0x040391e4 */
extern u32  gx9_xfer_encode_ctrl_word(u32 raw_word);                              /* 0x0403920a */
extern u32  gx9_xfer_build_cmd_iris_alt(u32 next_cb);                             /* 0x040392b6 */
extern u32  gx9_xfer_build_cmd_iris_hi(u32 next_cb);                              /* 0x040392d6 */
extern u32  gx9_xfer_build_cmd_b0d7(u32 next_cb);                                 /* 0x040392f6 */
extern u32  gx9_xfer_build_cmd_c0f1(u32 next_cb);                                 /* 0x040394f6 */
extern u32  gx9_xfer_build_cmd_reset_flag(u32 next_cb);                           /* 0x04039750 */
extern u32  gx9_xfer_build_cmd_c0f3(u32 next_cb);                                 /* 0x04039846 */
extern u32  gx9_xfer_build_cmd_80f1(u32 next_cb);                                 /* 0x0403985e */
extern u32  gx9_xfer_build_cmd_70c6(u32 next_cb);                                 /* 0x04039a58 */
extern u32  gx9_xfer_build_cmd_70c7(u32 next_cb);                                 /* 0x04039a74 */
extern u32  gx9_xfer_build_cmd_70ca(u32 next_cb);                                 /* 0x04039a90 */
extern u32  gx9_xfer_build_cmd_70cb(u32 next_cb);                                 /* 0x04039aac */
extern u32  gx9_xfer_build_cmd_70c8(u32 next_cb);                                 /* 0x04039ac8 */
extern void gx9_xfer_build_cmd_vendor2_fin(u32 next_cb);                          /* 0x04039b0a */
extern u32  gx9_xfer_build_cmd_a0b8(u32 next_cb);                                 /* 0x04039cb8 */
extern u32  gx9_xfer_build_cmd_a0b9(u32 next_cb);                                 /* 0x04039ccc */
extern u32  gx9_xfer_build_cmd_a0ba(u32 next_cb);                                 /* 0x04039ce0 */
extern u32  gx9_xfer_build_cmd_c180_fast(u32 next_cb);                            /* 0x0403a160 */
extern u32  gx9_xfer_build_cmd_c180_std(u32 next_cb);                             /* 0x0403a190 */
extern u32  gx9_xfer_build_cmd_81e3_fast(u32 next_cb);                            /* 0x0403a1ac */
extern u32  gx9_xfer_build_cmd_81e3_std(u32 next_cb);                             /* 0x0403a1c8 */
extern void gx9_xfer_build_cmd_6080(u32 next_cb);                                 /* 0x0403a1e4 */
extern void gx9_xfer_build_cmd_6010(u32 next_cb);                                 /* 0x0403a216 */
extern void gx9_xfer_build_cmd_6081(u32 next_cb);                                 /* 0x0403a254 */
extern void gx9_xfer_build_cmd_6011(u32 next_cb);                                 /* 0x0403a280 */

/* Operation engine, bus reset helpers, hardware timers, and RTOS primitives */
extern void gx9_bus_notify_state(u32 state);                                      /* 0x040a2218 */
extern void gx9_bus_set_reset_gate(u32 enable);                                   /* 0x040a2304 */
extern u32  gx9_bus_query_feature_mask(u32 mask);                                 /* 0x040edea2 */
extern u32  gx9_op_clear_active_slot(u32 slot_addr);                              /* 0x0411c5ec */
extern void gx9_op_reset_deferred_queue(void);                                    /* 0x0411c664 */
extern void gx9_op_reset_scheduler_state(void);                                   /* 0x0411c68a */
extern u32  gx9_op_register_request(u32 op_id, u32 callback, u32 arg);            /* 0x0411c760 */
extern u32  gx9_op_prepare_transfer_frame(void);                                  /* 0x0411cadc */
extern u32  gx9_op_reset_transfer_frame(void);                                    /* 0x0411e436 */
extern void gx9_xfer_reset_timer_state(void);                                     /* 0x0417f06e */
extern u32  gx9_xfer_force_power_enable(void);                                    /* 0x0417fa16 */
extern void gx9_xfer_reset_b1e8_state(void);                                      /* 0x041860ea */
extern u32  gx9_rtos_irq_disable_save(void);                                      /* 0x041b1b4c */
extern void gx9_rtos_irq_mask_channel(u32 irq_id);                                /* 0x041b1bbc */
extern u32  gx9_rtos_irq_ack_pending(u32 irq_id);                                 /* 0x041b1bd4 */
extern void gx9_cpu_enable_irq(void);                                             /* cpsie i    */
extern void gx9_rtos_exit_critical(u32 saved_cpsr);                               /* 0x041b1c2c */
extern void gx9_rtos_memcpy(void *dst, const void *src, u32 len);                 /* 0x041b1cb0 */
extern void gx9_hw_timer_configure(u32 ch, u32 mode, u32 prescale,
                                   u32 flags, u32 ticks);                         /* 0x041d2cec */
extern u32  gx9_hw_timer_clear_irq(u32 ch, u32 flags);                            /* 0x041d2d3c */
extern void gx9_rtos_make_ready(u8 *tcb);                                         /* 0x042262c4 */
extern u32  gx9_rtos_in_isr(void);                                                /* 0x04326434 */
extern u32  gx9_rtos_enter_critical(void);                                        /* 0x04326460 */
extern void gx9_rtos_dispatch(void);                                              /* 0x043269ec */

/* ========================================================================== */
/* Forward Declarations (Internal Cross-Calls Within Cluster B)               */
/* ========================================================================== */

u32 gx9_xfer_read_packed_weight(void);
u32 gx9_xfer_rtos_iset_flg(s32 flgid, u32 setptn);
u32 gx9_xfer_clear_all_active_slots(void);
u32 gx9_xfer_set_step_cursor(u32 step_table_ptr);
u32 gx9_xfer_register_op_simple(u32 op_id);
u32 gx9_xfer_run_completion_callbacks(void);
u32 gx9_xfer_execute_step(void);
u32 gx9_xfer_prepare_frame_thunk(void);
u32 gx9_xfer_reset_frame_thunk(void);
u32 gx9_xfer_lens_supports_mode(u32 mode);
u32 gx9_xfer_get_op_state_flag(void);
u32 gx9_xfer_arm_hw_timer(u32 prescale, u32 ticks, u32 callback, u32 auto_start);
u32 gx9_xfer_seek_step_forward(u32 target_step);
u32 gx9_xfer_is_legacy_vendor2_lens(void);
u32 gx9_xfer_send_lens_control_packet(u32 next_cb);
u32 gx9_xfer_arm_short_retry_timer(u32 next_cb);
u32 gx9_xfer_seek_step_backward(u32 target_step);
u32 gx9_xfer_is_special_mode_active(void);
u32 gx9_xfer_check_vendor2_aperture_gate(void);
u32 gx9_xfer_is_stabilizer_locked_mode(void);
u32 gx9_xfer_select_b1e8_flag(void);
u32 gx9_xfer_rtos_set_flg(s32 flgid, u32 setptn);
u32 gx9_xfer_rtos_clr_flg(s32 flgid, u32 clrptn);

/* ========================================================================== */
/* Internal Helpers (Non-Cluster Subroutines & List/Callback Utilities)       */
/* ========================================================================== */

static inline u32 gx9_chain_callback(u32 next_cb, u32 fallback_ret)
{
    if (next_cb != 0u) {
        return ((lumix_u32_fn0_t)(uintptr_t)next_cb)();
    }
    return fallback_ret;
}

/* Tail-called by 0x0417f244 / 0x0417f274 (ROM helper 0x041d2d1e) */
static u32 gx9_hw_timer_set_enable(u32 timer_ch, u32 enable)
{
    u32 reg_base = RAM_U32(GX9_HW_TIMER_REG_TABLE_ADDR + timer_ch * 4u);
    if (enable != 0u) {
        RAM_U32(reg_base + 0x08u) |= 0x80u;
    } else {
        RAM_U32(reg_base + 0x08u) &= ~0x80u;
    }
    return 0u;
}

/* Tail-called by 0x04180f94 (ROM helper 0x041803ea): populate lens version &
 * capability flags and advance step cursor for mount/init sequence. */
static u32 gx9_populate_lens_version_flags(u32 next_cb)
{
    u32 ver_ptr = RAM_U32(GX9_LENS_STATE_ADDR + 0x4d0u);
    u16 vendor_id = RAM_U16(GX9_LENS_STATE_ADDR + 0xb74u);

    if (vendor_id == 2u) {
        if (RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x44u) != 0u ||
            RAM_U8(GX9_LENS_STATE_ADDR + 0x4f3u) != 0u ||
            RAM_U16(GX9_LENS_STATE_ADDR + 0x500u) != 1u) {
            return gx9_chain_callback(next_cb, 0u);
        }
        RAM_U16(ver_ptr + 0x02u) = 0x000bu;
        RAM_U16(RAM_U32(GX9_LENS_STATE_ADDR + 0x4d0u)) = 0x1000u;
        RAM_U8(GX9_LENS_STATE_ADDR + 0x45cu) = 1u;
        RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x10u;
        if (RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x44u) != 0u) {
            return gx9_chain_callback(next_cb, 0u);
        }
    } else {
        u32 cap_ptr = RAM_U32(GX9_LENS_STATE_ADDR + 0x4d4u);
        RAM_U16(ver_ptr + 0x02u) = 0u;
        RAM_U16(cap_ptr) = 0u;
        RAM_U16(RAM_U32(GX9_LENS_STATE_ADDR + 0x4d4u) + 0x02u) = 0u;

        if (RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x44u) == 1u &&
            RAM_U16(RAM_U32(GX9_XFER_SUBMODE_BLOCK_ADDR + 0x74u)) > 0x1209u) {
            u32 lens_info_ptr = RAM_U32(GX9_LENS_CAPS_PTR_SLOT_ADDR);
            u16 info_word = RAM_U16(lens_info_ptr + 0x02u);
            u32 dst_ver = RAM_U32(GX9_LENS_STATE_ADDR + 0x4d0u);
            u16 flags = RAM_U16(dst_ver + 0x02u);

            flags = (u16)((flags & ~0x0001u) | ((info_word >> 13) & 0x0001u));
            RAM_U16(dst_ver + 0x02u) = flags;

            info_word = RAM_U16(RAM_U32(GX9_LENS_CAPS_PTR_SLOT_ADDR) + 0x02u);
            flags = (u16)((flags & ~0x0002u) | (((info_word >> 14) & 0x0001u) << 1));
            RAM_U16(RAM_U32(GX9_LENS_STATE_ADDR + 0x4d0u) + 0x02u) = flags;
        } else if (RAM_U16(GX9_LENS_STATE_ADDR + 0xb74u) == 5u &&
                   RAM_U16(GX9_LENS_STATE_ADDR + 0x500u) == 0x1001u) {
            u32 dst_ver = RAM_U32(GX9_LENS_STATE_ADDR + 0x4d0u);
            u16 flags = (u16)(RAM_U16(dst_ver + 0x02u) | 0x0001u);
            RAM_U16(dst_ver + 0x02u) = flags;
            RAM_U16(RAM_U32(GX9_LENS_STATE_ADDR + 0x4d0u) + 0x02u) = (u16)(flags | 0x0002u);
        }

        RAM_U16(RAM_U32(GX9_LENS_STATE_ADDR + 0x4d0u)) = 0u;
        RAM_U8(GX9_LENS_STATE_ADDR + 0x4f2u) = 0u;

        if (RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x44u) == 1u) {
            if (RAM_U8(GX9_LENS_STATE_ADDR + 0x4f3u) == 0u) {
                RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x58u;
            }
            return gx9_chain_callback(next_cb, 0u);
        }
        if (RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x44u) != 0u) {
            return gx9_chain_callback(next_cb, 0u);
        }
        RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x04u;
    }

    vendor_id = RAM_U16(GX9_LENS_STATE_ADDR + 0xb74u);
    if (vendor_id != 2u && vendor_id != 3u) {
        u32 dst_ver = RAM_U32(GX9_LENS_STATE_ADDR + 0x4d0u);
        RAM_U16(dst_ver + 0x02u) |= 0x0008u;
    }
    return gx9_chain_callback(next_cb, 0u);
}

/* Tail-called by 0x04180fe0 (ROM helper 0x04180f64): power-off state step. */
static u32 gx9_disable_power_state_step(u32 next_cb)
{
    u32 ret = 0u;
    RAM_U32(GX9_XFER_POWER_STATE_ADDR) = 0u;
    if ((RAM_U8(GX9_XFER_STATUS_BUF_ADDR) & 0x80u) != 0u) {
        ret = gx9_xfer_seek_step_forward(GX9_THUMB_STEP_WAIT_OR_BYPASS);
    } else {
        RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x09u) = 0u;
        RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x0au) = 0u;
    }
    return gx9_chain_callback(next_cb, ret);
}

/* Tail-called by 0x0418129c (ROM helper 0x0418122e): arm mode-specific retry timer. */
static u32 gx9_arm_mode_retry_timer(u32 next_cb)
{
    u32 ticks;
    switch (RAM_U32(GX9_LENS_STATE_ADDR + 0xc48u)) {
    case 4u:
        ticks = 0x3b49u;
        break;
    case 5u:
        ticks = 0x1da4u;
        break;
    case 6u:
        ticks = 0x0f27u;
        break;
    case 0x13u:
        ticks = 0x90ebu;
        break;
    default:
        return next_cb;
    }
    RAM_U32(GX9_XFER_DESC_ADDR + 0x1cu) = next_cb;
    return gx9_xfer_arm_hw_timer(1u, ticks, GX9_THUMB_STEP_TIMER_ISR_CB, 1u);
}

/* uITRON circular doubly-linked wait/wakeup list node (TCB + 0x118..0x127) */
typedef struct gx9_rtos_list_node {
    struct gx9_rtos_list_node *next;
    struct gx9_rtos_list_node *prev;
    struct gx9_rtos_list_node **head;
    u8 *owner_tcb;
} gx9_rtos_list_node_t;

typedef struct {
    u32 wait_pattern;
    u32 wait_mode; /* 0 = TWF_ANDW, 1 = TWF_ORW */
    u32 *out_pattern;
} gx9_rtos_flg_wait_t;

static void gx9_rtos_list_unlink(gx9_rtos_list_node_t *node)
{
    if (node->head != NULL) {
        if (node->prev == node) {
            *node->head = NULL;
        } else {
            node->prev->next = node->next;
            node->next->prev = node->prev;
            if (*node->head == node) {
                *node->head = node->prev;
            }
        }
        node->head = NULL;
    }
}

static void gx9_rtos_list_insert(gx9_rtos_list_node_t **head,
                                 gx9_rtos_list_node_t *node)
{
    if (*head == NULL) {
        *head = node;
        node->next = node;
        node->prev = node;
    } else {
        node->next = (*head)->next;
        node->prev = *head;
        (*head)->next->prev = node;
        (*head)->next = node;
    }
    node->head = head;
}

/* Shared core for set_flg (0x041d1688) and iset_flg (0x040e676c) at 0x041d14c8 */
static u32 gx9_rtos_set_flg_core(s32 flgid, u32 setptn)
{
    u32 rc = GX9_E_OK;
    u32 saved_irq = gx9_rtos_enter_critical();
    u8 *flgcb = U8_PTR(RAM_U32(GX9_RTOS_FLG_TABLE_ADDR + (u32)(flgid - 1) * 4u));

    if (flgcb == NULL) {
        rc = GX9_E_NOEXS;
    } else {
        gx9_rtos_list_node_t *wake_head = NULL;
        u32 wait_head_addr;

        FIELD_U32(flgcb, 0x08) |= setptn;
        wait_head_addr = FIELD_U32(flgcb, 0x0c);
        if (wait_head_addr != 0u) {
            gx9_rtos_list_node_t *first_node = (gx9_rtos_list_node_t *)PTR32(wait_head_addr);
            u8 *cur_tcb = first_node->owner_tcb;
            u8 *stop_tcb = ((gx9_rtos_list_node_t *)(cur_tcb + 0x118))->next->owner_tcb;

            RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) += 1u;

            for (;;) {
                gx9_rtos_list_node_t *node = (gx9_rtos_list_node_t *)(cur_tcb + 0x118);
                u8 *prev_tcb = node->prev->owner_tcb;
                gx9_rtos_flg_wait_t *wait_info =
                    (gx9_rtos_flg_wait_t *)PTR32(FIELD_U32(cur_tcb, 0x114));
                u32 cur_ptn = FIELD_U32(flgcb, 0x08);
                bool satisfied = false;

                if (wait_info->wait_mode == 0u) {
                    satisfied = ((wait_info->wait_pattern & ~cur_ptn) == 0u);
                } else if (wait_info->wait_mode == 1u) {
                    satisfied = ((wait_info->wait_pattern & cur_ptn) != 0u);
                }

                if (satisfied) {
                    *wait_info->out_pattern = cur_ptn;
                    gx9_rtos_list_unlink(node);
                    FIELD_U32(cur_tcb, 0x110) = 0u;
                    FIELD_U32(cur_tcb, 0x108) = 0u;
                    FIELD_U32(cur_tcb, 0x6c) = 0u;
                    FIELD_U32(cur_tcb, 0x104) = 0u;
                    FIELD_U32(cur_tcb, 0x100) = 0u;
                    if (FIELD_U32(cur_tcb, 0xec) == 0x0cu) {
                        /* TTS_WAS -> TTS_SUS */
                        FIELD_U32(cur_tcb, 0xec) = 0x08u;
                    } else {
                        /* TTS_WAI -> TTS_RDY and queue for wakeup */
                        FIELD_U32(cur_tcb, 0xec) = 0x02u;
                        gx9_rtos_list_insert(&wake_head, node);
                    }
                    FIELD_U32(cur_tcb, 0x10c) = 0u;

                    /* TA_CLR (bit 2): auto-clear flag pattern and stop waking */
                    if ((FIELD_U8(flgcb, 0x00) & 0x04u) != 0u) {
                        FIELD_U32(flgcb, 0x08) = 0u;
                        break;
                    }
                }

                if (FIELD_U32(flgcb, 0x0c) == 0u || cur_tcb == stop_tcb) {
                    break;
                }
                cur_tcb = prev_tcb;
            }

            while (wake_head != NULL) {
                u8 *wake_tcb = wake_head->owner_tcb;
                gx9_rtos_list_unlink((gx9_rtos_list_node_t *)(wake_tcb + 0x118));
                RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) += 1u;
                gx9_rtos_exit_critical(saved_irq);
                gx9_rtos_make_ready(wake_tcb);
                saved_irq = gx9_rtos_enter_critical();
            }

            RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) -= 1u;
            if (RAM_U32(GX9_RTOS_DISP_DISABLED_ADDR) == 0u &&
                RAM_U32(GX9_RTOS_DISP_PENDING_ADDR) == 0u &&
                gx9_rtos_in_isr() == 0u &&
                RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) == 0u) {
                RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) += 1u;
                gx9_rtos_exit_critical(saved_irq);
                gx9_rtos_dispatch();
                saved_irq = gx9_rtos_enter_critical();
            }
        }
    }

    gx9_rtos_exit_critical(saved_irq);
    return rc;
}

/* ========================================================================== */
/* Section 1: Lens Command Descriptor Builders (0x0403a940..0x0403aa4c)       */
/* ========================================================================== */

/* @refactored GX9:0x0403a940 */
u32 gx9_xfer_build_cmd_b1e8(u32 next_cb)
{
    RAM_U16(GX9_XFER_DESC_ADDR + 0x04u) = 0xb1e8u;
    RAM_U16(GX9_XFER_DESC_ADDR + 0x06u) = (u16)gx9_xfer_select_b1e8_flag();
    RAM_U32(GX9_XFER_DESC_ADDR + 0x1cu) = next_cb;
    RAM_U32(GX9_XFER_DESC_ADDR + 0x0cu) = GX9_XFER_B1E8_TX_BUF_ADDR;
    return GX9_XFER_B1E8_TX_BUF_ADDR;
}

/* @refactored GX9:0x0403a95a */
u32 gx9_xfer_read_packed_weight(void)
{
    return (u32)read_le16(U8_PTR(GX9_XFER_PACKED_WEIGHT_ADDR));
}

/* @refactored GX9:0x0403a968 */
u32 gx9_xfer_build_cmd_e0fc(u32 next_cb)
{
    u32 weight;
    RAM_U16(GX9_XFER_DESC_ADDR + 0x04u) = 0xe0fcu;
    weight = gx9_xfer_read_packed_weight();
    RAM_U16(GX9_XFER_DESC_ADDR + 0x06u) = (u16)weight;
    RAM_U32(GX9_XFER_DESC_ADDR + 0x1cu) = next_cb;
    return weight;
}

/* @refactored GX9:0x0403aa14 */
u32 gx9_xfer_check_aux_ready_or_rewind(u32 next_cb)
{
    u32 status = RAM_U8(GX9_XFER_AUX_CTX_ADDR);
    if (status == 0u) {
        status = gx9_xfer_seek_step_backward(GX9_THUMB_STEP_GATE_READY);
    }
    return gx9_chain_callback(next_cb, status);
}

/* @refactored GX9:0x0403aa32 */
u32 gx9_xfer_build_cmd_81fe(u32 next_cb)
{
    RAM_U16(GX9_XFER_AUX_CTX_ADDR + 0x0cu) = 1u;
    RAM_U16(GX9_XFER_DESC_ADDR + 0x04u) = 0x81feu;
    RAM_U16(GX9_XFER_DESC_ADDR + 0x06u) = 1u;
    RAM_U32(GX9_XFER_DESC_ADDR + 0x1cu) = next_cb;
    RAM_U32(GX9_XFER_DESC_ADDR + 0x24u) = GX9_THUMB_PARSE_81FE_REPLY;
    return GX9_THUMB_PARSE_81FE_REPLY;
}

/* @refactored GX9:0x0403aa4c */
u32 gx9_xfer_build_cmd_60fe(u32 next_cb)
{
    RAM_U16(GX9_XFER_DESC_ADDR + 0x04u) = 0x60feu;
    RAM_U16(GX9_XFER_DESC_ADDR + 0x06u) = (u16)RAM_U8(GX9_XFER_AUX_CTX_ADDR + 0x0eu);
    RAM_U32(GX9_XFER_DESC_ADDR + 0x14u) = GX9_XFER_AUX_CTX_ADDR + 0x10u;
    RAM_U16(GX9_XFER_DESC_ADDR + 0x12u) = 8u;
    RAM_U32(GX9_XFER_DESC_ADDR + 0x1cu) = next_cb;
    return next_cb;
}

/* ========================================================================== */
/* Section 2: USBMNT Reply Frame Formatter (0x0406de50)                       */
/* ========================================================================== */

/* @refactored GX9:0x0406de50 */
u32 gx9_xfer_format_usbmnt_reply(lumix_usbmnt_msg_t *msg, const void *reply_ctx)
{
    u16 data_len;

    if (msg == NULL || reply_ctx == NULL) {
        return (u32)(uintptr_t)msg;
    }

    gx9_rtos_memcpy(msg->reply_data, msg->req_data, 6u);
    data_len = RAM_U16(GX9_USBMNT_REPLY_META_ADDR + 0x04u);

    if (data_len < 0x5au) {
        msg->payload_len = (u16)(data_len + 6u);
        msg->reply_data[4] = (u8)(data_len & 0xffu);
        msg->reply_data[5] = (u8)(data_len >> 8);
        gx9_rtos_memcpy(msg->reply_data + 6,
                        PTR32(FIELD_U32(reply_ctx, 0x0c)),
                        (u32)data_len);
    } else {
        u32 ext_buf_ptr = FIELD_U32(reply_ctx, 0x0c);
        u32 ext_len = (u32)RAM_U16(FIELD_U32(reply_ctx, 0x08));

        msg->reply_data[4] = 0xffu;
        msg->reply_data[5] = 0xffu;
        msg->payload_len = 0x0eu;
        gx9_rtos_memcpy(msg->reply_data + 6, &ext_buf_ptr, 4u);
        gx9_rtos_memcpy(msg->reply_data + 10, &ext_len, 4u);
        msg->aux_word1 = ext_len;
    }

    msg->reply_marker = 0xc3u;
    return 0xc3u;
}

/* ========================================================================== */
/* Section 3: Operation Scheduler & Capability Helpers (0x0411c614..0x0411e286)*/
/* ========================================================================== */

/* @refactored GX9:0x0411c614 */
u32 gx9_xfer_clear_all_active_slots(void)
{
    u32 rc = gx9_op_clear_active_slot(GX9_OP_ACTIVE_SLOTS_ADDR);
    for (u32 slot = 1u; slot < 5u; ++slot) {
        u32 slot_addr = GX9_OP_ACTIVE_SLOTS_ADDR + slot * 0x14u;
        if (RAM_U32(slot_addr) != 0u) {
            rc = gx9_op_clear_active_slot(slot_addr);
        }
    }
    return rc;
}

/* @refactored GX9:0x0411c6ac */
u32 gx9_xfer_set_step_cursor(u32 step_table_ptr)
{
    RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) = step_table_ptr;
    return step_table_ptr;
}

/* @refactored GX9:0x0411c7ca */
u32 gx9_xfer_register_op_simple(u32 op_id)
{
    /* Wrapper around gx9_op_register_request (0x0411c760) with null callback/arg */
    return gx9_op_register_request(op_id, 0u, 0u);
}

/* @refactored GX9:0x0411c888 */
u32 gx9_xfer_on_transfer_abort(void)
{
    u32 abort_cb;
    if ((RAM_U8(GX9_LENS_STATE_ADDR + 0x45du) & 1u) != 0u) {
        RAM_U8(GX9_LENS_STATE_ADDR + 0x45du) = 0u;
    }
    abort_cb = RAM_U32(GX9_OP_ACTIVE_SLOTS_ADDR + 0x0cu);
    if (abort_cb != 0u) {
        ((lumix_void_fn_t)(uintptr_t)abort_cb)();
    }
    return gx9_xfer_clear_all_active_slots();
}

/* @refactored GX9:0x0411c8ac */
u32 gx9_xfer_run_completion_callbacks(void)
{
    for (u32 slot = 0u; slot < 5u; ++slot) {
        u32 done_cb = RAM_U32(GX9_OP_ACTIVE_SLOTS_ADDR + slot * 0x14u + 0x08u);
        if (done_cb != 0u) {
            ((lumix_void_fn_t)(uintptr_t)done_cb)();
        }
    }
    return gx9_xfer_clear_all_active_slots();
}

/* @refactored GX9:0x0411c8ee */
u32 gx9_xfer_dispatch_next_step(void)
{
    u32 cursor = RAM_U32(GX9_XFER_STEP_CURSOR_ADDR);
    if (RAM_U32(cursor) == 0u) {
        return gx9_xfer_run_completion_callbacks();
    }
    return gx9_xfer_execute_step();
}

/* @refactored GX9:0x0411c8fe */
u32 gx9_xfer_execute_step(void)
{
    u32 cursor = RAM_U32(GX9_XFER_STEP_CURSOR_ADDR);
    u32 step_fn = RAM_U32(cursor);

    RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) = cursor + 4u;
    gx9_xfer_reset_descriptor();
    if (step_fn == 0u) {
        return 0u;
    }

    ((lumix_u32_fn1_t)(uintptr_t)step_fn)(GX9_THUMB_STEP_DISPATCH_NEXT);

    if (RAM_U32(RAM_U32(GX9_XFER_STEP_CURSOR_ADDR)) == 0u) {
        gx9_xfer_finalize_sequence(0u);
    }

    if (RAM_U16(GX9_XFER_DESC_ADDR + 0x04u) != 0u &&
        RAM_U8(GX9_XFER_DRIVER_BUSY_ADDR) == 0u) {
        RAM_U32(GX9_XFER_DESC_ADDR + 0x20u) = GX9_THUMB_STEP_ABORT_CB;
        gx9_xfer_submit_descriptor(GX9_XFER_DESC_ADDR);
    }
    return 1u;
}

/* @refactored GX9:0x0411cfe6 */
u32 gx9_xfer_prepare_frame_thunk(void)
{
    return gx9_op_prepare_transfer_frame();
}

/* @refactored GX9:0x0411cfe8 */
u32 gx9_xfer_reset_frame_thunk(void)
{
    return gx9_op_reset_transfer_frame();
}

/* @refactored GX9:0x0411d0b0 */
u32 gx9_xfer_lens_supports_mode(u32 mode)
{
    u32 caps_ptr = RAM_U32(GX9_LENS_CAPS_PTR_SLOT_ADDR + 0xe4u);

    switch (mode) {
    case 2u:
        return (RAM_U8(caps_ptr) & 0x02u) != 0u ? 1u : 0u;
    case 3u:
        return (RAM_U8(caps_ptr) & 0x04u) != 0u ? 1u : 0u;
    case 4u:
        return (RAM_U8(caps_ptr) & 0x08u) != 0u ? 1u : 0u;
    case 5u:
        return (RAM_U8(caps_ptr) & 0x10u) != 0u ? 1u : 0u;
    case 10u:
        return (RAM_U16(caps_ptr) & 0x0200u) != 0u ? 1u : 0u;
    case 11u:
        return (RAM_U16(caps_ptr) & 0x0400u) != 0u ? 1u : 0u;
    case 18u:
        return (RAM_U8(caps_ptr + 0x02u) & 0x02u) != 0u ? 1u : 0u;
    default:
        return 0u;
    }
}

/* @refactored GX9:0x0411e256 */
u32 gx9_xfer_get_active_op_id(void)
{
    return RAM_U32(GX9_OP_ACTIVE_SLOTS_ADDR);
}

/* @refactored GX9:0x0411e286 */
u32 gx9_xfer_get_op_state_flag(void)
{
    return (u32)RAM_U8(GX9_OP_STATE_BLOCK_ADDR + 0x0du);
}

/* ========================================================================== */
/* Section 4: Hardware Timer Arming Helpers (0x0417f244..0x0417f274)          */
/* ========================================================================== */

/* @refactored GX9:0x0417f244 */
u32 gx9_xfer_arm_hw_timer(u32 prescale, u32 ticks, u32 callback, u32 auto_start)
{
    u32 rc;
    RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x40u) = callback;
    gx9_hw_timer_configure(4u, 2u, prescale, 1u, ticks);
    rc = gx9_hw_timer_clear_irq(4u, 1u);
    if (auto_start == 1u) {
        return gx9_hw_timer_set_enable(4u, 1u);
    }
    return rc;
}

/* @refactored GX9:0x0417f274 */
u32 gx9_xfer_start_hw_timer(u32 ticks, u32 callback)
{
    RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x40u) = callback;
    gx9_hw_timer_configure(4u, 2u, 1u, 1u, ticks);
    gx9_hw_timer_clear_irq(4u, 1u);
    return gx9_hw_timer_set_enable(4u, 1u);
}

/* ========================================================================== */
/* Section 5: Step Navigation, Probe, Power & Packet Workers                  */
/*            (0x04180342..0x041815aa)                                        */
/* ========================================================================== */

/* @refactored GX9:0x04180342 */
u32 gx9_xfer_seek_step_forward(u32 target_step)
{
    u32 cursor = RAM_U32(GX9_XFER_STEP_CURSOR_ADDR);
    for (;;) {
        u32 entry = RAM_U32(cursor);
        if (entry == 0u) {
            return target_step;
        }
        if (entry == target_step) {
            RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) = cursor;
            return target_step;
        }
        cursor += 4u;
    }
}

/* @refactored GX9:0x04180640 */
u32 gx9_xfer_skip_by_submode(u32 next_cb)
{
    u32 submode = RAM_U32(GX9_XFER_SUBMODE_BLOCK_ADDR + 0x84u);
    if (submode == 0u) {
        RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x08u;
    } else if (submode == 2u) {
        RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x04u;
    }
    return gx9_chain_callback(next_cb, 0u);
}

/* @refactored GX9:0x0418067c */
u32 gx9_xfer_is_legacy_vendor2_lens(void)
{
    if (RAM_U32(GX9_LENS_STATE_ADDR + 0x400u) != 0u &&
        RAM_U16(GX9_LENS_STATE_ADDR + 0xb74u) == 2u &&
        RAM_U32(GX9_XFER_POWER_STATE_ADDR) != 1u) {
        u16 lens_id = RAM_U16(GX9_LENS_STATE_ADDR + 0x500u);
        u16 rev = RAM_U16(RAM_U32(GX9_LENS_CAPS_PTR_SLOT_ADDR) + 0x40u);
        if ((lens_id == 0x1015u && rev == 0x1120u) ||
            (lens_id == 0x1017u && rev == 0x1110u) ||
            (lens_id == 0x1018u && rev == 0x1000u)) {
            return 1u;
        }
    }
    return 0u;
}

/* @refactored GX9:0x0418070c */
u32 gx9_xfer_build_lens_probe_cmd(u32 next_cb)
{
    u32 lens_info_ptr;
    u16 ctrl_word;

    RAM_U8(GX9_LENS_STATE_ADDR + 0x4e1u) = 0u;
    RAM_U8(GX9_LENS_STATE_ADDR + 0x4e0u) = 1u;

    if (RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x0du) != 0u) {
        RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x0du) = 0u;
        return gx9_xfer_build_cmd_reset_flag(next_cb);
    }

    lens_info_ptr = RAM_U32(GX9_LENS_CAPS_PTR_SLOT_ADDR);

    if (RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x44u) == 0u) {
        if (RAM_U32(GX9_XFER_POWER_STATE_ADDR) == 1u &&
            ((RAM_U8(GX9_LENS_STATE_ADDR + 0x45du) & 1u) != 0u ||
             RAM_U8(GX9_LENS_STATE_ADDR + 0xc44u) == 1u)) {
            return gx9_xfer_build_cmd_70c8(next_cb);
        }
        if (RAM_U16(GX9_LENS_STATE_ADDR + 0xb74u) == 2u) {
            return gx9_xfer_build_cmd_80f1(next_cb);
        }
        if ((RAM_U8(lens_info_ptr) & 0x80u) != 0u) {
            return gx9_xfer_build_cmd_c0f3(next_cb);
        }
        return gx9_xfer_build_cmd_c0f1(next_cb);
    }

    ctrl_word = RAM_U16(GX9_LENS_STATE_ADDR + 0x588u);
    if ((RAM_U8(lens_info_ptr + 0x02u) & 0x40u) != 0u) {
        ctrl_word |= 0x0800u;
    } else {
        ctrl_word &= ~0x0800u;
    }
    RAM_U16(GX9_LENS_STATE_ADDR + 0x588u) = ctrl_word;

    if (RAM_U8(GX9_XFER_FAST_PATH_FLAG_ADDR) == 1u) {
        u8 rate_flag = RAM_U8(GX9_XFER_RATE_ACTIVE_FLAG_ADDR);
        u16 low_code;

        if ((gx9_lens_get_drive_rate(GX9_LENS_DRIVE_CTX_ADDR) == 0xf0u ||
             gx9_lens_get_drive_rate(GX9_LENS_DRIVE_CTX_ADDR) == 0x1e0u) &&
            rate_flag == 0u) {
            low_code = 1u;
        } else if (gx9_lens_get_drive_rate(GX9_LENS_DRIVE_CTX_ADDR) == 0x1e0u &&
                   rate_flag == 1u) {
            low_code = 2u;
        } else {
            low_code = 4u;
        }

        RAM_U16(GX9_LENS_STATE_ADDR + 0x588u) =
            (u16)((RAM_U16(GX9_LENS_STATE_ADDR + 0x588u) & 0xff00u) + low_code);

        if (RAM_U16(GX9_LENS_STATE_ADDR + 0xb74u) == 2u) {
            return gx9_xfer_build_cmd_81e3_fast(next_cb);
        }
        return gx9_xfer_build_cmd_c180_fast(next_cb);
    }

    {
        u32 legacy = gx9_xfer_is_legacy_vendor2_lens();
        u16 base_word = (u16)(RAM_U16(GX9_LENS_STATE_ADDR + 0x588u) & 0xff00u);
        if (legacy != 0u) {
            base_word = (u16)(base_word + 1u);
        }
        RAM_U16(GX9_LENS_STATE_ADDR + 0x588u) = base_word;

        if (RAM_U16(GX9_LENS_STATE_ADDR + 0xb74u) == 2u) {
            return gx9_xfer_build_cmd_81e3_std(next_cb);
        }
        return gx9_xfer_build_cmd_c180_std(next_cb);
    }
}

/* @refactored GX9:0x04180e80 */
u32 gx9_xfer_reset_bus_and_queues(u32 arg)
{
    const u16 clear_bit0_pair[2] = { 0x0000u, 0xfffeu };

    gx9_xfer_bus_pre_reset(arg);
    gx9_xfer_stop_bus_engine();
    gx9_bus_set_reset_gate(1u);
    RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x54u) = 0u;
    if (gx9_bus_query_feature_mask(0x200u) == 0u) {
        gx9_bus_notify_state(0u);
    }
    gx9_xfer_reset_timer_state();
    gx9_xfer_reset_b1e8_state();
    gx9_op_reset_deferred_queue();
    gx9_op_reset_scheduler_state();
    return gx9_xfer_write_bus_ctrl_masked(clear_bit0_pair);
}

/* @refactored GX9:0x04180eca */
u32 gx9_xfer_reset_bus_and_chain(u32 next_cb)
{
    u32 rc = gx9_xfer_reset_bus_and_queues(next_cb);
    return gx9_chain_callback(next_cb, rc);
}

/* @refactored GX9:0x04180ee0 */
u32 gx9_xfer_invoke_next_callback(u32 next_cb)
{
    return gx9_chain_callback(next_cb, 0u);
}

/* @refactored GX9:0x04180ee8 */
u32 gx9_xfer_arm_lens_wait_timer(u32 next_cb)
{
    u32 ticks = (RAM_U16(GX9_LENS_STATE_ADDR + 0x500u) == 0x0108u) ? 0xd2cau : 0x6965u;
    RAM_U32(GX9_XFER_DESC_ADDR + 0x1cu) = next_cb;
    return gx9_xfer_arm_hw_timer(1u, ticks, GX9_THUMB_STEP_TIMER_ISR_CB, 1u);
}

/* @refactored GX9:0x04180f0e */
u32 gx9_xfer_arm_lens_wait_or_bypass(u32 next_cb)
{
    if (RAM_U8(GX9_XFER_FAST_PATH_FLAG_ADDR) != 1u) {
        return gx9_xfer_arm_lens_wait_timer(next_cb);
    }
    RAM_U8(GX9_XFER_READY_FLAG_ADDR) = 1u;
    return gx9_chain_callback(next_cb, 0u);
}

/* @refactored GX9:0x04180f26 */
u32 gx9_xfer_enable_power_state_step(u32 next_cb)
{
    u32 ret = 0u;
    RAM_U32(GX9_XFER_POWER_STATE_ADDR) = 1u;
    if ((RAM_U8(GX9_XFER_STATUS_BUF_ADDR) & 0x80u) != 0u) {
        RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x09u) = 0u;
        RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x0au) = 0u;
    } else {
        u32 target = (RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x44u) == 1u)
                         ? GX9_THUMB_STEP_WAIT_OR_BYPASS
                         : GX9_THUMB_STEP_INVOKE_NEXT;
        ret = gx9_xfer_seek_step_forward(target);
    }
    return gx9_chain_callback(next_cb, ret);
}

/* @refactored GX9:0x04180f94 */
u32 gx9_xfer_dispatch_version_init(u32 next_cb)
{
    u32 ret = GX9_XFER_STEP_CURSOR_ADDR;

    if (RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x5cu) == 1u ||
        RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x60u) == 1u) {
        return gx9_populate_lens_version_flags(next_cb);
    }

    if (RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x44u) == 1u &&
        RAM_U8(GX9_XFER_FAST_PATH_FLAG_ADDR) == 1u) {
        RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 4u;
    } else {
        ret = gx9_xfer_set_step_cursor(GX9_STEP_TABLE_INIT_BASE - 0x10u);
    }
    return gx9_chain_callback(next_cb, ret);
}

/* @refactored GX9:0x04180fe0 */
u32 gx9_xfer_prepare_lens_power_state(u32 next_cb)
{
    u32 flag_80 = RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x80u);
    u32 req_power;

    if (flag_80 != 0u) {
        RAM_U16(GX9_LENS_STATE_ADDR + 0xc42u) &= ~0x0001u;
        RAM_U8(GX9_LENS_STATE_ADDR + 0xb28u) &= ~0x08u;
    }

    RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x58u) = RAM_U32(GX9_LENS_STATE_ADDR + 0xc30u);

    if ((flag_80 |
         RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x94u) |
         RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x9cu)) != 0u) {
        RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x5cu) = 1u;
    } else {
        RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x5cu) = RAM_U32(GX9_LENS_STATE_ADDR + 0xc34u);
    }

    RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x60u) = RAM_U32(GX9_LENS_STATE_ADDR + 0xc38u);

    if (gx9_xfer_force_power_enable() != 0u) {
        RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x58u) = 1u;
    }

    req_power = RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x58u);
    if (RAM_U8(GX9_LENS_STATE_ADDR + 0x4f3u) == 1u) {
        if (req_power == 1u) {
            return gx9_xfer_enable_power_state_step(next_cb);
        }
        if (req_power == 2u) {
            return gx9_disable_power_state_step(next_cb);
        }
    } else if (req_power == 1u) {
        RAM_U32(GX9_XFER_POWER_STATE_ADDR) = 1u;
    } else if (req_power == 2u) {
        RAM_U32(GX9_XFER_POWER_STATE_ADDR) = 0u;
    }

    gx9_xfer_set_step_cursor(GX9_STEP_TABLE_POWER_SEQ);
    return gx9_xfer_dispatch_version_init(next_cb);
}

/* @refactored GX9:0x041810be */
u32 gx9_xfer_pack_control_payload(void)
{
    u16 raw_ctrl = RAM_U16(GX9_LENS_STATE_ADDR + 0xc46u);
    u16 vendor_id;

    RAM_U16(GX9_XFER_CTRL_STATE_ADDR + 0x3eu) = 2u;
    RAM_U16(GX9_XFER_PAYLOAD_BUF_ADDR + 0x00u) = raw_ctrl;
    RAM_U16(GX9_XFER_PAYLOAD_BUF_ADDR + 0x02u) = (u16)gx9_xfer_encode_ctrl_word(raw_ctrl);
    RAM_U8(GX9_XFER_PAYLOAD_BUF_ADDR + 0x04u) = RAM_U8(GX9_LENS_STATE_ADDR + 0x43bu);
    RAM_U8(GX9_XFER_PAYLOAD_BUF_ADDR + 0x05u) = RAM_U8(GX9_LENS_STATE_ADDR + 0xb28u);
    RAM_U16(GX9_XFER_PAYLOAD_BUF_ADDR + 0x0au) =
        pack_u16(RAM_U8(GX9_LENS_STATE_ADDR + 0xc52u),
                 RAM_U8(GX9_LENS_STATE_ADDR + 0x58cu));
    RAM_U16(GX9_XFER_PAYLOAD_BUF_ADDR + 0x0cu) = RAM_U16(GX9_LENS_STATE_ADDR + 0x58eu);

    vendor_id = RAM_U16(GX9_LENS_STATE_ADDR + 0xb74u);
    if (vendor_id == 2u) {
        u16 flags_c42 = RAM_U16(GX9_LENS_STATE_ADDR + 0xc42u);
        bool ext_format = (RAM_U8(RAM_U32(GX9_LENS_CAPS_PTR_SLOT_ADDR) + 0x02u) & 0x40u) != 0u;
        u8 dual_caps = RAM_U8(RAM_U32(GX9_LENS_STATE_ADDR + 0x4d4u));
        u16 aux_word;

        if (ext_format) {
            RAM_U16(GX9_XFER_PAYLOAD_BUF_ADDR + 0x0eu) = flags_c42;
            if ((dual_caps & 0x0cu) == 0u) {
                return GX9_XFER_CTRL_STATE_ADDR + 0x34u;
            }
            aux_word = RAM_U16(GX9_XFER_CTRL_STATE_ADDR + 0x34u);
            RAM_U16(GX9_XFER_PAYLOAD_BUF_ADDR + 0x10u) = aux_word;
        } else {
            RAM_U16(GX9_XFER_PAYLOAD_BUF_ADDR + 0x0au) = flags_c42;
            if ((dual_caps & 0x0cu) == 0u) {
                return GX9_XFER_CTRL_STATE_ADDR + 0x34u;
            }
            aux_word = RAM_U16(GX9_XFER_CTRL_STATE_ADDR + 0x34u);
            RAM_U16(GX9_XFER_PAYLOAD_BUF_ADDR + 0x0cu) = aux_word;
        }

        RAM_U16(GX9_XFER_CTRL_STATE_ADDR + 0x3eu) = 0u;
        return (u32)aux_word;
    }

    return (u32)vendor_id;
}

/* @refactored GX9:0x0418114e */
u32 gx9_xfer_send_lens_control_packet(u32 next_cb)
{
    u8 sub_req;
    bool ext_format;
    bool is_vendor2;

    gx9_xfer_pack_control_payload();

    sub_req = RAM_U8(GX9_LENS_STATE_ADDR + 0x58bu);
    if (sub_req == 1u || sub_req == 2u) {
        RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x98u) = 1u;
    }

    ext_format = (RAM_U8(RAM_U32(GX9_LENS_CAPS_PTR_SLOT_ADDR) + 0x02u) & 0x40u) != 0u;
    is_vendor2 = (RAM_U16(GX9_LENS_STATE_ADDR + 0xb74u) == 2u);

    if (ext_format) {
        if (is_vendor2) {
            gx9_xfer_build_cmd_6011(next_cb);
        } else {
            gx9_xfer_build_cmd_6081(next_cb);
        }
    } else if (is_vendor2) {
        gx9_xfer_build_cmd_6010(next_cb);
    } else {
        gx9_xfer_build_cmd_6080(next_cb);
    }

    RAM_U8(GX9_LENS_STATE_ADDR + 0x58au) = 0xfeu;
    RAM_U8(GX9_LENS_STATE_ADDR + 0x58bu) = 0xfeu;
    RAM_U8(GX9_LENS_STATE_ADDR + 0x58cu) = 0xfeu;
    RAM_U16(GX9_LENS_STATE_ADDR + 0x58eu) = 0u;
    RAM_U8(GX9_LENS_STATE_ADDR + 0x4e1u) = 1u;
    return GX9_LENS_STATE_ADDR;
}

/* @refactored GX9:0x041811be */
u32 gx9_xfer_send_lens_ctrl_or_sync(u32 next_cb)
{
    RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x58u) = 0u;
    if (RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x44u) == 1u &&
        RAM_U8(GX9_XFER_FAST_PATH_FLAG_ADDR) == 1u) {
        RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x5cu) = 0u;
        return gx9_xfer_send_lens_control_packet(next_cb);
    }
    if (RAM_U32(GX9_XFER_POWER_STATE_ADDR) == 1u) {
        return gx9_xfer_build_cmd_a0b1(next_cb);
    }
    return gx9_xfer_build_cmd_a0b0(next_cb);
}

/* @refactored GX9:0x0418124e */
u32 gx9_xfer_arm_short_retry_timer(u32 next_cb)
{
    RAM_U32(GX9_XFER_DESC_ADDR + 0x1cu) = next_cb;
    return gx9_xfer_arm_hw_timer(1u, 0x0696u, GX9_THUMB_STEP_TIMER_ISR_CB, 1u);
}

/* @refactored GX9:0x04181260 */
u32 gx9_xfer_seek_step_backward(u32 target_step)
{
    u32 cursor = RAM_U32(GX9_XFER_STEP_CURSOR_ADDR);
    s32 steps = 0;

    for (;;) {
        u32 entry = RAM_U32(cursor);
        if (entry == 0u) {
            return target_step;
        }
        if (entry == target_step) {
            RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) = cursor;
            return target_step;
        }
        if (steps > 100) {
            return target_step;
        }
        cursor -= 4u;
        steps += 1;
    }
}

/* @refactored GX9:0x04181282 */
u32 gx9_xfer_rewind_to_probe_step(u32 next_cb)
{
    u32 rc = gx9_xfer_seek_step_backward(GX9_THUMB_STEP_PROBE_CMD);
    return gx9_chain_callback(next_cb, rc);
}

/* @refactored GX9:0x0418129c */
u32 gx9_xfer_poll_lens_power_ack(u32 next_cb)
{
    bool acked = false;
    u32 desired_power = RAM_U32(GX9_XFER_POWER_STATE_ADDR);
    u16 status_word = RAM_U16(GX9_XFER_STATUS_BUF_ADDR);

    if (RAM_U16(GX9_LENS_STATE_ADDR + 0xb74u) == 1u ||
        (desired_power == 1u && (status_word & 0x0080u) == 0u) ||
        (desired_power != 1u && (status_word & 0x0080u) != 0u)) {
        acked = true;
        gx9_xfer_seek_step_forward(GX9_THUMB_STEP_INVOKE_NEXT);
    } else {
        u8 inner = (u8)(RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x09u) + 1u);
        RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x09u) = inner;
        if (inner >= 0x14u) {
            u8 outer = (u8)(RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x0au) + 1u);
            RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x0au) = outer;
            if (outer >= 3u) {
                gx9_xfer_log_error((desired_power == 1u) ? 0x33u : 0x34u);
                return gx9_xfer_abort_on_timeout(1u);
            }
            RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x09u) = 0u;
        } else if (RAM_U8(GX9_XFER_FAST_PATH_FLAG_ADDR) == 1u) {
            RAM_U8(GX9_XFER_READY_FLAG_ADDR) = 1u;
            gx9_xfer_seek_step_forward(GX9_THUMB_STEP_REWIND_PROBE);
        } else {
            gx9_xfer_seek_step_forward(GX9_THUMB_STEP_ARM_WAIT_TIMER);
        }
    }

    if (RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x44u) == 0u &&
        RAM_U16(GX9_LENS_STATE_ADDR + 0xb74u) == 0u &&
        RAM_U16(GX9_LENS_STATE_ADDR + 0x500u) == 0x0105u) {
        return gx9_xfer_arm_short_retry_timer(next_cb);
    }

    if (!acked && RAM_U8(GX9_XFER_RATE_ACTIVE_FLAG_ADDR) != 0u) {
        return gx9_arm_mode_retry_timer(next_cb);
    }

    return gx9_chain_callback(next_cb, 0u);
}

/* @refactored GX9:0x04181362 */
u32 gx9_xfer_refresh_frame_and_rewind(u32 next_cb)
{
    u32 rc;
    if (RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x44u) == 1u &&
        RAM_U8(GX9_XFER_FAST_PATH_FLAG_ADDR) == 1u) {
        if (RAM_U32(GX9_XFER_POWER_STATE_ADDR) == 1u) {
            gx9_xfer_reset_frame_thunk();
        } else {
            gx9_xfer_prepare_frame_thunk();
        }
    }
    rc = gx9_xfer_seek_step_backward(GX9_THUMB_STEP_CTRL_OR_SYNC);
    return gx9_chain_callback(next_cb, rc);
}

/* @refactored GX9:0x041814a8 */
u32 gx9_xfer_gate_lens_ready_or_finish(u32 next_cb)
{
    RAM_U8(GX9_XFER_READY_FLAG_ADDR) = 0u;
    if (next_cb == 0u || RAM_U32(GX9_LENS_STATE_ADDR + 0x408u) != 0u) {
        return gx9_xfer_run_completion_callbacks();
    }
    RAM_U8(GX9_XFER_READY_FLAG_ADDR) = 1u;
    return ((lumix_u32_fn0_t)(uintptr_t)next_cb)();
}

/* @refactored GX9:0x04181510 */
u32 gx9_xfer_skip_four_if_inactive(u32 next_cb)
{
    if (RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x5cu) != 1u &&
        RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x60u) != 1u) {
        RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x10u;
    }
    return gx9_chain_callback(next_cb, 0u);
}

/* @refactored GX9:0x04181568 */
u32 gx9_xfer_skip_one_if_vendor2(u32 next_cb)
{
    if (RAM_U16(GX9_LENS_STATE_ADDR + 0xb74u) == 2u) {
        RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x04u;
    }
    return gx9_chain_callback(next_cb, 0u);
}

/* @refactored GX9:0x0418159a */
u32 gx9_xfer_build_cmd_70c6_or_70c7(u32 next_cb)
{
    if (RAM_U8(GX9_LENS_STATE_ADDR + 0x417u) != 0u) {
        return gx9_xfer_build_cmd_70c6(next_cb);
    }
    return gx9_xfer_build_cmd_70c7(next_cb);
}

/* @refactored GX9:0x041815aa */
u32 gx9_xfer_build_cmd_70ca_or_70cb(u32 next_cb)
{
    if (RAM_U8(GX9_LENS_STATE_ADDR + 0x417u) != 0u) {
        return gx9_xfer_build_cmd_70ca(next_cb);
    }
    return gx9_xfer_build_cmd_70cb(next_cb);
}

/* ========================================================================== */
/* Section 6: Drive-Rate Negotiation, Focus/Iris & Sequence Gates             */
/*            (0x0418161e..0x041825bc)                                        */
/* ========================================================================== */

/* @refactored GX9:0x0418161e */
u32 gx9_xfer_is_special_mode_active(void)
{
    if (gx9_cam_check_mode_enabled() != 0u && gx9_cam_get_mode_class() == 1u) {
        return 1u;
    }
    return 0u;
}

/* @refactored GX9:0x04181632 */
u32 gx9_xfer_skip_unless_mode_0x30(u32 next_cb)
{
    if (RAM_U8(GX9_LENS_STATE_ADDR + 0x40cu) == 0u &&
        (gx9_xfer_is_special_mode_active() == 0u || gx9_cam_get_submode() != 0x30u)) {
        RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x04u;
    }
    return gx9_chain_callback(next_cb, 0u);
}

/* @refactored GX9:0x04181662 */
u32 gx9_xfer_check_drive_rate_match(void)
{
    if (RAM_U8(GX9_XFER_RATE_ACTIVE_FLAG_ADDR) == 0u) {
        return 0u;
    }
    if ((gx9_lens_get_drive_rate(GX9_LENS_DRIVE_CTX_ADDR) == 0xf0u &&
         RAM_U32(GX9_LENS_STATE_ADDR + 0xc48u) == 4u) ||
        (gx9_lens_get_drive_rate(GX9_LENS_DRIVE_CTX_ADDR) == 0x1e0u &&
         RAM_U32(GX9_LENS_STATE_ADDR + 0xc48u) == 5u)) {
        return 1u;
    }
    (void)gx9_lens_get_drive_rate(GX9_LENS_DRIVE_CTX_ADDR);
    return 2u;
}

/* @refactored GX9:0x041816b2 */
u32 gx9_xfer_negotiate_drive_mode_step(u32 next_cb)
{
    u32 supported = gx9_xfer_lens_supports_mode(RAM_U32(GX9_LENS_STATE_ADDR + 0xc48u));

    if (supported == 0u) {
        RAM_U8(GX9_XFER_MODE_FALLBACK_ADDR) = 1u;
        if (RAM_U32(GX9_LENS_STATE_ADDR + 0xc48u) == 4u &&
            RAM_U8(GX9_XFER_FAST_PATH_FLAG_ADDR) == 1u) {
            u32 hook = RAM_U32(GX9_XFER_MODE_HOOK_PTR_ADDR);
            u32 ready;
            if (hook != 0u) {
                ready = ((lumix_u32_fn0_t)(uintptr_t)hook)();
                RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x74u) = ready;
            } else {
                ready = RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x74u);
            }
            if (ready != 0u) {
                u32 arg = gx9_xfer_setup_fallback_mode(RAM_U32(GX9_LENS_STATE_ADDR + 0xc48u));
                (void)gx9_xfer_apply_fallback_mode(arg);
            }
            RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x04u;
        }
    } else if (gx9_xfer_check_drive_rate_match() != 0u) {
        u32 hook = RAM_U32(GX9_XFER_MODE_HOOK_PTR_ADDR);
        u32 ready;

        RAM_U8(GX9_XFER_MODE_FALLBACK_ADDR) = 0u;
        if (hook != 0u) {
            ready = ((lumix_u32_fn0_t)(uintptr_t)hook)();
            RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x74u) = ready;
        } else {
            ready = RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x74u);
        }
        if (ready != 0u) {
            u32 arg = gx9_xfer_setup_primary_mode(RAM_U32(GX9_LENS_STATE_ADDR + 0xc48u));
            (void)gx9_xfer_apply_primary_mode(arg);
        }
        if (gx9_xfer_check_drive_rate_match() == 1u) {
            RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x04u;
        }
    }

    return gx9_chain_callback(next_cb, 0u);
}

/* @refactored GX9:0x0418177c */
u32 gx9_xfer_check_mode4_fallback_flag(u32 next_cb)
{
    RAM_U8(GX9_XFER_MODE_FALLBACK_ADDR) = 0u;
    if (RAM_U32(GX9_LENS_STATE_ADDR + 0xc48u) == 4u &&
        gx9_xfer_lens_supports_mode(4u) == 0u) {
        RAM_U8(GX9_XFER_MODE_FALLBACK_ADDR) = 1u;
    }
    return gx9_chain_callback(next_cb, 0u);
}

/* @refactored GX9:0x041817b4 */
u32 gx9_xfer_clear_sync_flg_and_chain(u32 next_cb)
{
    u32 rc = gx9_xfer_rtos_clr_flg(0x2e, ~0x3u);
    return gx9_chain_callback(next_cb, rc);
}

/* @refactored GX9:0x041817d0 */
u32 gx9_xfer_gate_lens_op_state(u32 next_cb)
{
    u32 ret = 0u;
    if (RAM_U8(GX9_LENS_STATE_ADDR + 0x4f3u) == 2u) {
        ret = gx9_xfer_set_step_cursor(GX9_STEP_TABLE_EMPTY_END);
    } else if (RAM_U16(GX9_LENS_STATE_ADDR + 0xc50u) == 0x8000u) {
        RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x04u;
        ret = GX9_XFER_STEP_CURSOR_ADDR;
    } else {
        RAM_U8(GX9_LENS_STATE_ADDR + 0xc2du) = 0u;
    }
    return gx9_chain_callback(next_cb, ret);
}

/* @refactored GX9:0x0418183e */
u32 gx9_xfer_check_vendor2_aperture_gate(void)
{
    u16 gate_cfg = RAM_U16(GX9_ROM_APERTURE_GATE_CFG);
    if (gate_cfg == 1u) {
        return 1u;
    }
    if (gate_cfg == 0u && RAM_U16(GX9_LENS_STATE_ADDR + 0xb74u) == 2u) {
        u16 lens_id = RAM_U16(GX9_LENS_STATE_ADDR + 0x500u);
        u32 exp_ptr = RAM_U32(GX9_LENS_EXPOSURE_CTX_ADDR + 0x2e0u);
        u32 value = RAM_U32(exp_ptr + 0x40u);
        u16 threshold;

        if (lens_id == 0x1005u || lens_id == 0x1007u) {
            threshold = RAM_U16(GX9_ROM_TABLE_BASE + GX9_ROM_APERTURE_THRESH_A_OFF);
        } else if (lens_id == 0x1009u || lens_id == 0x1010u || lens_id == 0x1014u) {
            threshold = RAM_U16(GX9_ROM_TABLE_BASE + GX9_ROM_APERTURE_THRESH_B_OFF);
        } else {
            return 0u;
        }

        if (value >= (u32)threshold) {
            return 1u;
        }
    }
    return 0u;
}

/* @refactored GX9:0x04181950 */
u32 gx9_xfer_dispatch_focus_or_iris_cmd(u32 next_cb)
{
    u8 cmd_kind;

    if (RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x0cu) != 0u) {
        RAM_U8(GX9_LENS_STATE_ADDR + 0xb28u) |= 0x04u;
        RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x0cu) = 0u;
    }

    if (RAM_U32(GX9_LENS_STATE_ADDR + 0x43cu) == 1u ||
        gx9_xfer_check_vendor2_aperture_gate() == 1u) {
        RAM_U8(GX9_XFER_READY_FLAG_ADDR) = 1u;
    }

    cmd_kind = RAM_U8(GX9_LENS_STATE_ADDR + 0xc40u);
    if (cmd_kind == 0u) {
        u32 next_cursor;
        if (RAM_U16(GX9_LENS_STATE_ADDR + 0xb74u) == 0u &&
            RAM_U16(GX9_LENS_STATE_ADDR + 0x500u) == 0x1016u) {
            RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0xc4u) = 1u;
            gx9_xfer_build_cmd_iris_alt(next_cb);
        } else {
            gx9_xfer_build_cmd_b0d7(next_cb);
        }
        next_cursor = RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) + 0x04u;
        RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) = next_cursor;
        return next_cursor;
    }

    if (cmd_kind == 1u) {
        if (RAM_U8(GX9_LENS_STATE_ADDR + 0x416u) != 0u) {
            return gx9_xfer_build_cmd_a0b8(next_cb);
        }
        return gx9_xfer_build_cmd_a0b9(next_cb);
    }

    if (cmd_kind == 2u) {
        return gx9_xfer_build_cmd_a0ba(next_cb);
    }

    return GX9_LENS_STATE_ADDR;
}

/* @refactored GX9:0x04181a46 */
u32 gx9_xfer_select_iris_cmd(u32 next_cb)
{
    if (RAM_U16(GX9_LENS_STATE_ADDR + 0xc50u) != 0x8000u) {
        if (RAM_U8(GX9_LENS_STATE_ADDR + 0x40du) == 1u) {
            return gx9_xfer_build_cmd_iris_hi(next_cb);
        }
        return gx9_xfer_build_cmd_iris_alt(next_cb);
    }

    if (RAM_U16(GX9_LENS_STATE_ADDR + 0xb74u) == 0u &&
        RAM_U16(GX9_LENS_STATE_ADDR + 0x500u) == 0x1016u) {
        return gx9_xfer_build_cmd_iris_alt(next_cb);
    }

    return gx9_xfer_build_cmd_b0d7(next_cb);
}

/* @refactored GX9:0x04181c90 */
u32 gx9_xfer_post_iris_step_gate(u32 next_cb)
{
    if (RAM_U8(GX9_LENS_STATE_ADDR + 0xc2du) == 0u) {
        RAM_U8(GX9_LENS_STATE_ADDR + 0xc2du) = 1u;
    }

    if (RAM_U16(GX9_LENS_STATE_ADDR + 0xb74u) == 2u &&
        (RAM_U8(GX9_XFER_STATUS_BUF_ADDR + 0x2au) & 1u) != 0u &&
        RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x06u) != 0u) {
        RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x06u) = 0u;
    } else {
        RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x04u;
    }

    if (RAM_U8(GX9_LENS_STATE_ADDR + 0x445u) != 0u) {
        RAM_U32(GX9_IS_STATE_BLOCK_ADDR + 0x10u) = 1u;
    }

    return gx9_chain_callback(next_cb, 0u);
}

/* @refactored GX9:0x04181d82 */
u32 gx9_xfer_abort_seq_if_flag_c4_clear(u32 next_cb)
{
    u32 ret = (u32)RAM_U8(GX9_XFER_SEQ_CONTINUE_FLAG_ADDR);
    if (ret == 0u) {
        ret = gx9_xfer_set_step_cursor(GX9_STEP_TABLE_EMPTY_END);
    }
    return gx9_chain_callback(next_cb, ret);
}

/* @refactored GX9:0x04181da0 */
u32 gx9_xfer_gate_pending_mode_switch(u32 next_cb)
{
    u32 ret = GX9_XFER_MODE_SWITCH_REQ_ADDR;

    if (RAM_U8(GX9_XFER_MODE_SWITCH_REQ_ADDR) == 1u) {
        RAM_U8(GX9_XFER_MODE_SWITCH_REQ_ADDR) = 0u;
        RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x08u;
        ret = GX9_XFER_STEP_CURSOR_ADDR;
    } else if (RAM_U8(GX9_XFER_MODE_HOLD_FLAG_ADDR) == 0u) {
        if (RAM_U8(GX9_XFER_MODE_FALLBACK_ADDR) == 1u) {
            RAM_U8(GX9_XFER_MODE_SWITCH_REQ_ADDR) = 0u;
            RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x08u;
            ret = GX9_XFER_STEP_CURSOR_ADDR;
        } else {
            ret = gx9_xfer_set_step_cursor(GX9_STEP_TABLE_EMPTY_END);
        }
    }

    return gx9_chain_callback(next_cb, ret);
}

/* @refactored GX9:0x04181ddc */
u32 gx9_xfer_gate_retry_flag_c2e(u32 next_cb)
{
    u32 ret = 0u;
    if (RAM_U8(GX9_XFER_RATE_ACTIVE_FLAG_ADDR) == 1u &&
        RAM_U8(GX9_LENS_STATE_ADDR + 0xc2eu) == 0u) {
        ret = gx9_xfer_set_step_cursor(GX9_STEP_TABLE_EMPTY_END);
    } else {
        RAM_U8(GX9_LENS_STATE_ADDR + 0xc2eu) = 0u;
    }
    return gx9_chain_callback(next_cb, ret);
}

/* @refactored GX9:0x04181e0e */
u32 gx9_xfer_abort_seq_if_sys_busy(u32 next_cb)
{
    u32 ret = (u32)RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x0eu);
    if (gx9_sys_check_busy_status(500u) != 0u || ret == 1u) {
        ret = gx9_xfer_set_step_cursor(GX9_STEP_TABLE_EMPTY_END);
    }
    return gx9_chain_callback(next_cb, ret);
}

/* @refactored GX9:0x04182534 */
u32 gx9_xfer_begin_sync_wait(void)
{
    RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x05u) = 1u;
    return gx9_xfer_rtos_clr_flg(0x2e, ~0x3u);
}

/* @refactored GX9:0x04182542 */
u32 gx9_xfer_signal_sync_done(u32 from_isr)
{
    RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x05u) = 0u;
    if (from_isr == 1u) {
        return gx9_xfer_rtos_iset_flg(0x2e, 1u);
    }
    return gx9_xfer_rtos_set_flg(0x2e, 1u);
}

/* @refactored GX9:0x04182574 */
u32 gx9_xfer_gate_60fps_vendor2_lens(u32 next_cb)
{
    bool keep = false;
    if (gx9_lens_get_drive_rate(GX9_LENS_DRIVE_CTX_ADDR) == 0x3cu &&
        RAM_U16(GX9_LENS_STATE_ADDR + 0xb74u) == 2u) {
        u16 lens_id = RAM_U16(GX9_LENS_STATE_ADDR + 0x500u);
        if (lens_id == 0x1001u || lens_id == 0x1002u || lens_id == 0x1004u) {
            keep = true;
        }
    }
    if (!keep) {
        RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x04u;
    }
    return gx9_chain_callback(next_cb, 0u);
}

/* @refactored GX9:0x041825bc */
u32 gx9_xfer_arm_long_settle_timer(u32 next_cb)
{
    RAM_U32(GX9_XFER_DESC_ADDR + 0x1cu) = next_cb;
    return gx9_xfer_arm_hw_timer(1u, 0x000292bbu, GX9_THUMB_STEP_TIMER_ISR_CB, 1u);
}

/* ========================================================================== */
/* Section 7: Dual I.S. / Stabilization Gates & Auxiliary Workers             */
/*            (0x0418391e..0x04186084)                                        */
/* ========================================================================== */

/* @refactored GX9:0x0418391e */
u32 gx9_xfer_is_stabilizer_locked_mode(void)
{
    u8 mode = RAM_U8(GX9_UI_STABILIZER_STATE_ADDR + 0x12cu);
    return (mode == 1u || mode == 2u) ? 1u : 0u;
}

/* @refactored GX9:0x04183934 */
u32 gx9_xfer_gate_is_startup_mode(u32 next_cb)
{
    bool keep = false;

    if (RAM_U32(GX9_LENS_STATE_ADDR + 0x630u) == 0u &&
        gx9_cam_check_mode_enabled() == 0u &&
        gx9_xfer_is_stabilizer_locked_mode() == 0u &&
        RAM_U32(GX9_IS_STATE_BLOCK_ADDR + 0x28u) != 1u) {
        u8 req = RAM_U8(GX9_LENS_STATE_ADDR + 0xc82u);
        if (req == 0x20u || req == 0x40u || req == 0x08u || req == 0x10u) {
            RAM_U8(GX9_LENS_STATE_ADDR + 0xc82u) = 0u;
            keep = true;
        } else if (req == 1u || req == 2u) {
            keep = true;
        }
    }

    if (!keep) {
        RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x04u;
    }
    return gx9_chain_callback(next_cb, 0u);
}

/* @refactored GX9:0x04183a9a */
u32 gx9_xfer_check_is_init_ready(void)
{
    if (RAM_U32(GX9_IS_STATE_BLOCK_ADDR + 0x10u) == 0u) {
        if (gx9_is_query_ready() == 0u) {
            return 0u;
        }
        RAM_U32(GX9_IS_STATE_BLOCK_ADDR + 0x10u) = 1u;
    }
    return 1u;
}

/* @refactored GX9:0x04183d20 */
u32 gx9_xfer_gate_is_deactivate(u32 next_cb)
{
    bool keep = false;

    RAM_U32(GX9_IS_STATE_BLOCK_ADDR + 0x2cu) = 0u;

    if (RAM_U32(GX9_LENS_STATE_ADDR + 0x630u) == 0u &&
        gx9_xfer_check_is_init_ready() == 0u &&
        RAM_U32(GX9_IS_STATE_BLOCK_ADDR) == 1u) {
        u16 lens_id;
        RAM_U32(GX9_IS_STATE_BLOCK_ADDR) = 0u;
        RAM_U16(GX9_LENS_STATE_ADDR + 0xc42u) |= 0x0001u;
        RAM_U8(GX9_LENS_STATE_ADDR + 0xb28u) |= 0x08u;
        RAM_U8(GX9_LENS_STATE_ADDR + 0xc82u) = 0u;

        lens_id = RAM_U16(GX9_LENS_STATE_ADDR + 0x500u);
        if (lens_id >= 0x1013u && lens_id <= 0x1018u) {
            keep = true;
        }
    }

    if (!keep) {
        RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x04u;
    }
    return gx9_chain_callback(next_cb, 0u);
}

/* @refactored GX9:0x04183f6e */
u32 gx9_xfer_gate_dualis_activate(u32 next_cb)
{
    bool activated = false;

    if ((RAM_U16(GX9_ROM_DUALIS_MODE_FLAGS) & 0x0200u) == 0u) {
        u16 vendor_id = RAM_U16(GX9_LENS_STATE_ADDR + 0xb74u);
        u8 ui_is_mode = RAM_U8(GX9_UI_STABILIZER_STATE_ADDR + 0x1cu);
        if ((vendor_id == 2u || vendor_id == 3u) &&
            (ui_is_mode == 1u || ui_is_mode == 2u) &&
            (RAM_U8(RAM_U32(GX9_LENS_STATE_ADDR + 0x4d0u) + 0x02u) & 0x01u) != 0u) {
            u32 focal_2x = (u32)RAM_U16(RAM_U32(GX9_LENS_CAPS_PTR_SLOT_ADDR) + 0x32u) << 1;
            if ((focal_2x <= 0x190u || RAM_U32(GX9_IS_STATE_BLOCK_ADDR + 0x48u) == 1u) &&
                gx9_cam_check_mode_enabled() == 0u &&
                gx9_xfer_is_stabilizer_locked_mode() == 0u) {
                RAM_U32(GX9_IS_STATE_BLOCK_ADDR) = 1u;
                RAM_U16(GX9_LENS_STATE_ADDR + 0xc42u) &= ~0x0001u;
                RAM_U8(GX9_LENS_STATE_ADDR + 0xb28u) &= ~0x08u;
                RAM_U8(GX9_LENS_STATE_ADDR + 0xc82u) = 4u;
                (void)gx9_is_publish_state(4u);
                activated = true;
            }
        }
    }

    if (!activated) {
        RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x04u;
    }
    return gx9_chain_callback(next_cb, 0u);
}

/* @refactored GX9:0x0418400c */
u32 gx9_xfer_gate_dualis_release(u32 next_cb)
{
    if (RAM_U32(GX9_IS_STATE_BLOCK_ADDR) == 1u &&
        gx9_cam_check_mode_enabled() == 0u &&
        gx9_xfer_is_stabilizer_locked_mode() == 0u) {
        RAM_U32(GX9_IS_STATE_BLOCK_ADDR) = 0u;
        RAM_U16(GX9_LENS_STATE_ADDR + 0xc42u) |= 0x0001u;
        RAM_U8(GX9_LENS_STATE_ADDR + 0xb28u) |= 0x08u;
        RAM_U8(GX9_LENS_STATE_ADDR + 0xc82u) = 0u;
        (void)gx9_is_publish_state(0u);
    } else {
        RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x04u;
    }
    return gx9_chain_callback(next_cb, 0u);
}

/* @refactored GX9:0x041840b0 */
u32 gx9_xfer_arm_dualis_delay_timer(u32 next_cb)
{
    RAM_U32(GX9_XFER_DESC_ADDR + 0x1cu) = next_cb;
    return gx9_xfer_arm_hw_timer(1u, 0xd2cbu, GX9_THUMB_STEP_TIMER_ISR_CB, 1u);
}

/* @refactored GX9:0x041855b6 */
u32 gx9_xfer_is_tele_pre_v2000_lens(void)
{
    if (RAM_U16(RAM_U32(GX9_LENS_STATE_ADDR + 0x4d0u)) < 0x2000u) {
        u16 lens_id = RAM_U16(GX9_LENS_STATE_ADDR + 0x500u);
        if (lens_id == 0x1027u || lens_id == 0x1032u) {
            return 1u;
        }
        if (lens_id == 0x1036u &&
            ((u32)RAM_U16(RAM_U32(GX9_LENS_CAPS_PTR_SLOT_ADDR) + 0x32u) << 1) > 0x190u) {
            return 1u;
        }
    }
    return 0u;
}

/* @refactored GX9:0x041855f2 */
u32 gx9_xfer_gate_tele_nibble_clear(u32 next_cb)
{
    u32 ret = 0u;
    if (gx9_cam_check_mode_enabled() != 0u &&
        gx9_xfer_is_special_mode_active() != 0u &&
        gx9_xfer_is_tele_pre_v2000_lens() != 0u) {
        u8 masked = (u8)(RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x35u) & 0x0fu);
        RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x35u) = masked;
        ret = (u32)masked;
    } else {
        ret = gx9_xfer_seek_step_forward(GX9_THUMB_STEP_TELE_SKIP_TARGET);
    }
    return gx9_chain_callback(next_cb, ret);
}

/* @refactored GX9:0x0418575a */
u32 gx9_xfer_gate_lens_1004_step(u32 next_cb)
{
    if (RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0xc0u) != 0u &&
        RAM_U16(GX9_LENS_STATE_ADDR + 0xb74u) == 0u &&
        RAM_U16(GX9_LENS_STATE_ADDR + 0x500u) == 0x1004u) {
        RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0xc0u) = 0u;
    } else {
        RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x04u;
    }
    return gx9_chain_callback(next_cb, 0u);
}

/* @refactored GX9:0x04185f02 */
u32 gx9_xfer_dispatch_post_init_or_end(u32 next_cb)
{
    u32 ret;

    RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x5cu) = 0u;
    RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x60u) = 0u;

    if (RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x44u) == 1u &&
        RAM_U8(GX9_XFER_FAST_PATH_FLAG_ADDR) == 1u) {
        return gx9_xfer_send_lens_control_packet(next_cb);
    }

    if (RAM_U16(GX9_LENS_STATE_ADDR + 0xb74u) == 2u) {
        gx9_xfer_build_cmd_vendor2_fin(next_cb);
        return gx9_xfer_set_step_cursor(GX9_STEP_TABLE_EMPTY_END);
    }

    ret = gx9_xfer_set_step_cursor(GX9_STEP_TABLE_EMPTY_END);
    return gx9_chain_callback(next_cb, ret);
}

/* @refactored GX9:0x04185f54 */
u32 gx9_xfer_clear_pending_and_advance(u32 next_cb)
{
    if (RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x94u) != 0u ||
        RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x9cu) != 0u) {
        if (RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x94u) != 0u) {
            RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x94u) = 0u;
        }
        if (RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x9cu) != 0u) {
            RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0x9cu) = 0u;
        }
    }

    if (RAM_U8(GX9_XFER_FAST_PATH_FLAG_ADDR) == 0u) {
        RAM_U8(GX9_XFER_READY_FLAG_ADDR) = 0u;
        RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x04u;
    } else if (RAM_U8(GX9_XFER_RATE_ACTIVE_FLAG_ADDR) != 0u) {
        RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x08u;
    }

    return gx9_chain_callback(next_cb, 0u);
}

/* @refactored GX9:0x04185ff6 */
u32 gx9_xfer_gate_b1e8_sequence(u32 next_cb)
{
    bool run_b1e8 = false;

    RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x11u) = 0u;
    if (RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0xccu) != 0u) {
        RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0xccu) = 0u;
        if ((RAM_U8(GX9_XFER_STATUS_BUF_ADDR + 0x2au) & 1u) != 0u) {
            run_b1e8 = true;
        }
    }

    if (!run_b1e8) {
        RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x10u;
    }
    return gx9_chain_callback(next_cb, 0u);
}

/* @refactored GX9:0x04186024 */
u32 gx9_xfer_enqueue_op18_and_chain(u32 next_cb)
{
    u32 rc = gx9_xfer_register_op_simple(0x18u);
    return gx9_chain_callback(next_cb, rc);
}

/* @refactored GX9:0x0418603c */
u32 gx9_xfer_select_b1e8_flag(void)
{
    return (RAM_U32(GX9_XFER_CTRL_STATE_ADDR + 0xccu) == 0u) ? 0xffu : 1u;
}

/* @refactored GX9:0x0418604c */
u32 gx9_xfer_poll_b1e8_retry_gate(u32 next_cb)
{
    if (RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x10u) == 0xffu &&
        RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x11u) < 6u) {
        RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x11u) =
            (u8)(RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x11u) + 1u);
    } else {
        RAM_U8(GX9_XFER_CTRL_STATE_ADDR + 0x11u) = 0u;
        RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) += 0x08u;
    }
    return gx9_chain_callback(next_cb, 0u);
}

/* @refactored GX9:0x04186074 */
u32 gx9_xfer_rewind_four_steps(u32 next_cb)
{
    RAM_U32(GX9_XFER_STEP_CURSOR_ADDR) -= 0x10u;
    return gx9_chain_callback(next_cb, 0u);
}

/* @refactored GX9:0x04186084 */
u32 gx9_xfer_mark_ready_if_rate_active(u32 next_cb)
{
    u32 ret = 0u;
    if (RAM_U8(GX9_XFER_RATE_ACTIVE_FLAG_ADDR) != 0u &&
        gx9_xfer_get_op_state_flag() == 0u) {
        RAM_U8(GX9_XFER_READY_FLAG_ADDR) = 1u;
        ret = 1u;
    }
    return gx9_chain_callback(next_cb, ret);
}

/* ========================================================================== */
/* Section 8: Low-Level RTOS IRQ & Event-Flag Primitives                      */
/*            (0x040e676c, 0x041b1c0a, 0x041d1688, 0x041d90f4)                */
/* ========================================================================== */

/* @refactored GX9:0x040e676c */
u32 gx9_xfer_rtos_iset_flg(s32 flgid, u32 setptn)
{
    if (flgid < 1 || flgid > RAM_S32(GX9_RTOS_FLG_MAX_ID_ADDR) || flgid > 0x7ffe) {
        return GX9_E_ID;
    }
    if (gx9_rtos_in_isr() == 0u) {
        return GX9_E_CTX;
    }
    return gx9_rtos_set_flg_core(flgid, setptn);
}

/* @refactored GX9:0x041b1c0a */
u32 gx9_xfer_irq_mask_and_clear(u32 irq_id)
{
    u32 prev_irq = gx9_rtos_irq_disable_save();
    u32 rc;

    gx9_rtos_irq_mask_channel(irq_id);
    rc = gx9_rtos_irq_ack_pending(irq_id);
    if (prev_irq == 0u) {
        gx9_cpu_enable_irq();
    }
    return rc;
}

/* @refactored GX9:0x041d1688 */
u32 gx9_xfer_rtos_set_flg(s32 flgid, u32 setptn)
{
    if (flgid < 1 || flgid > RAM_S32(GX9_RTOS_FLG_MAX_ID_ADDR) || flgid > 0x7ffe) {
        return GX9_E_ID;
    }
    if (gx9_rtos_in_isr() != 0u) {
        return GX9_E_CTX;
    }
    return gx9_rtos_set_flg_core(flgid, setptn);
}

/* @refactored GX9:0x041d90f4 */
u32 gx9_xfer_rtos_clr_flg(s32 flgid, u32 clrptn)
{
    u32 saved_irq;
    u32 flgcb_addr;
    u32 rc = GX9_E_OK;

    if (flgid < 1 || flgid > RAM_S32(GX9_RTOS_FLG_MAX_ID_ADDR) || flgid > 0x7ffe) {
        return GX9_E_ID;
    }
    if (gx9_rtos_in_isr() != 0u) {
        return GX9_E_CTX;
    }
    if (clrptn == 0xffffffffu) {
        return GX9_E_OK;
    }

    saved_irq = gx9_rtos_enter_critical();
    flgcb_addr = RAM_U32(GX9_RTOS_FLG_TABLE_ADDR + (u32)(flgid - 1) * 4u);
    if (flgcb_addr == 0u) {
        rc = GX9_E_NOEXS;
    } else {
        RAM_U32(flgcb_addr + 0x08u) &= clrptn;
    }
    gx9_rtos_exit_critical(saved_irq);
    return rc;
}

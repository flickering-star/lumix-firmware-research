/* Refactored readable C11 module: Panasonic Lumix GX9 Serial Transfer
 * Workers & Descriptor Builders (Cluster A).
 *
 * Covers 88 GX9 ARM/Thumb transfer-engine routines (0x04037c48 .. 0x0403a79c):
 *   - Serial/lens transfer controller MMIO register helpers (0x7c080a00)
 *   - Clock-divider table lookup, burst/speed profile sync, and line control
 *   - Transfer descriptor reset, IRQ masking, class dispatch, retry & error
 *     classification/logging, and completion handlers
 *   - Command descriptor builders for transfer opcodes 0x60xx, 0x70xx, 0x80xx,
 *     0x81xx, 0xa0xx, 0xb0xx, 0xb1xx, 0xb2xx, 0xc0xx, 0xc1xx, 0xe0xx
 *
 * All Thumb literal-pool addresses from the GX9 v1.5 main ROM (base 0x03e80000)
 * are resolved to their target MMIO registers, RAM structures, ROM tables, and
 * Thumb callback addresses.
 *
 * Descriptive protocol-analysis C11 only; not rebuildable camera firmware.
 */
#include "lumix_usb_common.h"

/* ========================================================================== */
/* Hardware MMIO, RAM State, Descriptor, and ROM Table Address Definitions    */
/* ========================================================================== */

/* Serial/lens transfer controller MMIO block (0x7c080a00) */
#define GX9_XFER_MMIO_BASE             0x7c080a00u
#define GX9_XFER_MMIO_CLK_DIV_REG      (GX9_XFER_MMIO_BASE + 0xa4u)
#define GX9_XFER_MMIO_CTRL_AA_REG      (GX9_XFER_MMIO_BASE + 0xaau)
#define GX9_XFER_MMIO_CTRL_AC_REG      (GX9_XFER_MMIO_BASE + 0xacu)
#define GX9_XFER_MMIO_BURST_B0_REG     (GX9_XFER_MMIO_BASE + 0xb0u)
#define GX9_XFER_MMIO_CTRL_B6_REG      (GX9_XFER_MMIO_BASE + 0xb6u)
#define GX9_XFER_MMIO_STATUS_BE_REG    (GX9_XFER_MMIO_BASE + 0xbeu)
#define GX9_XFER_MMIO_CTRL_E0_REG      (GX9_XFER_MMIO_BASE + 0xe0u)

/* Active 40-byte transfer descriptor and default buffers */
#define GX9_XFER_DESC_ADDR             0x06219478u
#define GX9_XFER_TX_BUF_60XX_ADDR      0x062194a0u
#define GX9_XFER_RX_BUF_70XX_ADDR      0x062194b2u
#define GX9_XFER_DEFAULT_RX_BUF_ADDR   0x062194c2u
#define GX9_XFER_DEFAULT_TX_BUF_ADDR   0x062195dcu
#define GX9_XFER_PREPARED_DESC_ADDR    0x0621a358u

/* Shared lens/transfer auxiliary RAM buffers and pointers */
#define GX9_LENS_INFO_PTR_ADDR         0x0621a1a8u
#define GX9_XFER_RX_BUF_C0F_ADDR       0x0621a2a8u
#define GX9_XFER_SEQ_AND_AUX_BUF_ADDR  0x0621a2b8u
#define GX9_XFER_RX_BUF_B0D_ADDR       (GX9_XFER_SEQ_AND_AUX_BUF_ADDR + 0x08u)
#define GX9_XFER_RX_BUF_81E3_ADDR      0x0621a2f0u
#define GX9_XFER_RX_BUF_C0E1_ADDR      0x0621a334u
#define GX9_LENS_CTX_BASE              0x0634fcb8u
#define GX9_XFER_RX_BUF_B0A_ADDR       0x063501aeu
#define GX9_XFER_RX_BUF_81EE_BASE_ADDR 0x0635093cu
#define GX9_XFER_RX_BUF_81EE_ADDR      (GX9_XFER_RX_BUF_81EE_BASE_ADDR - 0x02u)
#define GX9_LENS_ALT_CTX_BASE          0x06350cb8u

/* Transfer engine runtime state and control globals (0x05ecxxxx) */
#define GX9_XFER_SNAPSHOT_SRC_PTR_ADDR 0x05ec67d0u
#define GX9_XFER_STATE_BASE            0x05ecb200u
#define GX9_XFER_TARGET_CACHE_BASE     0x05ecb260u
#define GX9_XFER_PAYLOAD_60F0_BUF_ADDR 0x05ecb278u
#define GX9_XFER_TX_LEN_BIAS_ADDR      0x05ecb2beu
#define GX9_SCHED_MODE_ADDR            0x05ecb2c4u
#define GX9_XFER_RETRY_LIMIT_SEL_ADDR  0x05ecb2d0u
#define GX9_XFER_RETRY_ENABLE_ADDR     0x05ecb2d4u
#define GX9_XFER_FORCE_FALLBACK_ADDR   0x05ecb344u
#define GX9_XFER_ACTIVE_CLK_PTR_ADDR   0x05ecb3f4u
#define GX9_XFER_ACTIVE_BURST_PTR_ADDR 0x05ecb3f8u
#define GX9_XFER_PEND_BURST_PTR_ADDR   0x05ecb3fcu
#define GX9_XFER_PEND_CLK_PTR_ADDR     0x05ecb400u
#define GX9_XFER_BURST_SHADOW_ADDR     0x05ecb4bcu
#define GX9_XFER_B188_REMAP_FLAG_ADDR  0x05ecb4c2u
#define GX9_XFER_B189_ENABLE_FLAG_ADDR 0x05ecb4c7u
#define GX9_XFER_ABORT_FLAG_ADDR       0x05ecb4cau
#define GX9_XFER_601X_STATE_ADDR       0x05ecb4d4u
#define GX9_XFER_SPECIAL_70C8_EN_ADDR  0x05ecb4dcu

/* Error ring-log buffer and retry-limit config bytes (0x03eaxxxx / 0x03f0xxxx) */
#define GX9_XFER_ERR_LOG_BASE          0x03ea4000u
#define GX9_XFER_ERR_LOG_DESC_DST      0x03ea4120u
#define GX9_XFER_RETRY_LIMIT_BASE      0x03f00000u
#define GX9_XFER_RETRY_LIMIT_NORMAL    (GX9_XFER_RETRY_LIMIT_BASE + 0xac00u)
#define GX9_XFER_RETRY_LIMIT_ALT       (GX9_XFER_RETRY_LIMIT_BASE + 0xac02u)

/* ROM lookup tables */
#define GX9_ROM_TIMING_TABLE_A         0x04590408u
#define GX9_ROM_TIMING_TABLE_B         (GX9_ROM_TIMING_TABLE_A + 0x68u)
#define GX9_ROM_CLK_DIV_TABLE          0x0459060cu

/* Thumb callback addresses installed into descriptor/state fields */
#define GX9_CB_TIMEOUT_WRITE_AC_38     0x04038effu
#define GX9_CB_POST_B0A1               0x040390efu
#define GX9_CB_POST_6080               0x0403924du
#define GX9_CB_POST_B0D_SERIES         0x04039277u
#define GX9_CB_POST_C0F_80F1           0x04039385u
#define GX9_CB_POST_C0F8               0x04039581u
#define GX9_CB_POST_C0E1               0x0403973bu
#define GX9_CB_POST_70C2               0x040399b3u
#define GX9_CB_POST_70C_SERIES         0x04039a3du
#define GX9_CB_POST_B188               0x04039b55u
#define GX9_CB_POST_B189               0x04039c4fu
#define GX9_CB_POST_B2D7               0x04039cf5u
#define GX9_CB_POST_C180_A             0x04039dbfu
#define GX9_CB_POST_C180_B             0x04039df7u
#define GX9_CB_POST_81E3_A             0x04039e15u
#define GX9_CB_POST_81E3_B             0x0403a071u
#define GX9_CB_POST_B1FF               0x0403a2dbu
#define GX9_CB_OP_ENGINE_ERROR         0x0411c889u

/* ========================================================================== */
/* Typed Hardware & Runtime Structures                                        */
/* ========================================================================== */

typedef struct {
    u16 value;
    u16 mask;
} gx9_mmio_rmw16_t;

typedef struct {
    u16 reg_value;
    u16 min_threshold;
} gx9_clk_div_entry_t;

typedef struct {
    u32 kind;              /* +0x00: descriptor type/state word */
    u16 cmd;               /* +0x04: transfer command opcode */
    u16 arg;               /* +0x06: transfer command argument */
    u32 reserved_08;       /* +0x08 */
    u32 rx_buf_addr;       /* +0x0c: RX response buffer pointer */
    u16 rx_len;            /* +0x10: RX byte length */
    u16 tx_len;            /* +0x12: TX byte length */
    u32 tx_buf_addr;       /* +0x14: TX payload buffer pointer */
    u8  alt_speed_flag;    /* +0x18: 1 = high-speed/alternate profile transfer */
    u8  pad_19[3];         /* +0x19..+0x1b */
    u32 success_cb;        /* +0x1c: success continuation callback */
    u32 error_cb;          /* +0x20: error continuation callback */
    u32 post_cb;           /* +0x24: post-transfer response parser callback */
} gx9_xfer_desc_t;

typedef struct {
    u8  timing_profile_a;  /* +0x00: cached Table-A timing profile index */
    u8  timing_profile_b;  /* +0x01: cached Table-B timing profile index */
    u8  error_code;        /* +0x02: current transfer error status byte */
    u8  pad_03;            /* +0x03 */
    u8  retry_count;       /* +0x04: retry counter for active transfer */
    u8  burst_mode_active; /* +0x05: active burst/high-speed flag */
    u8  burst_mode_pending;/* +0x06: pending burst/high-speed flag */
    u8  irq_suppress;      /* +0x07: 1 = suppress IRQ disable on completion */
    u8  reissue_flag;      /* +0x08: 1 = abort/reissue recovery path */
    u8  transfer_busy;     /* +0x09: 1 = transfer currently active */
    u8  pad_0a[6];         /* +0x0a..+0x0f */
    u16 clock_period;      /* +0x10: active burst clock period */
    u16 last_ok_cmd;       /* +0x12: last completed command word */
    u16 last_ok_seq;       /* +0x14: last completed sequence counter */
    u16 last_err_cmd;      /* +0x16: last failed command word */
    u16 same_err_streak;   /* +0x18: consecutive identical error counter */
    u16 pad_1a;            /* +0x1a */
    u32 active_cmd_class;  /* +0x1c: command class (cmd & 0xf000) */
    u32 sub_cmd_class;     /* +0x20: sub-class word */
    u32 aux_24;            /* +0x24 */
    u32 phase_progress;    /* +0x28: transfer sub-phase progress */
    u32 trace_enable;      /* +0x2c: 1 = record trace via 0x04038614 */
    u32 special_70c8_mode; /* +0x30: 1 = special 0x70c8 reissue active */
    u32 deferred_hook_cb;  /* +0x34: deferred timeout/cleanup hook */
    u32 timeout_duration;  /* +0x38: transfer timeout duration */
    u32 reserved_3c;       /* +0x3c */
    u32 timeout_handle;    /* +0x40: transfer timeout channel/handle */
} gx9_xfer_state_t;

_Static_assert(sizeof(gx9_xfer_desc_t) == 0x28u, "gx9_xfer_desc_t size");
_Static_assert(offsetof(gx9_xfer_desc_t, post_cb) == 0x24u, "post_cb offset");
_Static_assert(offsetof(gx9_xfer_state_t, active_cmd_class) == 0x1cu, "active_cmd_class offset");
_Static_assert(offsetof(gx9_xfer_state_t, timeout_handle) == 0x40u, "timeout_handle offset");

static inline volatile gx9_xfer_desc_t *gx9_xfer_desc(void) {
    return (volatile gx9_xfer_desc_t *)(uintptr_t)GX9_XFER_DESC_ADDR;
}

static inline volatile gx9_xfer_state_t *gx9_xfer_state(void) {
    return (volatile gx9_xfer_state_t *)(uintptr_t)GX9_XFER_STATE_BASE;
}

/* ========================================================================== */
/* External Firmware & Sibling Cluster Callee Declarations                    */
/* ========================================================================== */

/* Low-level MMIO helpers outside this cluster */
extern u32  gx9_xfer_mmio_read_line_bit5(void);                             /* GX9:0x04037d78 */
extern u32  gx9_xfer_mmio_read_line_mode(void);                             /* GX9:0x04037dc8 */
extern u32  gx9_xfer_mmio_rmw_reg_ae(const gx9_mmio_rmw16_t *rmw);          /* GX9:0x04037f80 */
extern u32  gx9_xfer_mmio_rmw_reg_b8(const gx9_mmio_rmw16_t *rmw);          /* GX9:0x04037fa2 */
extern u32  gx9_xfer_mmio_rmw_reg_bc(const gx9_mmio_rmw16_t *rmw);          /* GX9:0x04037fc4 */
extern u32  gx9_xfer_mmio_write_c0_slot(u16 value, u32 slot);               /* GX9:0x04037fe6 */
extern u32  gx9_xfer_mmio_write_c8_slot(u16 value, u32 slot);               /* GX9:0x04037ff0 */
extern u32  gx9_xfer_mmio_read_reg_e0(void);                                /* GX9:0x0403800a */

/* Transfer engine phase & protocol helpers outside this cluster */
extern void gx9_xfer_start_default_class(void);                             /* GX9:0x04038182 */
extern void gx9_xfer_apply_lens_6010_quirk(u32 enable);                     /* GX9:0x04038296 */
extern void gx9_xfer_start_class_f000(void);                                /* GX9:0x040382ce */
extern void gx9_xfer_trace_record(u16 cmd, u16 arg, s16 len, u32 buf_addr); /* GX9:0x04038614 */
extern void gx9_xfer_ensure_line_mode_nonzero(void);                        /* GX9:0x040388fc */
extern u32  gx9_xfer_rate_code_to_profile(u32 rate_code);                   /* GX9:0x04038958 */
extern void gx9_xfer_start_class_6000(void);                                /* GX9:0x04038f24 */
extern void gx9_xfer_start_class_8000_c000(u32 mode_flags, u32 phase_id);   /* GX9:0x04038f3a */
extern void gx9_xfer_start_class_a000_e000(void);                           /* GX9:0x04038f56 */
extern void gx9_xfer_start_class_d000(void);                                /* GX9:0x04038f66 */
extern void gx9_xfer_start_class_7000_b000(void);                           /* GX9:0x04038fb2 */

/* OS / IRQ / Timer / Event / Memory primitives */
extern u32  gx9_xfer_timer_start(u32 handle, u32 duration);                 /* GX9:0x0417f274 */
extern void gx9_xfer_timer_stop(void);                                      /* GX9:0x0417f29c */
extern s32  gx9_xfer_query_60f0_snapshot_valid(void);                       /* GX9:0x0417f3b4 */
extern u32  gx9_xfer_event_clear_busy_wait(void);                           /* GX9:0x04182534 */
extern u32  gx9_xfer_event_signal_done(u32 from_isr);                       /* GX9:0x04182542 */
extern u32  gx9_irq_enable_source(u32 irq_id);                              /* GX9:0x041b1bec */
extern u32  gx9_irq_disable_source(u32 irq_id);                             /* GX9:0x041b1c0a */
extern void gx9_mem_zero(void *dst, u32 byte_count);                        /* GX9:0x041b4cb4 */
extern void gx9_mem_copy(void *dst, const void *src, u32 byte_count);       /* GX9:0x041b4d08 */

/* Forward declarations for mutual calls within this module */
u32 gx9_xfer_complete_on_success(void);
u32 gx9_xfer_start_current_desc(void);
u32 gx9_xfer_mmio_reset_status(void);
u32 gx9_xfer_pack_error_word(void);
u32 gx9_xfer_check_retry_budget(void);
u32 gx9_xfer_select_clock_divider(u32 period_threshold);
u32 gx9_xfer_apply_pending_speed_profile(void);

/* ========================================================================== */
/* Section 1: Serial Transfer Controller MMIO Register Helpers                */
/* ========================================================================== */

/* @refactored GX9:0x04037c48 */
u32 gx9_xfer_mmio_set_ctrl_ae_bits(u32 bits) {
    gx9_mmio_rmw16_t rmw;
    rmw.value = (u16)bits;
    rmw.mask = 0xffbbu;
    return gx9_xfer_mmio_rmw_reg_ae(&rmw);
}

/* @refactored GX9:0x04037c88 */
u32 gx9_xfer_mmio_set_mode_b8_nibble(u32 nibble) {
    gx9_mmio_rmw16_t rmw;
    rmw.value = (u16)((nibble & 0x0fu) << 8);
    rmw.mask = 0xf0ffu;
    return gx9_xfer_mmio_rmw_reg_b8(&rmw);
}

/* @refactored GX9:0x04037df0 */
u32 gx9_xfer_mmio_read_status_e0_nibble(void) {
    u32 reg_val = gx9_xfer_mmio_read_reg_e0();
    return (reg_val & 0x0fffu) >> 8;
}

/* @refactored GX9:0x04038012 */
u32 gx9_xfer_mmio_rmw_reg_e0(const gx9_mmio_rmw16_t *rmw) {
    u16 updated = (u16)(rmw->value | (rmw->mask & RAM_U16(GX9_XFER_MMIO_CTRL_E0_REG)));
    RAM_U16(GX9_XFER_MMIO_CTRL_E0_REG) = updated;
    return (u32)updated;
}

/* @refactored GX9:0x04037dfc */
u32 gx9_xfer_mmio_set_ctrl_e0_nibble(u32 nibble) {
    gx9_mmio_rmw16_t rmw;
    rmw.value = (u16)((nibble & 0x0fu) << 8);
    rmw.mask = 0xf0ffu;
    return gx9_xfer_mmio_rmw_reg_e0(&rmw);
}

/* @refactored GX9:0x04037e18 */
u32 gx9_xfer_mmio_set_ctrl_e0_enable_bit(u32 enable) {
    u16 updated = (u16)(((enable & 1u) << 4) | (RAM_U16(GX9_XFER_MMIO_CTRL_E0_REG) & 0xffefu));
    RAM_U16(GX9_XFER_MMIO_CTRL_E0_REG) = updated;
    return (u32)updated;
}

/* @refactored GX9:0x04037f70 */
u32 gx9_xfer_mmio_write_reg_aa(u32 value) {
    RAM_U16(GX9_XFER_MMIO_CTRL_AA_REG) = (u16)value;
    return value;
}

/* @refactored GX9:0x04037f78 */
u32 gx9_xfer_mmio_write_reg_ac(u32 value) {
    RAM_U16(GX9_XFER_MMIO_CTRL_AC_REG) = (u16)value;
    return value;
}

/* @refactored GX9:0x04037f92 */
u32 gx9_xfer_mmio_write_reg_b0(u32 value) {
    RAM_U16(GX9_XFER_MMIO_BURST_B0_REG) = (u16)value;
    return value;
}

/* @refactored GX9:0x04037f9a */
u32 gx9_xfer_mmio_write_reg_b6(u32 value) {
    RAM_U16(GX9_XFER_MMIO_CTRL_B6_REG) = (u16)value;
    return value;
}

/* @refactored GX9:0x04037fd6 */
u32 gx9_xfer_mmio_read_reg_be(void) {
    return (u32)RAM_U16(GX9_XFER_MMIO_STATUS_BE_REG);
}

/* @refactored GX9:0x04037fde */
u32 gx9_xfer_mmio_write_reg_be(u32 value) {
    RAM_U16(GX9_XFER_MMIO_STATUS_BE_REG) = (u16)value;
    return value;
}

/* ========================================================================== */
/* Section 2: Clock Divider, Burst Speed Profile, and Line-State Config       */
/* ========================================================================== */

/* @refactored GX9:0x04039522 */
u32 gx9_xfer_select_clock_divider(u32 period_threshold) {
    const gx9_clk_div_entry_t *table = (const gx9_clk_div_entry_t *)(uintptr_t)GX9_ROM_CLK_DIV_TABLE;
    for (u32 idx = 0u; idx < 0x1fu; idx++) {
        if (table[idx].min_threshold <= period_threshold) {
            u16 reg_val = table[idx].reg_value;
            RAM_U16(GX9_XFER_MMIO_CLK_DIV_REG) = reg_val;
            return (u32)reg_val;
        }
    }
    return period_threshold;
}

/* @refactored GX9:0x0403839c */
u32 gx9_xfer_latch_and_clear_burst_mode(void) {
    volatile gx9_xfer_state_t *state = gx9_xfer_state();
    RAM_U32(GX9_XFER_BURST_SHADOW_ADDR) = (u32)state->burst_mode_active;
    state->burst_mode_active = 0u;
    return GX9_XFER_STATE_BASE;
}

/* @refactored GX9:0x04038530 */
u32 gx9_xfer_sync_burst_mode_from_shadow(void) {
    u8 shadow = RAM_U8(GX9_XFER_BURST_SHADOW_ADDR);
    gx9_xfer_state()->burst_mode_active = shadow;
    return (u32)shadow;
}

/* @refactored GX9:0x0403853a */
u32 gx9_xfer_apply_active_speed_profile(void) {
    const void *clk_cfg = PTR32(RAM_U32(GX9_XFER_ACTIVE_CLK_PTR_ADDR));
    gx9_xfer_select_clock_divider((u32)FIELD_U16(clk_cfg, 2u));
    gx9_xfer_sync_burst_mode_from_shadow();

    volatile gx9_xfer_state_t *state = gx9_xfer_state();
    u32 result = (u32)state->burst_mode_active;
    if (result == 1u) {
        const void *burst_cfg = PTR32(RAM_U32(GX9_XFER_ACTIVE_BURST_PTR_ADDR));
        gx9_xfer_mmio_write_reg_b0((u32)FIELD_U16(burst_cfg, 2u));
        u32 period = (u32)FIELD_U16(burst_cfg, 0u);
        if (period > 0x40u) {
            period = 0x40u;
        }
        state->clock_period = (u16)period;
        result = period;
    }
    return result;
}

/* @refactored GX9:0x04038cd8 */
u32 gx9_xfer_set_irq_suppress(u32 suppress) {
    gx9_xfer_state()->irq_suppress = (u8)suppress;
    return suppress;
}

/* @refactored GX9:0x04038cde */
u32 gx9_xfer_apply_pending_speed_profile(void) {
    const void *clk_cfg = PTR32(RAM_U32(GX9_XFER_PEND_CLK_PTR_ADDR));
    gx9_xfer_select_clock_divider((u32)FIELD_U16(clk_cfg, 2u));

    volatile gx9_xfer_state_t *state = gx9_xfer_state();
    if (state->burst_mode_pending == 1u) {
        const void *burst_cfg = PTR32(RAM_U32(GX9_XFER_PEND_BURST_PTR_ADDR));
        gx9_xfer_mmio_write_reg_b0((u32)FIELD_U16(burst_cfg, 2u));
        state->clock_period = FIELD_U16(burst_cfg, 0u);
        gx9_xfer_latch_and_clear_burst_mode();
    }
    u8 pending = state->burst_mode_pending;
    state->burst_mode_active = pending;
    return (u32)pending;
}

/* @refactored GX9:0x04038912 */
u32 gx9_xfer_clear_line_mode_if_three(void) {
    u32 mode = gx9_xfer_mmio_read_line_mode();
    if (mode == 3u) {
        /* Tail-calls 0x04037dd4(0): clear bits [1:0] of MMIO +0xbc */
        gx9_mmio_rmw16_t rmw = { 0x0000u, 0xfffcu };
        return gx9_xfer_mmio_rmw_reg_bc(&rmw);
    }
    return mode;
}

/* @refactored GX9:0x04038928 */
u32 gx9_xfer_ensure_line_enable_bit(void) {
    gx9_xfer_ensure_line_mode_nonzero();
    u32 bit5 = gx9_xfer_mmio_read_line_bit5();
    if (bit5 == 0u) {
        /* Tail-calls 0x04037d84(1): set bit 5 of MMIO +0xbc */
        gx9_mmio_rmw16_t rmw = { 0x0020u, 0xffdfu };
        return gx9_xfer_mmio_rmw_reg_bc(&rmw);
    }
    return bit5;
}

/* @refactored GX9:0x040389b4 */
u32 gx9_xfer_load_timing_table_a(u32 rate_code) {
    u32 profile = gx9_xfer_rate_code_to_profile(rate_code);
    volatile gx9_xfer_state_t *state = gx9_xfer_state();
    u32 result = profile;

    if (state->timing_profile_a != (u8)profile) {
        state->timing_profile_a = (u8)profile;
        const u16 *row = U16_PTR(GX9_ROM_TIMING_TABLE_A + profile * 8u);
        for (u32 slot = 0u; slot < 4u; slot++) {
            result = gx9_xfer_mmio_write_c0_slot(row[slot], slot);
        }
    }
    return result;
}

/* @refactored GX9:0x04038a5c */
u32 gx9_xfer_load_timing_tables_ab(u32 rate_code) {
    gx9_xfer_load_timing_table_a(rate_code);
    u32 profile = gx9_xfer_rate_code_to_profile(rate_code);
    volatile gx9_xfer_state_t *state = gx9_xfer_state();
    u32 result = profile;

    if (state->timing_profile_b != (u8)profile) {
        state->timing_profile_b = (u8)profile;
        const u16 *row = U16_PTR(GX9_ROM_TIMING_TABLE_B + profile * 0x14u);
        for (u32 slot = 0u; slot < 4u; slot++) {
            result = gx9_xfer_mmio_write_c8_slot(row[slot], slot);
        }
    }
    return result;
}

/* ========================================================================== */
/* Section 3: Descriptor Reset, IRQ Masking, Dispatch & Completion Engine     */
/* ========================================================================== */

/* @refactored GX9:0x04038028 */
u32 gx9_xfer_reset_active_desc(void) {
    gx9_mem_zero(PTR32(GX9_XFER_DESC_ADDR), sizeof(gx9_xfer_desc_t));
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->rx_buf_addr = GX9_XFER_DEFAULT_RX_BUF_ADDR;
    desc->tx_buf_addr = GX9_XFER_DEFAULT_TX_BUF_ADDR;
    return GX9_XFER_DESC_ADDR;
}

/* @refactored GX9:0x04038044 */
u32 gx9_xfer_disable_all_irqs(void) {
    gx9_irq_disable_source(0x111u);
    gx9_irq_disable_source(0x112u);
    gx9_irq_disable_source(0x113u);
    gx9_irq_disable_source(0x115u);
    gx9_irq_disable_source(0x116u);
    gx9_irq_disable_source(0x117u);
    return gx9_irq_disable_source(0x118u);
}

/* @refactored GX9:0x040380a0 */
u32 gx9_xfer_is_cmd_70c8_special(void) {
    if (RAM_U32(GX9_SCHED_MODE_ADDR) == 0u &&
        RAM_U32(GX9_XFER_SPECIAL_70C8_EN_ADDR) == 1u &&
        (((RAM_U8(GX9_LENS_CTX_BASE + 0x45du) & 1u) != 0u) ||
         (RAM_U8(GX9_LENS_CTX_BASE + 0xc44u) == 1u)) &&
        gx9_xfer_desc()->cmd == 0x70c8u) {
        return 1u;
    }
    return 0u;
}

/* @refactored GX9:0x040380d6 */
u32 gx9_xfer_classify_error_code(void) {
    if (gx9_xfer_is_cmd_70c8_special() != 0u) {
        return 1u;
    }

    u8 err = gx9_xfer_state()->error_code;
    switch (err) {
    case 0x12u:
    case 0x13u:
    case 0x14u:
    case 0x15u:
    case 0x16u:
    case 0x17u:
    case 0x18u:
    case 0x19u:
    case 0x21u:
    case 0x22u:
    case 0x23u:
    case 0x25u:
    case 0x26u:
    case 0x31u:
    case 0x32u:
    case 0x33u:
    case 0x34u:
    case 0x38u:
    case 0x39u:
    case 0x3au:
    case 0x70u:
        return 1u;

    case 0x36u:
    case 0x37u:
        if ((RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) & 0x04u) != 0u) {
            return 1u;
        }
        return 2u;

    default:
        return 0u;
    }
}

/* @refactored GX9:0x040383aa */
u32 gx9_xfer_dispatch_by_cmd_class(void) {
    volatile gx9_xfer_state_t *state = gx9_xfer_state();
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    u16 cmd = desc->cmd;
    u32 cmd_class = (u32)(cmd & 0xf000u);
    u8 alt_speed = desc->alt_speed_flag;

    state->active_cmd_class = cmd_class;

    switch (cmd_class >> 12) {
    case 0x6u:
        gx9_xfer_start_class_6000();
        break;

    case 0xau:
    case 0xeu:
        if (alt_speed == 1u) {
            gx9_xfer_mmio_set_ctrl_ae_bits(0x44u);
        }
        gx9_xfer_start_class_a000_e000();
        break;

    case 0x7u:
        gx9_xfer_latch_and_clear_burst_mode();
        /* fall through into 0xb000 start path */
    case 0xbu:
        gx9_xfer_start_class_7000_b000();
        break;

    case 0x8u:
    case 0xcu: {
        u32 mode_flags;
        state->phase_progress = 0u;
        if (state->burst_mode_active == 0u) {
            mode_flags = 0x46u;
        } else {
            mode_flags = 0xc6u;
            if ((cmd & 0x0f00u) < 0x0100u) {
                desc->cmd = (u16)(cmd | 0x0100u);
            }
        }
        if (alt_speed == 1u) {
            gx9_xfer_mmio_set_ctrl_ae_bits(0x44u);
        }
        gx9_xfer_start_class_8000_c000(mode_flags, 2u);
        break;
    }

    case 0xdu:
        gx9_xfer_start_class_d000();
        break;

    case 0xfu:
        gx9_xfer_start_class_f000();
        break;

    default:
        /* Includes nibble 0x9 and nibbles 0x0..0x5 */
        if (desc->kind != 1u) {
            return 1u;
        }
        gx9_xfer_start_default_class();
        break;
    }
    return 0u;
}

/* @refactored GX9:0x04038466 */
u32 gx9_xfer_start_current_desc(void) {
    volatile gx9_xfer_state_t *state = gx9_xfer_state();
    state->transfer_busy = 1u;

    gx9_irq_enable_source(0x111u);
    gx9_irq_enable_source(0x112u);
    gx9_irq_enable_source(0x113u);
    gx9_irq_enable_source(0x115u);
    gx9_irq_enable_source(0x116u);
    gx9_irq_enable_source(0x117u);
    gx9_irq_enable_source(0x118u);

    u32 dispatch_err = gx9_xfer_dispatch_by_cmd_class();
    if (dispatch_err != 0u) {
        return dispatch_err;
    }

    u32 cmd_class = state->active_cmd_class;
    if (cmd_class == 0xb000u || cmd_class == 0x7000u || cmd_class == 0xf000u) {
        gx9_xfer_mmio_set_ctrl_e0_nibble(0x0du);
        if (gx9_xfer_is_cmd_70c8_special() != 0u && state->reissue_flag == 1u) {
            state->special_70c8_mode = 1u;
            gx9_xfer_event_clear_busy_wait();
        }
    } else if (state->reissue_flag == 1u) {
        gx9_xfer_mmio_set_mode_b8_nibble(0u);
        gx9_xfer_event_clear_busy_wait();
    }

    u32 ac_val;
    if (state->reissue_flag == 0u) {
        ac_val = 0x38u;
    } else {
        if (RAM_U16(GX9_LENS_CTX_BASE + 0xb74u) == 6u &&
            RAM_U16(GX9_LENS_CTX_BASE + 0x500u) == 0x1001u &&
            gx9_xfer_desc()->cmd == 0xb0d7u) {
            gx9_xfer_mmio_write_reg_ac(0x30u);
            state->deferred_hook_cb = GX9_CB_TIMEOUT_WRITE_AC_38;
            return GX9_CB_TIMEOUT_WRITE_AC_38;
        }
        ac_val = 0x18u;
    }
    gx9_xfer_mmio_write_reg_ac(ac_val);
    return ac_val;
}

/* @refactored GX9:0x04038576 */
u32 gx9_xfer_log_error_snapshot(void) {
    u16 slot = (u16)(RAM_U16(GX9_XFER_ERR_LOG_BASE + 0x1e0u) + 1u);
    RAM_U16(GX9_XFER_ERR_LOG_BASE + 0x1e0u) = slot;
    if (slot > 0x0fu) {
        slot = 0u;
        RAM_U16(GX9_XFER_ERR_LOG_BASE + 0x1e0u) = 0u;
    }

    volatile gx9_xfer_state_t *state = gx9_xfer_state();
    u16 *col = U16_PTR(GX9_XFER_ERR_LOG_BASE + (u32)slot * 2u);
    u16 cmd = gx9_xfer_desc()->cmd;

    col[0x00u] = cmd;
    state->last_err_cmd = cmd;
    col[0x10u] = state->last_ok_cmd;
    col[0x20u] = (u16)state->error_code;
    col[0x30u] = (u16)RAM_U32(GX9_XFER_SEQ_AND_AUX_BUF_ADDR);
    col[0x40u] = state->last_ok_seq;
    col[0x50u] = (u16)state->retry_count;

    const u8 *aux_src = U8_PTR(GX9_XFER_SEQ_AND_AUX_BUF_ADDR);
    u8 *aux_dst = U8_PTR(GX9_XFER_ERR_LOG_BASE + 0xc0u);
    for (u32 i = 0u; i < 0x42u; i++) {
        aux_dst[i] = aux_src[i];
    }

    const u8 *snap_src = (const u8 *)PTR32(RAM_U32(GX9_XFER_SNAPSHOT_SRC_PTR_ADDR));
    u8 *snap_dst = U8_PTR(GX9_XFER_ERR_LOG_DESC_DST);
    for (u32 i = 0u; i < 0x28u; i++) {
        snap_dst[i] = snap_src[i];
    }
    return 0xffu;
}

/* @refactored GX9:0x040386cc */
u32 gx9_xfer_finish_success(void) {
    volatile gx9_xfer_state_t *state = gx9_xfer_state();
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();

    state->transfer_busy = 0u;
    state->special_70c8_mode = 0u;
    gx9_xfer_timer_stop();
    gx9_xfer_apply_lens_6010_quirk(0u);

    if (state->trace_enable == 1u) {
        u16 cmd = desc->cmd;
        u16 cmd_class = (u16)(cmd & 0xf000u);
        s16 trace_len;
        u32 trace_buf;
        if (cmd_class == 0x6000u) {
            trace_len = (s16)desc->tx_len;
            trace_buf = desc->tx_buf_addr;
        } else {
            trace_len = (s16)desc->rx_len;
            trace_buf = desc->rx_buf_addr;
            if (cmd_class == 0xc000u || cmd_class == 0x8000u) {
                trace_len = (s16)(trace_len - 1);
            }
        }
        gx9_xfer_trace_record(cmd, desc->arg, trace_len, trace_buf);
    }

    state->last_ok_cmd = desc->cmd;
    state->last_ok_seq = (u16)RAM_U32(GX9_XFER_SEQ_AND_AUX_BUF_ADDR);
    gx9_xfer_mmio_reset_status();

    if (desc->alt_speed_flag == 1u) {
        RAM_U8(GX9_LENS_CTX_BASE + 0x46eu) = 0u;
        u32 mode_bits = (RAM_U32(GX9_SCHED_MODE_ADDR) == 1u) ? 0u : 0x40u;
        gx9_xfer_mmio_set_ctrl_ae_bits(mode_bits);
        gx9_xfer_apply_active_speed_profile();
    } else {
        RAM_U8(GX9_LENS_CTX_BASE + 0x46fu) = 0u;
    }

    if (state->irq_suppress == 0u) {
        gx9_xfer_disable_all_irqs();
    }

    if (state->reissue_flag == 1u) {
        state->reissue_flag = 0u;
        gx9_xfer_mmio_set_mode_b8_nibble(2u);
        gx9_xfer_event_signal_done(1u);
    }

    if (desc->post_cb != 0u) {
        lumix_void_fn_t post_fn = (lumix_void_fn_t)(uintptr_t)desc->post_cb;
        post_fn();
    }

    if (desc->success_cb == 0u) {
        return 0u;
    }
    lumix_u32_fn0_t next_fn = (lumix_u32_fn0_t)(uintptr_t)desc->success_cb;
    return next_fn();
}

/* @refactored GX9:0x0403877e */
u32 gx9_xfer_complete_on_success(void) {
    volatile gx9_xfer_state_t *state = gx9_xfer_state();
    state->retry_count = 0u;

    if (gx9_xfer_mmio_read_reg_be() != 0u) {
        gx9_xfer_mmio_write_reg_be(0u);
    }

    if (state->active_cmd_class == 0x7000u) {
        gx9_xfer_sync_burst_mode_from_shadow();
    }
    return gx9_xfer_finish_success();
}

/* @refactored GX9:0x040387a4 */
u32 gx9_xfer_handle_error_or_retry(u32 from_isr) {
    volatile gx9_xfer_state_t *state = gx9_xfer_state();
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();

    state->transfer_busy = 0u;
    gx9_xfer_timer_stop();

    /* Known lens model 0x1003 tolerated status quirks -> treat as success */
    if (RAM_U16(GX9_LENS_CTX_BASE + 0x500u) == 0x1003u) {
        u16 cmd = desc->cmd;
        u8 err = state->error_code;
        if ((cmd == 0xf077u && err == 0x27u) ||
            (FIELD_U16(PTR32(RAM_U32(GX9_LENS_INFO_PTR_ADDR)), 0x40u) < 0x1100u &&
             cmd == 0x6010u && err == 0x22u)) {
            return gx9_xfer_complete_on_success();
        }
    }

    gx9_xfer_log_error_snapshot();
    gx9_xfer_mmio_reset_status();

    if (desc->alt_speed_flag == 1u) {
        RAM_U8(GX9_LENS_CTX_BASE + 0x46eu) = 1u;
        u32 mode_bits = (RAM_U32(GX9_SCHED_MODE_ADDR) == 1u) ? 0u : 0x40u;
        gx9_xfer_mmio_set_ctrl_ae_bits(mode_bits);
        gx9_xfer_apply_active_speed_profile();
    } else {
        RAM_U8(GX9_LENS_CTX_BASE + 0x46fu) = 1u;
    }

    gx9_xfer_event_signal_done(from_isr);

    lumix_u32_fn0_t continuation;
    if (gx9_xfer_check_retry_budget() == 1u) {
        RAM_U8(GX9_LENS_CTX_BASE + 0x46fu) = 0u;
        if (state->reissue_flag != 1u) {
            return gx9_xfer_start_current_desc();
        }
        state->reissue_flag = 0u;
        gx9_xfer_disable_all_irqs();
        RAM_U8(GX9_XFER_ABORT_FLAG_ADDR) = 1u;
        gx9_xfer_mmio_set_mode_b8_nibble(2u);
        continuation = (lumix_u32_fn0_t)(uintptr_t)desc->success_cb;
    } else {
        state->irq_suppress = 0u;
        gx9_xfer_disable_all_irqs();
        RAM_U32(GX9_LENS_CTX_BASE + 0x4ecu) = gx9_xfer_pack_error_word();
        RAM_U32(GX9_LENS_CTX_BASE + 0xc3cu) = gx9_xfer_classify_error_code();
        continuation = (lumix_u32_fn0_t)(uintptr_t)desc->error_cb;
    }

    if (continuation == NULL) {
        return 0u;
    }
    return continuation();
}

/* @refactored GX9:0x040388b8 */
u32 gx9_xfer_abort_and_error(void) {
    volatile gx9_xfer_state_t *state = gx9_xfer_state();
    state->special_70c8_mode = 0u;
    state->reissue_flag = 0u;
    RAM_U8(GX9_LENS_CTX_BASE + 0x45du) = (u8)(RAM_U8(GX9_LENS_CTX_BASE + 0x45du) & 0xfeu);
    RAM_U8(GX9_LENS_CTX_BASE + 0xc44u) = 0u;
    return gx9_xfer_handle_error_or_retry(1u);
}

/* @refactored GX9:0x040388e6 */
u32 gx9_xfer_arm_timeout_timer(void) {
    volatile gx9_xfer_state_t *state = gx9_xfer_state();
    return gx9_xfer_timer_start(state->timeout_handle, state->timeout_duration);
}

/* @refactored GX9:0x04038d22 */
u32 gx9_xfer_record_error_code(u32 error_code) {
    volatile gx9_xfer_state_t *state = gx9_xfer_state();
    if ((u32)state->error_code == error_code) {
        state->same_err_streak = (u16)(state->same_err_streak + 1u);
    } else {
        state->same_err_streak = 0u;
    }
    state->error_code = (u8)error_code;

    u32 cmd_class = state->active_cmd_class;
    if (cmd_class != 0xf000u) {
        volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
        desc->error_cb = GX9_CB_OP_ENGINE_ERROR;
        desc->cmd = state->same_err_streak;
        state->active_cmd_class = 0u;
        return GX9_XFER_DESC_ADDR;
    }
    return cmd_class;
}

/* @refactored GX9:0x04038ec6 */
u32 gx9_xfer_mmio_reset_status(void) {
    gx9_xfer_mmio_write_reg_aa(0u);
    gx9_xfer_mmio_write_reg_ac(0u);
    gx9_xfer_mmio_write_reg_b6(0u);

    u32 status_nibble = gx9_xfer_mmio_read_status_e0_nibble();
    if (status_nibble == 6u) {
        return 6u;
    }
    return gx9_xfer_mmio_set_ctrl_e0_nibble(6u);
}

/* @refactored GX9:0x04038eee */
u32 gx9_xfer_pack_error_word(void) {
    volatile gx9_xfer_state_t *state = gx9_xfer_state();
    return 0x3c000000u | ((u32)state->error_code << 16) | (u32)state->last_err_cmd;
}

/* @refactored GX9:0x04038ff6 */
u32 gx9_xfer_check_retry_budget(void) {
    if (RAM_U32(GX9_XFER_RETRY_ENABLE_ADDR) == 0u) {
        return 0u;
    }

    volatile gx9_xfer_state_t *state = gx9_xfer_state();
    u32 cmd_class = state->active_cmd_class;
    switch (cmd_class) {
    case 0xf000u:
        return 1u;

    case 0x8000u:
    case 0xc000u:
    case 0xd000u:
    case 0xd100u:
    case 0xd200u:
    case 0xd300u:
        break;

    default:
        return 0u;
    }

    u8 max_retries = (RAM_U32(GX9_XFER_RETRY_LIMIT_SEL_ADDR) == 0u)
                         ? RAM_U8(GX9_XFER_RETRY_LIMIT_NORMAL)
                         : RAM_U8(GX9_XFER_RETRY_LIMIT_ALT);
    u8 next_count = (u8)(state->retry_count + 1u);
    state->retry_count = next_count;
    return (next_count <= max_retries) ? 1u : 0u;
}

/* ========================================================================== */
/* Section 4: Command 0xB0xx / 0xA0B0..0xA0B1 Builders & Target Resolver      */
/* ========================================================================== */

/* @refactored GX9:0x04039100 */
u32 gx9_xfer_prep_cmd_b0a1(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xb0a1u;
    desc->arg = RAM_U16(GX9_LENS_CTX_BASE + 0x41au);
    desc->success_cb = continuation_cb;
    desc->post_cb = GX9_CB_POST_B0A1;
    return GX9_CB_POST_B0A1;
}

/* @refactored GX9:0x04039164 */
u32 gx9_xfer_prep_cmd_b0a2(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xb0a2u;
    desc->arg = RAM_U16(GX9_LENS_CTX_BASE + 0x410u);
    desc->rx_buf_addr = GX9_XFER_RX_BUF_B0A_ADDR;
    desc->success_cb = continuation_cb;
    return continuation_cb;
}

/* @refactored GX9:0x040391ac */
u32 gx9_xfer_prep_cmd_b0aa(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xb0aau;
    desc->arg = 0u;
    desc->rx_buf_addr = GX9_XFER_RX_BUF_B0A_ADDR;
    desc->success_cb = continuation_cb;
    return continuation_cb;
}

/* @refactored GX9:0x040391d4 */
u32 gx9_xfer_prep_cmd_a0b0(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xa0b0u;
    desc->arg = 0x00feu;
    desc->success_cb = continuation_cb;
    return continuation_cb;
}

/* @refactored GX9:0x040391e4 */
u32 gx9_xfer_prep_cmd_a0b1(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xa0b1u;
    desc->arg = 0u;
    desc->success_cb = continuation_cb;
    return continuation_cb;
}

/* @refactored GX9:0x0403920a */
u32 gx9_xfer_resolve_focus_target_word(void) {
    u32 force_fallback = RAM_U32(GX9_XFER_FORCE_FALLBACK_ADDR);
    u16 primary = (RAM_U8(GX9_LENS_CTX_BASE + 0xc2du) == 0u)
                      ? RAM_U16(GX9_LENS_CTX_BASE + 0xc50u)
                      : RAM_U16(GX9_LENS_CTX_BASE + 0x438u);
    u16 fallback = RAM_U16(GX9_LENS_CTX_BASE + 0xac6u);

    u32 resolved = (primary == 0x8000u || force_fallback != 0u) ? (u32)fallback : (u32)primary;
    RAM_U8(GX9_XFER_TARGET_CACHE_BASE) = (resolved == (u32)fallback) ? 1u : 0u;

    if (force_fallback != 0u) {
        RAM_U32(GX9_XFER_FORCE_FALLBACK_ADDR) = 0u;
    }
    return resolved;
}

/* @refactored GX9:0x04039292 */
u32 gx9_xfer_prep_cmd_b0d1_indexed(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    u8 index = RAM_U8(GX9_XFER_SEQ_AND_AUX_BUF_ADDR + 0x04u);
    const u16 *lut = (const u16 *)PTR32(RAM_U32(GX9_LENS_INFO_PTR_ADDR + 0x10u));

    desc->cmd = 0xb0d1u;
    desc->arg = lut[index];
    desc->rx_buf_addr = GX9_XFER_RX_BUF_B0D_ADDR;
    desc->success_cb = continuation_cb;
    desc->post_cb = GX9_CB_POST_B0D_SERIES;
    return GX9_CB_POST_B0D_SERIES;
}

/* @refactored GX9:0x040392b6 */
u32 gx9_xfer_prep_cmd_b0d1_target(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xb0d1u;
    desc->arg = (u16)gx9_xfer_resolve_focus_target_word();
    desc->success_cb = continuation_cb;
    desc->rx_buf_addr = GX9_XFER_RX_BUF_B0D_ADDR;
    desc->post_cb = GX9_CB_POST_B0D_SERIES;
    return GX9_CB_POST_B0D_SERIES;
}

/* @refactored GX9:0x040392d6 */
u32 gx9_xfer_prep_cmd_b0d2_target(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xb0d2u;
    desc->arg = (u16)gx9_xfer_resolve_focus_target_word();
    desc->success_cb = continuation_cb;
    desc->rx_buf_addr = GX9_XFER_RX_BUF_B0D_ADDR;
    desc->post_cb = GX9_CB_POST_B0D_SERIES;
    return GX9_CB_POST_B0D_SERIES;
}

/* @refactored GX9:0x040392f6 */
u32 gx9_xfer_prep_cmd_b0d7(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xb0d7u;
    desc->arg = 0u;
    desc->rx_buf_addr = GX9_XFER_RX_BUF_B0D_ADDR;
    desc->success_cb = continuation_cb;
    desc->post_cb = GX9_CB_POST_B0D_SERIES;
    RAM_U8(GX9_XFER_TARGET_CACHE_BASE) = 1u;
    return 1u;
}

/* ========================================================================== */
/* Section 5: Command 0xC0xx / 0x80F1 / 0x70xx / 0xE0xx Descriptor Builders   */
/* ========================================================================== */

/* @refactored GX9:0x040394f6 */
u32 gx9_xfer_prep_cmd_c0f1(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xc0f1u;
    desc->arg = 0u;
    desc->rx_buf_addr = GX9_XFER_RX_BUF_C0F_ADDR;
    desc->success_cb = continuation_cb;
    desc->post_cb = GX9_CB_POST_C0F_80F1;
    return GX9_CB_POST_C0F_80F1;
}

/* @refactored GX9:0x0403958e */
u32 gx9_xfer_prep_cmd_c0f8(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xc0f8u;
    desc->arg = 0u;
    desc->rx_buf_addr = RAM_U32(GX9_LENS_INFO_PTR_ADDR) + 0x40u;
    desc->success_cb = continuation_cb;
    desc->post_cb = GX9_CB_POST_C0F8;
    return GX9_CB_POST_C0F8;
}

/* @refactored GX9:0x04039750 */
u32 gx9_xfer_prep_cmd_c0e1_highspeed(u32 continuation_cb) {
    gx9_xfer_apply_pending_speed_profile();
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xc0e1u;
    desc->arg = 0u;
    desc->rx_buf_addr = GX9_XFER_RX_BUF_C0E1_ADDR;
    desc->alt_speed_flag = 1u;
    desc->success_cb = continuation_cb;
    desc->post_cb = GX9_CB_POST_C0E1;
    return GX9_CB_POST_C0E1;
}

/* @refactored GX9:0x04039846 */
u32 gx9_xfer_prep_cmd_c0f3(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xc0f3u;
    desc->arg = 0u;
    desc->rx_buf_addr = GX9_XFER_RX_BUF_C0F_ADDR;
    desc->success_cb = continuation_cb;
    desc->post_cb = GX9_CB_POST_C0F_80F1;
    return GX9_CB_POST_C0F_80F1;
}

/* @refactored GX9:0x0403985e */
u32 gx9_xfer_prep_cmd_80f1(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0x80f1u;
    desc->arg = 0u;
    desc->rx_buf_addr = GX9_XFER_RX_BUF_C0F_ADDR;
    desc->success_cb = continuation_cb;
    desc->post_cb = GX9_CB_POST_C0F_80F1;
    return GX9_CB_POST_C0F_80F1;
}

/* @refactored GX9:0x040399d8 */
u32 gx9_xfer_prep_cmd_70c2(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0x70c2u;
    desc->arg = (u16)RAM_U8(GX9_LENS_CTX_BASE + 0xc44u);
    desc->rx_buf_addr = GX9_XFER_RX_BUF_70XX_ADDR;
    desc->success_cb = continuation_cb;
    desc->post_cb = GX9_CB_POST_70C2;
    return GX9_CB_POST_70C2;
}

/* @refactored GX9:0x040399f4 */
u32 gx9_xfer_prep_cmd_e0c3(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xe0c3u;
    desc->arg = RAM_U16(GX9_LENS_CTX_BASE + 0x418u);
    desc->success_cb = continuation_cb;
    return continuation_cb;
}

/* @refactored GX9:0x04039a58 */
u32 gx9_xfer_prep_cmd_70c6(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0x70c6u;
    desc->arg = RAM_U16(GX9_LENS_CTX_BASE + 0x410u);
    desc->rx_buf_addr = GX9_XFER_RX_BUF_70XX_ADDR;
    desc->success_cb = continuation_cb;
    desc->post_cb = GX9_CB_POST_70C_SERIES;
    return GX9_CB_POST_70C_SERIES;
}

/* @refactored GX9:0x04039a74 */
u32 gx9_xfer_prep_cmd_70c7(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0x70c7u;
    desc->arg = RAM_U16(GX9_LENS_CTX_BASE + 0x410u);
    desc->rx_buf_addr = GX9_XFER_RX_BUF_70XX_ADDR;
    desc->success_cb = continuation_cb;
    desc->post_cb = GX9_CB_POST_70C_SERIES;
    return GX9_CB_POST_70C_SERIES;
}

/* @refactored GX9:0x04039a90 */
u32 gx9_xfer_prep_cmd_70ca(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0x70cau;
    desc->arg = RAM_U16(GX9_LENS_CTX_BASE + 0x40eu);
    desc->rx_buf_addr = GX9_XFER_RX_BUF_70XX_ADDR;
    desc->success_cb = continuation_cb;
    desc->post_cb = GX9_CB_POST_70C_SERIES;
    return GX9_CB_POST_70C_SERIES;
}

/* @refactored GX9:0x04039aac */
u32 gx9_xfer_prep_cmd_70cb(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0x70cbu;
    desc->arg = RAM_U16(GX9_LENS_CTX_BASE + 0x40eu);
    desc->rx_buf_addr = GX9_XFER_RX_BUF_70XX_ADDR;
    desc->success_cb = continuation_cb;
    desc->post_cb = GX9_CB_POST_70C_SERIES;
    return GX9_CB_POST_70C_SERIES;
}

/* @refactored GX9:0x04039ac8 */
u32 gx9_xfer_prep_cmd_70c8(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0x70c8u;
    desc->arg = 0u;
    desc->rx_buf_addr = GX9_XFER_RX_BUF_70XX_ADDR;
    desc->success_cb = continuation_cb;
    desc->post_cb = GX9_CB_POST_70C_SERIES;
    return GX9_CB_POST_70C_SERIES;
}

/* @refactored GX9:0x04039ae0 */
u32 gx9_xfer_prep_cmd_a0ff(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xa0ffu;
    desc->arg = 0u;
    desc->success_cb = continuation_cb;
    return continuation_cb;
}

/* @refactored GX9:0x04039b0a */
u32 gx9_xfer_prep_cmd_e0b1(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xe0b1u;
    desc->arg = RAM_U16(GX9_LENS_CTX_BASE + 0xc42u);
    desc->success_cb = continuation_cb;
    return continuation_cb;
}

/* ========================================================================== */
/* Section 6: Command 0xB188 / 0xB189 / 0xA0B8..0xA0BA / 0xB2D7 / 0xC180 / 81E3 */
/* ========================================================================== */

/* @refactored GX9:0x04039bde */
u32 gx9_xfer_encode_b188_arg(void) {
    u32 mode = RAM_U32(GX9_LENS_CTX_BASE + 0xc48u);
    u8 remap_enabled = RAM_U8(GX9_XFER_B188_REMAP_FLAG_ADDR);

    if (remap_enabled == 1u) {
        switch (mode) {
        case 4u:
            return 0x0203u;
        case 5u:
            return 0x0304u;
        case 6u:
            return 0x0405u;
        case 0x13u:
            return 0x1112u;
        default:
            break;
        }
    }
    return (mode + ((u32)RAM_U8(GX9_LENS_CTX_BASE + 0xc4cu) << 8)) & 0xffffu;
}

/* @refactored GX9:0x04039c30 */
u32 gx9_xfer_prep_cmd_b188(u32 continuation_cb) {
    u16 encoded_arg = (u16)gx9_xfer_encode_b188_arg();
    RAM_U16(GX9_XFER_TARGET_CACHE_BASE + 0x06u) = encoded_arg;

    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xb188u;
    desc->arg = encoded_arg;
    desc->success_cb = continuation_cb;
    desc->post_cb = GX9_CB_POST_B188;
    return GX9_CB_POST_B188;
}

/* @refactored GX9:0x04039c78 */
u32 gx9_xfer_prep_cmd_b189(u32 continuation_cb) {
    RAM_U16(GX9_XFER_TARGET_CACHE_BASE + 0x06u) = 0xffffu;

    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xb189u;
    if (RAM_U8(GX9_LENS_CTX_BASE + 0xc2du) == 0u) {
        desc->arg = 0x8000u;
    } else {
        const void *alt_entry = PTR32(RAM_U32(GX9_LENS_ALT_CTX_BASE + 0x2e0u));
        desc->arg = FIELD_U16(alt_entry, 0x16u);
    }
    desc->success_cb = continuation_cb;
    desc->post_cb = GX9_CB_POST_B189;
    return GX9_CB_POST_B189;
}

/* @refactored GX9:0x04039ca8 */
u32 gx9_xfer_maybe_prep_cmd_b189(u32 continuation_cb) {
    if (RAM_U8(GX9_XFER_B189_ENABLE_FLAG_ADDR) != 0u) {
        return gx9_xfer_prep_cmd_b189(continuation_cb);
    }
    if (continuation_cb != 0u) {
        lumix_u32_fn0_t next_fn = (lumix_u32_fn0_t)(uintptr_t)continuation_cb;
        return next_fn();
    }
    return 0u;
}

/* @refactored GX9:0x04039cb8 */
u32 gx9_xfer_prep_cmd_a0b8(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xa0b8u;
    desc->arg = RAM_U16(GX9_LENS_CTX_BASE + 0x410u);
    desc->success_cb = continuation_cb;
    return continuation_cb;
}

/* @refactored GX9:0x04039ccc */
u32 gx9_xfer_prep_cmd_a0b9(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xa0b9u;
    desc->arg = RAM_U16(GX9_LENS_CTX_BASE + 0x410u);
    desc->success_cb = continuation_cb;
    return continuation_cb;
}

/* @refactored GX9:0x04039ce0 */
u32 gx9_xfer_prep_cmd_a0ba(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xa0bau;
    desc->arg = RAM_U16(GX9_LENS_CTX_BASE + 0x420u);
    desc->success_cb = continuation_cb;
    return continuation_cb;
}

/* @refactored GX9:0x04039daa */
u32 gx9_xfer_prep_cmd_b2d7(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xb2d7u;
    desc->arg = 0u;
    desc->success_cb = continuation_cb;
    desc->post_cb = GX9_CB_POST_B2D7;
    return GX9_CB_POST_B2D7;
}

/* @refactored GX9:0x0403a160 */
u32 gx9_xfer_prep_cmd_c180_a(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xc180u;
    desc->arg = RAM_U16(GX9_LENS_CTX_BASE + 0x588u);
    desc->rx_buf_addr = GX9_XFER_RX_BUF_81E3_ADDR;
    desc->success_cb = continuation_cb;
    desc->post_cb = GX9_CB_POST_C180_A;
    return GX9_CB_POST_C180_A;
}

/* @refactored GX9:0x0403a190 */
u32 gx9_xfer_prep_cmd_c180_b(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xc180u;
    desc->arg = RAM_U16(GX9_LENS_CTX_BASE + 0x588u);
    desc->rx_buf_addr = GX9_XFER_RX_BUF_81E3_ADDR;
    desc->success_cb = continuation_cb;
    desc->post_cb = GX9_CB_POST_C180_B;
    return GX9_CB_POST_C180_B;
}

/* @refactored GX9:0x0403a1ac */
u32 gx9_xfer_prep_cmd_81e3_a(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0x81e3u;
    desc->arg = RAM_U16(GX9_LENS_CTX_BASE + 0x588u);
    desc->rx_buf_addr = GX9_XFER_RX_BUF_81E3_ADDR;
    desc->success_cb = continuation_cb;
    desc->post_cb = GX9_CB_POST_81E3_A;
    return GX9_CB_POST_81E3_A;
}

/* @refactored GX9:0x0403a1c8 */
u32 gx9_xfer_prep_cmd_81e3_b(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0x81e3u;
    desc->arg = RAM_U16(GX9_LENS_CTX_BASE + 0x588u);
    desc->rx_buf_addr = GX9_XFER_RX_BUF_81E3_ADDR;
    desc->success_cb = continuation_cb;
    desc->post_cb = GX9_CB_POST_81E3_B;
    return GX9_CB_POST_81E3_B;
}

/* ========================================================================== */
/* Section 7: Command 0x60xx Payload, 0xB1FF, 0xA0D0..0xA0D5 & Class-3 Copy   */
/* ========================================================================== */

/* @refactored GX9:0x0403a1e4 */
u32 gx9_xfer_prep_cmd_6080(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    u8 hi = RAM_U8(GX9_LENS_CTX_BASE + 0x58bu);
    u8 lo = RAM_U8(GX9_LENS_CTX_BASE + 0x58au);

    desc->cmd = 0x6080u;
    desc->arg = pack_u16(hi, lo);
    desc->tx_buf_addr = GX9_XFER_TX_BUF_60XX_ADDR;
    desc->tx_len = (u16)(0x0cu - RAM_U16(GX9_XFER_TX_LEN_BIAS_ADDR));
    desc->success_cb = continuation_cb;
    desc->post_cb = GX9_CB_POST_6080;
    return GX9_CB_POST_6080;
}

/* @refactored GX9:0x0403a216 */
u32 gx9_xfer_prep_cmd_6010(u32 continuation_cb) {
    u8 hi = RAM_U8(GX9_LENS_CTX_BASE + 0x58bu);
    if (hi == 1u || hi == 2u || hi == 0xffu) {
        RAM_U16(GX9_XFER_601X_STATE_ADDR) = 2u;
    }

    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    u8 lo = RAM_U8(GX9_LENS_CTX_BASE + 0x58au);
    desc->cmd = 0x6010u;
    desc->arg = pack_u16(hi, lo);
    desc->tx_buf_addr = GX9_XFER_TX_BUF_60XX_ADDR;
    desc->tx_len = (u16)(0x0eu - RAM_U16(GX9_XFER_TX_LEN_BIAS_ADDR));
    desc->success_cb = continuation_cb;
    return continuation_cb;
}

/* @refactored GX9:0x0403a254 */
u32 gx9_xfer_prep_cmd_6081(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    u8 hi = RAM_U8(GX9_LENS_CTX_BASE + 0x58bu);
    u8 lo = RAM_U8(GX9_LENS_CTX_BASE + 0x58au);

    desc->cmd = 0x6081u;
    desc->arg = pack_u16(hi, lo);
    desc->tx_buf_addr = GX9_XFER_TX_BUF_60XX_ADDR;
    desc->tx_len = (u16)(0x10u - RAM_U16(GX9_XFER_TX_LEN_BIAS_ADDR));
    desc->success_cb = continuation_cb;
    return continuation_cb;
}

/* @refactored GX9:0x0403a280 */
u32 gx9_xfer_prep_cmd_6011(u32 continuation_cb) {
    u8 hi = RAM_U8(GX9_LENS_CTX_BASE + 0x58bu);
    if (hi == 1u || hi == 2u || hi == 0xffu) {
        RAM_U16(GX9_XFER_601X_STATE_ADDR) = 2u;
    }

    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    u8 lo = RAM_U8(GX9_LENS_CTX_BASE + 0x58au);
    desc->cmd = 0x6011u;
    desc->arg = pack_u16(hi, lo);
    desc->tx_buf_addr = GX9_XFER_TX_BUF_60XX_ADDR;
    desc->tx_len = (u16)(0x12u - RAM_U16(GX9_XFER_TX_LEN_BIAS_ADDR));
    desc->success_cb = continuation_cb;
    return continuation_cb;
}

/* @refactored GX9:0x0403a322 */
u32 gx9_xfer_prep_cmd_b1ff(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xb1ffu;
    desc->arg = 1u;
    desc->rx_buf_addr = GX9_XFER_PAYLOAD_60F0_BUF_ADDR;
    desc->success_cb = continuation_cb;
    desc->post_cb = GX9_CB_POST_B1FF;
    return GX9_CB_POST_B1FF;
}

/* @refactored GX9:0x0403a34a */
u32 gx9_xfer_build_60f0_payload(void) {
    s32 valid = gx9_xfer_query_60f0_snapshot_valid();
    u8 *payload = U8_PTR(GX9_XFER_PAYLOAD_60F0_BUF_ADDR);
    u16 snap_hdr = RAM_U16(GX9_XFER_ERR_LOG_BASE + 0x1e2u);
    u32 status_mode;

    if (valid == 1 && snap_hdr != 0x00ffu) {
        u8 hdr_lo = (u8)snap_hdr;
        u8 hdr_hi = (u8)(snap_hdr >> 8);
        u16 snap_word = RAM_U16(GX9_XFER_ERR_LOG_BASE + 0x1e4u);

        payload[0] = hdr_lo;
        RAM_U8(GX9_XFER_SEQ_AND_AUX_BUF_ADDR + 0x0au) = hdr_lo;
        payload[1] = hdr_hi;
        RAM_U8(GX9_XFER_SEQ_AND_AUX_BUF_ADDR + 0x04u) = hdr_hi;
        FIELD_U16(payload, 2u) = snap_word;
        RAM_U16(GX9_LENS_CTX_BASE + 0x4f6u) = snap_word;
        payload[4] = (u8)((RAM_U8(GX9_XFER_ERR_LOG_BASE + 0x1e6u) & 0x03u) | 0x04u);
        status_mode = 2u;
    } else {
        payload[0] = 0u;
        RAM_U8(GX9_XFER_SEQ_AND_AUX_BUF_ADDR + 0x0au) = 0u;
        RAM_U16(GX9_XFER_ERR_LOG_BASE + 0x1e2u) = 0x00ffu;
        payload[1] = 0u;
        RAM_U8(GX9_XFER_SEQ_AND_AUX_BUF_ADDR + 0x04u) = 0u;
        RAM_U16(GX9_XFER_ERR_LOG_BASE + 0x1e4u) = 0u;
        FIELD_U16(payload, 2u) = 0u;
        RAM_U16(GX9_LENS_CTX_BASE + 0x4f6u) = 0u;
        RAM_U16(GX9_XFER_ERR_LOG_BASE + 0x1e6u) = 0u;
        payload[4] = 0u;
        status_mode = 1u;
    }

    RAM_U32(GX9_LENS_CTX_BASE + 0x484u) = status_mode;
    return status_mode;
}

/* @refactored GX9:0x0403a3b4 */
u32 gx9_xfer_prep_cmd_60f0(u32 continuation_cb) {
    gx9_xfer_build_60f0_payload();
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0x60f0u;
    desc->arg = 0u;
    desc->success_cb = continuation_cb;
    desc->tx_buf_addr = GX9_XFER_PAYLOAD_60F0_BUF_ADDR;
    desc->tx_len = 5u;
    return 5u;
}

/* @refactored GX9:0x0403a5f6 */
u32 gx9_xfer_prep_cmd_a0d0(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xa0d0u;
    desc->arg = (u16)RAM_U8(GX9_LENS_CTX_BASE + 0x440u);
    desc->success_cb = continuation_cb;
    return continuation_cb;
}

/* @refactored GX9:0x0403a60a */
u32 gx9_xfer_prep_cmd_a0d1(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xa0d1u;
    desc->arg = RAM_U16(GX9_LENS_CTX_BASE + 0x442u);
    desc->success_cb = continuation_cb;
    return continuation_cb;
}

/* @refactored GX9:0x0403a61e */
u32 gx9_xfer_prep_cmd_a0d2(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xa0d2u;
    desc->arg = (u16)RAM_U8(GX9_LENS_CTX_BASE + 0x597u);
    desc->success_cb = continuation_cb;
    return continuation_cb;
}

/* @refactored GX9:0x0403a632 */
u32 gx9_xfer_prep_cmd_a0d4(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xa0d4u;
    desc->arg = 0u;
    desc->success_cb = continuation_cb;
    return continuation_cb;
}

/* @refactored GX9:0x0403a642 */
u32 gx9_xfer_prep_cmd_a0d5(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0xa0d5u;
    desc->arg = (u16)RAM_U8(GX9_LENS_CTX_BASE + 0xc52u);
    desc->success_cb = continuation_cb;
    return continuation_cb;
}

/* @refactored GX9:0x0403a656 */
u32 gx9_xfer_load_prepared_class3_desc(u32 continuation_cb) {
    gx9_xfer_mmio_set_ctrl_e0_enable_bit(0u);
    gx9_mem_copy(PTR32(GX9_XFER_DESC_ADDR), PTR32(GX9_XFER_PREPARED_DESC_ADDR),
                 sizeof(gx9_xfer_desc_t));
    gx9_xfer_desc()->success_cb = continuation_cb;
    return GX9_XFER_DESC_ADDR;
}

/* @refactored GX9:0x0403a79c */
u32 gx9_xfer_prep_cmd_81ee(u32 continuation_cb) {
    volatile gx9_xfer_desc_t *desc = gx9_xfer_desc();
    desc->cmd = 0x81eeu;
    desc->arg = 0u;
    desc->rx_buf_addr = GX9_XFER_RX_BUF_81EE_ADDR;
    desc->success_cb = continuation_cb;
    return continuation_cb;
}

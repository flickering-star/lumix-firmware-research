/* Readable C11 refactoring of Panasonic Lumix GM5 / GM1S / GM1 Program-1
 * camera-side USB callees, OSD notice queue, factory audio test engine,
 * GM1 USBMNT consumer dispatcher, settings/aspect/Photo-Style/EVF-LCD
 * controllers, diagnostic log helpers, and AF/magnifier geometry engine.
 *
 * Cluster: gm_program1_camera_callees (132 aligned body groups, 247 entries
 * across GM5, GM1S, and GM1).
 *
 * Canonical RAM/ROM addresses in unified functions follow GM5 layout; GM1S
 * and GM1 counterpart addresses and behavioral deltas are documented inline.
 * Functions whose control flow, table bounds, or hardware interfaces diverge
 * between GM5/GM1S and GM1 are provided as dedicated per-model variants.
 *
 * Descriptive protocol and firmware documentation only; NOT rebuildable
 * camera firmware.
 */

#include "lumix_usb_common.h"

/* ========================================================================== */
/* Local Types & MN103 Safe-Division Primitives                               */
/* ========================================================================== */

/* 12-byte ROM descriptor entry for camera warning/OSD notice icons. */
typedef struct {
    u16 code_id;        /* +0x00 */
    u16 disp_param;     /* +0x02 */
    u8  reserved04[3];  /* +0x04..+0x06 */
    u8  category;       /* +0x07: 2 = bitmask-tracked notice */
    u32 mask_bit;       /* +0x08: OR'd into active category-2 bitmask */
} gm_notice_desc_t;

/* 8-byte open-addressed hash dispatch slot (32-slot table in ROM). */
typedef struct {
    u32 key;
    u32 handler_addr;
} gm_hash_dispatch_slot_t;

/* 16-byte OSD aspect bounding box used by AF area clamping. */
typedef struct {
    s32 top;            /* +0x00 */
    s32 left;           /* +0x04 */
    s32 bottom;         /* +0x08 */
    s32 right;          /* +0x0c */
} gm_osd_bounds_t;

/* 92-byte (0x5c) output record written by gm_sensor_compute_scaled_window
 * (GM5 0x7bd53171 / GM1S 0x7bd51d3d / GM1 0x7bd4e9de). */
typedef struct {
    s32 status;         /* +0x00 */
    u16 scale;          /* +0x04 */
    u16 pad06;          /* +0x06 */
    s32 mode;           /* +0x08: 2 = PIP / split magnifier mode on GM5/GM1S */
    s32 box0_min[2];    /* +0x0c */
    s32 box0_max[2];    /* +0x14 */
    s32 box1_min[2];    /* +0x1c */
    s32 box1_max[2];    /* +0x24 */
    s32 pip_min[2];     /* +0x2c */
    s32 pip_max[2];     /* +0x34 */
    s32 center0[2];     /* +0x3c */
    s32 center1[2];     /* +0x44 */
    s32 pip_center[2];  /* +0x4c */
    u32 reserved54;     /* +0x54 */
    u16 edge_flags;     /* +0x58: bits 0..3 = L/R/T/B inside-margin flags */
    u16 pad5a;          /* +0x5a */
} gm_scaled_window_result_t;

/* 16-byte payload queued to the camera task for magnifier display updates. */
typedef struct {
    u32 enable;         /* +0x00: 0 = off, 1 = on */
    u16 param_a;        /* +0x04 */
    u16 pad06;          /* +0x06 */
    u32 display_kind;   /* +0x08: mapped magnifier kind (0..3) */
    u16 pos_x;          /* +0x0c */
    u16 pos_y;          /* +0x0e */
} gm_mag_cmd_payload_t;

/* MN103 signed/unsigned 32-bit divide/remainder helpers preserving hardware
 * divide-by-zero and overflow guards emitted by the compiler. */
static inline s32 gm_sdiv32(s32 num, s32 den)
{
    if (den == 0) {
        return num;
    }
    s64 q = (s64)num / (s64)den;
    if (q < 0x80000000LL && q > -0x80000001LL) {
        return (s32)q;
    }
    return num;
}

static inline s32 gm_srem32(s32 num, s32 den)
{
    if (den == 0) {
        return num >> 31;
    }
    s64 q = (s64)num / (s64)den;
    if (q < 0x80000000LL && q > -0x80000001LL) {
        return num % den;
    }
    return num >> 31;
}

static inline u32 gm_udiv32(u32 num, u32 den)
{
    if (den == 0u) {
        return num;
    }
    u64 q = (u64)num / (u64)den;
    if (q < 0x100000000ULL) {
        return (u32)q;
    }
    return num;
}

/* ========================================================================== */
/* Hardware Register, ROM Table & RAM Global Addresses (GM5 canonical)        */
/* ========================================================================== */

/* OSD / Warning Notice Queue (GM5; GM1S table=0x4036d2ec, state=0x7001dd50) */
#define GM_DISP_OVERLAY_MODE_ADDR       0x70a1fa20u /* GM1S 0x70a0b914 / GM1 0x708fc05c */
#define GM_DISP_STATUS_MASK_ADDR        0x7001dd50u /* GM1S 0x7001dd44 / GM1 0x7004daec */
#define GM_NOTICE_CUR_ACTIVE_ID         0x70a1fa30u /* GM1S 0x70a0b924 */
#define GM_NOTICE_CUR_PENDING_ID        0x70a1fa34u /* GM1S 0x70a0b928 */
#define GM_NOTICE_STATE_ARRAY_BASE      0x7001dd5cu /* GM1S 0x7001dd50 */
#define GM_NOTICE_CAT2_MASK_ADDR        0x7001deecu /* GM1S 0x7001dee0 */
#define GM_NOTICE_DIRTY_FLAG_ADDR       0x7001def0u /* GM1S 0x7001dee4 */
#define GM_NOTICE_DESC_TABLE_ADDR       0x4037b368u /* GM1S 0x4036d2ec */

/* GM1 Notice Queue */
#define GM1_NOTICE_CUR_ACTIVE_ID        0x708fc06cu
#define GM1_NOTICE_CUR_PENDING_ID       0x708fc070u
#define GM1_NOTICE_STATE_ARRAY_BASE     0x7004daf8u
#define GM1_NOTICE_CAT2_MASK_ADDR       0x7004dc64u
#define GM1_NOTICE_DIRTY_FLAG_ADDR      0x7004dc68u
#define GM1_NOTICE_DESC_TABLE_ADDR      0x40378d30u

/* Audio Factory Test Engine */
#define GM_AUDIO_TEST_STATE_ADDR        0x70a208d8u /* GM1S 0x70a0c7d0 */
#define GM_AUDIO_MIC_ACTIVE_FLAG        0x7bfda704u /* Shared GM5/GM1S */
#define GM1_AUDIO_TEST_STATE_ADDR       0x708fc5fcu
#define GM1_AUDIO_MIC_ACTIVE_FLAG       0x70015438u
#define GM1_AUDIO_STEREO_MODE_ADDR      0x70015444u
#define GM1_AUDIO_GAIN_CFG_ADDR         0x7001540au
#define GM1_AUDIO_SINE_LUT_ADDR         0x700192d4u
#define GM1_AUDIO_TONE_PCM_BUF_ADDR     0x700603c0u
#define GM1_AUDIO_TONE_DMA_PHYS_ADDR    0x100603c0u
#define GM1_AUDIO_CUSTOM_COUNT_ADDR     0x70019316u
#define GM1_AUDIO_CUSTOM_LUT_ADDR       0x70019318u
#define GM1_AUDIO_CUSTOM_PCM_BUF_ADDR   0x70060500u
#define GM1_AUDIO_CUSTOM_DMA_PHYS_ADDR  0x10060500u

/* Audio Debug Log Format Strings (ROM) */
#define GM_STR_AUDIO_TONE_SEL           0x403c4740u /* GM1S 0x403b66c8 */
#define GM_STR_AUDIO_EE_MON             0x403c4ea2u /* GM1S 0x403b6e2a / GM1 0x403b2efe */
#define GM_STR_AUDIO_EE_MON_STOP        0x403c4ebfu /* GM1S 0x403b6e47 / GM1 0x403b2f1b */
#define GM_STR_AUDIO_MIC_STOP           0x403c4f07u /* GM1S 0x403b6e8f / GM1 0x403b2f63 */
#define GM_STR_AUDIO_PLAY_STOP          0x403c4f1eu /* GM1S 0x403b6ea6 / GM1 0x403b2f7a */

/* GM1 Hardware Cache/Bus Control MMIO */
#define GM1_MMIO_BUS_GATE_REG           0x9c01202cu
#define GM1_MMIO_CACHE_CTRL_REG         0x00008070u

/* Service / RTC / System Flags (GM5 canonical) */
#define GM_SVC45_CTX_ADDR               0x70a0ffd8u /* GM1S 0x709fbf1c / GM1 0x708f6520 */
#define GM_RTC_STATUS_FLAG_ADDR         0x7bfb032au /* GM1 0x7000d85e */
#define GM_RTC_VALID_FLAG_ADDR          0x7bfb0310u /* GM1 0x7000d844 */
#define GM_RTC_INIT_DONE_ADDR           0x70a66b14u /* GM1S 0x70a4d228 / GM1 0x70902288 */
#define GM_OP4C_FLAG_A_ADDR             0x70a68fbau /* GM1S 0x70a4f6ee / GM1 0x709063da */
#define GM_OP4C_FLAG_B_ADDR             0x70a68fbbu /* GM1S 0x70a4f6ef / GM1 0x709063db */
#define GM_LED_TIMER_HANDLE_ADDR        0x70a69094u /* GM1S 0x70a4f7c8 / GM1 0x709064a4 */
#define GM_LED_TIMER_ACTIVE_ADDR        0x70a69098u /* GM1S 0x70a4f7cc / GM1 0x709064a8 */
#define GM_LED_BLINK_CB_ADDR            0x40253731u /* GM1S 0x40250dda / GM1 0x4026a0a6 */
#define GM_DMA_MEMCPY_ADDR              0x7bc78fdeu /* GM1S 0x7bc7891f / GM1 0x7bc781b0 */
#define GM_DMA_CTX_PRIMARY_ADDR         0x702702dcu /* GM1S 0x702600d8 / GM1 0x701c4a58 */
#define GM_DMA_CTX_CALLBACK_ARG_ADDR    0x702702e0u /* GM1S 0x702600dc / GM1 0x701c4a5c */
#define GM1S_QUAD_PARAM_BASE_ADDR       0x70a50ab4u /* GM1 0x709076d4 */
#define GM1_SETTINGS_STATUS_WORD_ADDR   0x7000d862u

/* Diagnostic History Ring & Log File Paths */
#define GM_HIST_RING_PTR_ADDR           0x70303cecu /* GM1S 0x702f2818 */
#define GM_HIST_RING_IDX_ADDR           0x7bfb08a2u /* Shared GM5/GM1S */
#define GM_HIST_TIMESTAMP_ADDR          0x702ffcecu /* GM1S 0x702ee818 */
#define GM1_HIST_RING_BASE_ADDR         0x7001a534u
#define GM1_HIST_RING_IDX_ADDR          0x7000ddd6u
#define GM1_HIST_TIMESTAMP_ADDR         0x70019534u
#define GM1_DEVELOP_LOG_BUF_ADDR        0x7001e534u
#define GM1_USER_LOG_BUF_ADDR           0x70028d38u
#define GM1_STR_PATH_HISTLOG            0x403ff6d8u /* "A:\\histlog.bin" */
#define GM1_STR_PATH_DEVELOP            0x403ff6e7u /* "A:\\develop.bin" */
#define GM1_STR_PATH_USERLOG            0x403ff6f6u /* "A:\\userlog.bin" */

/* GM1 USBMNT Consumer Dispatcher */
#define GM1_USBMNT_CUR_MSG_PTR_ADDR     0x700fceb8u
#define GM1_USBMNT_CLASS2_BUSY_ADDR     0x7092137cu
#define GM1_STR_USBMNT_TAG              0x403f7058u /* "USBMNT" */
#define GM1_USBMNT_HASH_TABLE_ADDR      0x403f7060u

/* Camera Settings / Aspect / Photo Style / EVF-LCD / UI State (GM5 canonical) */
#define GM_ASPECT_HASH_TABLE_ADDR       0x40489e80u /* GM1S 0x4047b8c8 */
#define GM1_ASPECT_HASH_TABLE_ADDR      0x403f5200u
#define GM_ASPECT_SETTING_RAM_ADDR      0x701af0ceu /* GM1S 0x701aec4a / GM1 0x70102b22 */
#define GM_ASPECT_SETTING_NVM_ADDR      0x7bfb004eu /* GM1 0x7000d576 */
#define GM_SVC_READY_FLAG_ADDR          0x70a67552u /* GM1S 0x70a4dc86 / GM1 0x709024ba */
#define GM_UI_DIRTY_FLAG0_ADDR          0x701a88c8u /* GM1S 0x701a8440 / GM1 0x700fc960 */
#define GM_UI_DIRTY_FLAG1_ADDR          0x701a88c9u /* GM1S 0x701a8441 / GM1 0x700fc961 */
#define GM_UI_DIRTY_FLAG2_ADDR          0x701a88cau /* GM1S 0x701a8442 / GM1 0x700fc962 */
#define GM_UI_PUB_PTR0_ADDR             0x701a88b8u /* GM1S 0x701a8430 / GM1 0x700fc950 */
#define GM_UI_PUB_PTR1_ADDR             0x701a88bcu /* GM1S 0x701a8434 / GM1 0x700fc954 */
#define GM_UI_PUB_PTR2_ADDR             0x701a88c0u /* GM1S 0x701a8438 / GM1 0x700fc958 */
#define GM_UI_PUB_PTR3_ADDR             0x701a88c4u /* GM1S 0x701a843c / GM1 0x700fc95c */
#define GM_UI_PUB_CTX_ADDR              0x701a85b4u /* GM1S 0x701a812c / GM1 0x700fc684 */
#define GM_UI_PUB_SRC0_ADDR             0x701ad588u /* GM1S 0x701ad104 / GM1 0x701011c8 */
#define GM_UI_PUB_SRC1_ADDR             0x701b0fa0u /* GM1S 0x701b0b1c / GM1 0x701048f0 */
#define GM_UI_PUB_SRC2_ADDR             0x701b1584u /* GM1S 0x701b1100 / GM1 0x70104948 */
#define GM_UI_PUB_SRC3_ADDR             0x701af360u /* GM1S 0x701aeedc / GM1 0x70102d8c */
#define GM_UI_PUB_MODE_BYTE_ADDR        0x701af0d0u /* GM1S 0x701aec4c / GM1 0x70102b24 */

#define GM_EVF_PENDING_FLAG_ADDR        0x70a676aau /* GM1S 0x70a4ddde / GM1 0x7090261a */
#define GM_EVF_TARGET_MODE_ADDR         0x70a676acu /* GM1S 0x70a4dde0 / GM1 0x7090261c */
#define GM_EVF_POLICY_RAM_ADDR          0x701af20cu /* GM1S 0x701aed88 */
#define GM_EVF_POLICY_NVM_ADDR          0x7bfb018cu /* Shared GM5/GM1S */
#define GM_EVF_AUX_STATE_ADDR           0x701af245u /* GM1S 0x701aedc1 */

#define GM_SYS_EVT_READY_ADDR           0x70a676d4u /* GM1S 0x70a4de08 / GM1 0x70902634 */
#define GM_SYS_EVT_FLAGS_ADDR           0x701b7090u /* GM1S 0x701b6c08 / GM1 0x70109990 */
#define GM_SYS_EVT07_ARG_ADDR           0x701a8b74u /* GM1S 0x701a86ec / GM1 0x700fcbd8 */
#define GM_SYS_EVT07_REQ_ADDR           0x701a8bf0u /* GM1S 0x701a8768 / GM1 0x700fcc50 */
#define GM_SYS_EVT07_RSP_ADDR           0x701a8bf4u /* GM1S 0x701a876c / GM1 0x700fcc54 */
#define GM1_SYS_EVT0E_ARG_ADDR          0x700fccd0u
#define GM1_SYS_EVT0E_RSP_ADDR          0x700fccd4u
#define GM_SYS_EVT1F_REQ_ADDR           0x701b5500u /* GM1S 0x701b5078 / GM1 0x701085f4 */
#define GM_SYS_EVT1F_RSP_ADDR           0x701b5504u /* GM1S 0x701b507c / GM1 0x701085f8 */

/* Active Recording / Photo Style / AF State Block (GM5 canonical) */
#define GM_REC_MODE_ADDR                0x701ad604u /* GM1S 0x701ad180 / GM1 0x70101224 */
#define GM_REC_SUBMODE_ADDR             0x701ad605u /* GM1S 0x701ad181 / GM1 0x70101225 */
#define GM_REC_DRIVE_MODE_ADDR          0x701ad630u /* GM1S 0x701ad1ac / GM1 0x7010124c */
#define GM_PSTYLE_ACTIVE_ADDR           0x701ad636u /* GM1S 0x701ad1b2 */
#define GM_PSTYLE_PARAM_BUF_ADDR        0x701ad637u /* GM1S 0x701ad1b3 */
#define GM_PSTYLE_DERIVED_A_ADDR        0x701ad63eu /* GM1S 0x701ad1ba */
#define GM_PSTYLE_DERIVED_B_ADDR        0x701ad643u /* GM1S 0x701ad1bf */
#define GM_PSTYLE_SUB_IDX_ADDR          0x701ad649u /* GM1S 0x701ad1c5 */
#define GM_PSTYLE_PRESET_RAM_ADDR       0x701af0c9u /* GM1S 0x701aec45 */
#define GM_PSTYLE_PRESET_NVM_ADDR       0x7bfb0049u /* Shared GM5/GM1S */
#define GM_PSTYLE_MIRROR_ADDR           0x701ad905u /* GM1S 0x701ad481 */
#define GM_PSTYLE_SEL_RAM_ADDR          0x701af0d5u /* GM1S 0x701aec51 */
#define GM_PSTYLE_SEL_NVM_ADDR          0x7bfb0055u /* Shared GM5/GM1S */
#define GM_PSTYLE_ALT_RAM_ADDR          0x701af2a9u /* GM1S 0x701aee25 */
#define GM_PSTYLE_ALT_NVM_ADDR          0x7bfb0229u /* Shared GM5/GM1S */
#define GM_CAM_FLAGS_WORD_ADDR          0x701af0e0u /* GM1S 0x701aec5c */
#define GM_AF_LOCK_FLAG_ADDR            0x701af0cau /* GM1S 0x701aec46 / GM1 0x70102b1d */
#define GM_AF_SUBMODE_ADDR              0x701af0d8u /* GM1S 0x701aec54 / GM1 0x70102b51 */
#define GM_AF_STATE_CACHE_ADDR          0x701af247u /* GM1S 0x701aedc3 / GM1 0x70102cb5 */
#define GM_AF_STATE_ACTIVE_ADDR         0x701af365u /* GM1S 0x701aeee1 / GM1 0x70102d91 */
#define GM_AF_AUX_BYTE_ADDR             0x701af14au /* GM1S 0x701aecc6 / GM1 0x70102bd2 */
#define GM_OPMODE_REMAP_FLAG_ADDR       0x701af2a8u /* GM1S 0x701aee24 / GM1 0x70102d27 */
#define GM_CAM_STATUS_BITS_ADDR         0x701a8e5cu /* GM1S 0x701a89d8 */
#define GM1_CAM_STATUS_BITS_ADDR        0x700fce64u
#define GM1_AF_MODE_STATE_BYTE_ADDR     0x70902684u
#define GM_PREVIEW_CFG_WORD_ADDR        0x7bfb0064u /* Shared GM5/GM1S */
#define GM_PREVIEW_GATE_BYTE_ADDR       0x701a9507u /* GM1S 0x701a9083 / GM1 0x700fd493 */
#define GM_AF_SYNC_ENABLE_ADDR          0x701af153u /* GM1S 0x701aeccf / GM1 0x70102be2 */
#define GM_MAG_KIND_BYTE_ADDR           0x70a67847u /* GM1S 0x70a4df83 */
#define GM_DRIVE_OVERRIDE_ADDR          0x70a67878u /* GM1S 0x70a4dfb4 / GM1 0x709026d4 */
#define GM_DRIVE_STATE_ADDR             0x70a67864u /* GM1S 0x70a4dfa0 / GM1 0x709026c0 */
#define GM_MODE_EVT_ARG_ADDR            0x70a67874u /* GM1S 0x70a4dfb0 / GM1 0x709026d0 */
#define GM_MODE_EVT_CUR_ADDR            0x70a67876u /* GM1S 0x70a4dfb2 / GM1 0x709026d2 */
#define GM_MODE_EVT_PREV_ADDR           0x70a67877u /* GM1S 0x70a4dfb3 / GM1 0x709026d3 */
#define GM_MODE_PENDING_ARG_ADDR        0x70a67884u /* GM1S 0x70a4dfc0 / GM1 0x709026e0 */
#define GM_UI_REFRESH_COND_ADDR         0x701ad927u /* GM1S 0x701ad4a3 / GM1 0x7010153d */
#define GM_UI_REFRESH_DEFERRED_ADDR     0x701ad574u /* GM1S 0x701ad0f0 / GM1 0x701011b4 */
#define GM_BUTTON_LOCK_STATE_ADDR       0x70a67978u /* GM1S 0x70a4e0b4 */
#define GM_AF_OVERRIDE_FLAG_ADDR        0x701ad914u /* GM1S 0x701ad490 / GM1 0x7010152c */
#define GM1_UI_LIVE_OVERLAY_ADDR        0x7010128du
#define GM_STORAGE_PENDING_A_ADDR       0x70a683b8u /* GM1S 0x70a4eaf8 / GM1 0x70902878 */
#define GM_STORAGE_BASE_CNT_ADDR        0x70a683c0u /* GM1S 0x70a4eb00 / GM1 0x70902880 */

/* AF Area & Magnifier Geometry Cache (GM5 canonical) */
#define GM_AF_ASPECT_CODE_ADDR          0x701ad8d4u /* GM1S 0x701ad450 / GM1 0x701014ec */
#define GM_AF_DUAL_MODE_FLAG_ADDR       0x701ad8dau /* GM1S 0x701ad456 / GM1 0x701014f2 */
#define GM_AF_NVM_SIZE_STD_ADDR         0x7bfb0096u /* GM1 0x7000d5e0 */
#define GM_AF_NVM_POS_X_ADDR            0x7bfb009au /* GM1 0x7000d5e4 */
#define GM_AF_NVM_POS_Y_ADDR            0x7bfb009cu /* GM1 0x7000d5e6 */
#define GM_AF_NVM_SIZE_ALT_ADDR         0x7bfb009eu /* GM1 0x7000d5e8 */
#define GM_AF_ALT_POS_X_ADDR            0x701b158cu /* GM1S 0x701b1108 / GM1 0x70104950 */
#define GM_AF_ALT_POS_Y_ADDR            0x701b158eu /* GM1S 0x701b110a / GM1 0x70104952 */
#define GM_AF_AXIS_POS_X_ADDR           0x701af156u /* GM1S 0x701aecd2 / GM1 0x70102be8 */
#define GM_AF_AXIS_POS_Y_ADDR           0x701af158u /* GM1S 0x701aecd4 / GM1 0x70102bea */
#define GM_AF_AXIS_SEL_ADDR             0x701af15au /* GM1S 0x701aecd6 / GM1 0x70102bec */
#define GM_AF_CUR_OSD_X_ADDR            0x701af112u /* GM1S 0x701aec8e / GM1 0x70102b88 */
#define GM_AF_CUR_OSD_Y_ADDR            0x701af114u /* GM1S 0x701aec90 / GM1 0x70102b8a */
#define GM_AF_CUR_BOX_W_ADDR            0x701af116u /* GM1S 0x701aec92 / GM1 0x70102b8c */
#define GM_AF_CUR_BOX_H_ADDR            0x701af118u /* GM1S 0x701aec94 / GM1 0x70102b8e */
#define GM_AF_CUR_RAW_X_ADDR            0x701af11au /* GM1S 0x701aec96 / GM1 0x70102b90 */
#define GM_AF_CUR_RAW_Y_ADDR            0x701af11cu /* GM1S 0x701aec98 / GM1 0x70102b92 */
#define GM_AF_MIRROR_BOX_W_ADDR         0x701ada90u /* GM1S 0x701ad60c */
#define GM_AF_MIRROR_BOX_H_ADDR         0x701ada92u /* GM1S 0x701ad60e */
#define GM_AF_MIRROR_OSD_X_ADDR         0x701adaaeu /* GM1S 0x701ad62a */
#define GM_AF_MIRROR_OSD_Y_ADDR         0x701adab0u /* GM1S 0x701ad62c */
#define GM_AF_PUB_POS_X_ADDR            0x701ad9b6u /* GM1S 0x701ad532 / GM1 0x701015c2 */
#define GM_AF_PUB_POS_Y_ADDR            0x701ad9b8u /* GM1S 0x701ad534 / GM1 0x701015c4 */

/* Magnifier Geometry & Display Command RAM (GM5 canonical) */
#define GM_MAG_NVM_POS_X_ADDR           0x7bfb00a8u /* GM1 0x7000d5f2 */
#define GM_MAG_NVM_POS_Y_ADDR           0x7bfb00aau /* GM1 0x7000d5f4 */
#define GM_MAG_NVM_ZOOM_ADDR            0x7bfb00acu /* GM1 0x7000d5f6 */
#define GM_MAG_ZOOM_CAP_FLAG_ADDR       0x701af0f2u /* GM1S 0x701aec6e / GM1 0x70102ba4 */
#define GM_MAG_LIVE_POS_X_ADDR          0x701a8ec4u /* GM1S 0x701a8a40 / GM1 0x700fcebc */
#define GM_MAG_LIVE_POS_Y_ADDR          0x701a8ec8u /* GM1S 0x701a8a44 / GM1 0x700fcec0 */
#define GM_MAG_CROP_SRC_SEL_ADDR        0x701ad5a6u /* GM1S 0x701ad122 / GM1 0x701011e0 */
#define GM_MAG_POS_X_ADDR               0x701af128u /* GM1S 0x701aeca4 / GM1 0x70102b9e */
#define GM_MAG_POS_Y_ADDR               0x701af12au /* GM1S 0x701aeca6 / GM1 0x70102ba0 */
#define GM_MAG_ZOOM_ADDR                0x701af12cu /* GM1S 0x701aeca8 / GM1 0x70102ba2 */
#define GM_MAG_CROP_MODE1_FLAG_ADDR     0x701af139u /* GM1S 0x701aecb5 */
#define GM_MAG_CROP_MODE0_FLAG_ADDR     0x701af13au /* GM1S 0x701aecb6 */
#define GM_MAG_OSD_ORIGIN_X_ADDR        0x701ad9bau /* GM1S 0x701ad536 / GM1 0x701015c6 */
#define GM_MAG_OSD_ORIGIN_Y_ADDR        0x701ad9bcu /* GM1S 0x701ad538 / GM1 0x701015c8 */
#define GM_MAG_OSD_SIZE_W_ADDR          0x701ad9beu /* GM1S 0x701ad53a / GM1 0x701015ca */
#define GM_MAG_OSD_SIZE_H_ADDR          0x701ad9c0u /* GM1S 0x701ad53c / GM1 0x701015cc */
#define GM_MAG_CLAMP_MIN_X_ADDR         0x701ada54u /* GM1S 0x701ad5d0 / GM1 0x70101660 */
#define GM_MAG_CLAMP_MIN_Y_ADDR         0x701ada58u /* GM1S 0x701ad5d4 / GM1 0x70101664 */
#define GM_MAG_CLAMP_MAX_X_ADDR         0x701ada5cu /* GM1S 0x701ad5d8 / GM1 0x70101668 */
#define GM_MAG_CLAMP_MAX_Y_ADDR         0x701ada60u /* GM1S 0x701ad5dc / GM1 0x7010166c */
#define GM_MAG_SNAP_PIP_X_ADDR          0x701ad9e4u /* GM1S 0x701ad560 */
#define GM_MAG_SNAP_PIP_Y_ADDR          0x701ad9e8u /* GM1S 0x701ad564 */
#define GM_MAG_SNAP_BOX_W_ADDR          0x701ad9fcu /* GM1S 0x701ad578 */
#define GM_MAG_SNAP_BOX_H_ADDR          0x701ada00u /* GM1S 0x701ad57c */
#define GM_MAG_SNAP_MIN_X_ADDR          0x701ada24u /* GM1S 0x701ad5a0 */
#define GM_MAG_SNAP_MIN_Y_ADDR          0x701ada28u /* GM1S 0x701ad5a4 */
#define GM_MAG_SNAP_MAX_X_ADDR          0x701ada2cu /* GM1S 0x701ad5a8 */
#define GM_MAG_SNAP_MAX_Y_ADDR          0x701ada30u /* GM1S 0x701ad5ac */
#define GM_MAG_HW_BOX_ORIGIN_X_ADDR     0x701b832cu /* GM1S 0x701b7ea4 / GM1 0x7010a790 */
#define GM_MAG_HW_BOX_ORIGIN_Y_ADDR     0x701b832eu /* GM1S 0x701b7ea6 / GM1 0x7010a792 */
#define GM_MAG_HW_BOX_SIZE_W_ADDR       0x701b8330u /* GM1S 0x701b7ea8 / GM1 0x7010a794 */
#define GM_MAG_HW_BOX_SIZE_H_ADDR       0x701b8332u /* GM1S 0x701b7eaa / GM1 0x7010a796 */
#define GM_MAG_CMD_STATE_ADDR           0x701b708cu /* GM1S 0x701b6c04 / GM1 0x7010998c */
#define GM_MAG_CMD_ACTIVE_BUF_ADDR      0x701b780cu /* GM1S 0x701b7384 / GM1 0x7010a078 */
#define GM_MAG_CMD_DEFERRED_BUF_ADDR    0x701b781cu /* GM1S 0x701b7394 / GM1 0x7010a088 */
#define GM_MAG_CMD_DEFERRED_FLAG_ADDR   0x70a68260u /* GM1S 0x70a4e99c / GM1 0x70902790 */

/* ========================================================================== */
/* External Firmware Callee Declarations                                      */
/* ========================================================================== */

/* CPU / RTOS / Standard Library */
extern u16  gm_cpu_read_psw(void);
extern u32  gm1_irq_disable_save(void);                                    /* GM1 0x7bd4931f */
extern u32  gm1_irq_restore(u32 saved_psw);                                /* GM1 0x7bd4932b */
extern void gm1_rtos_sleep_ticks(u32 ticks);                               /* GM1 0x7bdf1d4f */
extern u32  gm_pool3_post_event(u32 dst_q, u32 src_id, u32 pool_id,        /* GM5 0x7bc8866b / GM1S 0x7bc87fbe */
                                u32 sub_id, u32 event_id, u32 msg_addr,
                                u32 timeout);
extern u32  gm1_pool3_post_event(u32 dst_q, u32 src_id, u32 pool_id,       /* GM1 0x7bc87261 */
                                 u32 sub_id, u32 event_id, u32 msg_addr,
                                 u32 timeout);
extern u32  gm1_usbmnt_tag_compare(const void *msg, u32 tag_addr);         /* GM1 0x7bc78249 */
extern u32  gm1_usbmnt_send_error(u32 marker, u32 status, u32 msg_addr);   /* GM1 0x4021a210 */

/* OSD / Warning Notice Queue Helpers */
extern void gm_notice_dismiss_osd_icon(u32 disp_param, u32 desc_addr);     /* GM5 0x401317f4 / GM1S 0x401312c6 / GM1 0x401574b6 */
extern void gm_notice_notify_updated(u32 category, u32 desc_addr);         /* GM5 0x401f0e47 / GM1S 0x401eeb2e */
extern u32  gm_notice_rebuild_cat2_mask(u32 category);                     /* GM5 0x400c0d3d / GM1S 0x400c0a9e / GM1 0x400f8a69 */

/* Audio Factory Test & DMA Helpers */
extern u32  gm_audio_log_fmt0(u32 level, u32 fmt_addr);                    /* GM5 0x7bce8f19 / GM1S 0x7bce842d / GM1 0x4016d5df */
extern u32  gm_audio_log_fmt1(u32 level, u32 fmt_addr, u32 arg0);          /* GM5 0x7bce8f19 / GM1S 0x7bce842d / GM1 0x4016d5df */
extern u32  gm_audio_ee_monitor_impl(u32 mode);                            /* GM5 0x40144668 / GM1S 0x4014415d / GM1 0x40169942 */
extern u32  gm_audio_test_play_tone_hz(u32 hz_type);                       /* GM5 0x40144b91 / GM1S 0x40144686 */
extern u32  gm_audio_test_tone_dispatch(u32 alt_flag, u32 z1, u32 z2,      /* GM5 0x40144895 / GM1S 0x4014438a */
                                        u32 mode);
extern u32  gm_audio_test_play_stop_impl(u32 emit_log);                    /* GM5 0x401447f1 / GM1S 0x401442e6 / GM1 0x40169e36 */
extern void gm_audio_mic_stop_stage1(u32 active_flag);                     /* GM5 0x4014571f / GM1S 0x40145214 / GM1 0x4016aacd */
extern void gm_audio_dma_stop_ch(u32 ch);                                  /* GM5 0x7bc80451 / GM1S 0x7bc7fd92 / GM1 0x7bc7efc2 */
extern void gm_audio_codec_mute_ctrl(u32 mute_flag);                       /* GM5 0x40144bf0 / GM1S 0x401446e5 / GM1 0x40165882 */
extern u32  gm_audio_dma_release_ch(u32 ch);                               /* GM5 0x7bc80a74 / GM1S 0x7bc803b5 / GM1 0x7bc7f5e5 */
extern u32  gm_audio_query_codec_idle(void);                               /* GM5 0x4014045a / GM1S 0x4013ff51 / GM1 0x40166f03 */
extern u32  gm_audio_codec_power_down(u32 arg);                            /* GM5 0x40141ffd / GM1S 0x40141af4 / GM1 0x401689e8 */
extern void gm_audio_hw_set_enable(u32 enable);                            /* GM5 0x401400d8 / GM1S 0x4013fbcc / GM1 0x40164f44 */
extern u32  gm1_audio_check_ready(u32 mode);                               /* GM1 0x4016671f */
extern void gm1_audio_prepare_play_path(void);                             /* GM1 0x40169282 */
extern void gm1_audio_reset_dac_route(void);                               /* GM1 0x40168517 */
extern void gm1_audio_clear_play_irq(void);                                /* GM1 0x40164fbb */
extern u32  gm1_audio_is_3x_upsample(void);                                /* GM1 0x40164fc9 */
extern u32  gm1_audio_codec_set_dac_power(u32 p0, u32 p1, u32 p2, u32 p3); /* GM1 0x4016594f */
extern void gm1_audio_cache_clean_range(u32 tag);                          /* GM1 0x7bd48df3 */
extern void gm1_audio_dac_pre_start(void);                                 /* GM1 0x40168b78 */
extern void gm1_audio_dac_set_custom_rate(u32 flag);                       /* GM1 0x40168c5e */
extern u32  gm1_audio_codec_set_gain(u32 mode, u32 gain_val, u32 ch);      /* GM1 0x40168a60 */
extern void gm1_audio_hw_set_mute(u32 mute);                               /* GM1 0x40164f99 */
extern void gm1_audio_dma_config_ring(u32 ch, u32 phys_addr, u32 loop_en,  /* GM1 0x40165a44 */
                                      u32 byte_len);
extern u32  gm1_audio_dma_get_handle(u32 ch);                              /* GM1 0x7bc7e8b8 */
extern void gm1_audio_dma_start(u32 handle, u32 *buf_addr_ptr);            /* GM1 0x7bc7ee37 */
extern void gm1_audio_dac_unmute(u32 p0, u32 p1, u32 p2);                  /* GM1 0x40168c43 */
extern u32  gm1_audio_notify_play_state(u32 state_code);                   /* GM1 0x40168bc8 */

/* Service / RTC / System / LED / DMA / Diagnostic Dump Helpers */
extern u32  gm_svc45_exec_impl(u32 arg, u32 ctx_addr);                     /* GM5 0x40126fce / GM1S 0x40126abc / GM1 0x4014d879 */
extern u32  gm_mode_select_impl(u32 d0, u32 d1, u32 a0, u32 a1);           /* GM5 0x4020f757 / GM1S 0x4020d3ce / GM1 0x40224ea4 */
extern u32  gm_save_get_source_ptr_impl(u32 d0, u32 d1, u32 a0, u32 a1);   /* GM5 0x40285000 / GM1S 0x40282ff6 / GM1 0x40299cbc */
extern u32  gm_save_get_source_len_impl(u32 d0, u32 d1, u32 a0, u32 a1);   /* GM5 0x40285009 / GM1S 0x40282fff / GM1 0x40299cc5 */
extern u32  gm_rtc_set_datetime_raw(u32 sub, void *out_buf, u32 year_off,  /* GM5 0x401c09f7 / GM1S 0x401bdc08 / GM1 0x401dd70f */
                                    u32 hour_min);
extern void gm_rtc_commit_datetime(u32 sub, void *buf);                    /* GM5 0x401c085f / GM1S 0x401bda70 / GM1 0x401dd4fd */
extern u32  gm_sys_post_event_raw(u32 event_id, u32 flags, u32 req_addr,   /* GM5 0x4022fbf2 / GM1S 0x4022d8f2 / GM1 0x402407be */
                                  u32 rsp_addr);
extern u32  gm1_fs_acquire_log_lock(u32 slot, u32 flags, u32 *out_token);  /* GM1 0x7bdb0b06 */
extern u32  gm1_fs_write_log_file(u32 size, u32 path_addr, u32 buf_addr);  /* GM1 0x40247f07 */
extern u32  gm1_fs_release_log_lock(u32 slot, u32 token);                  /* GM1 0x7bdb0b51 */
extern void gm_led_hw_set_level(u32 led_id, u32 on);                       /* GM5 0x7be00426 / GM1S 0x7bdf689e / GM1 0x7bdf0502 */
extern void gm_led_timer_cancel(u32 handle);                               /* GM5 0x40254d35 / GM1S 0x402523dc / GM1 0x4026b827 */
extern u32  gm_led_timer_start(u32 period_ticks, u32 flags, u32 cb_addr,   /* GM5 0x40254c46 / GM1S 0x402522ed / GM1 0x4026b738 */
                               u32 out_handle_addr);
extern u32  gm_dma_copy_exec(u32 dst, u32 len, u32 ctx_word,               /* GM5 0x4027d842 / GM1S 0x4027b838 / GM1 0x40292bda */
                             u32 memcpy_addr);

/* Settings / EVF-LCD / Photo Style / UI Publication Helpers */
extern void gm_settings_lock(void);                                        /* GM5 0x401e5ced / GM1S 0x401e38ff / GM1 0x40204012 */
extern u32  gm_settings_write_entry(u32 id, u32 val, u32 aux, u32 commit); /* GM5 0x401e5d12 / GM1S 0x401e3924 / GM1 0x40204037 */
extern u32  gm_settings_unlock(u32 result);                                /* GM5 0x401e5d00 / GM1S 0x401e3912 / GM1 0x40204025 */
extern void gm_ui_publish_commit_producer(u32 src3_addr, u32 ctx_addr);    /* GM5 0x7bc7d8a4 / GM1S 0x7bc7d1e5 / GM1 0x7bc7c69c */
extern u32  gm_ui_publish_query_flag(void);                                /* GM5 0x40212c52 / GM1S 0x40210929 / GM1 0x40227d54 */
extern void gm_ui_publish_notify_consumer(u32 mode_byte, u32 flag);        /* GM5 0x401ebb45 / GM1S 0x401e9753 / GM1 0x40207e7c */
extern void gm_evf_apply_mode_arg(u32 mode, u32 flags);                    /* GM5 0x40209aeb / GM1S 0x40207750 / GM1 0x40220508 */
extern u32  gm_evf_refresh_output(u32 target, u32 force, u32 aux);         /* GM5 0x401ef4f7 / GM1S 0x401ed105 / GM1 0x4020b612 */
extern void gm_evf_clear_panel_state(u32 arg);                             /* GM5 0x400c0675 / GM1S 0x400c03d6 */
extern u32  gm_evf_query_panel_reset_arg(u32 arg);                         /* GM5 0x400c0635 / GM1S 0x400c0396 */
extern void gm_evf_notify_panel_off(u32 arg);                              /* GM5 0x4012daac / GM1S 0x4012d58a */
extern u32  gm_evf_check_policy_guard(u32 mode);                           /* GM5 0x4036057a / GM1S 0x403527b7 */
extern u32  gm_evf_resolve_aux_state(u32 guard_ok);                        /* GM5 0x40209aba / GM1S 0x4020771f */
extern u32  gm_evf_query_flag_bit14(u32 aux_state);                        /* GM5 0x4020b33e / GM1S 0x40208fa3 */
extern u32  gm_rec_mode_supports_pstyle_a(u32 rec_mode, u32 bit18);        /* GM5 0x4021f89f / GM1S 0x4021d5c7 */
extern u32  gm_rec_mode_supports_pstyle_b(u32 rec_mode, u32 bit18);        /* GM5 0x4021f8c9 / GM1S 0x4021d5f1 */
extern u32  gm_ui_is_live_overlay_enabled(void);                           /* GM5 0x40220046 / GM1S 0x4021dd6e */
extern u32  gm_rec_mode_is_pstyle_customizable(u32 rec_mode);              /* GM5 0x4021f818 / GM1S 0x4021d549 / GM1 0x40232d55 */
extern void gm_pstyle_load_params(u32 rec_mode, u32 style_id,              /* GM5 0x401f3f17 / GM1S 0x401f1c00 */
                                  u32 out_buf_addr, u32 sub_idx);
extern u32  gm_pstyle_compute_derived_b(u32 rec_mode);                     /* GM5 0x401f402a / GM1S 0x401f1d13 */
extern u32  gm_pstyle_compute_derived_a(u32 style_id, u32 sub_idx);        /* GM5 0x401f3dd9 / GM1S 0x401f1ac2 */
extern u32  gm_pstyle_apply_commit(u32 commit_flag);                       /* GM5 0x40213697 / GM1S 0x40211372 */

/* AF Mode Transition & Recording-Mode Predicates */
extern u32  gm_af_resolve_state_transition(u32 rec_mode, u32 req,          /* GM5 0x401f5172 / GM1S 0x401f2dcc / GM1 0x402107c3 */
                                           u8 *out_substate);
extern u32  gm_af_notify_mode_req(u32 req);                                /* GM5 0x401e7e4d / GM1S 0x401e5a5f */
extern u32  gm_af_query_bit15_flag(u32 prev);                              /* GM5 0x401e6842 / GM1S 0x401e4454 / GM1 0x40204abd */
extern u32  gm_af_query_focus_profile(u32 flags);                          /* GM5 0x401e62b8 / GM1S 0x401e3eca / GM1 0x402045f1 */
extern u32  gm_af_apply_focus_profile(u32 prof, u32 rec_mode, u32 sub);    /* GM5 0x401e5faf / GM1S 0x401e3bc1 / GM1 0x40204330 */
extern u32  gm_af_is_locked_out(void);                                     /* GM5 0x401fffc2 / GM1S 0x401fdcaf / GM1 0x40219455 */
extern void gm_osd_clear_af_layer(u32 layer_id);                           /* GM5 0x4012da95 / GM1S 0x4012d573 / GM1 0x40153fef */
extern void gm_osd_set_mf_assist_flag(u32 enable);                         /* GM5 0x400beab5 / GM1S 0x400be7eb / GM1 0x400f6cff */
extern u32  gm_af_query_tracking_mode(void);                               /* GM5 0x401ffe20 / GM1S 0x401fdb0d */
extern u32  gm_af_query_tracking_substate(u32 arg);                        /* GM5 0x401fdcf3 / GM1S 0x401fba01 / GM1 0x40217a37 */
extern void gm_osd_set_peaking_flag(u32 enable);                           /* GM5 0x400beae6 / GM1S 0x400be81c / GM1 0x400f6d30 */
extern u32  gm_af_query_mf_icon_code(u32 state);                           /* GM5 0x4020c9c1 / GM1S 0x4020a638 / GM1 0x402220a6 */
extern void gm_osd_set_mf_icon(u32 icon_code);                             /* GM5 0x400bebb5 / GM1S 0x400be8eb / GM1 0x400f6dff */
extern void gm_osd_update_mf_scale(u32 z, u32 rec, u32 sub, u32 aux);      /* GM5 0x400bed7a / GM1S 0x400beab0 / GM1 0x400f6fc4 */
extern u32  gm_osd_commit_mf_overlay(u32 arg);                             /* GM5 0x400c087e / GM1S 0x400c05df */
extern u32  gm_osd_clear_mf_overlay(u32 arg);                              /* GM5 0x400beb77 / GM1S 0x400be8ad / GM1 0x400f6dc1 */
extern void gm_af_finalize_transition(u32 prev);                           /* GM5 0x401f290e / GM1S 0x401f05f5 / GM1 0x4020e2fb */
extern u32  gm_camera_get_op_mode_raw(void);                               /* GM5 0x401fdb42 / GM1S 0x401fb850 / GM1 0x402178a4 */
extern u32  gm1_af_map_mode_state(u32 state_byte);                         /* GM1 0x4021940a */
extern u8  *gm_af_get_display_ctx(void);                                   /* GM5 0x40203e41 / GM1S 0x40201b25 */
extern u8  *gm_aspect_get_preview_info(u32 mode, u8 *disp_ctx);            /* GM5 0x4021b495 / GM1S 0x402191b5 / GM1 0x4022f18d */
extern u32  gm_aspect_check_preview_active(u32 ctx_mode, u8 *disp_ctx);    /* GM5 0x4020b570 / GM1S 0x402091d5 / GM1 0x402213c2 */
extern u32  gm_af_use_mirror_osd_pos(void);                                /* GM5 0x401e72d6 / GM1S 0x401e4ee8 */
extern u32  gm_mode_post_change_impl(u32 group, u32 arg, u32 subcode);     /* GM5 0x4020ec88 / GM1S 0x4020c8ff / GM1 0x402242e5 */
extern u32  gm_ui_query_display_state_code(void);                          /* GM5 0x400c08c8 / GM1S 0x400c0629 / GM1 0x400f8602 */
extern u32  gm_ui_commit_refresh(u32 mask);                                /* GM5 0x40210f74 / GM1S 0x4020ec58 / GM1 0x40226452 */
extern u32  gm_rec_mode_pred_a(u32 rec_mode);                              /* GM5 0x4021f82d / GM1S 0x4021d55e / GM1 0x40232d6a */
extern u32  gm_rec_mode_pred_b(u32 rec_mode);                              /* GM5 0x40214a9b / GM1S 0x402127bb / GM1 0x402294fd */
extern u32  gm_rec_mode_pred_c(u32 rec_mode);                              /* GM5 0x4021f83e / GM1S 0x4021d56f / GM1 0x40232d7b */
extern u32  gm_rec_mode_pred_d(u32 rec_mode);                              /* GM5 0x4021f87b / GM1S 0x4021d5a3 */
extern u32  gm_ui_check_transition_blocked(u32 mode);                      /* GM5 0x401ea2ce / GM1S 0x401e7edc / GM1 0x402074b1 */
extern u32  gm_ui_query_transition_flag(u32 arg);                          /* GM5 0x40359024 / GM1S 0x4034b2a3 / GM1 0x4035924a */
extern u32  gm_ui_dispatch_transition(u32 action_id, u32 flag);            /* GM5 0x40217740 / GM1S 0x40215460 / GM1 0x4022bf7f */
extern u32  gm_storage_query_card_busy_cnt(u32 slot);                      /* GM5 0x4033b0b5 / GM1S 0x4033012a / GM1 0x40340b4c */
extern u32  gm_storage_query_write_queue_busy(void);                       /* GM5 0x40212962 / GM1S 0x40210639 / GM1 0x40227a7e */

/* Sensor / Optical Crop & Overlay Projection Helpers (Program-2 / Program-1) */
extern u32  gm_af_is_tracking_or_active(void);                             /* GM5 0x401fff80 / GM1S 0x401fdc6d */
extern u32  gm_magnifier_clamp_pos_to_sensor(u32 zoom, u32 aspect,         /* GM5 0x40201af4 / GM1S 0x401ff7e1 */
                                             s32 *in_out_pos);
extern u32  gm_overlay_scale_point_with_margin(u32 aspect, s32 dx,         /* GM5 0x401e6b3f / GM1S 0x401e4751 */
                                               u32 *out_pt,
                                               const u32 *aspect_wh,
                                               s32 dy, u32 half_dx,
                                               u32 half_dy);
extern u32  gm_overlay_scale_size(u32 aspect, u32 width, u32 *out_wh,      /* GM5 0x401e6c22 / GM1S 0x401e4834 */
                                  const u32 *aspect_wh, u32 height);
extern u32  gm_sensor_compute_scaled_window(u32 aspect, u32 zoom_x10,      /* GM5 0x7bd53171 / GM1S 0x7bd51d3d */
                                            const u16 *src_pos,
                                            gm_scaled_window_result_t *out,
                                            u32 window_mode);
extern u32  gm1_sensor_compute_scaled_window(u32 aspect, u32 zoom_x10,     /* GM1 0x7bd4e9de */
                                             const u16 *src_pos,
                                             gm_scaled_window_result_t *out);
extern u32  gm_sensor_compute_symmetric_offset_pair(u32 aspect,            /* GM5 0x7bd531be / GM1S 0x7bd51d8a / GM1 0x7bd4ea2b */
                                                    u32 zoom_x10,
                                                    s16 *out_neg,
                                                    s16 *out_pos);
extern void gm_sensor_compute_crop_metrics_5arg(u32 mode, u32 scale_x10,   /* GM5 0x7bd53243 / GM1S 0x7bd51e0f */
                                                u32 *out_metrics,
                                                u32 aspect_param,
                                                u32 flag_mode);
extern void gm1_sensor_compute_crop_metrics_4arg(u32 mode, u32 scale_x10,  /* GM1 0x7bd4eab0 */
                                                 u32 *out_metrics,
                                                 u32 aspect_param);

/* Forward declarations for intra-module calls */
u32 gm_audio_test_mic_stop(void);
u32 gm_audio_test_play_stop(void);
u32 gm_ui_mark_publish_dirty(void);
u32 gm_ui_mark_publish_dirty_wrapper(void);
u32 gm1_ui_mark_dirty_thunk(void);
u32 gm_evf_lcd_update_disp_policy(u32 mode);
u32 gm_af_area_sync_active_pos(void);
u32 gm1_af_area_sync_active_pos(void);
u32 gm_magnifier_get_kind_byte(void);
u32 gm_rec_mode_supports_af_offset(u32 rec_mode);
u32 gm1_rec_mode_supports_af_offset(u32 rec_mode);
u32 gm_rec_mode_is_special_46(u32 rec_mode);
u32 gm_rec_mode_is_af_override_active(u32 rec_mode);
u32 gm1_rec_mode_is_af_override_active(u32 rec_mode);
u32 gm1_ui_is_live_overlay_enabled(void);
u32 gm_align_pair_even_down(const s32 *in_pair, s32 *out_pair);
u32 gm_af_clamp_box_size_for_mode(u32 rec_mode, u32 base_size);
u32 gm_overlay_sensor_to_osd_pos(u32 aspect, s32 raw_x, s32 *out_pos, s32 raw_y);
u32 gm1_overlay_sensor_to_osd_pos(u32 aspect, s32 raw_x, s32 *out_pos, s32 raw_y);
u32 gm1_overlay_scale_point_with_margin(u32 aspect, u32 dx, u32 *out_pt,
                                        const u32 *aspect_wh, u32 dy);
u32 gm1_overlay_scale_size(u32 aspect, u32 width, u32 *out_wh,
                           const u32 *aspect_wh, u32 height);
u32 gm_af_get_osd_aspect_bounds(u32 aspect, gm_osd_bounds_t *out_bounds);
u32 gm1_af_get_osd_aspect_bounds(u32 aspect, gm_osd_bounds_t *out_bounds);
u32 gm_af_clamp_pos_to_inset_bounds(u32 box_size, s32 *in_out_pos,
                                    const gm_osd_bounds_t *bounds);
u32 gm_af_get_target_center(s32 *out_pos);
u32 gm1_af_get_target_center(s32 *out_pos);
u32 gm_af_compute_clamped_osd_pos(u32 aspect, s32 *out_pos);
u32 gm_af_get_effective_box_size(void);
u32 gm1_af_get_effective_box_size(void);
u32 gm1_magnifier_clamp_pos_to_sensor(u32 zoom, u32 aspect, s32 *in_out_pos);
u32 gm_magnifier_get_clamped_pos(u32 aspect, s32 *out_pos);
u32 gm1_magnifier_get_clamped_pos(u32 aspect, s32 *out_pos);
u32 gm_magnifier_get_clamped_zoom(void);
u32 gm_magnifier_is_override_disabled(void);
u32 gm_overlay_project_centered_point(u32 aspect, const u32 *aspect_wh,
                                      u32 *out_pt, const s32 *in_pt,
                                      const u32 *base_wh);
u32 gm_overlay_project_size(u32 aspect, const u32 *aspect_wh,
                            u32 *out_wh, const u32 *in_wh);
u32 gm_sensor_query_crop_metrics(u32 mode, u32 scale_x10, u32 *out_ref_wh,
                                 u32 *out_zoom_wh, u32 aspect_param,
                                 u32 *out_aspect_wh, u32 *out_base_wh);
u32 gm1_sensor_query_crop_metrics(u32 mode, u32 scale_x10, u32 *out_ref_wh,
                                  u32 *out_zoom_wh, u32 aspect_param,
                                  u32 *out_aspect_wh, u32 *out_base_wh);
u32 gm_magnifier_compute_box_size(u32 zoom_x10, s32 *out_wh);
u32 gm1_magnifier_compute_box_size(u32 zoom_x10, u32 cap_flag, s32 *out_wh);
u32 gm_magnifier_map_display_kind(u32 unused_d0, u32 raw_kind);
u32 gm_magnifier_set_box_size(u32 width, u32 height);
u32 gm_magnifier_set_box_origin(u32 x, u32 y);
u32 gm_magnifier_recalc_geometry(void);
u32 gm1_magnifier_recalc_geometry(void);
u32 gm1_af_is_tracking_or_active(void);
u32 gm1_diag_history_log_record(u32 category, u32 event_id, u32 payload, u32 timestamp);

/* ========================================================================== */
/* Section 2: OSD / Display Mode & Warning Notice Queue                       */
/* ========================================================================== */

/* Writes the active OSD display/overlay mode byte.
 * GM5: 0x70a1fa20 / GM1S: 0x70a0b914 / GM1: 0x708fc05c. */
/* @refactored GM5:0x400be624 GM1S:0x400be365 GM1:0x400f68a2 */
u32 gm_disp_set_overlay_mode(u32 mode_byte)
{
    RAM_U8(GM_DISP_OVERLAY_MODE_ADDR) = (u8)mode_byte;
    return mode_byte;
}

/* Clears bits given by clear_mask from the OSD display status mask word.
 * GM5: 0x7001dd50 / GM1S: 0x7001dd44 / GM1: 0x7004daec. */
/* @refactored GM5:0x400be647 GM1S:0x400be388 GM1:0x400f68c5 */
u32 gm_disp_clear_status_mask(u32 clear_mask)
{
    u32 keep_mask = ~clear_mask;
    RAM_U32(GM_DISP_STATUS_MASK_ADDR) &= keep_mask;
    return keep_mask;
}

/* Marks warning/OSD notice notice_id (0..0x18c) active on GM5/GM1S,
 * dismissing any currently rendered OSD icon for the same slot, ORing its
 * category-2 mask bit, and notifying the display manager.
 * GM1S uses table 0x4036d2ec, state 0x7001dd50, active 0x70a0b924,
 * cat2 mask 0x7001dee0, dirty 0x7001dee4, notify 0x401eeb2e. */
/* @refactored GM5:0x400c090a GM1S:0x400c066b */
u32 gm_notice_set_active(u32 raw_notice_id)
{
    u32 notice_id = raw_notice_id & 0xffffu;
    if (notice_id > 0x18cu) {
        return raw_notice_id;
    }

    u32 desc_addr = GM_NOTICE_DESC_TABLE_ADDR + notice_id * 12u;
    volatile u8 *state_slot = &RAM_U8(GM_NOTICE_STATE_ARRAY_BASE + notice_id);

    if (RAM_U16(GM_NOTICE_CUR_ACTIVE_ID) == notice_id && (*state_slot & 4u) != 0u) {
        gm_notice_dismiss_osd_icon((u32)RAM_U16(desc_addr + 2u), desc_addr);
    }

    /* Set bit 0 (active) and clear bits 1..2 (pending/displayed). */
    u8 cur_flags = *state_slot;
    *state_slot = (u8)((cur_flags & 0xf9u) | 1u);

    u32 category = (u32)RAM_U8(desc_addr + 7u);
    if (category == 2u) {
        u32 prev_mask = RAM_U32(GM_NOTICE_CAT2_MASK_ADDR);
        RAM_U32(GM_NOTICE_CAT2_MASK_ADDR) = prev_mask | RAM_U32(desc_addr + 8u);
        category = prev_mask;
    }

    gm_notice_notify_updated(category, desc_addr);
    RAM_U32(GM_NOTICE_DIRTY_FLAG_ADDR) = 1u;
    return 1u;
}

/* GM1 variant of gm_notice_set_active: supports notice IDs 0..0x16b and omits
 * the extra notification callback present on GM5/GM1S. */
/* @refactored GM1:0x400f8644 */
u32 gm1_notice_set_active(u32 raw_notice_id)
{
    u32 notice_id = raw_notice_id & 0xffffu;
    if (notice_id > 0x16bu) {
        return raw_notice_id;
    }

    u32 desc_addr = GM1_NOTICE_DESC_TABLE_ADDR + notice_id * 12u;
    volatile u8 *state_slot = &RAM_U8(GM1_NOTICE_STATE_ARRAY_BASE + notice_id);

    if (RAM_U16(GM1_NOTICE_CUR_ACTIVE_ID) == notice_id && (*state_slot & 4u) != 0u) {
        gm_notice_dismiss_osd_icon((u32)RAM_U16(desc_addr + 2u), desc_addr);
    }

    u8 cur_flags = *state_slot;
    *state_slot = (u8)((cur_flags & 0xf9u) | 1u);

    if (RAM_U8(desc_addr + 7u) == 2u) {
        RAM_U32(GM1_NOTICE_CAT2_MASK_ADDR) |= RAM_U32(desc_addr + 8u);
    }

    RAM_U32(GM1_NOTICE_DIRTY_FLAG_ADDR) = 1u;
    return 1u;
}

/* Clears warning/OSD notice notice_id (0..0x18c) on GM5/GM1S, dismissing any
 * active icon and rebuilding the category-2 aggregate mask when needed.
 * GM1S uses pending 0x70a0b928, active 0x70a0b924, state 0x7001dd50,
 * table 0x4036d2ec, rebuild 0x400c0a9e. */
/* @refactored GM5:0x400c0a77 GM1S:0x400c07d8 */
u32 gm_notice_clear_active(u32 raw_notice_id)
{
    u32 notice_id = raw_notice_id & 0xffffu;
    if (notice_id > 0x18cu) {
        return raw_notice_id;
    }

    if (RAM_U16(GM_NOTICE_CUR_PENDING_ID) == notice_id) {
        RAM_U16(GM_NOTICE_CUR_PENDING_ID) = 0u;
        RAM_U32(GM_NOTICE_DIRTY_FLAG_ADDR) = 1u;
    }

    volatile u8 *state_slot = &RAM_U8(GM_NOTICE_STATE_ARRAY_BASE + notice_id);
    u32 result = (u32)*state_slot;
    if ((result & 1u) != 0u) {
        u32 desc_addr = GM_NOTICE_DESC_TABLE_ADDR + notice_id * 12u;
        if (RAM_U16(GM_NOTICE_CUR_ACTIVE_ID) == notice_id) {
            if ((*state_slot & 4u) != 0u) {
                gm_notice_dismiss_osd_icon((u32)RAM_U16(desc_addr + 2u), desc_addr);
            }
            RAM_U16(GM_NOTICE_CUR_ACTIVE_ID) = 0u;
        }

        /* Clear bits 0..2 (active, pending, displayed). */
        *state_slot = (u8)(*state_slot & 0xf8u);

        if (RAM_U8(desc_addr + 7u) == 2u) {
            RAM_U32(GM_NOTICE_CAT2_MASK_ADDR) = gm_notice_rebuild_cat2_mask(2u);
        }
        RAM_U32(GM_NOTICE_DIRTY_FLAG_ADDR) = 1u;
        result = 1u;
    }

    return result;
}

/* GM1 variant of gm_notice_clear_active (notice IDs 0..0x16b). */
/* @refactored GM1:0x400f87a3 */
u32 gm1_notice_clear_active(u32 raw_notice_id)
{
    u32 notice_id = raw_notice_id & 0xffffu;
    if (notice_id > 0x16bu) {
        return raw_notice_id;
    }

    if (RAM_U16(GM1_NOTICE_CUR_PENDING_ID) == notice_id) {
        RAM_U16(GM1_NOTICE_CUR_PENDING_ID) = 0u;
        RAM_U32(GM1_NOTICE_DIRTY_FLAG_ADDR) = 1u;
    }

    volatile u8 *state_slot = &RAM_U8(GM1_NOTICE_STATE_ARRAY_BASE + notice_id);
    u32 result = (u32)*state_slot;
    if ((result & 1u) != 0u) {
        u32 desc_addr = GM1_NOTICE_DESC_TABLE_ADDR + notice_id * 12u;
        if (RAM_U16(GM1_NOTICE_CUR_ACTIVE_ID) == notice_id) {
            if ((*state_slot & 4u) != 0u) {
                gm_notice_dismiss_osd_icon((u32)RAM_U16(desc_addr + 2u), desc_addr);
            }
            RAM_U16(GM1_NOTICE_CUR_ACTIVE_ID) = 0u;
        }

        *state_slot = (u8)(*state_slot & 0xf8u);

        if (RAM_U8(desc_addr + 7u) == 2u) {
            RAM_U32(GM1_NOTICE_CAT2_MASK_ADDR) = gm_notice_rebuild_cat2_mask(2u);
        }
        RAM_U32(GM1_NOTICE_DIRTY_FLAG_ADDR) = 1u;
        result = 1u;
    }

    return result;
}

/* Clears the standard batch of 11 camera warning notices on GM5/GM1S before
 * service-mode execution (Class-1 opcode 0x45). */
/* @refactored GM5:0x400c2995 GM1S:0x400c26f6 */
u32 gm_notice_clear_service_batch(void)
{
    gm_notice_clear_active(0x003u);
    gm_notice_clear_active(0x008u);
    gm_notice_clear_active(0x00eu);
    gm_notice_clear_active(0x17cu);
    gm_notice_clear_active(0x004u);
    gm_notice_clear_active(0x050u);
    gm_notice_clear_active(0x069u);
    gm_notice_clear_active(0x06au);
    gm_notice_clear_active(0x08fu);
    gm_notice_clear_active(0x0a2u);
    return gm_notice_clear_active(0x150u);
}

/* GM1 variant clearing the 10-notice service batch (omits 0x17c, ends at 0x14f). */
/* @refactored GM1:0x400fa49a */
u32 gm1_notice_clear_service_batch(void)
{
    gm1_notice_clear_active(0x003u);
    gm1_notice_clear_active(0x008u);
    gm1_notice_clear_active(0x00eu);
    gm1_notice_clear_active(0x004u);
    gm1_notice_clear_active(0x050u);
    gm1_notice_clear_active(0x069u);
    gm1_notice_clear_active(0x06au);
    gm1_notice_clear_active(0x08fu);
    gm1_notice_clear_active(0x0a2u);
    return gm1_notice_clear_active(0x14fu);
}

/* ========================================================================== */
/* Section 3: Audio Factory Test, EE Monitor & Tone Synthesizer               */
/* ========================================================================== */

/* Selects or stops a factory audio test tone on GM5/GM1S:
 *   mode 0 -> stop active playback, start tone Hz preset 3
 *   mode 1 -> stop active playback, start tone Hz preset 4
 *   mode 2 -> stop active playback only */
/* @refactored GM5:0x40141790 GM1S:0x40141287 */
u32 gm_audio_factory_tone_select(u32 mode)
{
    u32 ret = gm_audio_log_fmt1(1u, GM_STR_AUDIO_TONE_SEL, mode);
    if (mode == 0u) {
        gm_audio_test_play_stop();
        return gm_audio_test_play_tone_hz(3u);
    }
    if (mode == 1u) {
        gm_audio_test_play_stop();
        return gm_audio_test_play_tone_hz(4u);
    }
    if (mode == 2u) {
        return gm_audio_test_play_stop();
    }
    return ret;
}

/* Starts audio EE (electronic-to-electronic) monitor path with debug trace
 * "vAUDIO_EEMonitor(mode: %d)\r\n". */
/* @refactored GM5:0x4014462e GM1S:0x40144123 GM1:0x401698f9 */
u32 gm_audio_ee_monitor_start(u32 mode)
{
    u32 mode8 = mode & 0xffu;
    gm_audio_log_fmt1(2u, GM_STR_AUDIO_EE_MON, mode8);
    return gm_audio_ee_monitor_impl(mode8);
}

/* Stops audio EE monitor path with debug trace "vAUDIO_EEMonitorStop()\r\n",
 * delegating teardown to gm_audio_test_mic_stop. */
/* @refactored GM5:0x4014464f GM1S:0x40144144 GM1:0x4016992b */
u32 gm_audio_ee_monitor_stop(void)
{
    gm_audio_log_fmt0(2u, GM_STR_AUDIO_EE_MON_STOP);
    return gm_audio_test_mic_stop();
}

/* Stops test microphone capture on GM5/GM1S ("vAUDIO_TestMicStop()\r\n") when
 * audio test state == 8 (capture active), releasing DMA channels and disabling
 * codec hardware. GM1S state=0x70a0c7d0. */
/* @refactored GM5:0x4014476d GM1S:0x40144262 */
u32 gm_audio_test_mic_stop(void)
{
    gm_audio_log_fmt0(1u, GM_STR_AUDIO_MIC_STOP);
    if (RAM_U32(GM_AUDIO_TEST_STATE_ADDR) == 8u) {
        u8 mic_active = RAM_U8(GM_AUDIO_MIC_ACTIVE_FLAG);
        if (mic_active != 0u) {
            gm_audio_mic_stop_stage1((u32)mic_active);
            gm_audio_dma_stop_ch(4u);
            gm_audio_codec_mute_ctrl(1u);
            gm_audio_dma_release_ch(2u);
        }
        if ((gm_audio_query_codec_idle() & 0xffu) == 0u) {
            gm_audio_codec_power_down(0u);
        }
        gm_audio_hw_set_enable(0u);
        RAM_U32(GM_AUDIO_TEST_STATE_ADDR) = 0u;
    }
    return RAM_U32(GM_AUDIO_TEST_STATE_ADDR);
}

/* GM1 variant of gm_audio_test_mic_stop with explicit IRQ mask/restore around
 * the codec disable call. */
/* @refactored GM1:0x40169b0c */
u32 gm1_audio_test_mic_stop(void)
{
    gm_audio_log_fmt0(1u, GM_STR_AUDIO_MIC_STOP);
    if (RAM_U32(GM1_AUDIO_TEST_STATE_ADDR) == 8u) {
        u8 mic_active = RAM_U8(GM1_AUDIO_MIC_ACTIVE_FLAG);
        if (mic_active != 0u) {
            gm_audio_mic_stop_stage1((u32)mic_active);
            gm_audio_dma_stop_ch(4u);
            gm_audio_codec_mute_ctrl(1u);
            gm_audio_dma_release_ch(2u);
        }
        if ((gm_audio_query_codec_idle() & 0xffu) == 0u) {
            gm_audio_codec_power_down(0u);
        }
        u32 saved_psw = gm1_irq_disable_save();
        gm_audio_hw_set_enable(0u);
        gm1_irq_restore(saved_psw & 0xffffu);
        RAM_U32(GM1_AUDIO_TEST_STATE_ADDR) = 0u;
    }
    return RAM_U32(GM1_AUDIO_TEST_STATE_ADDR);
}

/* Starts factory audio test tone playback in primary mode (alt_flag = 0). */
/* @refactored GM5:0x401447e1 GM1S:0x401442d6 */
u32 gm_audio_test_tone_start_mode(u32 mode)
{
    return gm_audio_test_tone_dispatch(0u, 0u, 0u, mode & 0xffu);
}

/* Stops audio test tone playback with debug trace "vAUDIO_TestPlayStop()\r\n". */
/* @refactored GM5:0x40144854 GM1S:0x40144349 GM1:0x40169eae */
u32 gm_audio_test_play_stop(void)
{
    gm_audio_log_fmt0(1u, GM_STR_AUDIO_PLAY_STOP);
    return gm_audio_test_play_stop_impl(1u);
}

/* Starts factory audio test tone playback in alternate mode (alt_flag = 1). */
/* @refactored GM5:0x4014486f GM1S:0x40144364 */
u32 gm_audio_test_tone_start_alt(void)
{
    return gm_audio_test_tone_dispatch(1u, 0u, 0u, 0u);
}

/* Stops audio test tone playback silently without emitting a debug trace. */
/* @refactored GM5:0x4014487d GM1S:0x40144372 GM1:0x4016a04e */
u32 gm_audio_test_play_stop_silent(void)
{
    return gm_audio_test_play_stop_impl(0u);
}

/* No-op audio callback / pass-through stub. */
/* @refactored GM5:0x40144892 GM1S:0x40144387 GM1:0x4016a280 */
u32 gm_audio_noop_stub(u32 arg)
{
    return arg;
}

/* Synthesizes a 16-bit stereo/mono sine waveform into DMA buffer 0x700603c0
 * (optionally 3x linearly interpolated when 3x-upsample mode is active) and
 * starts continuous audio DAC DMA playback on GM1. */
/* @refactored GM1:0x40169b7e */
u32 gm1_audio_test_tone_synth_play(u32 stereo_flag)
{
    u32 ready_err = gm1_audio_check_ready(stereo_flag);
    if ((ready_err & 0xffu) != 0u) {
        return ready_err & 0xffu;
    }

    if (RAM_U32(GM1_AUDIO_TEST_STATE_ADDR) == 8u) {
        gm1_audio_test_mic_stop();
    }

    gm1_audio_prepare_play_path();
    gm1_audio_reset_dac_route();
    gm1_audio_clear_play_irq();
    if ((gm1_audio_is_3x_upsample() & 0xffu) == 1u &&
        (gm1_audio_codec_set_dac_power(1u, 1u, 1u, 1u) & 0xffu) != 0u) {
        gm1_rtos_sleep_ticks(200u);
    }

    volatile s16 *pcm_buf = (volatile s16 *)PTR32(GM1_AUDIO_TONE_PCM_BUF_ADDR);
    s32 step_l = 0;
    s32 step_r = 16;
    while (step_l < 64) {
        s32 idx_l = gm_srem32(gm_sdiv32(step_l, 2), 16);
        s16 sample_l = RAM_S16(GM1_AUDIO_SINE_LUT_ADDR + (u32)idx_l * 2u);
        if (RAM_S16(GM1_AUDIO_STEREO_MODE_ADDR) == 1 || (stereo_flag & 0xffu) != 0u) {
            s32 idx_r = gm_srem32(gm_sdiv32(step_r, 2), 16);
            s16 sample_r = RAM_S16(GM1_AUDIO_SINE_LUT_ADDR + (u32)idx_r * 2u);
            pcm_buf[step_l] = sample_l;
            pcm_buf[step_l + 1] = sample_r;
        } else {
            pcm_buf[step_l] = sample_l;
            pcm_buf[step_l + 1] = sample_l;
        }
        step_l += 2;
        step_r += 2;
    }

    if ((gm1_audio_is_3x_upsample() & 0xffu) == 1u) {
        s32 dst_idx = 0;
        s32 next_idx = 6;
        while (dst_idx < 96) {
            s32 cur_slot = gm_srem32(gm_sdiv32(dst_idx, 6), 16);
            s32 next_slot = gm_srem32(gm_sdiv32(next_idx, 6), 16);
            s16 cur_val = RAM_S16(GM1_AUDIO_SINE_LUT_ADDR + (u32)cur_slot * 2u);
            s16 next_val = RAM_S16(GM1_AUDIO_SINE_LUT_ADDR + (u32)next_slot * 2u);
            s16 delta = (s16)gm_sdiv32((s32)next_val - (s32)cur_val, 3);

            pcm_buf[dst_idx + 0] = cur_val;
            pcm_buf[dst_idx + 1] = cur_val;
            s16 mid1 = (s16)(cur_val + delta);
            pcm_buf[dst_idx + 2] = mid1;
            pcm_buf[dst_idx + 3] = mid1;
            s16 mid2 = (s16)(mid1 + delta);
            pcm_buf[dst_idx + 4] = mid2;
            pcm_buf[dst_idx + 5] = mid2;

            dst_idx += 6;
            next_idx += 6;
        }
    }

    gm1_audio_cache_clean_range(0x30u);

    s32 cur_state = RAM_S32(GM1_AUDIO_TEST_STATE_ADDR);
    if ((cur_state > 1 && cur_state < 5) || cur_state == 7 || cur_state == 1) {
        gm_audio_dma_stop_ch(2u);
    }
    RAM_U32(GM1_AUDIO_TEST_STATE_ADDR) = 7u;

    u32 saved_psw = gm1_irq_disable_save();
    gm_audio_hw_set_enable(1u);
    gm1_irq_restore(saved_psw & 0xffffu);

    gm1_audio_dac_pre_start();
    u32 upsample_a = gm1_audio_is_3x_upsample() & 0xffu;
    u32 gain_hi = (u32)RAM_U16(GM1_AUDIO_GAIN_CFG_ADDR) >> 8;
    gm1_audio_codec_set_gain((u32)(upsample_a != 1u), gain_hi, 0u);

    saved_psw = gm1_irq_disable_save();
    gm1_audio_hw_set_mute(0u);
    gm1_irq_restore(saved_psw & 0xffffu);

    if ((gm1_audio_is_3x_upsample() & 0xffu) == 0u) {
        gm1_audio_codec_set_dac_power(1u, 1u, 1u, 0u);
    }

    u32 dma_len = ((gm1_audio_is_3x_upsample() & 0xffu) == 1u) ? 0xc0u : 0x40u;
    gm1_audio_dma_config_ring(1u, GM1_AUDIO_TONE_DMA_PHYS_ADDR, 1u, dma_len);

    u32 dma_buf_phys = GM1_AUDIO_TONE_DMA_PHYS_ADDR;
    saved_psw = gm1_irq_disable_save();
    u32 dma_handle = gm1_audio_dma_get_handle(2u);
    gm1_audio_dma_start(dma_handle, &dma_buf_phys);
    gm1_irq_restore(saved_psw & 0xffffu);

    gm1_audio_dac_unmute(0u, 0u, 1u);
    return gm1_audio_notify_play_state(0xdu);
}

/* Synthesizes a custom mono waveform (up to 11 LUT samples from 0x70019318)
 * into DMA buffer 0x70060500 and starts audio DAC DMA playback on GM1. */
/* @refactored GM1:0x40169ec7 */
u32 gm1_audio_test_custom_wave_play(void)
{
    u32 sample_cnt = (u32)RAM_U16(GM1_AUDIO_CUSTOM_COUNT_ADDR);
    if (sample_cnt > 11u) {
        sample_cnt = 11u;
    }

    volatile u16 *pcm_buf = (volatile u16 *)PTR32(GM1_AUDIO_CUSTOM_PCM_BUF_ADDR);
    if (sample_cnt != 0u) {
        s32 step = 0;
        s32 limit = (s32)(sample_cnt * 4u);
        while (step < limit) {
            s32 idx = gm_srem32(gm_sdiv32(step, 2), (s32)sample_cnt);
            u16 sample = RAM_U16(GM1_AUDIO_CUSTOM_LUT_ADDR + (u32)idx * 2u);
            pcm_buf[step] = sample;
            pcm_buf[step + 1] = sample;
            step += 2;
        }
    }

    gm1_audio_cache_clean_range(0x30u);

    s32 cur_state = RAM_S32(GM1_AUDIO_TEST_STATE_ADDR);
    if ((cur_state > 1 && cur_state < 5) || cur_state == 7 || cur_state == 1) {
        gm_audio_dma_stop_ch(2u);
    }
    RAM_U32(GM1_AUDIO_TEST_STATE_ADDR) = 7u;

    u32 saved_psw = gm1_irq_disable_save();
    gm_audio_hw_set_enable(1u);
    gm1_irq_restore(saved_psw & 0xffffu);

    gm1_audio_dac_pre_start();
    gm1_audio_dac_set_custom_rate(1u);
    gm1_audio_codec_set_gain(1u, (u32)RAM_U8(GM1_AUDIO_GAIN_CFG_ADDR), 0u);

    saved_psw = gm1_irq_disable_save();
    gm1_audio_hw_set_mute(0u);
    gm1_irq_restore(saved_psw & 0xffffu);

    gm1_audio_codec_set_dac_power(1u, 1u, 1u, 0u);
    gm1_audio_dma_config_ring(1u, GM1_AUDIO_CUSTOM_DMA_PHYS_ADDR, 1u, sample_cnt << 3);

    u32 dma_buf_phys = GM1_AUDIO_CUSTOM_DMA_PHYS_ADDR;
    saved_psw = gm1_irq_disable_save();
    u32 dma_handle = gm1_audio_dma_get_handle(2u);
    gm1_audio_dma_start(dma_handle, &dma_buf_phys);
    gm1_irq_restore(saved_psw & 0xffffu);

    gm1_audio_dac_unmute(0u, 0u, 1u);
    return gm1_audio_notify_play_state(0xdu);
}

/* ========================================================================== */
/* Section 4: GM1 USBMNT Consumer Dispatcher & System / Hardware Services     */
/* ========================================================================== */

/* Main Program-1 USBMNT maintenance message consumer on GM1 (invoked by camera
 * main-event 0x9202): validates "USBMNT" tag, routes Class-2 messages to
 * camera mailbox queue 0x27 event 0x1b208, and dispatches Class-1 opcodes
 * 0x02..0xb2 via the 32-slot open-addressed ROM hash table at 0x403f7060. */
/* @refactored GM1:0x40219aef */
u32 gm1_usbmnt_consumer_dispatch(lumix_usbmnt_msg_t *msg)
{
    u32 msg_addr = (u32)(uintptr_t)msg;
    RAM_U32(GM1_USBMNT_CUR_MSG_PTR_ADDR) = msg_addr;

    if (gm1_usbmnt_tag_compare(msg, GM1_STR_USBMNT_TAG) != 0u) {
        return gm1_usbmnt_send_error(1u, 0u, msg_addr);
    }

    u32 msg_class = (u32)msg->msg_class;
    if (msg_class == 2u) {
        RAM_U32(GM1_USBMNT_CLASS2_BUSY_ADDR) = 1u;
        gm1_diag_history_log_record(0x27000000u, 0x1b208u, msg_addr,
                                    RAM_U32(GM1_HIST_TIMESTAMP_ADDR));
        return gm1_pool3_post_event(0x27u, 9u, 9u, 0u, 0x1b208u, msg_addr, 0xffffffffu);
    }

    u32 opcode = (u32)msg->opcode;
    if (opcode < 0x02u || opcode > 0xb2u) {
        return msg_class;
    }

    u32 target_key = opcode - 1u;
    const gm_hash_dispatch_slot_t *table =
        (const gm_hash_dispatch_slot_t *)PTR32(GM1_USBMNT_HASH_TABLE_ADDR);
    u32 slot_idx = target_key & 0x1fu;

    for (;;) {
        u32 slot_key = table[slot_idx].key;
        if (slot_key == target_key) {
            lumix_u32_fn0_t handler = (lumix_u32_fn0_t)(uintptr_t)table[slot_idx].handler_addr;
            return handler();
        }
        if (slot_key == 0u) {
            break;
        }
        slot_idx = (slot_idx + 1u) & 0x1fu;
    }
    return 0u;
}

/* Executes service-mode check/command (Class-1 opcode 0x45 guard callee).
 * GM5 ctx=0x70a0ffd8 / GM1S ctx=0x709fbf1c / GM1 ctx=0x708f6520. */
/* @refactored GM5:0x401281b2 GM1S:0x40127ca0 GM1:0x4014e9aa */
u32 gm_service_exec_op45_check(u32 arg_byte)
{
    return gm_svc45_exec_impl(arg_byte & 0xffu, GM_SVC45_CTX_ADDR) & 0xffu;
}

/* Tail-call thunk forwarding Class-1 opcode 0x10 mode selection. */
/* @refactored GM5:0x401282b2 GM1S:0x40127da0 GM1:0x4014eaaa */
u32 gm_mode_select_dispatch_thunk(u32 d0, u32 d1, u32 a0, u32 a1)
{
    return gm_mode_select_impl(d0, d1, a0, a1);
}

/* No-op hook invoked during Class-1 opcode 0x02 session open on GM5. */
/* @refactored GM5:0x40148eb3 */
u32 gm_session_open_noop_hook(u32 arg)
{
    return arg;
}

/* Resets the camera RTC to the factory default timestamp (2013-12-10 10:10:00,
 * Class-1 opcode 0x72), updating RTC status/validity flags in settings RAM.
 * GM5: 0x7bfb032a/0x7bfb0310/0x70a66b14; GM1S: 0x70a4d228;
 * GM1: 0x7000d85e/0x7000d844/0x70902288. */
/* @refactored GM5:0x401c079c GM1S:0x401bd9ad GM1:0x401dd43a */
u32 gm_rtc_reset_factory_default(void)
{
    u8 rtc_scratch[8] = {0};
    u32 err = gm_rtc_set_datetime_raw(0u, rtc_scratch, 13u, 10u);
    u32 ret;
    if (err != 0u) {
        RAM_U16(GM_RTC_STATUS_FLAG_ADDR) = 2u;
        ret = 2u;
    } else {
        gm_rtc_commit_datetime(0u, rtc_scratch);
        RAM_U16(GM_RTC_STATUS_FLAG_ADDR) = 0u;
        RAM_U32(GM_RTC_INIT_DONE_ADDR) = 1u;
        ret = 1u;
    }
    RAM_U16(GM_RTC_VALID_FLAG_ADDR) = (u16)(err == 0u);
    return ret;
}

/* Low-level MN103 cache flush/invalidate and bus gate synchronization sequence
 * on GM1 (MMIO 0x9c01202c bits [7:4] and cache control 0x00008070). */
/* @refactored GM1:0x401fa3ec */
u32 gm1_hw_cache_and_bus_sync(u32 gate_enable)
{
    if (gate_enable == 0u) {
        RAM_U16(GM1_MMIO_BUS_GATE_REG) &= 0xff0fu;
    }

    /* Disable cache bits [1:0] and poll busy bits [3:2] until idle. */
    RAM_U32(GM1_MMIO_CACHE_CTRL_REG) &= ~0x3u;
    while ((RAM_U32(GM1_MMIO_CACHE_CTRL_REG) & 0xcu) != 0u) {
        /* spin until hardware clears busy status */
    }

    for (volatile u32 spin = 0x80u; spin != 0u; spin--) {
    }
    for (volatile u32 spin = 0x80u; spin != 0u; spin--) {
    }

    /* Invalidate/flush (0x30) and re-enable (0x03). */
    RAM_U32(GM1_MMIO_CACHE_CTRL_REG) = 0x30u;
    u32 result = 3u;
    RAM_U32(GM1_MMIO_CACHE_CTRL_REG) = 3u;

    if (gate_enable == 1u) {
        u16 gate = (u16)(RAM_U16(GM1_MMIO_BUS_GATE_REG) | 0x00f0u);
        RAM_U16(GM1_MMIO_BUS_GATE_REG) = gate;
        result = (u32)gate;
    }
    return result;
}

/* Posts system event 0xf0010007 when the event subsystem is ready and idle
 * (Class-1 opcode 0x77 callee).
 * GM1S: ready=0x70a4de08, flags=0x701b6c08, arg=0x701a86ec, req=0x701a8768;
 * GM1:  ready=0x70902634, flags=0x70109990, arg=0x700fcbd8, req=0x700fcc50. */
/* @refactored GM5:0x401f32a7 GM1S:0x401f0f8e GM1:0x4020ec27 */
u32 gm_sys_post_event_f0010007(u32 arg_byte)
{
    if (RAM_S8(GM_SYS_EVT_READY_ADDR) != 0 &&
        (RAM_U32(GM_SYS_EVT_FLAGS_ADDR) & 0xf000u) == 0u) {
        u32 flags = (RAM_U32(GM_SYS_EVT_FLAGS_ADDR) & 0xffff0fffu) | 0x5000u;
        RAM_U32(GM_SYS_EVT_FLAGS_ADDR) = flags;
        RAM_U8(GM_SYS_EVT07_ARG_ADDR) = (u8)arg_byte;
        return gm_sys_post_event_raw(0xf0010007u, flags,
                                     GM_SYS_EVT07_REQ_ADDR, GM_SYS_EVT07_RSP_ADDR);
    }
    return arg_byte;
}

/* Posts system event 0xf001000e on GM1, tagging bits [22:19] = 2 in the shared
 * event flags word 0x70109990. */
/* @refactored GM1:0x4020f228 */
u32 gm1_sys_post_event_f001000e(u32 arg_byte)
{
    u32 flags = (RAM_U32(0x70109990u) & 0xff87ffffu) | 0x00100000u;
    RAM_U32(0x70109990u) = flags;
    RAM_U8(GM1_SYS_EVT0E_ARG_ADDR) = (u8)arg_byte;
    return gm_sys_post_event_raw(0xf001000eu, flags,
                                 GM1_SYS_EVT0E_ARG_ADDR, GM1_SYS_EVT0E_RSP_ADDR);
}

/* Posts system event 0xf002001f (Class-1 opcode 0x78 callee).
 * GM1S: req=0x701b5078/rsp=0x701b507c; GM1: req=0x701085f4/rsp=0x701085f8. */
/* @refactored GM5:0x40217138 GM1S:0x40214e58 GM1:0x4022b977 */
u32 gm_sys_post_event_f002001f(u32 flags)
{
    return gm_sys_post_event_raw(0xf002001fu, flags,
                                 GM_SYS_EVT1F_REQ_ADDR, GM_SYS_EVT1F_RSP_ADDR);
}

/* Sets Class-1 opcode 0x4c status flag A byte.
 * GM5: 0x70a68fba / GM1S: 0x70a4f6ee / GM1: 0x709063da. */
/* @refactored GM5:0x402535f1 GM1S:0x40250d48 GM1:0x4026a014 */
u32 gm_sys_set_op4c_flag_a(u32 flag_val)
{
    RAM_U8(GM_OP4C_FLAG_A_ADDR) = (u8)flag_val;
    return flag_val;
}

/* Sets Class-1 opcode 0x4c status flag B byte.
 * GM5: 0x70a68fbb / GM1S: 0x70a4f6ef / GM1: 0x709063db. */
/* @refactored GM5:0x402535fa GM1S:0x40250d51 GM1:0x4026a01d */
u32 gm_sys_set_op4c_flag_b(u32 flag_val)
{
    RAM_U8(GM_OP4C_FLAG_B_ADDR) = (u8)flag_val;
    return flag_val;
}

/* Controls the camera status LED pattern (also used as an adjustment-mode
 * pre-exit/advance indicator hook):
 *   0 -> LED off, cancel active blink timer
 *   1 -> LED solid on, cancel active blink timer
 *   2 -> slow blink (50-tick period)
 *   3 -> fast blink (25-tick period) */
/* @refactored GM5:0x40253761 GM1S:0x40250e0a GM1:0x4026a0d6 */
u32 gm_led_indicator_set_pattern(u32 raw_pattern)
{
    u32 pattern = raw_pattern & 0xffffu;
    if (pattern == 0u || pattern == 1u) {
        gm_led_hw_set_level(1u, (u32)(pattern != 0u));
        if (RAM_U32(GM_LED_TIMER_ACTIVE_ADDR) != 0u) {
            gm_led_timer_cancel(RAM_U32(GM_LED_TIMER_HANDLE_ADDR));
            RAM_U32(GM_LED_TIMER_ACTIVE_ADDR) = 0u;
        }
        return 0u;
    }

    if (pattern != 2u && pattern != 3u) {
        return raw_pattern;
    }

    if (RAM_U32(GM_LED_TIMER_ACTIVE_ADDR) != 0u) {
        gm_led_timer_cancel(RAM_U32(GM_LED_TIMER_HANDLE_ADDR));
    }
    RAM_U32(GM_LED_TIMER_ACTIVE_ADDR) = 1u;
    u32 period = (pattern == 2u) ? 50u : 25u;
    return gm_led_timer_start(period, 0u, GM_LED_BLINK_CB_ADDR, GM_LED_TIMER_HANDLE_ADDR);
}

/* Stores a 16-bit parameter and its 4x scaled copy into two paired RAM slots.
 * GM1S base=0x70a50ab4 / GM1 base=0x709076d4. */
/* @refactored GM1S:0x4026643a GM1:0x4027c705 */
u32 gm_store_quad_scaled_param(u32 value)
{
    u16 raw16 = (u16)value;
    u16 scaled16 = (u16)(value << 2);
    RAM_U16(GM1S_QUAD_PARAM_BASE_ADDR + 6u) = raw16;
    RAM_U16(GM1S_QUAD_PARAM_BASE_ADDR + 2u) = raw16;
    RAM_U16(GM1S_QUAD_PARAM_BASE_ADDR + 4u) = scaled16;
    RAM_U16(GM1S_QUAD_PARAM_BASE_ADDR + 0u) = scaled16;
    return value << 2;
}

/* Looks up the byte size of NOR flash storage region region_id (0..5) on
 * GM5/GM1S. Returns 0 on success or 0x80000001 on invalid region_id. */
/* @refactored GM5:0x4027648b GM1S:0x402747b2 */
u32 gm_nor_get_region_size(u32 region_id, u32 *out_size)
{
    u32 size = 0u;
    if (region_id == 0u || region_id == 1u) {
        size = 0x4800u;
    } else if (region_id == 2u) {
        size = 0xc000u;
    } else if (region_id == 3u || region_id == 4u) {
        size = 0x10000u;
    } else if (region_id == 5u) {
        size = 0x1800u;
    } else {
        *out_size = 0u;
        return 0x80000001u;
    }
    *out_size = size;
    return 0u;
}

/* GM1 NOR flash region size table (regions 0..4). */
/* @refactored GM1:0x4028a9e5 */
u32 gm1_nor_get_region_size(u32 region_id, u32 *out_size)
{
    u32 size = 0u;
    if (region_id == 0u || region_id == 1u || region_id == 3u) {
        size = 0x4000u;
    } else if (region_id == 2u) {
        size = 0x8000u;
    } else if (region_id == 4u) {
        size = 0x1000u;
    } else {
        *out_size = 0u;
        return 0x80000001u;
    }
    *out_size = size;
    return 0u;
}

/* Runs a DMA/memory transfer using the firmware memcpy callback address and
 * invokes an optional completion callback with the secondary context word.
 * GM1S: ctx=0x702600d8/0x702600dc, memcpy=0x7bc7891f;
 * GM1:  ctx=0x701c4a58/0x701c4a5c, memcpy=0x7bc781b0. */
/* @refactored GM5:0x4027d4c5 GM1S:0x4027b4bb GM1:0x40292862 */
u32 gm_dma_copy_with_callback(u32 dst_addr, u32 len, u32 unused_a0, lumix_u32_fn1_t done_cb)
{
    u32 ret = gm_dma_copy_exec(dst_addr, len, RAM_U32(GM_DMA_CTX_PRIMARY_ADDR),
                               GM_DMA_MEMCPY_ADDR);
    if (done_cb != NULL) {
        ret = done_cb(RAM_U32(GM_DMA_CTX_CALLBACK_ARG_ADDR));
    }
    return ret;
}

/* Tail-call thunk returning the active USB save-source buffer pointer. */
/* @refactored GM5:0x40282bb4 GM1S:0x40280baa GM1:0x4029789b */
u32 gm_save_get_source_ptr_thunk(u32 d0, u32 d1, u32 a0, u32 a1)
{
    return gm_save_get_source_ptr_impl(d0, d1, a0, a1);
}

/* Tail-call thunk returning the active USB save-source byte length. */
/* @refactored GM5:0x40282bbc GM1S:0x40280bb2 GM1:0x402978a3 */
u32 gm_save_get_source_len_thunk(u32 d0, u32 d1, u32 a0, u32 a1)
{
    return gm_save_get_source_len_impl(d0, d1, a0, a1);
}

/* Reads the 16-bit settings status word at 0x7000d862 on GM1. */
/* @refactored GM1:0x4028aa40 */
u32 gm1_settings_get_status_word(void)
{
    return (u32)RAM_U16(GM1_SETTINGS_STATUS_WORD_ADDR);
}

/* ========================================================================== */
/* Section 5: Diagnostic History Ring & Log File Dumpers                      */
/* ========================================================================== */

/* Appends a 4-word (16-byte) diagnostic record to the 16 KiB circular history
 * buffer on GM5/GM1S (ring pointer 0x70303cec GM5 / 0x702f2818 GM1S, word
 * cursor 0x7bfb08a2 wrapping at 0x1000 words) and returns PSW IRQ bit 0x800. */
/* @refactored GM5:0x40247a7d GM1S:0x4024521f */
u32 gm_diag_history_log_record(u32 category, u32 event_id, u32 payload, u32 timestamp)
{
    u16 word_idx = RAM_U16(GM_HIST_RING_IDX_ADDR);
    u32 *slot = U32_PTR(RAM_U32(GM_HIST_RING_PTR_ADDR) + (u32)word_idx * 4u);
    slot[0] = category;
    slot[1] = event_id;
    slot[2] = payload;
    slot[3] = timestamp;

    word_idx = (u16)(word_idx + 4u);
    if (word_idx > 0x0fffu) {
        word_idx = 0u;
    }
    RAM_U16(GM_HIST_RING_IDX_ADDR) = word_idx;
    return (u32)(gm_cpu_read_psw() & 0x0800u);
}

/* GM1 variant writing into the fixed 16 KiB history ring at 0x7001a534 with
 * word cursor 0x7000ddd6. */
/* @refactored GM1:0x4025e238 */
u32 gm1_diag_history_log_record(u32 category, u32 event_id, u32 payload, u32 timestamp)
{
    u16 word_idx = RAM_U16(GM1_HIST_RING_IDX_ADDR);
    u32 *slot = U32_PTR(GM1_HIST_RING_BASE_ADDR + (u32)word_idx * 4u);
    slot[0] = category;
    slot[1] = event_id;
    slot[2] = payload;
    slot[3] = timestamp;

    word_idx = (u16)(word_idx + 4u);
    if (word_idx > 0x0fffu) {
        word_idx = 0u;
    }
    RAM_U16(GM1_HIST_RING_IDX_ADDR) = word_idx;
    return (u32)(gm_cpu_read_psw() & 0x0800u);
}

/* Dumps the 1 KiB develop log ("A:\develop.bin") and 16 KiB history ring
 * ("A:\histlog.bin") to SD storage on GM1 when trigger_flag == 0. */
/* @refactored GM1:0x4024808b */
u32 gm1_diag_dump_develop_and_histlog(u32 trigger_flag)
{
    u32 status = trigger_flag & 0xffu;
    if (status == 0u) {
        u32 lock_token = 0u;
        u32 lock_rc = gm1_fs_acquire_log_lock(0u, 0u, &lock_token);
        gm1_fs_write_log_file(0x0400u, GM1_STR_PATH_DEVELOP, GM1_DEVELOP_LOG_BUF_ADDR);
        status = gm1_fs_write_log_file(0x4000u, GM1_STR_PATH_HISTLOG,
                                       GM1_HIST_RING_BASE_ADDR) & 0xffu;
        if (status == 0u && (lock_rc & 0xffffu) != 0xa007u) {
            status = gm1_fs_release_log_lock(0u, lock_token);
        }
    }
    return status;
}

/* Dumps the 16 KiB user log ("A:\userlog.bin") to SD storage on GM1 when
 * trigger_flag == 0. */
/* @refactored GM1:0x402480de */
u32 gm1_diag_dump_userlog(u32 trigger_flag)
{
    u32 status = trigger_flag & 0xffu;
    if (status == 0u) {
        u32 lock_token = 0u;
        u32 lock_rc = gm1_fs_acquire_log_lock(0u, 0u, &lock_token);
        status = gm1_fs_write_log_file(0x4000u, GM1_STR_PATH_USERLOG,
                                       GM1_USER_LOG_BUF_ADDR) & 0xffu;
        if (status == 0u && (lock_rc & 0xffffu) != 0xa007u) {
            status = gm1_fs_release_log_lock(0u, lock_token);
        }
    }
    return status;
}

/* ========================================================================== */
/* Section 6: Settings, Aspect, Photo Style, EVF/LCD & UI Publication         */
/* ========================================================================== */

/* Acquires the camera settings lock, writes a setting entry with commit = 1,
 * and releases the lock. */
/* @refactored GM5:0x401e5bc3 GM1S:0x401e37d5 GM1:0x40203ee8 */
u32 gm_settings_locked_write(u32 setting_id, u32 value, u32 aux)
{
    gm_settings_lock();
    u32 result = gm_settings_write_entry(setting_id & 0xffu, value & 0xffffu, aux, 1u);
    return gm_settings_unlock(result);
}

/* Dispatches aspect/image-size setting updates (IDs 0x010a..0x4406) via the
 * 32-slot open-addressed ROM hash table on GM5/GM1S (0x40489e80 GM5 /
 * 0x4047b8c8 GM1S), forwarding bit 15 of raw_id as the handler's flag arg. */
/* @refactored GM5:0x401e94e4 GM1S:0x401e70f6 */
u32 gm_aspect_setting_dispatch(u32 passthru_arg, u32 raw_id)
{
    u32 id = raw_id & 0x7fffu;
    if (id < 0x010au || id > 0x4406u) {
        return passthru_arg;
    }

    u32 target_key = id - 0x0109u;
    const gm_hash_dispatch_slot_t *table =
        (const gm_hash_dispatch_slot_t *)PTR32(GM_ASPECT_HASH_TABLE_ADDR);
    u32 slot_idx = target_key & 0x1fu;

    for (;;) {
        u32 slot_key = table[slot_idx].key;
        if (slot_key == target_key) {
            lumix_u32_fn3_t handler = (lumix_u32_fn3_t)(uintptr_t)table[slot_idx].handler_addr;
            return handler(slot_key, raw_id & 0x8000u, table[slot_idx].handler_addr);
        }
        if (slot_key == 0u) {
            break;
        }
        slot_idx = (slot_idx + 1u) & 0x1fu;
    }
    return 0u;
}

/* GM1 variant of gm_aspect_setting_dispatch (IDs 0x010a..0x4405, table
 * 0x403f5200, passes target_key as both arg0 and arg1). */
/* @refactored GM1:0x4020680c */
u32 gm1_aspect_setting_dispatch(u32 passthru_arg, u32 raw_id)
{
    u32 id = raw_id & 0x7fffu;
    if (id < 0x010au || id > 0x4405u) {
        return passthru_arg;
    }

    u32 target_key = id - 0x0109u;
    const gm_hash_dispatch_slot_t *table =
        (const gm_hash_dispatch_slot_t *)PTR32(GM1_ASPECT_HASH_TABLE_ADDR);
    u32 slot_idx = target_key & 0x1fu;

    for (;;) {
        u32 slot_key = table[slot_idx].key;
        if (slot_key == target_key) {
            lumix_u32_fn3_t handler = (lumix_u32_fn3_t)(uintptr_t)table[slot_idx].handler_addr;
            return handler(slot_key, target_key, table[slot_idx].handler_addr);
        }
        if (slot_key == 0u) {
            break;
        }
        slot_idx = (slot_idx + 1u) & 0x1fu;
    }
    return 0u;
}

/* Writes the raw 16-bit aspect/size setting to both active RAM and persistent
 * settings bank (Class-1 opcode 0x53 callee).
 * GM1S: 0x701aec4a / 0x7bfb004e; GM1: 0x70102b22 / 0x7000d576. */
/* @refactored GM5:0x401e97a1 GM1S:0x401e73b3 GM1:0x40206ac9 */
u32 gm_aspect_write_setting_pair(u32 passthru_arg, u32 aspect_val)
{
    RAM_U16(GM_ASPECT_SETTING_RAM_ADDR) = (u16)aspect_val;
    RAM_U16(GM_ASPECT_SETTING_NVM_ADDR) = (u16)aspect_val;
    return passthru_arg;
}

/* Returns 1 when the camera service-mode gate byte is clear (Class-1 op 0x45).
 * GM5: 0x70a67552 / GM1S: 0x70a4dc86 / GM1: 0x709024ba. */
/* @refactored GM5:0x401ec62f GM1S:0x401ea23d GM1:0x4020886d */
u32 gm_camera_is_service_ready(void)
{
    return (u32)(RAM_S8(GM_SVC_READY_FLAG_ADDR) == 0);
}

/* Publishes pending UI / Photo-Style / AF state snapshots when any of the three
 * dirty flags is set, running the native display-object producer and clearing
 * all three dirty flags afterward. */
/* @refactored GM5:0x401eeab7 GM1S:0x401ec6c5 GM1:0x4020ac23 */
u32 gm_ui_publish_dirty_state(void)
{
    if (RAM_S8(GM_UI_DIRTY_FLAG0_ADDR) != 0 ||
        RAM_S8(GM_UI_DIRTY_FLAG1_ADDR) != 0 ||
        RAM_S8(GM_UI_DIRTY_FLAG2_ADDR) != 0) {
        RAM_U32(GM_UI_PUB_PTR0_ADDR) = GM_UI_PUB_SRC0_ADDR;
        RAM_U32(GM_UI_PUB_PTR1_ADDR) = GM_UI_PUB_SRC1_ADDR;
        RAM_U32(GM_UI_PUB_PTR2_ADDR) = GM_UI_PUB_SRC2_ADDR;
        RAM_U32(GM_UI_PUB_PTR3_ADDR) = GM_UI_PUB_SRC3_ADDR;

        gm_ui_publish_commit_producer(GM_UI_PUB_SRC3_ADDR, GM_UI_PUB_CTX_ADDR);
        u32 mode_byte = (u32)RAM_U8(GM_UI_PUB_MODE_BYTE_ADDR);
        u32 pub_flag = gm_ui_publish_query_flag() & 0xffu;
        gm_ui_publish_notify_consumer(mode_byte, pub_flag);

        RAM_S8(GM_UI_DIRTY_FLAG0_ADDR) = 0;
        RAM_S8(GM_UI_DIRTY_FLAG1_ADDR) = 0;
        RAM_S8(GM_UI_DIRTY_FLAG2_ADDR) = 0;
    }
    return 0u;
}

/* Marks primary UI publication dirty flag 0 = 1 (GM5 0x701a88c8 / GM1S
 * 0x701a8440 / GM1 0x700fc960). */
/* @refactored GM5:0x401eeb8b GM1S:0x401ec799 GM1:0x4020ace7 */
u32 gm_ui_mark_publish_dirty(void)
{
    RAM_U8(GM_UI_DIRTY_FLAG0_ADDR) = 1u;
    return 1u;
}

/* Local wrapper/inlined entry point for gm_ui_mark_publish_dirty used by AF
 * and magnifier geometry updaters on GM5/GM1S. */
/* @refactored GM5:0x40203948 GM1S:0x4020162c */
u32 gm_ui_mark_publish_dirty_wrapper(void)
{
    RAM_U8(GM_UI_DIRTY_FLAG0_ADDR) = 1u;
    return 1u;
}

/* GM1 tail-call thunk forwarding AF/magnifier updates to gm_ui_mark_publish_dirty. */
/* @refactored GM1:0x4021bf45 */
u32 gm1_ui_mark_dirty_thunk(void)
{
    return gm_ui_mark_publish_dirty();
}

/* Applies an EVF/LCD output mode byte, clears the pending-switch flag, and
 * refreshes the active display target. */
/* @refactored GM5:0x401efb91 GM1S:0x401ed7ad GM1:0x4020badd */
u32 gm_evf_lcd_set_output_mode(u32 mode_byte)
{
    u32 target = (u32)RAM_U8(GM_EVF_TARGET_MODE_ADDR);
    RAM_U16(GM_EVF_PENDING_FLAG_ADDR) = 0u;
    gm_evf_apply_mode_arg(mode_byte & 0xffu, 0u);
    return gm_evf_refresh_output(target, 1u, 0u);
}

/* Switches between LCD/EVF display policies (Class-1 opcode 0x71 callee on
 * GM5/GM1S): mode 0 resets and powers off the alternate panel; modes 1 and 2
 * update the display policy directly, then refreshes output. */
/* @refactored GM5:0x401efbf0 GM1S:0x401ed80c */
u32 gm_evf_lcd_switch_display(u32 raw_mode)
{
    gm_evf_clear_panel_state(0u);
    u32 mode = raw_mode & 0xffffu;
    if (mode == 1u || mode == 2u) {
        RAM_U16(GM_EVF_PENDING_FLAG_ADDR) = 0u;
        gm_evf_lcd_update_disp_policy(mode);
    } else if (mode == 0u) {
        gm_evf_lcd_update_disp_policy(0u);
        RAM_U16(GM_EVF_PENDING_FLAG_ADDR) = 0u;
        u32 reset_arg = gm_evf_query_panel_reset_arg(0u);
        gm_evf_notify_panel_off(reset_arg);
    }
    return gm_evf_refresh_output((u32)RAM_U8(GM_EVF_TARGET_MODE_ADDR), 1u, 0u);
}

/* Refreshes the current EVF/LCD display output (Class-1 opcodes 0x58 & 0x71). */
/* @refactored GM5:0x401efc54 GM1S:0x401ed870 GM1:0x4020bb8d */
u32 gm_evf_lcd_refresh_display(void)
{
    return gm_evf_refresh_output((u32)RAM_U8(GM_EVF_TARGET_MODE_ADDR), 1u, 0u) & 0xffu;
}

/* Updates the EVF/LCD display policy byte (and persistent setting when allowed)
 * and synchronizes bit 14 of the camera flags word on GM5/GM1S. */
/* @refactored GM5:0x40209b33 GM1S:0x40207798 */
u32 gm_evf_lcd_update_disp_policy(u32 mode)
{
    u32 guard = gm_evf_check_policy_guard(mode) & 0xffu;
    RAM_U8(GM_EVF_POLICY_RAM_ADDR) = (u8)mode;
    if (guard == 0u) {
        RAM_U8(GM_EVF_POLICY_NVM_ADDR) = (u8)mode;
    }
    u32 aux_state = gm_evf_resolve_aux_state(guard);
    RAM_U8(GM_EVF_AUX_STATE_ADDR) = (u8)aux_state;
    u32 bit14 = (gm_evf_query_flag_bit14(aux_state) & 1u) << 14;
    RAM_U32(GM_CAM_FLAGS_WORD_ADDR) = (RAM_U32(GM_CAM_FLAGS_WORD_ADDR) & ~0x4000u) | bit14;
    return bit14;
}

/* Sets a Photo Style preset byte (Class-1 B0 (3, 1) local handler callee on
 * GM5/GM1S), mirroring it into the active preview slot when eligible and
 * marking the UI state dirty. */
/* @refactored GM5:0x401f298b GM1S:0x401f0672 */
u32 gm_photo_style_set_preset(u32 preset_arg)
{
    u8 preset = (u8)preset_arg;
    RAM_U8(GM_PSTYLE_PRESET_RAM_ADDR) = preset;
    RAM_U8(GM_PSTYLE_PRESET_NVM_ADDR) = preset;

    u32 rec_mode = (u32)RAM_U8(GM_REC_MODE_ADDR);
    u32 bit18 = (RAM_U32(GM_CAM_FLAGS_WORD_ADDR) >> 18) & 1u;

    bool mirror_active = false;
    if ((gm_rec_mode_supports_pstyle_a(rec_mode, bit18) & 0xffu) != 0u &&
        (gm_ui_is_live_overlay_enabled() & 0xffu) != 0u) {
        mirror_active = true;
    } else if ((gm_rec_mode_supports_pstyle_b(rec_mode, bit18) & 0xffu) != 0u) {
        mirror_active = true;
    }

    if (mirror_active) {
        RAM_U8(GM_PSTYLE_MIRROR_ADDR) = preset;
    }
    RAM_U8(GM_UI_DIRTY_FLAG0_ADDR) = 1u;
    return 1u;
}

/* Selects a Photo Style index on GM5/GM1S (Class-1 opcode 0xB2 (4, 2) callee),
 * optionally persisting it to settings NVM when transient_flag == 0, loading
 * its contrast/sharpness/NR/saturation parameters, and committing them. */
/* @refactored GM5:0x401f3cda GM1S:0x401f19c3 */
u32 gm_photo_style_select_and_apply(u32 style_arg, u32 transient_flag)
{
    u8 style_id = (u8)style_arg;
    u32 rec_mode = (u32)RAM_U8(GM_REC_MODE_ADDR);
    RAM_U8(GM_PSTYLE_ACTIVE_ADDR) = style_id;
    RAM_U8(GM_PSTYLE_SEL_RAM_ADDR) = style_id;

    if ((transient_flag & 0xffu) == 0u) {
        if ((gm_rec_mode_is_pstyle_customizable(rec_mode) & 0xffu) != 0u) {
            RAM_U8(GM_PSTYLE_ALT_RAM_ADDR) = style_id;
            RAM_U8(GM_PSTYLE_ALT_NVM_ADDR) = style_id;
        }
        RAM_U8(GM_PSTYLE_SEL_NVM_ADDR) = style_id;
    } else {
        if ((gm_rec_mode_is_pstyle_customizable(rec_mode) & 0xffu) != 0u) {
            RAM_U8(GM_PSTYLE_ALT_RAM_ADDR) = style_id;
        }
    }

    u32 sub_idx = (u32)(u8)(RAM_S8(GM_PSTYLE_SUB_IDX_ADDR) - 1);
    gm_pstyle_load_params(rec_mode, (u32)style_id, GM_PSTYLE_PARAM_BUF_ADDR, sub_idx);
    RAM_U8(GM_PSTYLE_DERIVED_B_ADDR) = (u8)gm_pstyle_compute_derived_b(rec_mode);
    RAM_U8(GM_PSTYLE_DERIVED_A_ADDR) = (u8)gm_pstyle_compute_derived_a((u32)style_id, sub_idx);
    return gm_pstyle_apply_commit(1u);
}

/* Applies an AF/MF mode transition request on GM5/GM1S (Class-1 opcode 0x2A
 * callee), updating OSD AF layers, MF assist/peaking flags, MF scale overlay,
 * and marking UI state dirty. */
/* @refactored GM5:0x401f5006 GM1S:0x401f2c60 */
u32 gm_af_mode_transition_apply(u32 req_arg)
{
    u32 prev_state = (u32)RAM_U8(GM_AF_STATE_ACTIVE_ADDR);
    u32 req = req_arg & 0xffu;
    u8 substate = 0u;

    u8 new_state = (u8)gm_af_resolve_state_transition((u32)RAM_U8(GM_REC_MODE_ADDR),
                                                      req, &substate);
    RAM_U8(GM_AF_STATE_CACHE_ADDR) = new_state;
    RAM_U8(GM_AF_STATE_ACTIVE_ADDR) = new_state;

    u32 notify_ret = gm_af_notify_mode_req(req);
    u32 bit15 = gm_af_query_bit15_flag(notify_ret) & 1u;
    u32 cam_flags = (RAM_U32(GM_CAM_FLAGS_WORD_ADDR) & ~0x8000u) | (bit15 << 15);
    RAM_U32(GM_CAM_FLAGS_WORD_ADDR) = cam_flags;

    u32 focus_prof = gm_af_query_focus_profile(cam_flags) & 0xffu;
    gm_af_apply_focus_profile(focus_prof, (u32)RAM_U8(GM_REC_MODE_ADDR),
                              (u32)RAM_U8(GM_REC_SUBMODE_ADDR));

    u32 overlay_ret = 0u;
    bool mf_overlay_committed = false;

    if ((gm_af_is_locked_out() & 0xffu) == 0u) {
        gm_osd_clear_af_layer(2u);
        gm_osd_clear_af_layer(3u);

        if ((req == 1u || req == 3u) && substate == 4u) {
            if (RAM_U8(GM_AF_STATE_ACTIVE_ADDR) != 3u) {
                gm_osd_set_mf_assist_flag(1u);
            }
        } else {
            gm_osd_set_mf_assist_flag(0u);
        }

        u32 peaking_en = 0u;
        if ((req == 0u || req == 1u || req == 3u) && substate == 3u) {
            if ((gm_af_query_tracking_mode() & 0xffu) == 1u &&
                (gm_af_query_tracking_substate(1u) & 0xffu) != 2u) {
                peaking_en = 1u;
            }
        }
        gm_osd_set_peaking_flag(peaking_en);

        if (prev_state != (u32)RAM_U8(GM_AF_STATE_ACTIVE_ADDR)) {
            gm_osd_clear_af_layer(4u);
        }

        if (RAM_U8(GM_AF_STATE_ACTIVE_ADDR) == 3u) {
            u32 icon = gm_af_query_mf_icon_code(3u) & 0xffu;
            if (icon != 0u) {
                gm_osd_set_mf_icon(icon);
                gm_osd_update_mf_scale(0u, (u32)RAM_U8(GM_REC_MODE_ADDR),
                                       (u32)RAM_U8(GM_REC_SUBMODE_ADDR),
                                       (u32)RAM_U8(GM_AF_AUX_BYTE_ADDR));
                overlay_ret = gm_osd_commit_mf_overlay(0u);
                mf_overlay_committed = true;
            }
        }
    } else {
        gm_osd_set_mf_assist_flag(0u);
        gm_osd_set_peaking_flag(0u);
    }

    if (!mf_overlay_committed) {
        overlay_ret = gm_osd_clear_mf_overlay(0u);
    }
    gm_af_finalize_transition(overlay_ret);
    RAM_U8(GM_UI_DIRTY_FLAG0_ADDR) = 1u;
    return (u32)RAM_U8(GM_AF_STATE_CACHE_ADDR);
}

/* GM1 variant of gm_af_mode_transition_apply (MF state == 2, substate 2/3,
 * stores bit15 result byte at 0x70102bd1). */
/* @refactored GM1:0x40210687 */
u32 gm1_af_mode_transition_apply(u32 req_arg)
{
    u32 prev_state = (u32)RAM_U8(0x70102d91u);
    u32 req = req_arg & 0xffu;
    u8 substate = 0u;

    u8 new_state = (u8)gm_af_resolve_state_transition((u32)RAM_U8(0x70101224u),
                                                      req, &substate);
    RAM_U8(0x70102cb5u) = new_state;
    RAM_U8(0x70102d91u) = new_state;

    u32 aux_flag = gm_af_query_bit15_flag((u32)new_state);
    RAM_U8(0x70102bd1u) = (u8)aux_flag;
    u32 focus_prof = gm_af_query_focus_profile(aux_flag) & 0xffu;
    gm_af_apply_focus_profile(focus_prof, (u32)RAM_U8(0x70101224u),
                              (u32)RAM_U8(0x70101225u));

    u32 overlay_ret = 0u;
    bool mf_overlay_committed = false;

    if ((gm_af_is_locked_out() & 0xffu) == 0u) {
        gm_osd_clear_af_layer(2u);
        gm_osd_clear_af_layer(3u);

        u32 mf_assist_en = ((req == 1u || req == 3u) && substate == 3u) ? 1u : 0u;
        gm_osd_set_mf_assist_flag(mf_assist_en);

        u32 peaking_en = 0u;
        if ((req == 0u || req == 1u || req == 3u) && substate == 2u) {
            if (RAM_S8(GM1_AF_MODE_STATE_BYTE_ADDR) == 1 &&
                (gm_af_query_tracking_substate(1u) & 0xffu) != 2u) {
                peaking_en = 1u;
            }
        }
        gm_osd_set_peaking_flag(peaking_en);

        if (prev_state != (u32)RAM_U8(0x70102d91u)) {
            gm_osd_clear_af_layer(4u);
        }

        if (RAM_U8(0x70102d91u) == 2u) {
            u32 icon = gm_af_query_mf_icon_code(2u) & 0xffu;
            if (icon != 0u) {
                gm_osd_set_mf_icon(icon);
                gm_osd_update_mf_scale(0u, (u32)RAM_U8(0x70101224u),
                                       (u32)RAM_U8(0x70101225u),
                                       (u32)RAM_U8(0x70102bd2u));
                overlay_ret = 0u;
                mf_overlay_committed = true;
            }
        }
    } else {
        gm_osd_set_mf_assist_flag(0u);
        gm_osd_set_peaking_flag(0u);
    }

    if (!mf_overlay_committed) {
        overlay_ret = gm_osd_clear_mf_overlay(0u);
    }
    gm_af_finalize_transition(overlay_ret);
    RAM_U8(0x700fc960u) = 1u;
    return (u32)RAM_U8(0x70102cb5u);
}

/* Returns the effective camera operating mode, remapping mode 0x16 to 0x1d
 * when the mode-remap flag is active (Class-1 opcode 0x45 guard). */
/* @refactored GM5:0x401fdb4b GM1S:0x401fb859 GM1:0x402178ad */
u32 gm_camera_get_op_mode_effective(void)
{
    u32 op_mode = gm_camera_get_op_mode_raw();
    if (op_mode == 0x16u && RAM_S8(GM_OPMODE_REMAP_FLAG_ADDR) != 0) {
        op_mode = 0x1du;
    }
    return op_mode;
}

/* Extracts the 3-bit camera status field [21:19] on GM5/GM1S. */
/* @refactored GM5:0x401fdd8d GM1S:0x401fbaab */
u32 gm_camera_get_status_bits_19_21(void)
{
    return (RAM_U32(GM_CAM_STATUS_BITS_ADDR) >> 19) & 0x7u;
}

/* Extracts the 2-bit camera status field [19:18] on GM1. */
/* @refactored GM1:0x40217ae1 */
u32 gm1_camera_get_status_bits_18_19(void)
{
    return (RAM_U32(GM1_CAM_STATUS_BITS_ADDR) >> 18) & 0x3u;
}

/* Reads the AF mode state byte at 0x70902684 on GM1. */
/* @refactored GM1:0x402192cb */
u32 gm1_af_get_mode_state_byte(void)
{
    return (u32)RAM_U8(GM1_AF_MODE_STATE_BYTE_ADDR);
}

/* Returns 1 on GM1 when AF tracking/continuous mode is active (mapped state
 * equals 1 or 2). */
/* @refactored GM1:0x40219413 */
u32 gm1_af_is_tracking_or_active(void)
{
    u8 state = RAM_U8(GM1_AF_MODE_STATE_BYTE_ADDR);
    if (state == 0u) {
        return 0u;
    }
    u32 mapped = gm1_af_map_mode_state((u32)state);
    return (u32)(mapped == 1u || mapped == 2u);
}

/* No-op AF display-context lookup stub on GM1. */
/* @refactored GM1:0x4021c3df */
u32 gm1_af_ctx_noop_stub(u32 arg)
{
    return arg;
}

/* Queries whether the aspect-ratio preview flag is active on GM5/GM1S (Class-1
 * opcode 0x53 callee). */
/* @refactored GM5:0x4020b531 GM1S:0x40209196 */
u32 gm_aspect_query_preview_flag(void)
{
    u32 flag = (RAM_U32(GM_PREVIEW_CFG_WORD_ADDR) >> 27) & 1u;
    u8 *disp_ctx = gm_af_get_display_ctx();
    u32 ctx_mode = FIELD_U32(disp_ctx, 0x04u);

    if (ctx_mode == 2u) {
        u8 *preview_info = gm_aspect_get_preview_info(2u, disp_ctx);
        return (u32)FIELD_U16(preview_info, 0x10u);
    }

    if ((RAM_U8(GM_PREVIEW_GATE_BYTE_ADDR) & 4u) == 0u) {
        flag = 1u;
    }
    if ((gm_aspect_check_preview_active(ctx_mode, disp_ctx) & 0xffu) == 0u) {
        flag = 0u;
    }
    return flag;
}

/* GM1 variant of gm_aspect_query_preview_flag (uses fixed display context at
 * 0x700fcec4 and config bit 7 of 0x7000d635). */
/* @refactored GM1:0x40221382 */
u32 gm1_aspect_query_preview_flag(void)
{
    u32 flag = ((u32)RAM_U8(0x7000d635u)) >> 7;
    u8 *disp_ctx = U8_PTR(0x700fcec4u);
    u32 ctx_mode = RAM_U32(0x700fcec8u);

    if (ctx_mode == 2u) {
        u8 *preview_info = gm_aspect_get_preview_info(2u, disp_ctx);
        return (u32)FIELD_U16(preview_info, 0x10u);
    }

    if ((RAM_U8(0x700fd493u) & 4u) == 0u) {
        flag = 1u;
    }
    if ((gm_aspect_check_preview_active(ctx_mode, disp_ctx) & 0xffu) == 0u) {
        flag = 0u;
    }
    return flag;
}

/* Synchronizes the published AF area OSD coordinates from either the primary
 * or mirrored OSD cache on GM5/GM1S when sync is enabled and not in MF mode. */
/* @refactored GM5:0x4020c6da GM1S:0x4020a351 */
u32 gm_af_area_sync_active_pos(void)
{
    u32 state = (u32)RAM_U8(GM_AF_SYNC_ENABLE_ADDR);
    if (state == 2u) {
        state = (u32)RAM_U8(GM_AF_STATE_ACTIVE_ADDR);
        if (state != 3u) {
            if ((gm_af_use_mirror_osd_pos() & 0xffu) == 0u) {
                RAM_U16(GM_AF_PUB_POS_X_ADDR) = RAM_U16(GM_AF_CUR_OSD_X_ADDR);
                RAM_U16(GM_AF_PUB_POS_Y_ADDR) = RAM_U16(GM_AF_CUR_OSD_Y_ADDR);
            } else {
                RAM_U16(GM_AF_PUB_POS_X_ADDR) = RAM_U16(GM_AF_MIRROR_OSD_X_ADDR);
                RAM_U16(GM_AF_PUB_POS_Y_ADDR) = RAM_U16(GM_AF_MIRROR_OSD_Y_ADDR);
            }
            RAM_U8(GM_UI_DIRTY_FLAG0_ADDR) = 1u;
            return 1u;
        }
    }
    return state;
}

/* GM1 variant of gm_af_area_sync_active_pos (AF state != 2, copies directly
 * from 0x70102b88..8a to 0x701015c2..c4). */
/* @refactored GM1:0x40221e13 */
u32 gm1_af_area_sync_active_pos(void)
{
    u32 state = (u32)RAM_U8(0x70102be2u);
    if (state == 2u) {
        state = (u32)RAM_U8(0x70102d91u);
        if (state != 2u) {
            RAM_U16(0x701015c2u) = RAM_U16(0x70102b88u);
            RAM_U16(0x701015c4u) = RAM_U16(0x70102b8au);
            RAM_U8(0x700fc960u) = 1u;
            return 1u;
        }
    }
    return state;
}

/* Reads the raw magnifier display kind byte on GM5/GM1S. */
/* @refactored GM5:0x4020ce4d GM1S:0x4020aac4 */
u32 gm_magnifier_get_kind_byte(void)
{
    return (u32)RAM_U8(GM_MAG_KIND_BYTE_ADDR);
}

/* Returns the effective camera drive/capture state, overriding to 6 when the
 * override flag is nonzero. */
/* @refactored GM5:0x4020e374 GM1S:0x4020bfeb GM1:0x402239c7 */
u32 gm_camera_get_effective_drive_state(void)
{
    if (RAM_S32(GM_DRIVE_OVERRIDE_ADDR) != 0) {
        return 6u;
    }
    return RAM_U32(GM_DRIVE_STATE_ADDR);
}

/* Records the previous mode-change flag and dispatches a mode-change event
 * (Class-1 opcode 0x10 and adjustment-mode event callee). */
/* @refactored GM5:0x4020ec2a GM1S:0x4020c8a1 GM1:0x40224287 */
u32 gm_mode_post_change_event(u32 group, u32 subcode)
{
    s8 cur_flag = RAM_S8(GM_MODE_EVT_CUR_ADDR);
    RAM_S8(GM_MODE_EVT_PREV_ADDR) = cur_flag;
    u32 arg = (group == 2u || cur_flag != 0) ? (u32)RAM_U8(GM_MODE_EVT_ARG_ADDR) : 0u;
    return gm_mode_post_change_impl(group, arg, subcode) & 0xffu;
}

/* Stores the pending mode-change argument word. */
/* @refactored GM5:0x4020f798 GM1S:0x4020d40f GM1:0x40224ee5 */
u32 gm_mode_set_pending_arg(u32 arg)
{
    RAM_U32(GM_MODE_PENDING_ARG_ADDR) = arg;
    return arg;
}

/* Triggers an immediate UI overlay refresh on GM5/GM1S when the live overlay
 * is enabled and display state permits it; otherwise sets the deferred-refresh
 * flag (Class-1 opcodes 0x53, 0x71, 0x95, 0xB2). */
/* @refactored GM5:0x40210dfe GM1S:0x4020eae2 */
u32 gm_ui_refresh_if_active(void)
{
    if ((gm_ui_is_live_overlay_enabled() & 0xffu) != 0u) {
        u32 disp_code = gm_ui_query_display_state_code() & 0xffffu;
        if (RAM_S8(GM_UI_REFRESH_COND_ADDR) == 1 || disp_code == 0x1001u) {
            return gm_ui_commit_refresh(0xffu);
        }
    }
    RAM_U8(GM_UI_REFRESH_DEFERRED_ADDR) = 1u;
    return 1u;
}

/* GM1 variant of gm_ui_refresh_if_active (checks RAM byte 0x7010128d directly). */
/* @refactored GM1:0x402262dc */
u32 gm1_ui_refresh_if_active(void)
{
    if (gm1_ui_is_live_overlay_enabled() != 0u) {
        u32 disp_code = gm_ui_query_display_state_code() & 0xffffu;
        if (RAM_S8(0x7010153du) == 1 || disp_code == 0x1001u) {
            return gm_ui_commit_refresh(0xffu);
        }
    }
    RAM_U8(0x701011b4u) = 1u;
    return 1u;
}

/* Returns 1 on GM5/GM1S if rec_mode supports AF area offset adjustments
 * (evaluates 4 recording-mode predicates and checks AF submode != 0x16). */
/* @refactored GM5:0x4021502e GM1S:0x40212d4e */
u32 gm_rec_mode_supports_af_offset(u32 rec_mode)
{
    u32 mode8 = rec_mode & 0xffu;
    if ((gm_rec_mode_pred_a(mode8) & 0xffu) == 0u &&
        (gm_rec_mode_pred_b(mode8) & 0xffu) == 0u &&
        ((gm_rec_mode_pred_c(mode8) & 0xffu) == 0u || RAM_U8(GM_AF_SUBMODE_ADDR) == 0x16u) &&
        ((gm_rec_mode_pred_d(mode8) & 0xffu) == 0u || RAM_U8(GM_AF_SUBMODE_ADDR) == 0x16u)) {
        return 0u;
    }
    return 1u;
}

/* GM1 variant of gm_rec_mode_supports_af_offset (evaluates 3 predicates). */
/* @refactored GM1:0x40229a3c */
u32 gm1_rec_mode_supports_af_offset(u32 rec_mode)
{
    u32 mode8 = rec_mode & 0xffu;
    if ((gm_rec_mode_pred_a(mode8) & 0xffu) == 0u &&
        (gm_rec_mode_pred_b(mode8) & 0xffu) == 0u &&
        ((gm_rec_mode_pred_c(mode8) & 0xffu) == 0u || RAM_S8(0x70102b51u) == 0x16)) {
        return 0u;
    }
    return 1u;
}

/* Returns 1 on GM5/GM1S when the button/capture lock state is 1 or 3 (Class-1
 * opcode 0x7B guard). */
/* @refactored GM5:0x4021d9ec GM1S:0x4021b71a */
u32 gm_button_is_capture_locked(void)
{
    s16 state = RAM_S16(GM_BUTTON_LOCK_STATE_ADDR);
    return (u32)(state == 1 || state == 3);
}

/* Returns 1 if rec_mode is special recording mode 0x46. */
/* @refactored GM5:0x4021f858 GM1S:0x4021d580 GM1:0x40232d8c */
u32 gm_rec_mode_is_special_46(u32 rec_mode)
{
    return (u32)((rec_mode & 0xffu) == 0x46u);
}

/* Returns 1 on GM5/GM1S when AF override is active for rec_mode (customizable
 * rec mode, override flag == 1, and AF state != 3). */
/* @refactored GM5:0x4021faf7 GM1S:0x4021d81f */
u32 gm_rec_mode_is_af_override_active(u32 rec_mode)
{
    if ((gm_rec_mode_is_pstyle_customizable(rec_mode & 0xffu) & 0xffu) != 0u &&
        RAM_S8(GM_AF_OVERRIDE_FLAG_ADDR) == 1 &&
        RAM_S8(GM_AF_STATE_ACTIVE_ADDR) != 3) {
        return 1u;
    }
    return 0u;
}

/* GM1 variant of gm_rec_mode_is_af_override_active (AF state != 2). */
/* @refactored GM1:0x40232ec6 */
u32 gm1_rec_mode_is_af_override_active(u32 rec_mode)
{
    if ((gm_rec_mode_is_pstyle_customizable(rec_mode & 0xffu) & 0xffu) != 0u &&
        RAM_S8(0x7010152cu) == 1 &&
        RAM_S8(0x70102d91u) != 2) {
        return 1u;
    }
    return 0u;
}

/* Returns 1 on GM1 when live UI overlay mode is enabled (0x7010128d != 0). */
/* @refactored GM1:0x4023332c */
u32 gm1_ui_is_live_overlay_enabled(void)
{
    return (u32)(RAM_S8(GM1_UI_LIVE_OVERLAY_ADDR) != 0);
}

/* Dispatches a UI mode transition for mode 2 (action 9) or mode 3 (action 10)
 * if the transition is not currently blocked. */
/* @refactored GM5:0x40220a50 GM1S:0x4021e778 GM1:0x40233b82 */
u32 gm_ui_trigger_mode_transition(u32 mode)
{
    u32 action_id;
    if (mode == 2u) {
        u32 blocked = gm_ui_check_transition_blocked(2u) & 0xffu;
        if (blocked != 0u) {
            return blocked;
        }
        action_id = 9u;
    } else if (mode == 3u) {
        u32 blocked = gm_ui_check_transition_blocked(3u) & 0xffu;
        if (blocked != 0u) {
            return blocked;
        }
        action_id = 10u;
    } else {
        return mode;
    }

    u32 flag = gm_ui_query_transition_flag(0u) & 0xffu;
    return gm_ui_dispatch_transition(action_id, flag);
}

/* Returns 1 when any card/storage I/O or write-queue activity is still pending
 * relative to the baseline counter. */
/* @refactored GM5:0x4023427d GM1S:0x4023200f GM1:0x40244a0e */
u32 gm_storage_has_pending_activity(void)
{
    s32 pending_a = RAM_S32(GM_STORAGE_PENDING_A_ADDR);
    u32 base_cnt = RAM_U32(GM_STORAGE_BASE_CNT_ADDR);
    u32 card_cnt = gm_storage_query_card_busy_cnt(0u) & 0xffffu;

    if (pending_a != 0) {
        pending_a -= (s32)base_cnt;
    }
    if (card_cnt != 0u) {
        card_cnt -= base_cnt;
    }

    if (pending_a == 0 &&
        (gm_storage_query_write_queue_busy() & 0xffu) == 0u &&
        card_cnt == 0u) {
        return 0u;
    }
    return 1u;
}

/* ========================================================================== */
/* Section 7: AF Area, Overlay Coordinate Projection & Magnifier Geometry     */
/* ========================================================================== */

/* Copies an (x, y) signed 32-bit pair from in_pair to out_pair, decrementing
 * odd components by 1 so both are even. Returns 1 if either component changed. */
/* @refactored GM5:0x4020ddc4 GM1S:0x4020ba3b GM1:0x40223437 */
u32 gm_align_pair_even_down(const s32 *in_pair, s32 *out_pair)
{
    s32 x = in_pair[0];
    s32 y = in_pair[1];
    u32 adjusted = 0u;

    if (gm_srem32(x, 2) != 0) {
        x -= 1;
        adjusted = 1u;
    }
    if (gm_srem32(y, 2) != 0) {
        y -= 1;
        adjusted = 1u;
    }

    out_pair[0] = x;
    out_pair[1] = y;
    return adjusted;
}

/* Clamps the requested AF box size according to the current recording mode:
 *   rec_mode == 0x46 -> 0x10
 *   AF override active, or AF offset supported with submode == 7 -> 0x32
 *   otherwise -> base_size unchanged. */
/* @refactored GM5:0x401e6789 GM1S:0x401e439b GM1:0x40204a32 */
u32 gm_af_clamp_box_size_for_mode(u32 unused_rec_arg, u32 base_size)
{
    u8 rec_mode = RAM_U8(GM_REC_MODE_ADDR);
    u32 size = base_size;

    if (rec_mode == 0x46u) {
        size = 0x10u;
    } else if ((gm_rec_mode_is_af_override_active((u32)rec_mode) & 0xffu) != 0u ||
               ((gm_rec_mode_supports_af_offset((u32)rec_mode) & 0xffu) != 0u &&
                RAM_S8(GM_AF_SUBMODE_ADDR) == 7)) {
        size = 0x32u;
    }
    return size & 0xffffu;
}

/* Maps signed sensor-space AF coordinates (raw_x, raw_y) into 320x240 OSD
 * pixel coordinates according to aspect ratio code (0x100=4:3, 0x200=3:2,
 * 0x300=16:9, 0x400=1:1, 0x500=65:24/wide, 0x600=extra wide) on GM5/GM1S. */
/* @refactored GM5:0x401e692c GM1S:0x401e453e */
u32 gm_overlay_sensor_to_osd_pos(u32 aspect, s32 raw_x, s32 *out_pos, s32 raw_y)
{
    u32 asp = aspect & 0xffffu;
    s32 y_num;
    s32 y_den;

    if (asp == 0x0200u) {
        out_pos[0] = gm_sdiv32(raw_x * 0x140 + 0x0b3600, 0x11f0);
        y_num = raw_y * 0x0d4 + 0x059c40;
        y_den = 0x0bf8;
    } else if (asp == 0x0300u) {
        out_pos[0] = gm_sdiv32(raw_x * 0x140 + 0x0b3600, 0x11f0);
        y_num = raw_y * 0x0b4 + 0x04bb40;
        y_den = 0x0a18;
    } else if (asp == 0x0600u) {
        out_pos[0] = gm_sdiv32(raw_x * 0x140 + 0x0a0000, 0x1000);
        y_num = raw_y * 0x0a8 + 0x03f480;
        y_den = 0x0870;
    } else if (asp == 0x0500u) {
        out_pos[0] = gm_sdiv32(raw_x * 0x140 + 0x0b3600, 0x11f0);
        out_pos[1] = gm_sdiv32(raw_y * 0x0dc + 0x065040, 0x0d78);
        return 0x0d78u;
    } else {
        /* 0x0100 (4:3), 0x0400 (1:1), and fallback */
        out_pos[0] = gm_sdiv32(raw_x * 0x140 + 0x0b3600, 0x11f0);
        y_num = raw_y * 0x0f0 + 0x065040;
        y_den = 0x0d78;
    }

    out_pos[1] = gm_sdiv32(y_num, y_den);
    return (u32)y_den;
}

/* GM1 variant of gm_overlay_sensor_to_osd_pos (handles aspects 0x100..0x500;
 * lacks aspect 0x600). */
/* @refactored GM1:0x40204b94 */
u32 gm1_overlay_sensor_to_osd_pos(u32 aspect, s32 raw_x, s32 *out_pos, s32 raw_y)
{
    u32 asp = aspect & 0xffffu;
    out_pos[0] = gm_sdiv32(raw_x * 0x140 + 0x0b3600, 0x11f0);

    if (asp == 0x0200u) {
        out_pos[1] = gm_sdiv32(raw_y * 0x0d4 + 0x059c40, 0x0bf8);
        return 0x0bf8u;
    }
    if (asp == 0x0300u) {
        out_pos[1] = gm_sdiv32(raw_y * 0x0b4 + 0x04bb40, 0x0a18);
        return 0x0a18u;
    }
    if (asp == 0x0400u) {
        out_pos[1] = gm_sdiv32(raw_y * 0x0f0 + 0x065040, 0x0d78);
        return 0x0d78u;
    }
    if (asp == 0x0500u) {
        out_pos[1] = gm_sdiv32(raw_y * 0x0dc + 0x065040, 0x0d78);
        return 0x0d78u;
    }
    out_pos[1] = gm_sdiv32(raw_y * 0x0f0 + 0x065040, 0x0d78);
    return 0x0d78u;
}

/* Scales an unsigned point (dx, dy) from aspect_wh space into 320x240 OSD
 * space with aspect-specific pillarbox/letterbox margins on GM1. */
/* @refactored GM1:0x40204d6a */
u32 gm1_overlay_scale_point_with_margin(u32 aspect, u32 dx, u32 *out_pt,
                                        const u32 *aspect_wh, u32 dy)
{
    u32 asp = aspect & 0xffffu;
    u32 denom_x = aspect_wh[0];
    u32 denom_y = aspect_wh[1];

    if (asp == 0x0200u) {
        out_pt[0] = gm_udiv32(dx * 0x140u, denom_x);
        u32 y = gm_udiv32(dy * 0x0d4u, denom_y) + 0x0eu;
        out_pt[1] = y;
        return y;
    }
    if (asp == 0x0300u) {
        out_pt[0] = gm_udiv32(dx * 0x140u, denom_x);
        u32 y = gm_udiv32(dy * 0x0b4u, denom_y) + 0x1eu;
        out_pt[1] = y;
        return y;
    }
    if (asp == 0x0400u) {
        u32 x = gm_udiv32(dx * 0x0f0u, denom_x) + 0x28u;
        out_pt[0] = x;
        out_pt[1] = gm_udiv32(dy * 0x0f0u, denom_y);
        return x;
    }
    if (asp == 0x0500u) {
        out_pt[0] = gm_udiv32(dx * 0x140u, denom_x);
        u32 y = gm_udiv32(dy * 0x0dcu, denom_y);
        out_pt[1] = y;
        return y;
    }

    /* 0x0100 (4:3) and default */
    out_pt[0] = gm_udiv32(dx * 0x140u, denom_x);
    u32 y = gm_udiv32(dy * 0x0f0u, denom_y);
    out_pt[1] = y;
    return y;
}

/* Scales an unsigned size (width, height) from aspect_wh space into 320x240
 * OSD dimensions without margins on GM1. */
/* @refactored GM1:0x40204e1a */
u32 gm1_overlay_scale_size(u32 aspect, u32 width, u32 *out_wh,
                           const u32 *aspect_wh, u32 height)
{
    u32 asp = aspect & 0xffffu;
    u32 denom_x = aspect_wh[0];
    u32 denom_y = aspect_wh[1];
    u32 scale_x = 0x140u;
    u32 scale_y = 0x0f0u;

    if (asp == 0x0200u) {
        scale_y = 0x0d4u;
    } else if (asp == 0x0300u) {
        scale_y = 0x0b4u;
    } else if (asp == 0x0400u) {
        scale_x = 0x0f0u;
    } else if (asp == 0x0500u) {
        scale_y = 0x0dcu;
    }

    out_wh[0] = gm_udiv32(width * scale_x, denom_x);
    u32 h = gm_udiv32(height * scale_y, denom_y);
    out_wh[1] = h;
    return h;
}

/* Populates the active 320x240 OSD bounding box for aspect code 0x100..0x600
 * on GM5/GM1S. */
/* @refactored GM5:0x40201b3e GM1S:0x401ff82b */
u32 gm_af_get_osd_aspect_bounds(u32 aspect, gm_osd_bounds_t *out_bounds)
{
    u32 asp = aspect & 0xffffu;
    if (asp == 0x0200u) {
        out_bounds->top = 0x0e;
        out_bounds->left = 0;
        out_bounds->bottom = 0xe2;
        out_bounds->right = 0x140;
    } else if (asp == 0x0300u) {
        out_bounds->top = 0x1e;
        out_bounds->left = 0;
        out_bounds->bottom = 0xd2;
        out_bounds->right = 0x140;
    } else if (asp == 0x0400u) {
        out_bounds->top = 0;
        out_bounds->left = 0x28;
        out_bounds->bottom = 0xf0;
        out_bounds->right = 0x118;
    } else if (asp == 0x0600u) {
        out_bounds->top = 0x24;
        out_bounds->left = 0;
        out_bounds->bottom = 0xcc;
        out_bounds->right = 0x140;
    } else if (asp == 0x0500u) {
        out_bounds->top = 10;
        out_bounds->left = 0;
        out_bounds->bottom = 0xe6;
        out_bounds->right = 0x140;
    } else {
        out_bounds->top = 0;
        out_bounds->left = 0;
        out_bounds->bottom = 0xf0;
        out_bounds->right = 0x140;
    }
    return (u32)out_bounds->bottom;
}

/* GM1 variant of gm_af_get_osd_aspect_bounds (aspects 0x200..0x400 + default). */
/* @refactored GM1:0x4021aa5f */
u32 gm1_af_get_osd_aspect_bounds(u32 aspect, gm_osd_bounds_t *out_bounds)
{
    u32 asp = aspect & 0xffffu;
    if (asp == 0x0200u) {
        out_bounds->top = 0x0e;
        out_bounds->left = 0;
        out_bounds->bottom = 0xe2;
        out_bounds->right = 0x140;
    } else if (asp == 0x0300u) {
        out_bounds->top = 0x1e;
        out_bounds->left = 0;
        out_bounds->bottom = 0xd2;
        out_bounds->right = 0x140;
    } else if (asp == 0x0400u) {
        out_bounds->top = 0;
        out_bounds->left = 0x28;
        out_bounds->bottom = 0xf0;
        out_bounds->right = 0x118;
    } else {
        out_bounds->top = 0;
        out_bounds->left = 0;
        out_bounds->bottom = 0xf0;
        out_bounds->right = 0x140;
    }
    return (u32)out_bounds->bottom;
}

/* Clamps an OSD center coordinate pair in_out_pos[0..1] into bounds inset by
 * box_size / 2 on all four sides. */
/* @refactored GM5:0x40201bc7 GM1S:0x401ff8b4 GM1:0x4021aab8 */
u32 gm_af_clamp_pos_to_inset_bounds(u32 box_size, s32 *in_out_pos,
                                    const gm_osd_bounds_t *bounds)
{
    s32 half = (s32)box_size >> 1;
    s32 min_x = bounds->left + half;
    s32 max_x = bounds->right - half;
    s32 min_y = bounds->top + half;
    s32 max_y = bounds->bottom - half;

    if (in_out_pos[0] <= min_x) {
        in_out_pos[0] = min_x;
    }
    if (in_out_pos[0] >= max_x) {
        in_out_pos[0] = max_x;
    }
    if (in_out_pos[1] <= min_y) {
        in_out_pos[1] = min_y;
    }
    if (in_out_pos[1] >= max_y) {
        in_out_pos[1] = max_y;
    }
    return (u32)max_y;
}

/* Resolves the active signed AF target center coordinate (out_pos[0..1]) on
 * GM5/GM1S, accounting for MF/lockout, axis-only tracking, special mode 0x46,
 * dual-mode override, and drive mode 9. */
/* @refactored GM5:0x402011f8 GM1S:0x401feee5 */
u32 gm_af_get_target_center(s32 *out_pos)
{
    out_pos[0] = (s32)RAM_S16(GM_AF_NVM_POS_X_ADDR);
    out_pos[1] = (s32)RAM_S16(GM_AF_NVM_POS_Y_ADDR);

    if (RAM_S8(GM_AF_STATE_ACTIVE_ADDR) == 3 || RAM_S8(GM_AF_LOCK_FLAG_ADDR) != 0) {
        out_pos[0] = 0;
        out_pos[1] = 0;
        return 0u;
    }

    u32 rec_mode = (u32)RAM_U8(GM_REC_MODE_ADDR);
    if ((gm_rec_mode_supports_af_offset(rec_mode) & 0xffu) != 0u &&
        RAM_S8(GM_AF_SUBMODE_ADDR) == 7) {
        if (RAM_S8(GM_AF_AXIS_SEL_ADDR) == 1) {
            out_pos[0] = (s32)RAM_S16(GM_AF_AXIS_POS_X_ADDR);
            out_pos[1] = 0;
            return 0u;
        }
        out_pos[0] = 0;
        out_pos[1] = (s32)(u16)RAM_S16(GM_AF_AXIS_POS_Y_ADDR);
        return (u32)out_pos[1];
    }

    if ((gm_rec_mode_is_special_46(rec_mode) & 0xffu) == 0u &&
        RAM_S8(GM_AF_DUAL_MODE_FLAG_ADDR) != 1 &&
        (gm_rec_mode_is_af_override_active(rec_mode) & 0xffu) == 0u) {
        u8 drive = RAM_U8(GM_REC_DRIVE_MODE_ADDR);
        if (drive != 9u) {
            return (u32)drive;
        }
        out_pos[0] = 0;
        out_pos[1] = 0;
        return 0u;
    }

    out_pos[0] = (s32)RAM_S16(GM_AF_ALT_POS_X_ADDR);
    out_pos[1] = (s32)(u16)RAM_S16(GM_AF_ALT_POS_Y_ADDR);
    return (u32)out_pos[1];
}

/* GM1 variant of gm_af_get_target_center (MF state == 2, GM1 RAM addresses). */
/* @refactored GM1:0x4021a2ca */
u32 gm1_af_get_target_center(s32 *out_pos)
{
    out_pos[0] = (s32)RAM_S16(0x7000d5e4u);
    out_pos[1] = (s32)RAM_S16(0x7000d5e6u);

    if (RAM_S8(0x70102b1du) != 0 || RAM_S8(0x70102d91u) == 2) {
        out_pos[0] = 0;
        out_pos[1] = 0;
        return 0u;
    }

    u32 rec_mode = (u32)RAM_U8(0x70101224u);
    if ((gm1_rec_mode_supports_af_offset(rec_mode) & 0xffu) != 0u &&
        RAM_S8(0x70102b51u) == 7) {
        if (RAM_S8(0x70102becu) == 1) {
            out_pos[0] = (s32)RAM_S16(0x70102be8u);
            out_pos[1] = 0;
            return 0u;
        }
        out_pos[0] = 0;
        out_pos[1] = (s32)(u16)RAM_S16(0x70102beau);
        return (u32)out_pos[1];
    }

    if ((gm_rec_mode_is_special_46(rec_mode) & 0xffu) == 0u &&
        RAM_S8(0x701014f2u) != 1 &&
        (gm1_rec_mode_is_af_override_active(rec_mode) & 0xffu) == 0u) {
        u8 drive = RAM_U8(0x7010124cu);
        if (drive != 9u) {
            return (u32)drive;
        }
        out_pos[0] = 0;
        out_pos[1] = 0;
        return 0u;
    }

    out_pos[0] = (s32)RAM_S16(0x70104950u);
    out_pos[1] = (s32)(u16)RAM_S16(0x70104952u);
    return (u32)out_pos[1];
}

/* Projects the current raw AF center to 320x240 OSD space and clamps it inside
 * the inset aspect bounds for the active AF box size.
 * GM1S: raw=0x701aec96..98, box_w=0x701aec92;
 * GM1:  raw=0x70102b90..92, box_w=0x70102b8c. */
/* @refactored GM5:0x402012e4 GM1S:0x401fefd1 GM1:0x4021a3b6 */
u32 gm_af_compute_clamped_osd_pos(u32 aspect, s32 *out_pos)
{
    gm_osd_bounds_t bounds;
    u32 asp = aspect & 0xffffu;
    gm_overlay_sensor_to_osd_pos(asp, (s32)RAM_S16(GM_AF_CUR_RAW_X_ADDR),
                                 out_pos, (s32)RAM_S16(GM_AF_CUR_RAW_Y_ADDR));
    gm_af_get_osd_aspect_bounds(asp, &bounds);
    return gm_af_clamp_pos_to_inset_bounds((u32)RAM_U16(GM_AF_CUR_BOX_W_ADDR),
                                           out_pos, &bounds);
}

/* Returns the effective AF box size on GM5/GM1S, defaulting to 0x32 when
 * locked out, in MF mode (3), or in drive mode 9. */
/* @refactored GM5:0x40201416 GM1S:0x401ff103 */
u32 gm_af_get_effective_box_size(void)
{
    if (RAM_S8(GM_AF_STATE_ACTIVE_ADDR) == 3 || RAM_S8(GM_AF_LOCK_FLAG_ADDR) != 0) {
        return 0x32u;
    }

    u16 base_size;
    if (RAM_S8(GM_AF_DUAL_MODE_FLAG_ADDR) == 1) {
        base_size = RAM_U16(GM_AF_NVM_SIZE_ALT_ADDR);
    } else {
        if (RAM_S8(GM_REC_DRIVE_MODE_ADDR) == 9) {
            return 0x32u;
        }
        base_size = RAM_U16(GM_AF_NVM_SIZE_STD_ADDR);
    }
    return gm_af_clamp_box_size_for_mode((u32)RAM_U8(GM_REC_MODE_ADDR),
                                         (u32)base_size) & 0xffffu;
}

/* GM1 variant of gm_af_get_effective_box_size (MF state == 2). */
/* @refactored GM1:0x4021a4ce */
u32 gm1_af_get_effective_box_size(void)
{
    if (RAM_S8(0x70102b1du) != 0 || RAM_S8(0x70102d91u) == 2) {
        return 0x32u;
    }

    u16 base_size;
    if (RAM_S8(0x701014f2u) == 1) {
        base_size = RAM_U16(0x7000d5e8u);
    } else {
        if (RAM_S8(0x7010124cu) == 9) {
            return 0x32u;
        }
        base_size = RAM_U16(0x7000d5e0u);
    }
    return gm_af_clamp_box_size_for_mode((u32)RAM_U8(0x70101224u),
                                         (u32)base_size) & 0xffffu;
}

/* Mirrors the active AF box dimensions into the secondary cache on GM5/GM1S. */
/* @refactored GM5:0x402014a6 GM1S:0x401ff193 */
u32 gm_af_mirror_active_box_size(void)
{
    u16 w = RAM_U16(GM_AF_CUR_BOX_W_ADDR);
    u16 h = RAM_U16(GM_AF_CUR_BOX_H_ADDR);
    RAM_U16(GM_AF_MIRROR_BOX_W_ADDR) = w;
    RAM_U16(GM_AF_MIRROR_BOX_H_ADDR) = h;
    return (u32)h;
}

/* Recalculates raw AF center, effective AF box size, and clamped OSD position,
 * updating both primary and mirrored caches, syncing active AF position, and
 * marking UI dirty on GM5/GM1S (Class-1 opcode 0x57 callee). */
/* @refactored GM5:0x40201c04 GM1S:0x401ff8f1 */
u32 gm_af_recalc_and_publish(void)
{
    s32 raw_pos[2] = {0, 0};
    s32 osd_pos[2] = {0, 0};

    gm_af_get_target_center(raw_pos);
    RAM_U16(GM_AF_CUR_RAW_X_ADDR) = (u16)raw_pos[0];
    RAM_U16(GM_AF_CUR_RAW_Y_ADDR) = (u16)raw_pos[1];

    u16 box_sz = (u16)gm_af_get_effective_box_size();
    RAM_U16(GM_AF_MIRROR_BOX_W_ADDR) = box_sz;
    RAM_U16(GM_AF_MIRROR_BOX_H_ADDR) = box_sz;
    RAM_U16(GM_AF_CUR_BOX_W_ADDR) = box_sz;
    RAM_U16(GM_AF_CUR_BOX_H_ADDR) = box_sz;

    gm_af_compute_clamped_osd_pos((u32)RAM_U16(GM_AF_ASPECT_CODE_ADDR), osd_pos);
    RAM_U16(GM_AF_MIRROR_OSD_X_ADDR) = (u16)osd_pos[0];
    RAM_U16(GM_AF_MIRROR_OSD_Y_ADDR) = (u16)osd_pos[1];
    RAM_U16(GM_AF_CUR_OSD_X_ADDR) = (u16)osd_pos[0];
    RAM_U16(GM_AF_CUR_OSD_Y_ADDR) = (u16)osd_pos[1];

    gm_af_area_sync_active_pos();
    return gm_ui_mark_publish_dirty_wrapper();
}

/* GM1 variant of gm_af_recalc_and_publish (single cache pair). */
/* @refactored GM1:0x4021aaf5 */
u32 gm1_af_recalc_and_publish(void)
{
    s32 raw_pos[2] = {0, 0};
    s32 osd_pos[2] = {0, 0};

    gm1_af_get_target_center(raw_pos);
    RAM_U16(0x70102b90u) = (u16)raw_pos[0];
    RAM_U16(0x70102b92u) = (u16)raw_pos[1];

    u16 box_sz = (u16)gm1_af_get_effective_box_size();
    RAM_U16(0x70102b8cu) = box_sz;
    RAM_U16(0x70102b8eu) = box_sz;

    gm_af_compute_clamped_osd_pos((u32)RAM_U16(0x701014ecu), osd_pos);
    RAM_U16(0x70102b88u) = (u16)osd_pos[0];
    RAM_U16(0x70102b8au) = (u16)osd_pos[1];

    gm1_af_area_sync_active_pos();
    return gm1_ui_mark_dirty_thunk();
}

/* Clamps a magnifier center coordinate pair against the symmetric sensor
 * bounds returned by gm_sensor_compute_symmetric_offset_pair on GM1. */
/* @refactored GM1:0x4021aa15 */
u32 gm1_magnifier_clamp_pos_to_sensor(u32 zoom_x10, u32 aspect, s32 *in_out_pos)
{
    s16 min_xy[2] = {0, 0};
    s16 max_xy[2] = {0, 0};

    gm_sensor_compute_symmetric_offset_pair(aspect & 0xffffu, zoom_x10 & 0xffffu,
                                            min_xy, max_xy);

    if (in_out_pos[0] <= (s32)min_xy[0]) {
        in_out_pos[0] = (s32)min_xy[0];
    }
    if (in_out_pos[0] >= (s32)max_xy[0]) {
        in_out_pos[0] = (s32)max_xy[0];
    }
    if (in_out_pos[1] <= (s32)min_xy[1]) {
        in_out_pos[1] = (s32)min_xy[1];
    }
    if (in_out_pos[1] >= (s32)max_xy[1]) {
        in_out_pos[1] = (s32)max_xy[1];
    }
    return (u32)(s32)max_xy[1];
}

/* Retrieves the active magnifier center position (NVM vs live display-ctx),
 * zeroes it if tracking or AF-lockout is active, and clamps it to sensor bounds
 * on GM5/GM1S. */
/* @refactored GM5:0x4020167c GM1S:0x401ff369 */
u32 gm_magnifier_get_clamped_pos(u32 unused_aspect, s32 *out_pos)
{
    u8 *disp_ctx = gm_af_get_display_ctx();
    if (disp_ctx[0x30] == 0u) {
        out_pos[0] = (s32)RAM_S16(GM_MAG_NVM_POS_X_ADDR);
        out_pos[1] = (s32)(u16)RAM_S16(GM_MAG_NVM_POS_Y_ADDR);
    } else {
        out_pos[0] = RAM_S32(GM_MAG_LIVE_POS_X_ADDR);
        out_pos[1] = RAM_S32(GM_MAG_LIVE_POS_Y_ADDR);
    }

    if ((gm_af_is_tracking_or_active() & 0xffu) != 0u ||
        RAM_S8(GM_AF_LOCK_FLAG_ADDR) != 0) {
        out_pos[0] = 0;
        out_pos[1] = 0;
    }
    return gm_magnifier_clamp_pos_to_sensor((u32)RAM_U16(GM_MAG_ZOOM_ADDR),
                                            (u32)RAM_U16(GM_AF_ASPECT_CODE_ADDR),
                                            out_pos);
}

/* GM1 variant of gm_magnifier_get_clamped_pos (checks lockout flag before
 * gm1_af_is_tracking_or_active). */
/* @refactored GM1:0x4021a674 */
u32 gm1_magnifier_get_clamped_pos(u32 unused_aspect, s32 *out_pos)
{
    u8 *disp_ctx = gm_af_get_display_ctx();
    if (disp_ctx[0x30] == 0u) {
        out_pos[0] = (s32)RAM_S16(0x7000d5f2u);
        out_pos[1] = (s32)RAM_S16(0x7000d5f4u);
    } else {
        out_pos[0] = RAM_S32(0x700fcebcu);
        out_pos[1] = RAM_S32(0x700fcec0u);
    }

    if (RAM_S8(0x70102b1du) != 0 || (gm1_af_is_tracking_or_active() & 0xffu) != 0u) {
        out_pos[0] = 0;
        out_pos[1] = 0;
    }
    return gm1_magnifier_clamp_pos_to_sensor((u32)RAM_U16(0x70102ba2u),
                                             (u32)RAM_U16(0x701014ecu),
                                             out_pos);
}

/* Returns the stored magnifier zoom factor (x10), clamping values > 599 to 600
 * when the 6x zoom cap flag is set. */
/* @refactored GM5:0x402017b5 GM1S:0x401ff4a2 GM1:0x4021a779 */
u32 gm_magnifier_get_clamped_zoom(void)
{
    u32 zoom = (u32)RAM_U16(GM_MAG_NVM_ZOOM_ADDR);
    if (RAM_S8(GM_MAG_ZOOM_CAP_FLAG_ADDR) == 1 && zoom > 599u) {
        zoom = 600u;
    }
    return zoom;
}

/* Returns 1 when magnifier box sizing should be zeroed (either live UI overlay
 * is active or AF tracking is active). */
/* @refactored GM5:0x402017e9 GM1S:0x401ff4d6 GM1:0x4021a7ad */
u32 gm_magnifier_is_override_disabled(void)
{
    if ((gm_ui_is_live_overlay_enabled() & 0xffu) == 0u &&
        (gm_af_is_tracking_or_active() & 0xffu) == 0u) {
        return 0u;
    }
    return 1u;
}

/* Projects a sensor-space point in_pt[0..1] into 320x240 OSD space after
 * subtracting the centered crop half-offset (base_wh - aspect_wh) / 2. */
/* @refactored GM5:0x40202337 GM1S:0x40200024 GM1:0x4021b0d3 */
u32 gm_overlay_project_centered_point(u32 aspect, const u32 *aspect_wh,
                                      u32 *out_pt, const s32 *in_pt,
                                      const u32 *base_wh)
{
    u32 tmp_pt[2] = {0u, 0u};
    u32 half_dx = (u32)((s32)base_wh[0] - (s32)aspect_wh[0]) >> 1;
    u32 half_dy = (u32)((s32)base_wh[1] - (s32)aspect_wh[1]) >> 1;

    gm_overlay_scale_point_with_margin(aspect & 0xffffu,
                                       in_pt[0] - (s32)half_dx, tmp_pt, aspect_wh,
                                       in_pt[1] - (s32)half_dy, half_dx, half_dy);
    out_pt[0] = tmp_pt[0];
    out_pt[1] = tmp_pt[1];
    return tmp_pt[1];
}

/* Projects a sensor-space dimension pair in_wh[0..1] into 320x240 OSD size. */
/* @refactored GM5:0x40202375 GM1S:0x40200062 GM1:0x4021b111 */
u32 gm_overlay_project_size(u32 aspect, const u32 *aspect_wh,
                            u32 *out_wh, const u32 *in_wh)
{
    return gm_overlay_scale_size(aspect & 0xffffu, in_wh[0], out_wh, aspect_wh, in_wh[1]);
}

/* Queries the 4 pairs of crop/aspect/zoom metrics from Program-2 (5-arg
 * 0x7bd53243 on GM5 / 0x7bd51e0f on GM1S) and splits them into out_ref_wh,
 * out_zoom_wh, out_aspect_wh, and out_base_wh. */
/* @refactored GM5:0x40202389 GM1S:0x40200076 */
u32 gm_sensor_query_crop_metrics(u32 mode, u32 scale_x10, u32 *out_ref_wh,
                                 u32 *out_zoom_wh, u32 aspect_param,
                                 u32 *out_aspect_wh, u32 *out_base_wh)
{
    if (out_ref_wh == NULL || out_aspect_wh == NULL || out_base_wh == NULL) {
        return 0u;
    }

    u32 norm_mode = 0u;
    if (mode == 1u) {
        norm_mode = 1u;
    } else if (mode == 2u) {
        norm_mode = 2u;
    }

    s8 flag_byte = (norm_mode == 1u) ? RAM_S8(GM_MAG_CROP_MODE1_FLAG_ADDR)
                                     : RAM_S8(GM_MAG_CROP_MODE0_FLAG_ADDR);
    u32 flag_mode = (flag_byte != 0) ? 2u : 1u;

    u32 metrics[8] = {0u};
    gm_sensor_compute_crop_metrics_5arg(norm_mode, scale_x10 & 0xffffu,
                                        metrics, aspect_param & 0xffffu, flag_mode);

    out_base_wh[0] = metrics[0];
    out_base_wh[1] = metrics[1];
    out_aspect_wh[0] = metrics[2];
    out_aspect_wh[1] = metrics[3];
    out_ref_wh[0] = metrics[4];
    out_ref_wh[1] = metrics[5];
    out_zoom_wh[0] = metrics[6];
    out_zoom_wh[1] = metrics[7];
    return metrics[0];
}

/* GM1 variant of gm_sensor_query_crop_metrics (4-arg 0x7bd4eab0, no flag_mode). */
/* @refactored GM1:0x4021b125 */
u32 gm1_sensor_query_crop_metrics(u32 mode, u32 scale_x10, u32 *out_ref_wh,
                                  u32 *out_zoom_wh, u32 aspect_param,
                                  u32 *out_aspect_wh, u32 *out_base_wh)
{
    if (out_ref_wh == NULL || out_aspect_wh == NULL || out_base_wh == NULL) {
        return 0u;
    }

    u32 norm_mode = 0u;
    if (mode == 1u || mode == 2u) {
        norm_mode = mode;
    }

    u32 metrics[8] = {0u};
    gm1_sensor_compute_crop_metrics_4arg(norm_mode, scale_x10 & 0xffffu,
                                         metrics, aspect_param & 0xffffu);

    out_base_wh[0] = metrics[0];
    out_base_wh[1] = metrics[1];
    out_aspect_wh[0] = metrics[2];
    out_aspect_wh[1] = metrics[3];
    out_ref_wh[0] = metrics[4];
    out_ref_wh[1] = metrics[5];
    out_zoom_wh[0] = metrics[6];
    out_zoom_wh[1] = metrics[7];
    return metrics[0];
}

/* Computes the even-aligned OSD magnifier box size (out_wh[0..1]) for the
 * active zoom level on GM5/GM1S (with inlined even-down alignment). */
/* @refactored GM5:0x40201807 GM1S:0x401ff4f4 */
u32 gm_magnifier_compute_box_size(u32 unused_zoom, s32 *out_wh)
{
    u32 ref_wh[2] = {0u, 0u};
    u32 zoom_wh[2] = {0u, 0u};
    u32 aspect_wh[2] = {0u, 0u};
    u32 base_wh[2] = {0u, 0u};

    out_wh[0] = 0x32;
    out_wh[1] = 0x32;

    u32 crop_mode = (u32)(RAM_S8(GM_MAG_CROP_SRC_SEL_ADDR) != 0);
    gm_sensor_query_crop_metrics(crop_mode, (u32)RAM_U16(GM_MAG_ZOOM_ADDR),
                                 ref_wh, zoom_wh, 0x100u, aspect_wh, base_wh);
    gm_overlay_project_size(0x100u, aspect_wh, (u32 *)out_wh, ref_wh);

    if ((gm_magnifier_is_override_disabled() & 0xffu) != 0u) {
        out_wh[0] = 0;
        out_wh[1] = 0;
    }

    s32 w = out_wh[0];
    s32 h = out_wh[1];
    if (gm_srem32(w, 2) != 0) {
        w -= 1;
    }
    if (gm_srem32(h, 2) != 0) {
        h -= 1;
    }
    out_wh[0] = w;
    out_wh[1] = h;
    return (u32)h;
}

/* GM1 variant of gm_magnifier_compute_box_size (delegates even-down alignment
 * to gm_align_pair_even_down). */
/* @refactored GM1:0x4021a7cb */
u32 gm1_magnifier_compute_box_size(u32 unused_zoom, u32 unused_cap, s32 *out_wh)
{
    u32 ref_wh[2] = {0u, 0u};
    u32 zoom_wh[2] = {0u, 0u};
    u32 aspect_wh[2] = {0u, 0u};
    u32 base_wh[2] = {0u, 0u};
    s32 aligned[2] = {0, 0};

    out_wh[0] = 0x32;
    out_wh[1] = 0x32;

    u32 crop_mode = (u32)(RAM_S8(0x701011e0u) != 0);
    gm1_sensor_query_crop_metrics(crop_mode, (u32)RAM_U16(0x70102ba2u),
                                  ref_wh, zoom_wh, 0x100u, aspect_wh, base_wh);
    gm_overlay_project_size(0x100u, aspect_wh, (u32 *)out_wh, ref_wh);

    if ((gm_magnifier_is_override_disabled() & 0xffu) != 0u) {
        out_wh[0] = 0;
        out_wh[1] = 0;
    }

    gm_align_pair_even_down(out_wh, aligned);
    out_wh[0] = aligned[0];
    out_wh[1] = aligned[1];
    return (u32)aligned[1];
}

/* Maps raw magnifier kind byte to display-window mode on GM5/GM1S:
 *   1 -> 3, 2 -> 1, 3 -> 2, otherwise 0. */
/* @refactored GM5:0x40222cad GM1S:0x402209d5 */
u32 gm_magnifier_map_display_kind(u32 unused_d0, u32 raw_kind)
{
    u32 kind = raw_kind & 0xffu;
    if (kind == 1u) {
        return 3u;
    }
    if (kind == 2u) {
        return 1u;
    }
    if (kind == 3u) {
        return 2u;
    }
    return 0u;
}

/* Writes the hardware magnifier overlay box size (width, height). */
/* @refactored GM5:0x4022cb25 GM1S:0x4022a825 GM1:0x4023e437 */
u32 gm_magnifier_set_box_size(u32 width, u32 height)
{
    RAM_U16(GM_MAG_HW_BOX_SIZE_W_ADDR) = (u16)width;
    RAM_U16(GM_MAG_HW_BOX_SIZE_H_ADDR) = (u16)height;
    return width;
}

/* Writes the hardware magnifier overlay box origin (x, y). */
/* @refactored GM5:0x4022cb34 GM1S:0x4022a834 GM1:0x4023e446 */
u32 gm_magnifier_set_box_origin(u32 x, u32 y)
{
    RAM_U16(GM_MAG_HW_BOX_ORIGIN_X_ADDR) = (u16)x;
    RAM_U16(GM_MAG_HW_BOX_ORIGIN_Y_ADDR) = (u16)y;
    return x;
}

/* Full two-pass magnifier & PIP overlay geometry solver on GM5/GM1S:
 * Pass 1 computes main-view magnifier box size, clamped sensor center,
 * projected OSD bounds, and edge-clamped OSD origin (0x701ad9ba..c0).
 * Pass 2 resolves the PIP / secondary magnifier box size & origin (handling
 * split-PIP mode == 2), writes hardware box registers (4022cb25 / 4022cb34),
 * and snapshots the 8-word geometry block when AF state == 3. */
/* @refactored GM5:0x40201c6e GM1S:0x401ff95b */
u32 gm_magnifier_recalc_geometry(void)
{
    s32 main_box_wh[2] = {0, 0};
    s32 mag_pos[2] = {0, 0};
    u16 src_pos[2] = {0u, 0u};
    gm_scaled_window_result_t win1 = {0};

    u16 clamped_zoom = (u16)gm_magnifier_get_clamped_zoom();
    RAM_U16(GM_MAG_ZOOM_ADDR) = clamped_zoom;

    gm_magnifier_compute_box_size((u32)clamped_zoom, main_box_wh);
    RAM_U16(GM_MAG_OSD_SIZE_W_ADDR) = (u16)main_box_wh[0];
    RAM_U16(GM_MAG_OSD_SIZE_H_ADDR) = (u16)main_box_wh[1];

    u32 aspect = (u32)RAM_U16(GM_AF_ASPECT_CODE_ADDR);
    gm_magnifier_get_clamped_pos(aspect, mag_pos);
    RAM_U16(GM_MAG_POS_X_ADDR) = (u16)mag_pos[0];
    RAM_U16(GM_MAG_POS_Y_ADDR) = (u16)mag_pos[1];

    src_pos[0] = RAM_U16(GM_MAG_POS_X_ADDR);
    src_pos[1] = RAM_U16(GM_MAG_POS_Y_ADDR);
    gm_sensor_compute_scaled_window(aspect, (u32)RAM_U16(GM_MAG_ZOOM_ADDR),
                                    src_pos, &win1, 3u);

    u32 ref_wh[2] = {0u, 0u};
    u32 zoom_wh[2] = {0u, 0u};
    u32 aspect_wh[2] = {0u, 0u};
    u32 base_wh[2] = {0u, 0u};
    s32 proj_box_wh[2] = {0, 0};
    s32 exp_min[2];
    s32 exp_max[2];
    s32 osd_center[2] = {0, 0};
    s32 osd_raw_min[2] = {0, 0};
    s32 osd_raw_max[2] = {0, 0};
    s32 osd_exp_min[2] = {0, 0};
    s32 osd_exp_max[2] = {0, 0};

    u32 crop_mode = (RAM_S8(GM_MAG_CROP_SRC_SEL_ADDR) == 0) ? 0u : 1u;
    const s32 *box_min = (crop_mode == 0u) ? win1.box0_min : win1.box1_min;
    const s32 *box_max = (crop_mode == 0u) ? win1.box0_max : win1.box1_max;
    const s32 *center_pt = (crop_mode == 0u) ? win1.center0 : win1.center1;

    gm_sensor_query_crop_metrics(crop_mode, (u32)win1.scale,
                                 ref_wh, zoom_wh, 0x100u, aspect_wh, base_wh);
    gm_overlay_project_size(0x100u, aspect_wh, (u32 *)proj_box_wh, ref_wh);

    exp_min[0] = box_min[0] - (s32)(ref_wh[0] >> 1);
    exp_min[1] = box_min[1] - (s32)(ref_wh[1] >> 1);
    exp_max[0] = box_max[0] + (s32)(ref_wh[0] >> 1);
    exp_max[1] = box_max[1] + (s32)(ref_wh[1] >> 1);

    gm_sensor_query_crop_metrics(crop_mode, (u32)win1.scale,
                                 ref_wh, zoom_wh, aspect, aspect_wh, base_wh);
    gm_overlay_project_centered_point(aspect, aspect_wh, (u32 *)osd_center, center_pt, base_wh);
    gm_overlay_project_centered_point(aspect, aspect_wh, (u32 *)osd_raw_min, box_min, base_wh);
    gm_overlay_project_centered_point(aspect, aspect_wh, (u32 *)osd_raw_max, box_max, base_wh);
    gm_overlay_project_centered_point(aspect, aspect_wh, (u32 *)osd_exp_min, exp_min, base_wh);
    gm_overlay_project_centered_point(aspect, aspect_wh, (u32 *)osd_exp_max, exp_max, base_wh);

    RAM_S32(GM_MAG_CLAMP_MIN_X_ADDR) = osd_raw_min[0];
    RAM_S32(GM_MAG_CLAMP_MIN_Y_ADDR) = osd_raw_min[1];
    RAM_S32(GM_MAG_CLAMP_MAX_X_ADDR) = osd_raw_max[0];
    RAM_S32(GM_MAG_CLAMP_MAX_Y_ADDR) = osd_raw_max[1];

    s32 aligned_wh[2] = {0, 0};
    gm_align_pair_even_down(proj_box_wh, aligned_wh);

    s32 half_w = gm_sdiv32(aligned_wh[0], 2);
    s32 half_h = gm_sdiv32(aligned_wh[1], 2);
    s32 clamp_min_x = osd_exp_min[0] + half_w;
    s32 clamp_min_y = osd_exp_min[1] + half_h;
    s32 clamp_max_x = osd_exp_max[0] - half_w;
    s32 clamp_max_y = osd_exp_max[1] - half_h;

    RAM_S32(GM_MAG_CLAMP_MIN_X_ADDR) = clamp_min_x;
    RAM_S32(GM_MAG_CLAMP_MIN_Y_ADDR) = clamp_min_y;
    RAM_S32(GM_MAG_CLAMP_MAX_X_ADDR) = clamp_max_x;
    RAM_S32(GM_MAG_CLAMP_MAX_Y_ADDR) = clamp_max_y;

    s32 main_x = osd_center[0];
    s32 main_y = osd_center[1];
    if ((win1.edge_flags & 1u) == 0u) {
        main_x = clamp_min_x;
    }
    if ((win1.edge_flags & 2u) == 0u) {
        main_x = clamp_max_x;
    }
    if ((win1.edge_flags & 4u) == 0u) {
        main_y = clamp_min_y;
    }
    if ((win1.edge_flags & 8u) == 0u) {
        main_y = clamp_max_y;
    }
    RAM_U16(GM_MAG_OSD_ORIGIN_X_ADDR) = (u16)main_x;
    RAM_U16(GM_MAG_OSD_ORIGIN_Y_ADDR) = (u16)main_y;

    /* Pass 2: PIP / hardware magnifier overlay box dimensions & origin */
    u32 pip_ref_wh[2] = {0u, 0u};
    u32 pip_zoom_wh[2] = {0u, 0u};
    u32 pip_aspect_wh[2] = {0u, 0u};
    u32 pip_base_wh[2] = {0u, 0u};
    s32 pip_box_wh[2] = {0, 0};
    s32 pip_aligned_wh[2] = {0, 0};

    gm_sensor_query_crop_metrics(2u, (u32)RAM_U16(GM_MAG_ZOOM_ADDR),
                                 pip_ref_wh, pip_zoom_wh, 0x100u,
                                 pip_aspect_wh, pip_base_wh);
    gm_overlay_project_size(0x100u, pip_aspect_wh, (u32 *)pip_box_wh, pip_ref_wh);
    if ((gm_magnifier_is_override_disabled() & 0xffu) != 0u) {
        pip_box_wh[0] = 0;
        pip_box_wh[1] = 0;
    }
    gm_align_pair_even_down(pip_box_wh, pip_aligned_wh);
    gm_magnifier_set_box_size((u32)pip_aligned_wh[0] & 0xffffu,
                              (u32)pip_aligned_wh[1] & 0xffffu);

    u16 pip_src_pos[2];
    pip_src_pos[0] = RAM_U16(GM_MAG_POS_X_ADDR);
    pip_src_pos[1] = RAM_U16(GM_MAG_POS_Y_ADDR);
    u32 mag_kind = gm_magnifier_map_display_kind(0u, gm_magnifier_get_kind_byte() & 0xffu);

    gm_scaled_window_result_t win2 = {0};
    gm_sensor_compute_scaled_window(aspect, (u32)RAM_U16(GM_MAG_ZOOM_ADDR),
                                    pip_src_pos, &win2, mag_kind);

    s32 pip_exp_min[2];
    s32 pip_exp_max[2];
    if (win2.mode == 2) {
        gm_sensor_query_crop_metrics(2u, (u32)win2.scale,
                                     pip_ref_wh, pip_zoom_wh, aspect,
                                     pip_aspect_wh, pip_base_wh);
        gm_overlay_project_size(aspect, pip_aspect_wh, (u32 *)pip_box_wh, pip_zoom_wh);
        pip_exp_min[0] = win2.pip_min[0] - (s32)(pip_zoom_wh[0] >> 1);
        pip_exp_min[1] = win2.pip_min[1] - (s32)(pip_zoom_wh[1] >> 1);
        pip_exp_max[0] = win2.pip_max[0] + (s32)(pip_zoom_wh[0] >> 1);
        pip_exp_max[1] = win2.pip_max[1] + (s32)(pip_zoom_wh[1] >> 1);
    } else {
        gm_sensor_query_crop_metrics(2u, (u32)win2.scale,
                                     pip_ref_wh, pip_zoom_wh, 0x100u,
                                     pip_aspect_wh, pip_base_wh);
        gm_overlay_project_size(0x100u, pip_aspect_wh, (u32 *)pip_box_wh, pip_ref_wh);
        pip_exp_min[0] = win2.pip_min[0] - (s32)(pip_ref_wh[0] >> 1);
        pip_exp_min[1] = win2.pip_min[1] - (s32)(pip_ref_wh[1] >> 1);
        pip_exp_max[0] = win2.pip_max[0] + (s32)(pip_ref_wh[0] >> 1);
        pip_exp_max[1] = win2.pip_max[1] + (s32)(pip_ref_wh[1] >> 1);
    }

    gm_sensor_query_crop_metrics(2u, (u32)win2.scale,
                                 pip_ref_wh, pip_zoom_wh, aspect,
                                 pip_aspect_wh, pip_base_wh);

    s32 pip_osd_center[2] = {0, 0};
    s32 pip_osd_min[2] = {0, 0};
    s32 pip_osd_max[2] = {0, 0};
    gm_overlay_project_centered_point(aspect, pip_aspect_wh, (u32 *)pip_osd_center,
                                      win2.pip_center, pip_base_wh);
    gm_overlay_project_centered_point(aspect, pip_aspect_wh, (u32 *)pip_osd_min,
                                      pip_exp_min, pip_base_wh);
    gm_overlay_project_centered_point(aspect, pip_aspect_wh, (u32 *)pip_osd_max,
                                      pip_exp_max, pip_base_wh);

    s32 pip_half_box[2] = {0, 0};
    gm_align_pair_even_down(pip_box_wh, pip_half_box);
    s32 pip_hw = gm_sdiv32(pip_half_box[0], 2);
    s32 pip_hh = gm_sdiv32(pip_half_box[1], 2);

    u32 pip_min_x = (u32)(pip_osd_min[0] + pip_hw);
    u32 pip_min_y = (u32)(pip_osd_min[1] + pip_hh);
    u32 pip_max_x = (u32)(pip_osd_max[0] - pip_hw);
    u32 pip_max_y = (u32)(pip_osd_max[1] - pip_hh);

    u32 pip_x = (u32)pip_osd_center[0];
    u32 pip_y = (u32)pip_osd_center[1];
    if (win2.status == 0 && win2.mode != 2) {
        if ((win2.edge_flags & 1u) == 0u) {
            pip_x = pip_min_x;
        }
        if ((win2.edge_flags & 2u) == 0u) {
            pip_x = pip_max_x;
        }
        if ((win2.edge_flags & 4u) == 0u) {
            pip_y = pip_min_y;
        }
        if ((win2.edge_flags & 8u) == 0u) {
            pip_y = pip_max_y;
        }
    }

    gm_magnifier_set_box_origin(pip_x & 0xffffu, pip_y & 0xffffu);

    u32 af_state = (u32)RAM_U8(GM_AF_STATE_ACTIVE_ADDR);
    if (af_state == 3u) {
        RAM_U32(GM_MAG_SNAP_PIP_X_ADDR) = pip_x;
        RAM_U32(GM_MAG_SNAP_PIP_Y_ADDR) = pip_y;
        RAM_S32(GM_MAG_SNAP_BOX_W_ADDR) = pip_half_box[0];
        RAM_S32(GM_MAG_SNAP_BOX_H_ADDR) = pip_half_box[1];
        RAM_U32(GM_MAG_SNAP_MIN_X_ADDR) = pip_min_x;
        RAM_U32(GM_MAG_SNAP_MIN_Y_ADDR) = pip_min_y;
        RAM_U32(GM_MAG_SNAP_MAX_X_ADDR) = pip_max_x;
        RAM_U32(GM_MAG_SNAP_MAX_Y_ADDR) = pip_max_y;
        return pip_max_y;
    }
    return af_state;
}

/* GM1 variant of gm_magnifier_recalc_geometry (uses 4-arg 0x7bd4e9de,
 * single-branch pass 2 without PIP mode == 2 or MF snapshot block). */
/* @refactored GM1:0x4021ab48 */
u32 gm1_magnifier_recalc_geometry(void)
{
    s32 main_box_wh[2] = {0, 0};
    s32 mag_pos[2] = {0, 0};
    u16 src_pos[2] = {0u, 0u};
    gm_scaled_window_result_t win1 = {0};

    u32 zoom = (u32)RAM_U16(0x7000d5f6u);
    if (RAM_U8(0x70102ba4u) == 1u && zoom > 599u) {
        zoom = 600u;
    }
    RAM_U16(0x70102ba2u) = (u16)zoom;

    gm1_magnifier_compute_box_size(zoom, (u32)RAM_U8(0x70102ba4u), main_box_wh);
    RAM_U16(0x701015cau) = (u16)main_box_wh[0];
    RAM_U16(0x701015ccu) = (u16)main_box_wh[1];

    u32 aspect = (u32)RAM_U16(0x701014ecu);
    gm1_magnifier_get_clamped_pos(aspect, mag_pos);
    RAM_U16(0x70102b9eu) = (u16)mag_pos[0];
    RAM_U16(0x70102ba0u) = (u16)mag_pos[1];

    src_pos[0] = RAM_U16(0x70102b9eu);
    src_pos[1] = RAM_U16(0x70102ba0u);
    gm1_sensor_compute_scaled_window(aspect, (u32)RAM_U16(0x70102ba2u), src_pos, &win1);

    u32 ref_wh[2] = {0u, 0u};
    u32 zoom_wh[2] = {0u, 0u};
    u32 aspect_wh[2] = {0u, 0u};
    u32 base_wh[2] = {0u, 0u};
    s32 proj_box_wh[2] = {0, 0};
    s32 exp_min[2];
    s32 exp_max[2];
    s32 osd_center[2] = {0, 0};
    s32 osd_raw_min[2] = {0, 0};
    s32 osd_raw_max[2] = {0, 0};
    s32 osd_exp_min[2] = {0, 0};
    s32 osd_exp_max[2] = {0, 0};

    u32 crop_mode = (RAM_S8(0x701011e0u) == 0) ? 0u : 1u;
    const s32 *box_min = (crop_mode == 0u) ? win1.box0_min : win1.box1_min;
    const s32 *box_max = (crop_mode == 0u) ? win1.box0_max : win1.box1_max;
    const s32 *center_pt = (crop_mode == 0u) ? win1.center0 : win1.center1;

    gm1_sensor_query_crop_metrics(crop_mode, (u32)win1.scale,
                                  ref_wh, zoom_wh, 0x100u, aspect_wh, base_wh);
    gm_overlay_project_size(0x100u, aspect_wh, (u32 *)proj_box_wh, ref_wh);

    exp_min[0] = box_min[0] - (s32)(ref_wh[0] >> 1);
    exp_min[1] = box_min[1] - (s32)(ref_wh[1] >> 1);
    exp_max[0] = box_max[0] + (s32)(ref_wh[0] >> 1);
    exp_max[1] = box_max[1] + (s32)(ref_wh[1] >> 1);

    gm1_sensor_query_crop_metrics(crop_mode, (u32)win1.scale,
                                  ref_wh, zoom_wh, aspect, aspect_wh, base_wh);
    gm_overlay_project_centered_point(aspect, aspect_wh, (u32 *)osd_center, center_pt, base_wh);
    gm_overlay_project_centered_point(aspect, aspect_wh, (u32 *)osd_raw_min, box_min, base_wh);
    gm_overlay_project_centered_point(aspect, aspect_wh, (u32 *)osd_raw_max, box_max, base_wh);
    gm_overlay_project_centered_point(aspect, aspect_wh, (u32 *)osd_exp_min, exp_min, base_wh);
    gm_overlay_project_centered_point(aspect, aspect_wh, (u32 *)osd_exp_max, exp_max, base_wh);

    RAM_S32(0x70101660u) = osd_raw_min[0];
    RAM_S32(0x70101664u) = osd_raw_min[1];
    RAM_S32(0x70101668u) = osd_raw_max[0];
    RAM_S32(0x7010166cu) = osd_raw_max[1];

    s32 aligned_wh[2] = {0, 0};
    gm_align_pair_even_down(proj_box_wh, aligned_wh);

    s32 half_w = gm_sdiv32(aligned_wh[0], 2);
    s32 half_h = gm_sdiv32(aligned_wh[1], 2);
    s32 clamp_min_x = osd_exp_min[0] + half_w;
    s32 clamp_min_y = osd_exp_min[1] + half_h;
    s32 clamp_max_x = osd_exp_max[0] - half_w;
    s32 clamp_max_y = osd_exp_max[1] - half_h;

    RAM_S32(0x70101660u) = clamp_min_x;
    RAM_S32(0x70101664u) = clamp_min_y;
    RAM_S32(0x70101668u) = clamp_max_x;
    RAM_S32(0x7010166cu) = clamp_max_y;

    s32 main_x = osd_center[0];
    s32 main_y = osd_center[1];
    if ((win1.edge_flags & 1u) == 0u) {
        main_x = clamp_min_x;
    }
    if ((win1.edge_flags & 2u) == 0u) {
        main_x = clamp_max_x;
    }
    if ((win1.edge_flags & 4u) == 0u) {
        main_y = clamp_min_y;
    }
    if ((win1.edge_flags & 8u) == 0u) {
        main_y = clamp_max_y;
    }
    RAM_U16(0x701015c6u) = (u16)main_x;
    RAM_U16(0x701015c8u) = (u16)main_y;

    /* Pass 2: hardware magnifier overlay box dimensions & origin */
    u32 pip_ref_wh[2] = {0u, 0u};
    u32 pip_zoom_wh[2] = {0u, 0u};
    u32 pip_aspect_wh[2] = {0u, 0u};
    u32 pip_base_wh[2] = {0u, 0u};
    s32 pip_box_wh[2] = {0, 0};
    s32 pip_aligned_wh[2] = {0, 0};

    gm1_sensor_query_crop_metrics(2u, (u32)RAM_U16(0x70102ba2u),
                                  pip_ref_wh, pip_zoom_wh, 0x100u,
                                  pip_aspect_wh, pip_base_wh);
    gm_overlay_project_size(0x100u, pip_aspect_wh, (u32 *)pip_box_wh, pip_ref_wh);
    if ((gm_magnifier_is_override_disabled() & 0xffu) != 0u) {
        pip_box_wh[0] = 0;
        pip_box_wh[1] = 0;
    }
    gm_align_pair_even_down(pip_box_wh, pip_aligned_wh);
    gm_magnifier_set_box_size((u32)pip_aligned_wh[0] & 0xffffu,
                              (u32)pip_aligned_wh[1] & 0xffffu);

    u16 pip_src_pos[2];
    pip_src_pos[0] = RAM_U16(0x70102b9eu);
    pip_src_pos[1] = RAM_U16(0x70102ba0u);
    gm_scaled_window_result_t win2 = {0};
    gm1_sensor_compute_scaled_window(aspect, (u32)RAM_U16(0x70102ba2u),
                                     pip_src_pos, &win2);

    gm1_sensor_query_crop_metrics(2u, (u32)win2.scale,
                                  pip_ref_wh, pip_zoom_wh, 0x100u,
                                  pip_aspect_wh, pip_base_wh);
    gm_overlay_project_size(0x100u, pip_aspect_wh, (u32 *)pip_box_wh, pip_ref_wh);

    s32 pip_exp_min[2];
    s32 pip_exp_max[2];
    pip_exp_min[0] = win2.pip_min[0] - (s32)(pip_ref_wh[0] >> 1);
    pip_exp_min[1] = win2.pip_min[1] - (s32)(pip_ref_wh[1] >> 1);
    pip_exp_max[0] = win2.pip_max[0] + (s32)(pip_ref_wh[0] >> 1);
    pip_exp_max[1] = win2.pip_max[1] + (s32)(pip_ref_wh[1] >> 1);

    gm1_sensor_query_crop_metrics(2u, (u32)win2.scale,
                                  pip_ref_wh, pip_zoom_wh, aspect,
                                  pip_aspect_wh, pip_base_wh);

    s32 pip_osd_center[2] = {0, 0};
    s32 pip_osd_min[2] = {0, 0};
    s32 pip_osd_max[2] = {0, 0};
    gm_overlay_project_centered_point(aspect, pip_aspect_wh, (u32 *)pip_osd_center,
                                      win2.pip_center, pip_base_wh);
    gm_overlay_project_centered_point(aspect, pip_aspect_wh, (u32 *)pip_osd_min,
                                      pip_exp_min, pip_base_wh);
    gm_overlay_project_centered_point(aspect, pip_aspect_wh, (u32 *)pip_osd_max,
                                      pip_exp_max, pip_base_wh);

    s32 pip_half_box[2] = {0, 0};
    gm_align_pair_even_down(pip_box_wh, pip_half_box);

    u32 pip_x = (u32)pip_osd_center[0];
    u32 pip_y = (u32)pip_osd_center[1];
    if ((win2.edge_flags & 1u) == 0u) {
        pip_x = (u32)(gm_sdiv32(pip_half_box[0], 2) + pip_osd_min[0]);
    }
    if ((win2.edge_flags & 2u) == 0u) {
        pip_x = (u32)(pip_osd_max[0] - gm_sdiv32(pip_half_box[0], 2));
    }
    if ((win2.edge_flags & 4u) == 0u) {
        pip_y = (u32)(gm_sdiv32(pip_half_box[1], 2) + pip_osd_min[1]);
    }
    if ((win2.edge_flags & 8u) == 0u) {
        pip_y = (u32)(pip_osd_max[1] - gm_sdiv32(pip_half_box[1], 2));
    }
    return gm_magnifier_set_box_origin(pip_x & 0xffffu, pip_y & 0xffffu);
}

/* Stores a new magnifier zoom factor (x10) into active & NVM RAM, recalculates
 * all magnifier overlay geometry, and marks UI publication dirty on GM5/GM1S
 * (Class-1 opcode 0x2A callee). */
/* @refactored GM5:0x402017d0 GM1S:0x401ff4bd */
u32 gm_magnifier_set_zoom_and_recalc(u32 zoom_x10)
{
    u16 zoom16 = (u16)zoom_x10;
    RAM_U16(GM_MAG_ZOOM_ADDR) = zoom16;
    RAM_U16(GM_MAG_NVM_ZOOM_ADDR) = zoom16;
    gm_magnifier_recalc_geometry();
    return gm_ui_mark_publish_dirty_wrapper();
}

/* GM1 variant of gm_magnifier_set_zoom_and_recalc. */
/* @refactored GM1:0x4021a794 */
u32 gm1_magnifier_set_zoom_and_recalc(u32 zoom_x10)
{
    u16 zoom16 = (u16)zoom_x10;
    RAM_U16(0x7000d5f6u) = zoom16;
    RAM_U16(0x70102ba2u) = zoom16;
    gm1_magnifier_recalc_geometry();
    return gm1_ui_mark_dirty_thunk();
}

/* Converts normalized 0..255 touch/key coordinates (norm_x, norm_y) into
 * signed symmetric sensor-space magnifier offsets using the active aspect
 * ratio and zoom factor (Class-1 opcode 0x2A callee). */
/* @refactored GM5:0x4020242f GM1S:0x4020011c GM1:0x4021b1a3 */
u32 gm_magnifier_scale_norm255_pos(u32 zoom_x10, u32 norm_x, s16 *out_x,
                                   s16 *out_y, u32 norm_y)
{
    s16 min_xy[2] = {0, 0};
    s16 max_xy[2] = {0, 0};

    gm_sensor_compute_symmetric_offset_pair((u32)RAM_U16(GM_AF_ASPECT_CODE_ADDR),
                                            zoom_x10 & 0xffffu, min_xy, max_xy);

    s32 span_x = (s32)max_xy[0] - (s32)min_xy[0];
    u32 scaled_x = gm_udiv32((norm_x & 0xffffu) * (u32)span_x, 0xffu);
    *out_x = (s16)((s16)scaled_x - (s16)((u32)span_x >> 1));

    s32 span_y = (s32)max_xy[1] - (s32)min_xy[1];
    u32 scaled_y = gm_udiv32((norm_y & 0xffffu) * (u32)span_y, 0xffu);
    u32 centered_y = scaled_y - ((u32)span_y >> 1);
    *out_y = (s16)centered_y;
    return centered_y;
}

/* Builds a 16-byte magnifier display command payload and either dispatches it
 * immediately to camera queue 0x26 (event 0x1a20d, logging to the history ring)
 * or stages it in the deferred pending buffer if a prior command is in flight
 * on GM5/GM1S (Class-1 opcode 0x2A callee).
 * GM1S: state=0x701b6c04, active=0x701b7384, deferred=0x701b7394,
 * flag=0x70a4e99c, ring_ptr=0x702f2818, ts=0x702ee818. */
/* @refactored GM5:0x40222cdd GM1S:0x40220a05 */
u32 gm_magnifier_post_display_cmd(u32 enable_arg, u32 param_a, u32 kind_arg,
                                  u32 pos_x, u32 pos_y)
{
    gm_mag_cmd_payload_t cmd;
    cmd.enable = (u32)((enable_arg & 0xffu) != 0u);
    cmd.param_a = (u16)param_a;
    cmd.pad06 = 0u;
    cmd.display_kind = gm_magnifier_map_display_kind(0u, kind_arg);
    cmd.pos_x = (u16)pos_x;
    cmd.pos_y = (u16)pos_y;

    const u32 *src_words = (const u32 *)&cmd;
    if ((RAM_U32(GM_MAG_CMD_STATE_ADDR) & 0xc000u) == 0u) {
        RAM_U32(GM_MAG_CMD_STATE_ADDR) =
            (RAM_U32(GM_MAG_CMD_STATE_ADDR) & ~0xc000u) | 0x4000u;

        u32 *dst_words = U32_PTR(GM_MAG_CMD_ACTIVE_BUF_ADDR);
        u32 timestamp = 0u;
        for (u32 i = 0u; i < 4u; i++) {
            dst_words[i] = src_words[i];
            timestamp = RAM_U32(GM_HIST_TIMESTAMP_ADDR);
        }

        u16 word_idx = RAM_U16(GM_HIST_RING_IDX_ADDR);
        u32 *hist_slot = U32_PTR(RAM_U32(GM_HIST_RING_PTR_ADDR) + (u32)word_idx * 4u);
        hist_slot[0] = 0x26000000u;
        hist_slot[1] = 0x0001a20du;
        hist_slot[2] = GM_MAG_CMD_ACTIVE_BUF_ADDR;
        hist_slot[3] = timestamp;
        word_idx = (u16)(word_idx + 4u);
        if (word_idx > 0x0fffu) {
            word_idx = 0u;
        }
        RAM_U16(GM_HIST_RING_IDX_ADDR) = word_idx;

        gm_pool3_post_event(0x26u, 8u, 8u, 0u, 0x0001a20du,
                            GM_MAG_CMD_ACTIVE_BUF_ADDR, 0xffffffffu);
    } else {
        u32 *dst_words = U32_PTR(GM_MAG_CMD_DEFERRED_BUF_ADDR);
        for (u32 i = 0u; i < 4u; i++) {
            dst_words[i] = src_words[i];
        }
        RAM_U32(GM_MAG_CMD_DEFERRED_FLAG_ADDR) = 1u;
    }
    return 1u;
}

/* GM1 variant of gm_magnifier_post_display_cmd (camera queue 0x27, event
 * 0x1b20d, fixed history ring base 0x7001a534). */
/* @refactored GM1:0x40235adc */
u32 gm1_magnifier_post_display_cmd(u32 enable_arg, u32 param_a, u32 kind_arg,
                                   u32 pos_x, u32 pos_y)
{
    gm_mag_cmd_payload_t cmd;
    cmd.enable = (u32)((enable_arg & 0xffu) != 0u);
    cmd.param_a = (u16)param_a;
    cmd.pad06 = 0u;
    cmd.display_kind = gm_magnifier_map_display_kind(0u, kind_arg);
    cmd.pos_x = (u16)pos_x;
    cmd.pos_y = (u16)pos_y;

    const u32 *src_words = (const u32 *)&cmd;
    if ((RAM_U32(0x7010998cu) & 0xc000u) == 0u) {
        RAM_U32(0x7010998cu) = (RAM_U32(0x7010998cu) & ~0xc000u) | 0x4000u;

        u32 *dst_words = U32_PTR(0x7010a078u);
        u32 timestamp = 0u;
        for (u32 i = 0u; i < 4u; i++) {
            dst_words[i] = src_words[i];
            timestamp = RAM_U32(GM1_HIST_TIMESTAMP_ADDR);
        }

        u16 word_idx = RAM_U16(GM1_HIST_RING_IDX_ADDR);
        u32 *hist_slot = U32_PTR(GM1_HIST_RING_BASE_ADDR + (u32)word_idx * 4u);
        hist_slot[0] = 0x27000000u;
        hist_slot[1] = 0x0001b20du;
        hist_slot[2] = 0x7010a078u;
        hist_slot[3] = timestamp;
        word_idx = (u16)(word_idx + 4u);
        if (word_idx > 0x0fffu) {
            word_idx = 0u;
        }
        RAM_U16(GM1_HIST_RING_IDX_ADDR) = word_idx;

        gm1_pool3_post_event(0x27u, 9u, 9u, 0u, 0x0001b20du, 0x7010a078u, 0xffffffffu);
    } else {
        u32 *dst_words = U32_PTR(0x7010a088u);
        for (u32 i = 0u; i < 4u; i++) {
            dst_words[i] = src_words[i];
        }
        RAM_U32(0x70902790u) = 1u;
    }
    return 1u;
}

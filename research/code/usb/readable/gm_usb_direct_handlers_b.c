/* Refactored readable C11 module: Panasonic Lumix GM5 / GM1S / GM1 USB Direct
 * Handlers (Cluster B).
 *
 * Covers 144 aligned body groups (264 model entries across GM5, GM1S, and GM1):
 *   - Low-level USB peripheral controller MMIO helpers (0x9c0074xx)
 *   - USB descriptor strings, disconnect/reset phase handlers, and MSC notices
 *   - USB Mass Storage Bulk-Only Transport (BOT) & SCSI command engine
 *   - Camera adjustment / calibration sequence setup, dispatch, and tables
 *   - Byte-packing, settings-bank metadata, and Class-3 state helpers
 *   - SCSI vendor 0xE5 maintenance sub-dispatchers (0x3D / 0x3E)
 *   - Direct USB service opcode handlers and master service dispatcher
 *
 * Canonical RAM addresses in function bodies follow GM5 layout; GM1S USB state
 * globals sit at GM5 - 0x114d4 and GM1 USB state globals sit at GM5 - 0xb49b0,
 * while shared settings banks (0x7bfb0000 / 0x7bfd0000 / 0x7bfd4800) and USB
 * controller MMIO (0x9c0074xx) are identical across models unless noted.
 *
 * Descriptive protocol-analysis C11 only; not rebuildable camera firmware.
 */
#include "lumix_usb_common.h"

/* ========================================================================== */
/* Hardware Register, RAM State, and ROM Table Address Definitions (GM5 base) */
/* ========================================================================== */

/* USB Device Controller MMIO (0x9c0074xx, identical on GM5/GM1S/GM1) */
#define GM_USB_HW_IRQ_ENABLE_REG      0x9c007404u
#define GM_USB_HW_EP_INDEX_REG        0x9c00740eu
#define GM_USB_HW_EP_CONFIG_REG       0x9c007420u
#define GM_USB_HW_TX_CSR_REG          0x9c007424u
#define GM_USB_HW_RX_CSR_REG          0x9c007426u
#define GM_USB_HW_RX_COUNT_REG        0x9c007428u
#define GM_USB_HW_EP2_FIFO_REG        0x9c007464u

/* Direct MMIO register window base (service opcodes 0x46 / 0x47) */
#define GM_MMIO_WINDOW_BASE           0x9c000000u

/* ROM info header addresses (identical across GM5/GM1S/GM1) */
#define GM_ROM_BASE_ADDR              0x40000000u
#define GM_ROM_FW_REV_BCD_ADDR        0x400006a0u
#define GM_ROM_VERSION_WORDS_ADDR     0x400006a2u
#define GM_ROM_FLAG_BYTE_ADDR         0x400006b1u

/* Direct-mode scaled memory read base (opcode 0x75: 0xb0000000 == -0x50000000) */
#define GM_DIRECT_SCALED_MEM_BASE     0xb0000000u

/* Settings / adjustment RAM banks (shared across GM5/GM1S/GM1) */
#define GM_SETTINGS_BANK0_BASE        0x7bfb0000u
#define GM_SETTINGS_MODE_FLAG         0x7bfb0328u
#define GM_SETTINGS_SVC72_FLAG        0x7bfb032au
#define GM_SETTINGS_LOCKED_WORD       0x7bfb0330u
#define GM_SETTINGS_SVC10_FLAG        0x7bfb0338u
#define GM_SETTINGS_SHADOW_SEL        0x7bfb0ac0u
#define GM_SETTINGS_STAGING_1K        0x7bfb1900u
#define GM_SETTINGS_BANK1_BASE        0x7bfd0000u
#define GM_SETTINGS_BANK2_BASE        0x7bfd4800u
#define GM_CAL_TABLE_VARIANT_FLAG     0x7bfd4a1au
#define GM_CAL_STEP_ALT_FLAG          0x7bfd4a1eu
#define GM_SVC96_ADJ_WORD_BASE        0x7bfd4a20u
#define GM_CAL_CLEAR_WORD_4E00        0x7bfd4e00u
#define GM_CAL_CLEAR_WORD_4E08        0x7bfd4e08u
#define GM_CAL_CLEAR_WORD_4E1C        0x7bfd4e1cu
#define GM_SVC96_WORD09_ADDR          0x7bfd6602u
#define GM_SETTINGS_8K_MODE_FLAG      0x7bfde604u
#define GM_CAL_STEP_PARAM_E648        0x7bfde648u
#define GM_CAL_TIMER_DELAY_B          0x7bfde74eu
#define GM_CAL_TIMER_DELAY_A          0x7bfde750u
#define GM_CAL_STEP_PARAM_E7F8        0x7bfde7f8u
#define GM_DESC_VENDOR_STR_ADDR       0x7bfe0540u
#define GM_DESC_PRODUCT_STR_ADDR      0x7bfe0560u
#define GM1_DESC_PRODUCT_STR_ADDR     0x70019444u
#define GM1_VPD_SERIAL_ADDR           0x41fe0000u

/* Large transfer bounce buffer (8 KiB bank mode) */
#define GM_USB_8K_XFER_BUF            0xb1485c00u

/* USB subsystem RAM state (GM5; GM1S = GM5 - 0x114d4, GM1 = GM5 - 0xb49b0) */
#define GM_USB_NOTIFY_EVENT_10        0x702fdb6cu
#define GM_USB_NOTIFY_EVENT_11        0x702fdb70u
#define GM_USB_MEDIA_STATE            0x702fdb76u
#define GM_USB_SERVICE_OPCODE         0x702fdc86u
#define GM_USB_E5_SUBOPCODE           0x702fdc8au
#define GM_USB_RETURN_EVENT_CTX       0x702fdc8cu
#define GM_USB_PHASE                  0x702fe74eu
#define GM_USB_IO_STATE               0x702fe750u
#define GM_USB_TX_DONE_FLAG           0x702fe755u
#define GM_USB_DISCONNECT_MODE        0x702fe75au
#define GM_USB_TX_DONE_ALT_FLAG       0x702fe75cu

/* USB Mass Storage CBW / CSW RAM layout (GM5) */
#define GM_USB_CBW_TAG                0x702fe778u
#define GM_USB_CBW_DATA_LEN           0x702fe77cu
#define GM_USB_CBW_FLAGS              0x702fe780u
#define GM_USB_CBW_CDB_BASE           0x702fe784u
#define GM_USB_CSW_SIG_BUF            0x702fe7e8u
#define GM_USB_CSW_TAG                0x702fe7f0u
#define GM_USB_CSW_RESIDUE            0x702fe7f4u
#define GM_USB_CSW_STATUS             0x702fe7f8u
#define GM_USB_EP_STATE_TABLE         0x702fe804u
#define GM_USB_TX_LEN                 0x702fe8bcu
#define GM_USB_TX_OFFSET              0x702fe8c0u
#define GM_USB_TX_BUF                 0x702fe964u

/* SCSI block & sense RAM state (GM5) */
#define GM_USB_SCSI_LBA               0x702ff360u
#define GM_USB_SCSI_BLOCK_COUNT       0x702ff364u
#define GM_USB_MEDIA_ATTENTION        0x702ff368u
#define GM_USB_PREVENT_STATE          0x702ff36au
#define GM_USB_WRITE_ACTIVE_FLAG      0x702ff36cu
#define GM_USB_DISCONNECT_NOTIFIED    0x702ff382u
#define GM_USB_DISCONNECT_AUX         0x702ff384u
#define GM_USB_RESET_PENDING_FLAG     0x702ff386u
#define GM_USB_SENSE_KEY              0x702ff38au
#define GM_USB_SENSE_ASC              0x702ff38cu
#define GM_USB_SENSE_ASCQ             0x702ff38eu
#define GM_USB_SCSI_CHUNK_LOOPS       0x702ff390u
#define GM_USB_SCSI_CHUNK_REM         0x702ff394u
#define GM_USB_CONNECT_MODE           0x702ff49eu
#define GM_USB_SVC78_CLEAR_FLAG       0x702ff4a0u
#define GM_USB_PENDING_MSG_PTR        0x702ff4acu
#define GM_USB_WORK_EVENT             0x702ff4b0u
#define GM_USB_MEDIA_TOTAL_BLOCKS     0x702ff4b8u
#define GM_USB_MEDIA_BLOCK_SIZE       0x702ff4bcu
#define GM_USB_MEDIA_WRITE_PROTECT    0x702ff4c3u
#define GM_USB_SVC78_DATA0            0x702ff4d8u
#define GM_USB_SVC78_DATA1            0x702ff4dcu
#define GM_USB_SVC78_DATA_TAIL        0x702ff4e2u
#define GM_USB_PREV_PHASE             0x702ff588u
#define GM_USB_MSG_PENDING            0x702ff58au
#define GM_USB_REMOVAL_LOCK_STATUS    0x702ff58cu
#define GM_USB_ADDR_MODE              0x702ff85du
#define GM_USB_MEDIA_LOAD_READY       0x702ffa88u
#define GM_USB_SVC34_FALLBACK_BUF     0x702ffcecu
#define GM_USB_E5_3D_SNAPSHOT         0x702ffcf2u
#define GM_USB_SVC78_DIRECT_FLAG      0x702ffcfcu
#define GM_USB_CLASS3_STATE           0x702ffd28u
#define GM_USB_SVC_D1_FLAG            0x702ffd4cu
#define GM_USB_SVC_D2_FLAG            0x702ffd4eu
#define GM_USB_SVC_D0_FLAG            0x702ffd50u
#define GM_USB_SVC_D3_FLAG            0x702ffd52u

/* Camera calibration / adjustment engine RAM state (GM5) */
#define GM_CAL_ENGINE_ACTIVE          0x701aeee4u
#define GM_CAL_ENGINE_ERROR           0x701aeee8u
#define GM_CAL_ENGINE_STEP_TYPE       0x701aef04u
#define GM_CAL_ENGINE_STEP_SUB        0x701aef05u
#define GM_CAL_CTRL_BYTE_E4           0x702fd8e4u
#define GM_CAL_CTRL_BYTE_E5           0x702fd8e5u
#define GM_CAL_CTRL_PARAM_E7          0x702fd8e7u
#define GM_CAL_CTRL_CLEAR_E8          0x702fd8e8u
#define GM_CAL_CTRL_CLEAR_EA          0x702fd8eau
#define GM_CAL_CTRL_CLEAR_EB          0x702fd8ebu
#define GM_CAL_TABLE_PTR              0x70a83708u
#define GM_CAL_STATE                  0x70a8370fu
#define GM_CAL_CURRENT_OP             0x70a83710u
#define GM_CAL_STEP_ARG               0x70a83711u
#define GM_CAL_PARAM_BASE             0x70a83716u
#define GM_CAL_DISPATCH_FLAG          0x70a8372eu
#define GM_CAL_FINISH_SKIP_FLAG       0x70a8372fu
#define GM_CAL_OP65_BUF0              0x70a83740u
#define GM_CAL_OP65_BUF1              0x70a83741u
#define GM_CAL_OP65_BUF2              0x70a83742u
#define GM_CAL_OP65_BUF4              0x70a83744u
#define GM_CAL_TIMEOUT_ACTIVE         0x70a8374cu
#define GM_CAL_TIMER_RESET_FLAG       0x70a83757u
#define GM_USB_SVC15_VALUE            0x70a837c8u
#define GM_USB_SVC15_CLEAR            0x70a837cau
#define GM_USB_CLASS12_WORK_EVENT     0x70a841a4u
#define GM_USB_RETURN_MBX_ID          0x70a841b2u

/* ROM tables & string literals (GM5; GM1S table addresses noted in comments) */
#define GM_ROM_CAL_TABLE_A            0x4061b530u
#define GM_ROM_CAL_TABLE_B            0x4061b930u
#define GM_ROM_CAL_TABLE_C            0x4061bd30u
#define GM_ROM_CAL_SHORT_TABLE_5      0x4061c130u
#define GM_ROM_CAL_SHORT_TABLE_4      0x4061c180u
#define GM_ROM_CAL_SHORT_TABLE_3      0x4061c1c0u
#define GM_ROM_CAL_TABLE_VAR1         0x4061c1f0u
#define GM_ROM_CAL_TABLE_VAR0         0x4061c5f0u
#define GM_ROM_CAL_STEP_HASH_TABLE    0x4061cf18u
#define GM_ROM_DESC_VENDOR_PANASONIC  0x4061e020u
#define GM_ROM_DESC_VENDOR_LEICA      0x4061e02au
#define GM_ROM_DESC_VENDOR_SHORT      0x4061e030u
#define GM_ROM_DESC_VENDOR_FALLBACK   0x4061e039u
#define GM_ROM_CSW_SIGNATURE_STR      0x4061e0f4u
#define GM_ROM_SCSI_SUPP_OPCODES      0x4061e0feu
#define GM_ROM_SCSI_SUPP_CDB_LENS     0x4061e10fu
#define GM_ROM_SCSI_HASH_TABLE        0x4061e120u
#define GM_ROM_USBMNT_TAG_STR         0x4061e48cu
#define GM_ROM_SVC94_HASH_TABLE       0x4061ea64u /* GM1S: 0x40604e28 */
#define GM_ROM_SVC96_HASH_TABLE       0x4061eb64u /* GM1S: 0x40604f28 */
#define GM_ROM_E5_3E_HASH_TABLE       0x4061ebe4u /* GM1S: 0x40604fa8 */
#define GM_ROM_E5_3D_HASH_TABLE       0x4061ec64u /* GM1S: 0x40605028 */

#define GM_CAL_TIMEOUT_CALLBACK_ADDR  0x40360411u /* GM1S: 0x4035264e, GM1: 0x4035e1af */

typedef struct {
    u32 key;
    u32 target;
} gm_hash_entry_t;

typedef u32 (*gm_e5_3e_handler_t)(u32 key, u8 arg8, const u8 *frame, u32 target, u32 zero);
typedef u32 (*gm_e5_3d_handler_t)(u32 key, u32 key_dup, u32 target, u32 table_addr, u32 zero);
typedef u32 (*gm_cal_step_handler_t)(u32 op, u32 key, u32 target);

/* ========================================================================== */
/* External Firmware & Reviewed USB Callee Declarations                       */
/* ========================================================================== */

/* Reviewed USB subsystem callees */
extern u32 gm_usb_prepare_generic(const u8 *frame);                                /* GM5:0x4036d1c1 GM1S:0x4035f14c */
extern u32 gm_usb_reply_build(u32 hdr_len, u32 flags, u8 *frame_buf,
                              const void *payload, u32 reply_op, u32 payload_len); /* GM5:0x4036cf97 GM1S:0x4035ef22 */
extern u32 gm_usb_reply_checksum(u32 byte_count, u32 last_idx, u8 *frame_buf,
                                 u32 mode);                                        /* GM5:0x4036d07e GM1S:0x4035f009 */
extern u32 gm_usb_reply_ack(u32 status, u8 *frame_buf);                            /* GM5:0x4036d0b6 GM1S:0x4035f041 */
extern u32 gm_usb_prepare_class3_extended(u32 action, const u8 *frame);            /* GM5:0x4036f415 GM1S:0x403613a0 */
extern u32 gm_usb_return_event(s32 mbx_id, u32 sender, u32 ctx_addr, u32 size,
                               u32 event_id, u32 p5, u32 p6);                      /* GM5:0x403761d9 GM1S:0x40368164 */
extern u32 gm_usb_broadcast_callbacks(u32 event_type, u32 payload_addr);           /* GM5:0x40362ee2 */
extern u32 gm_usb_irq_enable(u32 mode);                                            /* GM5:0x40365e2f */
extern u32 gm_usb_ep_stall(u32 ep);                                                /* GM5:0x40365e94 */
extern u32 gm_usb_csw_send(u32 status, void *buf);                                 /* GM5:0x40366a27 */
extern u32 gm_usb_csw_build(u32 tag, u32 residue, void *buf, u32 status);          /* GM5:0x40366dd6 */
extern u32 gm_usb_service_28_prepare(u8 *frame);                                   /* GM5:0x4036dbd5 */
extern u32 gm_usb_service_2b_prepare(u8 *frame);                                   /* GM5:0x4036dc81 */
extern u32 gm_usb_service_5a_preserve_ranges(u8 *frame);                           /* GM5:0x4036d9a3 */
extern u32 gm_usb_service_5b_upload_page(u8 *frame);                               /* GM5:0x4036d9eb */
extern u32 gm_usb_service_b4_prepare(u8 *frame);                                   /* GM5:0x4036eeac */

/* OS / libc / RTOS primitives */
extern u32 gm_fw_abs_s32(s32 value);                                               /* GM5:0x7bc78bb6 */
extern u32 gm_fw_memset(u32 fill_byte, u32 count, void *dst);                      /* GM5:0x7bc79020 GM1S:0x7bc78961 */
extern u32 gm_fw_strcpy(void *dst, const char *src);                               /* GM5:0x7bc79096 GM1S:0x7bc789d7 GM1:0x7bc78268 */
extern u32 gm_fw_strlen(const char *str);                                          /* GM5:0x7bc790ae */
extern s32 gm_fw_strncmp(u32 max_len, const char *a, const char *b);               /* GM5:0x7bc790ed */
extern u32 gm_fw_memcpy(u32 count, void *dst, const void *src);                    /* GM5:0x7bc79111 */
extern u32 gm_fw_pool_alloc(u32 pool_id, void **out_ptr, u32 timeout);             /* GM5:0x7be04033 GM1S:0x7bdfa4ab */
extern u32 gm_fw_pool_free(u32 pool_id, void *ptr);                                /* GM5:0x7be05b12 GM1S:0x7bdfbf8a */
extern u32 gm_fw_timer_start(u32 timer_id, u32 duration_ms, u32 callback_addr,
                             u32 arg);                                             /* GM5:0x7bd209ee GM1S:0x7bd1f98e GM1:0x7bd1ff6c */
extern void gm_fw_cache_flush_8k(u32 mode);                                        /* GM5:0x7bd4e4ea */

/* External bus / settings / hardware control helpers */
extern u32 gm_fw_ext_mem_write(u32 addr, u32 width, const void *src, u32 mode);    /* GM5:0x7bd4e6a7 GM1S:0x7bd4d27f */
extern u32 gm_fw_ext_mem_read(u32 addr, u32 width, void *dst, u32 mode);           /* GM5:0x7bd4e727 GM1S:0x7bd4d2ff */
extern s32 gm_fw_ext_query_92(u32 selector, u32 arg1, u8 *out_byte);               /* GM5:0x7be004e7 GM1S:0x7bdf695f */
extern void gm_fw_bank_query_bytes(u32 internal_bank_id, u32 *out_bytes);          /* GM5:0x4027648b GM1S:0x402747b2 */
extern void gm_fw_ext_ctrl_2e_nz(u32 arg);                                         /* GM5:0x4014462e GM1S:0x40144123 */
extern void gm_fw_ext_ctrl_2e_zero(u32 arg);                                       /* GM5:0x4014464f GM1S:0x40144144 */
extern void gm_fw_ext_ctrl_5e_nz(u32 arg);                                         /* GM5:0x4014486f */
extern void gm_fw_ext_ctrl_5e_zero(u32 arg);                                       /* GM5:0x4014487d */
extern void gm_fw_ext_ctrl_2f(u32 arg);                                            /* GM5:0x40144892 GM1S:0x40144387 */
extern u32 gm_fw_msc_post_notice(u32 code, u32 p1, u32 p2);                        /* GM5:0x401e5bc3 GM1S:0x401e37d5 GM1:0x40203ee8 */

/* Camera calibration / adjustment engine external helpers (GM5; GM1S noted) */
extern u32 gm_cal_mode_clear(u32 mode_id);                                         /* GM5:0x400c0a77 GM1S:0x400c07d8 */
extern s8  gm_cal_check_timer2_guard(void);                                        /* GM5:0x4013384f */
extern void gm_cal_op68_teardown(u32 mode);                                        /* GM5:0x40141790 GM1S:0x40141287 */
extern void gm_cal_apply_group_val(u32 value);                                     /* GM5:0x401eeb8b GM1S:0x401ec799 */
extern u32 gm_cal_teardown_op02_step2(u32 arg);                                    /* GM5:0x401efb91 GM1S:0x401ed7ad */
extern u32 gm_cal_query_group_val(u32 mode, u32 channel);                          /* GM5:0x401f3cda GM1S:0x401f19c3 */
extern void gm_cal_teardown_op02_step1(u32 arg);                                   /* GM5:0x40209b33 GM1S:0x40207798 */
extern u32 gm_cal_finish_hook_a(u32 arg);                                          /* GM5:0x4020f798 GM1S:0x4020d40f */
extern u32 gm_cal_finish_notify(u32 arg);                                          /* GM5:0x40210dfe GM1S:0x4020eae2 */
extern u32 gm_cal_start_commit(u32 arg);                                           /* GM5:0x40220a50 */
extern u32 gm_cal_check_op38_guard(u32 op, u32 flag);                              /* GM5:0x4023427d */
extern void gm_cal_prepare_op4c_6e(u32 arg);                                       /* GM5:0x402535f1 */
extern void gm_cal_teardown_op50_65(u32 arg);                                      /* GM5:0x40253761 GM1S:0x40250e0a */
extern u32 gm_cal_dispatch_fallback(u32 arg);                                      /* GM5:0x4035b19d */
extern void gm_cal_start_op_hook(u32 op, u32 enable);                              /* GM5:0x4035b437 */
extern u32 gm_cal_finish_normal_path(u32 state);                                   /* GM5:0x4035f0fe GM1S:0x4035133b */
extern u32 gm_cal_finish_abort_path(u32 state);                                    /* GM5:0x4035f324 GM1S:0x40351561 */
extern u32 gm_cal_dispatch_step_a(u32 arg);                                        /* GM5:0x4035f852 */
extern u32 gm_cal_dispatch_step_b(u32 arg);                                        /* GM5:0x4035f87b */
extern void gm_cal_dispatch_pre_hook(u32 op);                                      /* GM5:0x4035fcaf */
extern u32 gm_cal_abort_op38(u32 code);                                            /* GM5:0x403602e2 */
extern u32 gm_cal_step_default_exec(u32 op);                                       /* GM5:0x40360440 */
extern u32 gm_cal_teardown_op02_51_step3(u32 arg);                                 /* GM5:0x4036050a GM1S:0x40352747 */
extern u32 gm_cal_compute_op0e_arg(u32 param);                                     /* GM5:0x403616c6 */
extern u32 gm_cal_finish_needs_hook_a(void);                                       /* GM5:0x403616e2 GM1S:0x4035391f */
extern void gm_cal_timer_arm(u32 id, u32 event_id, u32 flags, u32 delay_ms);       /* GM5:0x40361787 */
extern void gm_cal_timer_cancel(u32 id, u32 event_id);                             /* GM5:0x403617a2 */

/* Open-addressed ROM (key, target) hash-table lookup helper */
static u32 gm_hash_table_lookup(u32 table_addr, u32 slot_mask, u32 key) {
    const gm_hash_entry_t *table = (const gm_hash_entry_t *)(uintptr_t)table_addr;
    u32 slot = key & slot_mask;
    for (;;) {
        if (table[slot].key == key) {
            return table[slot].target;
        }
        if (table[slot].key == 0u) {
            return 0u;
        }
        slot = (slot + 1u) & slot_mask;
    }
}

/* ========================================================================== */
/* Section 2: USB Device Controller (MMIO 0x9c0074xx) Low-Level Helpers       */
/* ========================================================================== */

/* @refactored GM5:0x40365b8f GM1S:0x40357b1a GM1:0x40362e82 */
u32 gm_usb_hw_enable_ep_irq(u32 ep_index) {
    u16 cur = RAM_U16(GM_USB_HW_IRQ_ENABLE_REG);
    u32 ep = ep_index & 0xffffu;
    u32 mask = 0u;

    if (ep <= 4u) {
        mask = 1u << ep;
    }
    RAM_U16(GM_USB_HW_IRQ_ENABLE_REG) = (u16)(cur | mask);
    return mask;
}

/* @refactored GM5:0x40365bbf GM1S:0x40357b4a GM1:0x40362eb2 */
u32 gm_usb_hw_select_ep(u32 ep_index) {
    RAM_U16(GM_USB_HW_EP_INDEX_REG) = (u16)ep_index;
    return ep_index;
}

/* @refactored GM5:0x40365dc5 GM1S:0x40357d50 GM1:0x403630b8 */
u32 gm_usb_hw_read_tx_csr(u32 ep_index) {
    RAM_U16(GM_USB_HW_EP_INDEX_REG) = (u16)ep_index;
    return (u32)RAM_U16(GM_USB_HW_TX_CSR_REG);
}

/* @refactored GM5:0x40365dfa GM1S:0x40357d85 GM1:0x403630ed */
u32 gm_usb_hw_read_rx_csr(u32 ep_index) {
    RAM_U16(GM_USB_HW_EP_INDEX_REG) = (u16)ep_index;
    return (u32)RAM_U16(GM_USB_HW_RX_CSR_REG);
}

/* @refactored GM5:0x40365dd4 GM1S:0x40357d5f GM1:0x403630c7 */
u32 gm_usb_hw_write_tx_csr(u32 ep_index, u32 value) {
    RAM_U16(GM_USB_HW_EP_INDEX_REG) = (u16)ep_index;
    RAM_U16(GM_USB_HW_TX_CSR_REG) = (u16)value;
    return ep_index & 0xffffu;
}

/* @refactored GM5:0x40365e09 GM1S:0x40357d94 GM1:0x403630fc */
u32 gm_usb_hw_write_rx_csr(u32 ep_index, u32 value) {
    RAM_U16(GM_USB_HW_EP_INDEX_REG) = (u16)ep_index;
    RAM_U16(GM_USB_HW_RX_CSR_REG) = (u16)value;
    return ep_index & 0xffffu;
}

/* @refactored GM5:0x40366039 GM1S:0x40357fc4 GM1:0x4036332c */
u32 gm_usb_hw_identity(u32 value) {
    return value;
}

/* @refactored GM5:0x40366372 GM1S:0x403582fd GM1:0x40363665 */
u32 gm_usb_hw_get_ep_max_packet(u32 ep_index) {
    RAM_U16(GM_USB_HW_EP_INDEX_REG) = (u16)(ep_index & 0xffu);
    u16 cfg = RAM_U16(GM_USB_HW_EP_CONFIG_REG);
    return (u32)(((cfg & 0x0ff0u) >> 4) << 3);
}

/* @refactored GM5:0x403667b6 GM1S:0x40358741 GM1:0x40363aa9 */
u32 gm_usb_hw_flush_ep_fifo(u32 ep_index) {
    u16 rx_bytes = 0u;
    u16 saved_ep = RAM_U16(GM_USB_HW_EP_INDEX_REG);

    RAM_U16(GM_USB_HW_EP_INDEX_REG) = (u16)ep_index;
    if ((RAM_U16(GM_USB_HW_EP_CONFIG_REG) & 1u) == 0u) {
        if ((RAM_U16(GM_USB_HW_TX_CSR_REG) & 3u) != 0u) {
            RAM_U16(GM_USB_HW_TX_CSR_REG) = (u16)(RAM_U16(GM_USB_HW_TX_CSR_REG) | 0x0800u);
        }
    } else {
        if ((RAM_U16(GM_USB_HW_RX_CSR_REG) & 3u) != 0u) {
            rx_bytes = RAM_U16(GM_USB_HW_RX_COUNT_REG);
            RAM_U16(GM_USB_HW_RX_CSR_REG) = (u16)(RAM_U16(GM_USB_HW_RX_CSR_REG) | 0x0800u);
        }
    }
    RAM_U16(GM_USB_HW_EP_INDEX_REG) = saved_ep;
    return (u32)rx_bytes;
}

/* @refactored GM5:0x403644ea */
u32 gm_usb_hw_ep2_tx_fifo_write(u32 byte_len, const u8 *src_buf, u16 *out_written) {
    bool split_second_pkt = false;
    u32 total_len = byte_len & 0xffffu;
    u32 chunk_len = total_len;

    *out_written = 0u;
    RAM_U16(GM_USB_HW_EP_INDEX_REG) = 2u;
    u32 tx_csr = gm_usb_hw_read_tx_csr(2u);
    if ((tx_csr & 1u) != 0u) {
        return 0u;
    }

    RAM_U16(GM_USB_HW_EP_INDEX_REG) = 2u;
    u32 max_pkt = (u32)(((RAM_U16(GM_USB_HW_EP_CONFIG_REG) & 0x0ff0u) >> 4) << 3);
    if (total_len > max_pkt) {
        if ((tx_csr & 2u) == 0u) {
            split_second_pkt = true;
        }
        chunk_len = max_pkt;
    }

    for (;;) {
        u32 cur_len = chunk_len & 0xffffu;
        u32 tail_rem = 0u;

        if (cur_len < 4u) {
            if ((cur_len & 1u) != 0u) {
                u32 halfwords = (cur_len + 1u) >> 1;
                for (u32 i = 0u; i < halfwords; i++) {
                    RAM_U16(GM_USB_HW_EP2_FIFO_REG) = FIELD_U16(src_buf, 0);
                    src_buf += 2;
                    RAM_U32(GM_USB_TX_OFFSET) += 2u;
                    *out_written = (u16)(*out_written + 2u);
                }
                RAM_U32(GM_USB_TX_OFFSET) -= 1u;
                *out_written = (u16)(*out_written - 1u);
            } else {
                u32 halfwords = cur_len >> 1;
                for (u32 i = 0u; i < halfwords; i++) {
                    RAM_U16(GM_USB_HW_EP2_FIFO_REG) = FIELD_U16(src_buf, 0);
                    src_buf += 2;
                    RAM_U32(GM_USB_TX_OFFSET) += 2u;
                    *out_written = (u16)(*out_written + 2u);
                }
            }
            tail_rem = cur_len;
        } else {
            tail_rem = cur_len & 3u;
            u32 words = cur_len >> 2;
            for (u32 i = 0u; i < words; i++) {
                RAM_U16(GM_USB_HW_EP2_FIFO_REG) = FIELD_U16(src_buf, 0);
                RAM_U16(GM_USB_HW_EP2_FIFO_REG) = FIELD_U16(src_buf, 2);
                src_buf += 4;
            }
            RAM_U32(GM_USB_TX_OFFSET) += words * 4u;
            *out_written = (u16)(*out_written + (u16)(words * 4u));

            u32 tail_halfwords = (tail_rem + 1u) >> 1;
            for (u32 i = 0u; i < tail_halfwords; i++) {
                RAM_U16(GM_USB_HW_EP2_FIFO_REG) = FIELD_U16(src_buf, 0);
                src_buf += 2;
            }
            RAM_U32(GM_USB_TX_OFFSET) += tail_rem;
            *out_written = (u16)(*out_written + (u16)tail_rem);
        }

        RAM_U16(GM_USB_HW_EP_INDEX_REG) = 2u;
        u32 commit_flags = ((tail_rem & 1u) == 0u) ? 1u : 5u;
        gm_usb_hw_write_tx_csr(2u, commit_flags);

        if (RAM_U32(GM_USB_TX_LEN) <= RAM_U32(GM_USB_TX_OFFSET)) {
            if (RAM_S8(GM_USB_TX_DONE_FLAG) == 1 || RAM_S32(GM_USB_TX_DONE_ALT_FLAG) == 1) {
                RAM_U16(GM_USB_IO_STATE) = 0x50u;
            } else {
                RAM_U16(GM_USB_IO_STATE) = 7u;
                RAM_U32(GM_USB_TX_OFFSET) = 0u;
            }
        }

        if (!split_second_pkt) {
            return 1u;
        }
        split_second_pkt = false;
        RAM_U16(GM_USB_HW_EP_INDEX_REG) = 2u;
        u32 next_max_pkt = (u32)(((RAM_U16(GM_USB_HW_EP_CONFIG_REG) & 0x0ff0u) >> 4) << 3);
        chunk_len = total_len - next_max_pkt;
    }
}

/* @refactored GM5:0x40363756 GM1S:0x403556e1 GM1:0x40360a49 */
u32 gm_usb_ep_mark_active_flag(u32 ep_index) {
    if ((ep_index & 0xffu) < 9u) {
        u32 entry_addr = GM_USB_EP_STATE_TABLE + (ep_index & 0x0fu) * 4u;
        u32 state = RAM_U32(entry_addr);
        if ((state & 0x00ff0000u) != 0u) {
            RAM_U32(entry_addr) = state | 0x0100u;
        }
    }
    return 0u;
}

/* ========================================================================== */
/* Section 3: USB Descriptor Strings & Disconnect / Reset Phase Handlers      */
/* ========================================================================== */

/* @refactored GM5:0x403630cf GM1S:0x4035505a */
u32 gm_usb_msc_notify_event(void) {
    return gm_fw_msc_post_notice(0x12u, 1u, 0x32u);
}

/* @refactored GM1:0x403603c2 */
u32 gm_usb_msc_notify_event_gm1(void) {
    return gm_fw_msc_post_notice(0x13u, 1u, 0x32u);
}

/* @refactored GM5:0x4036315c */
u32 gm_usb_desc_get_vendor_string(u32 prefer_long, char *out_buf) {
    char raw_vendor[36];
    const char *src = (const char *)(uintptr_t)GM_DESC_VENDOR_STR_ADDR;
    u32 len = 0u;

    gm_fw_memset(0u, 0x12u, raw_vendor);
    while (src[len] != '\0' && len < 0x12u) {
        raw_vendor[len] = src[len];
        len++;
    }

    u32 vendor_kind = 1u;
    if (gm_fw_strncmp(9u, raw_vendor, (const char *)(uintptr_t)GM_ROM_DESC_VENDOR_PANASONIC) != 0) {
        vendor_kind = 2u;
        if (gm_fw_strncmp(5u, raw_vendor, (const char *)(uintptr_t)GM_ROM_DESC_VENDOR_LEICA) != 0) {
            vendor_kind = 0u;
        }
    }

    const char *selected;
    if (vendor_kind == 1u) {
        selected = ((prefer_long & 0xffu) == 0u)
                       ? (const char *)(uintptr_t)GM_ROM_DESC_VENDOR_SHORT
                       : (const char *)(uintptr_t)GM_ROM_DESC_VENDOR_PANASONIC;
    } else if (vendor_kind == 2u) {
        selected = (const char *)(uintptr_t)GM_ROM_DESC_VENDOR_LEICA;
    } else {
        selected = (const char *)(uintptr_t)GM_ROM_DESC_VENDOR_FALLBACK;
    }
    return gm_fw_strcpy(out_buf, selected);
}

/* @refactored GM5:0x403631fa GM1S:0x40355185 */
u32 gm_usb_desc_get_product_string(char *out_buf) {
    const char *src = (const char *)(uintptr_t)GM_DESC_PRODUCT_STR_ADDR;
    u32 i = 0u;

    while (src[i] != '\0' && i < 0x1au) {
        out_buf[i] = src[i];
        i++;
    }
    out_buf[i] = '\0';
    return 0u;
}

/* @refactored GM1:0x403604ed */
u32 gm_usb_desc_get_product_string_gm1(char *out_buf) {
    const char *src = (const char *)(uintptr_t)GM1_DESC_PRODUCT_STR_ADDR;
    u32 i = 0u;

    while (src[i] != '\0' && i < 0x0cu) {
        out_buf[i] = src[i];
        i++;
    }
    out_buf[i] = '\0';
    return 0u;
}

/* @refactored GM5:0x40369828 */
u32 gm_usb_handle_disconnect_phase10(void) {
    RAM_U16(GM_USB_PREV_PHASE) = RAM_U16(GM_USB_PHASE);
    RAM_U16(GM_USB_PHASE) = 10u;
    u32 result = 10u;

    if (RAM_S16(GM_USB_CONNECT_MODE) == 2) {
        if (RAM_S16(GM_USB_DISCONNECT_NOTIFIED) == 0) {
            result = (u32)RAM_U8(GM_USB_DISCONNECT_MODE);
            if (result != 2u) {
                gm_usb_msc_notify_event();
                RAM_U16(GM_USB_DISCONNECT_AUX) = 0u;
                if ((RAM_U16(GM_USB_PREVENT_STATE) & 0x0fu) == 0u) {
                    RAM_U16(GM_USB_REMOVAL_LOCK_STATUS) = 4u;
                }
                RAM_U32(GM_USB_NOTIFY_EVENT_10) = 0x00020000u;
                gm_usb_broadcast_callbacks(5u, GM_USB_NOTIFY_EVENT_10);
                result = 1u;
                RAM_S16(GM_USB_DISCONNECT_NOTIFIED) = 1;
            }
        } else {
            result = 0u;
            RAM_U16(GM_USB_DISCONNECT_AUX) = 0u;
        }
    }
    return result;
}

/* @refactored GM5:0x403698a6 */
u32 gm_usb_handle_reset_phase11(void) {
    RAM_U16(GM_USB_PREV_PHASE) = RAM_U16(GM_USB_PHASE);
    RAM_U16(GM_USB_RESET_PENDING_FLAG) = 1u;
    RAM_U16(GM_USB_PHASE) = 11u;
    u32 result = 11u;

    if (RAM_S16(GM_USB_CONNECT_MODE) == 2) {
        if (RAM_S16(GM_USB_DISCONNECT_NOTIFIED) == 0) {
            gm_usb_msc_notify_event();
            RAM_U16(GM_USB_DISCONNECT_AUX) = 0u;
            RAM_U32(GM_USB_NOTIFY_EVENT_11) = 0x00020000u;
            result = gm_usb_broadcast_callbacks(5u, GM_USB_NOTIFY_EVENT_11);
            RAM_S16(GM_USB_DISCONNECT_NOTIFIED) = 1;
        } else {
            result = 0u;
            RAM_U16(GM_USB_DISCONNECT_AUX) = 0u;
        }
    }
    return result;
}


/* ========================================================================== */
/* Section 4: USB Mass Storage Bulk-Only Transport (BOT) & SCSI Engine        */
/* ========================================================================== */

/* @refactored GM5:0x40367477 GM1S:0x40359402 GM1:0x4036476a */
u32 gm_usb_scsi_get_media_state(void) {
    return (u32)RAM_U16(GM_USB_MEDIA_STATE);
}

/* @refactored GM5:0x40367480 GM1S:0x4035940b GM1:0x40364773 */
u32 gm_usb_scsi_set_media_state(u32 state) {
    RAM_U16(GM_USB_MEDIA_STATE) = (u16)state;
    return state;
}

/* @refactored GM5:0x40367489 GM1S:0x40359414 GM1:0x4036477c */
u32 gm_usb_scsi_transition_media_state(u32 next_state) {
    u32 target = next_state & 0xffffu;
    u16 cur = RAM_U16(GM_USB_MEDIA_STATE);

    if (target == 0u ||
        (target == 1u && cur == 0u) ||
        target == 3u ||
        target == 4u ||
        (target == 2u && cur == 1u)) {
        RAM_U16(GM_USB_MEDIA_STATE) = (u16)target;
    }
    return (u32)RAM_U16(GM_USB_MEDIA_STATE);
}

/* @refactored GM5:0x403674c5 GM1S:0x40359450 GM1:0x403647b8 */
u32 gm_usb_scsi_set_sense(u32 sense_code) {
    u32 code = sense_code & 0xffffu;
    u32 ascq = 0u;

    switch (code) {
    case 0u:
        RAM_U16(GM_USB_SENSE_KEY) = 0u;
        RAM_U16(GM_USB_SENSE_ASC) = 0u;
        break;
    case 1u:
        RAM_U16(GM_USB_SENSE_KEY) = 5u;
        RAM_U16(GM_USB_SENSE_ASC) = 0x20u;
        break;
    case 2u:
        RAM_U16(GM_USB_SENSE_KEY) = 5u;
        RAM_U16(GM_USB_SENSE_ASC) = 0x26u;
        ascq = 2u;
        break;
    case 3u:
        RAM_U16(GM_USB_SENSE_KEY) = 5u;
        RAM_U16(GM_USB_SENSE_ASC) = 0x24u;
        break;
    case 0x101u:
        RAM_U16(GM_USB_SENSE_KEY) = 3u;
        RAM_U16(GM_USB_SENSE_ASC) = 0x30u;
        ascq = 1u;
        break;
    case 0x102u:
        RAM_U16(GM_USB_SENSE_KEY) = 2u;
        RAM_U16(GM_USB_SENSE_ASC) = 0x3au;
        break;
    case 0x103u:
        RAM_U16(GM_USB_SENSE_KEY) = 6u;
        RAM_U16(GM_USB_SENSE_ASC) = 0x29u;
        break;
    case 0x104u:
        RAM_U16(GM_USB_SENSE_KEY) = 6u;
        RAM_U16(GM_USB_SENSE_ASC) = 0x28u;
        break;
    default:
        return code;
    }

    RAM_U16(GM_USB_SENSE_ASCQ) = (u16)ascq;
    return ascq;
}

/* @refactored GM5:0x40368ad5 GM5:0x40368aef GM1S:0x4035aa60 GM1S:0x4035aa7a GM1:0x40365dc8 GM1:0x40365de2 */
u32 gm_usb_scsi_set_illegal_cmd_sense(void) {
    RAM_U16(GM_USB_SENSE_KEY) = 5u;
    RAM_U16(GM_USB_SENSE_ASC) = 0x20u;
    RAM_U16(GM_USB_SENSE_ASCQ) = 0u;
    return 0u;
}

/* @refactored GM5:0x40368b7d GM1S:0x4035ab08 GM1:0x40365e70 */
u32 gm_usb_scsi_check_cdb_byte1_bit1(void) {
    bool valid = (RAM_U8(GM_USB_CBW_CDB_BASE + 1u) & 2u) != 2u;

    if (valid) {
        RAM_U16(GM_USB_SENSE_KEY) = 0u;
        RAM_U16(GM_USB_SENSE_ASC) = 0u;
    } else {
        RAM_U16(GM_USB_SENSE_KEY) = 5u;
        RAM_U16(GM_USB_SENSE_ASC) = 0x24u;
    }
    RAM_U16(GM_USB_SENSE_ASCQ) = 0u;
    return valid ? 1u : 0u;
}

/* @refactored GM5:0x40368d77 GM1S:0x4035ad02 GM1:0x4036606a */
u32 gm_usb_scsi_check_media_attention(void) {
    if (RAM_S32(GM_USB_MEDIA_TOTAL_BLOCKS) != 0 && RAM_S32(GM_USB_MEDIA_BLOCK_SIZE) != 0) {
        RAM_U16(GM_USB_MEDIA_ATTENTION) = 1u;
    }

    u16 attention = RAM_U16(GM_USB_MEDIA_ATTENTION);
    if ((attention & 0x20u) == 0x20u) {
        RAM_U16(GM_USB_SENSE_KEY) = 2u;
        RAM_U16(GM_USB_SENSE_ASC) = 0x3au;
    } else if ((attention & 0x10u) == 0x10u) {
        RAM_U16(GM_USB_SENSE_KEY) = 6u;
        RAM_U16(GM_USB_SENSE_ASC) = 0x29u;
        RAM_U16(GM_USB_MEDIA_ATTENTION) = 0u;
    } else if ((attention & 1u) == 0u) {
        RAM_U16(GM_USB_SENSE_KEY) = 2u;
        RAM_U16(GM_USB_SENSE_ASC) = 0x3au;
    } else {
        if ((attention & 3u) != 3u) {
            return 1u;
        }
        RAM_U16(GM_USB_SENSE_KEY) = 6u;
        RAM_U16(GM_USB_SENSE_ASC) = 0x28u;
        RAM_U16(GM_USB_MEDIA_ATTENTION) = 1u;
    }

    RAM_U16(GM_USB_SENSE_ASCQ) = 0u;
    return 0u;
}

/* @refactored GM5:0x40366f00 GM1S:0x40358e8b GM1:0x403641f3 */
u32 gm_usb_bot_build_csw(u32 tag, u32 residue, u8 *out_buf, u32 status) {
    gm_fw_strcpy(PTR32(GM_USB_CSW_SIG_BUF), (const char *)(uintptr_t)GM_ROM_CSW_SIGNATURE_STR);

    const u8 *sig = U8_PTR(GM_USB_CSW_SIG_BUF);
    for (u32 i = 0u; i < 4u; i++) {
        out_buf[i] = sig[i];
    }
    write_le32(out_buf + 4, tag);
    write_le32(out_buf + 8, residue);
    out_buf[12] = (u8)status;

    RAM_U32(GM_USB_TX_LEN) = 13u;
    RAM_U32(GM_USB_TX_OFFSET) = 0u;
    return 0u;
}

/* @refactored GM5:0x40366e69 */
u32 gm_usb_bot_finish_and_send_csw(u32 action) {
    u32 mode = action & 0xffffu;
    u32 next_io_state;

    switch (mode) {
    case 0u: {
        u32 csw_ret = gm_usb_bot_build_csw(RAM_U32(GM_USB_CSW_TAG),
                                           RAM_U32(GM_USB_CSW_RESIDUE),
                                           U8_PTR(GM_USB_TX_BUF),
                                           (u32)RAM_U8(GM_USB_CSW_STATUS));
        gm_usb_csw_send(csw_ret, PTR32(GM_USB_TX_BUF));
        next_io_state = 0u;
        break;
    }
    case 1u:
        gm_usb_bot_build_csw(RAM_U32(GM_USB_CSW_TAG),
                             RAM_U32(GM_USB_CSW_RESIDUE),
                             U8_PTR(GM_USB_TX_BUF),
                             (u32)RAM_U8(GM_USB_CSW_STATUS));
        next_io_state = 0x53u;
        break;
    case 2u:
        gm_usb_ep_stall(2u);
        gm_usb_bot_build_csw(RAM_U32(GM_USB_CSW_TAG),
                             RAM_U32(GM_USB_CSW_RESIDUE),
                             U8_PTR(GM_USB_TX_BUF),
                             (u32)RAM_U8(GM_USB_CSW_STATUS));
        next_io_state = 0x53u;
        break;
    case 3u:
        gm_usb_ep_stall(1u);
        gm_usb_bot_build_csw(RAM_U32(GM_USB_CSW_TAG),
                             RAM_U32(GM_USB_CSW_RESIDUE),
                             U8_PTR(GM_USB_TX_BUF),
                             (u32)RAM_U8(GM_USB_CSW_STATUS));
        next_io_state = 0x53u;
        break;
    case 4u:
        gm_usb_ep_stall(1u);
        gm_usb_ep_stall(2u);
        gm_usb_bot_build_csw(RAM_U32(GM_USB_CSW_TAG),
                             RAM_U32(GM_USB_CSW_RESIDUE),
                             U8_PTR(GM_USB_TX_BUF),
                             (u32)RAM_U8(GM_USB_CSW_STATUS));
        next_io_state = 0x53u;
        break;
    case 5u: {
        gm_usb_ep_stall(1u);
        u32 csw_ret = gm_usb_bot_build_csw(RAM_U32(GM_USB_CSW_TAG),
                                           RAM_U32(GM_USB_CSW_RESIDUE),
                                           U8_PTR(GM_USB_TX_BUF),
                                           (u32)RAM_U8(GM_USB_CSW_STATUS));
        gm_usb_csw_send(csw_ret, PTR32(GM_USB_TX_BUF));
        next_io_state = 0u;
        break;
    }
    case 6u:
        gm_usb_ep_stall(1u);
        return gm_usb_ep_stall(2u);
    default:
        return mode;
    }

    RAM_U16(GM_USB_IO_STATE) = (u16)next_io_state;
    return next_io_state;
}

/* @refactored GM5:0x40366f5d */
u32 gm_usb_bot_drain_out_residue(u32 stall_mode, u32 expected_len) {
    u32 mode = stall_mode & 0xffu;

    if (expected_len == 0u) {
        if (mode == 2u) {
            gm_usb_ep_stall(1u);
            return 1u;
        }
        return 0u;
    }

    RAM_U16(GM_USB_HW_EP_INDEX_REG) = 1u;
    u16 ep_cfg = RAM_U16(GM_USB_HW_EP_CONFIG_REG);
    u32 rx_csr = gm_usb_hw_read_rx_csr(1u);
    u32 double_max_pkt = (u32)(((ep_cfg & 0x0ff0u) >> 4) << 4);

    if (expected_len <= double_max_pkt) {
        if ((rx_csr & 3u) != 0u) {
            u32 flushed = gm_usb_hw_flush_ep_fifo(1u) & 0xffffu;
            if (expected_len <= flushed) {
                if (mode == 2u) {
                    gm_usb_ep_stall(1u);
                    return 0x101u;
                }
                return 0x100u;
            }
            u32 flushed2 = gm_usb_hw_flush_ep_fifo(1u) & 0xffffu;
            if (flushed2 == 0u || mode != 0u) {
                gm_usb_ep_stall(1u);
                return 0x101u;
            }
            return 0x100u;
        }
        if (mode == 0u) {
            return 0u;
        }
    }

    gm_usb_ep_stall(1u);
    return 1u;
}

/* @refactored GM5:0x40369808 */
u32 gm_usb_bot_send_zero_residue_csw(u32 status, void *csw_buf) {
    u32 build_ret = gm_usb_csw_build(RAM_U32(GM_USB_CBW_TAG), 0u, csw_buf, status & 0xffu);
    gm_usb_csw_send(build_ret, csw_buf);
    RAM_U16(GM_USB_IO_STATE) = 0u;
    return 0u;
}

/* @refactored GM5:0x40366fec */
u32 gm_usb_scsi_dispatch_cdb(void) {
    u32 opcode = (u32)RAM_U8(GM_USB_CBW_CDB_BASE);

    if (opcode < 0xe6u) {
        u32 target = gm_hash_table_lookup(GM_ROM_SCSI_HASH_TABLE, 0x1fu, opcode + 1u);
        if (target != 0u) {
            return ((lumix_u32_fn0_t)(uintptr_t)target)();
        }
    }

    RAM_U8(GM_USB_CSW_STATUS) = 1u;
    RAM_U32(GM_USB_CSW_RESIDUE) = RAM_U32(GM_USB_CBW_DATA_LEN);
    gm_usb_scsi_set_sense(1u);

    u32 bot_action = 0u;
    if ((RAM_U8(GM_USB_CBW_FLAGS) & 0x80u) == 0x80u ||
        (gm_usb_bot_drain_out_residue(1u, RAM_U32(GM_USB_CBW_DATA_LEN)) & 0xffu) == 1u) {
        bot_action = 2u;
    }
    gm_usb_bot_finish_and_send_csw(bot_action);
    gm_usb_irq_enable(0u);
    return 1u;
}

/* @refactored GM5:0x403673a9 */
u32 gm_usb_scsi_cmd_test_unit_ready(void) {
    RAM_U32(GM_USB_CSW_TAG) = RAM_U32(GM_USB_CBW_TAG);
    RAM_U32(GM_USB_CSW_RESIDUE) = RAM_U32(GM_USB_CBW_DATA_LEN);
    RAM_U8(GM_USB_CSW_STATUS) = 0u;

    if (RAM_U32(GM_USB_CBW_DATA_LEN) != 0u) {
        RAM_U8(GM_USB_CSW_STATUS) = 1u;
        gm_usb_scsi_set_sense(2u);
        if ((RAM_U8(GM_USB_CBW_FLAGS) & 0x80u) == 0x80u) {
            gm_usb_bot_finish_and_send_csw(2u);
        } else {
            u32 drain = gm_usb_bot_drain_out_residue(1u, RAM_U32(GM_USB_CBW_DATA_LEN));
            gm_usb_bot_finish_and_send_csw(((drain & 0xffu) == 1u) ? 2u : 0u);
        }
        return 0u;
    }

    s16 media_state = RAM_S16(GM_USB_MEDIA_STATE);
    u32 sense_code;
    if (media_state == 0 || media_state == 4) {
        sense_code = 0x102u;
    } else if (media_state == 1) {
        sense_code = 0x103u;
    } else if (media_state == 2) {
        gm_usb_scsi_set_sense(0u);
        gm_usb_bot_finish_and_send_csw(0u);
        return 1u;
    } else {
        sense_code = 0x101u;
    }

    RAM_U8(GM_USB_CSW_STATUS) = 1u;
    gm_usb_scsi_set_sense(sense_code);
    gm_usb_bot_finish_and_send_csw(0u);
    return 0u;
}

/* @refactored GM5:0x40367572 */
u32 gm_usb_scsi_cmd_request_sense(u8 *out_buf) {
    u8 sense_buf[0x40];
    u16 alloc_len = (u16)out_buf[0x13];

    RAM_U32(GM_USB_CSW_TAG) = RAM_U32(GM_USB_CBW_TAG);
    RAM_U8(GM_USB_CSW_STATUS) = 0u;
    RAM_U32(GM_USB_CSW_RESIDUE) = 0u;

    if (RAM_U32(GM_USB_CBW_DATA_LEN) == 0u) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        RAM_U32(GM_USB_CSW_RESIDUE) = RAM_U32(GM_USB_CBW_DATA_LEN);
        gm_usb_scsi_set_sense(2u);
        return 0u;
    }

    if ((RAM_U8(GM_USB_CBW_FLAGS) & 0x80u) != 0x80u) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        RAM_U32(GM_USB_CSW_RESIDUE) = RAM_U32(GM_USB_CBW_DATA_LEN);
        gm_usb_scsi_set_sense(2u);
        gm_usb_bot_drain_out_residue(1u, RAM_U32(GM_USB_CBW_DATA_LEN));
        return 0u;
    }

    gm_fw_memset(0u, sizeof(sense_buf), sense_buf);
    sense_buf[0] = 0x70u;
    sense_buf[2] = (u8)RAM_U16(GM_USB_SENSE_KEY);
    sense_buf[7] = 0x0au;
    sense_buf[12] = (u8)RAM_U16(GM_USB_SENSE_ASC);
    sense_buf[13] = (u8)RAM_U16(GM_USB_SENSE_ASCQ);

    u32 sense_len = (u32)sense_buf[7] + 8u;
    for (u32 i = 0u; i < sense_len; i++) {
        out_buf[i] = sense_buf[i];
    }

    if (alloc_len > sense_len) {
        alloc_len = (u16)sense_len;
    }
    RAM_U32(GM_USB_TX_LEN) = (u32)alloc_len;
    RAM_U32(GM_USB_TX_OFFSET) = 0u;
    gm_usb_scsi_transition_media_state(2u);

    u32 cbw_len = RAM_U32(GM_USB_CBW_DATA_LEN);
    u32 tx_len = RAM_U32(GM_USB_TX_LEN);
    if (tx_len < cbw_len) {
        RAM_U8(GM_USB_CSW_STATUS) = 0u;
        RAM_U32(GM_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
    } else if (cbw_len < tx_len) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        RAM_U32(GM_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
        gm_usb_scsi_set_sense(2u);
        RAM_U32(GM_USB_TX_LEN) = 0u;
        return 0u;
    }

    gm_usb_scsi_set_sense(0u);
    return 1u;
}

/* @refactored GM5:0x40367826 */
u32 gm_usb_scsi_build_std_inquiry(u8 *out_buf) {
    char scratch[20];
    u8 inquiry[36];
    char rev_buf[4];

    gm_fw_memset(0u, 0x11u, scratch);
    inquiry[0] = 0x00u;
    inquiry[1] = 0x80u;
    inquiry[2] = 0x05u;
    inquiry[3] = 0x02u;
    inquiry[4] = 0x1fu;
    inquiry[5] = 0x00u;
    inquiry[6] = 0x00u;
    inquiry[7] = 0x00u;

    gm_usb_desc_get_vendor_string(0u, scratch);
    u32 vendor_len = gm_fw_strlen(scratch) & 0xffffu;
    while (vendor_len < 8u) {
        scratch[vendor_len] = ' ';
        vendor_len++;
    }
    gm_fw_memcpy(8u, inquiry + 8, scratch);

    const char *prod_src = (const char *)(uintptr_t)GM_DESC_PRODUCT_STR_ADDR;
    u32 prod_len = 0u;
    while (prod_src[prod_len] != '\0' && prod_len < 0x1au) {
        scratch[prod_len] = prod_src[prod_len];
        prod_len++;
    }
    scratch[prod_len] = '\0';

    u32 padded_prod = gm_fw_strlen(scratch) & 0xffffu;
    while (padded_prod < 16u) {
        scratch[padded_prod] = ' ';
        padded_prod++;
    }
    gm_fw_memcpy(16u, inquiry + 16, scratch);

    u32 fw_rev_bcd = (u32)RAM_U16(GM_ROM_FW_REV_BCD_ADDR);
    const char *rev_src;
    if (fw_rev_bcd < 0x101u) {
        rev_src = "0100";
    } else {
        u32 nib0 = (fw_rev_bcd >> 12) & 0x0fu;
        u32 nib1 = (fw_rev_bcd >> 8) & 0x0fu;
        u32 nib2 = (fw_rev_bcd >> 4) & 0x0fu;
        rev_buf[0] = (char)((nib0 < 10u) ? (nib0 + '0') : (nib0 + '7'));
        rev_buf[1] = (char)((nib1 < 10u) ? (nib1 + '0') : (nib1 + '7'));
        rev_buf[2] = (char)((nib2 < 10u) ? (nib2 + '0') : (nib2 + '7'));
        rev_buf[3] = '0';
        rev_src = rev_buf;
    }
    gm_fw_memcpy(4u, inquiry + 32, rev_src);

    u32 total_len = (u32)inquiry[4] + 5u;
    for (u32 i = 0u; i < total_len; i++) {
        out_buf[i] = inquiry[i];
    }
    return total_len;
}

/* @refactored GM5:0x40367959 GM1S:0x403598e4 GM1:0x40364c4c */
u32 gm_usb_scsi_build_vpd_supported(u8 *out_buf) {
    u8 vpd[6];

    vpd[0] = 0x00u;
    vpd[1] = 0x00u;
    vpd[2] = 0x00u;
    vpd[3] = 0x02u;
    vpd[4] = 0x80u;
    vpd[5] = 0x83u;
    for (u32 i = 0u; i < 6u; i++) {
        out_buf[i] = vpd[i];
    }
    return 6u;
}

/* @refactored GM5:0x4036798f GM1S:0x4035991a GM1:0x40364c82 */
u32 gm_usb_scsi_build_vpd_dev_id(u8 *out_buf) {
    u8 vpd[16];

    vpd[0] = 0x00u;
    vpd[1] = 0x83u;
    vpd[2] = 0x00u;
    vpd[3] = 0x0cu;
    vpd[4] = 0xf1u;
    vpd[5] = 0x02u;
    vpd[6] = 0x00u;
    vpd[7] = 0x08u;
    vpd[8] = 0x00u;
    vpd[9] = 0x80u;
    vpd[10] = 0x45u;
    vpd[11] = 0x00u;
    vpd[12] = 0x00u;
    vpd[13] = 0x00u;
    vpd[14] = 0x00u;
    vpd[15] = 0x00u;
    for (u32 i = 0u; i < 16u; i++) {
        out_buf[i] = vpd[i];
    }
    return 16u;
}

/* @refactored GM5:0x403679f0 GM1S:0x4035997b */
u32 gm_usb_scsi_build_vpd_serial(u8 *out_buf) {
    u8 vpd[0x24];
    const u8 *serial_src = U8_PTR(GM_SETTINGS_BANK2_BASE);

    vpd[0] = 0x00u;
    vpd[1] = 0x80u;
    vpd[2] = 0x00u;
    vpd[3] = 0x1fu;
    for (u32 i = 0u; i < 18u; i++) {
        vpd[4u + i] = '0';
    }
    for (u32 i = 0u; i < 13u; i++) {
        vpd[22u + i] = serial_src[i];
    }
    vpd[35] = 0x00u;

    for (u32 i = 0u; i < 0x23u; i++) {
        out_buf[i] = vpd[i];
    }
    return 0x23u;
}

/* @refactored GM1:0x40364ce3 */
u32 gm_usb_scsi_build_vpd_serial_gm1(u8 *out_buf) {
    u8 vpd[0x24];
    const u8 *serial_src = U8_PTR(GM1_VPD_SERIAL_ADDR);

    vpd[0] = 0x00u;
    vpd[1] = 0x80u;
    vpd[2] = 0x00u;
    vpd[3] = 0x1fu;
    for (u32 i = 0u; i < 18u; i++) {
        vpd[4u + i] = '0';
    }
    for (u32 i = 0u; i < 13u; i++) {
        vpd[22u + i] = serial_src[i];
    }
    vpd[35] = 0x00u;

    for (u32 i = 0u; i < 0x23u; i++) {
        out_buf[i] = vpd[i];
    }
    return 0x23u;
}

/* @refactored GM5:0x403676d1 */
u32 gm_usb_scsi_cmd_inquiry(u8 *out_buf) {
    u32 alloc_len = (u32)RAM_U8(GM_USB_CBW_CDB_BASE + 4u);

    RAM_U32(GM_USB_CSW_TAG) = RAM_U32(GM_USB_CBW_TAG);
    RAM_U8(GM_USB_CSW_STATUS) = 0u;
    RAM_U32(GM_USB_CSW_RESIDUE) = 0u;

    if (RAM_U32(GM_USB_CBW_DATA_LEN) == 0u) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        RAM_U32(GM_USB_CSW_RESIDUE) = RAM_U32(GM_USB_CBW_DATA_LEN);
        gm_usb_scsi_set_sense(2u);
        return 0u;
    }

    if ((RAM_U8(GM_USB_CBW_FLAGS) & 0x80u) != 0x80u) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        RAM_U32(GM_USB_CSW_RESIDUE) = RAM_U32(GM_USB_CBW_DATA_LEN);
        gm_usb_scsi_set_sense(2u);
        gm_usb_bot_drain_out_residue(1u, RAM_U32(GM_USB_CBW_DATA_LEN));
        return 0u;
    }

    u8 evpd = RAM_U8(GM_USB_CBW_CDB_BASE + 1u) & 1u;
    u8 page_code = RAM_U8(GM_USB_CBW_CDB_BASE + 2u);
    u32 resp_len;

    if (evpd == 0u) {
        if (page_code != 0u) {
            RAM_U32(GM_USB_CSW_RESIDUE) = RAM_U32(GM_USB_CBW_DATA_LEN);
            RAM_U8(GM_USB_CSW_STATUS) = 1u;
            gm_usb_scsi_set_sense(3u);
            RAM_U32(GM_USB_TX_LEN) = 0u;
            return 0u;
        }
        resp_len = gm_usb_scsi_build_std_inquiry(out_buf);
    } else if (page_code == 0x00u) {
        resp_len = gm_usb_scsi_build_vpd_supported(out_buf);
    } else if (page_code == 0x80u) {
        resp_len = gm_usb_scsi_build_vpd_serial(out_buf);
    } else if (page_code == 0x83u) {
        resp_len = gm_usb_scsi_build_vpd_dev_id(out_buf);
    } else {
        RAM_U32(GM_USB_CSW_RESIDUE) = RAM_U32(GM_USB_CBW_DATA_LEN);
        RAM_U8(GM_USB_CSW_STATUS) = 1u;
        gm_usb_scsi_set_sense(3u);
        RAM_U32(GM_USB_TX_LEN) = 0u;
        return 0u;
    }

    u32 tx_len = resp_len & 0xffffu;
    if (alloc_len < tx_len) {
        tx_len = alloc_len;
    }
    RAM_U32(GM_USB_TX_LEN) = tx_len;
    RAM_U32(GM_USB_TX_OFFSET) = 0u;

    u32 cbw_len = RAM_U32(GM_USB_CBW_DATA_LEN);
    if (tx_len < cbw_len) {
        RAM_U8(GM_USB_CSW_STATUS) = 0u;
        RAM_U32(GM_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
    } else if (cbw_len < tx_len) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        RAM_U32(GM_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
        gm_usb_scsi_set_sense(2u);
        RAM_U32(GM_USB_TX_LEN) = 0u;
        return 0u;
    }

    gm_usb_scsi_set_sense(0u);
    return 1u;
}

/* @refactored GM5:0x40367a42 */
u32 gm_usb_scsi_cmd_read_capacity_10(u8 *out_buf) {
    u8 cap_buf[32];

    gm_fw_memset(0u, sizeof(cap_buf), cap_buf);
    RAM_U32(GM_USB_CSW_TAG) = RAM_U32(GM_USB_CBW_TAG);
    RAM_U8(GM_USB_CSW_STATUS) = 0u;
    RAM_U32(GM_USB_CSW_RESIDUE) = 0u;

    if (RAM_U32(GM_USB_CBW_DATA_LEN) == 0u) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        RAM_U32(GM_USB_CSW_RESIDUE) = RAM_U32(GM_USB_CBW_DATA_LEN);
        gm_usb_scsi_set_sense(2u);
        return 0u;
    }

    if ((RAM_U8(GM_USB_CBW_FLAGS) & 0x80u) != 0x80u) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        RAM_U32(GM_USB_CSW_RESIDUE) = RAM_U32(GM_USB_CBW_DATA_LEN);
        gm_usb_scsi_set_sense(2u);
        gm_usb_bot_drain_out_residue(1u, RAM_U32(GM_USB_CBW_DATA_LEN));
        return 0u;
    }

    s16 media_state = RAM_S16(GM_USB_MEDIA_STATE);
    if (media_state != 2) {
        u32 sense_code = (media_state == 0 || media_state == 4) ? 0x102u
                         : (media_state == 1)                   ? 0x104u
                                                                : 0x101u;
        RAM_U8(GM_USB_CSW_STATUS) = 1u;
        gm_usb_scsi_set_sense(sense_code);
        return 0u;
    }
    gm_usb_scsi_set_sense(0u);

    u32 last_lba = RAM_U32(GM_USB_MEDIA_TOTAL_BLOCKS) - 1u;
    u32 block_size = RAM_U32(GM_USB_MEDIA_BLOCK_SIZE);
    cap_buf[0] = (u8)(last_lba >> 24);
    cap_buf[1] = (u8)(last_lba >> 16);
    cap_buf[2] = (u8)(last_lba >> 8);
    cap_buf[3] = (u8)last_lba;
    cap_buf[4] = (u8)(block_size >> 24);
    cap_buf[5] = (u8)(block_size >> 16);
    cap_buf[6] = (u8)(block_size >> 8);
    cap_buf[7] = (u8)block_size;

    for (u32 i = 0u; i < 8u; i++) {
        out_buf[i] = cap_buf[i];
    }
    RAM_U32(GM_USB_TX_OFFSET) = 0u;
    RAM_U32(GM_USB_TX_LEN) = 8u;

    u32 cbw_len = RAM_U32(GM_USB_CBW_DATA_LEN);
    if (cbw_len <= 8u) {
        if (cbw_len < 8u) {
            RAM_U8(GM_USB_CSW_STATUS) = 2u;
            RAM_U32(GM_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - 8u));
            gm_usb_scsi_set_sense(2u);
            RAM_U32(GM_USB_TX_LEN) = 0u;
            return 0u;
        }
        gm_usb_scsi_set_sense(0u);
        RAM_U16(GM_USB_MEDIA_ATTENTION) = 1u;
    } else {
        RAM_U8(GM_USB_CSW_STATUS) = 0u;
        RAM_U32(GM_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - 8u));
        gm_usb_scsi_set_sense(0u);
    }
    return 1u;
}

/* @refactored GM5:0x40367bf3 */
u32 gm_usb_scsi_cmd_read_capacity_16(u8 *out_buf) {
    u8 cap_buf[32];

    gm_fw_memset(0u, sizeof(cap_buf), cap_buf);
    RAM_U32(GM_USB_CSW_TAG) = RAM_U32(GM_USB_CBW_TAG);
    RAM_U8(GM_USB_CSW_STATUS) = 0u;
    RAM_U32(GM_USB_CSW_RESIDUE) = 0u;

    if (RAM_U32(GM_USB_CBW_DATA_LEN) == 0u) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        RAM_U32(GM_USB_CSW_RESIDUE) = RAM_U32(GM_USB_CBW_DATA_LEN);
        gm_usb_scsi_set_sense(2u);
        return 0u;
    }

    if ((RAM_U8(GM_USB_CBW_FLAGS) & 0x80u) != 0x80u) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        RAM_U32(GM_USB_CSW_RESIDUE) = RAM_U32(GM_USB_CBW_DATA_LEN);
        gm_usb_scsi_set_sense(2u);
        gm_usb_bot_drain_out_residue(1u, RAM_U32(GM_USB_CBW_DATA_LEN));
        return 0u;
    }

    s16 media_state = RAM_S16(GM_USB_MEDIA_STATE);
    if (media_state != 2) {
        u32 sense_code = (media_state == 0 || media_state == 4) ? 0x102u
                         : (media_state == 1)                   ? 0x104u
                                                                : 0x101u;
        RAM_U8(GM_USB_CSW_STATUS) = 1u;
        gm_usb_scsi_set_sense(sense_code);
        return 0u;
    }
    gm_usb_scsi_set_sense(0u);

    u32 last_lba = RAM_U32(GM_USB_MEDIA_TOTAL_BLOCKS) - 1u;
    u32 block_size = RAM_U32(GM_USB_MEDIA_BLOCK_SIZE);
    cap_buf[4] = (u8)(last_lba >> 24);
    cap_buf[5] = (u8)(last_lba >> 16);
    cap_buf[6] = (u8)(last_lba >> 8);
    cap_buf[7] = (u8)last_lba;
    cap_buf[8] = (u8)(block_size >> 24);
    cap_buf[9] = (u8)(block_size >> 16);
    cap_buf[10] = (u8)(block_size >> 8);
    cap_buf[11] = (u8)block_size;
    cap_buf[16] = 0u;

    for (u32 i = 0u; i < 32u; i++) {
        out_buf[i] = cap_buf[i];
    }
    RAM_U32(GM_USB_TX_OFFSET) = 0u;
    RAM_U32(GM_USB_TX_LEN) = 32u;

    u32 cbw_len = RAM_U32(GM_USB_CBW_DATA_LEN);
    if (cbw_len <= 32u) {
        if (cbw_len < 32u) {
            RAM_U8(GM_USB_CSW_STATUS) = 0u;
            RAM_U32(GM_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - 32u));
            RAM_U32(GM_USB_TX_LEN) = cbw_len;
        }
        gm_usb_scsi_set_sense(0u);
        RAM_U16(GM_USB_MEDIA_ATTENTION) = 1u;
    } else {
        RAM_U8(GM_USB_CSW_STATUS) = 0u;
        RAM_U32(GM_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - 32u));
        gm_usb_scsi_set_sense(0u);
    }
    return 1u;
}

/* @refactored GM5:0x40367dc3 */
u32 gm_usb_scsi_cmd_report_supported_opcodes(u8 *out_buf) {
    u8 opcodes[17];
    u8 cdb_lens[17];
    u8 resp[200];

    const u8 *rom_ops = U8_PTR(GM_ROM_SCSI_SUPP_OPCODES);
    const u8 *rom_lens = U8_PTR(GM_ROM_SCSI_SUPP_CDB_LENS);
    for (u32 i = 0u; i < 17u; i++) {
        opcodes[i] = rom_ops[i];
        cdb_lens[i] = rom_lens[i];
    }

    u16 alloc_len = pack_u16(RAM_U8(GM_USB_CBW_CDB_BASE + 8u),
                             RAM_U8(GM_USB_CBW_CDB_BASE + 9u));
    RAM_U32(GM_USB_CSW_TAG) = RAM_U32(GM_USB_CBW_TAG);
    RAM_U8(GM_USB_CSW_STATUS) = 0u;
    RAM_U32(GM_USB_CSW_RESIDUE) = 0u;

    u32 list_bytes = 0u;
    u8 *entry = resp + 4;
    for (u32 i = 0u; i < 17u; i++) {
        entry[0] = opcodes[i];
        entry[1] = 0u;
        entry[2] = 0u;
        entry[3] = 0u;
        entry[4] = 0u;
        entry[5] = 0u;
        entry[6] = 0u;
        entry[7] = cdb_lens[i];
        entry += 8;
        list_bytes += 8u;
    }

    resp[0] = (u8)(list_bytes >> 24);
    resp[1] = (u8)(list_bytes >> 16);
    resp[2] = (u8)(list_bytes >> 8);
    resp[3] = (u8)list_bytes;

    u32 total_len = list_bytes + 4u;
    for (u32 i = 0u; i < total_len; i++) {
        out_buf[i] = resp[i];
    }
    if (total_len < alloc_len) {
        alloc_len = (u16)total_len;
    }
    RAM_U32(GM_USB_TX_LEN) = (u32)alloc_len;
    RAM_U32(GM_USB_TX_OFFSET) = 0u;
    return 1u;
}

/* @refactored GM5:0x40367ed1 */
u32 gm_usb_scsi_cmd_report_luns(u8 *out_buf) {
    u8 lun_buf[32];

    gm_fw_memset(0u, sizeof(lun_buf), lun_buf);
    u32 cbw_len = RAM_U32(GM_USB_CBW_DATA_LEN);
    RAM_U32(GM_USB_CSW_TAG) = RAM_U32(GM_USB_CBW_TAG);
    RAM_U8(GM_USB_CSW_STATUS) = 0u;
    RAM_U32(GM_USB_CSW_RESIDUE) = 0u;

    if (cbw_len == 0u) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        RAM_U32(GM_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        return 0u;
    }

    if ((RAM_U8(GM_USB_CBW_FLAGS) & 0x80u) != 0x80u) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        RAM_U32(GM_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        gm_usb_bot_drain_out_residue(1u, cbw_len);
        return 0u;
    }

    s16 media_state = RAM_S16(GM_USB_MEDIA_STATE);
    if (media_state != 2) {
        u32 sense_code = (media_state == 0 || media_state == 4) ? 0x102u
                         : (media_state == 1)                   ? 0x104u
                                                                : 0x101u;
        RAM_U8(GM_USB_CSW_STATUS) = 1u;
        gm_usb_scsi_set_sense(sense_code);
        return 0u;
    }
    gm_usb_scsi_set_sense(0u);

    RAM_U16(GM_USB_SENSE_KEY) = 0u;
    RAM_U16(GM_USB_SENSE_ASC) = 0u;
    RAM_U16(GM_USB_SENSE_ASCQ) = 0u;
    if ((gm_usb_scsi_check_media_attention() & 0xffu) == 0u) {
        return 0u;
    }

    lun_buf[3] = 8u;
    u32 tx_len = cbw_len & 0xffffu;
    if (tx_len > 16u) {
        tx_len = 16u;
    }
    RAM_U32(GM_USB_TX_LEN) = tx_len;
    for (u32 i = 0u; i < tx_len; i++) {
        out_buf[i] = lun_buf[i];
    }
    RAM_U32(GM_USB_TX_OFFSET) = 0u;

    if (tx_len < RAM_U32(GM_USB_CBW_DATA_LEN)) {
        RAM_U8(GM_USB_CSW_STATUS) = 0u;
        RAM_U32(GM_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(RAM_U32(GM_USB_CBW_DATA_LEN) - tx_len));
        gm_usb_scsi_set_sense(0u);
    } else if (RAM_U32(GM_USB_CBW_DATA_LEN) < tx_len) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        RAM_U32(GM_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(RAM_U32(GM_USB_CBW_DATA_LEN) - tx_len));
        gm_usb_scsi_set_sense(2u);
        RAM_U32(GM_USB_TX_LEN) = 0u;
        return 0u;
    }
    return 1u;
}

/* @refactored GM5:0x40368051 */
u32 gm_usb_scsi_cmd_send_diagnostic(void) {
    RAM_U32(GM_USB_CSW_TAG) = RAM_U32(GM_USB_CBW_TAG);
    RAM_U32(GM_USB_CSW_RESIDUE) = RAM_U32(GM_USB_CBW_DATA_LEN);
    RAM_U8(GM_USB_CSW_STATUS) = 0u;

    if (RAM_U32(GM_USB_CBW_DATA_LEN) == 0u) {
        bool self_test = (RAM_U8(GM_USB_CBW_CDB_BASE + 1u) & 4u) != 0u;
        if (self_test) {
            gm_usb_scsi_set_sense(0u);
            gm_usb_bot_finish_and_send_csw(0u);
        } else {
            RAM_U8(GM_USB_CSW_STATUS) = 1u;
            gm_usb_scsi_set_sense(2u);
            gm_usb_bot_finish_and_send_csw(0u);
        }
        return self_test ? 1u : 0u;
    }

    RAM_U8(GM_USB_CSW_STATUS) = 1u;
    gm_usb_scsi_set_sense(2u);
    if ((RAM_U8(GM_USB_CBW_FLAGS) & 0x80u) == 0x80u) {
        gm_usb_bot_finish_and_send_csw(2u);
    } else {
        u32 drain = gm_usb_bot_drain_out_residue(1u, RAM_U32(GM_USB_CBW_DATA_LEN));
        gm_usb_bot_finish_and_send_csw(((drain & 0xffu) == 1u) ? 2u : 0u);
    }
    return 0u;
}

/* @refactored GM5:0x403680f4 */
u32 gm_usb_scsi_cmd_read_format_capacities(u8 *out_buf) {
    u8 fmt_buf[32];

    gm_fw_memset(0u, sizeof(fmt_buf), fmt_buf);
    u32 cbw_len = RAM_U32(GM_USB_CBW_DATA_LEN);
    RAM_U32(GM_USB_CSW_TAG) = RAM_U32(GM_USB_CBW_TAG);
    RAM_U8(GM_USB_CSW_STATUS) = 0u;
    RAM_U32(GM_USB_CSW_RESIDUE) = 0u;

    if (cbw_len == 0u) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        RAM_U32(GM_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        return 0u;
    }

    if ((RAM_U8(GM_USB_CBW_FLAGS) & 0x80u) != 0x80u) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        RAM_U32(GM_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        gm_usb_bot_drain_out_residue(1u, cbw_len);
        return 0u;
    }

    s16 media_state = RAM_S16(GM_USB_MEDIA_STATE);
    if (media_state != 2) {
        u32 sense_code = (media_state == 0 || media_state == 4) ? 0x102u
                         : (media_state == 1)                   ? 0x104u
                                                                : 0x101u;
        RAM_U8(GM_USB_CSW_STATUS) = 1u;
        gm_usb_scsi_set_sense(sense_code);
        return 0u;
    }
    gm_usb_scsi_set_sense(0u);

    RAM_U16(GM_USB_SENSE_KEY) = 0u;
    RAM_U16(GM_USB_SENSE_ASC) = 0u;
    RAM_U16(GM_USB_SENSE_ASCQ) = 0u;
    if ((gm_usb_scsi_check_media_attention() & 0xffu) == 0u) {
        return 0u;
    }

    u32 total_blocks = RAM_U32(GM_USB_MEDIA_TOTAL_BLOCKS);
    u32 block_size = RAM_U32(GM_USB_MEDIA_BLOCK_SIZE);

    fmt_buf[3] = 0x10u;
    fmt_buf[4] = (u8)(total_blocks >> 24);
    fmt_buf[5] = (u8)(total_blocks >> 16);
    fmt_buf[6] = (u8)(total_blocks >> 8);
    fmt_buf[7] = (u8)total_blocks;
    fmt_buf[8] = 0x02u;
    fmt_buf[9] = (u8)(block_size >> 16);
    fmt_buf[10] = (u8)(block_size >> 8);
    fmt_buf[11] = (u8)block_size;
    fmt_buf[12] = (u8)(total_blocks >> 24);
    fmt_buf[13] = (u8)(total_blocks >> 16);
    fmt_buf[14] = (u8)(total_blocks >> 8);
    fmt_buf[15] = (u8)total_blocks;
    fmt_buf[17] = (u8)(block_size >> 16);
    fmt_buf[18] = (u8)(block_size >> 8);
    fmt_buf[19] = (u8)block_size;

    u32 tx_len = cbw_len & 0xffffu;
    if (tx_len > 16u) {
        tx_len = 16u;
    }
    RAM_U32(GM_USB_TX_LEN) = tx_len;
    for (u32 i = 0u; i < tx_len; i++) {
        out_buf[i] = fmt_buf[i];
    }
    RAM_U32(GM_USB_TX_OFFSET) = 0u;

    if (tx_len < RAM_U32(GM_USB_CBW_DATA_LEN)) {
        RAM_U8(GM_USB_CSW_STATUS) = 0u;
        RAM_U32(GM_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(RAM_U32(GM_USB_CBW_DATA_LEN) - tx_len));
        gm_usb_scsi_set_sense(0u);
    } else if (RAM_U32(GM_USB_CBW_DATA_LEN) < tx_len) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        RAM_U32(GM_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(RAM_U32(GM_USB_CBW_DATA_LEN) - tx_len));
        gm_usb_scsi_set_sense(2u);
        RAM_U32(GM_USB_TX_LEN) = 0u;
        return 0u;
    }
    return 1u;
}

/* @refactored GM5:0x403682d9 */
u32 gm_usb_scsi_cmd_read(void) {
    RAM_U32(GM_USB_CSW_TAG) = RAM_U32(GM_USB_CBW_TAG);
    RAM_U8(GM_USB_CSW_STATUS) = 0u;

    u32 cbw_len = RAM_U32(GM_USB_CBW_DATA_LEN);
    if (cbw_len == 0u) {
        RAM_U32(GM_USB_CSW_RESIDUE) = 0u;
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        gm_usb_scsi_set_sense(2u);
        return 0u;
    }

    if ((RAM_U8(GM_USB_CBW_FLAGS) & 0x80u) != 0x80u) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        RAM_U32(GM_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        gm_usb_bot_drain_out_residue(1u, cbw_len);
        return 0u;
    }

    s16 media_state = RAM_S16(GM_USB_MEDIA_STATE);
    if (media_state != 2) {
        u32 sense_code = (media_state == 0 || media_state == 4) ? 0x102u
                         : (media_state == 1)                   ? 0x104u
                                                                : 0x101u;
        RAM_U8(GM_USB_CSW_STATUS) = 1u;
        gm_usb_scsi_set_sense(sense_code);
        return 0u;
    }
    gm_usb_scsi_set_sense(0u);

    const u8 *cdb = U8_PTR(GM_USB_CBW_CDB_BASE);
    u8 opcode = cdb[0];
    u32 lba;
    u32 block_count;

    if (opcode == 0x08u) {
        lba = (((u32)(cdb[1] & 0x1fu)) << 16) | ((u32)cdb[2] << 8) | (u32)cdb[3];
        block_count = (u32)cdb[4];
    } else {
        lba = read_be32(cdb + 2);
        if (opcode == 0x28u) {
            block_count = (u32)read_be16(cdb + 7);
        } else {
            block_count = read_be32(cdb + 6);
        }
    }

    if ((block_count - 1u) + lba > RAM_U32(GM_USB_MEDIA_TOTAL_BLOCKS)) {
        RAM_U8(GM_USB_CSW_STATUS) = 1u;
        gm_usb_scsi_set_sense(0x105u);
        return 0u;
    }

    if (opcode == 0x08u && block_count == 0u) {
        block_count = 0x100u;
    }

    RAM_U32(GM_USB_SCSI_LBA) = lba;
    RAM_U32(GM_USB_SCSI_BLOCK_COUNT) = block_count;
    if (block_count <= 0x200u) {
        RAM_U32(GM_USB_SCSI_CHUNK_LOOPS) = 0u;
        RAM_U32(GM_USB_SCSI_CHUNK_REM) = block_count;
    } else {
        RAM_U32(GM_USB_SCSI_CHUNK_LOOPS) = block_count >> 9;
        RAM_U32(GM_USB_SCSI_CHUNK_REM) = block_count % 0x200u;
        RAM_U32(GM_USB_SCSI_BLOCK_COUNT) = 0x200u;
    }

    u32 tx_len = RAM_U32(GM_USB_SCSI_BLOCK_COUNT) * RAM_U32(GM_USB_MEDIA_BLOCK_SIZE);
    RAM_U32(GM_USB_TX_LEN) = tx_len;
    RAM_U32(GM_USB_TX_OFFSET) = 0u;

    if (tx_len < cbw_len) {
        RAM_U8(GM_USB_CSW_STATUS) = 1u;
    } else if (tx_len > cbw_len) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
    } else {
        RAM_U32(GM_USB_CSW_RESIDUE) = 0u;
        gm_usb_scsi_set_sense(0u);
        if ((RAM_U16(GM_USB_PREVENT_STATE) & 0xf0u) == 0u) {
            RAM_U16(GM_USB_PREVENT_STATE) = 0x10u;
        }
        return 1u;
    }

    RAM_U32(GM_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
    gm_usb_scsi_set_sense(2u);
    RAM_U32(GM_USB_TX_LEN) = 0u;
    return 0u;
}

/* @refactored GM5:0x40368520 */
u32 gm_usb_scsi_cmd_write(void) {
    RAM_U32(GM_USB_CSW_TAG) = RAM_U32(GM_USB_CBW_TAG);
    RAM_U8(GM_USB_CSW_STATUS) = 0u;

    u32 cbw_len = RAM_U32(GM_USB_CBW_DATA_LEN);
    if ((RAM_U8(GM_USB_CBW_FLAGS) & 0x80u) == 0x80u || cbw_len == 0u) {
        RAM_U32(GM_USB_CSW_RESIDUE) = cbw_len;
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        gm_usb_scsi_set_sense(2u);
        return 0u;
    }

    s16 media_state = RAM_S16(GM_USB_MEDIA_STATE);
    if (media_state != 2) {
        u32 sense_code = (media_state == 0 || media_state == 4) ? 0x102u
                         : (media_state == 1)                   ? 0x104u
                                                                : 0x101u;
        RAM_U8(GM_USB_CSW_STATUS) = 1u;
        gm_usb_scsi_set_sense(sense_code);
        return 0u;
    }
    gm_usb_scsi_set_sense(0u);

    const u8 *cdb = U8_PTR(GM_USB_CBW_CDB_BASE);
    u8 opcode = cdb[0];
    u32 lba;
    u32 block_count;

    if (opcode == 0x0au) {
        lba = (((u32)(cdb[1] & 0x1fu)) << 16) | ((u32)cdb[2] << 8) | (u32)cdb[3];
        block_count = (u32)cdb[4];
    } else {
        lba = read_be32(cdb + 2);
        if (opcode == 0x2au) {
            block_count = (u32)read_be16(cdb + 7);
        } else {
            block_count = read_be32(cdb + 6);
        }
    }

    if ((block_count - 1u) + lba > RAM_U32(GM_USB_MEDIA_TOTAL_BLOCKS)) {
        RAM_U8(GM_USB_CSW_STATUS) = 1u;
        gm_usb_scsi_set_sense(0x105u);
        return 0u;
    }

    if (opcode == 0x0au && block_count == 0u) {
        block_count = 0x100u;
    }

    RAM_U32(GM_USB_SCSI_LBA) = lba;
    RAM_U32(GM_USB_SCSI_BLOCK_COUNT) = block_count;
    if (block_count <= 0x200u) {
        RAM_U32(GM_USB_SCSI_CHUNK_LOOPS) = 0u;
        RAM_U32(GM_USB_SCSI_CHUNK_REM) = block_count;
    } else {
        RAM_U32(GM_USB_SCSI_CHUNK_LOOPS) = block_count >> 9;
        RAM_U32(GM_USB_SCSI_CHUNK_REM) = block_count % 0x200u;
        RAM_U32(GM_USB_SCSI_BLOCK_COUNT) = 0x200u;
    }

    u32 tx_len = RAM_U32(GM_USB_SCSI_BLOCK_COUNT) * RAM_U32(GM_USB_MEDIA_BLOCK_SIZE);
    RAM_U32(GM_USB_TX_LEN) = tx_len;
    RAM_U32(GM_USB_TX_OFFSET) = 0u;

    if (tx_len < cbw_len) {
        RAM_U8(GM_USB_CSW_STATUS) = 1u;
    } else if (tx_len > cbw_len) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
    } else {
        RAM_U32(GM_USB_CSW_RESIDUE) = 0u;
        gm_usb_scsi_set_sense(0u);
        RAM_U16(GM_USB_WRITE_ACTIVE_FLAG) = 2u;
        return 1u;
    }

    RAM_U32(GM_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
    gm_usb_scsi_set_sense(2u);
    RAM_U32(GM_USB_TX_LEN) = 0u;
    return 0u;
}

/* @refactored GM5:0x40368731 */
u32 gm_usb_scsi_cmd_mode_sense_10(u8 *out_buf) {
    u8 mode_buf[32];

    gm_fw_memset(0u, sizeof(mode_buf), mode_buf);
    u32 cbw_len = RAM_U32(GM_USB_CBW_DATA_LEN);
    RAM_U32(GM_USB_CSW_TAG) = RAM_U32(GM_USB_CBW_TAG);
    RAM_U8(GM_USB_CSW_STATUS) = 0u;
    RAM_U32(GM_USB_CSW_RESIDUE) = 0u;

    if (cbw_len == 0u) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        RAM_U32(GM_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        return 0u;
    }

    if ((RAM_U8(GM_USB_CBW_FLAGS) & 0x80u) != 0x80u) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        RAM_U32(GM_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        gm_usb_bot_drain_out_residue(1u, cbw_len);
        return 0u;
    }

    mode_buf[0] = 0x00u;
    mode_buf[1] = 0x06u;
    mode_buf[2] = 0x00u;
    mode_buf[3] = (RAM_U8(GM_USB_MEDIA_WRITE_PROTECT) == 1u) ? 0x80u : 0x00u;
    mode_buf[4] = 0x00u;
    mode_buf[5] = 0x00u;
    mode_buf[6] = 0x00u;
    mode_buf[7] = 0x00u;

    u32 total_len = (u32)mode_buf[1] + 2u;
    u32 tx_len = cbw_len & 0xffffu;
    if (tx_len > total_len) {
        tx_len = total_len;
    }
    for (u32 i = 0u; i < tx_len; i++) {
        out_buf[i] = mode_buf[i];
    }
    RAM_U32(GM_USB_TX_LEN) = tx_len;
    RAM_U32(GM_USB_TX_OFFSET) = 0u;

    if (tx_len < cbw_len) {
        RAM_U8(GM_USB_CSW_STATUS) = 0u;
        RAM_U32(GM_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
    } else if (cbw_len < tx_len) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        RAM_U32(GM_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
        gm_usb_scsi_set_sense(2u);
        RAM_U32(GM_USB_TX_LEN) = 0u;
        return 0u;
    }

    gm_usb_scsi_set_sense(0u);
    return 1u;
}

/* @refactored GM5:0x40368869 */
u32 gm_usb_scsi_cmd_mode_sense_6(u8 *out_buf) {
    u8 mode_buf[40];

    gm_fw_memset(0u, sizeof(mode_buf), mode_buf);
    u32 cbw_len = RAM_U32(GM_USB_CBW_DATA_LEN);
    RAM_U32(GM_USB_CSW_TAG) = RAM_U32(GM_USB_CBW_TAG);
    RAM_U8(GM_USB_CSW_STATUS) = 0u;
    RAM_U32(GM_USB_CSW_RESIDUE) = 0u;

    if (cbw_len == 0u) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        RAM_U32(GM_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        return 0u;
    }

    if ((RAM_U8(GM_USB_CBW_FLAGS) & 0x80u) != 0x80u) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        RAM_U32(GM_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        gm_usb_bot_drain_out_residue(1u, cbw_len);
        return 0u;
    }

    u8 page_code = RAM_U8(GM_USB_CBW_CDB_BASE + 2u) & 0x3fu;
    u8 wp_flag = (RAM_U8(GM_USB_MEDIA_WRITE_PROTECT) == 1u) ? 0x80u : 0x00u;

    if (page_code == 0x3fu) {
        mode_buf[0] = 3u;
        mode_buf[1] = 0u;
        mode_buf[2] = wp_flag;
        mode_buf[3] = 0u;
        mode_buf[4] = 0x08u;
        mode_buf[5] = 0x12u;
        mode_buf[6] = 0x01u;
        mode_buf[7] = 0x00u;
        mode_buf[24] = 0x1cu;
        mode_buf[25] = 0x0au;
        mode_buf[26] = 0x08u;
        mode_buf[27] = 0x00u;
        mode_buf[0] = (u8)(mode_buf[0] + mode_buf[5] + mode_buf[25] + 4u);
    } else if (page_code == 0x08u) {
        mode_buf[0] = 3u;
        mode_buf[1] = 0u;
        mode_buf[2] = wp_flag;
        mode_buf[3] = 0u;
        mode_buf[4] = 0x08u;
        mode_buf[5] = 0x12u;
        mode_buf[6] = 0x01u;
        mode_buf[7] = 0x00u;
        mode_buf[0] = (u8)(mode_buf[0] + mode_buf[5] + 2u);
    } else if (page_code == 0x1cu) {
        mode_buf[0] = 3u;
        mode_buf[1] = 0u;
        mode_buf[2] = wp_flag;
        mode_buf[3] = 0u;
        mode_buf[4] = 0x1cu;
        mode_buf[5] = 0x0au;
        mode_buf[6] = 0x08u;
        mode_buf[7] = 0x00u;
        /* Preserves original firmware offset read of mode_buf[25] (zero here). */
        mode_buf[0] = (u8)(mode_buf[0] + mode_buf[25] + 2u);
    } else {
        RAM_U8(GM_USB_CSW_STATUS) = 1u;
        RAM_U32(GM_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - RAM_U32(GM_USB_TX_LEN)));
        gm_usb_scsi_set_sense(2u);
        RAM_U32(GM_USB_TX_LEN) = 0u;
        return 0u;
    }

    u32 total_len = (u32)mode_buf[0] + 1u;
    u32 tx_len = cbw_len & 0xffffu;
    if (tx_len > total_len) {
        tx_len = total_len;
    }
    for (u32 i = 0u; i < tx_len; i++) {
        out_buf[i] = mode_buf[i];
    }
    RAM_U32(GM_USB_TX_LEN) = tx_len;
    RAM_U32(GM_USB_TX_OFFSET) = 0u;

    if (tx_len < cbw_len) {
        RAM_U8(GM_USB_CSW_STATUS) = 0u;
        RAM_U32(GM_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
    } else if (cbw_len < tx_len) {
        RAM_U8(GM_USB_CSW_STATUS) = 2u;
        RAM_U32(GM_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
        gm_usb_scsi_set_sense(2u);
        RAM_U32(GM_USB_TX_LEN) = 0u;
        return 0u;
    }

    gm_usb_scsi_set_sense(0u);
    return 1u;
}

/* @refactored GM5:0x40368a68 */
u32 gm_usb_scsi_cmd_format_unit(void) {
    u32 cbw_len = RAM_U32(GM_USB_CBW_DATA_LEN);
    u32 bot_action = 0u;

    RAM_U32(GM_USB_CSW_TAG) = RAM_U32(GM_USB_CBW_TAG);
    RAM_U32(GM_USB_CSW_RESIDUE) = cbw_len;
    RAM_U8(GM_USB_CSW_STATUS) = 0u;

    if (cbw_len == 0u) {
        gm_usb_scsi_set_sense(0u);
    } else {
        RAM_U8(GM_USB_CSW_STATUS) = 1u;
        gm_usb_scsi_set_sense(1u);
        if ((RAM_U8(GM_USB_CBW_FLAGS) & 0x80u) == 0x80u ||
            (gm_usb_bot_drain_out_residue(1u, cbw_len) & 0xffu) == 1u) {
            bot_action = 2u;
        }
    }

    gm_usb_bot_finish_and_send_csw(bot_action);
    return 1u;
}

/* @refactored GM5:0x40368b09 */
u32 gm_usb_scsi_cmd_zero_data_noop(void) {
    u32 cbw_len = RAM_U32(GM_USB_CBW_DATA_LEN);

    RAM_U32(GM_USB_CSW_TAG) = RAM_U32(GM_USB_CBW_TAG);
    RAM_U32(GM_USB_CSW_RESIDUE) = cbw_len;
    if (cbw_len == 0u) {
        RAM_U8(GM_USB_CSW_STATUS) = 0u;
        gm_usb_scsi_set_sense(0u);
        gm_usb_bot_finish_and_send_csw(0u);
    } else {
        RAM_U8(GM_USB_CSW_STATUS) = 1u;
        gm_usb_scsi_set_sense(2u);
        u32 drain = gm_usb_bot_drain_out_residue(1u, cbw_len);
        gm_usb_bot_finish_and_send_csw(((drain & 0xffu) == 1u) ? 2u : 0u);
    }
    return 0u;
}

/* @refactored GM5:0x40368bbc */
u32 gm_usb_scsi_cmd_start_stop_unit(void) {
    u32 cbw_len = RAM_U32(GM_USB_CBW_DATA_LEN);

    RAM_U32(GM_USB_CSW_TAG) = RAM_U32(GM_USB_CBW_TAG);
    RAM_U32(GM_USB_CSW_RESIDUE) = cbw_len;
    RAM_U8(GM_USB_CSW_STATUS) = 0u;

    if (cbw_len == 0u) {
        u8 start_loej = RAM_U8(GM_USB_CBW_CDB_BASE + 4u) & 0x0fu;
        if (start_loej == 2u) {
            gm_usb_scsi_transition_media_state(4u);
        } else if (start_loej == 3u &&
                   RAM_S16(GM_USB_MEDIA_STATE) == 4 &&
                   RAM_S16(GM_USB_MEDIA_LOAD_READY) == 3) {
            RAM_S16(GM_USB_MEDIA_STATE) = 2;
        }
        gm_usb_scsi_set_sense(0u);
        gm_usb_bot_finish_and_send_csw(0u);
        return 1u;
    }

    RAM_U8(GM_USB_CSW_STATUS) = 1u;
    gm_usb_scsi_set_sense(2u);
    if ((RAM_U8(GM_USB_CBW_FLAGS) & 0x80u) == 0x80u) {
        gm_usb_bot_finish_and_send_csw(2u);
    } else {
        u32 drain = gm_usb_bot_drain_out_residue(1u, cbw_len);
        gm_usb_bot_finish_and_send_csw(((drain & 0xffu) == 1u) ? 2u : 0u);
    }
    return 0u;
}

/* @refactored GM5:0x40368c72 */
u32 gm_usb_scsi_cmd_prevent_allow_removal(void) {
    u32 cbw_len = RAM_U32(GM_USB_CBW_DATA_LEN);

    RAM_U32(GM_USB_CSW_TAG) = RAM_U32(GM_USB_CBW_TAG);
    RAM_U32(GM_USB_CSW_RESIDUE) = cbw_len;
    RAM_U8(GM_USB_CSW_STATUS) = 0u;

    if (cbw_len != 0u) {
        RAM_U8(GM_USB_CSW_STATUS) = 1u;
        gm_usb_scsi_set_sense(2u);
        if ((RAM_U8(GM_USB_CBW_FLAGS) & 0x80u) == 0x80u) {
            gm_usb_bot_finish_and_send_csw(2u);
        } else {
            u32 drain = gm_usb_bot_drain_out_residue(1u, cbw_len);
            gm_usb_bot_finish_and_send_csw(((drain & 0xffu) == 1u) ? 2u : 0u);
        }
        return 0u;
    }

    u32 sense_code = 1u;
    if ((RAM_U8(GM_USB_CBW_CDB_BASE) & 0x1eu) == 0x1eu) {
        if (RAM_U8(GM_USB_CBW_CDB_BASE + 2u) == 0u &&
            RAM_U8(GM_USB_CBW_CDB_BASE + 3u) == 0u) {
            if (RAM_U8(GM_USB_CBW_CDB_BASE + 4u) == 0u) {
                RAM_U16(GM_USB_PREVENT_STATE) &= 0x00f0u;
                RAM_U16(GM_USB_REMOVAL_LOCK_STATUS) = 4u;
                gm_usb_scsi_set_sense(0u);
                gm_usb_bot_finish_and_send_csw(0u);
                return 1u;
            }
            RAM_U16(GM_USB_REMOVAL_LOCK_STATUS) = 0x11u;
            u16 prev_hi = RAM_U16(GM_USB_PREVENT_STATE) & 0x00f0u;
            RAM_U16(GM_USB_PREVENT_STATE) = (prev_hi == 0x10u) ? 0x11u : 0x80u;
            sense_code = 1u;
        } else {
            sense_code = 3u;
        }
    }

    RAM_U8(GM_USB_CSW_STATUS) = 1u;
    gm_usb_scsi_set_sense(sense_code);
    gm_usb_bot_finish_and_send_csw(0u);
    return 0u;
}


/* ========================================================================== */
/* Section 5: Camera Calibration / Adjustment Sequence Engine & Tables        */
/* ========================================================================== */

/* @refactored GM5:0x4035eb29 */
u32 gm_usb_cal_start_and_dispatch_step(void) {
    bool run_step = true;

    if (RAM_S8(GM_CAL_STATE) != 1) {
        return 1u;
    }

    if (RAM_U8(GM_CAL_CURRENT_OP) == 0x38u) {
        if ((gm_cal_check_op38_guard(0x38u, 1u) & 0xffu) != 0u) {
            return gm_cal_abort_op38(10u);
        }
    }

    RAM_U8(GM_CAL_ENGINE_ERROR) = 0u;
    u32 op = (u32)RAM_U8(GM_CAL_CURRENT_OP);
    bool call_start_hook = false;

    if (op >= 3u && op <= 0xa1u) {
        switch (op) {
        case 0x03u:
        case 0x05u:
        case 0x06u:
        case 0x07u:
        case 0x08u:
        case 0x09u:
        case 0x0au:
        case 0x0bu:
        case 0x0cu:
        case 0x0du:
        case 0x0eu:
        case 0x13u:
        case 0x15u:
        case 0x18u:
        case 0x19u:
        case 0x1eu:
        case 0x23u:
        case 0x24u:
        case 0x25u:
        case 0x26u:
        case 0x27u:
        case 0x28u:
        case 0x2au:
        case 0x36u:
        case 0x37u:
        case 0x38u:
        case 0x3au:
        case 0x3bu:
        case 0x3cu:
        case 0x3du:
        case 0x3eu:
        case 0x3fu:
        case 0x41u:
        case 0x42u:
        case 0x43u:
        case 0x44u:
        case 0x45u:
        case 0x48u:
        case 0x49u:
        case 0x4bu:
        case 0x51u:
        case 0x53u:
        case 0x54u:
        case 0x56u:
        case 0x5cu:
        case 0x5du:
        case 0x5eu:
        case 0x63u:
        case 0x66u:
        case 0x67u:
        case 0x69u:
        case 0x6au:
        case 0x71u:
        case 0x72u:
        case 0x74u:
        case 0x78u:
            call_start_hook = true;
            break;
        case 0x11u:
        case 0x17u:
            RAM_U16(GM_CAL_CLEAR_WORD_4E1C) = 0xffffu;
            call_start_hook = true;
            break;
        case 0x12u:
        case 0x6bu:
            RAM_U16(GM_CAL_CLEAR_WORD_4E08) = 0xffffu;
            call_start_hook = true;
            break;
        case 0x34u:
            RAM_U8(GM_CAL_CTRL_PARAM_E7) = RAM_U8(GM_CAL_PARAM_BASE + 0u);
            call_start_hook = true;
            break;
        case 0x46u:
        case 0x4du:
            RAM_U16(GM_CAL_CLEAR_WORD_4E00) = 0xffffu;
            call_start_hook = true;
            break;
        case 0x4au:
            RAM_U8(GM_CAL_CTRL_PARAM_E7) = RAM_U8(GM_CAL_PARAM_BASE + 1u);
            call_start_hook = true;
            break;
        case 0x4cu:
        case 0x73u:
            gm_cal_prepare_op4c_6e(0u);
            RAM_U8(GM_CAL_CTRL_PARAM_E7) = RAM_U8(GM_CAL_PARAM_BASE + 2u);
            op = (u32)RAM_U8(GM_CAL_CURRENT_OP);
            call_start_hook = true;
            break;
        case 0x4eu:
            RAM_U8(GM_CAL_CTRL_PARAM_E7) = RAM_U8(GM_CAL_PARAM_BASE + 5u);
            call_start_hook = true;
            break;
        case 0x4fu:
            RAM_U8(GM_CAL_CTRL_PARAM_E7) = RAM_U8(GM_CAL_PARAM_BASE + 6u);
            call_start_hook = true;
            break;
        case 0x55u:
            RAM_U8(GM_CAL_CTRL_PARAM_E7) = RAM_U8(GM_CAL_PARAM_BASE + 8u);
            call_start_hook = true;
            break;
        case 0x57u:
            RAM_U8(GM_CAL_CTRL_PARAM_E7) = RAM_U8(GM_CAL_PARAM_BASE + 9u);
            call_start_hook = true;
            break;
        case 0x58u:
            RAM_U8(GM_CAL_CTRL_PARAM_E7) = RAM_U8(GM_CAL_PARAM_BASE + 10u);
            call_start_hook = true;
            break;
        case 0x59u:
            RAM_U8(GM_CAL_CTRL_PARAM_E7) = RAM_U8(GM_CAL_PARAM_BASE + 11u);
            call_start_hook = true;
            break;
        case 0x5au:
            RAM_U8(GM_CAL_CTRL_PARAM_E7) = RAM_U8(GM_CAL_PARAM_BASE + 12u);
            call_start_hook = true;
            break;
        case 0x61u:
        case 0x62u:
        case 0x6cu:
        case 0x6du:
        case 0x6fu:
        case 0x70u: {
            u32 group_val = gm_cal_query_group_val(3u, 1u);
            gm_cal_apply_group_val(group_val);
            op = (u32)RAM_U8(GM_CAL_CURRENT_OP);
            call_start_hook = true;
            break;
        }
        case 0x65u:
            RAM_U8(GM_CAL_OP65_BUF0) = 0u;
            RAM_U8(GM_CAL_OP65_BUF1) = 0u;
            RAM_U8(GM_CAL_OP65_BUF2) = 0u;
            RAM_U16(GM_CAL_OP65_BUF4) = 0u;
            /* fallthrough */
        case 0x50u: {
            gm_cal_start_op_hook(op, 1u);
            RAM_U8(GM_CAL_TIMER_RESET_FLAG) = 0u;
            gm_cal_timer_cancel(1u, 0x9207u);
            gm_cal_timer_arm(1u, 0x9207u, 0u, (u32)RAM_U16(GM_CAL_TIMER_DELAY_A) * 10u);
            if (gm_cal_check_timer2_guard() == 0) {
                gm_cal_timer_cancel(1u, 0x9209u);
                u32 delay_ms = ((u32)RAM_U16(GM_CAL_TIMER_DELAY_A) +
                                (u32)RAM_U16(GM_CAL_TIMER_DELAY_B)) * 10u;
                gm_cal_timer_arm(1u, 0x9209u, 0u, delay_ms);
            }
            break;
        }
        case 0x68u:
            RAM_U8(GM_CAL_CTRL_PARAM_E7) = RAM_U8(GM_CAL_PARAM_BASE + 13u);
            call_start_hook = true;
            break;
        case 0x6eu:
            gm_cal_prepare_op4c_6e(0u);
            RAM_U8(GM_CAL_CTRL_PARAM_E7) = RAM_U8(GM_CAL_PARAM_BASE + 3u);
            op = (u32)RAM_U8(GM_CAL_CURRENT_OP);
            call_start_hook = true;
            break;
        case 0x75u:
            RAM_U8(GM_CAL_CTRL_PARAM_E7) = RAM_U8(GM_CAL_PARAM_BASE + 7u);
            call_start_hook = true;
            break;
        case 0xa1u:
        default:
            break;
        }
    }

    if (call_start_hook) {
        gm_cal_start_op_hook(op, 1u);
    }

    u32 table_base = RAM_U32(GM_CAL_TABLE_PTR);
    u32 row_idx = 0u;
    u32 row_op = 0u;
    do {
        row_op = (u32)RAM_U16(table_base + (row_idx & 0xffu) * 16u);
        if (row_op == (u32)RAM_U8(GM_CAL_CURRENT_OP)) {
            break;
        }
        row_idx = (row_idx + 1u) & 0xffu;
    } while (row_idx < 0x40u);

    u32 notify_arg = row_op;
    if (run_step) {
        const u8 *row = U8_PTR(table_base + (row_idx & 0xffu) * 16u);
        RAM_S8(GM_CAL_STATE) = 2;
        RAM_U8(GM_CAL_ENGINE_ACTIVE) = 2u;
        RAM_U8(GM_CAL_CTRL_BYTE_E4) = row[7];
        RAM_U8(GM_CAL_CTRL_BYTE_E5) = row[6];
        RAM_U8(GM_CAL_ENGINE_STEP_TYPE) = row[8];

        u32 cur_op = (u32)RAM_U8(GM_CAL_CURRENT_OP);
        if (cur_op == 0x28u) {
            RAM_U8(GM_CAL_STEP_ARG) = (u8)RAM_U16(GM_CAL_STEP_PARAM_E7F8);
        } else if (cur_op == 0x0eu && RAM_S16(GM_CAL_STEP_ALT_FLAG) == 0) {
            RAM_U8(GM_CAL_STEP_ARG) = (u8)gm_cal_compute_op0e_arg((u32)RAM_U16(GM_CAL_STEP_PARAM_E648));
        } else {
            RAM_U8(GM_CAL_STEP_ARG) = row[10];
        }

        RAM_U8(GM_CAL_ENGINE_STEP_SUB) = 0u;
        RAM_U8(GM_CAL_CTRL_CLEAR_E8) = 0u;
        RAM_U8(GM_CAL_CTRL_CLEAR_EA) = 0u;
        RAM_U8(GM_CAL_CTRL_CLEAR_EB) = 0u;

        cur_op = (u32)RAM_U8(GM_CAL_CURRENT_OP);
        if (cur_op >= 2u && cur_op <= 0x75u) {
            u32 key = cur_op - 1u;
            u32 target = gm_hash_table_lookup(GM_ROM_CAL_STEP_HASH_TABLE, 0x1fu, key);
            if (target != 0u) {
                return ((gm_cal_step_handler_t)(uintptr_t)target)(cur_op, key, target);
            }
        }
        notify_arg = gm_cal_step_default_exec(cur_op);
    }

    gm_cal_finish_notify(notify_arg);
    return gm_cal_start_commit(4u);
}

/* @refactored GM5:0x4035f08e */
u32 gm_usb_cal_dispatch_op_mode(u32 op_raw) {
    gm_cal_dispatch_pre_hook(op_raw);
    RAM_U8(GM_CAL_DISPATCH_FLAG) = 0u;

    u32 op = op_raw & 0xffu;
    if (op < 2u || op > 0x78u) {
        return gm_cal_dispatch_fallback(0u);
    }

    switch (op) {
    case 0x04u:
    case 0x0fu:
    case 0x10u:
    case 0x14u:
    case 0x1au:
    case 0x1bu:
    case 0x1cu:
    case 0x1du:
    case 0x1fu:
    case 0x20u:
    case 0x21u:
    case 0x22u:
    case 0x29u:
    case 0x2bu:
    case 0x2cu:
    case 0x2du:
    case 0x2eu:
    case 0x2fu:
    case 0x30u:
    case 0x31u:
    case 0x32u:
    case 0x33u:
    case 0x35u:
    case 0x39u:
    case 0x5bu:
    case 0x5fu:
    case 0x60u:
    case 0x64u:
    case 0x76u:
    case 0x77u:
        return gm_cal_dispatch_fallback(0u);
    default: {
        u32 step_res = gm_cal_dispatch_step_a(0u);
        return gm_cal_dispatch_step_b(step_res);
    }
    }
}

/* @refactored GM5:0x4035f22e GM1S:0x4035146b */
u32 gm_usb_cal_finish_sequence(u32 abort_flag) {
    RAM_U8(GM_CAL_ENGINE_ACTIVE) = 0u;
    gm_cal_mode_clear(1u);
    gm_cal_mode_clear(0x3au);
    u32 status = gm_cal_mode_clear(0x3fu);

    u32 op = (u32)RAM_U8(GM_CAL_CURRENT_OP);
    if (op == 2u || op == 0x16u) {
        gm_cal_teardown_op02_step1(1u);
        status = gm_cal_teardown_op02_step2(0u);
        status = gm_cal_teardown_op02_51_step3(status);
    }
    if (RAM_U8(GM_CAL_CURRENT_OP) == 0x51u) {
        gm_cal_teardown_op02_51_step3(status);
    }

    op = (u32)RAM_U8(GM_CAL_CURRENT_OP);
    if (op == 0x50u || op == 0x65u) {
        gm_cal_teardown_op50_65(0u);
    }
    if (RAM_U8(GM_CAL_CURRENT_OP) == 0x68u) {
        gm_cal_op68_teardown(2u);
    }

    op = (u32)RAM_U8(GM_CAL_CURRENT_OP);
    if (op == 0x61u || op == 0x62u || op == 0x6cu ||
        op == 0x6du || op == 0x6fu || op == 0x70u) {
        u32 group_val = gm_cal_query_group_val(0u, 1u);
        gm_cal_apply_group_val(group_val);
    }

    if ((abort_flag & 0xffu) == 0u) {
        RAM_S8(GM_CAL_STATE) = 3;
        if (RAM_S8(GM_CAL_FINISH_SKIP_FLAG) != 1) {
            gm_cal_finish_normal_path(3u);
        } else {
            gm_cal_finish_abort_path(3u);
        }
    } else {
        RAM_S8(GM_CAL_STATE) = 4;
        gm_cal_finish_abort_path(4u);
    }

    u32 notify_val = 0u;
    if ((gm_cal_finish_needs_hook_a() & 0xffu) != 0u) {
        notify_val = gm_cal_finish_hook_a(1u);
    }
    return gm_cal_finish_notify(notify_val);
}

/* @refactored GM5:0x4035f3d8 */
u32 gm_usb_cal_load_table_a(void) {
    u16 staging[512];
    const u8 *rom_src = U8_PTR(GM_ROM_CAL_TABLE_A);
    u8 *staging_bytes = (u8 *)staging;

    for (u32 i = 0u; i < 0x400u; i++) {
        staging_bytes[i] = rom_src[i];
    }

    u16 last_word = 0u;
    u32 dst_base = RAM_U32(GM_CAL_TABLE_PTR);
    for (u32 row = 0u; row < 0x40u; row++) {
        u16 *dst = U16_PTR(dst_base + row * 16u);
        const u16 *src = staging + row * 8u;
        for (u32 w = 0u; w < 8u; w++) {
            last_word = src[w];
            dst[w] = last_word;
        }
    }
    return (u32)last_word;
}

/* @refactored GM5:0x4035f41f */
u32 gm_usb_cal_load_table_b(void) {
    u16 staging[512];
    const u8 *rom_src = U8_PTR(GM_ROM_CAL_TABLE_B);
    u8 *staging_bytes = (u8 *)staging;

    for (u32 i = 0u; i < 0x400u; i++) {
        staging_bytes[i] = rom_src[i];
    }

    u16 last_word = 0u;
    u32 dst_base = RAM_U32(GM_CAL_TABLE_PTR);
    for (u32 row = 0u; row < 0x40u; row++) {
        u16 *dst = U16_PTR(dst_base + row * 16u);
        const u16 *src = staging + row * 8u;
        for (u32 w = 0u; w < 8u; w++) {
            last_word = src[w];
            dst[w] = last_word;
        }
    }
    return (u32)last_word;
}

/* @refactored GM5:0x4035f466 */
u32 gm_usb_cal_load_table_c(void) {
    u16 staging[512];
    const u8 *rom_src = U8_PTR(GM_ROM_CAL_TABLE_C);
    u8 *staging_bytes = (u8 *)staging;

    for (u32 i = 0u; i < 0x400u; i++) {
        staging_bytes[i] = rom_src[i];
    }

    u16 last_word = 0u;
    u32 dst_base = RAM_U32(GM_CAL_TABLE_PTR);
    for (u32 row = 0u; row < 0x40u; row++) {
        u16 *dst = U16_PTR(dst_base + row * 16u);
        const u16 *src = staging + row * 8u;
        for (u32 w = 0u; w < 8u; w++) {
            last_word = src[w];
            dst[w] = last_word;
        }
    }
    return (u32)last_word;
}

/* @refactored GM5:0x4035f4ad */
u32 gm_usb_cal_load_short_table_5(void) {
    u16 last_word = 0u;
    u32 dst_base = RAM_U32(GM_CAL_TABLE_PTR);

    for (u32 row = 0u; row < 5u; row++) {
        const u16 *src = U16_PTR(GM_ROM_CAL_SHORT_TABLE_5 + row * 16u);
        u16 *dst = U16_PTR(dst_base + row * 16u);
        for (u32 w = 0u; w < 8u; w++) {
            last_word = src[w];
            dst[w] = last_word;
        }
    }
    return (u32)last_word;
}

/* @refactored GM5:0x4035f4d7 */
u32 gm_usb_cal_load_short_table_4(void) {
    u16 last_word = 0u;
    u32 dst_base = RAM_U32(GM_CAL_TABLE_PTR);

    for (u32 row = 0u; row < 4u; row++) {
        const u16 *src = U16_PTR(GM_ROM_CAL_SHORT_TABLE_4 + row * 16u);
        u16 *dst = U16_PTR(dst_base + row * 16u);
        for (u32 w = 0u; w < 8u; w++) {
            last_word = src[w];
            dst[w] = last_word;
        }
    }
    return (u32)last_word;
}

/* @refactored GM5:0x4035f501 */
u32 gm_usb_cal_load_short_table_3(void) {
    u16 last_word = 0u;
    u32 dst_base = RAM_U32(GM_CAL_TABLE_PTR);

    for (u32 row = 0u; row < 3u; row++) {
        const u16 *src = U16_PTR(GM_ROM_CAL_SHORT_TABLE_3 + row * 16u);
        u16 *dst = U16_PTR(dst_base + row * 16u);
        for (u32 w = 0u; w < 8u; w++) {
            last_word = src[w];
            dst[w] = last_word;
        }
    }
    return (u32)last_word;
}

/* @refactored GM5:0x4035f52b */
u32 gm_usb_cal_load_variant_table(void) {
    u16 staging[512];
    const u8 *rom_src = (RAM_S16(GM_CAL_TABLE_VARIANT_FLAG) == 1)
                            ? U8_PTR(GM_ROM_CAL_TABLE_VAR1)
                            : U8_PTR(GM_ROM_CAL_TABLE_VAR0);
    u8 *staging_bytes = (u8 *)staging;

    for (u32 i = 0u; i < 0x400u; i++) {
        staging_bytes[i] = rom_src[i];
    }

    u16 last_word = 0u;
    u32 dst_base = RAM_U32(GM_CAL_TABLE_PTR);
    for (u32 row = 0u; row < 0x40u; row++) {
        u16 *dst = U16_PTR(dst_base + row * 16u);
        const u16 *src = staging + row * 8u;
        for (u32 w = 0u; w < 8u; w++) {
            last_word = src[w];
            dst[w] = last_word;
        }
    }
    return (u32)last_word;
}

/* @refactored GM5:0x403603f1 GM1S:0x4035262e GM1:0x4035e18f */
u32 gm_usb_cal_arm_timeout_timer(u32 ticks_10ms) {
    RAM_U32(GM_CAL_TIMEOUT_ACTIVE) = 1u;
    return gm_fw_timer_start(3u, ticks_10ms * 10u, GM_CAL_TIMEOUT_CALLBACK_ADDR, 0u);
}

/* ========================================================================== */
/* Section 6: Byte-Packing, Settings-Bank Metadata & USBMNT / Class-3 Helpers */
/* ========================================================================== */

/* @refactored GM5:0x4036f257 GM1S:0x403611e2 GM1:0x4036c54a */
u32 gm_usb_unpack_two_bytes(u8 *out_first, const u8 *src_pair, u8 *out_second) {
    *out_second = src_pair[1];
    u8 first = src_pair[0];
    *out_first = first;
    return (u32)first;
}

/* @refactored GM5:0x4036f265 GM1S:0x403611f0 GM1:0x4036c558 */
u32 gm_usb_pack_u16_be(u32 hi_byte, u32 lo_byte) {
    return ((hi_byte * 0x100u) + (lo_byte & 0xffu)) & 0xffffu;
}

/* @refactored GM5:0x4036f270 GM5:0x4036f299 GM1S:0x403611fb GM1S:0x40361224 GM1:0x4036c563 GM1:0x4036c58c */
u32 gm_usb_copy_scalar_width(u32 width_raw, const u8 *src, u8 *dst) {
    u32 width = width_raw & 0xffu;

    if (width != 1u && width != 2u && width != 4u) {
        return 0u;
    }
    for (u32 i = 0u; i < width; i++) {
        dst[i] = src[i];
    }
    return 1u;
}

/* @refactored GM5:0x4036f5c7 GM1S:0x40361552 GM1:0x4036c8ba */
u32 gm_usb_class3_update_state(u32 op_raw, u32 new_state) {
    u32 op = op_raw & 0xffu;

    if (op == 0u) {
        u32 cur = (u32)RAM_U16(GM_USB_CLASS3_STATE);
        if (cur != 2u && cur != 3u && cur != 4u && cur != 5u) {
            return cur;
        }
        RAM_U16(GM_USB_CLASS3_STATE) = 0u;
        return 0u;
    }
    if (op == 1u || op == 3u) {
        RAM_U16(GM_USB_CLASS3_STATE) = (u16)(new_state & 0xffu);
        return op;
    }
    if (op == 2u) {
        RAM_U16(GM_USB_CLASS3_STATE) = 1u;
        return 1u;
    }
    return op;
}

/* @refactored GM5:0x4036f7cf GM1S:0x4036175a */
u32 gm_usb_bank_id_convert(u32 id_raw, u32 to_internal) {
    u32 id = id_raw & 0xffu;

    if ((to_internal & 0xffu) == 0u) {
        if (id == 0u) { return 0x10u; }
        if (id == 1u) { return 0x11u; }
        if (id == 2u) { return 0x20u; }
        if (id == 5u) { return 0x30u; }
    } else {
        if (id == 0x10u) { return 0u; }
        if (id == 0x11u) { return 1u; }
        if (id == 0x20u) { return 2u; }
        if (id == 0x30u) { return 5u; }
    }
    return 0xffu;
}

/* @refactored GM5:0x4036f79f GM1S:0x4036172a */
u32 gm_usb_bank_query_size(u32 area_id, u32 as_halfwords) {
    u32 internal_id = gm_usb_bank_id_convert(area_id & 0xffu, 1u) & 0xffu;
    if (internal_id == 0xffu) {
        return 0u;
    }

    u32 size = 0u;
    gm_fw_bank_query_bytes(internal_id, &size);
    if ((as_halfwords & 0xffu) != 0u) {
        size >>= 1;
    }
    return size;
}

/* @refactored GM5:0x4036e6a7 GM5:0x4036e6bf GM5:0x4036e6d7 GM5:0x4036f2e2 GM1S:0x40360632 GM1S:0x4036064a GM1S:0x40360662 GM1S:0x4036126d */
u32 gm_usb_service_reject_nak(u8 *frame) {
    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;
    return gm_usb_reply_ack(2u, frame);
}

/* @refactored GM5:0x4036ef35 GM1S:0x40360ec0 */
u32 gm_usb_usbmnt_build_pending_msg(u8 *frame) {
    void *pool_slot = NULL;
    u32 alloc_err = gm_fw_pool_alloc(4u, &pool_slot, 0u);
    if (alloc_err == 0u) {
        RAM_U32(GM_USB_PENDING_MSG_PTR) = (u32)(uintptr_t)pool_slot;
    } else {
        if (alloc_err == 0xffffffceu) {
            gm_fw_pool_free(4u, PTR32(RAM_U32(GM_USB_PENDING_MSG_PTR)));
        }
        alloc_err = gm_fw_pool_alloc(4u, &pool_slot, 0u);
        if (alloc_err != 0u) {
            return gm_usb_reply_ack(5u, frame);
        }
        RAM_U32(GM_USB_PENDING_MSG_PTR) = (u32)(uintptr_t)pool_slot;
    }

    lumix_usbmnt_msg_t *msg = (lumix_usbmnt_msg_t *)PTR32(RAM_U32(GM_USB_PENDING_MSG_PTR));
    gm_fw_memset(0u, 0xf8u, msg);
    gm_fw_strcpy(msg->tag, (const char *)(uintptr_t)GM_ROM_USBMNT_TAG_STR);

    u8 opcode = frame[3];
    msg->opcode = opcode;
    if (opcode == 0xb0u) {
        RAM_U32(GM_USB_WORK_EVENT) = RAM_U32(GM_USB_CLASS12_WORK_EVENT);
        msg->msg_class = 2u;
        RAM_U16(GM_USB_PREV_PHASE) = RAM_U16(GM_USB_PHASE);
        RAM_U16(GM_USB_PHASE) = 6u;
    } else if (opcode == 0xb2u) {
        RAM_U32(GM_USB_WORK_EVENT) = RAM_U32(GM_USB_CLASS12_WORK_EVENT);
        msg->msg_class = 1u;
        RAM_U16(GM_USB_PREV_PHASE) = RAM_U16(GM_USB_PHASE);
        RAM_U16(GM_USB_PHASE) = 6u;
    } else if (opcode == 0xc2u) {
        RAM_U32(GM_USB_WORK_EVENT) = 0x1a40eu;
        msg->msg_class = 3u;
        RAM_U16(GM_USB_PREV_PHASE) = RAM_U16(GM_USB_PHASE);
        RAM_U16(GM_USB_PHASE) = 0x11u;
    } else {
        gm_fw_pool_free(4u, PTR32(RAM_U32(GM_USB_PENDING_MSG_PTR)));
        return gm_usb_service_reject_nak(frame);
    }

    u16 payload_len = 0u;
    bool valid_pair = true;

    if (opcode == 0xc2u) {
        payload_len = 0x1eu;
    } else {
        u8 action = frame[4];
        u8 kind = frame[5];

        switch (kind) {
        case 1u:
            if (action == 1u) {
                payload_len = 0x0cu;
            } else if (action == 2u) {
                payload_len = 0u;
            } else if (action == 3u) {
                payload_len = 1u;
            } else if (action == 4u) {
                payload_len = 2u;
            } else {
                valid_pair = false;
            }
            break;
        case 2u:
            if (action >= 1u && action <= 7u) {
                payload_len = 2u;
            } else if (action == 8u || action == 9u) {
                payload_len = 4u;
            } else {
                valid_pair = false;
            }
            break;
        case 3u:
            if (action == 1u) {
                payload_len = 2u;
            } else if (action == 2u) {
                payload_len = 0x1au;
            } else {
                valid_pair = false;
            }
            break;
        case 4u:
            if (action == 1u || action == 2u) {
                payload_len = 2u;
            } else {
                valid_pair = false;
            }
            break;
        case 5u:
            if (action == 1u || action == 2u || action == 5u) {
                payload_len = 2u;
            } else {
                valid_pair = false;
            }
            break;
        case 6u:
            if (action >= 1u && action <= 9u) {
                payload_len = 2u;
            } else {
                valid_pair = false;
            }
            break;
        case 7u:
            if ((action >= 1u && action <= 6u) || action == 11u) {
                payload_len = 0u;
            } else if (action >= 7u && action <= 10u) {
                payload_len = 1u;
            } else {
                valid_pair = false;
            }
            break;
        case 8u:
            switch (action) {
            case 1u:
            case 11u:
                payload_len = 3u;
                break;
            case 2u:
            case 3u:
            case 4u:
            case 5u:
            case 7u:
            case 8u:
            case 9u:
            case 12u:
            case 13u:
                payload_len = 1u;
                break;
            case 6u:
                payload_len = 5u;
                break;
            case 10u:
                payload_len = 7u;
                break;
            case 14u:
                payload_len = 9u;
                break;
            default:
                valid_pair = false;
                break;
            }
            break;
        case 9u:
            switch (action) {
            case 1u:
            case 6u:
                payload_len = 0u;
                break;
            case 2u:
            case 3u:
            case 4u:
            case 5u:
            case 7u:
            case 8u:
            case 9u:
            case 12u:
            case 13u:
            case 14u:
                payload_len = 3u;
                break;
            case 10u:
            case 11u:
            case 0x1au:
                payload_len = 1u;
                break;
            case 0x0fu:
                payload_len = 0x0fu;
                break;
            case 0x10u:
                payload_len = 8u;
                break;
            case 0x11u:
                payload_len = 4u;
                break;
            case 0x12u:
                payload_len = 2u;
                break;
            case 0x13u:
            case 0x15u:
            case 0x16u:
            case 0x17u:
            case 0x20u:
                payload_len = 5u;
                break;
            case 0x14u:
                payload_len = 6u;
                break;
            case 0x18u:
                payload_len = 7u;
                break;
            case 0x19u:
                payload_len = 0x0cu;
                break;
            default:
                valid_pair = false;
                break;
            }
            break;
        case 10u:
            if (action == 1u) {
                payload_len = 0u;
            } else if (action == 2u || action == 3u) {
                payload_len = 1u;
            } else if (action == 4u) {
                payload_len = 3u;
            } else {
                valid_pair = false;
            }
            break;
        default:
            valid_pair = false;
            break;
        }
    }

    if (!valid_pair) {
        gm_fw_pool_free(4u, PTR32(RAM_U32(GM_USB_PENDING_MSG_PTR)));
        return gm_usb_service_reject_nak(frame);
    }

    msg->payload_len = payload_len;
    msg->req_data[0] = frame[4];
    msg->req_data[1] = frame[5];
    for (u32 i = 0u; i < (u32)payload_len; i++) {
        msg->req_data[2u + i] = frame[6u + i];
    }

    RAM_U16(GM_USB_IO_STATE) = 4u;
    RAM_U16(GM_USB_MSG_PENDING) = 1u;
    return 4u;
}

/* ========================================================================== */
/* Section 7: SCSI Vendor 0xE5 Maintenance Sub-Dispatchers (0x3D / 0x3E)      */
/* ========================================================================== */

/* @refactored GM5:0x4036e744 GM1S:0x403606cf */
u32 gm_usb_e5_dispatch_3e(const u8 *frame) {
    RAM_U32(GM_USB_TX_OFFSET) = 0u;
    RAM_U32(GM_USB_TX_LEN) = 0u;

    u32 selector = (u32)frame[3];
    if (selector >= 0x10u && selector <= 0x53u) {
        u32 key = selector - 0x0fu;
        u32 target = gm_hash_table_lookup(GM_ROM_E5_3E_HASH_TABLE, 0x0fu, key);
        if (target != 0u) {
            return ((gm_e5_3e_handler_t)(uintptr_t)target)(key, frame[8], frame, target, 0u);
        }
    }
    return 0u;
}

/* @refactored GM5:0x4036e8f5 GM1S:0x40360880 */
u32 gm_usb_e5_dispatch_3d(const u8 *frame) {
    RAM_U16(GM_USB_E5_3D_SNAPSHOT) = RAM_U16(GM_SETTINGS_LOCKED_WORD);
    RAM_U32(GM_USB_TX_LEN) = 0u;
    RAM_U32(GM_USB_TX_OFFSET) = 0u;

    u32 selector = (u32)frame[3];
    if (selector >= 0x10u && selector <= 0x53u) {
        u32 key = selector - 0x0fu;
        u32 target = gm_hash_table_lookup(GM_ROM_E5_3D_HASH_TABLE, 0x0fu, key);
        if (target != 0u) {
            return ((gm_e5_3d_handler_t)(uintptr_t)target)(
                key, key, target, GM_ROM_E5_3D_HASH_TABLE, 0u);
        }
    }
    return 0u;
}

/* @refactored GM5:0x4036e6ef GM1S:0x4036067a GM1:0x4036b9e2 */
u32 gm_usb_e5_dispatch(const u8 *frame) {
    RAM_U16(GM_USB_SENSE_KEY) = 0u;
    RAM_U16(GM_USB_SENSE_ASC) = 0u;
    RAM_U16(GM_USB_SENSE_ASCQ) = 0u;

    u8 subop = frame[2];
    RAM_U16(GM_USB_E5_SUBOPCODE) = (u16)subop;

    u32 result = 0u;
    if (subop == 0x3eu) {
        result = gm_usb_e5_dispatch_3e(frame);
    } else if (subop == 0x3du) {
        result = gm_usb_e5_dispatch_3d(frame);
    }
    return result & 0xffu;
}


/* ========================================================================== */
/* Section 8: Direct USB Service Opcode Handlers & Master Service Dispatcher  */
/* ========================================================================== */

/* @refactored GM5:0x4036d4d2 GM5:0x4036d61b GM5:0x4036d907 GM5:0x4036dab0 GM5:0x4036dab8 GM5:0x4036dac0 GM5:0x4036dac8 GM5:0x4036dad0 GM5:0x4036dad8 GM5:0x4036dae0 GM5:0x4036dae8 GM5:0x4036daf0 GM5:0x4036daf8 GM5:0x4036db00 GM5:0x4036dbcd GM5:0x4036dd25 GM5:0x4036dd2d GM5:0x4036dd35 GM5:0x4036dd3d GM5:0x4036dd45 GM5:0x4036dd4d GM5:0x4036dd55 GM5:0x4036dd5d GM5:0x4036dd65 GM5:0x4036dd6d GM5:0x4036dd75 GM5:0x4036dd7d GM5:0x4036ddb7 GM5:0x4036e38f GM5:0x4036e416 GM5:0x4036e69f GM5:0x4036f2d2 GM5:0x4036f2da GM5:0x4036f394 GM5:0x4036f619 */
u32 gm_usb_service_forward_generic(const u8 *frame) {
    return gm_usb_prepare_generic(frame);
}

/* @refactored GM5:0x4036d4da GM5:0x4036e304 */
u32 gm_usb_service_10_77_set_flag_and_prepare(const u8 *frame) {
    RAM_U16(GM_SETTINGS_SVC10_FLAG) = 1u;
    return gm_usb_prepare_generic(frame);
}

/* @refactored GM5:0x4036de64 */
u32 gm_usb_service_72_set_flag_and_prepare(const u8 *frame) {
    RAM_U16(GM_SETTINGS_SVC72_FLAG) = 1u;
    return gm_usb_prepare_generic(frame);
}

/* @refactored GM5:0x4036d4ea */
u32 gm_usb_service_35_read_bank_shadow(u8 *frame) {
    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;

    u32 word_idx = (u32)FIELD_U16(frame, 4);
    u32 area = (u32)frame[6];
    u32 bank_base;
    u32 word_limit;

    if (area == 0x10u || area == 0x11u) {
        bank_base = GM_SETTINGS_BANK0_BASE;
        word_limit = gm_usb_bank_query_size(area, 1u) & 0xffffu;
    } else if (area == 0x20u) {
        bank_base = GM_SETTINGS_BANK2_BASE;
        word_limit = gm_usb_bank_query_size(area, 1u) & 0xffffu;
    } else if (area == 0x60u || area == 0x61u || area == 0x62u || area == 0x63u) {
        bank_base = GM_USB_SVC34_FALLBACK_BUF;
        word_limit = 0u;
        word_idx = 0u;
    } else {
        bank_base = GM_USB_SVC34_FALLBACK_BUF;
        word_limit = 0xc00u;
    }

    if (word_idx < word_limit) {
        u16 val = RAM_U16(bank_base + word_idx * 2u);
        u8 reply[2];
        reply[0] = (u8)val;
        reply[1] = (u8)(val >> 8);
        return gm_usb_reply_build(8u, 0u, frame, reply, 0x36u, 2u);
    }
    return gm_usb_reply_ack(3u, frame);
}

/* @refactored GM5:0x4036d587 */
u32 gm_usb_service_34_write_bank_shadow(u8 *frame) {
    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;

    u32 word_idx = (u32)FIELD_U16(frame, 4);
    u16 write_val = FIELD_U16(frame, 6);
    u32 area = (u32)frame[8];
    u32 bank_base;
    u32 word_limit;

    if (area == 0x10u || area == 0x11u) {
        bank_base = GM_SETTINGS_BANK0_BASE;
        word_limit = gm_usb_bank_query_size(area, 1u) & 0xffffu;
    } else if (area == 0x20u) {
        bank_base = GM_SETTINGS_BANK2_BASE;
        word_limit = gm_usb_bank_query_size(area, 1u) & 0xffffu;
    } else if (area == 0x60u || area == 0x61u || area == 0x62u || area == 0x63u) {
        bank_base = GM_USB_SVC34_FALLBACK_BUF;
        word_limit = 0u;
        word_idx = 0u;
    } else {
        bank_base = GM_USB_SVC34_FALLBACK_BUF;
        word_limit = 0xc00u;
    }

    u32 status = 3u;
    if (word_idx < word_limit) {
        u32 target_addr = bank_base + word_idx * 2u;
        if (target_addr != GM_SETTINGS_LOCKED_WORD) {
            RAM_U16(target_addr) = write_val;
        }
        status = 0u;
    }
    return gm_usb_reply_ack(status, frame);
}

/* @refactored GM5:0x4036d623 */
u32 gm_usb_service_38_read_bank_rom(u8 *frame) {
    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;

    u8 area = frame[6];
    u32 bank_base = GM_USB_8K_XFER_BUF;
    u32 word_limit = 0u;

    if (area == 0x10u) {
        bank_base = GM_SETTINGS_BANK0_BASE;
        word_limit = (gm_usb_bank_query_size(0x10u, 0u) & 0xffffu) / 2u;
    } else if (area == 0x11u) {
        bank_base = GM_SETTINGS_BANK1_BASE;
        word_limit = (gm_usb_bank_query_size(0x11u, 0u) & 0xffffu) / 2u;
    } else if (area == 0x20u) {
        bank_base = GM_SETTINGS_BANK2_BASE;
        word_limit = (gm_usb_bank_query_size(0x20u, 0u) & 0xffffu) / 2u;
    }

    u32 word_idx = (u32)FIELD_U16(frame, 4);
    if (word_idx < word_limit) {
        u32 byte_off = word_idx * 2u;
        u8 reply[2];
        reply[0] = RAM_U8(bank_base + byte_off);
        reply[1] = RAM_U8(bank_base + byte_off + 1u);
        return gm_usb_reply_build(8u, 0u, frame, reply, 0x36u, 2u);
    }
    return gm_usb_reply_ack(3u, frame);
}

/* @refactored GM5:0x4036d6c0 */
u32 gm_usb_service_3e_read_bank_1k(u8 *frame) {
    u8 bank_sel = frame[4];
    u32 bank_base = (bank_sel == 1u) ? GM_SETTINGS_BANK1_BASE : GM_SETTINGS_BANK0_BASE;

    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;
    RAM_U32(GM_USB_TX_LEN) = 0x406u;

    if (bank_sel == 0u || bank_sel == 1u || bank_sel == 2u) {
        u32 page_base = bank_base + (u32)frame[1] * 0x400u;
        for (u32 off = 0u; off < 0x400u; off += 2u) {
            frame[4u + off] = RAM_U8(page_base + off);
            frame[5u + off] = RAM_U8(page_base + off + 1u);
        }
    }

    frame[0] = 1u;
    frame[1] = 0u;
    frame[2] = 0xffu;
    frame[3] = 5u;
    return gm_usb_reply_checksum(0x404u, 0x403u, frame, 1u);
}

/* @refactored GM5:0x4036d7a6 */
u32 gm_usb_service_3e_read_bank_8k(const u8 *frame) {
    u8 bank_sel = frame[4];
    u32 bank_base = (bank_sel == 1u) ? GM_SETTINGS_BANK1_BASE : GM_SETTINGS_BANK0_BASE;

    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;

    u8 *xfer_buf = U8_PTR(GM_USB_8K_XFER_BUF);
    for (u32 off = 0u; off < 0x2000u; off += 2u) {
        xfer_buf[4u + off] = RAM_U8(bank_base + off);
        xfer_buf[5u + off] = RAM_U8(bank_base + off + 1u);
    }

    RAM_U32(GM_USB_TX_LEN) = 0x2006u;
    xfer_buf[0] = 3u;
    xfer_buf[1] = 0u;
    xfer_buf[2] = 0xffu;
    xfer_buf[3] = 5u;

    gm_fw_cache_flush_8k(0x30u);
    gm_usb_reply_checksum(0x2004u, 0x2003u, xfer_buf, 1u);
    gm_fw_cache_flush_8k(0x30u);
    return 0u;
}

/* @refactored GM5:0x4036d844 */
u32 gm_usb_service_3d_write_bank_1k(u8 *frame) {
    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;

    u8 page_idx = frame[1];
    u32 dst_base = GM_SETTINGS_BANK0_BASE + (u32)page_idx * 0x400u;
    for (u32 off = 0u; off < 0x400u; off += 2u) {
        RAM_U8(dst_base + off) = frame[4u + off];
        RAM_U8(dst_base + off + 1u) = frame[5u + off];
    }

    if (page_idx == 7u) {
        return gm_usb_prepare_generic(frame);
    }
    return gm_usb_reply_ack(0u, frame);
}

/* @refactored GM5:0x4036d8a3 */
u32 gm_usb_service_3d_write_bank_8k(u8 *frame) {
    const u8 *xfer_buf = U8_PTR(GM_USB_8K_XFER_BUF);
    u32 block_idx = (u32)xfer_buf[1];

    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;

    u32 dst_base = GM_SETTINGS_BANK0_BASE + block_idx * 0x2000u;
    for (u32 off = 0u; off < 0x2000u; off += 2u) {
        RAM_U8(dst_base + off) = xfer_buf[4u + off];
        RAM_U8(dst_base + off + 1u) = xfer_buf[5u + off];
    }

    if (block_idx == 0u) {
        return gm_usb_prepare_generic(frame);
    }
    return gm_usb_reply_ack(0u, frame);
}

/* @refactored GM5:0x4036d90f */
u32 gm_usb_service_46_read_mmio_u16(u8 *frame) {
    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;

    u32 reg_idx = (u32)FIELD_U16(frame, 4);
    if (reg_idx < 0xffffu) {
        u16 val = RAM_U16(GM_MMIO_WINDOW_BASE + reg_idx * 2u);
        u8 reply[2];
        reply[0] = (u8)val;
        reply[1] = (u8)(val >> 8);
        return gm_usb_reply_build(8u, 0u, frame, reply, 0x36u, 2u);
    }
    return gm_usb_reply_ack(3u, frame);
}

/* @refactored GM5:0x4036d96a */
u32 gm_usb_service_47_write_mmio_u16(u8 *frame) {
    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;

    u32 byte_off = (u32)FIELD_U16(frame, 4) * 2u;
    RAM_U16(GM_MMIO_WINDOW_BASE + byte_off) = FIELD_U16(frame, 6);
    return gm_usb_reply_ack(0u, frame);
}

/* @refactored GM5:0x4036db08 */
u32 gm_usb_service_66_read_staging_1k(u8 *frame) {
    if (frame[4] == 0u) {
        return gm_usb_prepare_generic(frame);
    }

    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;
    RAM_U32(GM_USB_TX_LEN) = 0x406u;

    for (u32 off = 0u; off < 0x400u; off += 2u) {
        frame[4u + off] = RAM_U8(GM_SETTINGS_STAGING_1K + off);
        frame[5u + off] = RAM_U8(GM_SETTINGS_STAGING_1K + off + 1u);
    }
    frame[0] = 1u;
    frame[1] = 0u;
    frame[2] = 0xffu;
    frame[3] = 5u;
    return gm_usb_reply_checksum(0x404u, 0x403u, frame, 1u);
}

/* @refactored GM5:0x4036db75 GM5:0x4036dba1 */
u32 gm_usb_service_67_69_write_staging_1k(const u8 *frame) {
    for (u32 off = 0u; off < 0x400u; off += 2u) {
        RAM_U8(GM_SETTINGS_STAGING_1K + off) = frame[4u + off];
        RAM_U8(GM_SETTINGS_STAGING_1K + off + 1u) = frame[5u + off];
    }
    return gm_usb_prepare_generic(frame);
}

/* @refactored GM5:0x4036dd85 */
u32 gm_usb_service_5e_ext_ctrl(u8 *frame) {
    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;

    if (frame[4] == 0u) {
        gm_fw_ext_ctrl_5e_zero(0u);
    } else {
        gm_fw_ext_ctrl_5e_nz((u32)frame[4]);
    }
    return gm_usb_reply_ack(0u, frame);
}

/* @refactored GM5:0x4036ddbf GM1S:0x4035fd4a */
u32 gm_usb_service_2e_ext_ctrl(u8 *frame) {
    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;

    if (frame[4] == 0u) {
        gm_fw_ext_ctrl_2e_zero(0u);
    } else {
        gm_fw_ext_ctrl_2e_nz((u32)frame[4]);
    }
    return gm_usb_reply_ack(0u, frame);
}

/* @refactored GM5:0x4036ddf2 GM1S:0x4035fd7d */
u32 gm_usb_service_2f_ext_ctrl(u8 *frame) {
    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;

    gm_fw_ext_ctrl_2f((u32)frame[4]);
    return gm_usb_reply_ack(0u, frame);
}

/* @refactored GM5:0x4036de17 GM1S:0x4035fda2 */
u32 gm_usb_service_71_toggle_mode_flag(u8 *frame) {
    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;

    bool should_prepare = (frame[4] == 0u)
                              ? (RAM_U16(GM_SETTINGS_MODE_FLAG) == 1u)
                              : (RAM_U16(GM_SETTINGS_MODE_FLAG) == 0u);
    if (should_prepare) {
        RAM_U16(GM_SETTINGS_MODE_FLAG) = (u16)(RAM_U16(GM_SETTINGS_MODE_FLAG) | 0x0100u);
        return gm_usb_prepare_generic(frame);
    }
    return gm_usb_reply_ack(0u, frame);
}

/* @refactored GM5:0x4036de74 GM1S:0x4035fdff */
u32 gm_usb_service_73_read_fw_version_words(u8 *frame) {
    u16 words[4];

    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;
    for (u32 i = 0u; i < 4u; i++) {
        words[i] = RAM_U16(GM_ROM_VERSION_WORDS_ADDR + i * 2u);
    }
    return gm_usb_reply_build(8u, 0u, frame, words, 0x74u, 8u);
}

/* @refactored GM5:0x4036deb0 GM1S:0x4035fe3b */
u32 gm_usb_service_70_read_rom_u16(u8 *frame) {
    u8 reply[2];

    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;
    u32 byte_off = read_le32(frame + 4) * 2u;
    reply[0] = RAM_U8(GM_ROM_BASE_ADDR + byte_off);
    reply[1] = RAM_U8(GM_ROM_BASE_ADDR + byte_off + 1u);
    return gm_usb_reply_build(8u, 0u, frame, reply, 0x36u, 2u);
}

/* @refactored GM5:0x4036df08 GM1S:0x4035fe93 */
u32 gm_usb_service_75_read_scaled_mem_u16(u8 *frame) {
    u8 reply[10];
    u8 ext_buf[4] = {0u, 0u, 0u, 0u};

    gm_fw_memset(0u, sizeof(reply), reply);
    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;

    u32 reply_op = 0x36u;
    u32 payload_len = 2u;
    u8 addr_mode = RAM_U8(GM_USB_ADDR_MODE);

    if (addr_mode == 0u) {
        u32 byte_addr = GM_DIRECT_SCALED_MEM_BASE + read_le32(frame + 4) * 2u;
        reply[0] = RAM_U8(byte_addr);
        reply[1] = RAM_U8(byte_addr + 1u);
    } else {
        u32 err = gm_fw_ext_mem_read(read_le32(frame + 4), 2u, ext_buf, (u32)addr_mode);
        if (err != 0u) {
            reply_op = 1u;
            payload_len = 1u;
        } else {
            reply[0] = ext_buf[0];
            reply[1] = ext_buf[1];
        }
    }
    return gm_usb_reply_build(8u, 0u, frame, reply, reply_op, payload_len);
}

/* @refactored GM5:0x4036df9e GM5:0x4036e086 GM1S:0x4035ff29 GM1S:0x40360011 */
u32 gm_usb_service_76_9c_write_mem_u16(u8 *frame) {
    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;

    u32 status = 0u;
    u32 target_addr = read_le32(frame + 4);
    u16 write_val = FIELD_U16(frame, 8);
    u8 addr_mode = RAM_U8(GM_USB_ADDR_MODE);

    if (addr_mode == 0u) {
        RAM_U16(target_addr) = write_val;
    } else {
        if (gm_fw_ext_mem_write(target_addr, 2u, &write_val, (u32)addr_mode) != 0u) {
            status = 1u;
        }
    }
    return gm_usb_reply_ack(status, frame);
}

/* @refactored GM5:0x4036e00f GM1S:0x4035ff9a */
u32 gm_usb_service_9b_read_mem_u16(u8 *frame) {
    u16 val_buf = 0u;
    u8 ext_buf[20];

    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;

    u32 target_addr = read_le32(frame + 4);
    u8 addr_mode = RAM_U8(GM_USB_ADDR_MODE);

    if (addr_mode != 0u) {
        if (gm_fw_ext_mem_read(target_addr, 2u, ext_buf, (u32)addr_mode) != 0u) {
            ext_buf[0] = 1u;
            return gm_usb_reply_build(8u, 0u, frame, ext_buf, 1u, 1u);
        }
        val_buf = read_le16(ext_buf);
    } else {
        val_buf = RAM_U16(target_addr);
    }
    return gm_usb_reply_build(8u, 0u, frame, &val_buf, 0x36u, 2u);
}

/* @refactored GM5:0x4036e0f7 GM1S:0x40360082 */
u32 gm_usb_service_48_rw_mem_u16_u32(u8 *frame) {
    u32 write_val = 0u;
    u32 ext_buf[3] = {0u, 0u, 0u};
    u8 resp[5] = {0u, 0u, 0u, 0u, 0u};

    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;

    u8 width_sel = frame[5];
    u32 target_addr = read_le32(frame + 6);
    u8 addr_mode = RAM_U8(GM_USB_ADDR_MODE);
    u32 access_bytes = (width_sel == 0u) ? 2u : 4u;

    if (frame[4] != 0u) {
        if (width_sel == 0u) {
            write_val = (u32)read_le16(frame + 10);
        } else {
            write_val = read_le32(frame + 10);
        }
        if (addr_mode == 0u) {
            if (width_sel == 0u) {
                RAM_U16(target_addr) = (u16)write_val;
            } else {
                RAM_U32(target_addr) = write_val;
            }
        } else {
            if (gm_fw_ext_mem_write(target_addr, access_bytes, &write_val, (u32)addr_mode) != 0u) {
                u8 err_byte = 1u;
                return gm_usb_reply_build(8u, 0u, frame, &err_byte, 1u, 1u);
            }
        }
    }

    u32 read_val;
    if (addr_mode == 0u) {
        read_val = (width_sel == 0u) ? (u32)RAM_U16(target_addr) : RAM_U32(target_addr);
    } else {
        if (gm_fw_ext_mem_read(target_addr, access_bytes, ext_buf, (u32)addr_mode) != 0u) {
            u8 err_byte = 1u;
            return gm_usb_reply_build(8u, 0u, frame, &err_byte, 1u, 1u);
        }
        read_val = (width_sel == 0u) ? (ext_buf[0] & 0xffffu) : ext_buf[0];
    }

    resp[0] = width_sel;
    resp[1] = (u8)read_val;
    resp[2] = (u8)(read_val >> 8);
    if (width_sel != 0u) {
        resp[3] = (u8)(read_val >> 16);
        resp[4] = (u8)(read_val >> 24);
    }
    return gm_usb_reply_build(8u, 0u, frame, resp, 0x49u, 5u);
}

/* @refactored GM5:0x4036e24c GM1S:0x403601d7 */
u32 gm_usb_service_4a_write_mem_u16_u32(u8 *frame) {
    u32 write_val = 0u;

    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;

    u8 width_sel = frame[5];
    u32 target_addr = read_le32(frame + 6);
    u8 addr_mode = RAM_U8(GM_USB_ADDR_MODE);

    if (frame[4] != 0u) {
        if (width_sel == 0u) {
            write_val = (u32)read_le16(frame + 10);
        } else {
            write_val = read_le32(frame + 10);
        }
        if (addr_mode == 0u) {
            if (width_sel == 0u) {
                RAM_U16(target_addr) = (u16)write_val;
            } else {
                RAM_U32(target_addr) = write_val;
            }
        } else {
            u32 access_bytes = (width_sel == 0u) ? 2u : 4u;
            if (gm_fw_ext_mem_write(target_addr, access_bytes, &write_val, (u32)addr_mode) != 0u) {
                u8 err_byte = 1u;
                return gm_usb_reply_build(8u, 0u, frame, &err_byte, 1u, 1u);
            }
        }
    }
    return gm_usb_reply_ack(0u, frame);
}

/* @refactored GM5:0x4036e314 GM1S:0x4036029f */
u32 gm_usb_service_78_read_status_snapshot(const u8 *frame) {
    if (RAM_S16(GM_USB_SVC78_DIRECT_FLAG) == 0) {
        return gm_usb_prepare_generic(frame);
    }

    u8 snapshot[9];
    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;

    const u8 *data0 = U8_PTR(GM_USB_SVC78_DATA0);
    const u8 *data1 = U8_PTR(GM_USB_SVC78_DATA1);
    for (u32 i = 0u; i < 4u; i++) {
        snapshot[i] = data0[i];
    }
    for (u32 i = 0u; i < 4u; i++) {
        snapshot[4u + i] = data1[i];
    }
    snapshot[8] = RAM_U8(GM_USB_SVC78_DATA_TAIL);

    gm_usb_reply_build(8u, 0u, U8_PTR(GM_USB_TX_BUF), snapshot, 0x79u, 8u);
    RAM_U16(GM_USB_SVC78_CLEAR_FLAG) = 0u;
    return 0u;
}

/* @refactored GM5:0x4036e397 GM1S:0x40360322 */
u32 gm_usb_service_92_ext_query(u8 *frame) {
    u8 out_byte = 0u;

    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;

    s8 ret = (s8)gm_fw_ext_query_92((u32)frame[4], 0u, &out_byte);
    if (ret < 0) {
        return gm_usb_reply_ack(3u, frame);
    }
    return gm_usb_reply_build(8u, 0u, frame, &out_byte, 0x93u, 1u);
}

/* @refactored GM5:0x4036e3e6 GM1S:0x40360371 */
u32 gm_usb_service_80_read_rom_flag_byte(u8 *frame) {
    u8 flag_byte = RAM_U8(GM_ROM_FLAG_BYTE_ADDR);

    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;
    return gm_usb_reply_build(8u, 0u, frame, &flag_byte, 0x81u, 1u);
}

/* @refactored GM5:0x4036e41e GM1S:0x403603a9 */
u32 gm_usb_service_5c_read_mem_range_1k(u8 *frame) {
    u32 start_addr = read_le32(frame + 4);
    u32 end_addr = read_le32(frame + 8);

    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;
    RAM_U32(GM_USB_TX_LEN) = 0x406u;

    if (end_addr != start_addr) {
        u32 range_len = end_addr - start_addr;
        const u8 *src = U8_PTR(start_addr);
        for (u32 off = 0u; off < range_len; off += 2u) {
            frame[4u + off] = src[off];
            frame[5u + off] = src[off + 1u];
        }
    }

    frame[0] = 1u;
    frame[1] = 0u;
    frame[2] = 0xffu;
    frame[3] = 5u;
    return gm_usb_reply_checksum(0x404u, 0x403u, frame, 1u);
}

/* @refactored GM5:0x4036e4ab GM1S:0x40360436 */
u32 gm_usb_service_94_query_status_word(u8 *frame) {
    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;

    u32 selector = (u32)frame[4];
    if (selector < 0xa8u) {
        u32 target = gm_hash_table_lookup(GM_ROM_SVC94_HASH_TABLE, 0x1fu, selector + 1u);
        if (target != 0u) {
            return ((lumix_u32_fn0_t)(uintptr_t)target)();
        }
    }

    u8 zero_word[2] = {0u, 0u};
    return gm_usb_reply_build(8u, 0u, frame, zero_word, 0x36u, 2u);
}

/* @refactored GM5:0x4036e5ba GM1S:0x40360545 */
u32 gm_usb_service_96_write_adj_word(u8 *frame) {
    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;

    u16 val = FIELD_U16(frame, 6);
    u32 selector = (u32)FIELD_U16(frame, 4);
    const gm_hash_entry_t *table = (const gm_hash_entry_t *)(uintptr_t)GM_ROM_SVC96_HASH_TABLE;

    if (selector < 9u || selector > 0xa7u) {
        val = 0u;
    } else {
        u32 key = selector - 8u;
        u32 slot = key & 0x0fu;
        if (table[slot].key != key) {
            val = 0u;
        } else {
            switch (slot) {
            case 1u:
                RAM_U16(GM_SVC96_WORD09_ADDR) = val;
                break;
            case 8u:
            case 9u:
            case 10u:
            case 11u:
            case 12u:
            case 13u:
            case 14u:
            case 15u:
                RAM_U16(GM_SVC96_ADJ_WORD_BASE + (slot - 8u) * 2u) = val;
                break;
            default:
                val = 0u;
                break;
            }
        }
    }

    u8 reply[2];
    reply[0] = (u8)val;
    reply[1] = (u8)(val >> 8);
    return gm_usb_reply_build(8u, 0u, frame, reply, 0x36u, 2u);
}

/* @refactored GM5:0x4036ee9c GM5:0x4036eea4 GM1S:0x40360e27 GM1S:0x40360e2f */
u32 gm_usb_service_b0_b2_usbmnt_forward(u8 *frame) {
    return gm_usb_usbmnt_build_pending_msg(frame);
}

/* @refactored GM5:0x4036f2c2 GM1S:0x4036124d */
u32 gm_usb_service_08_prepare_and_ack(u8 *frame) {
    gm_usb_prepare_generic(frame);
    return gm_usb_reply_ack(0u, frame);
}

/* @refactored GM5:0x4036f2fa GM1S:0x40361285 */
u32 gm_usb_service_15_store_and_notify(u8 *frame) {
    RAM_U16(GM_USB_SVC15_VALUE) = FIELD_U16(frame, 4);
    RAM_U16(GM_USB_SVC15_CLEAR) = 0u;
    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;

    gm_usb_reply_ack(0u, frame);
    return gm_usb_return_event((s32)RAM_S16(GM_USB_RETURN_MBX_ID),
                               0x12u,
                               GM_USB_RETURN_EVENT_CTX,
                               0x14u,
                               0x1400fu,
                               0u,
                               0u);
}

/* @refactored GM5:0x4036f361 GM1S:0x403612ec */
u32 gm_usb_service_8e_read_const_ffff(u8 *frame) {
    u16 resp[2] = {0xffffu, 0xffffu};

    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;
    return gm_usb_reply_build(8u, 0u, frame, resp, 0x8fu, 4u);
}

/* @refactored GM5:0x4036f39c GM1S:0x40361327 */
u32 gm_usb_service_c0_c2_class3_dispatch(u8 *frame) {
    u8 err_payload[3];

    err_payload[0] = frame[4];
    err_payload[1] = frame[5];
    u32 kind = (u32)err_payload[1];

    if (kind == 0u || kind > 0x0eu) {
        err_payload[2] = 5u;
        return gm_usb_reply_build(5u, 0u, U8_PTR(GM_USB_TX_BUF), err_payload, (u32)frame[3], 3u);
    }
    if (kind == 0x0eu) {
        return gm_usb_prepare_class3_extended((u32)err_payload[0], frame);
    }
    return gm_usb_usbmnt_build_pending_msg(frame);
}

/* @refactored GM5:0x4036f621 GM1S:0x403615ac */
u32 gm_usb_service_a2_set_shadow_selector(u8 *frame) {
    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;

    u8 sel = frame[4];
    if (sel <= 3u) {
        RAM_U16(GM_SETTINGS_SHADOW_SEL) = (u16)(sel + 1u);
    } else {
        RAM_U16(GM_SETTINGS_SHADOW_SEL) = 0u;
    }
    return gm_usb_reply_ack(0u, frame);
}

/* @refactored GM5:0x4036f66c GM1S:0x403615f7 */
u32 gm_usb_service_d0_set_flag(u8 *frame) {
    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;
    RAM_U16(GM_USB_SVC_D0_FLAG) = (u16)frame[4];
    return gm_usb_reply_ack(0u, frame);
}

/* @refactored GM5:0x4036f68e GM1S:0x40361619 */
u32 gm_usb_service_d1_set_flag(u8 *frame) {
    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;
    RAM_U16(GM_USB_SVC_D1_FLAG) = (u16)(frame[4] | 0x80u);
    return gm_usb_reply_ack(0u, frame);
}

/* @refactored GM5:0x4036f6b3 GM1S:0x4036163e */
u32 gm_usb_service_d2_set_flag(u8 *frame) {
    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;
    RAM_U16(GM_USB_SVC_D2_FLAG) = (u16)(frame[4] | 0x80u);
    return gm_usb_reply_ack(0u, frame);
}

/* @refactored GM5:0x4036f6d8 GM1S:0x40361663 */
u32 gm_usb_service_d3_set_flag(u8 *frame) {
    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;
    RAM_U16(GM_USB_SVC_D3_FLAG) = (u16)(frame[4] | 0x80u);
    return gm_usb_reply_ack(0u, frame);
}

/* @refactored GM5:0x4036f6fd GM1S:0x40361688 */
u32 gm_usb_service_06_addr_mode(u8 *frame) {
    u8 reply[10];

    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;
    gm_fw_memset(0u, sizeof(reply), reply);

    if (frame[4] != 0u && frame[5] < 5u) {
        RAM_U8(GM_USB_ADDR_MODE) = frame[5];
    }
    reply[0] = RAM_U8(GM_USB_ADDR_MODE);
    reply[1] = 2u;
    return gm_usb_reply_build(8u, 0u, frame, reply, 0x36u, 2u);
}

/* @refactored GM5:0x4036f759 GM1S:0x403616e4 */
u32 gm_usb_service_4b_read_zero_u16(u8 *frame) {
    u8 reply[10];

    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;
    gm_fw_memset(0u, sizeof(reply), reply);
    reply[0] = 0u;
    reply[1] = 0u;
    return gm_usb_reply_build(8u, 0u, frame, reply, 0x36u, 2u);
}

/* @refactored GM5:0x4036f80f GM1S:0x4036179a */
u32 gm_usb_service_3a_query_bank_meta(u8 *frame) {
    u8 resp[300];
    u32 hdr_len;
    u32 payload_len;

    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;
    gm_fw_memset(0u, sizeof(resp), resp);

    if (frame[4] == 1u) {
        u8 bank_id = frame[5];
        if (bank_id > 3u) {
            bank_id++;
        }
        u32 size_bytes = 0u;
        gm_fw_bank_query_bytes((u32)bank_id, &size_bytes);
        u32 area_code = gm_usb_bank_id_convert((u32)bank_id, 0u);
        resp[0] = 1u;
        resp[1] = (u8)area_code;
        write_le32(resp + 2, size_bytes);
        hdr_len = 8u;
        payload_len = 6u;
    } else if (frame[4] == 2u) {
        resp[0] = 5u;
        hdr_len = 8u;
        payload_len = 1u;
    } else {
        u8 count = 0u;
        u8 *cursor = resp + 1;
        for (u32 bank_id = 0u; bank_id < 6u; bank_id++) {
            if (bank_id != 3u && bank_id != 4u) {
                u32 size_bytes = 0u;
                gm_fw_bank_query_bytes(bank_id, &size_bytes);
                u32 area_code = gm_usb_bank_id_convert(bank_id, 0u);
                count++;
                *cursor = (u8)area_code;
                write_le32(cursor + 1, size_bytes >> 1);
                cursor += 5;
            }
        }
        resp[0] = count;
        hdr_len = 0x10u;
        payload_len = 0xfbu;
    }

    return gm_usb_reply_build(hdr_len, 0u, frame, resp, 0x3bu, payload_len);
}

/* @refactored GM5:0x4036f912 GM1S:0x4036189d */
u32 gm_usb_service_4e_ack(u8 *frame) {
    RAM_U16(GM_USB_PHASE) = 3u;
    RAM_U16(GM_USB_IO_STATE) = 2u;
    return gm_usb_reply_ack(0u, frame);
}

/* @refactored GM5:0x4036cc89 */
u32 gm_usb_service_dispatch(u8 *frame) {
    u32 opcode = (u32)RAM_U16(GM_USB_SERVICE_OPCODE);

    if (opcode >= 0xd4u) {
        return gm_usb_service_reject_nak(frame);
    }

    switch (opcode) {
    case 0x00u:
    case 0x01u:
        return opcode * 4u;
    case 0x02u:
    case 0x1fu:
    case 0x2au:
    case 0x2cu:
    case 0x2du:
    case 0x30u:
    case 0x31u:
    case 0x32u:
    case 0x33u:
    case 0x37u:
    case 0x39u:
    case 0x40u:
    case 0x41u:
    case 0x42u:
    case 0x44u:
    case 0x45u:
    case 0x4cu:
    case 0x4du:
    case 0x53u:
    case 0x54u:
    case 0x55u:
    case 0x56u:
    case 0x57u:
    case 0x58u:
    case 0x61u:
    case 0x62u:
    case 0x63u:
    case 0x64u:
    case 0x65u:
    case 0x6au:
    case 0x7bu:
    case 0x83u:
    case 0x95u:
    case 0xa0u:
    case 0xa1u:
        return gm_usb_service_forward_generic(frame);
    case 0x06u:
        return gm_usb_service_06_addr_mode(frame);
    case 0x08u:
        return gm_usb_service_08_prepare_and_ack(frame);
    case 0x10u:
    case 0x77u:
        return gm_usb_service_10_77_set_flag_and_prepare(frame);
    case 0x15u:
        return gm_usb_service_15_store_and_notify(frame);
    case 0x28u:
        return gm_usb_service_28_prepare(frame);
    case 0x2bu:
        return gm_usb_service_2b_prepare(frame);
    case 0x2eu:
        return gm_usb_service_2e_ext_ctrl(frame);
    case 0x2fu:
        return gm_usb_service_2f_ext_ctrl(frame);
    case 0x34u:
        return gm_usb_service_34_write_bank_shadow(frame);
    case 0x35u:
        return gm_usb_service_35_read_bank_shadow(frame);
    case 0x38u:
        return gm_usb_service_38_read_bank_rom(frame);
    case 0x3au:
        return gm_usb_service_3a_query_bank_meta(frame);
    case 0x3du:
        if (RAM_U16(GM_SETTINGS_8K_MODE_FLAG) == 1u) {
            return gm_usb_service_3d_write_bank_8k(frame);
        }
        return gm_usb_service_3d_write_bank_1k(frame);
    case 0x3eu:
        if (RAM_U16(GM_SETTINGS_8K_MODE_FLAG) == 1u) {
            return gm_usb_service_3e_read_bank_8k(frame);
        }
        return gm_usb_service_3e_read_bank_1k(frame);
    case 0x46u:
        return gm_usb_service_46_read_mmio_u16(frame);
    case 0x47u:
        return gm_usb_service_47_write_mmio_u16(frame);
    case 0x48u:
        return gm_usb_service_48_rw_mem_u16_u32(frame);
    case 0x4au:
        return gm_usb_service_4a_write_mem_u16_u32(frame);
    case 0x4bu:
        return gm_usb_service_4b_read_zero_u16(frame);
    case 0x4eu:
        return gm_usb_service_4e_ack(frame);
    case 0x5au:
        return gm_usb_service_5a_preserve_ranges(frame);
    case 0x5bu:
        return gm_usb_service_5b_upload_page(frame);
    case 0x5cu:
        return gm_usb_service_5c_read_mem_range_1k(frame);
    case 0x5eu:
        return gm_usb_service_5e_ext_ctrl(frame);
    case 0x66u:
    case 0x68u:
        return gm_usb_service_66_read_staging_1k(frame);
    case 0x67u:
    case 0x69u:
    case 0x6bu:
    case 0x6cu:
    case 0x6du:
    case 0x6eu:
        return gm_usb_service_67_69_write_staging_1k(frame);
    case 0x70u:
        return gm_usb_service_70_read_rom_u16(frame);
    case 0x71u:
        return gm_usb_service_71_toggle_mode_flag(frame);
    case 0x72u:
        return gm_usb_service_72_set_flag_and_prepare(frame);
    case 0x73u:
        return gm_usb_service_73_read_fw_version_words(frame);
    case 0x75u:
        return gm_usb_service_75_read_scaled_mem_u16(frame);
    case 0x76u:
    case 0x9cu:
        return gm_usb_service_76_9c_write_mem_u16(frame);
    case 0x78u:
        return gm_usb_service_78_read_status_snapshot(frame);
    case 0x7cu:
    case 0x7du:
    case 0x7eu:
        return gm_usb_service_reject_nak(frame);
    case 0x80u:
        return gm_usb_service_80_read_rom_flag_byte(frame);
    case 0x8eu:
        return gm_usb_service_8e_read_const_ffff(frame);
    case 0x92u:
        return gm_usb_service_92_ext_query(frame);
    case 0x94u:
        return gm_usb_service_94_query_status_word(frame);
    case 0x96u:
        return gm_usb_service_96_write_adj_word(frame);
    case 0x9bu:
        return gm_usb_service_9b_read_mem_u16(frame);
    case 0xa2u:
        return gm_usb_service_a2_set_shadow_selector(frame);
    case 0xb0u:
    case 0xb2u:
        return gm_usb_service_b0_b2_usbmnt_forward(frame);
    case 0xb4u:
        return gm_usb_service_b4_prepare(frame);
    case 0xc0u:
    case 0xc2u:
        return gm_usb_service_c0_c2_class3_dispatch(frame);
    case 0xd0u:
        return gm_usb_service_d0_set_flag(frame);
    case 0xd1u:
        return gm_usb_service_d1_set_flag(frame);
    case 0xd2u:
        return gm_usb_service_d2_set_flag(frame);
    case 0xd3u:
        return gm_usb_service_d3_set_flag(frame);
    default:
        return gm_usb_service_reject_nak(frame);
    }
}

/* Refactored readable C11 module: Panasonic Lumix GM1 / GM1S USB Direct
 * Handlers (Cluster A).
 *
 * Covers 143 aligned body groups (224 model entries: 137 GM1 + 87 GM1S):
 *   - Camera calibration / adjustment sequence state machine & ROM table loaders
 *   - USB descriptor vendor string builders, EP2 FIFO TX, and disconnect/reset
 *   - USB Mass Storage Bulk-Only Transport (BOT) & SCSI command engine
 *   - Settings-bank ID/size helpers, Class-1/2/3 USBMNT packager, SCSI E5 tables
 *   - Direct USB service opcode handlers (0x02..0xD3) and master service dispatcher
 *
 * Canonical RAM addresses in shared GM1 / GM1S function bodies follow GM1 layout;
 * GM1S counterpart RAM offsets are:
 *   - USB lower state block (0x702491bc..0x70249fb4): GM1S = GM1 + 0xa34dc
 *   - USB/SCSI upper state  (0x7024a9b0..0x7024b0e0): GM1S = GM1 + 0xa34d4
 *   - Settings banks: GM1 RAM 0x7000d534 / 0x70011534 / 0x70019534 (flash
 *     0x41fa0000 / 0x41fc0000 / 0x41fe0000) vs GM1S SRAM 0x7bfb0000 / 0x7bfd0000
 *     / 0x7bfd4800 / 0x702ee818; 8 KiB bounce buffer GM1 0xb1275100 vs GM1S 0xb1485c00.
 *   - USB peripheral controller MMIO (0x9c0074xx), direct MMIO window (0x9c000000),
 *     and ROM info header (0x400006a0..0x400006b1) are identical across models.
 *
 * Functions whose logic or constants differ between GM1 and GM1S (vendor/product
 * string lengths, bank fallback sizes 0x800 vs 0xc00, flash vs SRAM bank addresses,
 * and calibration engine op tables) are emitted as explicit model-specific variants.
 *
 * Descriptive protocol-analysis C11 only; not rebuildable camera firmware.
 */
#include "lumix_usb_common.h"

/* ========================================================================== */
/* Section 1: Hardware Registers, RAM State, ROM Tables, and Extern Callees   */
/* ========================================================================== */

/* USB Device Controller MMIO (0x9c0074xx, identical on GM1 / GM1S / GM5) */
#define GM_USB_HW_EP_INDEX_REG          0x9c00740eu
#define GM_USB_HW_EP_CONFIG_REG         0x9c007420u
#define GM_USB_HW_EP2_FIFO_REG          0x9c007464u

/* Direct MMIO register window base (service opcodes 0x46 / 0x47) */
#define GM_MMIO_WINDOW_BASE             0x9c000000u

/* ROM info header addresses (identical on GM1 / GM1S / GM5) */
#define GM_ROM_BASE_ADDR                0x40000000u
#define GM_ROM_FW_REV_BCD_ADDR          0x400006a0u
#define GM_ROM_VERSION_WORDS_ADDR       0x400006a2u
#define GM_ROM_FLAG_BYTE_ADDR           0x400006b1u

/* Direct-mode scaled memory read base (opcode 0x75: 0xb0000000 == -0x50000000) */
#define GM_DIRECT_SCALED_MEM_BASE       0xb0000000u

/* GM1 flash/RAM settings banks & descriptor buffers */
#define GM1_FLASH_BANK10_BASE           0x41fa0000u
#define GM1_FLASH_BANK11_BASE           0x41fc0000u
#define GM1_FLASH_BANK20_BASE           0x41fe0000u
#define GM1_SETTINGS_BANK0_BASE         0x7000d534u
#define GM1_SETTINGS_MODE_FLAG          0x7000d85cu
#define GM1_SETTINGS_SVC72_FLAG         0x7000d85eu
#define GM1_SETTINGS_LOCKED_WORD        0x7000d864u
#define GM1_SETTINGS_SVC10_FLAG         0x7000d86cu
#define GM1_SETTINGS_SHADOW_SEL         0x7000dff4u
#define GM1_SETTINGS_STAGING_1K         0x7000ee34u
#define GM1_SETTINGS_BANK2_BASE         0x70011534u
#define GM1_CAL_TABLE_VARIANT_FLAG      0x7001174eu
#define GM1_CAL_STEP_ALT_FLAG           0x70011752u
#define GM1_CAL_ADJ_WORD_BASE           0x70011754u
#define GM1_CAL_CLEAR_WORD_1B34         0x70011b34u
#define GM1_CAL_CLEAR_WORD_1B3C         0x70011b3cu
#define GM1_CAL_CLEAR_WORD_1B50         0x70011b50u
#define GM1_SVC96_WORD09_ADDR           0x70013336u
#define GM1_SETTINGS_8K_MODE_FLAG       0x70019338u
#define GM1_CAL_STEP_PARAM_937C         0x7001937cu
#define GM1_DESC_VENDOR_STR_ADDR        0x70019434u
#define GM1_DESC_PRODUCT_STR_ADDR       0x70019444u
#define GM1_CAL_TIMER_DELAY_B           0x70019482u
#define GM1_CAL_TIMER_DELAY_A           0x70019484u
#define GM1_CAL_RETRY_DELAY_DEF         0x70019514u
#define GM1_CAL_RETRY_DELAY_ERR         0x70019516u
#define GM1_CAL_RETRY_DELAY_OP12        0x7001951cu
#define GM1_CAL_RETRY_DELAY_OK_11       0x70019522u
#define GM1_CAL_RETRY_DELAY_ERR_11      0x70019526u
#define GM1_CAL_STEP_PARAM_952C         0x7001952cu
#define GM1_SETTINGS_FALLBACK_BANK      0x70019534u
#define GM1_USB_E5_3D_SNAPSHOT          0x7001953au
#define GM1_USB_SVC78_DIRECT_FLAG       0x70019544u
#define GM1_USB_SVC_D1_FLAG             0x70019594u
#define GM1_USB_SVC_D2_FLAG             0x70019596u
#define GM1_USB_SVC_D0_FLAG             0x70019598u
#define GM1_USB_SVC_D3_FLAG             0x7001959au
#define GM1_USB_8K_XFER_BUF             0xb1275100u

/* GM1S SRAM settings banks & descriptor buffers */
#define GM1S_SETTINGS_BANK0_BASE        0x7bfb0000u
#define GM1S_SETTINGS_SVC72_FLAG        0x7bfb032au
#define GM1S_SETTINGS_LOCKED_WORD       0x7bfb0330u
#define GM1S_SETTINGS_SVC10_FLAG        0x7bfb0338u
#define GM1S_SETTINGS_STAGING_1K        0x7bfb1900u
#define GM1S_SETTINGS_BANK1_BASE        0x7bfd0000u
#define GM1S_SETTINGS_BANK2_BASE        0x7bfd4800u
#define GM1S_CAL_TABLE_VARIANT_FLAG     0x7bfd4a1au
#define GM1S_CAL_STEP_ALT_FLAG          0x7bfd4a1eu
#define GM1S_CAL_CLEAR_WORD_4E00        0x7bfd4e00u
#define GM1S_CAL_CLEAR_WORD_4E08        0x7bfd4e08u
#define GM1S_CAL_CLEAR_WORD_4E1C        0x7bfd4e1cu
#define GM1S_CAL_STEP_PARAM_E648        0x7bfde648u
#define GM1S_CAL_TIMER_DELAY_B          0x7bfde74eu
#define GM1S_CAL_TIMER_DELAY_A          0x7bfde750u
#define GM1S_CAL_STEP_PARAM_E7F8        0x7bfde7f8u
#define GM1S_DESC_VENDOR_STR_ADDR       0x7bfe0540u
#define GM1S_DESC_PRODUCT_STR_ADDR      0x7bfe0560u
#define GM1S_SETTINGS_FALLBACK_BANK     0x702ee818u
#define GM1S_USB_PHASE                  0x702ed27au
#define GM1S_USB_IO_STATE               0x702ed27cu
#define GM1S_USB_TX_LEN                 0x702ed3e8u
#define GM1S_USB_8K_XFER_BUF            0xb1485c00u

/* GM1 USB / SCSI subsystem RAM state (GM1S lower = +0xa34dc, upper = +0xa34d4) */
#define GM1_USB_NOTIFY_EVENT_10         0x702491bcu
#define GM1_USB_NOTIFY_EVENT_11         0x702491c0u
#define GM1_USB_MEDIA_STATE             0x702491c6u
#define GM1_USB_SERVICE_OPCODE          0x702492d6u
#define GM1_USB_RETURN_EVENT_CTX        0x702492dcu
#define GM1_USB_PHASE                   0x70249d9eu
#define GM1_USB_IO_STATE                0x70249da0u
#define GM1_USB_TX_DONE_FLAG            0x70249da5u
#define GM1_USB_DISCONNECT_MODE         0x70249daau
#define GM1_USB_TX_DONE_ALT_FLAG        0x70249dacu
#define GM1_USB_CBW_TAG                 0x70249dc8u
#define GM1_USB_CBW_DATA_LEN            0x70249dccu
#define GM1_USB_CBW_FLAGS               0x70249dd0u
#define GM1_USB_CBW_CDB_BASE            0x70249dd4u
#define GM1_USB_CSW_TAG                 0x70249e40u
#define GM1_USB_CSW_RESIDUE             0x70249e44u
#define GM1_USB_CSW_STATUS              0x70249e48u
#define GM1_USB_TX_LEN                  0x70249f0cu
#define GM1_USB_TX_OFFSET               0x70249f10u
#define GM1_USB_TX_BUF                  0x70249fb4u

#define GM1_USB_SCSI_LBA                0x7024a9b0u
#define GM1_USB_SCSI_BLOCK_COUNT        0x7024a9b4u
#define GM1_USB_MEDIA_ATTENTION         0x7024a9b8u
#define GM1_USB_PREVENT_STATE           0x7024a9bau
#define GM1_USB_WRITE_ACTIVE_FLAG       0x7024a9bcu
#define GM1_USB_DISCONNECT_NOTIFIED     0x7024a9d2u
#define GM1_USB_DISCONNECT_AUX          0x7024a9d4u
#define GM1_USB_RESET_PENDING_FLAG      0x7024a9d6u
#define GM1_USB_SENSE_KEY               0x7024a9dau
#define GM1_USB_SENSE_ASC               0x7024a9dcu
#define GM1_USB_SENSE_ASCQ              0x7024a9deu
#define GM1_USB_SCSI_CHUNK_LOOPS        0x7024a9e0u
#define GM1_USB_SCSI_CHUNK_REM          0x7024a9e4u
#define GM1_USB_CONNECT_MODE            0x7024aaeeu
#define GM1_USB_SVC78_CLEAR_FLAG        0x7024aaf0u
#define GM1_USB_PENDING_MSG_PTR         0x7024aafcu
#define GM1_USB_WORK_EVENT              0x7024ab00u
#define GM1_USB_MEDIA_TOTAL_BLOCKS      0x7024ab08u
#define GM1_USB_MEDIA_BLOCK_SIZE        0x7024ab0cu
#define GM1_USB_SVC78_DATA0             0x7024ab28u
#define GM1_USB_SVC78_DATA1             0x7024ab2cu
#define GM1_USB_SVC78_DATA_TAIL         0x7024ab32u
#define GM1_USB_PREV_PHASE              0x7024abd8u
#define GM1_USB_MSG_PENDING             0x7024abdau
#define GM1_USB_REMOVAL_LOCK_STATUS     0x7024abdcu
#define GM1_USB_ADDR_MODE               0x7024aeadu
#define GM1_USB_MEDIA_LOAD_READY        0x7024b0e0u

/* Camera calibration / adjustment engine RAM state (GM1) */
#define GM1_CAL_PERSIST_GUARD           0x70000a08u
#define GM1_CAL_EXTRA_TEARDOWN_FLAG     0x7004db16u
#define GM1_CAL_DISPATCH_BYPASS         0x7010185du
#define GM1_CAL_ENGINE_ACTIVE           0x70102954u
#define GM1_CAL_ENGINE_DONE_FLAG        0x70102956u
#define GM1_CAL_ENGINE_ERROR            0x70102958u
#define GM1_CAL_ENGINE_RESULT_CODE      0x7010295au
#define GM1_CAL_ENGINE_STEP_TYPE        0x70102974u
#define GM1_CAL_ENGINE_STEP_SUB         0x70102975u
#define GM1_CAL_CTRL_STEP_COUNT         0x702490e4u
#define GM1_CAL_CTRL_BYTE_E5            0x702490e5u
#define GM1_CAL_CTRL_BYTE_E6            0x702490e6u
#define GM1_CAL_CTRL_PARAM_E7           0x702490e7u
#define GM1_CAL_CTRL_CLEAR_E8           0x702490e8u
#define GM1_CAL_CTRL_SEQ_EA             0x702490eau
#define GM1_CAL_CTRL_CLEAR_EB           0x702490ebu
#define GM1_CAL_TABLE_PTR               0x70921378u
#define GM1_CAL_RECOVERY_GATE           0x7092137eu
#define GM1_CAL_STATE                   0x7092137fu
#define GM1_CAL_CURRENT_OP              0x70921380u
#define GM1_CAL_STEP_ARG                0x70921381u
#define GM1_CAL_STEP_SUB_82             0x70921382u
#define GM1_CAL_PARAM_BASE              0x70921386u
#define GM1_CAL_DISPATCH_FLAG           0x70921396u
#define GM1_CAL_FINISH_SKIP_FLAG        0x70921397u
#define GM1_CAL_TIMEOUT_ACTIVE          0x709213a4u
#define GM1_CAL_ABORT_MARKER_A5         0x709213a5u
#define GM1_USB_SVC15_VALUE             0x70921428u
#define GM1_USB_SVC15_CLEAR             0x7092142au
#define GM1_USB_CLASS12_WORK_EVENT      0x70921450u
#define GM1_USB_RETURN_MBX_ID           0x7092145eu

/* Camera calibration / adjustment engine RAM state (GM1S) */
#define GM1S_CAL_ENGINE_ACTIVE          0x701aea60u
#define GM1S_CAL_ENGINE_ERROR           0x701aea64u
#define GM1S_CAL_ENGINE_STEP_TYPE       0x701aea80u
#define GM1S_CAL_ENGINE_STEP_SUB        0x701aea81u
#define GM1S_CAL_CTRL_BYTE_C4           0x702ec5c4u
#define GM1S_CAL_CTRL_BYTE_C5           0x702ec5c5u
#define GM1S_CAL_CTRL_PARAM_C7          0x702ec5c7u
#define GM1S_CAL_CTRL_CLEAR_C8          0x702ec5c8u
#define GM1S_CAL_CTRL_CLEAR_CA          0x702ec5cau
#define GM1S_CAL_CTRL_CLEAR_CB          0x702ec5cbu
#define GM1S_CAL_TABLE_PTR              0x70a69584u
#define GM1S_CAL_STATE                  0x70a6958bu
#define GM1S_CAL_CURRENT_OP             0x70a6958cu
#define GM1S_CAL_STEP_ARG               0x70a6958du
#define GM1S_CAL_PARAM_BASE             0x70a69592u
#define GM1S_CAL_DISPATCH_FLAG          0x70a695aau
#define GM1S_CAL_OP65_BUF0              0x70a695bcu
#define GM1S_CAL_OP65_BUF1              0x70a695bdu
#define GM1S_CAL_OP65_BUF2              0x70a695beu
#define GM1S_CAL_OP65_BUF4              0x70a695c0u
#define GM1S_CAL_TIMER_RESET_FLAG       0x70a695d3u

/* ROM tables & string literals (GM1; GM1S counterparts noted where paired) */
#define GM1_ROM_CAL_TABLE_A             0x405791d4u /* GM1S: 0x406018f4 */
#define GM1_ROM_CAL_TABLE_B             0x405795d4u /* GM1S: 0x40601cf4 */
#define GM1_ROM_CAL_TABLE_C             0x405799d4u /* GM1S: 0x406020f4 */
#define GM1_ROM_CAL_SHORT_TABLE_5       0x40579dd4u /* GM1S: 0x406024f4 */
#define GM1_ROM_CAL_SHORT_TABLE_4       0x40579e24u /* GM1S: 0x40602544 */
#define GM1_ROM_CAL_SHORT_TABLE_3       0x40579e64u /* GM1S: 0x40602584 */
#define GM1_ROM_CAL_TABLE_VAR1          0x40579e94u /* GM1S: 0x406025b4 */
#define GM1_ROM_CAL_TABLE_VAR0          0x4057a294u /* GM1S: 0x406029b4 */
#define GM1_ROM_CAL_STEP_HASH_TABLE     0x4057aa44u
#define GM1S_ROM_CAL_STEP_HASH_TABLE    0x406032dcu
#define GM1_ROM_CAL_START_JUMP_TABLE    0x4057ab44u
#define GM1_ROM_CAL_DISPATCH_TABLE      0x4057acb4u
#define GM1S_ROM_CAL_DISPATCH_TABLE     0x40603658u

#define GM1_ROM_DESC_VENDOR_PANASONIC   0x4057b518u
#define GM1_ROM_DESC_VENDOR_LEICA       0x4057b522u
#define GM1_ROM_DESC_VENDOR_SHORT       0x4057b528u
#define GM1_ROM_DESC_VENDOR_FALLBACK    0x4057b531u

#define GM1S_ROM_DESC_VENDOR_PANASONIC  0x406043e4u
#define GM1S_ROM_DESC_VENDOR_LEICA      0x406043eeu
#define GM1S_ROM_DESC_VENDOR_SHORT      0x406043f4u
#define GM1S_ROM_DESC_VENDOR_FALLBACK   0x406043fdu

#define GM1_ROM_SCSI_SUPP_OPCODES       0x4057b5f6u /* GM1S: 0x406044c2 */
#define GM1_ROM_SCSI_SUPP_CDB_LENS      0x4057b607u /* GM1S: 0x406044d3 */
#define GM1_ROM_SCSI_HASH_TABLE         0x4057b618u /* GM1S: 0x406044e4 */
#define GM1_ROM_USBMNT_TAG_STR          0x4057b984u
#define GM1_ROM_SVC94_HASH_TABLE        0x4057bf5cu
#define GM1_ROM_SVC96_HASH_TABLE        0x4057c05cu
#define GM1_ROM_E5_3E_HASH_TABLE        0x4057c0dcu
#define GM1_ROM_E5_3D_HASH_TABLE        0x4057c15cu

#define GM1_CAL_TIMEOUT_CALLBACK_ADDR   0x4035e0a0u

typedef struct {
    u32 key;
    u32 target;
} gm_usb_hash_entry_t;

typedef u32 (*gm_usb_cal_step_fn_t)(u32 op, u32 key, u32 target);
typedef u32 (*gm_usb_e5_3e_fn_t)(u32 key, u8 arg8, const u8 *frame, u32 target, u32 zero);
typedef u32 (*gm_usb_e5_3d_fn_t)(u32 key, u32 key_dup, u32 target, u32 table_addr, u32 zero);

/* Reviewed / external USB subsystem callees (GM1; GM1S counterparts noted) */
extern u32 gm_usb_hw_read_tx_csr(u32 ep_index);                                    /* GM1:0x403630b8 GM1S:0x40357d50 */
extern u32 gm_usb_hw_write_tx_csr(u32 ep_index, u32 value);                        /* GM1:0x403630c7 GM1S:0x40357d5f */
extern u32 gm_usb_hw_read_rx_csr(u32 ep_index);                                    /* GM1:0x403630ed GM1S:0x40357d85 */
extern u32 gm_usb_hw_flush_ep_fifo(u32 ep_index);                                  /* GM1:0x40363aa9 GM1S:0x40358741 */
extern u32 gm_usb_irq_enable(u32 mode);                                            /* GM1:0x40363122 GM1S:0x40357dba */
extern u32 gm_usb_ep_stall(u32 ep);                                                /* GM1:0x40363187 GM1S:0x40357e1f */
extern u32 gm_usb_broadcast_callbacks(u32 event_type, u32 payload_addr);           /* GM1:0x403601d5 GM1S:0x40354e6d */
extern u32 gm_usb_msc_notify_event(void);                                          /* GM1:0x403603c2 GM1S:0x4035505a */
extern u32 gm_usb_csw_send(u32 status, void *buf);                                 /* GM1:0x40363d1a GM1S:0x403589b2 */
extern u32 gm_usb_csw_build(u32 tag, u32 residue, void *buf, u32 status);          /* GM1:0x403640c9 GM1S:0x40358d61 */
extern u32 gm_usb_csw_build_alt(u32 tag, u32 residue, void *buf, u32 status);      /* GM1:0x403641f3 GM1S:0x40358e8b */
extern u32 gm_usb_scsi_fill_sense_or_media(u32 action, void *buf);                 /* GM1:0x4036477c GM1S:0x40359414 */
extern u32 gm_usb_scsi_set_sense(u32 code);                                        /* GM1:0x403647b8 GM1S:0x40359450 */
extern u32 gm_usb_scsi_build_vpd83(u32 page_code, u8 *out_buf);                    /* GM1:0x40364c82 GM1S:0x4035991a */
extern u32 gm_usb_scsi_build_vpd80(u32 page_code, u8 *out_buf);                    /* GM1:0x40364ce3 GM1S:0x4035997b */
extern u32 gm_usb_scsi_refresh_media_capacity(u32 arg);                            /* GM1:0x4036606a GM1S:0x4035ad02 */
extern u32 gm_usb_reply_build(u32 hdr_len, u32 flags, u8 *frame_buf,
                              const void *payload, u32 reply_op, u32 payload_len); /* GM1:0x4036a28a GM1S:0x4035ef22 */
extern u32 gm_usb_reply_checksum(u32 byte_count, u32 last_idx, u8 *frame_buf,
                                 u32 mode);                                        /* GM1:0x4036a371 GM1S:0x4035f009 */
extern u32 gm_usb_reply_ack(u32 status, u8 *frame_buf);                            /* GM1:0x4036a3a9 GM1S:0x4035f041 */
extern u32 gm_usb_prepare_generic(const u8 *frame);                                /* GM1:0x4036a4b4 GM1S:0x4035f14c */
extern u32 gm_usb_service_5a_preserve_ranges(u8 *frame);                           /* GM1:0x4036ac96 GM1S:0x4035f92e */
extern u32 gm_usb_service_5b_upload_page(u8 *frame);                               /* GM1:0x4036acde GM1S:0x4035f976 */
extern u32 gm_usb_service_28_prepare(u8 *frame);                                   /* GM1:0x4036aec8 GM1S:0x4035fb60 */
extern u32 gm_usb_service_2b_prepare(u8 *frame);                                   /* GM1:0x4036af74 GM1S:0x4035fc0c */
extern u32 gm_usb_service_b4_prepare(u8 *frame);                                   /* GM1:0x4036c19f GM1S:0x40360e37 */
extern u32 gm_usb_prepare_class3_extended(u32 sub_cmd, u8 *frame);                 /* GM1:0x4036c708 GM1S:0x403613a0 */
extern u32 gm_usb_return_event(s32 mbx_id, u32 sender, u32 ctx_addr, u32 size,
                               u32 event_id, u32 p5, u32 p6);                      /* GM1:0x403734c6 GM1S:0x40368164 */

/* OS / libc / RTOS / external bus primitives */
extern u32 gm_fw_abs_s32(s32 value);                                               /* GM1:0x7bc77d88 GM1S:0x7bc784f7 */
extern u32 gm_fw_memset(u32 fill_byte, u32 count, void *dst);                      /* GM1:0x7bc781f2 GM1S:0x7bc78961 */
extern u32 gm_fw_strcpy(void *dst, const char *src);                               /* GM1:0x7bc78268 GM1S:0x7bc789d7 */
extern u32 gm_fw_strlen(const char *str);                                          /* GM1:0x7bc78280 GM1S:0x7bc789ef */
extern s32 gm_fw_strncmp(u32 max_len, const char *a, const char *b);               /* GM1:0x7bc782bf GM1S:0x7bc78a2e */
extern u32 gm_fw_memcpy(u32 count, void *dst, const void *src);                    /* GM1:0x7bc782e3 GM1S:0x7bc78a52 */
extern u32 gm_fw_mbx_post_raw(u32 src_id, u32 dst_id, u32 pool_id, u32 sub_id,
                              u32 event_id, u32 msg_addr, u32 flags, u32 timeout); /* GM1:0x7bc87261 */
extern u32 gm_fw_timer_start(u32 timer_id, u32 duration_ms, u32 callback_addr,
                             u32 arg);                                             /* GM1:0x7bd1ff6c */
extern u32 gm_fw_cache_flush_8k(u32 mode);                                         /* GM1:0x7bd48df3 GM1S:0x7bd4d0c2 */
extern u32 gm_fw_ext_mem_write(u32 addr, u32 width, const void *src, u32 mode);    /* GM1:0x7bd48f28 */
extern u32 gm_fw_ext_mem_read(u32 addr, u32 width, void *dst, u32 mode);           /* GM1:0x7bd48fa8 */
extern s32 gm_fw_ext_query_92(u32 selector, u32 arg1, u8 *out_byte);               /* GM1:0x7bdf05c3 */
extern u32 gm_fw_pool_alloc(u32 pool_id, void **out_ptr, u32 timeout);             /* GM1:0x7bdf4188 */
extern u32 gm_fw_pool_free(u32 pool_id, void *ptr);                                /* GM1:0x7bdf60a3 */
extern void gm_fw_bank_query_bytes(u32 internal_bank_id, u32 *out_bytes);          /* GM1:0x4028a9e5 GM1S:0x402747b2 */
extern void gm_fw_ext_ctrl_2e_nz(u32 arg);                                         /* GM1:0x401698f9 */
extern void gm_fw_ext_ctrl_2e_zero(u32 arg);                                       /* GM1:0x4016992b */
extern void gm_fw_ext_ctrl_5e_nz(u32 arg);                                         /* GM1:0x40169ec7 GM1S:0x40144364 */
extern void gm_fw_ext_ctrl_5e_zero(u32 arg);                                       /* GM1:0x4016a04e GM1S:0x40144372 */
extern void gm_fw_ext_ctrl_2f(u32 arg);                                            /* GM1:0x4016a280 */

/* Camera calibration / adjustment engine external helpers (GM1) */
extern u32 gm1_cal_mode_notify(u32 code);                                          /* GM1:0x400f68a2 */
extern u32 gm1_cal_mode_clear(u32 mode_id);                                        /* GM1:0x400f87a3 */
extern s8  gm1_cal_check_timer2_guard(void);                                       /* GM1:0x401593ad */
extern u32 gm1_cal_teardown_op51_hook(u32 arg);                                    /* GM1:0x40169eae */
extern u32 gm1_cal_check_recovery_state(u32 arg);                                  /* GM1:0x4020886d */
extern u32 gm1_cal_teardown_op02_step1(u32 arg);                                   /* GM1:0x4020badd */
extern u32 gm1_cal_finish_recovery(u32 arg);                                       /* GM1:0x4020f228 */
extern u32 gm1_persistence_request(u32 arg);                                       /* GM1:0x40210930 */
extern u32 gm1_cal_query_recovery_code(u32 arg);                                   /* GM1:0x402192cb */
extern u32 gm1_cal_finish_hook_a(u32 arg);                                         /* GM1:0x40224ee5 */
extern u32 gm1_cal_finish_notify(u32 arg);                                         /* GM1:0x402262dc */
extern u32 gm1_cal_start_commit(u32 arg);                                          /* GM1:0x40233b82 */
extern u32 gm1_cal_check_op38_guard(u32 op, u32 flag);                             /* GM1:0x40244a0e */
extern void gm1_cal_extra_teardown_a(u32 arg);                                     /* GM1:0x4024808b */
extern void gm1_cal_extra_teardown_b(u32 arg);                                     /* GM1:0x402480de */
extern void gm1_cal_step_prep_msg(u32 tag, u32 event_id, u32 msg_addr, u32 aux);   /* GM1:0x4025e238 */
extern u32 gm1_cal_prepare_op4c_6e(u32 arg);                                       /* GM1:0x4026a014 */
extern u32 gm1_cal_teardown_op50(u32 arg);                                         /* GM1:0x4026a0d6 */
extern u32 gm1_cal_apply_recovery(u32 code);                                       /* GM1:0x4028aa40 */
extern void gm1_cal_advance_stage_commit(u32 stage);                               /* GM1:0x4035a260 */
extern u32 gm1_cal_fallback_abort(u32 code);                                       /* GM1:0x4035afab */
extern u32 gm1_cal_compute_abort_result(u32 op);                                   /* GM1:0x4035b7e1 */
extern u32 gm1_cal_query_op_limit(u32 op, u32 kind);                               /* GM1:0x4035b998 */
extern u32 gm1_cal_query_step_count(u32 raw_step);                                 /* GM1:0x4035d190 */
extern u32 gm1_cal_select_next_stage(u32 mode, u32 op);                            /* GM1:0x4035d1cd */
extern void gm1_cal_dispatch_step_a(void);                                         /* GM1:0x4035da77 */
extern u32 gm1_cal_dispatch_step_b(void);                                          /* GM1:0x4035daa0 */
extern void gm1_cal_schedule_retry(u32 delay_val);                                 /* GM1:0x4035e060 */
extern void gm1_cal_reset_step_engine(u32 arg);                                    /* GM1:0x4035e5b2 */
extern void gm1_cal_timer_arm(u32 id, u32 event_id, u32 flags, u32 delay_ms);      /* GM1:0x4035f1dd */
extern void gm1_cal_timer_cancel(u32 id, u32 event_id);                            /* GM1:0x4035f1f8 */

/* Camera calibration / adjustment engine external helpers (GM1S) */
extern s8  gm1s_cal_check_timer2_guard(void);                                      /* GM1S:0x40133343 */
extern void gm1s_cal_apply_group_val(u32 value);                                   /* GM1S:0x401ec799 */
extern u32 gm1s_cal_query_group_val(u32 mode, u32 channel);                        /* GM1S:0x401f19c3 */
extern u32 gm1s_cal_finish_notify(u32 arg);                                        /* GM1S:0x4020eae2 */
extern u32 gm1s_cal_start_commit(u32 arg);                                         /* GM1S:0x4021e778 */
extern u32 gm1s_cal_check_op38_guard(u32 op, u32 flag);                            /* GM1S:0x4023200f */
extern void gm1s_cal_prepare_op4c_6e(u32 arg);                                     /* GM1S:0x40250d48 */
extern u32 gm1s_cal_dispatch_fallback(u32 arg);                                    /* GM1S:0x4034d3da */
extern void gm1s_cal_start_op_hook(u32 op, u32 enable);                            /* GM1S:0x4034d674 */
extern u32 gm1s_cal_dispatch_step_a(u32 zero, u32 table_val);                      /* GM1S:0x40351a8f */
extern u32 gm1s_cal_dispatch_step_b(u32 arg);                                      /* GM1S:0x40351ab8 */
extern void gm1s_cal_dispatch_pre_hook(u32 op);                                    /* GM1S:0x40351eec */
extern u32 gm1s_cal_abort_op38(u32 code);                                          /* GM1S:0x4035251f */
extern u32 gm1s_cal_step_default_exec(u32 op);                                     /* GM1S:0x4035267d */
extern u32 gm1s_cal_compute_op0e_arg(u32 param);                                   /* GM1S:0x40353903 */
extern void gm1s_cal_timer_arm(u32 id, u32 event_id, u32 flags, u32 delay_ms);     /* GM1S:0x403539c4 */
extern void gm1s_cal_timer_cancel(u32 id, u32 event_id);                           /* GM1S:0x403539df */

/* Open-addressed ROM (key, target) hash-table lookup helper */
static u32 gm_usb_hash_lookup(u32 table_addr, u32 slot_mask, u32 key) {
    const gm_usb_hash_entry_t *table = (const gm_usb_hash_entry_t *)(uintptr_t)table_addr;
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

/* Copy N 16-byte (8 halfword) calibration table entries from ROM to RAM table */
static u32 gm_usb_copy_cal_table(u32 rom_table_addr, u32 dst_ptr_addr, u32 entry_count) {
    const u16 *src = (const u16 *)(uintptr_t)rom_table_addr;
    u16 *dst = (u16 *)(uintptr_t)RAM_U32(dst_ptr_addr);
    u16 last_word = 0u;
    u32 total_words = entry_count * 8u;

    for (u32 i = 0u; i < total_words; i++) {
        last_word = src[i];
        dst[i] = last_word;
    }
    return (u32)last_word;
}

/* Big-endian 24/32-bit buffer writers for SCSI capacity/descriptor replies */
static void gm_usb_write_be24(u8 *dst, u32 value) {
    dst[0] = (u8)(value >> 16);
    dst[1] = (u8)(value >> 8);
    dst[2] = (u8)value;
}

static void gm_usb_write_be32(u8 *dst, u32 value) {
    dst[0] = (u8)(value >> 24);
    dst[1] = (u8)(value >> 16);
    dst[2] = (u8)(value >> 8);
    dst[3] = (u8)value;
}

/* ========================================================================== */
/* Section 2: Camera Calibration & Adjustment Engine Helpers (GM1 & GM1S)     */
/* ========================================================================== */

/* @refactored GM1:0x4035f14e */
u32 gm_usb_cal_gm1_needs_persist_hook(void) {
    s16 alt = RAM_S16(GM1_CAL_STEP_ALT_FLAG);
    return (alt != 5 && alt != 4) ? 1u : 0u;
}

/* @refactored GM1:0x4035f132 */
u32 gm_usb_cal_gm1_compute_op0e_arg(u32 bitmask) {
    u32 count = 1u;
    u32 mask = bitmask & 0xffffu;

    for (u32 bit = 0u; bit < 16u; bit++) {
        if ((mask & (1u << bit)) != 0u) {
            count = (count + 1u) & 0xffffu;
        }
    }
    return count;
}

/* @refactored GM1:0x4035e1de */
u32 gm_usb_cal_gm1_step_default_exec(void) {
    gm1_cal_step_prep_msg(0x27000000u, 0x1b208u, GM1_CAL_CTRL_BYTE_E5,
                          RAM_U32(GM1_SETTINGS_FALLBACK_BANK));
    gm_fw_mbx_post_raw(0x27u, 9u, 9u, 0u, 0x1b208u, GM1_CAL_CTRL_BYTE_E5, 0u, 0xffffffffu);
    u32 next_seq = (u32)RAM_U8(GM1_CAL_CTRL_SEQ_EA) + 1u;
    RAM_U8(GM1_CAL_CTRL_SEQ_EA) = (u8)next_seq;
    return next_seq;
}

/* @refactored GM1:0x4035e271 */
u32 gm_usb_cal_gm1_teardown_op02_51(void) {
    u32 prep_rc = gm1_cal_prepare_op4c_6e(0u);
    gm1_cal_teardown_op51_hook(prep_rc);
    RAM_U16(GM1_CAL_STEP_SUB_82) = 0u;
    RAM_U8(GM1_CAL_ABORT_MARKER_A5) = 0xffu;
    return 0xffu;
}

/* @refactored GM1:0x4035b009 */
u32 gm_usb_cal_gm1_abort_or_recover(void) {
    gm1_cal_prepare_op4c_6e(0u);
    gm1_cal_teardown_op50(0u);

    u32 status = 0u;
    if (RAM_S8(GM1_CAL_PERSIST_GUARD) != 0) {
        u32 alt = (u32)RAM_U16(GM1_CAL_STEP_ALT_FLAG);
        if (alt != 5u && alt != 4u) {
            status = gm1_persistence_request(1u);
        }
    }

    status = gm1_cal_check_recovery_state(status) & 0xffu;
    if (status == 0u) {
        status = gm1_cal_query_recovery_code(0u) & 0xffu;
        if (status != 0xffu) {
            if ((gm_usb_cal_gm1_needs_persist_hook() & 0xffu) != 0u) {
                u32 apply_rc = gm1_cal_apply_recovery(status);
                if (apply_rc == 0u && (RAM_U8(GM1_CAL_EXTRA_TEARDOWN_FLAG) & 1u) != 0u) {
                    gm1_cal_extra_teardown_a(0u);
                    gm1_cal_extra_teardown_b(0u);
                }
                return gm1_cal_finish_recovery(1u);
            }
            status = 1u;
            if (RAM_U8(GM1_CAL_RECOVERY_GATE) != 1u) {
                return (u32)RAM_U8(GM1_CAL_RECOVERY_GATE);
            }
        }
    }
    return gm1_cal_fallback_abort(status);
}

/* @refactored GM1:0x4035b1d6 */
u32 gm_usb_cal_gm1_update_nibble_field(u32 op_code, u32 new_nibble) {
    u32 target_op = op_code & 0xffu;
    u32 table_base = RAM_U32(GM1_CAL_TABLE_PTR);
    u32 idx = 0u;

    for (; idx < 64u; idx++) {
        u16 entry_op = RAM_U16(table_base + idx * 16u);
        if ((u32)entry_op == target_op) {
            break;
        }
        if (entry_op == 0xffu) {
            return 3u;
        }
    }

    u32 entry_addr = table_base + idx * 16u;
    s8 nibble_pos = RAM_S8(entry_addr + 3u);
    u32 shift;
    u16 mask;

    if (nibble_pos == 1) {
        mask = 0x000fu;
        shift = 0u;
    } else if (nibble_pos == 2) {
        mask = 0x00f0u;
        shift = 4u;
    } else if (nibble_pos == 3) {
        mask = 0x0f00u;
        shift = 8u;
    } else if (nibble_pos == 4) {
        mask = 0xf000u;
        shift = 12u;
    } else {
        return 3u;
    }

    u16 shifted = (u16)((new_nibble & 0xffffu) << shift);
    u8 word_idx = RAM_U8(entry_addr + 2u);
    if (word_idx < 16u) {
        u32 word_addr = GM1_CAL_ADJ_WORD_BASE + (u32)word_idx * 2u;
        u16 cur = RAM_U16(word_addr);
        if ((cur & mask) != shifted) {
            RAM_U16(word_addr) = (u16)((cur & (u16)~mask) | shifted);
            return 0u;
        }
    }
    return 3u;
}

/* @refactored GM1:0x4035ce42 */
u32 gm_usb_cal_gm1_start_sequence(u32 run_step) {
    if (RAM_S8(GM1_CAL_STATE) != 1) {
        return 1u;
    }

    if (RAM_U8(GM1_CAL_CURRENT_OP) == 0x38u) {
        if ((gm1_cal_check_op38_guard(0x38u, 1u) & 0xffu) != 0u) {
            RAM_U8(GM1_CAL_TIMEOUT_ACTIVE) = 1u;
            return gm_fw_timer_start(3u, 100u, GM1_CAL_TIMEOUT_CALLBACK_ADDR, 0u);
        }
    }

    RAM_U16(GM1_CAL_ENGINE_ERROR) = 0u;
    u32 op = (u32)RAM_U8(GM1_CAL_CURRENT_OP);
    bool call_update = false;

    if (op >= 6u && op <= 0x61u) {
        call_update = true;
        switch (op) {
        case 0x0fu: case 0x10u: case 0x14u: case 0x16u: case 0x17u:
        case 0x1au: case 0x1bu: case 0x1cu: case 0x1du: case 0x1fu:
        case 0x20u: case 0x21u: case 0x22u: case 0x29u: case 0x2bu:
        case 0x2cu: case 0x2du: case 0x2eu: case 0x2fu: case 0x30u:
        case 0x31u: case 0x32u: case 0x33u: case 0x39u: case 0x40u:
        case 0x47u: case 0x52u: case 0x5bu: case 0x5cu: case 0x5du:
        case 0x5eu: case 0x5fu: case 0x60u: case 0x61u:
            call_update = false;
            break;
        case 0x11u:
            RAM_U16(GM1_CAL_CLEAR_WORD_1B50) = 0xffffu;
            break;
        case 0x12u:
            RAM_U16(GM1_CAL_CLEAR_WORD_1B3C) = 0xffffu;
            break;
        case 0x1eu:
        case 0x37u:
            break;
        case 0x34u:
            RAM_U8(GM1_CAL_CTRL_PARAM_E7) = RAM_U8(GM1_CAL_PARAM_BASE + 0u);
            break;
        case 0x46u:
        case 0x4du:
            RAM_U16(GM1_CAL_CLEAR_WORD_1B34) = 0xffffu;
            break;
        case 0x4au:
            RAM_U8(GM1_CAL_CTRL_PARAM_E7) = RAM_U8(GM1_CAL_PARAM_BASE + 1u);
            break;
        case 0x4cu:
            gm1_cal_prepare_op4c_6e(0u);
            RAM_U8(GM1_CAL_CTRL_PARAM_E7) = RAM_U8(GM1_CAL_PARAM_BASE + 2u);
            op = (u32)RAM_U8(GM1_CAL_CURRENT_OP);
            break;
        case 0x4eu:
            RAM_U8(GM1_CAL_CTRL_PARAM_E7) = RAM_U8(GM1_CAL_PARAM_BASE + 3u);
            break;
        case 0x4fu:
            RAM_U8(GM1_CAL_CTRL_PARAM_E7) = RAM_U8(GM1_CAL_PARAM_BASE + 4u);
            break;
        case 0x50u:
            gm_usb_cal_gm1_update_nibble_field(op, 1u);
            gm1_cal_timer_cancel(1u, 0xa207u);
            gm1_cal_timer_arm(1u, 0xa207u, 0u, (u32)RAM_U16(GM1_CAL_TIMER_DELAY_A) * 10u);
            if (gm1_cal_check_timer2_guard() == 0) {
                gm1_cal_timer_cancel(1u, 0xa209u);
                u32 total_delay =
                    ((u32)RAM_U16(GM1_CAL_TIMER_DELAY_A) + (u32)RAM_U16(GM1_CAL_TIMER_DELAY_B)) * 10u;
                gm1_cal_timer_arm(1u, 0xa209u, 0u, total_delay);
            }
            call_update = false;
            break;
        case 0x55u:
            RAM_U8(GM1_CAL_CTRL_PARAM_E7) = RAM_U8(GM1_CAL_PARAM_BASE + 5u);
            break;
        case 0x57u:
            RAM_U8(GM1_CAL_CTRL_PARAM_E7) = RAM_U8(GM1_CAL_PARAM_BASE + 6u);
            break;
        case 0x58u:
            RAM_U8(GM1_CAL_CTRL_PARAM_E7) = RAM_U8(GM1_CAL_PARAM_BASE + 7u);
            break;
        case 0x59u:
            RAM_U8(GM1_CAL_CTRL_PARAM_E7) = RAM_U8(GM1_CAL_PARAM_BASE + 8u);
            break;
        case 0x5au:
            RAM_U8(GM1_CAL_CTRL_PARAM_E7) = RAM_U8(GM1_CAL_PARAM_BASE + 9u);
            break;
        default:
            break;
        }
    }

    if (call_update) {
        gm_usb_cal_gm1_update_nibble_field(op, 1u);
    }

    u32 table_base = RAM_U32(GM1_CAL_TABLE_PTR);
    u32 idx = 0u;
    u32 cur_op = (u32)RAM_U8(GM1_CAL_CURRENT_OP);
    u32 matched_code = 0u;
    for (; idx < 64u; idx++) {
        matched_code = (u32)RAM_U16(table_base + idx * 16u);
        if (matched_code == cur_op) {
            break;
        }
    }

    if ((run_step & 0xffu) == 1u) {
        u32 entry_addr = table_base + (idx & 0xffu) * 16u;
        RAM_S8(GM1_CAL_STATE) = 2;
        RAM_U16(GM1_CAL_ENGINE_ACTIVE) = 2u;
        RAM_U8(GM1_CAL_CTRL_BYTE_E5) = RAM_U8(entry_addr + 7u);
        RAM_U8(GM1_CAL_CTRL_BYTE_E6) = RAM_U8(entry_addr + 6u);
        RAM_U8(GM1_CAL_ENGINE_STEP_TYPE) = RAM_U8(entry_addr + 8u);

        if (RAM_U8(GM1_CAL_CURRENT_OP) == 0x28u) {
            RAM_U8(GM1_CAL_STEP_ARG) = (u8)RAM_U16(GM1_CAL_STEP_PARAM_952C);
        } else if (RAM_U8(GM1_CAL_CURRENT_OP) == 0x0eu && RAM_S16(GM1_CAL_STEP_ALT_FLAG) == 0) {
            RAM_U8(GM1_CAL_STEP_ARG) =
                (u8)gm_usb_cal_gm1_compute_op0e_arg((u32)RAM_U16(GM1_CAL_STEP_PARAM_937C));
        } else {
            RAM_U8(GM1_CAL_STEP_ARG) = RAM_U8(entry_addr + 10u);
        }

        RAM_U8(GM1_CAL_ENGINE_STEP_SUB) = 0u;
        RAM_U8(GM1_CAL_CTRL_CLEAR_E8) = 0u;
        RAM_U8(GM1_CAL_CTRL_SEQ_EA) = 0u;
        RAM_U8(GM1_CAL_CTRL_CLEAR_EB) = 0u;

        u32 step_op = (u32)RAM_U8(GM1_CAL_CURRENT_OP);
        if (step_op > 1u && step_op < 0x57u) {
            u32 key = step_op - 1u;
            u32 target = gm_usb_hash_lookup(GM1_ROM_CAL_STEP_HASH_TABLE, 0x1fu, key);
            if (target != 0u) {
                gm_usb_cal_step_fn_t handler = (gm_usb_cal_step_fn_t)(uintptr_t)target;
                return handler(key, key, target);
            }
        }
        matched_code = gm_usb_cal_gm1_step_default_exec();
    }

    gm1_cal_finish_notify(matched_code);
    return gm1_cal_start_commit(4u);
}

/* @refactored GM1S:0x40350d66 */
u32 gm_usb_cal_gm1s_start_sequence(u32 run_step) {
    if (RAM_S8(GM1S_CAL_STATE) != 1) {
        return 1u;
    }

    if (RAM_U8(GM1S_CAL_CURRENT_OP) == 0x38u) {
        if ((gm1s_cal_check_op38_guard(0x38u, 1u) & 0xffu) != 0u) {
            return gm1s_cal_abort_op38(10u);
        }
    }

    RAM_U16(GM1S_CAL_ENGINE_ERROR) = 0u;
    u32 op = (u32)RAM_U8(GM1S_CAL_CURRENT_OP);
    bool call_hook = false;

    if (op >= 3u && op <= 0xa1u) {
        switch (op) {
        case 0x03u: case 0x05u: case 0x06u: case 0x07u: case 0x08u: case 0x09u:
        case 0x0au: case 0x0bu: case 0x0cu: case 0x0du: case 0x0eu: case 0x13u:
        case 0x15u: case 0x18u: case 0x19u: case 0x1eu: case 0x23u: case 0x24u:
        case 0x25u: case 0x26u: case 0x27u: case 0x28u: case 0x2au: case 0x36u:
        case 0x37u: case 0x38u: case 0x3au: case 0x3bu: case 0x3cu: case 0x3du:
        case 0x3eu: case 0x3fu: case 0x41u: case 0x42u: case 0x43u: case 0x44u:
        case 0x45u: case 0x48u: case 0x49u: case 0x4bu: case 0x51u: case 0x53u:
        case 0x54u: case 0x56u: case 0x5cu: case 0x5du: case 0x5eu: case 0x63u:
        case 0x66u: case 0x67u: case 0x69u: case 0x6au: case 0x71u: case 0x72u:
        case 0x74u: case 0x78u:
            call_hook = true;
            break;
        case 0x11u:
        case 0x17u:
            RAM_U16(GM1S_CAL_CLEAR_WORD_4E1C) = 0xffffu;
            call_hook = true;
            break;
        case 0x12u:
        case 0x6bu:
            RAM_U16(GM1S_CAL_CLEAR_WORD_4E08) = 0xffffu;
            call_hook = true;
            break;
        case 0x34u:
            RAM_U8(GM1S_CAL_CTRL_PARAM_C7) = RAM_U8(GM1S_CAL_PARAM_BASE + 0u);
            call_hook = true;
            break;
        case 0x46u:
        case 0x4du:
            RAM_U16(GM1S_CAL_CLEAR_WORD_4E00) = 0xffffu;
            call_hook = true;
            break;
        case 0x4au:
            RAM_U8(GM1S_CAL_CTRL_PARAM_C7) = RAM_U8(GM1S_CAL_PARAM_BASE + 1u);
            call_hook = true;
            break;
        case 0x4cu:
        case 0x73u:
            gm1s_cal_prepare_op4c_6e(0u);
            RAM_U8(GM1S_CAL_CTRL_PARAM_C7) = RAM_U8(GM1S_CAL_PARAM_BASE + 2u);
            op = (u32)RAM_U8(GM1S_CAL_CURRENT_OP);
            call_hook = true;
            break;
        case 0x4eu:
            RAM_U8(GM1S_CAL_CTRL_PARAM_C7) = RAM_U8(GM1S_CAL_PARAM_BASE + 5u);
            call_hook = true;
            break;
        case 0x4fu:
            RAM_U8(GM1S_CAL_CTRL_PARAM_C7) = RAM_U8(GM1S_CAL_PARAM_BASE + 6u);
            call_hook = true;
            break;
        case 0x50u:
            gm1s_cal_start_op_hook(op, 1u);
            RAM_U8(GM1S_CAL_TIMER_RESET_FLAG) = 0u;
            gm1s_cal_timer_cancel(1u, 0x9207u);
            gm1s_cal_timer_arm(1u, 0x9207u, 0u, (u32)RAM_U16(GM1S_CAL_TIMER_DELAY_A) * 10u);
            if (gm1s_cal_check_timer2_guard() == 0) {
                gm1s_cal_timer_cancel(1u, 0x9209u);
                u32 total_delay =
                    ((u32)RAM_U16(GM1S_CAL_TIMER_DELAY_A) + (u32)RAM_U16(GM1S_CAL_TIMER_DELAY_B)) * 10u;
                gm1s_cal_timer_arm(1u, 0x9209u, 0u, total_delay);
            }
            break;
        case 0x55u:
            RAM_U8(GM1S_CAL_CTRL_PARAM_C7) = RAM_U8(GM1S_CAL_PARAM_BASE + 8u);
            call_hook = true;
            break;
        case 0x57u:
            RAM_U8(GM1S_CAL_CTRL_PARAM_C7) = RAM_U8(GM1S_CAL_PARAM_BASE + 9u);
            call_hook = true;
            break;
        case 0x58u:
            RAM_U8(GM1S_CAL_CTRL_PARAM_C7) = RAM_U8(GM1S_CAL_PARAM_BASE + 10u);
            call_hook = true;
            break;
        case 0x59u:
            RAM_U8(GM1S_CAL_CTRL_PARAM_C7) = RAM_U8(GM1S_CAL_PARAM_BASE + 11u);
            call_hook = true;
            break;
        case 0x5au:
            RAM_U8(GM1S_CAL_CTRL_PARAM_C7) = RAM_U8(GM1S_CAL_PARAM_BASE + 12u);
            call_hook = true;
            break;
        case 0x61u:
        case 0x62u:
        case 0x6cu:
        case 0x6du:
        case 0x6fu:
        case 0x70u: {
            u32 group_val = gm1s_cal_query_group_val(3u, 1u);
            gm1s_cal_apply_group_val(group_val);
            op = (u32)RAM_U8(GM1S_CAL_CURRENT_OP);
            call_hook = true;
            break;
        }
        case 0x65u:
            RAM_U8(GM1S_CAL_OP65_BUF0) = 0u;
            RAM_U8(GM1S_CAL_OP65_BUF1) = 0u;
            RAM_U8(GM1S_CAL_OP65_BUF2) = 0u;
            RAM_U32(GM1S_CAL_OP65_BUF4) = 0u;
            gm1s_cal_start_op_hook(op, 1u);
            RAM_U8(GM1S_CAL_TIMER_RESET_FLAG) = 0u;
            gm1s_cal_timer_cancel(1u, 0x9207u);
            gm1s_cal_timer_arm(1u, 0x9207u, 0u, (u32)RAM_U16(GM1S_CAL_TIMER_DELAY_A) * 10u);
            if (gm1s_cal_check_timer2_guard() == 0) {
                gm1s_cal_timer_cancel(1u, 0x9209u);
                u32 total_delay =
                    ((u32)RAM_U16(GM1S_CAL_TIMER_DELAY_A) + (u32)RAM_U16(GM1S_CAL_TIMER_DELAY_B)) * 10u;
                gm1s_cal_timer_arm(1u, 0x9209u, 0u, total_delay);
            }
            break;
        case 0x68u:
            RAM_U8(GM1S_CAL_CTRL_PARAM_C7) = RAM_U8(GM1S_CAL_PARAM_BASE + 13u);
            call_hook = true;
            break;
        case 0x6eu:
            gm1s_cal_prepare_op4c_6e(0u);
            RAM_U8(GM1S_CAL_CTRL_PARAM_C7) = RAM_U8(GM1S_CAL_PARAM_BASE + 3u);
            op = (u32)RAM_U8(GM1S_CAL_CURRENT_OP);
            call_hook = true;
            break;
        case 0x75u:
            RAM_U8(GM1S_CAL_CTRL_PARAM_C7) = RAM_U8(GM1S_CAL_PARAM_BASE + 7u);
            call_hook = true;
            break;
        case 0xa1u:
        default:
            break;
        }
    }

    if (call_hook) {
        gm1s_cal_start_op_hook(op, 1u);
    }

    u32 table_base = RAM_U32(GM1S_CAL_TABLE_PTR);
    u32 idx = 0u;
    u32 cur_op = (u32)RAM_U8(GM1S_CAL_CURRENT_OP);
    u32 matched_code = 0u;
    for (; idx < 64u; idx++) {
        matched_code = (u32)RAM_U16(table_base + idx * 16u);
        if (matched_code == cur_op) {
            break;
        }
    }

    if ((s8)run_step == 1) {
        u32 entry_addr = table_base + (idx & 0xffu) * 16u;
        RAM_S8(GM1S_CAL_STATE) = 2;
        RAM_U16(GM1S_CAL_ENGINE_ACTIVE) = 2u;
        RAM_U8(GM1S_CAL_CTRL_BYTE_C4) = RAM_U8(entry_addr + 7u);
        RAM_U8(GM1S_CAL_CTRL_BYTE_C5) = RAM_U8(entry_addr + 6u);
        RAM_U8(GM1S_CAL_ENGINE_STEP_TYPE) = RAM_U8(entry_addr + 8u);

        if (RAM_U8(GM1S_CAL_CURRENT_OP) == 0x28u) {
            RAM_U8(GM1S_CAL_STEP_ARG) = (u8)RAM_U16(GM1S_CAL_STEP_PARAM_E7F8);
        } else if (RAM_U8(GM1S_CAL_CURRENT_OP) == 0x0eu && RAM_S16(GM1S_CAL_STEP_ALT_FLAG) == 0) {
            RAM_U8(GM1S_CAL_STEP_ARG) =
                (u8)gm1s_cal_compute_op0e_arg((u32)RAM_U16(GM1S_CAL_STEP_PARAM_E648));
        } else {
            RAM_U8(GM1S_CAL_STEP_ARG) = RAM_U8(entry_addr + 10u);
        }

        RAM_U8(GM1S_CAL_ENGINE_STEP_SUB) = 0u;
        RAM_U8(GM1S_CAL_CTRL_CLEAR_C8) = 0u;
        RAM_U8(GM1S_CAL_CTRL_CLEAR_CA) = 0u;
        RAM_U8(GM1S_CAL_CTRL_CLEAR_CB) = 0u;

        u32 step_op = (u32)RAM_U8(GM1S_CAL_CURRENT_OP);
        if (step_op > 1u && step_op < 0x76u) {
            u32 key = step_op - 1u;
            u32 target = gm_usb_hash_lookup(GM1S_ROM_CAL_STEP_HASH_TABLE, 0x1fu, key);
            if (target != 0u) {
                gm_usb_cal_step_fn_t handler = (gm_usb_cal_step_fn_t)(uintptr_t)target;
                return handler(step_op, key, target);
            }
        }
        matched_code = gm1s_cal_step_default_exec(step_op);
    }

    gm1s_cal_finish_notify(matched_code);
    return gm1s_cal_start_commit(4u);
}

/* @refactored GM1:0x4035d237 */
u32 gm_usb_cal_gm1_dispatch_op(u32 op_code) {
    u32 notify_rc = op_code;
    bool skip_notify = false;

    if (RAM_S8(GM1_CAL_DISPATCH_BYPASS) == 1) {
        notify_rc = gm1_cal_mode_notify(0u);
    } else {
        u32 cur_op = (u32)RAM_U8(GM1_CAL_CURRENT_OP);
        if (cur_op == 0x60u) {
            skip_notify = true;
        } else if (cur_op == 2u || cur_op == 0x51u) {
            u32 code = (RAM_U8(GM1_CAL_ENGINE_DONE_FLAG) == 1u) ? 0x0bu : 0x0eu;
            notify_rc = gm1_cal_mode_notify(code);
        } else if (cur_op == 0x62u) {
            notify_rc = gm1_cal_mode_notify(0x11u);
        } else {
            u32 code = (RAM_U8(GM1_CAL_ENGINE_DONE_FLAG) == 1u) ? 0x0bu : 10u;
            notify_rc = gm1_cal_mode_notify(code);
        }
    }

    (void)skip_notify;
    gm1_cal_finish_notify(notify_rc);
    RAM_U8(GM1_CAL_DISPATCH_FLAG) = 0u;

    u32 op = op_code & 0xffu;
    if (op < 2u || op > 0x5au) {
        return gm_usb_cal_gm1_abort_or_recover();
    }

    switch (op) {
    case 0x03u: case 0x04u: case 0x05u: case 0x0fu: case 0x10u: case 0x14u:
    case 0x16u: case 0x17u: case 0x1au: case 0x1bu: case 0x1cu: case 0x1du:
    case 0x1fu: case 0x20u: case 0x21u: case 0x22u: case 0x29u: case 0x2bu:
    case 0x2cu: case 0x2du: case 0x2eu: case 0x2fu: case 0x30u: case 0x31u:
    case 0x32u: case 0x33u: case 0x39u:
        return gm_usb_cal_gm1_abort_or_recover();
    default:
        gm1_cal_dispatch_step_a();
        return gm1_cal_dispatch_step_b();
    }
}

/* @refactored GM1S:0x403512cb */
u32 gm_usb_cal_gm1s_dispatch_op(u32 op_code) {
    gm1s_cal_dispatch_pre_hook(op_code);
    RAM_U8(GM1S_CAL_DISPATCH_FLAG) = 0u;

    u32 op = op_code & 0xffu;
    if (op < 2u || op > 0x78u) {
        return gm1s_cal_dispatch_fallback(0u);
    }

    u32 table_val = RAM_U32(GM1S_ROM_CAL_DISPATCH_TABLE + (op - 2u) * 4u);
    switch (op) {
    case 0x04u: case 0x0fu: case 0x10u: case 0x14u: case 0x1au: case 0x1bu:
    case 0x1cu: case 0x1du: case 0x1fu: case 0x20u: case 0x21u: case 0x22u:
    case 0x29u: case 0x2bu: case 0x2cu: case 0x2du: case 0x2eu: case 0x2fu:
    case 0x30u: case 0x31u: case 0x32u: case 0x33u: case 0x35u: case 0x39u:
    case 0x5bu: case 0x5fu: case 0x60u: case 0x64u: case 0x76u: case 0x77u:
        return gm1s_cal_dispatch_fallback(0u);
    default: {
        u32 step_rc = gm1s_cal_dispatch_step_a(0u, table_val);
        return gm1s_cal_dispatch_step_b(step_rc);
    }
    }
}

/* @refactored GM1:0x4035d31a */
u32 gm_usb_cal_gm1_finish_normal_path(void) {
    if (RAM_S16(GM1_CAL_TABLE_VARIANT_FLAG) != 1) {
        gm1_cal_prepare_op4c_6e(1u);
    }

    RAM_U8(GM1_CAL_ENGINE_DONE_FLAG) = 0u;
    RAM_U8(GM1_CAL_ENGINE_RESULT_CODE) = (RAM_S16(GM1_CAL_STEP_ALT_FLAG) == 5) ? 0u : 0x0fu;

    if (RAM_U8(GM1_CAL_CTRL_STEP_COUNT) == 1u) {
        RAM_U8(GM1_CAL_ENGINE_STEP_SUB) = 0u;
        RAM_U8(GM1_CAL_ENGINE_STEP_TYPE) = 3u;
        gm1_cal_reset_step_engine(3u);
        u32 notify_rc = gm1_cal_mode_notify(0x0bu);
        return gm1_cal_finish_notify(notify_rc);
    }

    u32 cur_steps = gm1_cal_query_step_count((u32)RAM_U8(GM1_CAL_CTRL_STEP_COUNT)) & 0xffu;
    u32 limit = gm1_cal_query_op_limit((u32)RAM_U8(GM1_CAL_CURRENT_OP), 7u) & 0xffffu;
    u32 op = (u32)RAM_U8(GM1_CAL_CURRENT_OP);
    u32 retry_delay;

    if (cur_steps == limit) {
        if (op == 0x40u || op == 0x19u || op == 0x0cu || op == 0x23u ||
            op == 0x44u || op == 0x50u) {
            RAM_U8(GM1_CAL_ENGINE_STEP_TYPE) = 3u;
        } else {
            RAM_U8(GM1_CAL_ENGINE_STEP_TYPE) = 1u;
        }

        retry_delay = (u32)RAM_U16(GM1_CAL_RETRY_DELAY_DEF);
        if (retry_delay == 0u) {
            u32 next_stage = gm1_cal_select_next_stage(0u, op);
            gm1_cal_advance_stage_commit(next_stage);
            return gm1_cal_mode_notify(0x0bu);
        }
        if (op == 0x11u || op == 0x46u || op == 0x4du) {
            retry_delay = (u32)RAM_U16(GM1_CAL_RETRY_DELAY_OK_11);
        } else if (op == 0x19u) {
            retry_delay = (u32)RAM_U16(GM1_CAL_RETRY_DELAY_ERR);
        }
    } else {
        RAM_U8(GM1_CAL_ENGINE_STEP_SUB) = 0u;
        RAM_U8(GM1_CAL_ENGINE_STEP_TYPE) = 3u;
        if (op == 0x11u || op == 0x46u || op == 0x4du) {
            retry_delay = (u32)RAM_U16(GM1_CAL_RETRY_DELAY_ERR_11);
        } else if (op == 0x12u) {
            retry_delay = (u32)RAM_U16(GM1_CAL_RETRY_DELAY_OP12);
        } else {
            retry_delay = (u32)RAM_U16(GM1_CAL_RETRY_DELAY_ERR);
        }
    }

    gm1_cal_schedule_retry(retry_delay);
    return gm1_cal_mode_notify(0x0bu);
}

/* @refactored GM1:0x4035d4dd */
u32 gm_usb_cal_gm1_finish_abort_path(void) {
    u32 notify_arg;

    RAM_U16(GM1_CAL_ENGINE_ACTIVE) = 0u;
    gm1_cal_mode_clear(1u);
    gm1_cal_mode_clear(0x3au);
    gm1_cal_mode_clear(0x3fu);

    if (RAM_S8(GM1_CAL_STATE) == 3) {
        u32 alt = (u32)RAM_U16(GM1_CAL_STEP_ALT_FLAG);
        if (alt != 5u && alt != 4u) {
            gm1_persistence_request(1u);
        }
        notify_arg = gm_usb_cal_gm1_finish_normal_path();
    } else {
        RAM_U8(GM1_CAL_ENGINE_STEP_SUB) = 0u;
        if (RAM_S16(GM1_CAL_TABLE_VARIANT_FLAG) != 1) {
            gm1_cal_prepare_op4c_6e(3u);
        }
        u32 reset_arg = 0u;
        if ((gm_usb_cal_gm1_needs_persist_hook() & 0xffu) != 0u) {
            reset_arg = gm1_persistence_request(1u);
        }
        gm1_cal_reset_step_engine(reset_arg);
        RAM_U8(GM1_CAL_ENGINE_DONE_FLAG) = 1u;
        RAM_U8(GM1_CAL_ENGINE_STEP_TYPE) = 2u;
        RAM_S8(GM1_CAL_STATE) = 4;
        RAM_U8(GM1_CAL_ENGINE_RESULT_CODE) =
            (u8)gm1_cal_compute_abort_result((u32)RAM_U8(GM1_CAL_CURRENT_OP));
        notify_arg = gm1_cal_mode_notify(0x0bu);
    }
    return gm1_cal_finish_notify(notify_arg);
}

/* @refactored GM1:0x4035d43a */
u32 gm_usb_cal_gm1_finish_sequence(u32 abort_flag) {
    RAM_U16(GM1_CAL_ENGINE_ACTIVE) = 0u;
    gm1_cal_mode_clear(1u);
    gm1_cal_mode_clear(0x3au);
    gm1_cal_mode_clear(0x3fu);

    if (RAM_U8(GM1_CAL_CURRENT_OP) == 2u) {
        gm1_cal_teardown_op02_step1(0u);
        gm_usb_cal_gm1_teardown_op02_51();
    }
    if (RAM_U8(GM1_CAL_CURRENT_OP) == 0x51u) {
        gm_usb_cal_gm1_teardown_op02_51();
    }
    if (RAM_U8(GM1_CAL_CURRENT_OP) == 0x50u) {
        gm1_cal_teardown_op50(0u);
    }

    if ((abort_flag & 0xffu) == 0u) {
        RAM_S8(GM1_CAL_STATE) = 3;
        if (RAM_S8(GM1_CAL_FINISH_SKIP_FLAG) != 1) {
            gm_usb_cal_gm1_finish_normal_path();
        } else {
            gm_usb_cal_gm1_finish_abort_path();
        }
    } else {
        RAM_S8(GM1_CAL_STATE) = 4;
        gm_usb_cal_gm1_finish_abort_path();
    }

    u32 hook_rc = 0u;
    u32 alt = (u32)RAM_U16(GM1_CAL_STEP_ALT_FLAG);
    if (alt != 5u && alt != 4u) {
        hook_rc = gm1_cal_finish_hook_a(1u);
    }
    return gm1_cal_finish_notify(hook_rc);
}

/* @refactored GM1S:0x40351615 GM1:0x4035d591 */
u32 gm_usb_cal_load_table_a(void) {
    return gm_usb_copy_cal_table(GM1_ROM_CAL_TABLE_A, GM1_CAL_TABLE_PTR, 64u);
}

/* @refactored GM1S:0x4035165c GM1:0x4035d5d8 */
u32 gm_usb_cal_load_table_b(void) {
    return gm_usb_copy_cal_table(GM1_ROM_CAL_TABLE_B, GM1_CAL_TABLE_PTR, 64u);
}

/* @refactored GM1S:0x403516a3 GM1:0x4035d61f */
u32 gm_usb_cal_load_table_c(void) {
    return gm_usb_copy_cal_table(GM1_ROM_CAL_TABLE_C, GM1_CAL_TABLE_PTR, 64u);
}

/* @refactored GM1S:0x403516ea GM1:0x4035d666 */
u32 gm_usb_cal_load_short_table_5(void) {
    return gm_usb_copy_cal_table(GM1_ROM_CAL_SHORT_TABLE_5, GM1_CAL_TABLE_PTR, 5u);
}

/* @refactored GM1S:0x40351714 GM1:0x4035d690 */
u32 gm_usb_cal_load_short_table_4(void) {
    return gm_usb_copy_cal_table(GM1_ROM_CAL_SHORT_TABLE_4, GM1_CAL_TABLE_PTR, 4u);
}

/* @refactored GM1S:0x4035173e GM1:0x4035d6ba */
u32 gm_usb_cal_load_short_table_3(void) {
    return gm_usb_copy_cal_table(GM1_ROM_CAL_SHORT_TABLE_3, GM1_CAL_TABLE_PTR, 3u);
}

/* @refactored GM1S:0x40351768 GM1:0x4035d6e4 */
u32 gm_usb_cal_load_variant_table(void) {
    u32 rom_table = (RAM_S16(GM1_CAL_TABLE_VARIANT_FLAG) == 1)
                        ? GM1_ROM_CAL_TABLE_VAR1
                        : GM1_ROM_CAL_TABLE_VAR0;
    return gm_usb_copy_cal_table(rom_table, GM1_CAL_TABLE_PTR, 64u);
}

/* ========================================================================== */
/* Section 3: USB Descriptor Strings, EP2 FIFO TX, and Disconnect / Reset     */
/* ========================================================================== */

/* @refactored GM1:0x4036044f */
u32 gm_usb_desc_get_vendor_string_gm1(u32 prefer_long, char *out_buf) {
    char raw_vendor[28];
    const char *src = (const char *)(uintptr_t)GM1_DESC_VENDOR_STR_ADDR;
    u32 len = 0u;

    gm_fw_memset(0u, 0x0cu, raw_vendor);
    while (src[len] != '\0' && len < 0x0cu) {
        raw_vendor[len] = src[len];
        len++;
    }

    u32 vendor_kind = 1u;
    if (gm_fw_strncmp(9u, raw_vendor, (const char *)(uintptr_t)GM1_ROM_DESC_VENDOR_PANASONIC) != 0) {
        vendor_kind = 2u;
        if (gm_fw_strncmp(5u, raw_vendor, (const char *)(uintptr_t)GM1_ROM_DESC_VENDOR_LEICA) != 0) {
            vendor_kind = 0u;
        }
    }

    const char *selected;
    if (vendor_kind == 1u) {
        selected = ((prefer_long & 0xffu) == 0u)
                       ? (const char *)(uintptr_t)GM1_ROM_DESC_VENDOR_SHORT
                       : (const char *)(uintptr_t)GM1_ROM_DESC_VENDOR_PANASONIC;
    } else if (vendor_kind == 2u) {
        selected = (const char *)(uintptr_t)GM1_ROM_DESC_VENDOR_LEICA;
    } else {
        selected = (const char *)(uintptr_t)GM1_ROM_DESC_VENDOR_FALLBACK;
    }
    return gm_fw_strcpy(out_buf, selected);
}

/* @refactored GM1S:0x403550e7 */
u32 gm_usb_desc_get_vendor_string_gm1s(u32 prefer_long, char *out_buf) {
    char raw_vendor[36];
    const char *src = (const char *)(uintptr_t)GM1S_DESC_VENDOR_STR_ADDR;
    u32 len = 0u;

    gm_fw_memset(0u, 0x12u, raw_vendor);
    while (src[len] != '\0' && len < 0x12u) {
        raw_vendor[len] = src[len];
        len++;
    }

    u32 vendor_kind = 1u;
    if (gm_fw_strncmp(9u, raw_vendor, (const char *)(uintptr_t)GM1S_ROM_DESC_VENDOR_PANASONIC) != 0) {
        vendor_kind = 2u;
        if (gm_fw_strncmp(5u, raw_vendor, (const char *)(uintptr_t)GM1S_ROM_DESC_VENDOR_LEICA) != 0) {
            vendor_kind = 0u;
        }
    }

    const char *selected;
    if (vendor_kind == 1u) {
        selected = ((prefer_long & 0xffu) == 0u)
                       ? (const char *)(uintptr_t)GM1S_ROM_DESC_VENDOR_SHORT
                       : (const char *)(uintptr_t)GM1S_ROM_DESC_VENDOR_PANASONIC;
    } else if (vendor_kind == 2u) {
        selected = (const char *)(uintptr_t)GM1S_ROM_DESC_VENDOR_LEICA;
    } else {
        selected = (const char *)(uintptr_t)GM1S_ROM_DESC_VENDOR_FALLBACK;
    }
    return gm_fw_strcpy(out_buf, selected);
}

/* @refactored GM1S:0x40356475 GM1:0x403617dd */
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
                    RAM_U32(GM1_USB_TX_OFFSET) += 2u;
                    *out_written = (u16)(*out_written + 2u);
                }
                RAM_U32(GM1_USB_TX_OFFSET) -= 1u;
                *out_written = (u16)(*out_written - 1u);
            } else {
                u32 halfwords = cur_len >> 1;
                for (u32 i = 0u; i < halfwords; i++) {
                    RAM_U16(GM_USB_HW_EP2_FIFO_REG) = FIELD_U16(src_buf, 0);
                    src_buf += 2;
                    RAM_U32(GM1_USB_TX_OFFSET) += 2u;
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
            RAM_U32(GM1_USB_TX_OFFSET) += words * 4u;
            *out_written = (u16)(*out_written + (u16)(words * 4u));

            u32 tail_halfwords = (tail_rem + 1u) >> 1;
            for (u32 i = 0u; i < tail_halfwords; i++) {
                RAM_U16(GM_USB_HW_EP2_FIFO_REG) = FIELD_U16(src_buf, 0);
                src_buf += 2;
            }
            RAM_U32(GM1_USB_TX_OFFSET) += tail_rem;
            *out_written = (u16)(*out_written + (u16)tail_rem);
        }

        RAM_U16(GM_USB_HW_EP_INDEX_REG) = 2u;
        u32 commit_flags = ((tail_rem & 1u) == 0u) ? 1u : 5u;
        gm_usb_hw_write_tx_csr(2u, commit_flags);

        if (RAM_U32(GM1_USB_TX_LEN) <= RAM_U32(GM1_USB_TX_OFFSET)) {
            if (RAM_S8(GM1_USB_TX_DONE_FLAG) == 1 || RAM_S32(GM1_USB_TX_DONE_ALT_FLAG) == 1) {
                RAM_U16(GM1_USB_IO_STATE) = 0x50u;
            } else {
                RAM_U16(GM1_USB_IO_STATE) = 7u;
                RAM_U32(GM1_USB_TX_OFFSET) = 0u;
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

/* @refactored GM1S:0x4035b7b3 GM1:0x40366b1b */
u32 gm_usb_handle_disconnect_phase10(void) {
    RAM_U16(GM1_USB_PREV_PHASE) = RAM_U16(GM1_USB_PHASE);
    RAM_U16(GM1_USB_PHASE) = 10u;
    u32 result = 10u;

    if (RAM_S16(GM1_USB_CONNECT_MODE) == 2) {
        if (RAM_S16(GM1_USB_DISCONNECT_NOTIFIED) == 0) {
            result = (u32)RAM_U8(GM1_USB_DISCONNECT_MODE);
            if (result != 2u) {
                gm_usb_msc_notify_event();
                RAM_U16(GM1_USB_DISCONNECT_AUX) = 0u;
                if ((RAM_U16(GM1_USB_PREVENT_STATE) & 0x0fu) == 0u) {
                    RAM_U16(GM1_USB_REMOVAL_LOCK_STATUS) = 4u;
                }
                RAM_U32(GM1_USB_NOTIFY_EVENT_10) = 0x00020000u;
                gm_usb_broadcast_callbacks(5u, GM1_USB_NOTIFY_EVENT_10);
                result = 1u;
                RAM_S16(GM1_USB_DISCONNECT_NOTIFIED) = 1;
            }
        } else {
            result = 0u;
            RAM_U16(GM1_USB_DISCONNECT_AUX) = 0u;
        }
    }
    return result;
}

/* @refactored GM1S:0x4035b831 GM1:0x40366b99 */
u32 gm_usb_handle_reset_phase11(void) {
    RAM_U16(GM1_USB_PREV_PHASE) = RAM_U16(GM1_USB_PHASE);
    RAM_U16(GM1_USB_RESET_PENDING_FLAG) = 1u;
    RAM_U16(GM1_USB_PHASE) = 11u;
    u32 result = 11u;

    if (RAM_S16(GM1_USB_CONNECT_MODE) == 2) {
        if (RAM_S16(GM1_USB_DISCONNECT_NOTIFIED) == 0) {
            gm_usb_msc_notify_event();
            RAM_U16(GM1_USB_DISCONNECT_AUX) = 0u;
            RAM_U32(GM1_USB_NOTIFY_EVENT_11) = 0x00020000u;
            result = gm_usb_broadcast_callbacks(5u, GM1_USB_NOTIFY_EVENT_11);
            RAM_S16(GM1_USB_DISCONNECT_NOTIFIED) = 1;
        } else {
            result = 0u;
            RAM_U16(GM1_USB_DISCONNECT_AUX) = 0u;
        }
    }
    return result;
}

/* ========================================================================== */
/* Section 4: USB Mass Storage BOT & SCSI Command Engine                      */
/* ========================================================================== */

/* Shared media-readiness check used across SCSI capacity / block commands */
static bool gm_usb_scsi_require_media_ready(u32 transitioning_sense_code) {
    s16 media = RAM_S16(GM1_USB_MEDIA_STATE);
    u32 sense_code;

    if (media == 2) {
        gm_usb_scsi_set_sense(0u);
        return true;
    }
    if (media == 0 || media == 4) {
        sense_code = 0x102u;
    } else if (media == 1) {
        sense_code = transitioning_sense_code;
    } else {
        sense_code = 0x101u;
    }
    RAM_U8(GM1_USB_CSW_STATUS) = 1u;
    gm_usb_scsi_set_sense(sense_code);
    return false;
}

/* @refactored GM1S:0x40358df4 GM1:0x4036415c */
u32 gm_usb_bot_finish_csw(u32 action) {
    u32 mode = action & 0xffffu;

    if (mode == 6u) {
        gm_usb_ep_stall(1u);
        return gm_usb_ep_stall(2u);
    }

    if (mode == 0u || mode == 5u) {
        if (mode == 5u) {
            gm_usb_ep_stall(1u);
        }
        u32 csw_rc = gm_usb_csw_build_alt(RAM_U32(GM1_USB_CSW_TAG),
                                          RAM_U32(GM1_USB_CSW_RESIDUE),
                                          PTR32(GM1_USB_TX_BUF),
                                          (u32)RAM_U8(GM1_USB_CSW_STATUS));
        gm_usb_csw_send(csw_rc, PTR32(GM1_USB_TX_BUF));
        RAM_U16(GM1_USB_IO_STATE) = 0u;
        return 0u;
    }

    if (mode != 1u) {
        if (mode == 2u) {
            gm_usb_ep_stall(2u);
        } else if (mode == 3u) {
            gm_usb_ep_stall(1u);
        } else if (mode == 4u) {
            gm_usb_ep_stall(1u);
            gm_usb_ep_stall(2u);
        } else {
            return mode;
        }
    }

    gm_usb_csw_build_alt(RAM_U32(GM1_USB_CSW_TAG),
                         RAM_U32(GM1_USB_CSW_RESIDUE),
                         PTR32(GM1_USB_TX_BUF),
                         (u32)RAM_U8(GM1_USB_CSW_STATUS));
    RAM_U16(GM1_USB_IO_STATE) = 0x53u;
    return 0x53u;
}

/* @refactored GM1S:0x40358ee8 GM1:0x40364250 */
u32 gm_usb_bot_drain_ep1_rx(u32 stall_mode, u32 expected_len) {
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
    u32 max_double_pkt = (u32)(((ep_cfg & 0x0ff0u) >> 4) << 4);

    if (expected_len <= max_double_pkt) {
        if ((rx_csr & 3u) != 0u) {
            u32 flushed1 = gm_usb_hw_flush_ep_fifo(1u) & 0xffffu;
            if (expected_len <= flushed1) {
                if (mode != 1u && mode == 2u) {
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

/* @refactored GM1S:0x40358f77 GM1:0x403642df */
u32 gm_usb_scsi_dispatch(void) {
    u32 opcode = (u32)RAM_U8(GM1_USB_CBW_CDB_BASE);

    if (opcode < 0xe6u) {
        u32 target = gm_usb_hash_lookup(GM1_ROM_SCSI_HASH_TABLE, 0x1fu, opcode + 1u);
        if (target != 0u) {
            lumix_u32_fn0_t handler = (lumix_u32_fn0_t)(uintptr_t)target;
            return handler();
        }
    }

    RAM_U8(GM1_USB_CSW_STATUS) = 1u;
    RAM_U32(GM1_USB_CSW_RESIDUE) = RAM_U32(GM1_USB_CBW_DATA_LEN);
    gm_usb_scsi_set_sense(1u);

    u32 finish_action = 0u;
    if ((RAM_U8(GM1_USB_CBW_FLAGS) & 0x80u) == 0x80u ||
        (gm_usb_bot_drain_ep1_rx(1u, RAM_U32(GM1_USB_CBW_DATA_LEN)) & 0xffu) == 1u) {
        finish_action = 2u;
    }
    gm_usb_bot_finish_csw(finish_action);
    gm_usb_irq_enable(0u);
    return 1u;
}

/* @refactored GM1S:0x40359334 GM1:0x4036469c */
u32 gm_usb_scsi_cmd_test_unit_ready(void) {
    u32 cbw_len = RAM_U32(GM1_USB_CBW_DATA_LEN);

    RAM_U32(GM1_USB_CSW_TAG) = RAM_U32(GM1_USB_CBW_TAG);
    RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
    RAM_U8(GM1_USB_CSW_STATUS) = 0u;

    if (cbw_len != 0u) {
        RAM_U8(GM1_USB_CSW_STATUS) = 1u;
        gm_usb_scsi_set_sense(2u);
        if ((RAM_U8(GM1_USB_CBW_FLAGS) & 0x80u) == 0x80u) {
            gm_usb_bot_finish_csw(2u);
        } else {
            u32 drain = gm_usb_bot_drain_ep1_rx(1u, cbw_len);
            gm_usb_bot_finish_csw(((drain & 0xffu) == 1u) ? 2u : 0u);
        }
        return 0u;
    }

    if (gm_usb_scsi_require_media_ready(0x103u)) {
        gm_usb_bot_finish_csw(0u);
        return 1u;
    }
    gm_usb_bot_finish_csw(0u);
    return 0u;
}

/* @refactored GM1S:0x403594fd GM1:0x40364865 */
u32 gm_usb_scsi_cmd_request_sense(u8 *tx_buf) {
    u16 alloc_len = (u16)FIELD_U8(tx_buf, 0x13);
    u32 cbw_len = RAM_U32(GM1_USB_CBW_DATA_LEN);

    RAM_U32(GM1_USB_CSW_TAG) = RAM_U32(GM1_USB_CBW_TAG);
    RAM_U8(GM1_USB_CSW_STATUS) = 0u;
    RAM_U32(GM1_USB_CSW_RESIDUE) = 0u;

    if (cbw_len == 0u) {
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        return 0u;
    }

    if ((RAM_U8(GM1_USB_CBW_FLAGS) & 0x80u) != 0x80u) {
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        gm_usb_bot_drain_ep1_rx(1u, cbw_len);
        return 0u;
    }

    u8 sense_buf[0x40];
    gm_fw_memset(0u, 0x40u, sense_buf);
    sense_buf[0] = 0x70u;
    for (u32 i = 0u; i < 0x12u; i++) {
        tx_buf[i] = sense_buf[i];
    }

    if (alloc_len > 0x12u) {
        alloc_len = 0x12u;
    }
    RAM_U32(GM1_USB_TX_LEN) = (u32)alloc_len;
    RAM_U32(GM1_USB_TX_OFFSET) = 0u;
    gm_usb_scsi_fill_sense_or_media(2u, tx_buf);

    u32 tx_len = RAM_U32(GM1_USB_TX_LEN);
    if (tx_len < cbw_len) {
        RAM_U8(GM1_USB_CSW_STATUS) = 0u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
    } else if (cbw_len < tx_len) {
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
        gm_usb_scsi_set_sense(2u);
        RAM_U32(GM1_USB_TX_LEN) = 0u;
        return 0u;
    }
    gm_usb_scsi_set_sense(0u);
    return 1u;
}

/* Format 4-byte ASCII firmware revision from ROM BCD word (0x400006a0) */
static void gm_usb_format_inquiry_fw_rev(char out_rev[4]) {
    u32 rev_bcd = (u32)RAM_U16(GM_ROM_FW_REV_BCD_ADDR);
    if (rev_bcd < 0x101u) {
        gm_fw_memcpy(4u, out_rev, "0100");
        return;
    }

    u32 n3 = (rev_bcd & 0xf000u) >> 12;
    u32 n2 = (rev_bcd & 0x0f00u) >> 8;
    u32 n1 = (rev_bcd & 0x00f0u) >> 4;
    out_rev[0] = (n3 < 10u) ? (char)('0' + n3) : (char)('7' + n3);
    out_rev[1] = (n2 < 10u) ? (char)('0' + n2) : (char)('7' + n2);
    out_rev[2] = (n1 < 10u) ? (char)('0' + n1) : (char)('7' + n1);
    out_rev[3] = '0';
}

/* @refactored GM1:0x40364b19 */
u32 gm_usb_scsi_build_inquiry_std_gm1(u8 *out_buf) {
    u8 scratch[20];
    u8 inquiry[36];

    gm_fw_memset(0u, 0x11u, scratch);
    inquiry[0] = 0x00u;
    inquiry[1] = 0x80u;
    inquiry[2] = 0x05u;
    inquiry[3] = 0x02u;
    inquiry[4] = 0x1fu;
    inquiry[5] = 0x00u;
    inquiry[6] = 0x00u;
    inquiry[7] = 0x00u;

    gm_usb_desc_get_vendor_string_gm1(0u, (char *)scratch);
    u32 vlen = gm_fw_strlen((const char *)scratch) & 0xffffu;
    while (vlen < 8u) {
        scratch[vlen++] = ' ';
    }
    gm_fw_memcpy(8u, &inquiry[8], scratch);

    const u8 *prod_src = U8_PTR(GM1_DESC_PRODUCT_STR_ADDR);
    u32 plen = 0u;
    while (prod_src[plen] != 0u && plen < 0x0cu) {
        scratch[plen] = prod_src[plen];
        plen++;
    }
    scratch[plen] = 0u;
    u32 slen = gm_fw_strlen((const char *)scratch) & 0xffffu;
    while (slen < 16u) {
        scratch[slen++] = ' ';
    }
    gm_fw_memcpy(16u, &inquiry[16], scratch);

    char rev_str[4];
    gm_usb_format_inquiry_fw_rev(rev_str);
    gm_fw_memcpy(4u, &inquiry[32], rev_str);

    u32 total_len = (u32)inquiry[4] + 5u;
    for (u32 i = 0u; i < total_len; i++) {
        out_buf[i] = inquiry[i];
    }
    return total_len;
}

/* @refactored GM1S:0x403597b1 */
u32 gm_usb_scsi_build_inquiry_std_gm1s(u8 *out_buf) {
    u8 scratch[32];
    u8 inquiry[36];

    gm_fw_memset(0u, 0x11u, scratch);
    inquiry[0] = 0x00u;
    inquiry[1] = 0x80u;
    inquiry[2] = 0x05u;
    inquiry[3] = 0x02u;
    inquiry[4] = 0x1fu;
    inquiry[5] = 0x00u;
    inquiry[6] = 0x00u;
    inquiry[7] = 0x00u;

    gm_usb_desc_get_vendor_string_gm1s(0u, (char *)scratch);
    u32 vlen = gm_fw_strlen((const char *)scratch) & 0xffffu;
    while (vlen < 8u) {
        scratch[vlen++] = ' ';
    }
    gm_fw_memcpy(8u, &inquiry[8], scratch);

    const u8 *prod_src = U8_PTR(GM1S_DESC_PRODUCT_STR_ADDR);
    u32 plen = 0u;
    while (prod_src[plen] != 0u && plen < 0x1au) {
        scratch[plen] = prod_src[plen];
        plen++;
    }
    scratch[plen] = 0u;
    u32 slen = gm_fw_strlen((const char *)scratch) & 0xffffu;
    while (slen < 16u) {
        scratch[slen++] = ' ';
    }
    gm_fw_memcpy(16u, &inquiry[16], scratch);

    char rev_str[4];
    gm_usb_format_inquiry_fw_rev(rev_str);
    gm_fw_memcpy(4u, &inquiry[32], rev_str);

    u32 total_len = (u32)inquiry[4] + 5u;
    for (u32 i = 0u; i < total_len; i++) {
        out_buf[i] = inquiry[i];
    }
    return total_len;
}

/* @refactored GM1S:0x4035965c GM1:0x403649c4 */
u32 gm_usb_scsi_cmd_inquiry(u8 *tx_buf) {
    u32 alloc_len = (u32)RAM_U8(GM1_USB_CBW_CDB_BASE + 4u);
    u32 cbw_len = RAM_U32(GM1_USB_CBW_DATA_LEN);

    RAM_U32(GM1_USB_CSW_TAG) = RAM_U32(GM1_USB_CBW_TAG);
    RAM_U8(GM1_USB_CSW_STATUS) = 0u;
    RAM_U32(GM1_USB_CSW_RESIDUE) = 0u;

    if (cbw_len == 0u) {
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        return 0u;
    }

    if ((RAM_U8(GM1_USB_CBW_FLAGS) & 0x80u) != 0x80u) {
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        gm_usb_bot_drain_ep1_rx(1u, cbw_len);
        return 0u;
    }

    u8 evpd = RAM_U8(GM1_USB_CBW_CDB_BASE + 1u) & 1u;
    u8 page_code = RAM_U8(GM1_USB_CBW_CDB_BASE + 2u);
    u32 resp_len;

    if (evpd == 0u) {
        if (page_code != 0u) {
            RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
            RAM_U8(GM1_USB_CSW_STATUS) = 1u;
            gm_usb_scsi_set_sense(3u);
            RAM_U32(GM1_USB_TX_LEN) = 0u;
            return 0u;
        }
        resp_len = gm_usb_scsi_build_inquiry_std_gm1(tx_buf);
    } else if (page_code == 0x00u) {
        static const u8 vpd00[6] = { 0x00u, 0x00u, 0x00u, 0x02u, 0x80u, 0x83u };
        for (u32 i = 0u; i < 6u; i++) {
            tx_buf[i] = vpd00[i];
        }
        resp_len = 6u;
    } else if (page_code == 0x80u) {
        resp_len = gm_usb_scsi_build_vpd80(0x80u, tx_buf);
    } else if (page_code == 0x83u) {
        resp_len = gm_usb_scsi_build_vpd83(0x83u, tx_buf);
    } else {
        RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
        RAM_U8(GM1_USB_CSW_STATUS) = 1u;
        gm_usb_scsi_set_sense(3u);
        RAM_U32(GM1_USB_TX_LEN) = 0u;
        return 0u;
    }

    u32 capped_len = resp_len & 0xffffu;
    if (capped_len < alloc_len) {
        alloc_len = capped_len;
    }
    u32 tx_len = alloc_len & 0xffffu;
    RAM_U32(GM1_USB_TX_LEN) = tx_len;
    RAM_U32(GM1_USB_TX_OFFSET) = 0u;

    if (tx_len < cbw_len) {
        RAM_U8(GM1_USB_CSW_STATUS) = 0u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
    } else if (cbw_len < tx_len) {
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
        gm_usb_scsi_set_sense(2u);
        RAM_U32(GM1_USB_TX_LEN) = 0u;
        return 0u;
    }
    gm_usb_scsi_set_sense(0u);
    return 1u;
}

/* @refactored GM1S:0x403599cd GM1:0x40364d35 */
u32 gm_usb_scsi_cmd_read_capacity_10(u8 *tx_buf) {
    u8 cap_buf[32];
    u32 cbw_len = RAM_U32(GM1_USB_CBW_DATA_LEN);

    gm_fw_memset(0u, 0x20u, cap_buf);
    RAM_U32(GM1_USB_CSW_TAG) = RAM_U32(GM1_USB_CBW_TAG);
    RAM_U8(GM1_USB_CSW_STATUS) = 0u;
    RAM_U32(GM1_USB_CSW_RESIDUE) = 0u;

    if (cbw_len == 0u) {
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        return 0u;
    }

    if ((RAM_U8(GM1_USB_CBW_FLAGS) & 0x80u) != 0x80u) {
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        gm_usb_bot_drain_ep1_rx(1u, cbw_len);
        return 0u;
    }

    if (!gm_usb_scsi_require_media_ready(0x104u)) {
        return 0u;
    }

    u32 last_lba = RAM_U32(GM1_USB_MEDIA_TOTAL_BLOCKS) - 1u;
    u32 block_size = RAM_U32(GM1_USB_MEDIA_BLOCK_SIZE);
    gm_usb_write_be32(&cap_buf[0], last_lba);
    gm_usb_write_be32(&cap_buf[4], block_size);
    for (u32 i = 0u; i < 8u; i++) {
        tx_buf[i] = cap_buf[i];
    }

    RAM_U32(GM1_USB_TX_OFFSET) = 0u;
    RAM_U32(GM1_USB_TX_LEN) = 8u;

    if (cbw_len <= 8u) {
        if (cbw_len < 8u) {
            RAM_U8(GM1_USB_CSW_STATUS) = 2u;
            RAM_U32(GM1_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - 8u));
            gm_usb_scsi_set_sense(2u);
            RAM_U32(GM1_USB_TX_LEN) = 0u;
            return 0u;
        }
        gm_usb_scsi_set_sense(0u);
        RAM_U16(GM1_USB_MEDIA_ATTENTION) = 1u;
    } else {
        RAM_U8(GM1_USB_CSW_STATUS) = 0u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - 8u));
        gm_usb_scsi_set_sense(0u);
    }
    return 1u;
}

/* @refactored GM1S:0x40359b7e GM1:0x40364ee6 */
u32 gm_usb_scsi_cmd_read_capacity_16(u8 *tx_buf) {
    u8 cap_buf[32];
    u32 cbw_len = RAM_U32(GM1_USB_CBW_DATA_LEN);

    gm_fw_memset(0u, 0x20u, cap_buf);
    RAM_U32(GM1_USB_CSW_TAG) = RAM_U32(GM1_USB_CBW_TAG);
    RAM_U8(GM1_USB_CSW_STATUS) = 0u;
    RAM_U32(GM1_USB_CSW_RESIDUE) = 0u;

    if (cbw_len == 0u) {
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        return 0u;
    }

    if ((RAM_U8(GM1_USB_CBW_FLAGS) & 0x80u) != 0x80u) {
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        gm_usb_bot_drain_ep1_rx(1u, cbw_len);
        return 0u;
    }

    if (!gm_usb_scsi_require_media_ready(0x104u)) {
        return 0u;
    }

    u32 last_lba = RAM_U32(GM1_USB_MEDIA_TOTAL_BLOCKS) - 1u;
    u32 block_size = RAM_U32(GM1_USB_MEDIA_BLOCK_SIZE);
    gm_usb_write_be32(&cap_buf[4], last_lba);
    gm_usb_write_be32(&cap_buf[8], block_size);
    cap_buf[16] = 0u;

    for (u32 i = 0u; i < 32u; i++) {
        tx_buf[i] = cap_buf[i];
    }

    RAM_U32(GM1_USB_TX_OFFSET) = 0u;
    RAM_U32(GM1_USB_TX_LEN) = 32u;

    if (cbw_len <= 32u) {
        if (cbw_len < 32u) {
            RAM_U8(GM1_USB_CSW_STATUS) = 0u;
            RAM_U32(GM1_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - 32u));
            RAM_U32(GM1_USB_TX_LEN) = cbw_len;
        }
        gm_usb_scsi_set_sense(0u);
        RAM_U16(GM1_USB_MEDIA_ATTENTION) = 1u;
    } else {
        RAM_U8(GM1_USB_CSW_STATUS) = 0u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - 32u));
        gm_usb_scsi_set_sense(0u);
    }
    return 1u;
}

/* @refactored GM1S:0x40359d4e GM1:0x403650b6 */
u32 gm_usb_scsi_cmd_report_supported_opcodes(u8 *tx_buf) {
    u8 opcodes[17];
    u8 cdb_lens[17];
    u8 resp[200];

    const u8 *rom_ops = U8_PTR(GM1_ROM_SCSI_SUPP_OPCODES);
    const u8 *rom_lens = U8_PTR(GM1_ROM_SCSI_SUPP_CDB_LENS);
    for (u32 i = 0u; i < 17u; i++) {
        opcodes[i] = rom_ops[i];
        cdb_lens[i] = rom_lens[i];
    }

    u16 alloc_len = pack_u16(RAM_U8(GM1_USB_CBW_CDB_BASE + 8u),
                             RAM_U8(GM1_USB_CBW_CDB_BASE + 9u));
    RAM_U32(GM1_USB_CSW_TAG) = RAM_U32(GM1_USB_CBW_TAG);
    RAM_U8(GM1_USB_CSW_STATUS) = 0u;
    RAM_U32(GM1_USB_CSW_RESIDUE) = 0u;

    u32 list_bytes = 0u;
    for (u32 i = 0u; i < 17u; i++) {
        u8 *entry = &resp[4u + i * 8u];
        list_bytes = i * 8u;
        entry[0] = opcodes[i];
        entry[1] = 0u;
        entry[2] = 0u;
        entry[3] = 0u;
        entry[4] = 0u;
        entry[5] = 0u;
        entry[6] = 0u;
        entry[7] = cdb_lens[i];
    }

    gm_usb_write_be32(&resp[0], list_bytes);
    u32 total_len = list_bytes + 12u;
    for (u32 i = 0u; i < total_len; i++) {
        tx_buf[i] = resp[i];
    }

    if (total_len < (u32)alloc_len) {
        alloc_len = (u16)total_len;
    }
    RAM_U32(GM1_USB_TX_LEN) = (u32)alloc_len;
    RAM_U32(GM1_USB_TX_OFFSET) = 0u;
    return 1u;
}

/* @refactored GM1S:0x40359e5c GM1:0x403651c4 */
u32 gm_usb_scsi_cmd_read_format_capacities_hdr(u8 *tx_buf) {
    u8 buf[32];
    u32 cbw_len = RAM_U32(GM1_USB_CBW_DATA_LEN);

    gm_fw_memset(0u, 0x20u, buf);
    RAM_U32(GM1_USB_CSW_TAG) = RAM_U32(GM1_USB_CBW_TAG);
    RAM_U8(GM1_USB_CSW_STATUS) = 0u;
    RAM_U32(GM1_USB_CSW_RESIDUE) = 0u;

    if (cbw_len == 0u) {
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        return 0u;
    }

    if ((RAM_U8(GM1_USB_CBW_FLAGS) & 0x80u) != 0x80u) {
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        gm_usb_bot_drain_ep1_rx(1u, cbw_len);
        return 0u;
    }

    if (!gm_usb_scsi_require_media_ready(0x104u)) {
        return 0u;
    }

    RAM_U16(GM1_USB_SENSE_KEY) = 0u;
    RAM_U16(GM1_USB_SENSE_ASC) = 0u;
    RAM_U16(GM1_USB_SENSE_ASCQ) = 0u;
    if ((gm_usb_scsi_refresh_media_capacity(0u) & 0xffu) == 0u) {
        return 0u;
    }

    buf[3] = 8u;
    u32 tx_len = cbw_len & 0xffffu;
    if (tx_len > 16u) {
        tx_len = 16u;
    }
    RAM_U32(GM1_USB_TX_LEN) = tx_len;
    for (u32 i = 0u; i < tx_len; i++) {
        tx_buf[i] = buf[i];
    }
    RAM_U32(GM1_USB_TX_OFFSET) = 0u;

    if (tx_len < cbw_len) {
        RAM_U8(GM1_USB_CSW_STATUS) = 0u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
        gm_usb_scsi_set_sense(0u);
    } else if (cbw_len < tx_len) {
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
        gm_usb_scsi_set_sense(2u);
        RAM_U32(GM1_USB_TX_LEN) = 0u;
        return 0u;
    }
    return 1u;
}

/* @refactored GM1S:0x40359fdc GM1:0x40365344 */
u32 gm_usb_scsi_cmd_send_diagnostic(void) {
    u32 cbw_len = RAM_U32(GM1_USB_CBW_DATA_LEN);

    RAM_U32(GM1_USB_CSW_TAG) = RAM_U32(GM1_USB_CBW_TAG);
    RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
    RAM_U8(GM1_USB_CSW_STATUS) = 0u;

    if (cbw_len != 0u) {
        RAM_U8(GM1_USB_CSW_STATUS) = 1u;
        gm_usb_scsi_set_sense(2u);
        if ((RAM_U8(GM1_USB_CBW_FLAGS) & 0x80u) == 0x80u) {
            gm_usb_bot_finish_csw(2u);
        } else {
            u32 drain = gm_usb_bot_drain_ep1_rx(1u, cbw_len);
            gm_usb_bot_finish_csw(((drain & 0xffu) == 1u) ? 2u : 0u);
        }
        return 0u;
    }

    bool self_test = (RAM_U8(GM1_USB_CBW_CDB_BASE + 1u) & 4u) != 0u;
    if (self_test) {
        gm_usb_scsi_set_sense(0u);
        gm_usb_bot_finish_csw(0u);
        return 1u;
    }
    RAM_U8(GM1_USB_CSW_STATUS) = 1u;
    gm_usb_scsi_set_sense(2u);
    gm_usb_bot_finish_csw(0u);
    return 0u;
}

/* @refactored GM1S:0x4035a07f GM1:0x403653e7 */
u32 gm_usb_scsi_cmd_read_format_capacities(u8 *tx_buf) {
    u8 buf[32];
    u32 cbw_len = RAM_U32(GM1_USB_CBW_DATA_LEN);

    gm_fw_memset(0u, 0x20u, buf);
    RAM_U32(GM1_USB_CSW_TAG) = RAM_U32(GM1_USB_CBW_TAG);
    RAM_U8(GM1_USB_CSW_STATUS) = 0u;
    RAM_U32(GM1_USB_CSW_RESIDUE) = 0u;

    if (cbw_len == 0u) {
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        return 0u;
    }

    if ((RAM_U8(GM1_USB_CBW_FLAGS) & 0x80u) != 0x80u) {
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        gm_usb_bot_drain_ep1_rx(1u, cbw_len);
        return 0u;
    }

    if (!gm_usb_scsi_require_media_ready(0x104u)) {
        return 0u;
    }

    RAM_U16(GM1_USB_SENSE_KEY) = 0u;
    RAM_U16(GM1_USB_SENSE_ASC) = 0u;
    RAM_U16(GM1_USB_SENSE_ASCQ) = 0u;
    if ((gm_usb_scsi_refresh_media_capacity(0u) & 0xffu) == 0u) {
        return 0u;
    }

    u32 total_blocks = RAM_U32(GM1_USB_MEDIA_TOTAL_BLOCKS);
    u32 block_size = RAM_U32(GM1_USB_MEDIA_BLOCK_SIZE);
    buf[3] = 0x10u;
    gm_usb_write_be32(&buf[4], total_blocks);
    buf[8] = 0x02u; /* Formatted Media */
    gm_usb_write_be24(&buf[9], block_size);
    gm_usb_write_be32(&buf[12], total_blocks);
    gm_usb_write_be24(&buf[17], block_size);

    u32 tx_len = cbw_len & 0xffffu;
    if (tx_len > 16u) {
        tx_len = 16u;
    }
    RAM_U32(GM1_USB_TX_LEN) = tx_len;
    for (u32 i = 0u; i < tx_len; i++) {
        tx_buf[i] = buf[i];
    }
    RAM_U32(GM1_USB_TX_OFFSET) = 0u;

    if (tx_len < cbw_len) {
        RAM_U8(GM1_USB_CSW_STATUS) = 0u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
        gm_usb_scsi_set_sense(0u);
    } else if (cbw_len < tx_len) {
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
        gm_usb_scsi_set_sense(2u);
        RAM_U32(GM1_USB_TX_LEN) = 0u;
        return 0u;
    }
    return 1u;
}

/* @refactored GM1S:0x4035a264 GM1:0x403655cc */
u32 gm_usb_scsi_cmd_read(void) {
    u32 cbw_len = RAM_U32(GM1_USB_CBW_DATA_LEN);
    const u8 *cdb = U8_PTR(GM1_USB_CBW_CDB_BASE);

    RAM_U32(GM1_USB_CSW_TAG) = RAM_U32(GM1_USB_CBW_TAG);
    RAM_U8(GM1_USB_CSW_STATUS) = 0u;

    if (cbw_len == 0u) {
        RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        gm_usb_scsi_set_sense(2u);
        return 0u;
    }

    if ((RAM_U8(GM1_USB_CBW_FLAGS) & 0x80u) != 0x80u) {
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        gm_usb_bot_drain_ep1_rx(1u, cbw_len);
        return 0u;
    }

    if (!gm_usb_scsi_require_media_ready(0x104u)) {
        return 0u;
    }

    u32 lba;
    u32 block_count;
    if (cdb[0] == 0x08u) { /* READ(6) */
        lba = (((u32)(cdb[1] & 0x1fu)) << 16) | ((u32)cdb[2] << 8) | (u32)cdb[3];
        block_count = (u32)cdb[4];
    } else if (cdb[0] == 0x28u) { /* READ(10) */
        lba = read_be32(&cdb[2]);
        block_count = (u32)read_be16(&cdb[7]);
    } else { /* READ(12) */
        lba = read_be32(&cdb[2]);
        block_count = read_be32(&cdb[6]);
    }

    if ((block_count - 1u) + lba > RAM_U32(GM1_USB_MEDIA_TOTAL_BLOCKS)) {
        RAM_U8(GM1_USB_CSW_STATUS) = 1u;
        gm_usb_scsi_set_sense(0x105u);
        return 0u;
    }

    if (cdb[0] == 0x08u && block_count == 0u) {
        block_count = 0x100u;
    }

    RAM_U32(GM1_USB_SCSI_LBA) = lba;
    RAM_U32(GM1_USB_SCSI_BLOCK_COUNT) = block_count;
    if (block_count <= 0x200u) {
        RAM_U32(GM1_USB_SCSI_CHUNK_LOOPS) = 0u;
        RAM_U32(GM1_USB_SCSI_CHUNK_REM) = block_count;
    } else {
        RAM_U32(GM1_USB_SCSI_CHUNK_LOOPS) = block_count >> 9;
        RAM_U32(GM1_USB_SCSI_CHUNK_REM) = block_count % 0x200u;
        RAM_U32(GM1_USB_SCSI_BLOCK_COUNT) = 0x200u;
    }

    u32 tx_len = RAM_U32(GM1_USB_SCSI_BLOCK_COUNT) * RAM_U32(GM1_USB_MEDIA_BLOCK_SIZE);
    RAM_U32(GM1_USB_TX_LEN) = tx_len;
    RAM_U32(GM1_USB_TX_OFFSET) = 0u;

    if (tx_len == cbw_len) {
        RAM_U32(GM1_USB_CSW_RESIDUE) = 0u;
        gm_usb_scsi_set_sense(0u);
        if ((RAM_U16(GM1_USB_PREVENT_STATE) & 0xf0u) == 0u) {
            RAM_U16(GM1_USB_PREVENT_STATE) = 0x10u;
        }
        return 1u;
    }

    RAM_U8(GM1_USB_CSW_STATUS) = (tx_len < cbw_len) ? 1u : 2u;
    RAM_U32(GM1_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
    gm_usb_scsi_set_sense(2u);
    RAM_U32(GM1_USB_TX_LEN) = 0u;
    return 0u;
}

/* @refactored GM1S:0x4035a4ab GM1:0x40365813 */
u32 gm_usb_scsi_cmd_write(void) {
    u32 cbw_len = RAM_U32(GM1_USB_CBW_DATA_LEN);
    const u8 *cdb = U8_PTR(GM1_USB_CBW_CDB_BASE);

    RAM_U32(GM1_USB_CSW_TAG) = RAM_U32(GM1_USB_CBW_TAG);
    RAM_U8(GM1_USB_CSW_STATUS) = 0u;

    if ((RAM_U8(GM1_USB_CBW_FLAGS) & 0x80u) == 0x80u || cbw_len == 0u) {
        RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        gm_usb_scsi_set_sense(2u);
        return 0u;
    }

    if (!gm_usb_scsi_require_media_ready(0x104u)) {
        return 0u;
    }

    u32 lba;
    u32 block_count;
    if (cdb[0] == 0x0au) { /* WRITE(6) */
        lba = (((u32)(cdb[1] & 0x1fu)) << 16) | ((u32)cdb[2] << 8) | (u32)cdb[3];
        block_count = (u32)cdb[4];
    } else if (cdb[0] == 0x2au) { /* WRITE(10) */
        lba = read_be32(&cdb[2]);
        block_count = (u32)read_be16(&cdb[7]);
    } else { /* WRITE(12) */
        lba = read_be32(&cdb[2]);
        block_count = read_be32(&cdb[6]);
    }

    if ((block_count - 1u) + lba > RAM_U32(GM1_USB_MEDIA_TOTAL_BLOCKS)) {
        RAM_U8(GM1_USB_CSW_STATUS) = 1u;
        gm_usb_scsi_set_sense(0x105u);
        return 0u;
    }

    if (cdb[0] == 0x0au && block_count == 0u) {
        block_count = 0x100u;
    }

    RAM_U32(GM1_USB_SCSI_LBA) = lba;
    RAM_U32(GM1_USB_SCSI_BLOCK_COUNT) = block_count;
    if (block_count <= 0x200u) {
        RAM_U32(GM1_USB_SCSI_CHUNK_LOOPS) = 0u;
        RAM_U32(GM1_USB_SCSI_CHUNK_REM) = block_count;
    } else {
        RAM_U32(GM1_USB_SCSI_CHUNK_LOOPS) = block_count >> 9;
        RAM_U32(GM1_USB_SCSI_CHUNK_REM) = block_count % 0x200u;
        RAM_U32(GM1_USB_SCSI_BLOCK_COUNT) = 0x200u;
    }

    u32 tx_len = RAM_U32(GM1_USB_SCSI_BLOCK_COUNT) * RAM_U32(GM1_USB_MEDIA_BLOCK_SIZE);
    RAM_U32(GM1_USB_TX_LEN) = tx_len;
    RAM_U32(GM1_USB_TX_OFFSET) = 0u;

    if (tx_len == cbw_len) {
        RAM_U32(GM1_USB_CSW_RESIDUE) = 0u;
        gm_usb_scsi_set_sense(0u);
        RAM_U16(GM1_USB_WRITE_ACTIVE_FLAG) = 2u;
        return 1u;
    }

    RAM_U8(GM1_USB_CSW_STATUS) = (tx_len < cbw_len) ? 1u : 2u;
    RAM_U32(GM1_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
    gm_usb_scsi_set_sense(2u);
    RAM_U32(GM1_USB_TX_LEN) = 0u;
    return 0u;
}

/* @refactored GM1S:0x4035a6bc GM1:0x40365a24 */
u32 gm_usb_scsi_cmd_mode_sense_10(u8 *tx_buf) {
    u8 resp[32];
    u32 cbw_len = RAM_U32(GM1_USB_CBW_DATA_LEN);

    gm_fw_memset(0u, 0x20u, resp);
    RAM_U32(GM1_USB_CSW_TAG) = RAM_U32(GM1_USB_CBW_TAG);
    RAM_U8(GM1_USB_CSW_STATUS) = 0u;
    RAM_U32(GM1_USB_CSW_RESIDUE) = 0u;

    if (cbw_len == 0u) {
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        return 0u;
    }

    if ((RAM_U8(GM1_USB_CBW_FLAGS) & 0x80u) != 0x80u) {
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        gm_usb_bot_drain_ep1_rx(1u, cbw_len);
        return 0u;
    }

    u32 tx_len = cbw_len & 0xffffu;
    if (tx_len > 8u) {
        tx_len = 8u;
    }
    RAM_U32(GM1_USB_TX_LEN) = tx_len;
    for (u32 i = 0u; i < tx_len; i++) {
        tx_buf[i] = resp[i];
    }
    RAM_U32(GM1_USB_TX_OFFSET) = 0u;

    if (tx_len < cbw_len) {
        RAM_U8(GM1_USB_CSW_STATUS) = 0u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
    } else if (cbw_len < tx_len) {
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
        gm_usb_scsi_set_sense(2u);
        RAM_U32(GM1_USB_TX_LEN) = 0u;
        return 0u;
    }
    gm_usb_scsi_set_sense(0u);
    return 1u;
}

/* @refactored GM1S:0x4035a7f4 GM1:0x40365b5c */
u32 gm_usb_scsi_cmd_mode_sense_6(u8 *tx_buf) {
    u8 resp[0x28];
    u32 cbw_len = RAM_U32(GM1_USB_CBW_DATA_LEN);

    gm_fw_memset(0u, 0x28u, resp);
    RAM_U32(GM1_USB_CSW_TAG) = RAM_U32(GM1_USB_CBW_TAG);
    RAM_U8(GM1_USB_CSW_STATUS) = 0u;
    RAM_U32(GM1_USB_CSW_RESIDUE) = 0u;

    if (cbw_len == 0u) {
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        return 0u;
    }

    if ((RAM_U8(GM1_USB_CBW_FLAGS) & 0x80u) != 0x80u) {
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        gm_usb_bot_drain_ep1_rx(1u, cbw_len);
        return 0u;
    }

    u8 page_code = RAM_U8(GM1_USB_CBW_CDB_BASE + 2u) & 0x3fu;
    u8 mode_data_len;
    if (page_code == 0x3fu) {
        resp[4] = 0x08u;
        mode_data_len = 0x23u;
    } else if (page_code == 0x08u) {
        resp[4] = 0x08u;
        resp[5] = 0x12u;
        mode_data_len = (u8)(resp[5] + 5u);
    } else if (page_code == 0x1cu) {
        resp[4] = 0x1cu;
        mode_data_len = (u8)(resp[5] + 5u);
    } else {
        RAM_U8(GM1_USB_CSW_STATUS) = 1u;
        RAM_U32(GM1_USB_CSW_RESIDUE) =
            gm_fw_abs_s32((s32)(cbw_len - RAM_U32(GM1_USB_TX_LEN)));
        gm_usb_scsi_set_sense(2u);
        RAM_U32(GM1_USB_TX_LEN) = 0u;
        return 0u;
    }
    resp[0] = mode_data_len;

    u32 tx_len = cbw_len & 0xffffu;
    if (tx_len > (u32)mode_data_len + 1u) {
        tx_len = (u32)mode_data_len + 1u;
    }
    RAM_U32(GM1_USB_TX_LEN) = tx_len;
    for (u32 i = 0u; i < tx_len; i++) {
        tx_buf[i] = resp[i];
    }
    RAM_U32(GM1_USB_TX_OFFSET) = 0u;

    if (tx_len < cbw_len) {
        RAM_U8(GM1_USB_CSW_STATUS) = 0u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
    } else if (cbw_len < tx_len) {
        RAM_U8(GM1_USB_CSW_STATUS) = 2u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = gm_fw_abs_s32((s32)(cbw_len - tx_len));
        gm_usb_scsi_set_sense(2u);
        RAM_U32(GM1_USB_TX_LEN) = 0u;
        return 0u;
    }
    gm_usb_scsi_set_sense(0u);
    return 1u;
}

/* @refactored GM1S:0x4035a9f3 GM1:0x40365d5b */
u32 gm_usb_scsi_cmd_verify_or_sync(void) {
    u32 cbw_len = RAM_U32(GM1_USB_CBW_DATA_LEN);
    u32 finish_action = 0u;

    RAM_U32(GM1_USB_CSW_TAG) = RAM_U32(GM1_USB_CBW_TAG);
    RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
    RAM_U8(GM1_USB_CSW_STATUS) = 0u;

    if (cbw_len == 0u) {
        gm_usb_scsi_set_sense(0u);
    } else {
        RAM_U8(GM1_USB_CSW_STATUS) = 1u;
        gm_usb_scsi_set_sense(1u);
        if ((RAM_U8(GM1_USB_CBW_FLAGS) & 0x80u) == 0x80u ||
            (gm_usb_bot_drain_ep1_rx(1u, cbw_len) & 0xffu) == 1u) {
            finish_action = 2u;
        }
    }
    gm_usb_bot_finish_csw(finish_action);
    return 1u;
}

/* @refactored GM1S:0x4035aa94 GM1:0x40365dfc */
u32 gm_usb_scsi_cmd_noop_zero_len(void) {
    u32 cbw_len = RAM_U32(GM1_USB_CBW_DATA_LEN);

    RAM_U32(GM1_USB_CSW_TAG) = RAM_U32(GM1_USB_CBW_TAG);
    if (cbw_len == 0u) {
        RAM_U8(GM1_USB_CSW_STATUS) = 0u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(0u);
        gm_usb_bot_finish_csw(0u);
    } else {
        RAM_U8(GM1_USB_CSW_STATUS) = 1u;
        RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
        gm_usb_scsi_set_sense(2u);
        u32 drain = gm_usb_bot_drain_ep1_rx(1u, cbw_len);
        gm_usb_bot_finish_csw(((drain & 0xffu) == 1u) ? 2u : 0u);
    }
    return 0u;
}

/* @refactored GM1S:0x4035ab47 GM1:0x40365eaf */
u32 gm_usb_scsi_cmd_start_stop_unit(void) {
    u32 cbw_len = RAM_U32(GM1_USB_CBW_DATA_LEN);

    RAM_U32(GM1_USB_CSW_TAG) = RAM_U32(GM1_USB_CBW_TAG);
    RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
    RAM_U8(GM1_USB_CSW_STATUS) = 0u;

    if (cbw_len != 0u) {
        RAM_U8(GM1_USB_CSW_STATUS) = 1u;
        gm_usb_scsi_set_sense(2u);
        if ((RAM_U8(GM1_USB_CBW_FLAGS) & 0x80u) == 0x80u) {
            gm_usb_bot_finish_csw(2u);
        } else {
            u32 drain = gm_usb_bot_drain_ep1_rx(1u, cbw_len);
            gm_usb_bot_finish_csw(((drain & 0xffu) == 1u) ? 2u : 0u);
        }
        return 0u;
    }

    u8 flags = RAM_U8(GM1_USB_CBW_CDB_BASE + 4u) & 0x0fu;
    if (flags == 2u) {
        gm_usb_scsi_fill_sense_or_media(4u, PTR32(GM1_USB_TX_BUF));
    } else if (flags == 3u &&
               RAM_S16(GM1_USB_MEDIA_STATE) == 4 &&
               RAM_S16(GM1_USB_MEDIA_LOAD_READY) == 3) {
        RAM_S16(GM1_USB_MEDIA_STATE) = 2;
    }
    gm_usb_scsi_set_sense(0u);
    gm_usb_bot_finish_csw(0u);
    return 1u;
}

/* @refactored GM1S:0x4035abfd GM1:0x40365f65 */
u32 gm_usb_scsi_cmd_prevent_allow_removal(void) {
    u32 cbw_len = RAM_U32(GM1_USB_CBW_DATA_LEN);

    RAM_U32(GM1_USB_CSW_TAG) = RAM_U32(GM1_USB_CBW_TAG);
    RAM_U32(GM1_USB_CSW_RESIDUE) = cbw_len;
    RAM_U8(GM1_USB_CSW_STATUS) = 0u;

    if (cbw_len != 0u) {
        RAM_U8(GM1_USB_CSW_STATUS) = 1u;
        gm_usb_scsi_set_sense(2u);
        if ((RAM_U8(GM1_USB_CBW_FLAGS) & 0x80u) != 0x80u) {
            u32 drain = gm_usb_bot_drain_ep1_rx(1u, cbw_len);
            gm_usb_bot_finish_csw(((drain & 0xffu) == 1u) ? 2u : 0u);
            return 0u;
        }
        gm_usb_bot_finish_csw(2u);
        return 0u;
    }

    u32 sense_code = 1u;
    if ((RAM_U8(GM1_USB_CBW_CDB_BASE) & 0x1eu) == 0x1eu) {
        if (RAM_S8(GM1_USB_CBW_CDB_BASE + 2u) == 0 &&
            RAM_S8(GM1_USB_CBW_CDB_BASE + 3u) == 0) {
            if (RAM_S8(GM1_USB_CBW_CDB_BASE + 4u) == 0) {
                RAM_U16(GM1_USB_PREVENT_STATE) &= 0x00f0u;
                RAM_U16(GM1_USB_REMOVAL_LOCK_STATUS) = 4u;
                gm_usb_scsi_set_sense(0u);
                gm_usb_bot_finish_csw(0u);
                return 1u;
            }
            RAM_U16(GM1_USB_REMOVAL_LOCK_STATUS) = 0x11u;
            u16 hi_nibble = RAM_U16(GM1_USB_PREVENT_STATE) & 0x00f0u;
            RAM_U16(GM1_USB_PREVENT_STATE) = (hi_nibble == 0x10u) ? 0x11u : 0x80u;
        } else {
            sense_code = 3u;
        }
    }

    RAM_U8(GM1_USB_CSW_STATUS) = 1u;
    gm_usb_scsi_set_sense(sense_code);
    gm_usb_bot_finish_csw(0u);
    return 0u;
}

/* @refactored GM1S:0x4035b793 GM1:0x40366afb */
u32 gm_usb_bot_send_status_csw(u32 status, void *csw_buf) {
    u32 built = gm_usb_csw_build(RAM_U32(GM1_USB_CBW_TAG), 0u, csw_buf, status & 0xffu);
    gm_usb_csw_send(built, csw_buf);
    RAM_U16(GM1_USB_IO_STATE) = 0u;
    return 0u;
}

/* ========================================================================== */
/* Section 5: Bank Metadata, Class-1/2/3 USBMNT Packager, & E5 Dispatchers    */
/* ========================================================================== */

u32 gm_usb_service_reject_unsupported(u8 *frame);

/* @refactored GM1:0x4036cac2 */
u32 gm_usb_bank_id_convert(u32 bank_id, u32 to_internal) {
    u32 id = bank_id & 0xffu;

    if ((to_internal & 0xffu) == 0u) {
        if (id == 0u) {
            return 0x10u;
        }
        if (id == 1u) {
            return 0x11u;
        }
        if (id == 2u) {
            return 0x20u;
        }
        if (id == 4u) {
            return 0x30u;
        }
    } else {
        if (id == 0x10u) {
            return 0u;
        }
        if (id == 0x11u) {
            return 1u;
        }
        if (id == 0x20u) {
            return 2u;
        }
        if (id == 0x30u) {
            return 4u;
        }
    }
    return 0xffu;
}

/* @refactored GM1:0x4036ca92 */
u32 gm_usb_bank_query_size(u32 wire_bank_id, u32 in_words) {
    u32 internal_id = gm_usb_bank_id_convert(wire_bank_id & 0xffu, 1u) & 0xffu;
    u32 size = 0u;

    if (internal_id != 0xffu) {
        gm_fw_bank_query_bytes(internal_id, &size);
        if ((in_words & 0xffu) != 0u) {
            size >>= 1;
        }
    }
    return size;
}

/* @refactored GM1:0x4036c228 */
u32 gm_usb_prepare_class_msg(u8 *frame) {
    void *msg_raw = NULL;
    u32 alloc_rc = gm_fw_pool_alloc(4u, &msg_raw, 0u);
    if (alloc_rc != 0u) {
        if (alloc_rc == 0xffffffceu) {
            gm_fw_pool_free(4u, PTR32(RAM_U32(GM1_USB_PENDING_MSG_PTR)));
        }
        alloc_rc = gm_fw_pool_alloc(4u, &msg_raw, 0u);
        if (alloc_rc != 0u) {
            return gm_usb_reply_ack(5u, frame);
        }
    } else {
        RAM_U32(GM1_USB_PENDING_MSG_PTR) = (u32)(uintptr_t)msg_raw;
    }

    lumix_usbmnt_msg_t *msg = (lumix_usbmnt_msg_t *)(uintptr_t)RAM_U32(GM1_USB_PENDING_MSG_PTR);
    gm_fw_memset(0u, 0xf8u, msg);
    gm_fw_strcpy(msg->tag, (const char *)(uintptr_t)GM1_ROM_USBMNT_TAG_STR);

    u8 opcode = frame[3];
    msg->opcode = opcode;
    if (opcode == 0xb0u) {
        msg->msg_class = 2u;
        RAM_U32(GM1_USB_WORK_EVENT) = RAM_U32(GM1_USB_CLASS12_WORK_EVENT);
        RAM_U16(GM1_USB_PREV_PHASE) = RAM_U16(GM1_USB_PHASE);
        RAM_U16(GM1_USB_PHASE) = 6u;
    } else if (opcode == 0xb2u) {
        msg->msg_class = 1u;
        RAM_U32(GM1_USB_WORK_EVENT) = RAM_U32(GM1_USB_CLASS12_WORK_EVENT);
        RAM_U16(GM1_USB_PREV_PHASE) = RAM_U16(GM1_USB_PHASE);
        RAM_U16(GM1_USB_PHASE) = 6u;
    } else if (opcode == 0xc2u) {
        msg->msg_class = 3u;
        RAM_U32(GM1_USB_WORK_EVENT) = 0x1b40eu;
        RAM_U16(GM1_USB_PREV_PHASE) = RAM_U16(GM1_USB_PHASE);
        RAM_U16(GM1_USB_PHASE) = 0x11u;
    } else {
        gm_fw_pool_free(4u, msg);
        return gm_usb_service_reject_unsupported(frame);
    }

    u16 payload_len = 0u;
    bool valid = true;

    if (opcode == 0xc2u) {
        payload_len = 0x1eu;
    } else {
        u8 sub_cmd = frame[4];
        u8 group_id = frame[5];

        switch (group_id) {
        case 1u:
            if (sub_cmd == 1u) {
                payload_len = 0x0cu;
            } else if (sub_cmd == 2u) {
                payload_len = 0u;
            } else if (sub_cmd == 3u) {
                payload_len = 1u;
            } else if (sub_cmd == 4u) {
                payload_len = 2u;
            } else {
                valid = false;
            }
            break;
        case 2u:
            if (sub_cmd >= 1u && sub_cmd <= 7u) {
                payload_len = 2u;
            } else if (sub_cmd == 8u) {
                payload_len = 4u;
            } else {
                valid = false;
            }
            break;
        case 3u:
            if (sub_cmd == 1u) {
                payload_len = 2u;
            } else if (sub_cmd == 2u) {
                payload_len = 0x1au;
            } else {
                valid = false;
            }
            break;
        case 4u:
            if (sub_cmd == 1u || sub_cmd == 2u) {
                payload_len = 2u;
            } else {
                valid = false;
            }
            break;
        case 5u:
            if (sub_cmd == 1u || sub_cmd == 2u || sub_cmd == 5u) {
                payload_len = 2u;
            } else {
                valid = false;
            }
            break;
        case 6u:
            if (sub_cmd >= 1u && sub_cmd <= 6u) {
                payload_len = 0u;
            } else if (sub_cmd >= 7u && sub_cmd <= 9u) {
                payload_len = 1u;
            } else {
                valid = false;
            }
            break;
        case 7u:
            if ((sub_cmd >= 1u && sub_cmd <= 6u) || sub_cmd == 11u) {
                payload_len = 0u;
            } else if (sub_cmd >= 7u && sub_cmd <= 10u) {
                payload_len = 1u;
            } else {
                valid = false;
            }
            break;
        case 8u:
            switch (sub_cmd) {
            case 1u:
            case 11u:
                payload_len = 3u;
                break;
            case 2u: case 3u: case 4u: case 5u:
            case 7u: case 8u: case 9u: case 12u: case 13u:
                payload_len = 1u;
                break;
            case 6u:
                payload_len = 5u;
                break;
            case 10u:
                payload_len = 7u;
                break;
            default:
                valid = false;
                break;
            }
            break;
        case 9u:
            switch (sub_cmd) {
            case 1u: case 6u:
                payload_len = 0u;
                break;
            case 2u: case 3u: case 4u: case 5u: case 7u:
            case 8u: case 9u: case 12u: case 13u: case 14u:
                payload_len = 3u;
                break;
            case 10u: case 11u: case 0x1au:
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
            case 0x14u:
                payload_len = 6u;
                break;
            case 0x18u:
                payload_len = 7u;
                break;
            case 0x19u:
                payload_len = 0x0cu;
                break;
            case 0x13u: case 0x15u: case 0x16u: case 0x17u: case 0x20u:
                payload_len = 5u;
                break;
            default:
                valid = false;
                break;
            }
            break;
        case 10u:
            if (sub_cmd == 1u) {
                payload_len = 0u;
            } else if (sub_cmd == 2u || sub_cmd == 3u) {
                payload_len = 1u;
            } else if (sub_cmd == 4u) {
                payload_len = 3u;
            } else {
                valid = false;
            }
            break;
        default:
            valid = false;
            break;
        }
    }

    if (!valid) {
        gm_fw_pool_free(4u, msg);
        return gm_usb_service_reject_unsupported(frame);
    }

    msg->payload_len = payload_len;
    msg->req_data[0] = frame[4];
    msg->req_data[1] = frame[5];
    for (u32 i = 0u; i < (u32)payload_len; i++) {
        msg->req_data[2u + i] = frame[6u + i];
    }

    RAM_U16(GM1_USB_IO_STATE) = 4u;
    RAM_U16(GM1_USB_MSG_PENDING) = 1u;
    return 4u;
}

/* @refactored GM1:0x4036c18f GM1:0x4036c197 */
u32 gm_usb_service_b0_b2_dispatch(u8 *frame) {
    return gm_usb_prepare_class_msg(frame);
}

/* @refactored GM1:0x4036c68f */
u32 gm_usb_service_c0_c2_dispatch(u8 *frame) {
    u8 sub_cmd = frame[4];
    u8 group_id = frame[5];

    if (group_id == 0u || group_id > 0x0eu) {
        u8 err_payload[3] = { sub_cmd, group_id, 5u };
        return gm_usb_reply_build(5u, 0u, U8_PTR(GM1_USB_TX_BUF),
                                  err_payload, (u32)frame[3], 3u);
    }
    if (group_id == 0x0eu) {
        return gm_usb_prepare_class3_extended((u32)sub_cmd, frame);
    }
    return gm_usb_prepare_class_msg(frame);
}

/* @refactored GM1:0x4036ba37 */
u32 gm_usb_e5_3e_dispatch(const u8 *frame) {
    RAM_U32(GM1_USB_TX_OFFSET) = 0u;
    RAM_U32(GM1_USB_TX_LEN) = 0u;

    u32 sub_op = (u32)frame[3];
    if (sub_op > 0x0fu && sub_op < 0x54u) {
        u32 key = sub_op - 0x0fu;
        u32 target = gm_usb_hash_lookup(GM1_ROM_E5_3E_HASH_TABLE, 0x0fu, key);
        if (target != 0u) {
            gm_usb_e5_3e_fn_t handler = (gm_usb_e5_3e_fn_t)(uintptr_t)target;
            return handler(key, frame[8], frame, target, 0u);
        }
    }
    return 0u;
}

/* @refactored GM1:0x4036bbe8 */
u32 gm_usb_e5_3d_dispatch(const u8 *frame) {
    RAM_U16(GM1_USB_E5_3D_SNAPSHOT) = RAM_U16(GM1_SETTINGS_LOCKED_WORD);
    RAM_U32(GM1_USB_TX_LEN) = 0u;
    RAM_U32(GM1_USB_TX_OFFSET) = 0u;

    u32 sub_op = (u32)frame[3];
    if (sub_op > 0x0fu && sub_op < 0x54u) {
        u32 key = sub_op - 0x0fu;
        u32 target = gm_usb_hash_lookup(GM1_ROM_E5_3D_HASH_TABLE, 0x0fu, key);
        if (target != 0u) {
            gm_usb_e5_3d_fn_t handler = (gm_usb_e5_3d_fn_t)(uintptr_t)target;
            return handler(key, key, target, GM1_ROM_E5_3D_HASH_TABLE, 0u);
        }
    }
    return 0u;
}

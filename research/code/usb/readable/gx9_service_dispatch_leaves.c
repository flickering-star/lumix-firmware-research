/* Refactored readable C11 module: Panasonic Lumix GX9 (DC-GX7MK3) 1.4 ARM/Thumb
 * USB Service Dispatcher, Direct Service Handlers, USBMNT Message Constructors,
 * Persistence Helpers, and Cross-Image RTOS/Storage/Audio Veneers.
 *
 * Covers 92 GX9 ARM/Thumb functions across program.plaintext.bin (0x03e80000),
 * postboot1.plaintext.bin (0x047f0000), and postboot5.plaintext.bin (0x053b0000):
 *   - Settings validation, checksum update, bank persistence & raw NAND helpers
 *   - Cross-image postboot1/postboot5 veneers (RTOS sem/mbx/mpf, NAND, audio
 *     test controls, cache maintenance, memory primitives, external queries)
 *   - Postboot5 USB frame header/padding/checksum/reply builders & bank helpers
 *   - Queued USBMNT message constructors (Class 0/1/2/3, op 02/10/28/2b/71/72/
 *     77/78/b0/b2/b4/c0/c2)
 *   - Direct USB service opcode handlers (memory, MMIO, shadow/stored settings,
 *     metadata, preserve ranges, NAND bad-block scan, audio controls, flags)
 *   - Master 256-opcode GX9 service frame dispatcher (0x053fbd16)
 *
 * Descriptive protocol-analysis C11 only; not rebuildable camera firmware.
 */
#include "lumix_usb_common.h"

/* ========================================================================== */
/* Section 1: GX9 Hardware, Flash/Settings Bank, and RAM State Definitions    */
/* ========================================================================== */

/* Settings / adjustment RAM shadow banks (program.plaintext.bin BSS/RAM) */
#define GX9_SETTINGS_BANK0_BASE         0x03ea0000u
#define GX9_SETTINGS_STAGING_1K         0x03ea1900u
#define GX9_SETTINGS_SVC94_SEL4_ADDR    0x03ea2800u
#define GX9_SETTINGS_CRC_BLOCK_BASE     0x03ea4000u
#define GX9_SETTINGS_SVC_A2_BASE        0x03ea9000u
#define GX9_SETTINGS_SVC77_FLAG_ADDR    0x03eab820u
#define GX9_SETTINGS_SVC71_FLAG_ADDR    0x03eab822u
#define GX9_SETTINGS_CLASS2_FLAG_ADDR   0x03eab824u
#define GX9_SETTINGS_HDR_BASE           0x03eb5c16u
#define GX9_SETTINGS_SVC72_FLAG_ADDR    0x03eb5c22u
#define GX9_SETTINGS_PROTECTED_WORD     0x03eb5c28u
#define GX9_SETTINGS_BANK2_BASE         0x03ee0000u
#define GX9_SETTINGS_SVC94_WORD9_BASE   0x03eea000u
#define GX9_SETTINGS_SVC94_ADJ_BASE     0x03ef8800u
#define GX9_SETTINGS_BANK3_BASE         0x03f00000u
#define GX9_AUDIO_TEST_CFG_BASE         0x03f1ae60u
#define GX9_SETTINGS_8K_MODE_FLAG       0x03f1c404u
#define GX9_SETTINGS_BANK6_BASE         0x03f20000u
#define GX9_ROM_VERSION_WORDS_ADDR      0x03f60002u
#define GX9_ROM_FLAG_BYTE_ADDR          0x03f60011u

/* Stored NAND / flash bank addresses */
#define GX9_NAND_BANK0_ADDR             0x40da0000u
#define GX9_NAND_BANK1_ADDR             0x40dc0000u
#define GX9_NAND_BANK2_ADDR             0x40de0000u
#define GX9_NAND_BANK3_ADDR             0x40e00000u
#define GX9_NAND_BANK6_ADDR             0x40e20000u
#define GX9_NAND_BANK0_REL_OFF          0x3cf00000u
#define GX9_NAND_BANK1_REL_OFF          0x3cf20000u

/* Direct memory and MMIO windows */
#define GX9_SCALED_RAM_BASE             0x10000000u
#define GX9_SCALED_ROM_BASE             0x40000000u
#define GX9_MMIO_WINDOW_BASE            0x9c000000u

/* Large transfer / preserve-range / NAND scan staging buffers */
#define GX9_USB_8K_STAGING_BUF          0x193d6800u
#define GX9_USB_SVC8E_SCAN_BUF          0x1942d400u

/* Postboot5 USB service runtime contexts & buffers */
#define GX9_USB_SVC_CTX_BASE            0x089b86d0u
#define GX9_USB_STORAGE_METRICS_BASE    0x08aa7570u
#define GX9_USB_PHASE_BLOCK_BASE        0x08aa7b68u
#define GX9_USB_GLOBAL_FRAME_BUF        0x08aa7c08u /* 0x08aa7b68 + 0xa0 */
#define GX9_USB_SVC78_DATA_BASE         0x08aa81f0u /* 0x08aa7b68 + 0x688 */
#define GX9_USB_SVC15_ENV_BUF           0x08aa8238u

/* Shared system mode / service control flag block */
#define GX9_SYS_MODE_BLOCK_BASE         0x06126b28u

/* Program-image settings / RTOS / driver globals */
#define GX9_SETTINGS_MARKER_TABLE_ADDR  0x04554ad0u
#define GX9_SETTINGS_SEM_ID_ADDR        0x0458fc00u
#define GX9_SETTINGS_WRITER_STATE_ADDR  0x05ec67bcu
#define GX9_SETTINGS_POST_CB_ADDR       0x0424a1c9u
#define GX9_SETTINGS_CB_CTX_PTR_ADDR    0x05eca694u
#define GX9_POST_COMMIT_SYNC_BUF        0x089cc990u
#define GX9_POST_COMMIT_SYNC_TAG        0x053b7cebu
#define GX9_POST_COMMIT_SYNC_FN         0x053b7ce5u

#define GX9_RTOS_SEM_MAX_ID_ADDR        0x05ecab48u
#define GX9_RTOS_MBX_MAX_ID_ADDR        0x05ecab50u
#define GX9_RTOS_MPF_MAX_ID_ADDR        0x05ecab58u
#define GX9_RTOS_SEM_TABLE_BASE         0x0621250cu
#define GX9_RTOS_MBX_TABLE_BASE         0x06214f54u
#define GX9_RTOS_MPF_TABLE_BASE         0x06216e44u
#define GX9_RTOS_DISPATCH_LOCK_ADDR     0x05ed1be0u
#define GX9_RTOS_SCHED_FLAG_A_ADDR      0x05ed1c1cu
#define GX9_RTOS_SCHED_FLAG_B_ADDR      0x05ed1c20u
#define GX9_RTOS_WAIT_TIMEOUT_CB_ADDR   0x041ba12du

#define GX9_NAND_INITED_FLAG_ADDR       0x05ecc118u
#define GX9_NAND_CMD_BLOCK_ADDR         0x0614ee0cu
#define GX9_NAND_MAX_OFFSET             0x070c0000u
#define GX9_NAND_MAX_END_ADDR           0x470c0000u
#define GX9_NAND_SECTOR_BOUNCE_BUF      0x0628fd84u
#define GX9_NAND_META_PAGE_BUF          0x0628f544u

#define GX9_SVC4B_STATE_BASE            0x05ecc6f0u
#define GX9_SVC92_NEST_TABLE_BASE       0x0617fc14u

/* USB maintenance event constants & pool/mailbox IDs */
#define GX9_USBMNT_POOL_ID              0x28u
#define GX9_USBMNT_MSG_SIZE             0xf8u
#define GX9_USB_SVC15_EVENT_ID          0x0006b00fu
#define GX9_USB_CLASS3_B4_EVENT_ID      0x0002c410u
#define GX9_USB_CLASS3_C0C2_EVENT_ID    0x0002c411u
#define GX9_PERSISTENCE_ERR_BASE        0x80000001u
#define GX9_PERSISTENCE_ERR_IO          0x80000008u

/* RTOS error codes */
#define GX9_E_OK                        0u
#define GX9_E_ID                        0xffffffeeu /* -18 */
#define GX9_E_PAR                       0xffffffefu /* -17 */
#define GX9_E_CTX                       0xffffffe7u /* -25 */
#define GX9_E_NOEXS                     0xffffffd6u /* -42 */
#define GX9_E_TMOUT                     0xffffffceu /* -50 */

/* ========================================================================== */
/* Local Structure Layouts & Callback Typedefs                                */
/* ========================================================================== */

typedef struct {
    u16 word_index;
    s16 expected_value;
} gx9_settings_marker_t;

typedef struct {
    u32 attr;           /* +0x00: 0=FIFO, nonzero=priority */
    u32 pad04;          /* +0x04 */
    u32 max_count;      /* +0x08 */
    u32 count;          /* +0x0c */
    u32 wait_head;      /* +0x10 */
} gx9_rtos_sem_cb_t;

typedef struct {
    u32 attr;           /* +0x00: 0=FIFO, nonzero=priority */
    u32 capacity;       /* +0x04 */
    u32 pad08;          /* +0x08 */
    u32 ring_base;      /* +0x0c */
    u32 write_idx;      /* +0x10 */
    u32 read_idx;       /* +0x14 */
    u32 queued_count;   /* +0x18 */
    u32 rx_wait_head;   /* +0x1c */
    u32 tx_wait_head;   /* +0x20 */
} gx9_rtos_mbx_cb_t;

typedef struct {
    u32 mode;           /* +0x00: 1 or 2 */
    u32 reserved04;     /* +0x04 */
    u32 param08;        /* +0x08 */
    u32 channel_mode;   /* +0x0c: 3 */
    u32 reserved10;     /* +0x10 */
    u32 reserved14;     /* +0x14 */
    u32 flag18;         /* +0x18 */
    u32 flag1c;         /* +0x1c */
    u32 cfg_sel;        /* +0x20 */
    u32 flag24;         /* +0x24 */
} gx9_audio_mic_cfg_t;

typedef u32 (*gx9_post_commit_cb_t)(u32 arg0, u32 ctx_fc, u32 ctx_100);
typedef u32 (*gx9_sync_commit_fn_t)(u32 zero, void *buf, u32 size);

/* ========================================================================== */
/* External Firmware, RTOS, Storage, and Audio Callee Declarations            */
/* ========================================================================== */

/* RTOS kernel & scheduler primitives */
extern u32  gx9_rtos_in_isr(void);                                              /* 0x04326434 */
extern u32  gx9_rtos_irq_lock(void);                                            /* 0x04326460 */
extern void gx9_rtos_irq_unlock(u32 saved_state);                               /* 0x041b1c2c */
extern void gx9_rtos_sched_check(void);                                         /* 0x04326724 */
extern u32  gx9_rtos_current_tcb(void);                                         /* 0x041ba0ea */
extern void gx9_rtos_waitq_insert_prio(void *queue_head, void *wait_node);      /* 0x0405f0f4 */
extern void gx9_rtos_task_block(u32 tcb_addr);                                  /* 0x04074dd8 */
extern void gx9_rtos_task_wake(u32 tcb_addr);                                   /* 0x042262c4 */
extern u32  gx9_rtos_sem_sig(s32 sem_id);                                       /* 0x041b4c70 */
extern s32  gx9_rtos_mpf_alloc_raw(u32 pool_cb, u32 *out_blk, u32 timeout);     /* 0x03fc2cac */
extern void gx9_rtos_mpf_free_raw(void *blk);                                   /* 0x03fb9c4c */
extern u32  gx9_cpu_read_cpsr(void);                                            /* MRS APSR/CPSR */
extern void gx9_cpu_irq_disable(void);                                          /* CPSID I */
extern void gx9_cpu_irq_enable(void);                                           /* CPSIE I */

/* Settings, NAND / raw storage, and persistence drivers */
extern u32  gx9_fw_settings_crc_calc(u32 arg);                                  /* 0x0403aa6a */
extern s32  gx9_fw_nand_bank_write(u32 ram_addr, u32 nand_addr, u32 size);      /* 0x041ffdba */
extern s32  gx9_fw_raw_read_part0(u32 start, u32 count, u32 dst);               /* 0x041ffa26 */
extern s32  gx9_fw_raw_read_part1(u32 start, u32 count, u32 dst);               /* 0x041ff9de */
extern s32  gx9_fw_raw_program_part0(u32 start, u32 count, u32 src);            /* 0x041ffaa8 */
extern s32  gx9_fw_raw_program_part1(u32 start, u32 count, u32 src);            /* 0x041ffa02 */
extern s32  gx9_fw_raw_erase_part0(u32 start, u32 count);                       /* 0x041ffbc4 */
extern s32  gx9_fw_raw_erase_part1(u32 start, u32 count);                       /* 0x041ffb16 */
extern void gx9_fw_nand_low_init(void);                                         /* 0x041ff876 */
extern void gx9_fw_nand_low_gate(u32 enable);                                   /* 0x041ff868 */
extern s32  gx9_fw_nand_low_read_sectors(u32 sector, u32 count, u32 dst);       /* 0x041ff894 */
extern u32  gx9_fw_nand_low_exec(void);                                         /* 0x03fb4154 */
extern u32  gx9_fw_post_commit_get_a(u32 arg);                                  /* 0x048b0228 */
extern u32  gx9_fw_post_commit_get_b(void);                                     /* 0x048b022c */
extern void gx9_fw_post_commit_step1(u32 zero, u32 b, u32 a);                   /* 0x053b7c8a */
extern void gx9_fw_post_commit_step2(u32 zero, const void *tag);                /* 0x053b7cf0 */

/* Cache, external query, svc4b, and audio test drivers */
extern void gx9_fw_svc4b_notify(u32 code);                                      /* 0x0420d9a2 */
extern u32  gx9_fw_cache_pre_op(void);                                          /* 0x0421aeee */
extern void gx9_fw_cache_clean_hw(u32 flags);                                   /* 0x0421af16 */
extern u32  gx9_fw_svc92_slot_index(void);                                      /* 0x0417e3ac */
extern void gx9_fw_svc92_lock_enter(u32 ch, u32 *saved_cpsr);                   /* 0x0412ba70 */
extern void gx9_fw_svc92_prepare(void);                                         /* 0x0412bb82 */
extern s32  gx9_fw_svc92_read_reg(u32 selector, u8 *out_byte);                  /* 0x0412baaa */
extern void gx9_fw_svc92_lock_exit(u32 ch, u32 *saved_cpsr);                    /* 0x0412ccf6 */
extern u32  gx9_fw_audio_play_state_get(void);                                  /* 0x04073c3c */
extern void gx9_fw_audio_play_hw_stop(void);                                    /* 0x0407c56e */
extern u32  gx9_fw_audio_state_set(u32 mode);                                   /* 0x04073c4e */
extern u32  gx9_fw_audio_play_start_impl(u32 a, u32 b, u32 c, u32 d,
                                         u32 e, u32 f);                         /* 0x041d9c80 */
extern u32  gx9_fw_audio_mic_state_get(void);                                   /* 0x04073d46 */
extern void gx9_fw_audio_mic_hw_stop(void);                                     /* 0x0407c618 */
extern void gx9_fw_audio_mic_extra_stop(void);                                  /* 0x0407e398 */
extern u32  gx9_fw_audio_mic_mode_set(u32 mode);                                /* 0x04073d4c */
extern u32  gx9_fw_audio_log_notify(u32 level, const void *tag);                /* 0x04080890 */
extern void gx9_fw_audio_mic_cfg_load(u32 id, u8 *aux_buf);                     /* 0x041d9b4c */
extern void gx9_fw_audio_mic_cfg_apply(u32 id, u8 *aux_buf);                    /* 0x041da21c */
extern void gx9_fw_audio_mic_hw_open(gx9_audio_mic_cfg_t *cfg);                 /* 0x0407e202 */
extern void gx9_fw_audio_mic_hw_setup(gx9_audio_mic_cfg_t *cfg);                /* 0x0407e29e */
extern u32  gx9_fw_audio_mic_channel_sel(u32 flag);                             /* 0x04077e7a */
extern void gx9_fw_audio_mic_stream_cfg(u32 ch, u32 p1, u32 p2, u32 p3,
                                        u32 p4, u32 p5, u32 mode, u32 p7);      /* 0x0407c590 */
extern u32  gx9_fw_audio_mic_hw_start(u32 *status_quad);                        /* 0x0407e352 */

/* ========================================================================== */
/* Forward Declarations Within This Module                                    */
/* ========================================================================== */

u32  gx9_usb_settings_invoke_post_commit_cb(u32 arg0, gx9_post_commit_cb_t callback);
u32  gx9_usb_persistence_bank_commit(u32 bank_id);
u32  gx9_usb_veneer_persistence_bank_size(u32 bank_id, u32 *out_size);
u32  gx9_usb_veneer_settings_post_commit_sync(u32 arg);
u32  gx9_usb_veneer_svc4b_param_access(u32 value, u32 write_flag);
u32  gx9_usb_veneer_cache_maint(u32 flags);
u32  gx9_usb_veneer_nand_scan_bad_blocks(void *scan_buf, s16 *out_good, s16 *out_bad);
u32  gx9_usb_veneer_nand_read_bank(u32 nand_addr, void *dst, u32 len);
u32  gx9_usb_veneer_mbx_post_envelope(s32 mbx_id, void *env_buf, u32 tag,
                                      u32 sender, u32 event_id, u32 flags, u32 payload);
u32  gx9_usb_veneer_mpf_get_block(s32 pool_id, void **out_ptr);
u32  gx9_usb_veneer_audio_test_play_stop(void);
u32  gx9_usb_veneer_audio_test_play_start(void);
u32  gx9_usb_veneer_audio_test_mic_stop(void);
u32  gx9_usb_veneer_audio_test_mic_start(u32 mode);
u32  gx9_usb_veneer_mpf_release_block(s32 pool_id, void *blk);
void gx9_usb_veneer_memzero_aligned(void *dst, u32 len);
char *gx9_usb_veneer_strcpy(char *dst, const char *src);
s32  gx9_usb_veneer_svc92_ext_query(u32 selector, u8 *out_byte);
void gx9_usb_veneer_bzero_neon(void *dst, u32 len);
void gx9_usb_veneer_memcpy_arm(void *dst, const void *src, u32 len);
u32  gx9_usb_frame_checksum(u8 *frame, u32 csum_idx, u32 byte_count, u32 write_mode);
u32  gx9_usb_frame_zero_pad(u8 *frame, u32 payload_len, u32 end_idx);
u8  *gx9_usb_frame_write_header(u8 *frame, u8 frame_class, u8 seq, u8 opcode, u32 term_idx);
u32  gx9_usb_reply_build(u8 *frame, u32 frame_class, u32 seq, u32 opcode,
                         u32 payload_len, const void *payload);
u32  gx9_usb_reply_ack(u8 *frame, u8 status);
u32  gx9_usb_reply_unsupported(u8 *frame);
u32  gx9_usb_service_generic_prepare(u8 *frame);
u32  gx9_usb_bank_id_translate(u32 code, u32 to_internal);
u32  gx9_usb_bank_size_query(u32 area_code, u32 in_halfwords);
u32  gx9_usb_service_c0c2_kind0e_prepare(u8 *frame);
u32  gx9_usb_service_b0_b2_c2_prepare(u8 *frame);

/* Helper: unlink a TCB wait node from its circular wait queue */
static void gx9_rtos_waitq_unlink(u32 tcb_addr) {
    u32 head_ptr_addr = RAM_U32(tcb_addr + 0x120u);
    if (head_ptr_addr == 0u) {
        return;
    }
    u32 node_addr = tcb_addr + 0x118u;
    u32 next_node = RAM_U32(tcb_addr + 0x118u);
    u32 prev_node = RAM_U32(tcb_addr + 0x11cu);
    if (prev_node == node_addr) {
        RAM_U32(head_ptr_addr) = 0u;
    } else {
        RAM_U32(prev_node) = next_node;
        RAM_U32(next_node + 4u) = prev_node;
        if (RAM_U32(head_ptr_addr) == node_addr) {
            RAM_U32(head_ptr_addr) = prev_node;
        }
    }
    RAM_U32(tcb_addr + 0x120u) = 0u;
}

/* Helper: enqueue a TCB wait node onto a FIFO or priority wait queue */
static void gx9_rtos_waitq_enqueue(u32 attr, u32 *queue_head_ptr, u32 tcb_addr) {
    u32 node_addr = tcb_addr + 0x118u;
    if (attr == 0u) {
        u32 cur_head = *queue_head_ptr;
        if (cur_head == 0u) {
            RAM_U32(node_addr) = node_addr;
            RAM_U32(node_addr + 4u) = node_addr;
            *queue_head_ptr = node_addr;
        } else {
            u32 head_next = RAM_U32(cur_head);
            RAM_U32(node_addr) = head_next;
            RAM_U32(node_addr + 4u) = cur_head;
            RAM_U32(head_next + 4u) = node_addr;
            RAM_U32(cur_head) = node_addr;
        }
        RAM_U32(tcb_addr + 0x120u) = (u32)(uintptr_t)queue_head_ptr;
    } else {
        gx9_rtos_waitq_insert_prio(queue_head_ptr, PTR32(node_addr));
    }
}

/* ========================================================================== */
/* Section 2: Settings Validation, Persistence, & RTOS Semaphore Helpers      */
/* ========================================================================== */

/* @refactored GX9:0x040395aa */
u32 gx9_usb_settings_checksum_update(u32 arg) {
    u32 crc = gx9_fw_settings_crc_calc(arg);
    RAM_U32(GX9_SETTINGS_CRC_BLOCK_BASE + 0x1e8u) = crc;
    RAM_U16(GX9_SETTINGS_CRC_BLOCK_BASE + 0x1ecu) = 0xe800u;
    return 0xe800u;
}

/* @refactored GX9:0x041b1da8 */
u32 gx9_usb_rtos_sem_wait(s32 sem_id) {
    if (sem_id < 1 || sem_id > RAM_S32(GX9_RTOS_SEM_MAX_ID_ADDR) || sem_id > 0x7ffe) {
        return GX9_E_ID;
    }
    if (gx9_rtos_in_isr() != 0u) {
        return GX9_E_CTX;
    }

    u32 rc = GX9_E_OK;
    u32 irq_state = gx9_rtos_irq_lock();
    u32 sem_addr = RAM_U32(GX9_RTOS_SEM_TABLE_BASE + (u32)(sem_id - 1) * 4u);
    if (sem_addr == 0u) {
        rc = GX9_E_NOEXS;
    } else {
        gx9_rtos_sem_cb_t *sem = (gx9_rtos_sem_cb_t *)(uintptr_t)sem_addr;
        if (sem->count == 0u) {
            gx9_rtos_sched_check();
            u32 tcb_addr = gx9_rtos_current_tcb();
            if (tcb_addr == 0u ||
                RAM_U32(GX9_RTOS_SCHED_FLAG_B_ADDR) != 0u ||
                RAM_U32(GX9_RTOS_SCHED_FLAG_A_ADDR) != 0u ||
                gx9_rtos_in_isr() != 0u ||
                RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) != 0u) {
                rc = GX9_E_CTX;
            } else {
                gx9_rtos_waitq_enqueue(sem->attr, &sem->wait_head, tcb_addr);
                RAM_U32(tcb_addr + 0xecu) = 4u;
                RAM_U32(tcb_addr + 0x108u) = sem_addr;
                RAM_U32(tcb_addr + 0x100u) = 4u;
                RAM_U32(tcb_addr + 0x104u) = (u32)sem_id;
                RAM_U32(tcb_addr + 0x10cu) = (sem->attr != 0u) ? 1u : 0u;
                RAM_U32(tcb_addr + 0x110u) = 0u;
                RAM_U32(tcb_addr + 0x6cu) = GX9_RTOS_WAIT_TIMEOUT_CB_ADDR;
                RAM_U32(tcb_addr + 0x30u) = 3u;
                RAM_U32(tcb_addr + 0x38u) = 1u;
                RAM_U32(tcb_addr + 0x4cu) = 0xffffffffu;
                RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) = RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) + 1u;
                gx9_rtos_irq_unlock(irq_state);
                gx9_rtos_task_block(tcb_addr);
                irq_state = gx9_rtos_irq_lock();
                rc = RAM_U32(tcb_addr + 0x110u);
            }
        } else {
            sem->count -= 1u;
        }
    }
    gx9_rtos_irq_unlock(irq_state);
    return rc;
}

/* @refactored GX9:0x04225f60 */
u32 gx9_usb_settings_validate_markers(const void *settings_base) {
    const s16 *words = (const s16 *)settings_base;
    const gx9_settings_marker_t *markers =
        (const gx9_settings_marker_t *)(uintptr_t)GX9_SETTINGS_MARKER_TABLE_ADDR;

    for (u32 i = 0u; i < 0xc6u; ++i) {
        if (words[markers[i].word_index] != markers[i].expected_value) {
            return 0u;
        }
    }
    return 1u;
}

/* @refactored GX9:0x04226058 */
u32 gx9_usb_settings_commit_banks_2_3(void) {
    if (gx9_usb_settings_validate_markers(PTR32(GX9_SETTINGS_BANK0_BASE)) == 0u) {
        return 0u;
    }
    gx9_usb_persistence_bank_commit(2u);
    return gx9_usb_persistence_bank_commit(3u);
}

/* @refactored GX9:0x04226076 */
u32 gx9_usb_settings_commit_primary_banks(void) {
    s32 sem_id = RAM_S32(GX9_SETTINGS_SEM_ID_ADDR);
    gx9_usb_rtos_sem_wait(sem_id);

    u8 *writer_state = U8_PTR(GX9_SETTINGS_WRITER_STATE_ADDR);
    FIELD_U32(writer_state, 4u) = 0u;
    gx9_usb_settings_checksum_update(0u);

    if (gx9_usb_settings_validate_markers(PTR32(GX9_SETTINGS_BANK0_BASE)) != 0u) {
        if (RAM_U16(GX9_SETTINGS_HDR_BASE + 0x10u) > 1u) {
            RAM_U16(GX9_SETTINGS_HDR_BASE + 0x10u) = FIELD_U16(writer_state, 2u);
        }
        if (writer_state[0] == 0xaau) {
            gx9_usb_persistence_bank_commit(1u);
            RAM_U16(GX9_SETTINGS_HDR_BASE) = (u16)(~RAM_U16(GX9_SETTINGS_HDR_BASE));
            gx9_usb_persistence_bank_commit(0u);
            RAM_U16(GX9_SETTINGS_HDR_BASE) = (u16)(~RAM_U16(GX9_SETTINGS_HDR_BASE));
        } else {
            gx9_usb_persistence_bank_commit(0u);
            gx9_usb_persistence_bank_commit(1u);
        }
        gx9_usb_persistence_bank_commit(6u);
        gx9_usb_veneer_settings_post_commit_sync(0u);
        gx9_usb_settings_invoke_post_commit_cb(
            0u, (gx9_post_commit_cb_t)(uintptr_t)GX9_SETTINGS_POST_CB_ADDR);
    }

    return gx9_rtos_sem_sig(RAM_S32(GX9_SETTINGS_SEM_ID_ADDR));
}

/* @refactored GX9:0x0424a15e */
u32 gx9_usb_settings_invoke_post_commit_cb(u32 arg0, gx9_post_commit_cb_t callback) {
    if (callback == NULL) {
        return arg0;
    }
    u32 cb_ctx = RAM_U32(GX9_SETTINGS_CB_CTX_PTR_ADDR);
    return callback(arg0, RAM_U32(cb_ctx + 0xfcu), RAM_U32(cb_ctx + 0x100u));
}

/* @refactored GX9:0x0426ad96 */
u32 gx9_usb_persistence_bank_commit(u32 bank_id) {
    u32 ram_addr = 0u;
    u32 nand_addr = 0u;
    u32 byte_len = 0x20000u;

    switch (bank_id) {
    case 0u:
        ram_addr = GX9_SETTINGS_BANK0_BASE;
        nand_addr = GX9_NAND_BANK0_ADDR;
        break;
    case 1u:
        ram_addr = GX9_SETTINGS_BANK0_BASE;
        nand_addr = GX9_NAND_BANK1_ADDR;
        break;
    case 2u:
        ram_addr = GX9_SETTINGS_BANK2_BASE;
        nand_addr = GX9_NAND_BANK2_ADDR;
        break;
    case 3u:
        ram_addr = GX9_SETTINGS_BANK3_BASE;
        nand_addr = GX9_NAND_BANK3_ADDR;
        break;
    case 6u:
        ram_addr = GX9_SETTINGS_BANK6_BASE;
        nand_addr = GX9_NAND_BANK6_ADDR;
        byte_len = 0x30000u;
        break;
    default:
        return GX9_PERSISTENCE_ERR_IO;
    }

    if (gx9_fw_nand_bank_write(ram_addr, nand_addr, byte_len) >= 0) {
        return 0u;
    }
    return GX9_PERSISTENCE_ERR_IO;
}

/* @refactored GX9:0x0426ae00 */
u32 gx9_usb_persistence_raw_read(u32 part, u32 start, u32 count, u32 dst_addr) {
    s32 rc;
    if (part == 0u) {
        rc = gx9_fw_raw_read_part0(start, count, dst_addr);
    } else if (part == 1u) {
        rc = gx9_fw_raw_read_part1(start, count, dst_addr);
    } else {
        return GX9_PERSISTENCE_ERR_IO;
    }
    return (rc < 0) ? GX9_PERSISTENCE_ERR_IO : 0u;
}

/* @refactored GX9:0x0426ae38 */
u32 gx9_usb_persistence_raw_program(u32 part, u32 start, u32 count, u32 src_addr) {
    s32 rc;
    if (part == 0u) {
        rc = gx9_fw_raw_program_part0(start, count, src_addr);
    } else if (part == 1u) {
        rc = gx9_fw_raw_program_part1(start, count, src_addr);
    } else {
        return GX9_PERSISTENCE_ERR_IO;
    }
    return (rc < 0) ? GX9_PERSISTENCE_ERR_IO : 0u;
}

/* @refactored GX9:0x0426ae6e */
u32 gx9_usb_persistence_raw_erase(u32 part, u32 start, u32 count) {
    s32 rc;
    if (part == 0u) {
        rc = gx9_fw_raw_erase_part0(start, count);
    } else if (part == 1u) {
        rc = gx9_fw_raw_erase_part1(start, count);
    } else {
        return GX9_PERSISTENCE_ERR_IO;
    }
    return (rc < 0) ? GX9_PERSISTENCE_ERR_IO : 0u;
}

/* ========================================================================== */
/* Section 3: Cross-Image RTOS, Storage, Audio-Test, & Memory Veneers         */
/* ========================================================================== */

/* @refactored GX9:0x048b0508 */
u32 gx9_usb_veneer_persistence_bank_size(u32 bank_id, u32 *out_size) {
    /* Veneer b.w 0x0426ae9c */
    switch (bank_id) {
    case 0u:
    case 1u:
    case 2u:
    case 3u:
        *out_size = 0x20000u;
        return 0u;
    case 6u:
        *out_size = 0x30000u;
        return 0u;
    case 7u:
        *out_size = 0x1800u;
        return 0u;
    default:
        *out_size = 0u;
        return GX9_PERSISTENCE_ERR_BASE;
    }
}

/* @refactored GX9:0x048b0510 */
u32 gx9_usb_veneer_settings_post_commit_sync(u32 arg) {
    /* Veneer b.w 0x053b7d14 -> tail 0x053b7bb0 */
    u32 val_a = gx9_fw_post_commit_get_a(arg);
    u32 val_b = gx9_fw_post_commit_get_b();
    gx9_fw_post_commit_step1(0u, val_b, val_a);
    gx9_fw_post_commit_step2(0u, PTR32(GX9_POST_COMMIT_SYNC_TAG));
    gx9_sync_commit_fn_t sync_fn = (gx9_sync_commit_fn_t)(uintptr_t)GX9_POST_COMMIT_SYNC_FN;
    return sync_fn(0u, PTR32(GX9_POST_COMMIT_SYNC_BUF), 0xac00u);
}

/* @refactored GX9:0x048b0514 */
u32 gx9_usb_veneer_persistence_raw_erase(u32 part, u32 start, u32 count) {
    /* Veneer b.w 0x0426ae6e */
    return gx9_usb_persistence_raw_erase(part, start, count);
}

/* @refactored GX9:0x048b0518 */
u32 gx9_usb_veneer_persistence_raw_read(u32 part, u32 start, u32 count, u32 dst_addr) {
    /* Veneer b.w 0x0426ae00 */
    return gx9_usb_persistence_raw_read(part, start, count, dst_addr);
}

/* @refactored GX9:0x048b051c */
u32 gx9_usb_veneer_persistence_storage_info(u32 *info_24b) {
    /* Veneer b.w 0x0426addc */
    info_24b[0] = 0x36cu;
    info_24b[1] = 0x800u;
    info_24b[2] = 0x20000u;
    info_24b[3] = 0x400u;
    info_24b[4] = 0x840u;
    info_24b[5] = 0x21000u;
    return 0u;
}

/* @refactored GX9:0x048b0888 */
u32 gx9_usb_veneer_svc4b_param_access(u32 value, u32 write_flag) {
    /* Veneer b.w 0x0420da7e */
    if (write_flag == 1u) {
        RAM_U16(GX9_SVC4B_STATE_BASE - 8u) = (u16)value;
        gx9_fw_svc4b_notify((value == 500u) ? 0x10u : 0x20u);
    }
    return (u32)RAM_U16(GX9_SVC4B_STATE_BASE - 8u);
}

/* @refactored GX9:0x048b0890 */
u32 gx9_usb_veneer_cache_maint(u32 flags) {
    /* Veneer b.w 0x0421aa88 -> tail 0x0421af3a */
    u32 result = 0u;
    if ((flags & 1u) != 0u) {
        result = gx9_fw_cache_pre_op();
    }
    if ((flags & 0x38u) == 0u) {
        return result;
    }
    gx9_cpu_irq_disable();
    gx9_fw_cache_clean_hw(flags);
    for (u32 delay = 0u; delay < 0x270u; ++delay) {
        result = delay + 1u;
    }
    gx9_cpu_irq_enable();
    return result;
}

/* @refactored GX9:0x048b08b4 */
u32 gx9_usb_veneer_nand_scan_bad_blocks(void *scan_buf, s16 *out_good, s16 *out_bad) {
    /* Veneer b.w 0x042000a4 */
    if (RAM_U8(GX9_NAND_INITED_FLAG_ADDR) == 0u) {
        gx9_fw_nand_low_init();
        RAM_U8(GX9_NAND_INITED_FLAG_ADDR) = 1u;
    }

    gx9_usb_rtos_sem_wait(0xcc);
    gx9_fw_nand_low_gate(0u);

    volatile u32 *cmd = U32_PTR(GX9_NAND_CMD_BLOCK_ADDR);
    RAM_U8(GX9_NAND_CMD_BLOCK_ADDR + 12u) = 0xf1u;
    cmd[2] = GX9_NAND_META_PAGE_BUF;
    cmd[0] = 1u;
    cmd[1] = 0u;

    s16 good_blocks = -1;
    s16 bad_blocks = -1;
    if ((gx9_fw_nand_low_exec() & 1u) == 0u) {
        u8 page_sel = RAM_U8(GX9_NAND_META_PAGE_BUF + 0x205u);
        RAM_U8(GX9_NAND_CMD_BLOCK_ADDR + 12u) = 0xf1u;
        cmd[2] = (u32)(uintptr_t)scan_buf;
        cmd[0] = 1u;
        cmd[1] = (u32)page_sel << 6;
        if ((gx9_fw_nand_low_exec() & 1u) == 0u) {
            const u16 *entries = (const u16 *)scan_buf;
            good_blocks = 0;
            bad_blocks = 0;
            for (u32 i = 0u; i < 0x100u; ++i) {
                u16 val = entries[i];
                if (val == 0xffffu) {
                    break;
                }
                if ((val & 0x8000u) != 0u) {
                    bad_blocks += 1;
                } else {
                    good_blocks += 1;
                }
            }
        }
    }

    gx9_fw_nand_low_gate(1u);
    u32 rc = gx9_rtos_sem_sig(0xcc);
    *out_good = good_blocks;
    *out_bad = bad_blocks;
    return rc;
}

/* @refactored GX9:0x048b08b8 */
u32 gx9_usb_veneer_nand_read_bank(u32 nand_addr, void *dst, u32 len) {
    /* Veneer b.w 0x041ffeca */
    if (RAM_U8(GX9_NAND_INITED_FLAG_ADDR) == 0u) {
        gx9_fw_nand_low_init();
        RAM_U8(GX9_NAND_INITED_FLAG_ADDR) = 1u;
    }

    u32 rel_off = nand_addr + 0xc0000000u; /* nand_addr - 0x40000000 */
    if (rel_off >= GX9_NAND_MAX_OFFSET || (nand_addr + len) > GX9_NAND_MAX_END_ADDR) {
        return 0xffffffffu;
    }

    gx9_usb_rtos_sem_wait(0xcc);

    s32 acc_status = 0;
    u8 *out = (u8 *)dst;
    u32 sector = rel_off >> 9;
    u32 sector_off = rel_off & 0x1ffu;
    u32 rem = len;

    if (sector_off != 0u) {
        acc_status = gx9_fw_nand_low_read_sectors(sector, 1u, GX9_NAND_SECTOR_BOUNCE_BUF);
        u32 chunk = 0x200u - sector_off;
        if (rem < chunk) {
            chunk = rem;
        }
        const u8 *bounce = U8_PTR(GX9_NAND_SECTOR_BOUNCE_BUF) + sector_off;
        for (u32 i = 0u; i < chunk; ++i) {
            *out++ = bounce[i];
        }
        rem -= chunk;
        sector += 1u;
    }

    u32 full_sectors = rem >> 9;
    if (rem != 0u) {
        u32 tail_bytes = rem & 0x1ffu;
        if (tail_bytes == 0u) {
            acc_status += gx9_fw_nand_low_read_sectors(sector, full_sectors, (u32)(uintptr_t)out);
        } else {
            if (full_sectors != 0u) {
                acc_status += gx9_fw_nand_low_read_sectors(sector, full_sectors, (u32)(uintptr_t)out);
            }
            acc_status += gx9_fw_nand_low_read_sectors(sector + full_sectors, 1u,
                                                       GX9_NAND_SECTOR_BOUNCE_BUF);
            const u8 *bounce = U8_PTR(GX9_NAND_SECTOR_BOUNCE_BUF);
            u8 *tail_dst = out + full_sectors * 0x200u;
            for (u32 i = 0u; i < tail_bytes; ++i) {
                tail_dst[i] = bounce[i];
            }
        }
    }

    gx9_rtos_sem_sig(0xcc);
    return (acc_status >= 0) ? 0u : 0xffffffffu;
}

/* @refactored GX9:0x048b08dc */
u32 gx9_usb_veneer_mbx_post_envelope(s32 mbx_id, void *env_buf, u32 tag,
                                     u32 sender, u32 event_id, u32 flags, u32 payload) {
    /* Veneer b.w 0x04203b18 */
    lumix_mbx_envelope_t *env = (lumix_mbx_envelope_t *)env_buf;
    env->tag = tag;
    env->sender = sender;
    env->event_id = event_id;
    env->payload = payload;
    env->flags = flags;

    if (mbx_id < 1 || mbx_id > RAM_S32(GX9_RTOS_MBX_MAX_ID_ADDR) || mbx_id > 0x7ffe) {
        return GX9_E_ID;
    }
    if (gx9_rtos_in_isr() != 0u) {
        return GX9_E_CTX;
    }

    u32 rc = GX9_E_OK;
    u32 irq_state = gx9_rtos_irq_lock();
    u32 mbx_addr = RAM_U32(GX9_RTOS_MBX_TABLE_BASE + (u32)(mbx_id - 1) * 4u);
    if (mbx_addr == 0u) {
        rc = GX9_E_NOEXS;
    } else {
        gx9_rtos_mbx_cb_t *mbx = (gx9_rtos_mbx_cb_t *)(uintptr_t)mbx_addr;
        u32 msg_word = (u32)(uintptr_t)env_buf;
        if (mbx->rx_wait_head == 0u) {
            if (mbx->queued_count < mbx->capacity) {
                RAM_U32(mbx->ring_base + mbx->write_idx * 4u) = msg_word;
                mbx->queued_count += 1u;
                mbx->write_idx = (mbx->write_idx + 1u) % mbx->capacity;
            } else {
                gx9_rtos_sched_check();
                u32 tcb_addr = gx9_rtos_current_tcb();
                if (tcb_addr == 0u ||
                    RAM_U32(GX9_RTOS_SCHED_FLAG_B_ADDR) != 0u ||
                    RAM_U32(GX9_RTOS_SCHED_FLAG_A_ADDR) != 0u ||
                    gx9_rtos_in_isr() != 0u ||
                    RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) != 0u) {
                    rc = GX9_E_CTX;
                } else {
                    gx9_rtos_waitq_enqueue(mbx->attr, &mbx->tx_wait_head, tcb_addr);
                    RAM_U32(tcb_addr + 0xecu) = 4u;
                    RAM_U32(tcb_addr + 0x108u) = mbx_addr;
                    RAM_U32(tcb_addr + 0x100u) = 0x10u;
                    RAM_U32(tcb_addr + 0x104u) = (u32)mbx_id;
                    RAM_U32(tcb_addr + 0x114u) = msg_word;
                    RAM_U32(tcb_addr + 0x10cu) = (mbx->attr != 0u) ? 1u : 0u;
                    RAM_U32(tcb_addr + 0x110u) = 0u;
                    RAM_U32(tcb_addr + 0x6cu) = GX9_RTOS_WAIT_TIMEOUT_CB_ADDR;
                    RAM_U32(tcb_addr + 0x30u) = 3u;
                    RAM_U32(tcb_addr + 0x38u) = 1u;
                    RAM_U32(tcb_addr + 0x4cu) = 0xffffffffu;
                    RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) =
                        RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) + 1u;
                    gx9_rtos_irq_unlock(irq_state);
                    gx9_rtos_task_block(tcb_addr);
                    irq_state = gx9_rtos_irq_lock();
                    rc = RAM_U32(tcb_addr + 0x110u);
                }
            }
        } else {
            u32 waiter_tcb = RAM_U32(mbx->rx_wait_head + 0xcu);
            gx9_rtos_waitq_unlink(waiter_tcb);
            u32 out_slot_addr = RAM_U32(waiter_tcb + 0x114u);
            RAM_U32(out_slot_addr) = msg_word;
            RAM_U32(waiter_tcb + 0x110u) = 0u;
            RAM_U32(waiter_tcb + 0x108u) = 0u;
            RAM_U32(waiter_tcb + 0x6cu) = 0u;
            RAM_U32(waiter_tcb + 0x104u) = 0u;
            RAM_U32(waiter_tcb + 0x100u) = 0u;
            if (RAM_U32(waiter_tcb + 0xecu) == 0xcu) {
                RAM_U32(waiter_tcb + 0xecu) = 8u;
            } else {
                RAM_U32(waiter_tcb + 0xecu) = 2u;
                RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) =
                    RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) + 1u;
                gx9_rtos_irq_unlock(irq_state);
                gx9_rtos_task_wake(waiter_tcb);
                irq_state = gx9_rtos_irq_lock();
            }
        }
    }
    gx9_rtos_irq_unlock(irq_state);
    return rc;
}

/* @refactored GX9:0x048b0900 */
u32 gx9_usb_veneer_mpf_get_block(s32 pool_id, void **out_ptr) {
    /* Veneer b.w 0x041f9164 -> tail 0x04207064 (pget_mpf, TMO_POL=0) */
    if (pool_id < 1 || pool_id > RAM_S32(GX9_RTOS_MPF_MAX_ID_ADDR) || pool_id > 0x7ffe) {
        return GX9_E_ID;
    }
    if (out_ptr == NULL) {
        return GX9_E_PAR;
    }
    if (gx9_rtos_in_isr() != 0u) {
        return GX9_E_CTX;
    }

    u32 rc = GX9_E_OK;
    u32 blk_addr = 0u;
    u32 irq_state = gx9_rtos_irq_lock();
    u32 pool_cb = RAM_U32(GX9_RTOS_MPF_TABLE_BASE + (u32)(pool_id - 1) * 4u);
    if (pool_cb == 0u) {
        rc = GX9_E_NOEXS;
    } else {
        gx9_rtos_irq_unlock(irq_state);
        if (gx9_rtos_mpf_alloc_raw(pool_cb, &blk_addr, 0u) == 0) {
            irq_state = gx9_rtos_irq_lock();
            *out_ptr = PTR32(blk_addr);
        } else {
            irq_state = gx9_rtos_irq_lock();
            rc = GX9_E_TMOUT;
        }
    }
    gx9_rtos_irq_unlock(irq_state);
    return rc;
}

/* @refactored GX9:0x048b0910 */
u32 gx9_usb_veneer_audio_test_play_stop(void) {
    /* Veneer b.w 0x041da190 -> b 0x041d9c56 */
    (void)gx9_fw_audio_play_state_get();
    u32 state = gx9_fw_audio_play_state_get();
    if (state != 3u) {
        return state;
    }
    gx9_fw_audio_play_hw_stop();
    return gx9_fw_audio_state_set(0u);
}

/* @refactored GX9:0x048b0914 */
u32 gx9_usb_veneer_audio_test_play_start(void) {
    /* Veneer b.w 0x041d9f5a */
    return gx9_fw_audio_play_start_impl(2u, 0u, 1u, 0u, 1u, 0u);
}

/* @refactored GX9:0x048b0918 */
u32 gx9_usb_veneer_audio_test_mic_stop(void) {
    /* Veneer b.w 0x041d9f04 -> b 0x041d9ebc */
    u32 state = gx9_fw_audio_mic_state_get();
    if (state == 2u || (state = gx9_fw_audio_mic_state_get()) == 3u) {
        gx9_fw_audio_mic_hw_stop();
        gx9_fw_audio_state_set(0u);
        if (RAM_U16(GX9_AUDIO_TEST_CFG_BASE + 2u) != 0u) {
            gx9_fw_audio_mic_extra_stop();
        }
        state = gx9_fw_audio_mic_mode_set(0u);
        if (state == 0u) {
            return gx9_fw_audio_log_notify(1u, "vAUDIO_TestMicStop");
        }
    }
    return state;
}

/* @refactored GX9:0x048b091c */
u32 gx9_usb_veneer_audio_test_mic_start(u32 mode) {
    /* Veneer b.w 0x041d9ea6 -> b 0x041d9b86 */
    gx9_audio_mic_cfg_t cfg;
    u8 aux_buf[8];
    u32 status_quad[4];

    u32 mic_mode = (RAM_U16(GX9_AUDIO_TEST_CFG_BASE) != 0u) ? 1u : 2u;
    u32 cfg_sel = (u32)RAM_U8(GX9_AUDIO_TEST_CFG_BASE + 2u);

    gx9_usb_veneer_bzero_neon(&cfg, (u32)sizeof(cfg));
    gx9_fw_audio_mic_cfg_load(0x15u, aux_buf);

    cfg.mode = mic_mode;
    cfg.reserved04 = 0u;
    cfg.param08 = (u32)RAM_U16(GX9_AUDIO_TEST_CFG_BASE + 4u);
    cfg.channel_mode = 3u;
    cfg.reserved10 = 0u;
    cfg.reserved14 = 0u;
    cfg.flag18 = (cfg_sel != 0u) ? 1u : 0u;
    cfg.flag1c = cfg.flag18;
    cfg.cfg_sel = cfg_sel;
    cfg.flag24 = (cfg_sel != 1u) ? 1u : 0u;

    gx9_fw_audio_mic_cfg_apply(0x15u, aux_buf);
    gx9_fw_audio_mic_hw_open(&cfg);
    (void)gx9_fw_audio_mic_mode_set((cfg_sel == 0u) ? 3u : 2u);
    gx9_fw_audio_state_set(4u);
    gx9_fw_audio_mic_hw_setup(&cfg);

    u32 channel = gx9_fw_audio_mic_channel_sel(cfg.flag1c);
    gx9_fw_audio_mic_stream_cfg(channel, 0u, 1u, 1u, 1u, 2u, cfg.mode, cfg.reserved04);

    status_quad[0] = 0u;
    status_quad[1] = 0u;
    status_quad[2] = 0u;
    status_quad[3] = 0u;
    return gx9_fw_audio_mic_hw_start(status_quad);
}

/* @refactored GX9:0x048b0924 */
u32 gx9_usb_veneer_mpf_release_block(s32 pool_id, void *blk) {
    /* Veneer b.w 0x041e347c (rel_mpf) */
    if (pool_id < 1 || pool_id > RAM_S32(GX9_RTOS_MPF_MAX_ID_ADDR) || pool_id > 0x7ffe) {
        return GX9_E_ID;
    }
    if (blk == NULL) {
        return GX9_E_PAR;
    }
    if (gx9_rtos_in_isr() != 0u) {
        return GX9_E_CTX;
    }

    u32 rc = GX9_E_OK;
    u32 irq_state = gx9_rtos_irq_lock();
    u32 pool_cb = RAM_U32(GX9_RTOS_MPF_TABLE_BASE + (u32)(pool_id - 1) * 4u);
    u32 blk_addr = (u32)(uintptr_t)blk;
    if (pool_cb == 0u) {
        rc = GX9_E_NOEXS;
    } else if (RAM_U32(blk_addr - 4u) != pool_cb) {
        rc = GX9_E_PAR;
    } else {
        u32 wait_head = RAM_U32(pool_cb + 0x50u);
        if (wait_head == 0u) {
            gx9_rtos_irq_unlock(irq_state);
            gx9_rtos_mpf_free_raw(blk);
            irq_state = gx9_rtos_irq_lock();
        } else {
            u32 waiter_tcb = RAM_U32(wait_head + 0xcu);
            gx9_rtos_waitq_unlink(waiter_tcb);
            u32 out_slot_addr = RAM_U32(waiter_tcb + 0x114u);
            RAM_U32(out_slot_addr) = blk_addr;
            RAM_U32(waiter_tcb + 0x110u) = 0u;
            RAM_U32(waiter_tcb + 0x108u) = 0u;
            RAM_U32(waiter_tcb + 0x6cu) = 0u;
            RAM_U32(waiter_tcb + 0x104u) = 0u;
            RAM_U32(waiter_tcb + 0x100u) = 0u;
            if (RAM_U32(waiter_tcb + 0xecu) == 0xcu) {
                RAM_U32(waiter_tcb + 0xecu) = 8u;
            } else {
                RAM_U32(waiter_tcb + 0xecu) = 2u;
                RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) =
                    RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) + 1u;
                gx9_rtos_irq_unlock(irq_state);
                gx9_rtos_task_wake(waiter_tcb);
                irq_state = gx9_rtos_irq_lock();
            }
            RAM_U32(waiter_tcb + 0x10cu) = 0u;
        }
    }
    gx9_rtos_irq_unlock(irq_state);
    return rc;
}

/* @refactored GX9:0x048b0964 */
void gx9_usb_veneer_memzero_aligned(void *dst, u32 len) {
    /* Veneer b.w 0x041b005c: aligns dst to 4B then branches to ARM NEON zero loop */
    u8 *p = (u8 *)dst;
    if (len < 4u) {
        if ((len & 2u) != 0u) {
            p[0] = 0u;
            p[1] = 0u;
            p += 2;
        }
        if ((len & 1u) != 0u) {
            *p = 0u;
        }
        return;
    }

    u32 misalign = (u32)(uintptr_t)p & 3u;
    if (misalign != 0u) {
        u32 lead = 4u - misalign;
        if (lead != 2u) {
            *p++ = 0u;
        }
        if (lead >= 2u) {
            p[0] = 0u;
            p[1] = 0u;
            p += 2;
        }
        len -= lead;
    }
    gx9_usb_veneer_bzero_neon(p, len);
}

/* @refactored GX9:0x048b0994 */
char *gx9_usb_veneer_strcpy(char *dst, const char *src) {
    /* Veneer b.w 0x0417ed5c: word-accelerated strcpy when aligned, else byte copy */
    if ((((uintptr_t)dst | (uintptr_t)src) & 3u) == 0u) {
        u32 *dst_w = (u32 *)dst;
        const u32 *src_w = (const u32 *)src;
        u32 word;
        for (;;) {
            word = *src_w++;
            bool has_nul = ((word & 0x000000ffu) == 0u) ||
                           ((word & 0x0000ff00u) == 0u) ||
                           ((word & 0x00ff0000u) == 0u) ||
                           ((word & 0xff000000u) == 0u);
            if (has_nul) {
                break;
            }
            *dst_w++ = word;
        }
        char *tail = (char *)dst_w;
        for (;;) {
            char ch = (char)(word & 0xffu);
            *tail++ = ch;
            if (ch == '\0') {
                break;
            }
            word >>= 8;
        }
    } else {
        char *out = dst;
        for (;;) {
            char c0 = *src++;
            *out++ = c0;
            if (c0 == '\0') {
                break;
            }
            char c1 = *src++;
            *out++ = c1;
            if (c1 == '\0') {
                break;
            }
        }
    }
    return dst;
}

/* @refactored GX9:0x048b09a4 */
s32 gx9_usb_veneer_svc92_ext_query(u32 selector, u8 *out_byte) {
    /* Veneer b.w 0x0412c792: IRQ-masked, per-task nesting-counted register query */
    u32 saved_irq_mask = gx9_cpu_read_cpsr() & 0x80u;
    u32 saved_cpsr = 0u;
    gx9_cpu_irq_disable();

    u32 slot = gx9_fw_svc92_slot_index();
    if (RAM_U8(GX9_SVC92_NEST_TABLE_BASE + slot + 4u) == 0u) {
        gx9_fw_svc92_lock_enter(9u, &saved_cpsr);
    }

    slot = gx9_fw_svc92_slot_index();
    RAM_U8(GX9_SVC92_NEST_TABLE_BASE + slot + 4u) =
        (u8)(RAM_U8(GX9_SVC92_NEST_TABLE_BASE + slot + 4u) + 1u);

    gx9_fw_svc92_prepare();
    s32 rc = gx9_fw_svc92_read_reg(selector, out_byte);

    slot = gx9_fw_svc92_slot_index();
    if (RAM_U8(GX9_SVC92_NEST_TABLE_BASE + slot + 4u) != 0u) {
        slot = gx9_fw_svc92_slot_index();
        RAM_U8(GX9_SVC92_NEST_TABLE_BASE + slot + 4u) =
            (u8)(RAM_U8(GX9_SVC92_NEST_TABLE_BASE + slot + 4u) - 1u);
    }

    slot = gx9_fw_svc92_slot_index();
    if (RAM_U8(GX9_SVC92_NEST_TABLE_BASE + slot + 4u) == 0u) {
        saved_cpsr = gx9_cpu_read_cpsr();
        gx9_fw_svc92_lock_exit(9u, &saved_cpsr);
    }

    if (saved_irq_mask == 0u) {
        gx9_cpu_irq_enable();
    }
    return rc;
}

/* @refactored GX9:0x053ea844 */
void gx9_usb_veneer_bzero_neon(void *dst, u32 len) {
    /* ARM branch b 0x041b4cb4: NEON 32B/16B/8B/4B/2B/1B zero fill */
    u8 *p = (u8 *)dst;
    while (len >= 32u) {
        for (u32 i = 0u; i < 8u; ++i) {
            FIELD_U32(p, i * 4u) = 0u;
        }
        p += 32;
        len -= 32u;
    }
    if ((len & 16u) != 0u) {
        FIELD_U32(p, 0u) = 0u;
        FIELD_U32(p, 4u) = 0u;
        FIELD_U32(p, 8u) = 0u;
        FIELD_U32(p, 12u) = 0u;
        p += 16;
    }
    if ((len & 8u) != 0u) {
        FIELD_U32(p, 0u) = 0u;
        FIELD_U32(p, 4u) = 0u;
        p += 8;
    }
    if ((len & 4u) != 0u) {
        FIELD_U32(p, 0u) = 0u;
        p += 4;
    }
    if ((len & 2u) != 0u) {
        FIELD_U16(p, 0u) = 0u;
        p += 2;
    }
    if ((len & 1u) != 0u) {
        *p = 0u;
    }
}

/* @refactored GX9:0x053ea84c */
void gx9_usb_veneer_memcpy_arm(void *dst, const void *src, u32 len) {
    /* ARM branch b 0x041b1cb0: aligned/unaligned ARM memcpy */
    u8 *d = (u8 *)dst;
    const u8 *s = (const u8 *)src;
    if (len >= 4u) {
        u32 misalign = (u32)(uintptr_t)d & 3u;
        if (misalign != 0u) {
            u32 lead = 4u - misalign;
            for (u32 i = 0u; i < lead; ++i) {
                *d++ = *s++;
            }
            len -= lead;
        }
        if (((uintptr_t)s & 3u) == 0u) {
            while (len >= 4u) {
                FIELD_U32(d, 0u) = FIELD_U32(s, 0u);
                d += 4;
                s += 4;
                len -= 4u;
            }
        }
    }
    while (len > 0u) {
        *d++ = *s++;
        len -= 1u;
    }
}

/* ========================================================================== */
/* Section 4: Postboot5 Frame Formatting, Checksum, & Bank/Storage Helpers    */
/* ========================================================================== */

/* @refactored GX9:0x053f91a8 */
u32 gx9_usb_storage_metric_query(u32 unit, u32 metric_id, u32 *out_value) {
    if (unit != 0u || out_value == NULL) {
        return 0u;
    }
    *out_value = 0u;
    if (metric_id > 7u) {
        return 0u;
    }

    const volatile u32 *metrics = U32_PTR(GX9_USB_STORAGE_METRICS_BASE);
    u32 val = 0u;
    switch (metric_id) {
    case 0u:
        val = metrics[0];
        break;
    case 1u:
        val = metrics[1];
        break;
    case 2u:
        val = (u32)(u16)metrics[5];
        break;
    case 3u:
        val = (u32)(u16)metrics[3];
        break;
    case 4u:
        val = metrics[4];
        break;
    case 5u:
        val = (u32)(u16)metrics[6];
        break;
    case 6u:
        val = metrics[7];
        break;
    case 7u:
        val = metrics[2];
        break;
    default:
        break;
    }
    *out_value = val;
    return 1u;
}

/* @refactored GX9:0x053fa52c */
u32 gx9_usb_frame_checksum(u8 *frame, u32 csum_idx, u32 byte_count, u32 write_mode) {
    u8 sum = 0u;
    for (u32 i = 0u; i < byte_count; i = (i + 1u) & 0xffffu) {
        sum = (u8)(sum + frame[i + 1u]);
    }
    if (write_mode == 0u) {
        return (frame[csum_idx] == sum) ? 1u : 0u;
    }
    frame[csum_idx] = sum;
    return 1u;
}

/* @refactored GX9:0x053fa55a */
u32 gx9_usb_frame_zero_pad(u8 *frame, u32 payload_len, u32 end_idx) {
    u32 start = (payload_len + 4u) & 0xffffu;
    u32 pad_len = (end_idx - start) & 0xffffu;
    u32 i;
    for (i = 0u; i < pad_len; i = (i + 1u) & 0xffffu) {
        frame[start + i] = 0u;
    }
    return i;
}

/* @refactored GX9:0x053fa578 */
u8 *gx9_usb_frame_write_header(u8 *frame, u8 frame_class, u8 seq, u8 opcode, u32 term_idx) {
    frame[0] = frame_class;
    frame[1] = seq;
    frame[2] = (u8)(~seq);
    frame[3] = opcode;
    frame[term_idx] = 0u;
    return frame;
}

/* @refactored GX9:0x053fa58c */
u32 gx9_usb_reply_build(u8 *frame, u32 frame_class, u32 seq, u32 opcode,
                        u32 payload_len, const void *payload) {
    u32 total_len = 0x10u;
    u32 term_idx = 0xfu;
    u32 csum_idx = 0xeu;

    switch (frame_class) {
    case 1u:
        total_len = 0x406u;
        term_idx = 0x405u;
        csum_idx = 0x404u;
        break;
    case 2u:
        total_len = 0x8006u;
        term_idx = 0x8005u;
        csum_idx = 0x8004u;
        break;
    case 3u:
        total_len = 0x2006u;
        term_idx = 0x2005u;
        csum_idx = 0x2004u;
        break;
    case 4u:
        total_len = 0x1006u;
        term_idx = 0x1005u;
        csum_idx = 0x1004u;
        break;
    case 5u:
        total_len = 0x6au;
        term_idx = 0x69u;
        csum_idx = 0x68u;
        break;
    case 0x10u:
        total_len = 0x106u;
        term_idx = 0x105u;
        csum_idx = 0x104u;
        break;
    case 8u:
    default:
        break;
    }

    RAM_U32(GX9_USB_SVC_CTX_BASE + 0x34u) = total_len;
    gx9_usb_frame_write_header(frame, (u8)frame_class, (u8)seq, (u8)opcode, term_idx);

    const u8 *src = (const u8 *)payload;
    for (u32 i = 0u; i < payload_len; i = (i + 1u) & 0xffffu) {
        frame[4u + i] = src[i];
    }

    gx9_usb_frame_zero_pad(frame, payload_len, term_idx);
    return gx9_usb_frame_checksum(frame, csum_idx, (term_idx - 2u) & 0xffffu, 1u);
}

/* @refactored GX9:0x053fa648 */
u32 gx9_usb_reply_ack(u8 *frame, u8 status) {
    u8 payload = status;
    gx9_usb_reply_build(frame, 8u, 0u, 1u, 1u, &payload);
    return 1u;
}

/* @refactored GX9:0x053fa660 */
u32 gx9_usb_reply_unsupported(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;
    return gx9_usb_reply_ack(frame, 2u);
}

/* @refactored GX9:0x053fa87a */
u32 gx9_usb_bank_id_translate(u32 code, u32 to_internal) {
    if (to_internal == 0u) {
        switch (code) {
        case 0u:
            return 0x10u;
        case 1u:
            return 0x11u;
        case 2u:
            return 0x21u;
        case 3u:
            return 0x22u;
        case 7u:
            return 0x30u;
        default:
            return 0xffu;
        }
    }

    switch (code) {
    case 0x10u:
        return 0u;
    case 0x11u:
        return 1u;
    case 0x21u:
        return 2u;
    case 0x22u:
        return 3u;
    case 0x30u:
        return 7u;
    default:
        return 0xffu;
    }
}

/* @refactored GX9:0x053fb98e */
u32 gx9_usb_bank_size_query(u32 area_code, u32 in_halfwords) {
    u32 internal_id = gx9_usb_bank_id_translate(area_code, 1u);
    if (internal_id == 0xffu) {
        return 0u;
    }
    u32 byte_size = 0u;
    gx9_usb_veneer_persistence_bank_size(internal_id, &byte_size);
    if (in_halfwords != 0u) {
        byte_size >>= 1;
    }
    return byte_size;
}

/* ========================================================================== */
/* Section 5: USBMNT Message Constructors (Class 0/1/2/3 Queued Opcodes)      */
/* ========================================================================== */

/* @refactored GX9:0x053fa66c */
u32 gx9_usb_service_generic_prepare(u8 *frame) {
    void *raw_msg = NULL;
    u32 alloc_rc = gx9_usb_veneer_mpf_get_block((s32)GX9_USBMNT_POOL_ID, &raw_msg);
    if (alloc_rc != GX9_E_OK) {
        if (alloc_rc == GX9_E_TMOUT) {
            gx9_usb_veneer_mpf_release_block((s32)GX9_USBMNT_POOL_ID,
                                             PTR32(RAM_U32(GX9_USB_SVC_CTX_BASE + 0x2cu)));
        }
        alloc_rc = gx9_usb_veneer_mpf_get_block((s32)GX9_USBMNT_POOL_ID, &raw_msg);
        if (alloc_rc != GX9_E_OK) {
            RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;
            return gx9_usb_reply_ack(frame, 5u);
        }
    }

    RAM_U32(GX9_USB_SVC_CTX_BASE + 0x2cu) = (u32)(uintptr_t)raw_msg;
    gx9_usb_veneer_bzero_neon(raw_msg, GX9_USBMNT_MSG_SIZE);
    gx9_usb_veneer_strcpy((char *)raw_msg, "USBMNT");

    lumix_usbmnt_msg_t *msg = (lumix_usbmnt_msg_t *)raw_msg;
    u8 opcode = frame[3];
    msg->opcode = opcode;

    switch (opcode) {
    case 0x10u:
        /* Class-0 mode request uses dedicated callback handle at ctx+0x14 */
        RAM_U32(GX9_USB_SVC_CTX_BASE + 0x38u) = RAM_U32(GX9_USB_SVC_CTX_BASE + 0x14u);
        break;

    /* Class-1 queued maintenance opcodes */
    case 0x02u: case 0x08u: case 0x1fu: case 0x2au: case 0x2cu: case 0x2du:
    case 0x31u: case 0x37u: case 0x39u: case 0x3du:
    case 0x44u: case 0x45u: case 0x4cu: case 0x4du:
    case 0x53u: case 0x54u: case 0x55u: case 0x56u: case 0x57u: case 0x58u:
    case 0x71u: case 0x72u: case 0x77u: case 0x78u: case 0x7bu: case 0x7fu:
    case 0x83u: case 0x8bu: case 0x95u: case 0xa0u: case 0xa1u: case 0xa9u:
        RAM_U32(GX9_USB_SVC_CTX_BASE + 0x38u) = RAM_U32(GX9_USB_SVC_CTX_BASE + 0x10u);
        msg->msg_class = 1u;
        break;

    /* Class-2 calibration/adjustment opcodes (0x61..0x6e also set flag 0x03eab824) */
    case 0x61u: case 0x62u: case 0x63u: case 0x64u: case 0x65u: case 0x66u:
    case 0x67u: case 0x68u: case 0x69u: case 0x6au: case 0x6bu: case 0x6cu:
    case 0x6du: case 0x6eu:
        RAM_U16(GX9_SETTINGS_CLASS2_FLAG_ADDR) = 1u;
        /* fall through */
    case 0x30u: case 0x32u: case 0x33u:
    case 0x40u: case 0x41u: case 0x42u:
    case 0x5du: case 0x5fu:
        RAM_U32(GX9_USB_SVC_CTX_BASE + 0x38u) = RAM_U32(GX9_USB_SVC_CTX_BASE + 0x10u);
        msg->msg_class = 2u;
        break;

    default:
        gx9_usb_veneer_mpf_release_block((s32)GX9_USBMNT_POOL_ID, raw_msg);
        return gx9_usb_reply_unsupported(frame);
    }

    u32 ret_val = opcode;
    switch (opcode) {
    case 0x02u: case 0x2au: case 0x45u: case 0x53u:
    case 0x62u: case 0x64u: case 0xa0u: case 0xa1u: case 0xa9u:
        msg->payload_len = 2u;
        msg->req_data[0] = frame[4];
        msg->req_data[1] = frame[5];
        ret_val = frame[5];
        break;

    case 0x63u: case 0x65u: case 0x8bu:
        msg->payload_len = 4u;
        msg->req_data[0] = frame[4];
        msg->req_data[1] = frame[5];
        msg->req_data[2] = frame[6];
        msg->req_data[3] = frame[7];
        ret_val = frame[7];
        break;

    case 0x08u: case 0x37u: case 0x3du: case 0x5bu: case 0x5fu:
    case 0x72u: case 0x77u: case 0x78u: case 0x7bu:
        msg->payload_len = 0u;
        msg->req_data[0] = 0u;
        break;

    case 0x7fu:
        msg->payload_len = 10u;
        for (u32 i = 0u; i < 10u; i = (i + 1u) & 0xffffu) {
            msg->req_data[i] = frame[4u + i];
        }
        ret_val = 10u;
        break;

    default:
        msg->payload_len = 1u;
        msg->req_data[0] = frame[4];
        ret_val = frame[4];
        break;
    }

    RAM_U8(GX9_USB_SVC_CTX_BASE + 1u) = 1u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 6u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 4u;
    return ret_val;
}

/* @refactored GX9:0x053fac32 */
u32 gx9_usb_service_c0c2_kind0e_prepare(u8 *frame) {
    void **pending_slot = (void **)(uintptr_t)(GX9_USB_SVC_CTX_BASE + 0x2cu);
    if (gx9_usb_veneer_mpf_get_block((s32)GX9_USBMNT_POOL_ID, pending_slot) != GX9_E_OK) {
        return gx9_usb_reply_ack(frame, 5u);
    }

    void *raw_msg = *pending_slot;
    gx9_usb_veneer_bzero_neon(raw_msg, GX9_USBMNT_MSG_SIZE);
    gx9_usb_veneer_strcpy((char *)raw_msg, "USBMNT");

    lumix_usbmnt_msg_t *msg = (lumix_usbmnt_msg_t *)raw_msg;
    u8 opcode = frame[3];
    msg->opcode = opcode;
    if ((opcode != 0xc0u && opcode != 0xc2u) || frame[5] != 0x0eu) {
        gx9_usb_veneer_mpf_release_block((s32)GX9_USBMNT_POOL_ID, raw_msg);
        return gx9_usb_reply_unsupported(frame);
    }

    RAM_U32(GX9_USB_SVC_CTX_BASE + 0x38u) = GX9_USB_CLASS3_C0C2_EVENT_ID;
    msg->msg_class = 3u;

    u16 arg_len;
    switch (frame[4]) {
    case 1u:
        arg_len = 6u;
        break;
    case 2u:
        arg_len = 8u;
        break;
    case 0u:
    default:
        arg_len = 99u;
        break;
    }

    msg->payload_len = arg_len;
    msg->req_data[0] = frame[4];
    msg->req_data[1] = frame[5];
    for (u32 i = 0u; i < msg->payload_len; i = (i + 1u) & 0xffffu) {
        msg->req_data[2u + i] = frame[6u + i];
    }

    RAM_U8(GX9_USB_SVC_CTX_BASE + 1u) = 1u;
    RAM_U32(GX9_USB_SVC_CTX_BASE + 0x38u) = GX9_USB_CLASS3_C0C2_EVENT_ID;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 0x11u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 4u;
    return GX9_USB_PHASE_BLOCK_BASE;
}

/* @refactored GX9:0x053facd6 */
u32 gx9_usb_service_b0_b2_c2_prepare(u8 *frame) {
    void **pending_slot = (void **)(uintptr_t)(GX9_USB_SVC_CTX_BASE + 0x2cu);
    u32 alloc_rc = gx9_usb_veneer_mpf_get_block((s32)GX9_USBMNT_POOL_ID, pending_slot);
    if (alloc_rc != GX9_E_OK) {
        if (alloc_rc == GX9_E_TMOUT) {
            gx9_usb_veneer_mpf_release_block((s32)GX9_USBMNT_POOL_ID, *pending_slot);
        }
        alloc_rc = gx9_usb_veneer_mpf_get_block((s32)GX9_USBMNT_POOL_ID, pending_slot);
        if (alloc_rc != GX9_E_OK) {
            return gx9_usb_reply_ack(frame, 5u);
        }
    }

    void *raw_msg = *pending_slot;
    gx9_usb_veneer_bzero_neon(raw_msg, GX9_USBMNT_MSG_SIZE);
    gx9_usb_veneer_strcpy((char *)raw_msg, "USBMNT");

    lumix_usbmnt_msg_t *msg = (lumix_usbmnt_msg_t *)raw_msg;
    u8 opcode = frame[3];
    msg->opcode = opcode;

    if (opcode == 0xb0u) {
        RAM_U32(GX9_USB_SVC_CTX_BASE + 0x38u) = RAM_U32(GX9_USB_SVC_CTX_BASE + 0x10u);
        msg->msg_class = 2u;
        RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 6u;
    } else if (opcode == 0xb2u) {
        RAM_U32(GX9_USB_SVC_CTX_BASE + 0x38u) = RAM_U32(GX9_USB_SVC_CTX_BASE + 0x10u);
        msg->msg_class = 1u;
        RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 6u;
    } else if (opcode == 0xc2u) {
        RAM_U32(GX9_USB_SVC_CTX_BASE + 0x38u) = GX9_USB_CLASS3_C0C2_EVENT_ID;
        msg->msg_class = 3u;
        RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 0x11u;
    } else {
        gx9_usb_veneer_mpf_release_block((s32)GX9_USBMNT_POOL_ID, raw_msg);
        return gx9_usb_reply_unsupported(frame);
    }

    u16 arg_len = 2u;
    if (opcode == 0xc2u) {
        arg_len = 0x1eu;
    } else {
        u8 action = frame[4];
        u8 kind = frame[5];
        bool valid = true;

        switch (kind) {
        case 1u:
            if (action == 1u) {
                arg_len = 12u;
            } else if (action == 2u || action == 3u) {
                arg_len = 1u;
            } else if (action == 4u) {
                arg_len = 2u;
            } else {
                valid = false;
            }
            break;

        case 2u:
            if (action >= 1u && action <= 7u) {
                arg_len = 2u;
            } else if (action == 8u || action == 9u) {
                arg_len = 4u;
            } else {
                valid = false;
            }
            break;

        case 3u:
            if (action == 1u) {
                arg_len = 2u;
            } else if (action == 2u) {
                arg_len = 0x1au;
            } else {
                valid = false;
            }
            break;

        case 4u:
            if (action == 1u || action == 2u) {
                arg_len = 2u;
            } else {
                valid = false;
            }
            break;

        case 5u:
            if (action == 1u || action == 2u || action == 5u) {
                arg_len = 2u;
            } else {
                valid = false;
            }
            break;

        case 6u:
            if (action >= 1u && action <= 9u) {
                arg_len = 2u;
            } else {
                valid = false;
            }
            break;

        case 7u:
            if (action == 1u || action == 2u || action == 3u ||
                action == 4u || action == 6u || action == 11u) {
                arg_len = 0u;
            } else if (action == 5u || (action >= 7u && action <= 10u)) {
                arg_len = 1u;
            } else {
                valid = false;
            }
            break;

        case 8u:
            switch (action) {
            case 2u: case 3u: case 4u: case 5u: case 7u:
            case 8u: case 9u: case 12u: case 13u:
                arg_len = 1u;
                break;
            case 1u: case 11u:
                arg_len = 3u;
                break;
            case 6u:
                arg_len = 5u;
                break;
            case 10u:
                arg_len = 7u;
                break;
            case 14u:
                arg_len = 9u;
                break;
            default:
                valid = false;
                break;
            }
            break;

        case 9u:
            switch (action) {
            case 0x01u: case 0x06u:
                arg_len = 0u;
                break;
            case 0x0au: case 0x0bu: case 0x1au: case 0x1cu:
                arg_len = 1u;
                break;
            case 0x12u:
                arg_len = 2u;
                break;
            case 0x02u: case 0x03u: case 0x04u: case 0x05u: case 0x07u:
            case 0x08u: case 0x09u: case 0x0cu: case 0x0du: case 0x0eu:
                arg_len = 3u;
                break;
            case 0x11u:
                arg_len = 4u;
                break;
            case 0x13u: case 0x15u: case 0x16u: case 0x17u: case 0x20u:
                arg_len = 5u;
                break;
            case 0x14u:
                arg_len = 6u;
                break;
            case 0x18u:
                arg_len = 7u;
                break;
            case 0x10u:
                arg_len = 8u;
                break;
            case 0x19u:
                arg_len = 12u;
                break;
            case 0x0fu:
                arg_len = 15u;
                break;
            case 0x1bu:
                arg_len = 17u;
                break;
            default:
                valid = false;
                break;
            }
            break;

        case 10u:
            if (action == 1u) {
                arg_len = 0u;
            } else if (action == 2u || action == 3u) {
                arg_len = 1u;
            } else if (action == 4u) {
                arg_len = 3u;
            } else {
                valid = false;
            }
            break;

        case 15u:
            if (action == 1u || action == 2u) {
                arg_len = 5u;
            } else {
                valid = false;
            }
            break;

        default:
            valid = false;
            break;
        }

        if (!valid) {
            gx9_usb_veneer_mpf_release_block((s32)GX9_USBMNT_POOL_ID, raw_msg);
            return gx9_usb_reply_unsupported(frame);
        }
    }

    msg->payload_len = arg_len;
    msg->req_data[0] = frame[4];
    msg->req_data[1] = frame[5];
    for (u32 i = 0u; i < msg->payload_len; i = (i + 1u) & 0xffffu) {
        msg->req_data[2u + i] = frame[6u + i];
    }

    RAM_U8(GX9_USB_SVC_CTX_BASE + 1u) = 1u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 4u;
    return 1u;
}

/* @refactored GX9:0x053faf2c */
u32 gx9_usb_service_c0_c2_dispatch(u8 *frame) {
    u8 err_payload[3];
    err_payload[0] = frame[4];
    err_payload[1] = frame[5];

    switch (err_payload[1]) {
    case 1u:  case 2u:  case 3u:  case 4u:  case 5u:
    case 6u:  case 7u:  case 8u:  case 9u:  case 10u:
    case 11u: case 12u: case 13u:
        return gx9_usb_service_b0_b2_c2_prepare(frame);
    case 14u:
        return gx9_usb_service_c0c2_kind0e_prepare(frame);
    default:
        err_payload[2] = 5u;
        return gx9_usb_reply_build(U8_PTR(GX9_USB_GLOBAL_FRAME_BUF), 5u, 0u,
                                   frame[3], 3u, err_payload);
    }
}

/* @refactored GX9:0x053fb06e */
u32 gx9_usb_service_b4_prepare(u8 *frame) {
    void **pending_slot = (void **)(uintptr_t)(GX9_USB_SVC_CTX_BASE + 0x2cu);
    if (gx9_usb_veneer_mpf_get_block((s32)GX9_USBMNT_POOL_ID, pending_slot) != GX9_E_OK) {
        return gx9_usb_reply_ack(frame, 5u);
    }

    void *raw_msg = *pending_slot;
    gx9_usb_veneer_bzero_neon(raw_msg, GX9_USBMNT_MSG_SIZE);
    gx9_usb_veneer_strcpy((char *)raw_msg, "USBMNT");

    lumix_usbmnt_msg_t *msg = (lumix_usbmnt_msg_t *)raw_msg;
    msg->opcode = frame[3];
    RAM_U32(GX9_USB_SVC_CTX_BASE + 0x38u) = GX9_USB_CLASS3_B4_EVENT_ID;
    msg->msg_class = 3u;
    msg->aux_word0 = GX9_USB_8K_STAGING_BUF;
    msg->payload_len = 0u;

    RAM_U8(GX9_USB_SVC_CTX_BASE + 1u) = 1u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 0x11u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 4u;
    return GX9_USB_PHASE_BLOCK_BASE;
}

/* @refactored GX9:0x053fb438 */
u32 gx9_usb_service_78_status_or_prepare(u8 *frame) {
    if (RAM_U16(GX9_SYS_MODE_BLOCK_BASE + 0x10u) == 0u) {
        return gx9_usb_service_generic_prepare(frame);
    }

    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    u8 reply[9];
    const volatile u8 *src0 = U8_PTR(GX9_USB_SVC78_DATA_BASE);
    const volatile u8 *src1 = U8_PTR(GX9_USB_SVC78_DATA_BASE + 4u);
    for (u32 i = 0u; i < 4u; ++i) {
        reply[i] = src0[i];
    }
    for (u32 i = 0u; i < 4u; ++i) {
        reply[4u + i] = src1[i];
    }
    reply[8] = RAM_U8(GX9_USB_SVC78_DATA_BASE + 0x0au);

    gx9_usb_reply_build(U8_PTR(GX9_USB_GLOBAL_FRAME_BUF), 8u, 0u, 0x79u, 8u, reply);
    RAM_U32(GX9_USB_SVC_CTX_BASE + 0x20u) = 0u;
    return 0u;
}

/* @refactored GX9:0x053fb4a4 */
u32 gx9_usb_service_77_prepare(u8 *frame) {
    RAM_U16(GX9_SETTINGS_SVC77_FLAG_ADDR) = 1u;
    return gx9_usb_service_generic_prepare(frame);
}

/* @refactored GX9:0x053fb63a */
u32 gx9_usb_service_72_prepare(u8 *frame) {
    RAM_U16(GX9_SETTINGS_SVC72_FLAG_ADDR) = 1u;
    return gx9_usb_service_generic_prepare(frame);
}

/* @refactored GX9:0x053fb644 */
u32 gx9_usb_service_71_toggle_prepare(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    u16 cur_flag = RAM_U16(GX9_SETTINGS_SVC71_FLAG_ADDR);
    if (frame[4] == 0u) {
        if (cur_flag == 1u) {
            RAM_U16(GX9_SETTINGS_SVC71_FLAG_ADDR) = 0x0101u;
            return gx9_usb_service_generic_prepare(frame);
        }
    } else if (cur_flag == 0u) {
        RAM_U16(GX9_SETTINGS_SVC71_FLAG_ADDR) = 0x0100u;
        return gx9_usb_service_generic_prepare(frame);
    }

    return gx9_usb_reply_ack(frame, 0u);
}

/* @refactored GX9:0x053fbb80 */
u32 gx9_usb_service_2b_half_shutter_prepare(u8 *frame) {
    void *raw_msg = NULL;
    u32 alloc_rc = gx9_usb_veneer_mpf_get_block((s32)GX9_USBMNT_POOL_ID, &raw_msg);
    if (alloc_rc != GX9_E_OK) {
        if (alloc_rc == GX9_E_TMOUT) {
            gx9_usb_veneer_mpf_release_block((s32)GX9_USBMNT_POOL_ID,
                                             PTR32(RAM_U32(GX9_USB_SVC_CTX_BASE + 0x2cu)));
        }
        alloc_rc = gx9_usb_veneer_mpf_get_block((s32)GX9_USBMNT_POOL_ID, &raw_msg);
        if (alloc_rc != GX9_E_OK) {
            RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;
            return gx9_usb_reply_ack(frame, 5u);
        }
    }

    RAM_U32(GX9_USB_SVC_CTX_BASE + 0x2cu) = (u32)(uintptr_t)raw_msg;
    gx9_usb_veneer_bzero_neon(raw_msg, GX9_USBMNT_MSG_SIZE);
    gx9_usb_veneer_strcpy((char *)raw_msg, "USBMNT");

    lumix_usbmnt_msg_t *msg = (lumix_usbmnt_msg_t *)raw_msg;
    msg->msg_class = 1u;
    msg->opcode = frame[3];
    msg->payload_len = 0u;
    msg->req_data[0] = 0u;

    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 6u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 4u;
    return 4u;
}

/* @refactored GX9:0x053fbc24 */
u32 gx9_usb_service_28_full_shutter_prepare(u8 *frame) {
    void *raw_msg = NULL;
    u32 alloc_rc = gx9_usb_veneer_mpf_get_block((s32)GX9_USBMNT_POOL_ID, &raw_msg);
    if (alloc_rc != GX9_E_OK) {
        if (alloc_rc == GX9_E_TMOUT) {
            gx9_usb_veneer_mpf_release_block((s32)GX9_USBMNT_POOL_ID,
                                             PTR32(RAM_U32(GX9_USB_SVC_CTX_BASE + 0x2cu)));
        }
        alloc_rc = gx9_usb_veneer_mpf_get_block((s32)GX9_USBMNT_POOL_ID, &raw_msg);
        if (alloc_rc != GX9_E_OK) {
            RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;
            return gx9_usb_reply_ack(frame, 5u);
        }
    }

    RAM_U32(GX9_USB_SVC_CTX_BASE + 0x2cu) = (u32)(uintptr_t)raw_msg;
    gx9_usb_veneer_bzero_neon(raw_msg, GX9_USBMNT_MSG_SIZE);
    gx9_usb_veneer_strcpy((char *)raw_msg, "USBMNT");

    lumix_usbmnt_msg_t *msg = (lumix_usbmnt_msg_t *)raw_msg;
    msg->msg_class = 1u;
    msg->opcode = frame[3];
    msg->payload_len = 0u;
    msg->req_data[0] = 0u;

    RAM_U16(GX9_SETTINGS_SVC77_FLAG_ADDR) = 1u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 6u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 4u;
    return 4u;
}

/* @refactored GX9:0x053fbcc8 */
u32 gx9_usb_service_10_mode_prepare(u8 *frame) {
    RAM_U16(GX9_SETTINGS_SVC77_FLAG_ADDR) = 1u;
    return gx9_usb_service_generic_prepare(frame);
}

/* ========================================================================== */
/* Section 6: Direct Service Handlers — Memory, MMIO, Settings, & Bank Reads  */
/* ========================================================================== */

/* @refactored GX9:0x053fbcd2 */
u32 gx9_usb_service_06_addr_mode(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    if (frame[4] != 0u && frame[5] < 5u) {
        RAM_U8(GX9_USB_SVC_CTX_BASE) = frame[5];
    }

    u8 reply[2];
    reply[0] = RAM_U8(GX9_USB_SVC_CTX_BASE);
    reply[1] = 0u;
    return gx9_usb_reply_build(frame, 8u, 0u, 0x36u, 2u, reply);
}

/* @refactored GX9:0x053fb10c */
u32 gx9_usb_service_08_set_flag(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;
    RAM_U32(GX9_USB_SVC_CTX_BASE + 0x4cu) = 1u;
    return gx9_usb_reply_ack(frame, 0u);
}

/* @refactored GX9:0x053fb030 */
u32 gx9_usb_service_15_post_event(u8 *frame) {
    RAM_U16(GX9_USB_SVC_CTX_BASE + 4u) = read_le16(frame + 4);
    RAM_U16(GX9_USB_SVC_CTX_BASE + 6u) = 0u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;
    gx9_usb_reply_ack(frame, 0u);

    s32 target_mbx = RAM_S32(GX9_USB_SVC_CTX_BASE + 0x18u);
    return gx9_usb_veneer_mbx_post_envelope(target_mbx, PTR32(GX9_USB_SVC15_ENV_BUF),
                                            0x76u, 0x6bu, GX9_USB_SVC15_EVENT_ID, 0u, 0u);
}

/* @refactored GX9:0x053fb6c8 */
u32 gx9_usb_service_2e_audio_mic_ctl(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;
    if (frame[4] == 0u) {
        gx9_usb_veneer_audio_test_mic_stop();
    } else {
        gx9_usb_veneer_audio_test_mic_start(frame[4]);
    }
    return gx9_usb_reply_ack(frame, 0u);
}

/* @refactored GX9:0x053fb6a6 */
u32 gx9_usb_service_2f_nop_ack(u8 *frame) {
    /* Legacy external control call at frame[4] is NOP-patched out on GX9 */
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;
    (void)frame[4];
    return gx9_usb_reply_ack(frame, 0u);
}

/* @refactored GX9:0x053fbaf4 */
u32 gx9_usb_service_34_shadow_write(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    u16 word_idx = read_le16(frame + 4);
    u16 word_val = read_le16(frame + 6);
    u8 area = frame[8];

    u32 base_addr = 0u;
    u32 word_limit = 0u;
    bool rejected = false;

    if (area == 0x10u || area == 0x11u) {
        base_addr = GX9_SETTINGS_BANK0_BASE;
        word_limit = gx9_usb_bank_size_query(area, 1u);
    } else if (area == 0x21u) {
        base_addr = GX9_SETTINGS_BANK2_BASE;
        word_limit = gx9_usb_bank_size_query(area, 1u);
    } else if (area == 0x22u) {
        base_addr = GX9_SETTINGS_BANK3_BASE;
        word_limit = gx9_usb_bank_size_query(area, 1u);
    } else if (area == 0x60u || area == 0x61u || area == 0x62u || area == 0x63u) {
        rejected = true;
    } else {
        base_addr = GX9_SYS_MODE_BLOCK_BASE;
        word_limit = 0xc00u;
    }

    u8 status = 3u;
    if (!rejected && (u32)word_idx < word_limit && base_addr != 0u) {
        u32 target_addr = base_addr + (u32)word_idx * 2u;
        if (target_addr != GX9_SETTINGS_PROTECTED_WORD) {
            RAM_U16(target_addr) = word_val;
        }
        status = 0u;
    }
    return gx9_usb_reply_ack(frame, status);
}

/* @refactored GX9:0x053fb9b6 */
u32 gx9_usb_service_35_shadow_read(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    u16 word_idx = read_le16(frame + 4);
    u8 area = frame[6];

    u32 base_addr = 0u;
    u32 word_limit = 0u;
    if (area == 0x10u || area == 0x11u) {
        base_addr = GX9_SETTINGS_BANK0_BASE;
        word_limit = gx9_usb_bank_size_query(area, 1u);
    } else if (area == 0x21u) {
        base_addr = GX9_SETTINGS_BANK2_BASE;
        word_limit = gx9_usb_bank_size_query(area, 1u);
    } else if (area == 0x22u) {
        base_addr = GX9_SETTINGS_BANK3_BASE;
        word_limit = gx9_usb_bank_size_query(area, 1u);
    } else if (area == 0x60u || area == 0x61u || area == 0x62u || area == 0x63u) {
        return gx9_usb_reply_ack(frame, 3u);
    } else {
        base_addr = GX9_SYS_MODE_BLOCK_BASE;
        word_limit = 0xc00u;
    }

    if ((u32)word_idx < word_limit) {
        u16 val = RAM_U16(base_addr + (u32)word_idx * 2u);
        u8 reply[2];
        write_le16(reply, val);
        return gx9_usb_reply_build(frame, 8u, 0u, 0x36u, 2u, reply);
    }
    return gx9_usb_reply_ack(frame, 3u);
}

/* @refactored GX9:0x053fba3e */
u32 gx9_usb_service_38_stored_word_read(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    u8 area = frame[6];
    u32 nand_addr = GX9_NAND_BANK2_ADDR;
    u32 word_limit = 0u;

    if (area == 0x10u) {
        u32 byte_len = gx9_usb_bank_size_query(0x10u, 0u);
        nand_addr = GX9_NAND_BANK0_ADDR;
        gx9_usb_veneer_nand_read_bank(nand_addr, PTR32(GX9_USB_8K_STAGING_BUF), byte_len);
        word_limit = byte_len >> 1;
    } else if (area == 0x11u) {
        u32 byte_len = gx9_usb_bank_size_query(0x11u, 0u);
        nand_addr = GX9_NAND_BANK1_ADDR;
        gx9_usb_veneer_nand_read_bank(nand_addr, PTR32(GX9_USB_8K_STAGING_BUF), byte_len);
        word_limit = byte_len >> 1;
    } else if (area == 0x20u || area == 0x21u) {
        u32 byte_len = gx9_usb_bank_size_query(area, 0u);
        gx9_usb_veneer_nand_read_bank(nand_addr, PTR32(GX9_USB_8K_STAGING_BUF), byte_len);
        word_limit = byte_len >> 1;
    } else if (area == 0x22u) {
        u32 byte_len = gx9_usb_bank_size_query(0x22u, 0u);
        nand_addr = GX9_NAND_BANK3_ADDR;
        gx9_usb_veneer_nand_read_bank(nand_addr, PTR32(GX9_USB_8K_STAGING_BUF), byte_len);
        word_limit = byte_len >> 1;
    }

    u32 word_idx = read_le16(frame + 4);
    if (word_idx < word_limit) {
        const volatile u8 *staging = U8_PTR(GX9_USB_8K_STAGING_BUF);
        u8 reply[2];
        reply[0] = staging[word_idx * 2u];
        reply[1] = staging[word_idx * 2u + 1u];
        return gx9_usb_reply_build(frame, 8u, 0u, 0x36u, 2u, reply);
    }
    return gx9_usb_reply_ack(frame, 3u);
}

/* @refactored GX9:0x053fa8d0 */
u32 gx9_usb_service_3a_bank_metadata(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    u8 reply[300];
    gx9_usb_veneer_bzero_neon(reply, (u32)sizeof(reply));

    u32 reply_class = 8u;
    u32 payload_len;

    if (frame[4] == 1u) {
        u32 bank_idx = frame[5];
        if (bank_idx > 5u) {
            bank_idx = (bank_idx + 1u) & 0xffu;
        }
        u32 bank_bytes = 0u;
        gx9_usb_veneer_persistence_bank_size(bank_idx, &bank_bytes);
        reply[0] = 1u;
        reply[1] = (u8)gx9_usb_bank_id_translate(bank_idx, 0u);
        write_le32(reply + 2, bank_bytes);
        payload_len = 6u;
    } else if (frame[4] == 2u) {
        reply[0] = 13u;
        payload_len = 1u;
    } else {
        u8 count = 0u;
        u8 *cursor = reply + 1;
        for (u32 bank_idx = 0u; bank_idx < 14u; ++bank_idx) {
            if (bank_idx != 6u) {
                u32 bank_bytes = 0u;
                gx9_usb_veneer_persistence_bank_size(bank_idx, &bank_bytes);
                cursor[0] = (u8)gx9_usb_bank_id_translate(bank_idx, 0u);
                write_le32(cursor + 1, bank_bytes >> 1);
                cursor += 5;
                count = (u8)(count + 1u);
            }
        }
        reply[0] = count;
        reply_class = 0x10u;
        payload_len = 0xfbu;
    }

    return gx9_usb_reply_build(frame, reply_class, 0u, 0x3bu, payload_len, reply);
}

/* @refactored GX9:0x053fb844 */
u32 gx9_usb_service_3e_bank_page_1k_read(u8 *frame) {
    u8 sel = frame[4];
    u32 src_base = GX9_USB_8K_STAGING_BUF;

    if (sel == 0u) {
        gx9_usb_veneer_nand_read_bank(GX9_SETTINGS_BANK0_BASE + GX9_NAND_BANK0_REL_OFF,
                                      PTR32(GX9_USB_8K_STAGING_BUF), 0x2000u);
    } else if (sel == 1u) {
        gx9_usb_veneer_nand_read_bank(GX9_SETTINGS_BANK0_BASE + GX9_NAND_BANK1_REL_OFF,
                                      PTR32(GX9_USB_8K_STAGING_BUF), 0x2000u);
    } else {
        src_base = GX9_SETTINGS_BANK0_BASE;
    }

    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;
    RAM_U32(GX9_USB_SVC_CTX_BASE + 0x34u) = 0x406u;

    if (sel == 0u || sel == 1u || sel == 2u) {
        const volatile u8 *page = U8_PTR(src_base + (u32)frame[1] * 0x400u);
        for (u32 i = 0u; i < 0x400u; i = (i + 2u) & 0xffffu) {
            frame[4u + i] = page[i];
            frame[5u + i] = page[i + 1u];
        }
    }

    frame[0] = 1u;
    frame[1] = 0u;
    frame[2] = 0xffu;
    frame[3] = 5u;
    return gx9_usb_frame_checksum(frame, 0x404u, 0x403u, 1u);
}

/* @refactored GX9:0x053fb906 */
u32 gx9_usb_service_3e_bank_block_8k_read(u8 *frame) {
    u8 sel = frame[4];
    u8 *dst_frame = U8_PTR(GX9_USB_8K_STAGING_BUF);
    const volatile u8 *src = dst_frame;

    if (sel == 0u) {
        gx9_usb_veneer_nand_read_bank(GX9_SETTINGS_BANK0_BASE + GX9_NAND_BANK0_REL_OFF,
                                      dst_frame, 0x2000u);
    } else if (sel == 1u) {
        gx9_usb_veneer_nand_read_bank(GX9_SETTINGS_BANK0_BASE + GX9_NAND_BANK1_REL_OFF,
                                      dst_frame, 0x2000u);
    } else {
        src = U8_PTR(GX9_SETTINGS_BANK0_BASE);
    }

    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    for (u32 i = 0u; i < 0x2000u; i = (i + 2u) & 0xffffu) {
        dst_frame[4u + i] = src[i];
        dst_frame[5u + i] = src[i + 1u];
    }

    RAM_U32(GX9_USB_SVC_CTX_BASE + 0x34u) = 0x2006u;
    dst_frame[0] = 3u;
    dst_frame[1] = 0u;
    dst_frame[2] = 0xffu;
    dst_frame[3] = 5u;

    gx9_usb_veneer_cache_maint(0x30u);
    gx9_usb_frame_checksum(dst_frame, 0x2004u, 0x2003u, 1u);
    return gx9_usb_veneer_cache_maint(0x30u);
}

/* @refactored GX9:0x053fb7f6 */
u32 gx9_usb_service_46_mmio_read(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    u16 reg_idx = read_le16(frame + 4);
    if (reg_idx < 0xffffu) {
        u16 val = RAM_U16(GX9_MMIO_WINDOW_BASE + (u32)reg_idx * 2u);
        u8 reply[2];
        write_le16(reply, val);
        return gx9_usb_reply_build(frame, 8u, 0u, 0x36u, 2u, reply);
    }
    return gx9_usb_reply_ack(frame, 3u);
}

/* @refactored GX9:0x053fb79e */
u32 gx9_usb_service_47_mmio_write(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    u16 reg_idx = read_le16(frame + 4);
    u16 reg_val = read_le16(frame + 6);
    RAM_U16(GX9_MMIO_WINDOW_BASE + (u32)reg_idx * 2u) = reg_val;
    return gx9_usb_reply_ack(frame, 0u);
}

/* @refactored GX9:0x053faa50 */
u32 gx9_usb_service_48_mem_rw_readback(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    u8 is_write = frame[4];
    u8 is_32bit = frame[5];
    u32 target_addr = read_le32(frame + 6);

    if (RAM_U8(GX9_USB_SVC_CTX_BASE) != 0u) {
        u8 err_status = 1u;
        return gx9_usb_reply_build(frame, 8u, 0u, 1u, 1u, &err_status);
    }

    u32 read_val;
    if (is_write != 0u) {
        u32 write_val = (is_32bit != 0u) ? read_le32(frame + 10) : (u32)read_le16(frame + 10);
        if (is_32bit != 0u) {
            RAM_U32(target_addr) = write_val;
            read_val = RAM_U32(target_addr);
        } else {
            RAM_U16(target_addr) = (u16)write_val;
            read_val = (u32)RAM_U16(target_addr);
        }
    } else {
        read_val = (is_32bit != 0u) ? RAM_U32(target_addr) : (u32)RAM_U16(target_addr);
    }

    u8 reply[5];
    reply[0] = is_32bit;
    reply[1] = (u8)read_val;
    reply[2] = (u8)(read_val >> 8);
    reply[3] = 0u;
    reply[4] = 0u;
    if (is_32bit != 0u) {
        reply[3] = (u8)(read_val >> 16);
        reply[4] = (u8)(read_val >> 24);
    }
    return gx9_usb_reply_build(frame, 8u, 0u, 0x49u, 5u, reply);
}

/* @refactored GX9:0x053fa9e4 */
u32 gx9_usb_service_4a_mem_write_ack(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    u8 is_write = frame[4];
    u8 is_32bit = frame[5];

    if (is_write != 0u) {
        u32 write_val = (is_32bit != 0u) ? read_le32(frame + 10) : (u32)read_le16(frame + 10);
        if (RAM_U8(GX9_USB_SVC_CTX_BASE) != 0u) {
            u8 err_status = 1u;
            return gx9_usb_reply_build(frame, 8u, 0u, 1u, 1u, &err_status);
        }
        u32 target_addr = read_le32(frame + 6);
        if (is_32bit == 0u) {
            RAM_U16(target_addr) = (u16)write_val;
        } else {
            RAM_U32(target_addr) = write_val;
        }
    }
    return gx9_usb_reply_ack(frame, 0u);
}

/* @refactored GX9:0x053fab00 */
u32 gx9_usb_service_4b_param_ctl(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    u32 write_flag = 0u;
    u16 new_val = 0u;
    u8 mode = frame[4];
    if (mode == 2u) {
        write_flag = 1u;
    } else if (mode == 3u) {
        write_flag = 1u;
        new_val = 500u;
    } else if (mode == 4u) {
        u16 req_val = read_le16(frame + 5);
        if (req_val <= 500u) {
            write_flag = 1u;
            new_val = req_val;
        }
    }

    u16 cur_val = (u16)gx9_usb_veneer_svc4b_param_access(new_val, write_flag);
    u8 reply[2];
    write_le16(reply, cur_val);
    return gx9_usb_reply_build(frame, 8u, 0u, 0x36u, 2u, reply);
}

/* @refactored GX9:0x053fb76c */
u32 gx9_usb_service_5a_stage_preserve_ranges(u8 *frame) {
    volatile u16 *dst = U16_PTR(GX9_USB_8K_STAGING_BUF);
    RAM_U32(GX9_USB_SVC_CTX_BASE + 0x28u) = 0u;

    const u8 *cursor = frame + 4;
    for (;;) {
        u16 word_idx = read_le16(cursor);
        u16 word_cnt = read_le16(cursor + 2);
        if (word_cnt == 0u) {
            break;
        }
        dst[0] = word_idx;
        dst[1] = word_cnt;
        dst += 2;
        RAM_U32(GX9_USB_SVC_CTX_BASE + 0x28u) = RAM_U32(GX9_USB_SVC_CTX_BASE + 0x28u) + 1u;
        cursor += 4;
    }

    dst[0] = 0u;
    dst[1] = 0u;
    return gx9_usb_reply_ack(frame, 0u);
}

/* @refactored GX9:0x053fb2f2 */
u32 gx9_usb_service_5c_mem_range_read_1k(u8 *frame) {
    u32 start_addr = read_le32(frame + 4);
    u32 end_addr = read_le32(frame + 8);
    u32 byte_span = end_addr - start_addr;

    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;
    RAM_U32(GX9_USB_SVC_CTX_BASE + 0x34u) = 0x406u;

    if (frame[12] == 0u) {
        u32 word_count = byte_span >> 2;
        for (u32 i = 0u; i < word_count; ++i) {
            write_le32(frame + 4u + i * 4u, RAM_U32(start_addr + i * 4u));
        }
    } else {
        u32 half_count = byte_span >> 1;
        for (u32 i = 0u; i < half_count; ++i) {
            write_le16(frame + 4u + i * 2u, RAM_U16(start_addr + i * 2u));
        }
    }

    frame[0] = 1u;
    frame[1] = 0u;
    frame[2] = 0xffu;
    frame[3] = 5u;
    return gx9_usb_frame_checksum(frame, 0x404u, 0x403u, 1u);
}

/* @refactored GX9:0x053fb67c */
u32 gx9_usb_service_5e_audio_play_ctl(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;
    if (frame[4] == 0u) {
        gx9_usb_veneer_audio_test_play_stop();
    } else {
        gx9_usb_veneer_audio_test_play_start();
    }
    return gx9_usb_reply_ack(frame, 0u);
}

/* @refactored GX9:0x053fb6fe */
u32 gx9_usb_service_66_68_staging_or_prepare(u8 *frame) {
    if (frame[4] == 0u) {
        return gx9_usb_service_generic_prepare(frame);
    }

    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;
    RAM_U32(GX9_USB_SVC_CTX_BASE + 0x34u) = 0x406u;

    const volatile u8 *staging = U8_PTR(GX9_SETTINGS_STAGING_1K);
    for (u32 i = 0u; i < 0x400u; i = (i + 2u) & 0xffffu) {
        frame[4u + i] = staging[i];
        frame[5u + i] = staging[i + 1u];
    }

    frame[0] = 1u;
    frame[1] = 0u;
    frame[2] = 0xffu;
    frame[3] = 5u;
    return gx9_usb_frame_checksum(frame, 0x404u, 0x403u, 1u);
}

/* @refactored GX9:0x053fb5bc */
u32 gx9_usb_service_70_rom_word_read(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    u32 word_idx = read_le32(frame + 4);
    u32 addr = GX9_SCALED_ROM_BASE + word_idx * 2u;
    u8 reply[2];
    reply[0] = RAM_U8(addr);
    reply[1] = RAM_U8(addr + 1u);
    return gx9_usb_reply_build(frame, 8u, 0u, 0x36u, 2u, reply);
}

/* @refactored GX9:0x053fb606 */
u32 gx9_usb_service_73_version_words_read(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    u16 words[4];
    for (u32 i = 0u; i < 4u; ++i) {
        words[i] = RAM_U16(GX9_ROM_VERSION_WORDS_ADDR + i * 2u);
    }
    return gx9_usb_reply_build(frame, 8u, 0u, 0x74u, 8u, words);
}

/* ========================================================================== */
/* Section 7: Direct Service Handlers — Scaled/Abs Memory, Queries, & Flags   */
/* ========================================================================== */

/* @refactored GX9:0x053fb56a */
u32 gx9_usb_service_75_scaled_ram_read(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    u32 word_idx = read_le32(frame + 4);
    u32 addr = GX9_SCALED_RAM_BASE + word_idx * 2u;
    u8 reply[2];
    reply[0] = RAM_U8(addr);
    reply[1] = RAM_U8(addr + 1u);
    return gx9_usb_reply_build(frame, 8u, 0u, 0x36u, 2u, reply);
}

/* @refactored GX9:0x053fb532 */
u32 gx9_usb_service_76_scaled_ram_write(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    u32 word_idx = read_le32(frame + 4);
    u16 word_val = read_le16(frame + 8);
    RAM_U16(GX9_SCALED_RAM_BASE + word_idx * 2u) = word_val;
    return gx9_usb_reply_ack(frame, 0u);
}

/* @refactored GX9:0x053fb0ec */
u32 gx9_usb_service_7c_unsupported_ack(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;
    return gx9_usb_reply_ack(frame, 2u);
}

/* @refactored GX9:0x053fb0dc */
u32 gx9_usb_service_7d_unsupported_ack(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;
    return gx9_usb_reply_ack(frame, 2u);
}

/* @refactored GX9:0x053fb0cc */
u32 gx9_usb_service_7e_unsupported_ack(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;
    return gx9_usb_reply_ack(frame, 2u);
}

/* @refactored GX9:0x053fb3c0 */
u32 gx9_usb_service_80_rom_flag_read(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;
    u8 flag_byte = RAM_U8(GX9_ROM_FLAG_BYTE_ADDR);
    return gx9_usb_reply_build(frame, 8u, 0u, 0x81u, 1u, &flag_byte);
}

/* @refactored GX9:0x053faf7e */
u32 gx9_usb_service_8e_nand_bad_block_query(u8 *frame) {
    void *scan_buf = PTR32(GX9_USB_SVC8E_SCAN_BUF);
    s16 good_a = 0;
    s16 bad_a = 0;
    s16 good_b = 0;
    s16 bad_b = 0;

    gx9_usb_veneer_memzero_aligned(scan_buf, 0xc00u);
    gx9_usb_veneer_nand_scan_bad_blocks(scan_buf, &good_a, &bad_a);
    gx9_usb_veneer_nand_scan_bad_blocks(scan_buf, &good_b, &bad_b);

    if (good_a != good_b || bad_a != bad_b) {
        gx9_usb_veneer_nand_scan_bad_blocks(scan_buf, &good_a, &bad_a);
        if (good_a != good_b || bad_a != bad_b) {
            good_a = -1;
            bad_a = -1;
        }
    }

    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    s16 reply[2];
    reply[0] = good_a;
    reply[1] = bad_a;
    return gx9_usb_reply_build(frame, 8u, 0u, 0x8fu, 4u, reply);
}

/* @refactored GX9:0x053fb3e8 */
u32 gx9_usb_service_92_ext_query(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    u8 out_byte = 0u;
    s32 rc = gx9_usb_veneer_svc92_ext_query((u32)read_le16(frame + 4), &out_byte);
    if (rc < 0) {
        return gx9_usb_reply_ack(frame, 3u);
    }
    return gx9_usb_reply_build(frame, 8u, 0u, 0x93u, 1u, &out_byte);
}

/* @refactored GX9:0x053fb214 */
u32 gx9_usb_service_94_selected_word_read(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    u8 selector = frame[4];
    u16 value = 0u;

    if (selector == 9u) {
        value = RAM_U16(GX9_SETTINGS_SVC94_WORD9_BASE + 2u);
    } else if (selector >= 0xa0u && selector <= 0xa7u) {
        value = RAM_U16(GX9_SETTINGS_SVC94_ADJ_BASE + (u32)(selector - 0xa0u) * 2u);
    } else if (selector <= 8u) {
        switch (selector) {
        case 0u:
            value = RAM_U16(GX9_SETTINGS_BANK0_BASE + 0xb820u);
            break;
        case 1u:
            value = RAM_U16(GX9_SETTINGS_BANK0_BASE + 0xb822u);
            break;
        case 2u:
            value = RAM_U16(GX9_SETTINGS_SVC72_FLAG_ADDR);
            break;
        case 3u:
            value = RAM_U16(GX9_SETTINGS_BANK0_BASE + 0xb824u);
            break;
        case 4u:
            value = RAM_U16(GX9_SETTINGS_SVC94_SEL4_ADDR);
            break;
        case 5u:
            value = RAM_U16(GX9_SETTINGS_BANK0_BASE + 0xb826u);
            break;
        case 6u:
            value = RAM_U16(GX9_SETTINGS_BANK0_BASE + 0xb828u);
            break;
        case 7u:
            value = RAM_U16(GX9_SETTINGS_BANK0_BASE + 0xb82au);
            break;
        case 8u:
            value = RAM_U16(GX9_SETTINGS_BANK0_BASE + 0xb82cu);
            break;
        default:
            break;
        }
    }

    u8 reply[2];
    write_le16(reply, value);
    return gx9_usb_reply_build(frame, 8u, 0u, 0x36u, 2u, reply);
}

/* @refactored GX9:0x053fb12c */
u32 gx9_usb_service_96_selected_word_write(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    u16 selector = read_le16(frame + 4);
    u16 value = read_le16(frame + 6);

    if (selector == 9u) {
        RAM_U16(GX9_SETTINGS_SVC94_WORD9_BASE + 2u) = value;
    } else if (selector >= 0xa0u && selector <= 0xa7u) {
        RAM_U16(GX9_SETTINGS_SVC94_ADJ_BASE + (u32)(selector - 0xa0u) * 2u) = value;
    } else {
        value = 0u;
    }

    u8 reply[2];
    write_le16(reply, value);
    return gx9_usb_reply_build(frame, 8u, 0u, 0x36u, 2u, reply);
}

/* @refactored GX9:0x053fb4e0 */
u32 gx9_usb_service_9b_abs_halfword_read(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    if (RAM_U8(GX9_USB_SVC_CTX_BASE) == 0u) {
        u32 addr = read_le32(frame + 4);
        u16 val = RAM_U16(addr);
        u8 reply[2];
        write_le16(reply, val);
        return gx9_usb_reply_build(frame, 8u, 0u, 0x36u, 2u, reply);
    }

    u8 err_status = 1u;
    return gx9_usb_reply_build(frame, 8u, 0u, 1u, 1u, &err_status);
}

/* @refactored GX9:0x053fb4ae */
u32 gx9_usb_service_9c_abs_halfword_write(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    u32 addr = read_le32(frame + 4);
    u16 val = read_le16(frame + 8);
    RAM_U16(addr) = val;
    return gx9_usb_reply_ack(frame, 0u);
}

/* @refactored GX9:0x053fabe8 */
u32 gx9_usb_service_a2_shadow_selector(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;

    u16 mapped;
    switch (frame[4]) {
    case 0u:
        mapped = 1u;
        break;
    case 1u:
        mapped = 2u;
        break;
    case 2u:
        mapped = 3u;
        break;
    case 3u:
        mapped = 4u;
        break;
    default:
        mapped = 0u;
        break;
    }

    RAM_U16(GX9_SETTINGS_SVC_A2_BASE + 0x2e0u) = mapped;
    return gx9_usb_reply_ack(frame, 0u);
}

/* @refactored GX9:0x053fabd2 */
u32 gx9_usb_service_d0_ctrl_flag(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;
    RAM_U16(GX9_SYS_MODE_BLOCK_BASE + 0x64u) = (u16)frame[4];
    return gx9_usb_reply_ack(frame, 0u);
}

/* @refactored GX9:0x053fabb8 */
u32 gx9_usb_service_d1_ctrl_flag(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;
    RAM_U16(GX9_SYS_MODE_BLOCK_BASE + 0x60u) = (u16)(frame[4] | 0x80u);
    return gx9_usb_reply_ack(frame, 0u);
}

/* @refactored GX9:0x053fab9e */
u32 gx9_usb_service_d2_ctrl_flag(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;
    RAM_U16(GX9_SYS_MODE_BLOCK_BASE + 0x62u) = (u16)(frame[4] | 0x80u);
    return gx9_usb_reply_ack(frame, 0u);
}

/* @refactored GX9:0x053fab84 */
u32 gx9_usb_service_d3_ctrl_flag(u8 *frame) {
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 2u) = 3u;
    RAM_U16(GX9_USB_PHASE_BLOCK_BASE + 4u) = 2u;
    RAM_U16(GX9_SYS_MODE_BLOCK_BASE + 0x66u) = (u16)(frame[4] | 0x80u);
    return gx9_usb_reply_ack(frame, 0u);
}

/* ========================================================================== */
/* Section 8: Master 256-Opcode GX9 Service Frame Dispatcher                  */
/* ========================================================================== */

/* @refactored GX9:0x053fbd16 */
u32 gx9_usb_service_dispatch(u8 *frame) {
    u16 opcode = RAM_U16(GX9_USB_SVC_CTX_BASE + 8u);

    switch (opcode) {
    /* 10 immediate-return opcodes (no reply built) */
    case 0x00u: case 0x01u: case 0x3du: case 0x5bu:
    case 0x67u: case 0x69u: case 0x6bu: case 0x6cu: case 0x6du: case 0x6eu:
        return (u32)(uintptr_t)frame;

    /* 38 opcodes routed directly to generic USBMNT constructor */
    case 0x02u: case 0x1fu: case 0x2au: case 0x2cu: case 0x2du:
    case 0x30u: case 0x31u: case 0x32u: case 0x33u: case 0x37u: case 0x39u:
    case 0x40u: case 0x41u: case 0x42u: case 0x44u: case 0x45u: case 0x4cu: case 0x4du:
    case 0x53u: case 0x54u: case 0x55u: case 0x56u: case 0x57u: case 0x58u:
    case 0x61u: case 0x62u: case 0x63u: case 0x64u: case 0x65u: case 0x6au:
    case 0x7bu: case 0x7fu: case 0x83u: case 0x8bu: case 0x95u:
    case 0xa0u: case 0xa1u: case 0xa9u:
        return gx9_usb_service_generic_prepare(frame);

    /* 51 dedicated direct & specialized maintenance opcodes */
    case 0x06u: return gx9_usb_service_06_addr_mode(frame);
    case 0x08u: return gx9_usb_service_08_set_flag(frame);
    case 0x10u: return gx9_usb_service_10_mode_prepare(frame);
    case 0x15u: return gx9_usb_service_15_post_event(frame);
    case 0x28u: return gx9_usb_service_28_full_shutter_prepare(frame);
    case 0x2bu: return gx9_usb_service_2b_half_shutter_prepare(frame);
    case 0x2eu: return gx9_usb_service_2e_audio_mic_ctl(frame);
    case 0x2fu: return gx9_usb_service_2f_nop_ack(frame);
    case 0x34u: return gx9_usb_service_34_shadow_write(frame);
    case 0x35u: return gx9_usb_service_35_shadow_read(frame);
    case 0x38u: return gx9_usb_service_38_stored_word_read(frame);
    case 0x3au: return gx9_usb_service_3a_bank_metadata(frame);
    case 0x3eu:
        if (RAM_U16(GX9_SETTINGS_8K_MODE_FLAG) == 1u) {
            return gx9_usb_service_3e_bank_block_8k_read(frame);
        }
        return gx9_usb_service_3e_bank_page_1k_read(frame);
    case 0x46u: return gx9_usb_service_46_mmio_read(frame);
    case 0x47u: return gx9_usb_service_47_mmio_write(frame);
    case 0x48u: return gx9_usb_service_48_mem_rw_readback(frame);
    case 0x4au: return gx9_usb_service_4a_mem_write_ack(frame);
    case 0x4bu: return gx9_usb_service_4b_param_ctl(frame);
    case 0x5au: return gx9_usb_service_5a_stage_preserve_ranges(frame);
    case 0x5cu: return gx9_usb_service_5c_mem_range_read_1k(frame);
    case 0x5eu: return gx9_usb_service_5e_audio_play_ctl(frame);
    case 0x66u:
    case 0x68u: return gx9_usb_service_66_68_staging_or_prepare(frame);
    case 0x70u: return gx9_usb_service_70_rom_word_read(frame);
    case 0x71u: return gx9_usb_service_71_toggle_prepare(frame);
    case 0x72u: return gx9_usb_service_72_prepare(frame);
    case 0x73u: return gx9_usb_service_73_version_words_read(frame);
    case 0x75u: return gx9_usb_service_75_scaled_ram_read(frame);
    case 0x76u: return gx9_usb_service_76_scaled_ram_write(frame);
    case 0x77u: return gx9_usb_service_77_prepare(frame);
    case 0x78u: return gx9_usb_service_78_status_or_prepare(frame);
    case 0x7cu: return gx9_usb_service_7c_unsupported_ack(frame);
    case 0x7du: return gx9_usb_service_7d_unsupported_ack(frame);
    case 0x7eu: return gx9_usb_service_7e_unsupported_ack(frame);
    case 0x80u: return gx9_usb_service_80_rom_flag_read(frame);
    case 0x8eu: return gx9_usb_service_8e_nand_bad_block_query(frame);
    case 0x92u: return gx9_usb_service_92_ext_query(frame);
    case 0x94u: return gx9_usb_service_94_selected_word_read(frame);
    case 0x96u: return gx9_usb_service_96_selected_word_write(frame);
    case 0x9bu: return gx9_usb_service_9b_abs_halfword_read(frame);
    case 0x9cu: return gx9_usb_service_9c_abs_halfword_write(frame);
    case 0xa2u: return gx9_usb_service_a2_shadow_selector(frame);
    case 0xb0u:
    case 0xb2u: return gx9_usb_service_b0_b2_c2_prepare(frame);
    case 0xb4u: return gx9_usb_service_b4_prepare(frame);
    case 0xc0u:
    case 0xc2u: return gx9_usb_service_c0_c2_dispatch(frame);
    case 0xd0u: return gx9_usb_service_d0_ctrl_flag(frame);
    case 0xd1u: return gx9_usb_service_d1_ctrl_flag(frame);
    case 0xd2u: return gx9_usb_service_d2_ctrl_flag(frame);
    case 0xd3u: return gx9_usb_service_d3_ctrl_flag(frame);

    /* Remaining 157 unrecognized opcodes return status 2 (unsupported) */
    default:
        return gx9_usb_reply_unsupported(frame);
    }
}

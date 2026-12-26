/* Readable C11 refactoring of Panasonic Lumix GX9 (v1.4) camera USB consumer,
 * camera-queue 0x5A root workers, Class-3 lens-bridge/trace workers, and
 * supporting µITRON RTOS primitives (cluster: gx9_consumer_and_c3_workers,
 * 116 GX9 entries across program.plaintext.bin, postboot1.plaintext.bin, and
 * postboot5.plaintext.bin).
 *
 * Literal-pool constants, RAM/MMIO addresses, and Thumb TBB jump tables have
 * been resolved directly against the GX9 v1.4 plaintext firmware images
 * (program @ 0x03e80000, postboot1 @ 0x047f0000, postboot5 @ 0x053b0000).
 *
 * Descriptive protocol documentation only; not rebuildable camera firmware.
 */

#include "lumix_usb_common.h"

/* ========================================================================== */
/* GX9 Shared Firmware RAM, EEPROM, Buffer, and Hardware Address Definitions  */
/* ========================================================================== */

/* ARM per-core ISR nest counter array (indexed by MPIDR CPU ID 0..3). */
#define GX9_CPU_ISR_NEST_ARRAY_ADDR         0x000209c0u

/* µITRON4 RTOS kernel tables and dispatch-lock counters. */
#define GX9_RTOS_MAX_TSK_ID_ADDR            0x05ecab44u
#define GX9_RTOS_MAX_DTQ_ID_ADDR            0x05ecab50u
#define GX9_RTOS_DISPATCH_LOCK_ADDR         0x05ed1be0u
#define GX9_RTOS_SCHED_LOCK_B_ADDR          0x05ed1c1cu
#define GX9_RTOS_SCHED_LOCK_A_ADDR          0x05ed1c20u
#define GX9_RTOS_TSK_PTR_TABLE_ADDR         0x062107f4u
#define GX9_RTOS_DTQ_CB_POOL_ADDR           0x062131f0u
#define GX9_RTOS_DTQ_PTR_TABLE_ADDR         0x06214f54u
#define GX9_RTOS_WAIT_TIMEOUT_CB_ADDR       0x041ba12du

/* Shared camera settings, EEPROM mirrors, and subsystem control blocks. */
#define GX9_EEP_BASE_03EA0000               0x03ea0000u
#define GX9_EEP_DIAG_RING_ADDR              0x03ea8880u
#define GX9_EEP_REC_BASE_ADDR               0x03eaf000u
#define GX9_EEP_PIC_MODE_FLAG_ADDR          0x03eaf514u
#define GX9_EEP_POWER_STATE_BASE_ADDR       0x03eb2604u
#define GX9_EEP_POWER_MODE_WORD_ADDR        0x03eb2606u
#define GX9_EEP_REC_GATE_FLAG_ADDR          0x03eb2664u
#define GX9_EEP_SHUTDOWN_BLOCK_ADDR         0x03eb5c00u
#define GX9_EEP_SVC_CLEAR_WORD_ADDR         0x03eb5c08u
#define GX9_EEP_CAL_BASE_03EE0000           0x03ee0000u
#define GX9_EEP_CAL_TABLE_4FE0_ADDR         0x03ee4fe0u
#define GX9_EEP_CAL_FLAG_1E34_ADDR          0x03ee1e34u
#define GX9_EEP_MENU_FLAGS_BASE_ADDR        0x03ef8800u
#define GX9_EEP_MENU_FLAGS_EXT0_ADDR        0x03ef89c0u
#define GX9_EEP_MENU_FLAGS_EXT1_ADDR        0x03ef89c2u
#define GX9_EEP_FLAGS_CHECK_BASE_ADDR       0x03ef88b4u
#define GX9_EEP_CAM_OP_WORD_ADDR            0x03ef88c2u
#define GX9_EEP_SHUTTER_28_ADDR             0x03ef88c4u
#define GX9_EEP_B2_STATE_BASE_ADDR          0x03ef9000u
#define GX9_EEP_CAL_EXT_BASE_03F00000       0x03f00000u
#define GX9_EEP_CAL_EXT_57C0_ADDR           0x03f057c0u
#define GX9_EEP_CAL_SCALE_PAIR_ADDR         0x03f06a00u
#define GX9_EEP_DIAG_LEVEL_MASK_ADDR        0x03f188c2u
#define GX9_EEP_B2_LIMIT_BASE_ADDR          0x03f19000u
#define GX9_EEP_AUDIO_MIC_FLAG_ADDR         0x03f1ae60u

/* Class-3 lens-bridge, trace ring, and staging buffers. */
#define GX9_C3_TRACE_RING_CTX_ADDR          0x05ecb200u
#define GX9_C3_STAGE_CTX_ADDR               0x05ecb45cu
#define GX9_C3_DBG_MODE_FLAG_ADDR           0x05ecb4c4u
#define GX9_C3_DBG_SUB_FLAG_A_ADDR          0x05ecb4c6u
#define GX9_C3_DBG_SUB_FLAG_B_ADDR          0x05ecb4c7u
#define GX9_C3_LENS_READY_CTX_ADDR          0x05ece0a0u
#define GX9_C3_LENS_SERIAL_CTX_ADDR         0x0621a358u
#define GX9_C3_LENS_SERIAL_CB_ADDR          0x04038531u
#define GX9_C3_STAGE_BUF_START_ADDR         0x193ec600u
#define GX9_C3_STAGE_BUF_LIMIT_ADDR         0x19402400u
#define GX9_C3_TRACE_DRAIN_DST_ADDR         0x193d6800u
#define GX9_C3_Q5A_REPLY_CTX_ADDR           0x06355fd0u
#define GX9_C3_Q5A_MSG_BUF_ADDR             0x0738be28u
#define GX9_C3_Q5A_STATE_CTX_ADDR           0x0738ce28u

/* Camera main settings / consumer / OSD / AF / power / USB RAM blocks. */
#define GX9_MAIN_SETTINGS_BASE_ADDR         0x06137c90u
#define GX9_MAIN_SETTINGS_PAGE1_ADDR        0x06138c90u
#define GX9_CAM_USB_CTX_ADDR                0x05ece344u
#define GX9_CAM_USB_ROUTE_CTX_ADDR          0x05ece380u
#define GX9_CAM_CAL_CTRL_BASE_ADDR          0x0634fcb8u
#define GX9_CAM_CAL_SLOT_ARRAY_ADDR         0x0634fc88u
#define GX9_CAM_CAL_SLOT_STATE_ADDR         0x05ecdf2cu
#define GX9_CAM_CAL_STATE_5F9B910_ADDR      0x05f9b910u
#define GX9_CAM_CAL_DATA_BUF_ADDR           0x063507c0u
#define GX9_CAM_CAL_STATUS_WORD_ADDR        0x0635049cu
#define GX9_CAM_CAL_QUERY_OUT_ADDR          0x06350a48u
#define GX9_CAM_CAL_PKT_BUF_ADDR            0x06350c60u
#define GX9_CAM_CAL_MASK_WORD_ADDR          0x06350c78u
#define GX9_CAM_CAL_HW_REG_BASE_ADDR        0x7f083000u
#define GX9_SYS_MODE_BLOCK_ADDR             0x06126b28u
#define GX9_SYS_CAL_DATA_10B_ADDR           0x06127c1eu
#define GX9_PENDING_SETTINGS_CTX_ADDR       0x06128f4cu
#define GX9_KEY_STATE_TEMPLATE_ADDR         0x0612a210u
#define GX9_DRIVE_MODE_CTX_ADDR             0x0612a264u
#define GX9_REC_FORMAT_CTX_ADDR             0x0612a3a4u
#define GX9_REC_FORMAT_FLAG_CTX_ADDR        0x0612b120u
#define GX9_AF_TRANSITION_SCRATCH_ADDR      0x0612b110u
#define GX9_AF_MODE_CTX_ADDR                0x05ec7090u
#define GX9_UI_REFRESH_CTX_ADDR             0x05ec7128u
#define GX9_REC_MODE_CTX_ADDR               0x05ec6b20u
#define GX9_MODE_SLOT_BASE_ADDR             0x05ec69a0u
#define GX9_MODE_SLOT_IDLE_REF_ADDR         0x05ec69acu
#define GX9_SERVICE_PARAM_CTX_ADDR          0x05ec6c2cu
#define GX9_DEFERRED_ACT_CTX_ADDR           0x05ec6cdcu
#define GX9_KEY_PRESSED_MASK_CTX_ADDR       0x05ec6eb4u
#define GX9_MEDIA_READY_STATE_ADDR          0x05ec75acu
#define GX9_POWER_OFF_CTX_ADDR              0x05ec92c0u
#define GX9_DEFERRED_KICK_CTX_ADDR          0x05ec92f4u
#define GX9_CAM_USB_ACTIVE_CTX_ADDR         0x05ec9844u
#define GX9_HW_CTRL_FLAG_ADDR               0x05eca8fcu
#define GX9_HW_CTRL_GATE_ADDR               0x05eca9c4u
#define GX9_DIAG_LAST_CODE_CTX_ADDR         0x05eccb1cu
#define GX9_DIAG_HISTORY_RING_ADDR          0x06294290u
#define GX9_OSD_FLAGS_CTX_ADDR              0x05ec0b50u
#define GX9_OSD_FLAGS_BYTES_ADDR            0x05f15008u
#define GX9_OSD_FLAGS_DESC_TABLE_ADDR       0x0436c880u
#define GX9_B2_STATE_CTX_ADDR               0x05ec0b20u
#define GX9_SVC_HW_FLAG_ADDR                0x05ec661cu
#define GX9_AF_QUEUE_FLAGS_ADDR             0x0614cb44u
#define GX9_AF_FRAME_BUF_ADDR               0x0614d780u
#define GX9_TIMER_SLOT_POOL_ADDR            0x0614e228u
#define GX9_GYRO_CTX_PTR_ADDR               0x05ec4c28u
#define GX9_GYRO_RD_PTR_ADDR                0x05ec4c6cu
#define GX9_GYRO_WR_PTR_ADDR                0x05ec4c70u
#define GX9_GYRO_CMD_COUNT_ARRAY_ADDR       0x0656a864u
#define GX9_AUDIO_STATE_IDX_ADDR            0x05ec31b8u
#define GX9_AUDIO_LOCK_ID_PTR_ADDR          0x0458fc10u
#define GX9_AUDIO_HANDLER_TABLE_ADDR        0x0443c288u
#define GX9_SYS_RESET_STATE_ADDR            0x05ec1a68u
#define GX9_SYS_RESET_CTX_ADDR              0x05f17da0u

/* Postboot5 USB mailbox ring and command contexts. */
#define GX9_PB5_MBX76_RING_IDX_ADDR         0x089b85fcu
#define GX9_PB5_MBX_TX_IDX_CTX_ADDR         0x089b8600u
#define GX9_PB5_MBX76_RING_BASE_ADDR        0x08aa6fa4u
#define GX9_PB5_MBX_TX_BUF_BASE_ADDR        0x08aa7108u
#define GX9_PB5_USB_CMD_CTX_ADDR            0x08aa723cu
#define GX9_PB5_SENDER_TASK_ID_ADDR         0x0458fb00u
#define GX9_PB5_USB_BULK_IN_BUF_ADDR        0x1940ac00u

/* ========================================================================== */
/* Local Helper Structs                                                       */
/* ========================================================================== */

/* 20-byte GX9 camera/USB mailbox message envelope. */
typedef struct {
    u32 dst_or_tag;     /* +0x00: destination queue / reply tag */
    u32 sender_task;    /* +0x04: sender task ID (0x2f, 0x30, 0x6b, 0xe8, 0x2001, ...) */
    u32 event_id;       /* +0x08: event code */
    u32 payload;        /* +0x0c: inline scalar or payload pointer */
    u32 msg_class;      /* +0x10: class / dispatch flag (0, 1, or 2) */
} gx9_mbx_envelope_t;

/* 36-byte µITRON4 Data Queue (DTQ) control block (pool @ 0x062131f0). */
typedef struct {
    u32 attr;           /* +0x00: DTQ attributes (0 = TA_TFIFO, non-zero = TA_TPRI) */
    u32 capacity;       /* +0x04: max element count */
    u32 user_buf;       /* +0x08: caller-supplied buffer (0 if kernel-allocated) */
    u32 ring_buf;       /* +0x0c: active 32-bit element ring buffer address */
    u32 tail_idx;       /* +0x10: write cursor */
    u32 head_idx;       /* +0x14: read cursor */
    u32 count;          /* +0x18: queued element count */
    u32 recv_wait_head; /* +0x1c: circular doubly-linked list of waiting receivers */
    u32 send_wait_head; /* +0x20: circular doubly-linked list of waiting senders */
} gx9_rtos_dtq_cb_t;

/* 12-byte µITRON4 DTQ creation parameter block (T_CDTQ). */
typedef struct {
    u32 attr;           /* +0x00: attribute bits (bit 0 only) */
    u32 capacity;       /* +0x04: queue depth in 32-bit words */
    u32 buf_addr;       /* +0x08: optional static buffer address */
} gx9_rtos_cdtq_t;

/* 20-byte µITRON4 task creation parameter block (T_CTSK). */
typedef struct {
    u32 attr;           /* +0x00: task attribute bits (bits 0..1 only) */
    u32 exinf;          /* +0x04: extended info */
    u32 entry_pc;       /* +0x08: task entry pointer (must be non-zero) */
    u32 priority;       /* +0x0c: task priority (1..0x1ff) */
    u32 stack_size;     /* +0x10: stack size in bytes (>= 200) */
} gx9_rtos_ctsk_t;

/* 20-byte postboot5 USB command queue descriptor. */
typedef struct {
    u32 buf_addr;       /* +0x00 */
    u32 aux_word;       /* +0x04 */
    u32 cmd_len;        /* +0x08 */
    u32 extra;          /* +0x0c */
    u32 status;         /* +0x10 */
} gx9_pb5_usb_cmd_t;

/* ========================================================================== */
/* External CPU / RTOS / Firmware Callee Declarations                         */
/* ========================================================================== */

/* ARM CPU intrinsics modeled as helper externs. */
extern void gx9_arm_irq_disable(void);
extern void gx9_arm_irq_enable(void);
extern u32  gx9_arm_read_mpidr(void);
extern void gx9_arm_preload_data(const void *addr);

/* Reviewed sibling GX9 functions (in gx9_native_usb_* files). */
extern u32  gx9_ext_0406c82e_c3_request(u32 mode, u32 msg_ptr);
extern u32  gx9_ext_0406c902_c3_b0_request(u32 msg_ptr);
extern u32  gx9_ext_0406c974_c3_validator(u32 msg_ptr);
extern void gx9_ext_0416fa08_cam_q_usb_root(u32 payload);
extern void gx9_ext_041f133c_cons_flag16_check_cb(void);
extern void gx9_ext_041f2db6_cons_trace_ring_write(u32 a0, u32 a1, u32 a2, u32 a3);
extern void gx9_ext_053f7b8c_usb_submit_bulk_in(u32 buf_addr, u32 len);
extern void gx9_ext_053fbf64_usb_reply_get_buf(u32 *out_buf, u32 *out_len);

/* RTOS kernel & memory primitives outside this cluster. */
extern u32  gx9_ext_03fc2a24_rtos_task_init_cb(u32 tsk_id, const gx9_rtos_ctsk_t *pk_ctsk);
extern void gx9_ext_0405f0f4_rtos_waitq_insert_prio(u32 *q_head, u32 node_addr);
extern void gx9_ext_04074dd8_rtos_task_block_and_sched(u32 tcb_addr);
extern void gx9_ext_041b1c2c_rtos_spinunlock_irq(u32 saved_state);
extern void gx9_ext_041b4cb4_bzero(void *dst, u32 len);
extern void gx9_ext_041b4d08_memcpy_small(void *dst, const void *src, u32 len);
extern u32  gx9_ext_041ba0ea_rtos_current_tcb(void);
extern u32  gx9_ext_041ba1e2_rtos_kernel_alloc(u32 bytes);
extern s32  gx9_ext_041d1688_rtos_clr_flg(u32 flgid, u32 clrptn);
extern s32  gx9_ext_041e347c_rtos_rel_mpf(u32 mpfid, void *blk);
extern s32  gx9_ext_041eb438_rtos_trcv_dtq(u32 dtqid, u32 *out_data, s32 timeout);
extern s32  gx9_ext_041fa0ac_rtos_get_tid(u32 *out_tid);
extern s32  gx9_ext_0420039c_rtos_twai_flg(u32 flgid, u32 waiptn, u32 wfmode,
                                           u32 *out_flgptn, s32 timeout);
extern s32  gx9_ext_0420719c_rtos_tget_mpf(u32 mpfid, void *out_blk_ptr, s32 timeout);
extern void gx9_ext_042262c4_rtos_task_wakeup(u32 tcb_addr);
extern u32  gx9_ext_04326460_rtos_spinlock_irq(void);
extern u64  gx9_ext_04326724_rtos_check_ctx(void);
extern void gx9_ext_043269ec_rtos_reschedule(void);
extern void gx9_ext_048b08dc_pb5_post_mbx_envelope(u32 mbx_id, u32 env_addr, u32 dst_q,
                                                   u32 src_task, u32 event_id, u32 flags,
                                                   u32 payload);
extern void gx9_ext_053ea84c_pb5_memcpy(u32 dst, u32 src, u32 len);

/* Camera queue 0x5A / primary & secondary event dispatch callees. */
extern void gx9_ext_03f6d67e_cam_ev02_handler(u32 payload);
extern u32  gx9_ext_03f778dc_cam_task2b_handler(const gx9_mbx_envelope_t *msg);
extern u32  gx9_ext_03f77b8c_cam_task6b_handler(const gx9_mbx_envelope_t *msg);
extern void gx9_ext_03fc5cf8_q5a_subinit_4(void);
extern u32  gx9_ext_04003120_sensor_param_read(u32 param_id, const void *cfg_buf, u32 out_addr);
extern void gx9_ext_04003bf4_sensor_cfg_init(void *cfg_buf);
extern void gx9_ext_04011d82_disp_ctrl_set(u32 mode);
extern u32  gx9_ext_04017df8_rec_format_enabled(void);
extern u32  gx9_ext_04017e6e_rec_res_alt_check(u32 arg);
extern void gx9_ext_0401e030_crop_hw_commit(void);
extern void gx9_ext_04021672_liveview_mode_set(u32 mode);
extern void gx9_ext_04030894_q5a_subinit_3(void);
extern void gx9_ext_04031082_c3_sel_0c_0d(u32 payload, u32 enable);
extern void gx9_ext_040310b4_c3_sel_0e(void);
extern void gx9_ext_040310b8_c3_sel_0f_10(void);
extern void gx9_ext_040310bc_c3_sel_11_12(u32 payload, u32 enable);
extern void gx9_ext_040310c0_c3_sel_13(void);
extern void gx9_ext_040310c4_c3_sel_14(void);
extern void gx9_ext_040385fa_c3_trace_drain_done(u32 byte_count, u32 aux);
extern void gx9_ext_040626a0_c3_sel_19(void);
extern u32  gx9_ext_04063a7c_cal_99_check(void);
extern u32  gx9_ext_04063abe_cal_99_exec(void);
extern void gx9_ext_04063c1a_c3_sel_1a_pre(void);
extern void gx9_ext_04063c2c_c3_sel_1b_pre(void);
extern void gx9_ext_0406dec0_c3_lens_serial_reset(u32 ctx_addr);
extern u32  gx9_ext_04073c3c_audio_log_and_state(u32 level, const char *fmt, ...);
extern void gx9_ext_04073c4e_audio_mic_ctl(u32 enable);
extern u32  gx9_ext_04073d46_audio_get_state(void);
extern u32  gx9_ext_04073d4c_audio_mic_commit(u32 arg);
extern void gx9_ext_040745ea_hw_power_gate(u32 enable);
extern void gx9_ext_040748fe_cam_session_sub_38(u32 arg);
extern void gx9_ext_0407c56e_audio_play_hw_stop(void);
extern void gx9_ext_0407c618_audio_mic_hw_stop(void);
extern void gx9_ext_0407e398_audio_mic_extra_stop(void);
extern u32  gx9_ext_0407e54e_event_flag_test(u32 mask);
extern void gx9_ext_04080898_audio_mutex_lock(u32 lock_id, const char *tag, u32 state, u32 zero);
extern void gx9_ext_040808aa_audio_mutex_unlock(u32 lock_id);
extern void gx9_ext_0409704c_cam_task05_handler(const gx9_mbx_envelope_t *msg);
extern void gx9_ext_040970aa_cam_ev_e841a(u32 payload);
extern void gx9_ext_04097520_rec_mode_notify(u32 active);
extern void gx9_ext_0409755c_deferred_kick_pre(u32 enable);
extern void gx9_ext_04097564_af_mode_pre_zero(u32 zero);
extern u32  gx9_ext_0409f7ca_rec_override_check(void);
extern u32  gx9_ext_040a0294_cam_task_2c_2f_30(const gx9_mbx_envelope_t *msg);
extern void gx9_ext_040a0b7e_af_reset_a(void);
extern void gx9_ext_040a0b84_af_reset_b(void);
extern u32  gx9_ext_040a0b8e_af_frame_calc_param(u32 mode, u32 arg2);
extern void gx9_ext_040a0e02_af_frame_read_state(void *out_a, void *out_b, void *out_c);
extern void gx9_ext_040ab778_q5a_subinit_5(void);
extern void gx9_ext_040aec4c_q5a_subinit_1(void);
extern void gx9_ext_040afddc_q5a_subinit_2(void);
extern u32  gx9_ext_040b5e14_c3_group4_dispatch(u32 selector, const gx9_mbx_envelope_t *msg);
extern u32  gx9_ext_040b6832_c3_group3_dispatch(u32 selector, const gx9_mbx_envelope_t *msg);
extern u32  gx9_ext_040b6dcc_c3_group2_dispatch(u32 selector, const gx9_mbx_envelope_t *msg);
extern void gx9_ext_040be32c_cal_pkt_unpack(u8 op, u32 p1, u32 p2, u32 p3, u32 p4,
                                            u32 p5, u32 p6, u32 p7, void *out_a, void *out_b);
extern s32  gx9_ext_040bf85e_b0_dev_query(u32 code);
extern void gx9_ext_040d770e_diag_ring_commit(void *ring_slot);
extern void gx9_ext_040da038_cal_pkt_prepare(void);
extern u32  gx9_ext_040da03c_cal_pkt_ext_exec(void);
extern void gx9_ext_040df68e_c3_sel_02(void);
extern void gx9_ext_040df6c2_c3_sel_03(void);
extern void gx9_ext_040df6e8_c3_sel_09(void);
extern void gx9_ext_040df6ec_c3_sel_0a(void);
extern void gx9_ext_040e1f74_c3_sel_18(void);
extern void gx9_ext_040e6afc_c3_sel_01(void);
extern void gx9_ext_040e6b3c_c3_sel_05_06(u32 payload, u32 enable);
extern void gx9_ext_040e7164_c3_sel_1a_post(u32 dst_tag);
extern void gx9_ext_040e7174_c3_sel_1b_post(u32 dst_tag);
extern void gx9_ext_040e79e6_touch_bounds_get(u16 aspect_id, u32 mode, u32 *out_min, u32 *out_max);
extern u32  gx9_ext_040eb504_mbx_post_reply(u32 mbx_id, u32 ctx_addr, u32 dst_q, u32 src_task,
                                            u32 event_id, u32 flag, u32 payload);
extern void gx9_ext_0411c7ca_c3_lens_op_trigger(u32 op_id, u32 flag, u32 zero);
extern void gx9_ext_041282b6_q5a_subinit_6(void);
extern void gx9_ext_0412ba70_hw_reg_lock(u32 domain, u32 *saved_state);
extern s8   gx9_ext_0412baaa_hw_reg_read(u32 reg_id);
extern void gx9_ext_0412bb3c_hw_reg_write(u32 reg_id, u8 val);
extern void gx9_ext_0412bb82_hw_reg_sync(void);
extern void gx9_ext_0412bd4a_hw_ctl_read(u32 ch_a, u32 ch_b, u32 *out_val);
extern u32  gx9_ext_0412be00_hw_ctl_write(u32 ch_a, u32 ch_b, const u32 *in_val);
extern void gx9_ext_0412c67c_hw_clk_gate(u32 ch, u32 enable);
extern void gx9_ext_0412ccf6_hw_reg_unlock(u32 domain, const u32 *saved_state);
extern u32  gx9_ext_0413f9a4_key_event_finish(void *key_buf);
extern u32  gx9_ext_04141568_key_release_notify(void *key_buf);
extern void gx9_ext_0414296e_key_stage_c(void *key_buf);
extern void gx9_ext_041429fa_key_stage_b(void *key_buf);
extern void gx9_ext_04142a4a_key_stage_a(void *key_buf);
extern void gx9_ext_041434b6_sys_reset_key_clear(void);
extern u32  gx9_ext_04143514_op7f_cam_state_get(void);
extern void gx9_ext_04143fb2_key_filter_b(void *key_buf);
extern void gx9_ext_0414416c_key_filter_a(void *key_buf);
extern void gx9_ext_041447e6_key_mask_apply(void *key_buf);
extern void gx9_ext_04144838_key_trace_words(u32 w0, u32 w1, u32 w2, u32 w3);
extern void gx9_ext_041448a6_cam_ev_e8001_handler(u32 payload);
extern void gx9_ext_04144bca_key_post_filter(void *key_buf);
extern void gx9_ext_04144efa_cam_ev_e8002_handler(u32 payload);
extern void gx9_ext_0414a57c_sys_reset_mode_notify(u32 mode);
extern u32  gx9_ext_0414a5f2_cam_ev04_check_a(void);
extern u32  gx9_ext_0414a60e_dial_submode_get(void);
extern u32  gx9_ext_0414b0c2_cam_ev_e8438_handler(const gx9_mbx_envelope_t *msg);
extern u32  gx9_ext_041540ec_rec_format_table_get(u32 key, u32 aux);
extern void gx9_ext_04155a68_cam_action_dispatch(u32 code, u32 arg1, u32 arg2);
extern u32  gx9_ext_04155d84_cam_slot_finish_notify(u32 zero, u32 slot_idx);
extern void gx9_ext_0415607a_key_post_hook_b(void);
extern void gx9_ext_04156300_q5a_subinit_0(void);
extern u32  gx9_ext_04169480_cam_op_mode_get(void);
extern u32  gx9_ext_04169712_cam_setting_nibble_set(u8 item_id, u32 val);
extern u32  gx9_ext_0416a33a_cam_setting_nibble_get(u32 item_id);
extern u32  gx9_ext_0416a604_cam_session_prop_get(u8 op_id, u32 prop);
extern void gx9_ext_0416a74a_cam_session_notify(u32 a, u32 op_id, u32 b);
extern void gx9_ext_0416adc2_cam_3006_sub1(u32 arg1, u32 arg2);
extern void gx9_ext_0416b072_cam_session_cleanup_lv(void);
extern void gx9_ext_0416bca2_cam_session_commit(u32 mode);
extern u32  gx9_ext_0416f654_cam_special_mode_active(void);
extern void gx9_ext_0416fd66_b2_item85_step(u32 step);
extern void gx9_ext_0416fe22_b2_item84_step(u32 step);
extern void gx9_ext_0416ff5c_b2_item83_step(u32 step);
extern u32  gx9_ext_0417089a_rec_special_flag_a(void);
extern u32  gx9_ext_041708a2_rec_special_flag_b(void);
extern u32  gx9_ext_041708b6_rec_special_flag_c(void);
extern u32  gx9_ext_04171464_rec_special_state_get(void);
extern void gx9_ext_041718f4_cam_ev_e8006_handler(u32 msg_class, u32 payload);
extern void gx9_ext_04171e98_cam_session_prop_apply(u8 base_val, s8 delta);
extern void gx9_ext_0417aa2e_cam_3006_pre(u32 arg1, u32 one);
extern void gx9_ext_0417b14c_cam_3006_xlate(const u32 *in_blk, u32 *out_blk);
extern void gx9_ext_0417c620_power_off_sub_a(u32 one);
extern u32  gx9_ext_0417e3ac_hw_reg_core_idx(void);
extern u32  gx9_ext_04186294_drive_mode_is_special(void);
extern u32  gx9_ext_041863d6_rec_mode_is_movie_aux(void);
extern u32  gx9_ext_0418640a_dial_mode_is_locked(void);
extern void gx9_ext_0418805c_power_off_sub_b(u32 one);
extern void gx9_ext_041886d4_crop_rect_read(u32 *out_pair);
extern void gx9_ext_04188efc_wb_shift_apply(void);
extern void gx9_ext_041891e0_crop_origin_calc(u32 *out_pair, u16 aspect_id);
extern u16  gx9_ext_04189212_crop_scale_get(void);
extern void gx9_ext_04189f6c_crop_pre_sync(void);
extern u32  gx9_ext_04189fd8_drive_mode_check(u32 arg);
extern u32  gx9_ext_0418a088_cam_3006_filter(u32 a, u32 b, u32 c);
extern void gx9_ext_0418c2dc_cam_ev_e830e_post(void);
extern void gx9_ext_0418c31e_cam_ev_e8310_post(void);
extern void gx9_ext_0418dd58_sys_reset_sub_d(void);
extern void gx9_ext_0418de96_cam_ui_mode_clear(u32 zero);
extern void gx9_ext_0418df66_cam_ev_e8113_post(void);
extern void gx9_ext_0419100e_cam_ev01_sub2_5(void);
extern void gx9_ext_041910da_key_bit9_notify(u32 is_mode3);
extern void gx9_ext_041912fe_cam_ev_e842d_handler(u32 payload);
extern void gx9_ext_04191788_cam_ev01_sub6(void);
extern void gx9_ext_04192394_dial_mode_sync_a(u32 one, u8 a, u8 b);
extern u32  gx9_ext_04192d10_dial_mode_flag_get(u32 dial_mode);
extern void gx9_ext_04192e9a_af_aspect_bounds_get(u16 aspect_id, void *out_bounds);
extern void gx9_ext_041932a6_af_rect_compute(void *out_rect, u16 aspect_id, u16 w, u16 h,
                                             const void *bounds, u32 zero);
extern void gx9_ext_04196752_dial_event_post(u32 code);
extern void gx9_ext_041971c8_rec_mode0_extra_b(void);
extern void gx9_ext_0419aeaa_power_off_sub_c(void);
extern void gx9_ext_0419af2c_cam_ev_e842c_handler(void);
extern u64  gx9_ext_0419b1d8_rec_format_alt_check(void);
extern void gx9_ext_0419d35c_dial_sub_ctl_a(u32 enable);
extern void gx9_ext_0419d382_dial_sub_ctl_b(u32 enable);
extern void gx9_ext_0419d424_dial_sub_ctl_c(u32 zero);
extern void gx9_ext_0419d45a_dial_mode3_pre(void);
extern void gx9_ext_0419d556_dial_mode3_apply(u32 zero, u8 a, u8 b, u8 c);
extern void gx9_ext_0419e042_rec_mode_select_pre(u32 zero);
extern void gx9_ext_0419f300_rec_mode0_extra_a(void);
extern void gx9_ext_0419f44c_dial_mode3_post_a(u32 zero);
extern void gx9_ext_0419f4dc_dial_mode3_post_b(u32 zero);
extern void gx9_ext_041a0864_cam_ev_param_apply(u32 payload);
extern void gx9_ext_041a0874_cam_ev_e830e_apply(u32 w0, u32 w1, u32 w2);
extern void gx9_ext_041a0888_cam_ev_e8312_apply(u32 w0, u32 w1, u32 w2);
extern u32  gx9_ext_041a0c34_rec_quality_resolve(s8 flag, u8 b0, u8 b1);
extern void gx9_ext_041a1268_cam_ev_e830b_apply(u32 val, u32 two, u32 idx);
extern void gx9_ext_041a1aca_rec_mode_prep_flag(u32 one);
extern void gx9_ext_041a2c44_picture_mode_notify(u32 one);
extern void gx9_ext_041a2dfe_sys_reset_sub_b(void);
extern u32  gx9_ext_041a4758_ui_refresh_check(void);
extern void gx9_ext_041a5730_af_frame_finalize(void *state_buf);
extern u32  gx9_ext_041a5988_rec_cond_a(void);
extern u32  gx9_ext_041a59ee_af_cmd_submit(const void *cmd_buf, u32 len, u32 flag);
extern void gx9_ext_041a60f4_sys_reset_sub_a(void);
extern u32  gx9_ext_041a617e_picture_mode_is_valid(u8 dial_mode);
extern u32  gx9_ext_041a65ee_dial_mode3_allowed(void);
extern u32  gx9_ext_041a7d18_rec_cond_b(u32 zero);
extern u32  gx9_ext_041a8a6e_rec_cond_c(void);
extern u32  gx9_ext_041a9324_rec_qual_check_a(u32 qual);
extern s32  gx9_ext_041a9394_rec_submode_alt(u32 mode, u32 zero, s8 flag);
extern u32  gx9_ext_041a93d2_rec_qual_check_b(u32 mode, u32 code);
extern s32  gx9_ext_041a93e8_rec_submode_get(u32 mode, s8 param, s8 *out_flag);
extern u32  gx9_ext_041a9428_rec_qual_check_c(u32 qual);
extern s32  gx9_ext_041a949a_rec_pipeline_resolve(s32 kind, s8 *mode_byte, s8 *out_flag, u32 aux);
extern s32  gx9_ext_041a94de_rec_kind_get(s8 *out_mode_byte);
extern void gx9_ext_041a9532_rec_mode_begin(u32 mode);
extern void gx9_ext_041a9dc4_key_post_hook_c(void);
extern void gx9_ext_041aa02e_cam_session_lv_stop(u32 zero);
extern void gx9_ext_041aa174_cam_ev_e8417_handler(u32 payload);
extern void gx9_ext_041aab34_sys_reset_sub_c(void);
extern u32  gx9_ext_041ab040_rec_secondary_active(void);
extern u32  gx9_ext_041ab05a_rec_primary_active(void);
extern u32  gx9_ext_041ab0b2_osd_flag_lookup(u32 *out_idx, u32 flag_id);
extern u64  gx9_ext_041ab134_osd_flag_mask_recompute(void);
extern void gx9_ext_041ab19c_osd_flag_clear(u32 flag_id);
extern void gx9_ext_041ab218_osd_flag_pulse(u32 flag_id);
extern void gx9_ext_041ad2e8_cam_ev04_prep(void);
extern void gx9_ext_041ad302_cam_slot_cleanup_a(void);
extern void gx9_ext_041ad31a_cam_slot_cleanup_b(u32 slot_idx);
extern void gx9_ext_041ad4ea_cam_ev_e8306_prep(u8 flag);
extern void gx9_ext_041ad5de_osd_flag_deactivate(u16 desc_code);
extern void gx9_ext_041ad68c_cam_task09_handler(const gx9_mbx_envelope_t *msg);
extern u32  gx9_ext_041ad706_rec_hdr_active(void);
extern u32  gx9_ext_041addcc_rec_ext_check_a(void);
extern u32  gx9_ext_041adebc_rec_ext_check_b(void);
extern u32  gx9_ext_041adf22_rec_sub5_check_a(void);
extern u32  gx9_ext_041adf44_rec_sub5_check_b(s8 param, u8 flag);
extern u32  gx9_ext_041adf66_rec_sub5_check_c(s8 param, u8 flag);
extern u32  gx9_ext_041adf88_rec_sub5_check_d(s8 param, u8 flag);
extern u32  gx9_ext_041adfaa_rec_sub6_check_a(void);
extern u32  gx9_ext_041adfcc_rec_sub6_check_b(s8 param, u8 flag);
extern u32  gx9_ext_041adfee_rec_sub6_check_c(s8 param, u8 flag);
extern u32  gx9_ext_041ae010_rec_sub6_check_d(s8 param, u8 flag);
extern u32  gx9_ext_041ae2ac_power_state_set(u32 state);
extern u32  gx9_ext_041ae2c2_power_state_busy(void);
extern void gx9_ext_041ae2c8_power_reason_set(u32 reason_code);
extern u32  gx9_ext_041ae2e6_power_state_get(void);
extern u32  gx9_ext_041ae34e_rec_output_kind_get(void);
extern void gx9_ext_041afb18_cam_ev_e8003_handler(void);
extern void gx9_ext_041afe46_sys_reset_settings_flag(u32 one);
extern u64  gx9_ext_041b01b4_af_mode_eval(u32 mode, u32 cur_target, u32 arg1);
extern void gx9_ext_041b0a02_af_mode_commit_nz(void *scratch);
extern u32  gx9_ext_041b0e5c_af_mode_prep_nz(void *scratch);
extern void gx9_ext_041b0e92_af_mode_commit_z(void *scratch);
extern u32  gx9_ext_041b11be_af_mode_prep_z(void *scratch);
extern void gx9_ext_041b1382_af_mode_sync(void);
extern void gx9_ext_041b1610_cam_ev_2c302_handler(u32 two);
extern void gx9_ext_041b161a_cam_ev_2c301_handler(u32 two);
extern void gx9_ext_041b164c_power_off_sub_d(u32 one);
extern u32  gx9_ext_041b17d6_cam_ev04_check_b(void);
extern void gx9_ext_041b17f4_cam_ev04_cleanup(void);
extern u32  gx9_ext_041b265c_op7f_mode0_ready(u32 one);
extern void gx9_ext_041b2742_cam_ev_e8306_commit(u32 a, u32 b, u8 c);
extern u32  gx9_ext_041b2eb6_ui_refresh_alt_ready(void);
extern void gx9_ext_041b6194_c3_sel_04(void);
extern void gx9_ext_041b61e0_c3_sel_07(void);
extern void gx9_ext_041b61e6_c3_sel_08(void);
extern u32  gx9_ext_041d9c80_audio_test_play_ctl(u32 a0, u32 a1, u32 a2, u32 a3, u32 a4, u32 a5);
extern void gx9_ext_041f2ce4_diag_trace_emit(u32 tagged_code);
extern void gx9_ext_041fde3e_dial_post_sync_a(void);
extern void gx9_ext_0420d28c_cam_ev_e8303_handler(const gx9_mbx_envelope_t *msg);
extern void gx9_ext_0420d4fa_cam_ev_e8304_handler(void);
extern void gx9_ext_0420d588_cam_ev_e8305_handler(void);
extern void gx9_ext_0421bef8_cam_ev_e841b_handler(u32 payload);
extern u32  gx9_ext_0421bf42_cam_ev_e841d_handler(u32 payload);
extern void gx9_ext_0421f448_cam_trace_log(u32 tag_code);
extern void gx9_ext_04225bfe_settings_flush_commit(u32 ctx_addr);
extern void gx9_ext_0422603e_power_off_wait_done(void);
extern u32  gx9_ext_04226054_power_off_query_flag(void);
extern u32  gx9_ext_0423011e_rec_alt_source_check(void);
extern void gx9_ext_04237412_service_hw_prep(void);
extern void gx9_ext_04237460_rtc_time_write(const void *rtc_buf, u32 zero);
extern u32  gx9_ext_0423781c_rtc_time_validate(const void *rtc_buf);
extern void gx9_ext_042414b4_power_off_dial_clear(void);
extern u8   gx9_ext_042415ac_dial_mode_resolve(u8 cur_dial, u32 req_mode, u32 *out_sub);
extern void gx9_ext_04241ad4_cam_state_notify_b(u32 one, u32 zero);
extern void gx9_ext_04248072_cam_op_8b_cleanup(void);
extern void gx9_ext_0425134c_cam_ev_e830f_handler(u32 payload);
extern void gx9_ext_04251554_cam_ev_e8313_handler(void);
extern void gx9_ext_042515d6_cam_ev_e8314_handler(void);
extern u32  gx9_ext_04251708_cam_task0e_handler(const gx9_mbx_envelope_t *msg);
extern void gx9_ext_04251760_sys_reset_sub_e(u32 zero);
extern u32  gx9_ext_04253290_cam_task_e9_handler(const gx9_mbx_envelope_t *msg);
extern u32  gx9_ext_04255302_cal_64_exec(u32 zero);
extern void gx9_ext_0425865e_rec_mode_prep_b(u32 zero);
extern void gx9_ext_0425866e_rec_mode_fail_hook(void);
extern s32  gx9_ext_04258696_rec_mode_gate(u32 enable);
extern u32  gx9_ext_04259006_rec_mode_commit_cfg(const void *cfg_buf, u32 flags);
extern void gx9_ext_04259a28_key_post_hook_a(void);
extern void gx9_ext_04259e30_cam_ev_e8601_handler(u32 payload);
extern void gx9_ext_04259e72_cam_ev_e8602_handler(void);
extern void gx9_ext_0425b504_power_off_clear_aux(void);
extern void gx9_ext_0425b7fa_cam_task0b_handler(const gx9_mbx_envelope_t *msg);
extern u32  gx9_ext_042604fa_rec_usb_mode_check(void);
extern void gx9_ext_04261f08_settings_flush_notify(u8 a, u8 b);
extern u64  gx9_ext_0426273e_timer_now_ticks(void);
extern u8  *gx9_ext_042627c6_timer_slot_find(void);
extern void gx9_ext_04265732_cam_ev_e841e_handler(u32 arg);
extern void gx9_ext_042657b0_cam_task_b4_handler(const gx9_mbx_envelope_t *msg);
extern void gx9_ext_0426b940_crop_post_sync(void);
extern void gx9_ext_0426bbe0_dial_post_sync_b(void);
extern u32  gx9_ext_0426bdee_rec_aux_flag_b(void);
extern u32  gx9_ext_0426be72_cam_slot_busy_check(void);
extern void gx9_ext_0426bef2_cam_payload_free(u32 payload_ptr);
extern u32  gx9_ext_04274e3a_rec_aux_flag_a(void);
extern u8   gx9_ext_0427ef6c_pic_mode_map_b(u32 pic_mode, s32 idx);
extern u8   gx9_ext_0427efb2_pic_mode_map_a(u8 dial_mode);
extern void gx9_ext_0427f106_pic_mode_table_apply(u8 dial_mode, u32 pic_mode, u32 out_addr, s32 idx);
extern void gx9_ext_0427fea2_cam_ev_e8410_handler(u32 payload);
extern void gx9_ext_0427ffda_rec_mode_post_commit(void);
extern u32  gx9_ext_042b4ae2_cam_ev_range_handler(u32 event_id, u32 payload);
extern void gx9_ext_042b4ef0_cam_state_notify_a(u32 one, u32 zero);
extern void gx9_ext_042f2210_cam_slot_cleanup_c(u32 slot_idx);
extern void gx9_ext_053f77e0_pb5_usb_cmd_notify(u32 code, u32 arg);
extern void gx9_ext_053f7b4c_pb5_usb_state_set(u32 state);
extern void gx9_ext_053f7ecc_pb5_usb_cbw_handle(u32 buf_addr, u32 cmd_len);
extern s32  gx9_ext_053fbeee_pb5_usb_vendor_parse(u32 buf_addr, u32 cmd_len);
extern u32  gx9_ext_053fbf88_pb5_usb_get_msg_ptr(void);
extern u32  gx9_ext_053fbf8e_pb5_usb_get_route_kind(void);
extern u32  gx9_ext_053fbf94_pb5_usb_get_route_event(void);

/* ========================================================================== */
/* Forward Declarations (Internal Cluster Functions)                          */
/* ========================================================================== */

u32  gx9_cpu_irq_disable(void);
u32  gx9_cpu_irq_restore(u32 saved_irq);
u32  gx9_rtos_get_isr_nest_level(void);
u32  gx9_rtos_in_isr_context(void);
u32  gx9_rtos_dtq_init_cb(u32 dtq_id, const gx9_rtos_cdtq_t *pk_cdtq);
u32  gx9_rtos_dtq_send_timed_core(u32 dtq_id, u32 data, u32 timeout);
u32  gx9_rtos_dtq_send_timed(u32 dtq_id, u32 data, s32 timeout);
u32  gx9_rtos_dtq_send_blocking(u32 dtq_id, u32 data);
u32  gx9_rtos_dtq_send_veneer(u32 dtq_id, u32 data);
u32  gx9_rtos_dtq_recv_timed_core(u32 dtq_id, u32 *out_data, u32 timeout);
u32  gx9_memcpy(void *dst, const void *src, u32 len);
u32  gx9_mbx_post_envelope_timed(u32 dst_dtq, u32 sender_queue, u32 sender_task, u32 msg_class,
                                 u32 event_id, u32 payload, u32 timeout);
u32  gx9_mbx_recv_envelope_timed(u32 dtq_id, void *out_env, u32 timeout);
u32  gx9_usb_sync_gate_wait(void);
u32  gx9_postboot5_post_mbx_envelope(u32 dst_dtq, u32 event_id, u32 payload);
u32  gx9_diag_log_error(u32 err_code);
u32  gx9_c3_submit_mode3_request(u32 msg_ptr);
u32  gx9_c3_trace_ring_init(u32 ring_size, u32 ring_base);
u32  gx9_c3_trace_ring_drain(u32 dst_addr);
u32  gx9_c3_staging_buf_append(u32 src_addr, u32 len);
u32  gx9_c3_trace_capture_start(void);
u32  gx9_c3_group1_selector_dispatch(u32 selector, const gx9_mbx_envelope_t *msg);
u32  gx9_c3_selector_router(u32 selector, const gx9_mbx_envelope_t *msg);
u32  gx9_c3_event_to_selector_map(const gx9_mbx_envelope_t *msg);
u32  gx9_cam_event_primary_dispatch(const gx9_mbx_envelope_t *msg);
u32  gx9_cam_sensor_param_query(u32 param_id, u32 out_addr);
u32  gx9_cam_slot_count_matching(u32 target_state);
u32  gx9_cam_usb_cal_ext_handler(u32 cmd_code, u32 req_addr, u32 reply_addr, u32 reply_len_addr);
u32  gx9_cam_usb_cal_ext_trampoline(u32 cmd_code, u32 req_addr, u32 reply_addr, u32 reply_len_addr);
u32  gx9_cam_gyro_cmd_enqueue(u32 cmd_id, u32 arg1, u32 arg2, u32 arg3);
u32  gx9_cam_gyro_read_bank0(u32 *out_x, u32 *out_y, u32 *out_z);
u32  gx9_cam_gyro_read_bank1(u32 *out_x, u32 *out_y, u32 *out_z);
u32  gx9_cam_gyro_read_bank2(u32 *out_x, u32 *out_y, u32 *out_z);
u32  gx9_cons_event_flag_wait(u32 wait_mask, u32 timeout_units);
u32  gx9_cons_event_flag_clear(u32 clear_mask);
u32  gx9_cons_deferred_action_request(u32 action_id);
u32  gx9_cons_deferred_action_kick(u32 action_id);
u32  gx9_cons_rec_mode_commit(void);
u32  gx9_cons_osd_flag_enable(u32 flag_id);
u32  gx9_cons_settings_dirty_mark(void);
u32  gx9_cons_mode_slot_is_idle(void);
u32  gx9_cons_service_hw_clear_bit1(void);
u32  gx9_cons_ui_refresh_trigger(void);
u32  gx9_cons_picture_mode_apply(u32 pic_mode, u32 skip_global_mirror);

/* ========================================================================== */
/* Section 1: Low-Level CPU, µITRON4 RTOS (DTQ / Task / ISR), and Mem/Str Ops */
/* ========================================================================== */

/* Shared µITRON4 helper: unlink a waiting task TCB from its circular wait list
 * and wake it up (direct handoff for DTQ send/receive). */
static void gx9_rtos_unlink_and_wake_waiter(u32 tcb_addr, u32 *saved_lock_ptr) {
    u32 list_head_ptr = RAM_U32(tcb_addr + 0x120u);
    if (list_head_ptr != 0u) {
        u32 node_addr = tcb_addr + 0x118u;
        u32 prev_addr = RAM_U32(tcb_addr + 0x11cu);
        if (prev_addr == node_addr) {
            RAM_U32(list_head_ptr) = 0u;
        } else {
            u32 next_addr = RAM_U32(node_addr);
            RAM_U32(prev_addr) = next_addr;
            RAM_U32(next_addr + 4u) = prev_addr;
            if (RAM_U32(list_head_ptr) == node_addr) {
                RAM_U32(list_head_ptr) = prev_addr;
            }
        }
        RAM_U32(tcb_addr + 0x120u) = 0u;
    }

    RAM_U32(tcb_addr + 0x110u) = 0u;
    RAM_U32(tcb_addr + 0x108u) = 0u;
    RAM_U32(tcb_addr + 0x6cu)  = 0u;
    RAM_U32(tcb_addr + 0x104u) = 0u;
    RAM_U32(tcb_addr + 0x100u) = 0u;

    if (RAM_U32(tcb_addr + 0xecu) == 0x0cu) {
        RAM_U32(tcb_addr + 0xecu) = 8u;
    } else {
        RAM_U32(tcb_addr + 0xecu) = 2u;
        RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) += 1u;
        gx9_ext_041b1c2c_rtos_spinunlock_irq(*saved_lock_ptr);
        gx9_ext_042262c4_rtos_task_wakeup(tcb_addr);
        *saved_lock_ptr = gx9_ext_04326460_rtos_spinlock_irq();
    }
}

/* Shared µITRON4 helper: enqueue a task onto a FIFO circular wait list. */
static void gx9_rtos_waitq_append_fifo(u32 q_head_field_addr, u32 tcb_addr) {
    u32 node_addr = tcb_addr + 0x118u;
    u32 cur_head = RAM_U32(q_head_field_addr);
    if (cur_head == 0u) {
        RAM_U32(node_addr)      = node_addr;
        RAM_U32(node_addr + 4u) = node_addr;
        RAM_U32(q_head_field_addr) = node_addr;
    } else {
        u32 next_addr = RAM_U32(cur_head);
        RAM_U32(node_addr)      = next_addr;
        RAM_U32(node_addr + 4u) = cur_head;
        RAM_U32(next_addr + 4u) = node_addr;
        RAM_U32(cur_head)       = node_addr;
    }
    RAM_U32(tcb_addr + 0x120u) = q_head_field_addr;
}

/* @refactored GX9:0x041b1b4c */
u32 gx9_cpu_irq_disable(void) {
    gx9_arm_irq_disable();
    return 0u;
}

/* @refactored GX9:0x041b1b58 */
u32 gx9_cpu_irq_restore(u32 saved_irq) {
    if (saved_irq == 0u) {
        gx9_arm_irq_enable();
    }
    return saved_irq;
}

/* @refactored GX9:0x04326434 */
u32 gx9_rtos_get_isr_nest_level(void) {
    u32 core_id;

    gx9_arm_irq_disable();
    core_id = gx9_arm_read_mpidr() & 3u;
    return RAM_U32(GX9_CPU_ISR_NEST_ARRAY_ADDR + core_id * 4u);
}

/* @refactored GX9:0x040e8618 */
u32 gx9_rtos_in_isr_context(void) {
    return (gx9_rtos_get_isr_nest_level() != 0u) ? 1u : 0u;
}

/* @refactored GX9:0x03fb9b60 */
u32 gx9_rtos_dtq_init_cb(u32 dtq_id, const gx9_rtos_cdtq_t *pk_cdtq) {
    gx9_rtos_dtq_cb_t *cb = (gx9_rtos_dtq_cb_t *)PTR32(GX9_RTOS_DTQ_CB_POOL_ADDR + (dtq_id - 1u) * 0x24u);
    u32 ring_buf;

    cb->attr     = pk_cdtq->attr;
    cb->capacity = pk_cdtq->capacity;
    cb->user_buf = pk_cdtq->buf_addr;

    if (pk_cdtq->buf_addr == 0u) {
        ring_buf = gx9_ext_041ba1e2_rtos_kernel_alloc(pk_cdtq->capacity << 2);
        cb->ring_buf = ring_buf;
        if (ring_buf == 0u) {
            return 0xffffffdfu; /* E_NOMEM */
        }
    } else {
        cb->ring_buf = pk_cdtq->buf_addr;
    }

    cb->tail_idx       = 0u;
    cb->head_idx       = 0u;
    cb->count          = 0u;
    cb->recv_wait_head = 0u;
    cb->send_wait_head = 0u;

    RAM_U32(GX9_RTOS_DTQ_PTR_TABLE_ADDR + (dtq_id - 1u) * 4u) = (u32)(uintptr_t)cb;
    return 0u;
}

/* @refactored GX9:0x03fb9bae */
u32 gx9_rtos_dtq_create(s32 dtq_id, const gx9_rtos_cdtq_t *pk_cdtq) {
    u32 core_id;
    u32 status;

    if (dtq_id < 1 || RAM_S32(GX9_RTOS_MAX_DTQ_ID_ADDR) < dtq_id || dtq_id > 0x7ffe) {
        return 0xffffffeeu; /* E_ID */
    }
    if (pk_cdtq == NULL) {
        return 0xffffffefu; /* E_PAR */
    }
    if ((pk_cdtq->attr >> 1) != 0u) {
        return 0xfffffff5u; /* E_RSATR */
    }

    gx9_arm_irq_disable();
    core_id = gx9_arm_read_mpidr() & 3u;
    if (RAM_U32(GX9_CPU_ISR_NEST_ARRAY_ADDR + core_id * 4u) != 0u) {
        u64 ctx = gx9_ext_04326724_rtos_check_ctx();
        if ((u32)ctx != 0u || gx9_rtos_get_isr_nest_level() < 0xf0f0f0f0u) {
            return 0xffffffe7u; /* E_CTX */
        }
    }

    gx9_ext_04326460_rtos_spinlock_irq();
    RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) += 1u;
    gx9_ext_041b1c2c_rtos_spinunlock_irq(0u);

    if (RAM_U32(GX9_RTOS_DTQ_PTR_TABLE_ADDR + ((u32)dtq_id - 1u) * 4u) == 0u) {
        status = gx9_rtos_dtq_init_cb((u32)dtq_id, pk_cdtq);
    } else {
        status = 0xffffffd7u; /* E_OBJ */
    }

    gx9_ext_04326460_rtos_spinlock_irq();
    RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) -= 1u;
    gx9_ext_041b1c2c_rtos_spinunlock_irq(0u);
    return status;
}

/* @refactored GX9:0x03fc2b0c */
u32 gx9_rtos_task_create(s32 tsk_id, const gx9_rtos_ctsk_t *pk_ctsk) {
    u32 core_id;
    u32 status;
    u32 saved_lock;

    if (tsk_id < 1 || RAM_S32(GX9_RTOS_MAX_TSK_ID_ADDR) < tsk_id || tsk_id > 0x7ffe) {
        return 0xffffffeeu; /* E_ID */
    }
    if (pk_ctsk == NULL || pk_ctsk->entry_pc == 0u ||
        pk_ctsk->stack_size < 200u || (pk_ctsk->priority - 1u) > 0x1feu) {
        return 0xffffffefu; /* E_PAR */
    }
    if ((pk_ctsk->attr >> 2) != 0u) {
        return 0xfffffff5u; /* E_RSATR */
    }

    gx9_arm_irq_disable();
    core_id = gx9_arm_read_mpidr() & 3u;
    if (RAM_U32(GX9_CPU_ISR_NEST_ARRAY_ADDR + core_id * 4u) != 0u) {
        u64 ctx = gx9_ext_04326724_rtos_check_ctx();
        if ((u32)ctx != 0u || gx9_rtos_get_isr_nest_level() < 0xf0f0f0f0u) {
            return 0xffffffe7u; /* E_CTX */
        }
    }

    gx9_ext_04326460_rtos_spinlock_irq();
    RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) += 1u;
    gx9_ext_041b1c2c_rtos_spinunlock_irq(0u);

    if (RAM_U32(GX9_RTOS_TSK_PTR_TABLE_ADDR + ((u32)tsk_id - 1u) * 4u) == 0u) {
        status = gx9_ext_03fc2a24_rtos_task_init_cb((u32)tsk_id, pk_ctsk);
    } else {
        status = 0xffffffd7u; /* E_OBJ */
    }

    saved_lock = gx9_ext_04326460_rtos_spinlock_irq();
    RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) -= 1u;
    if (RAM_U32(GX9_RTOS_SCHED_LOCK_A_ADDR) == 0u &&
        RAM_U32(GX9_RTOS_SCHED_LOCK_B_ADDR) == 0u &&
        gx9_rtos_get_isr_nest_level() == 0u &&
        RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) == 0u) {
        RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) += 1u;
        gx9_ext_041b1c2c_rtos_spinunlock_irq(saved_lock);
        gx9_ext_043269ec_rtos_reschedule();
        saved_lock = gx9_ext_04326460_rtos_spinlock_irq();
    }
    gx9_ext_041b1c2c_rtos_spinunlock_irq(saved_lock);
    return status;
}

/* @refactored GX9:0x040ddd88 */
u32 gx9_rtos_dtq_send_timed_core(u32 dtq_id, u32 data, u32 timeout) {
    u32 status = 0u;
    u32 saved_lock = gx9_ext_04326460_rtos_spinlock_irq();
    u32 cb_addr = RAM_U32(GX9_RTOS_DTQ_PTR_TABLE_ADDR + (dtq_id - 1u) * 4u);

    if (cb_addr == 0u) {
        status = 0xffffffd6u; /* E_NOEXS */
    } else {
        gx9_rtos_dtq_cb_t *cb = (gx9_rtos_dtq_cb_t *)PTR32(cb_addr);
        if (cb->recv_wait_head == 0u) {
            if (cb->count < cb->capacity) {
                RAM_U32(cb->ring_buf + cb->tail_idx * 4u) = data;
                cb->count += 1u;
                cb->tail_idx = (cb->tail_idx + 1u) % cb->capacity;
            } else if (timeout == 0u) {
                status = 0xffffffceu; /* E_TMOUT */
            } else {
                u32 tcb_addr;
                gx9_ext_04326724_rtos_check_ctx();
                tcb_addr = gx9_ext_041ba0ea_rtos_current_tcb();
                if (tcb_addr != 0u &&
                    RAM_U32(GX9_RTOS_SCHED_LOCK_A_ADDR) == 0u &&
                    RAM_U32(GX9_RTOS_SCHED_LOCK_B_ADDR) == 0u) {
                    u32 core_id;
                    gx9_arm_irq_disable();
                    core_id = gx9_arm_read_mpidr() & 3u;
                    if (RAM_U32(GX9_CPU_ISR_NEST_ARRAY_ADDR + core_id * 4u) == 0u &&
                        RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) == 0u) {
                        if (cb->attr == 0u) {
                            gx9_rtos_waitq_append_fifo(cb_addr + 0x20u, tcb_addr);
                        } else {
                            gx9_ext_0405f0f4_rtos_waitq_insert_prio(&cb->send_wait_head, tcb_addr + 0x118u);
                        }
                        RAM_U32(tcb_addr + 0xecu)  = 4u;
                        RAM_U32(tcb_addr + 0x108u) = cb_addr;
                        RAM_U32(tcb_addr + 0x100u) = 0x10u;
                        RAM_U32(tcb_addr + 0x104u) = dtq_id;
                        RAM_U32(tcb_addr + 0x114u) = data;
                        RAM_U32(tcb_addr + 0x10cu) = (cb->attr != 0u) ? 1u : 0u;
                        RAM_U32(tcb_addr + 0x110u) = 0u;
                        RAM_U32(tcb_addr + 0x6cu)  = GX9_RTOS_WAIT_TIMEOUT_CB_ADDR;
                        RAM_U32(tcb_addr + 0x30u)  = 3u;
                        RAM_U32(tcb_addr + 0x38u)  = 1u;
                        RAM_U32(tcb_addr + 0x4cu)  = (timeout == 0xffffffffu) ? 0xffffffffu : (timeout + 1u);

                        RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) += 1u;
                        gx9_ext_041b1c2c_rtos_spinunlock_irq(saved_lock);
                        gx9_ext_04074dd8_rtos_task_block_and_sched(tcb_addr);
                        saved_lock = gx9_ext_04326460_rtos_spinlock_irq();
                        status = RAM_U32(tcb_addr + 0x110u);
                    } else {
                        status = 0xffffffe7u; /* E_CTX */
                    }
                } else {
                    status = 0xffffffe7u; /* E_CTX */
                }
            }
        } else {
            u32 waiter_tcb = RAM_U32(cb->recv_wait_head + 0x0cu);
            u32 dst_data_ptr = RAM_U32(waiter_tcb + 0x114u);
            RAM_U32(dst_data_ptr) = data;
            gx9_rtos_unlink_and_wake_waiter(waiter_tcb, &saved_lock);
        }
    }

    gx9_ext_041b1c2c_rtos_spinunlock_irq(saved_lock);
    return status;
}

/* @refactored GX9:0x040ddf52 */
u32 gx9_rtos_dtq_send_timed(u32 dtq_id, u32 data, s32 timeout) {
    u32 core_id;

    if ((s32)dtq_id < 1 || RAM_S32(GX9_RTOS_MAX_DTQ_ID_ADDR) < (s32)dtq_id || (s32)dtq_id > 0x7ffe) {
        return 0xffffffeeu; /* E_ID */
    }
    if (timeout < -1) {
        return 0xffffffefu; /* E_PAR */
    }

    gx9_arm_irq_disable();
    core_id = gx9_arm_read_mpidr() & 3u;
    if (RAM_U32(GX9_CPU_ISR_NEST_ARRAY_ADDR + core_id * 4u) == 0u) {
        return gx9_rtos_dtq_send_timed_core(dtq_id, data, (u32)timeout);
    }
    return 0xffffffe7u; /* E_CTX */
}

/* Shared non-blocking DTQ send body used by ipsnd_dtq (0x040e8fac) and psnd_dtq (0x041d4de4). */
static u32 gx9_rtos_dtq_send_nonblocking_core(u32 dtq_id, u32 data) {
    u32 status = 0u;
    u32 saved_lock = gx9_ext_04326460_rtos_spinlock_irq();
    u32 cb_addr = RAM_U32(GX9_RTOS_DTQ_PTR_TABLE_ADDR + (dtq_id - 1u) * 4u);

    if (cb_addr == 0u) {
        status = 0xffffffd6u; /* E_NOEXS */
    } else {
        gx9_rtos_dtq_cb_t *cb = (gx9_rtos_dtq_cb_t *)PTR32(cb_addr);
        if (cb->recv_wait_head == 0u) {
            if (cb->count < cb->capacity) {
                RAM_U32(cb->ring_buf + cb->tail_idx * 4u) = data;
                cb->count += 1u;
                cb->tail_idx = (cb->tail_idx + 1u) % cb->capacity;
            } else {
                status = 0xffffffceu; /* E_TMOUT */
            }
        } else {
            u32 waiter_tcb = RAM_U32(cb->recv_wait_head + 0x0cu);
            u32 dst_data_ptr = RAM_U32(waiter_tcb + 0x114u);
            RAM_U32(dst_data_ptr) = data;
            gx9_rtos_unlink_and_wake_waiter(waiter_tcb, &saved_lock);
        }
    }

    gx9_ext_041b1c2c_rtos_spinunlock_irq(saved_lock);
    return status;
}

/* @refactored GX9:0x040e8fac */
u32 gx9_rtos_dtq_send_isr(u32 dtq_id, u32 data) {
    if ((s32)dtq_id < 1 || RAM_S32(GX9_RTOS_MAX_DTQ_ID_ADDR) < (s32)dtq_id || (s32)dtq_id > 0x7ffe) {
        return 0xffffffeeu; /* E_ID */
    }
    if (gx9_rtos_get_isr_nest_level() == 0u) {
        return 0xffffffe7u; /* E_CTX (must be called from ISR) */
    }
    return gx9_rtos_dtq_send_nonblocking_core(dtq_id, data);
}

/* @refactored GX9:0x041d4de4 */
u32 gx9_rtos_dtq_send_poll(u32 dtq_id, u32 data) {
    if ((s32)dtq_id < 1 || RAM_S32(GX9_RTOS_MAX_DTQ_ID_ADDR) < (s32)dtq_id || (s32)dtq_id > 0x7ffe) {
        return 0xffffffeeu; /* E_ID */
    }
    if (gx9_rtos_get_isr_nest_level() != 0u) {
        return 0xffffffe7u; /* E_CTX (must be called from task context) */
    }
    return gx9_rtos_dtq_send_nonblocking_core(dtq_id, data);
}

/* @refactored GX9:0x04211028 */
u32 gx9_rtos_dtq_send_blocking(u32 dtq_id, u32 data) {
    u32 status = 0u;
    u32 saved_lock;
    u32 cb_addr;

    if ((s32)dtq_id < 1 || RAM_S32(GX9_RTOS_MAX_DTQ_ID_ADDR) < (s32)dtq_id || (s32)dtq_id > 0x7ffe) {
        return 0xffffffeeu; /* E_ID */
    }
    if (gx9_rtos_get_isr_nest_level() != 0u) {
        return 0xffffffe7u; /* E_CTX */
    }

    saved_lock = gx9_ext_04326460_rtos_spinlock_irq();
    cb_addr = RAM_U32(GX9_RTOS_DTQ_PTR_TABLE_ADDR + (dtq_id - 1u) * 4u);
    if (cb_addr == 0u) {
        status = 0xffffffd6u; /* E_NOEXS */
    } else {
        gx9_rtos_dtq_cb_t *cb = (gx9_rtos_dtq_cb_t *)PTR32(cb_addr);
        if (cb->recv_wait_head == 0u) {
            if (cb->count < cb->capacity) {
                RAM_U32(cb->ring_buf + cb->tail_idx * 4u) = data;
                cb->count += 1u;
                cb->tail_idx = (cb->tail_idx + 1u) % cb->capacity;
            } else {
                u32 tcb_addr;
                gx9_ext_04326724_rtos_check_ctx();
                tcb_addr = gx9_ext_041ba0ea_rtos_current_tcb();
                if (tcb_addr == 0u ||
                    RAM_U32(GX9_RTOS_SCHED_LOCK_A_ADDR) != 0u ||
                    RAM_U32(GX9_RTOS_SCHED_LOCK_B_ADDR) != 0u ||
                    gx9_rtos_get_isr_nest_level() != 0u ||
                    RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) != 0u) {
                    status = 0xffffffe7u; /* E_CTX */
                } else {
                    if (cb->attr == 0u) {
                        gx9_rtos_waitq_append_fifo(cb_addr + 0x20u, tcb_addr);
                    } else {
                        gx9_ext_0405f0f4_rtos_waitq_insert_prio(&cb->send_wait_head, tcb_addr + 0x118u);
                    }
                    RAM_U32(tcb_addr + 0xecu)  = 4u;
                    RAM_U32(tcb_addr + 0x108u) = cb_addr;
                    RAM_U32(tcb_addr + 0x100u) = 0x10u;
                    RAM_U32(tcb_addr + 0x104u) = dtq_id;
                    RAM_U32(tcb_addr + 0x114u) = data;
                    RAM_U32(tcb_addr + 0x10cu) = (cb->attr != 0u) ? 1u : 0u;
                    RAM_U32(tcb_addr + 0x110u) = 0u;
                    RAM_U32(tcb_addr + 0x6cu)  = GX9_RTOS_WAIT_TIMEOUT_CB_ADDR;
                    RAM_U32(tcb_addr + 0x30u)  = 3u;
                    RAM_U32(tcb_addr + 0x38u)  = 1u;
                    RAM_U32(tcb_addr + 0x4cu)  = 0xffffffffu;

                    RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) += 1u;
                    gx9_ext_041b1c2c_rtos_spinunlock_irq(saved_lock);
                    gx9_ext_04074dd8_rtos_task_block_and_sched(tcb_addr);
                    saved_lock = gx9_ext_04326460_rtos_spinlock_irq();
                    status = RAM_U32(tcb_addr + 0x110u);
                }
            }
        } else {
            u32 waiter_tcb = RAM_U32(cb->recv_wait_head + 0x0cu);
            u32 dst_data_ptr = RAM_U32(waiter_tcb + 0x114u);
            RAM_U32(dst_data_ptr) = data;
            gx9_rtos_unlink_and_wake_waiter(waiter_tcb, &saved_lock);
        }
    }

    gx9_ext_041b1c2c_rtos_spinunlock_irq(saved_lock);
    return status;
}

/* @refactored GX9:0x048b08c4 */
u32 gx9_rtos_dtq_send_veneer(u32 dtq_id, u32 data) {
    return gx9_rtos_dtq_send_blocking(dtq_id, data);
}

/* @refactored GX9:0x041eb27c */
u32 gx9_rtos_dtq_recv_timed_core(u32 dtq_id, u32 *out_data, u32 timeout) {
    u32 status = 0u;
    u32 saved_lock = gx9_ext_04326460_rtos_spinlock_irq();
    u32 cb_addr = RAM_U32(GX9_RTOS_DTQ_PTR_TABLE_ADDR + (dtq_id - 1u) * 4u);

    if (cb_addr == 0u) {
        status = 0xffffffd6u; /* E_NOEXS */
    } else {
        gx9_rtos_dtq_cb_t *cb = (gx9_rtos_dtq_cb_t *)PTR32(cb_addr);
        if (cb->send_wait_head == 0u) {
            if (cb->count == 0u) {
                if (timeout == 0u) {
                    status = 0xffffffceu; /* E_TMOUT */
                } else {
                    u32 tcb_addr;
                    gx9_ext_04326724_rtos_check_ctx();
                    tcb_addr = gx9_ext_041ba0ea_rtos_current_tcb();
                    if (tcb_addr != 0u &&
                        RAM_U32(GX9_RTOS_SCHED_LOCK_A_ADDR) == 0u &&
                        RAM_U32(GX9_RTOS_SCHED_LOCK_B_ADDR) == 0u) {
                        u32 core_id;
                        gx9_arm_irq_disable();
                        core_id = gx9_arm_read_mpidr() & 3u;
                        if (RAM_U32(GX9_CPU_ISR_NEST_ARRAY_ADDR + core_id * 4u) == 0u &&
                            RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) == 0u) {
                            gx9_rtos_waitq_append_fifo(cb_addr + 0x1cu, tcb_addr);
                            RAM_U32(tcb_addr + 0xecu)  = 4u;
                            RAM_U32(tcb_addr + 0x100u) = 0x20u;
                            RAM_U32(tcb_addr + 0x104u) = dtq_id;
                            RAM_U32(tcb_addr + 0x108u) = cb_addr;
                            RAM_U32(tcb_addr + 0x10cu) = 0u;
                            RAM_U32(tcb_addr + 0x110u) = 0u;
                            RAM_U32(tcb_addr + 0x114u) = (u32)(uintptr_t)out_data;
                            RAM_U32(tcb_addr + 0x6cu)  = GX9_RTOS_WAIT_TIMEOUT_CB_ADDR;
                            RAM_U32(tcb_addr + 0x30u)  = 3u;
                            RAM_U32(tcb_addr + 0x38u)  = 1u;
                            RAM_U32(tcb_addr + 0x4cu)  = (timeout == 0xffffffffu) ? 0xffffffffu : (timeout + 1u);

                            RAM_U32(GX9_RTOS_DISPATCH_LOCK_ADDR) += 1u;
                            gx9_ext_041b1c2c_rtos_spinunlock_irq(saved_lock);
                            gx9_ext_04074dd8_rtos_task_block_and_sched(tcb_addr);
                            saved_lock = gx9_ext_04326460_rtos_spinlock_irq();
                            status = RAM_U32(tcb_addr + 0x110u);
                        } else {
                            status = 0xffffffe7u; /* E_CTX */
                        }
                    } else {
                        status = 0xffffffe7u; /* E_CTX */
                    }
                }
            } else {
                *out_data = RAM_U32(cb->ring_buf + cb->head_idx * 4u);
                cb->count -= 1u;
                cb->head_idx = (cb->head_idx + 1u) % cb->capacity;
            }
        } else {
            u32 sender_tcb = RAM_U32(cb->send_wait_head + 0x0cu);
            *out_data = RAM_U32(sender_tcb + 0x114u);
            gx9_rtos_unlink_and_wake_waiter(sender_tcb, &saved_lock);
            RAM_U32(sender_tcb + 0x10cu) = 0u;
        }
    }

    gx9_ext_041b1c2c_rtos_spinunlock_irq(saved_lock);
    return status;
}

/* @refactored GX9:0x041bd444 */
u32 gx9_rtos_dtq_recv_poll(u32 dtq_id, u32 *out_data) {
    u32 core_id;

    if ((s32)dtq_id < 1 || RAM_S32(GX9_RTOS_MAX_DTQ_ID_ADDR) < (s32)dtq_id || (s32)dtq_id > 0x7ffe) {
        return 0xffffffeeu; /* E_ID */
    }
    if (out_data == NULL) {
        return 0xffffffefu; /* E_PAR */
    }

    gx9_arm_irq_disable();
    core_id = gx9_arm_read_mpidr() & 3u;
    if (RAM_U32(GX9_CPU_ISR_NEST_ARRAY_ADDR + core_id * 4u) == 0u) {
        return gx9_rtos_dtq_recv_timed_core(dtq_id, out_data, 0u);
    }
    return 0xffffffe7u; /* E_CTX */
}

/* @refactored GX9:0x041b1cb0 */
u32 gx9_memcpy(void *dst, const void *src, u32 len) {
    u8 *d = (u8 *)dst;
    const u8 *s = (const u8 *)src;
    u32 rem = len;

    if (rem >= 4u) {
        /* Align destination to 4-byte boundary. */
        u32 misalign = (u32)(uintptr_t)d & 3u;
        if (misalign != 0u) {
            u32 head = 4u - misalign;
            for (u32 i = 0u; i < head; i++) {
                *d++ = *s++;
            }
            rem -= head;
        }

        if (((uintptr_t)s & 3u) == 0u) {
            /* Word-aligned source and destination fast path (32-byte burst + tail). */
            u32 *dw = (u32 *)d;
            const u32 *sw = (const u32 *)s;
            while (rem >= 0x20u) {
                if (rem >= 0xa0u) {
                    gx9_arm_preload_data(sw + 0x20u);
                }
                dw[0] = sw[0]; dw[1] = sw[1]; dw[2] = sw[2]; dw[3] = sw[3];
                dw[4] = sw[4]; dw[5] = sw[5]; dw[6] = sw[6]; dw[7] = sw[7];
                sw += 8;
                dw += 8;
                rem -= 0x20u;
            }
            if ((rem & 0x10u) != 0u) {
                dw[0] = sw[0]; dw[1] = sw[1]; dw[2] = sw[2]; dw[3] = sw[3];
                sw += 4;
                dw += 4;
                rem -= 0x10u;
            }
            if ((rem & 0x08u) != 0u) {
                dw[0] = sw[0]; dw[1] = sw[1];
                sw += 2;
                dw += 2;
                rem -= 0x08u;
            }
            if ((rem & 0x04u) != 0u) {
                *dw++ = *sw++;
                rem -= 0x04u;
            }
            d = (u8 *)dw;
            s = (const u8 *)sw;
        } else {
            /* Unaligned source path: 32-byte blocks then 8-byte blocks then 4-byte word. */
            if (rem > 0x41u) {
                while (rem >= 0x60u) {
                    gx9_arm_preload_data(s + 0x40u);
                    for (u32 i = 0u; i < 0x20u; i++) {
                        d[i] = s[i];
                    }
                    s += 0x20u;
                    d += 0x20u;
                    rem -= 0x20u;
                }
                while (rem >= 0x20u) {
                    for (u32 i = 0u; i < 0x20u; i++) {
                        d[i] = s[i];
                    }
                    s += 0x20u;
                    d += 0x20u;
                    rem -= 0x20u;
                }
            }
            while (rem >= 0x48u) {
                gx9_arm_preload_data(s + 0x40u);
                for (u32 i = 0u; i < 8u; i++) {
                    d[i] = s[i];
                }
                s += 8u;
                d += 8u;
                rem -= 8u;
            }
            while (rem >= 8u) {
                for (u32 i = 0u; i < 8u; i++) {
                    d[i] = s[i];
                }
                s += 8u;
                d += 8u;
                rem -= 8u;
            }
            if (rem >= 4u) {
                for (u32 i = 0u; i < 4u; i++) {
                    d[i] = s[i];
                }
                s += 4u;
                d += 4u;
                rem -= 4u;
            }
        }
    }

    if ((rem & 2u) != 0u) {
        d[0] = s[0];
        d[1] = s[1];
        d += 2u;
        s += 2u;
    }
    if ((rem & 1u) != 0u) {
        *d++ = *s++;
    }
    return (u32)(uintptr_t)d;
}

/* @refactored GX9:0x04326ab4 */
u32 gx9_strcmp(const char *lhs, const char *rhs) {
    const u8 *a = (const u8 *)lhs;
    const u8 *b = (const u8 *)rhs;

    if ((((uintptr_t)a & 3u) == 0u) && (((uintptr_t)b & 3u) == 0u)) {
        const u32 *wa = (const u32 *)a;
        const u32 *wb = (const u32 *)b;
        u32 word_a;
        u32 word_b;
        u32 zero_mask;

        do {
            word_a = *wa++;
            word_b = *wb++;
            zero_mask = (word_a - 0x01010101u) & ~word_a & 0x80808080u;
        } while (zero_mask == 0u && word_a == word_b);

        for (u32 shift = 0u; shift < 32u; shift += 8u) {
            u32 ba = (word_a >> shift) & 0xffu;
            u32 bb = (word_b >> shift) & 0xffu;
            if (ba != bb || ba == 0u) {
                return ba - bb;
            }
        }
        return 0u;
    }

    for (;;) {
        u32 ca = *a++;
        u32 cb = *b++;
        if (ca == 0u || ca != cb) {
            return ca - cb;
        }
        ca = *a++;
        cb = *b++;
        if (ca == 0u || ca != cb) {
            return ca - cb;
        }
    }
}

/* ========================================================================== */
/* Section 2: Byte-Packing, Endian Helpers, and Postboot5/Consumer Posters    */
/* ========================================================================== */

/* @refactored GX9:0x048b08d8 */
u32 gx9_u16_split_bytes(const u8 *src_pair, u8 *out_hi, u8 *out_lo) {
    u8 lo = src_pair[0];
    *out_hi = src_pair[1];
    *out_lo = lo;
    return lo;
}

/* @refactored GX9:0x048b08e0 */
u32 gx9_copy_scalar_bytes_a(const u8 *src, u8 *dst, u32 width) {
    if (width != 1u && width != 2u && width != 4u) {
        return 0u;
    }
    for (u32 i = 0u; i < width; i++) {
        dst[i] = src[i];
    }
    return 1u;
}

/* @refactored GX9:0x048b08e4 */
u32 gx9_u16_pack_bytes(u32 hi_byte, u32 lo_byte) {
    return (lo_byte + (hi_byte << 8)) & 0xffffu;
}

/* @refactored GX9:0x048b08e8 */
u32 gx9_copy_scalar_bytes_b(const u8 *src, u8 *dst, u32 width) {
    if (width != 1u && width != 2u && width != 4u) {
        return 0u;
    }
    for (u32 i = 0u; i < width; i++) {
        dst[i] = src[i];
    }
    return 1u;
}

/* Shared helper converting ms-like caller timeout into kernel 10-tick units. */
static s32 gx9_mbx_scale_timeout_ticks(u32 timeout) {
    if (timeout == 0u) {
        return 0;
    }
    if (timeout == 0xffffffffu) {
        return -1;
    }
    return ((s32)timeout / 10 + 1) * 10;
}

/* @refactored GX9:0x0421acec */
u32 gx9_mbx_post_envelope_timed(u32 dst_dtq, u32 sender_queue, u32 sender_task, u32 msg_class,
                                u32 event_id, u32 payload, u32 timeout) {
    s32 ticks = gx9_mbx_scale_timeout_ticks(timeout);
    u32 *blk = NULL;
    s32 mpf_rc = gx9_ext_0420719c_rtos_tget_mpf(1u, &blk, ticks);

    if (mpf_rc == -0x32) {
        return 0xfffffffeu;
    }
    if (mpf_rc != 0) {
        return 0xffffffffu;
    }

    blk[0] = sender_queue;
    blk[1] = sender_task;
    blk[2] = event_id;
    blk[3] = payload;
    blk[4] = msg_class;

    u32 send_rc = gx9_rtos_dtq_send_timed(dst_dtq, (u32)(uintptr_t)blk, ticks);
    if (send_rc == 0u) {
        return 0u;
    }

    gx9_ext_041e347c_rtos_rel_mpf(1u, blk);
    return (send_rc == 0xffffffceu) ? 0xfffffffeu : 0xffffffffu;
}

/* @refactored GX9:0x0421ae0e */
u32 gx9_mbx_recv_envelope_timed(u32 dtq_id, void *out_env, u32 timeout) {
    s32 ticks = gx9_mbx_scale_timeout_ticks(timeout);
    u32 blk_addr = 0u;
    s32 rc = gx9_ext_041eb438_rtos_trcv_dtq(dtq_id, &blk_addr, ticks);

    if (rc == -0x32) {
        return 0xfffffffeu;
    }
    if (rc == 0) {
        gx9_ext_041b4d08_memcpy_small(out_env, PTR32(blk_addr), 0x14u);
        gx9_ext_041e347c_rtos_rel_mpf(1u, PTR32(blk_addr));
        return 0u;
    }
    return 0xffffffffu;
}

/* @refactored GX9:0x042601c6 */
u32 gx9_usb_sync_gate_wait(void) {
    gx9_cons_event_flag_clear(0x7fffffffu);
    return gx9_cons_event_flag_wait(0x2000u, 0xffffffffu);
}

/* @refactored GX9:0x042604e6 */
u32 gx9_usb_reply_complete_post(u32 msg_ptr) {
    u16 ring_idx;

    gx9_usb_sync_gate_wait();
    ring_idx = RAM_U16(GX9_PB5_MBX76_RING_IDX_ADDR);
    gx9_ext_048b08dc_pb5_post_mbx_envelope(
        0x76u,
        GX9_PB5_MBX76_RING_BASE_ADDR + 0x6cu + (u32)ring_idx * 0x14u,
        0x76u,
        0x6bu,
        0x0006b048u, /* 0x0006b043 + 5 */
        4u,
        msg_ptr
    );

    ring_idx = (u16)(ring_idx + 1u);
    RAM_U16(GX9_PB5_MBX76_RING_IDX_ADDR) = ring_idx;
    if (ring_idx == 10u) {
        RAM_U16(GX9_PB5_MBX76_RING_IDX_ADDR) = 0u;
        return 0u;
    }
    return ring_idx;
}

/* @refactored GX9:0x048b05c0 */
u32 gx9_usb_event_post_mbx76(u32 event_kind, u32 payload) {
    u32 event_id;
    u16 ring_idx;

    switch (event_kind) {
    case 4u:    event_id = 0x0006b045u; break; /* +0x02 */
    case 9u:    event_id = 0x0006b052u; break; /* +0x0f */
    case 10u:   event_id = 0x0006b051u; break; /* +0x0e */
    case 0x0du: event_id = 0x0006b053u; break; /* +0x10 */
    case 0x0eu: event_id = 0x0006b050u; break; /* +0x0d */
    case 0x14u: event_id = 0x0006b048u; break; /* +0x05 */
    default:    event_id = 0x0006b091u; break; /* +0x4e */
    }

    ring_idx = RAM_U16(GX9_PB5_MBX76_RING_IDX_ADDR);
    gx9_ext_048b08dc_pb5_post_mbx_envelope(
        0x76u,
        GX9_PB5_MBX76_RING_BASE_ADDR + 0x6cu + (u32)ring_idx * 0x14u,
        0x76u,
        0x6bu,
        event_id,
        4u,
        payload
    );

    ring_idx = (u16)(ring_idx + 1u);
    RAM_U16(GX9_PB5_MBX76_RING_IDX_ADDR) = ring_idx;
    if (ring_idx == 10u) {
        RAM_U16(GX9_PB5_MBX76_RING_IDX_ADDR) = 0u;
        return 0u;
    }
    return ring_idx;
}

/* @refactored GX9:0x053f7a4c */
u32 gx9_postboot5_post_mbx_envelope(u32 dst_dtq, u32 event_id, u32 payload) {
    u16 slot_idx = RAM_U16(GX9_PB5_MBX_TX_IDX_CTX_ADDR + 2u);
    u32 env_addr = GX9_PB5_MBX_TX_BUF_BASE_ADDR + 0x58u + (u32)slot_idx * 0x14u;
    u32 rc;

    RAM_U32(env_addr + 0x00u) = 0x76u;
    RAM_U32(env_addr + 0x04u) = RAM_U32(GX9_PB5_SENDER_TASK_ID_ADDR);
    RAM_U32(env_addr + 0x08u) = event_id;
    RAM_U32(env_addr + 0x0cu) = payload;
    RAM_U32(env_addr + 0x10u) = 0u;

    rc = gx9_rtos_dtq_send_veneer(dst_dtq, env_addr);

    slot_idx = (u16)(slot_idx + 1u);
    RAM_U16(GX9_PB5_MBX_TX_IDX_CTX_ADDR + 2u) = slot_idx;
    if (slot_idx > 9u) {
        RAM_U16(GX9_PB5_MBX_TX_IDX_CTX_ADDR + 2u) = 0u;
    }
    return (rc == 0u) ? 1u : 0u;
}

/* @refactored GX9:0x053f8076 */
u32 gx9_postboot5_usb_cmd_dispatch(const gx9_pb5_usb_cmd_t *cmd) {
    if (cmd->status == 0u) {
        RAM_U32(GX9_PB5_USB_CMD_CTX_ADDR + 0x08u) = cmd->buf_addr;
        RAM_U32(GX9_PB5_USB_CMD_CTX_ADDR + 0x0cu) = cmd->aux_word;
        RAM_U32(GX9_PB5_USB_CMD_CTX_ADDR + 0x10u) = cmd->cmd_len;
        RAM_U32(GX9_PB5_USB_CMD_CTX_ADDR + 0x14u) = cmd->extra;

        if (cmd->cmd_len == 0x1fu) {
            gx9_ext_053f7b4c_pb5_usb_state_set(7u);
            gx9_ext_053f7ecc_pb5_usb_cbw_handle(
                RAM_U32(GX9_PB5_USB_CMD_CTX_ADDR + 0x08u),
                RAM_U32(GX9_PB5_USB_CMD_CTX_ADDR + 0x10u)
            );
        } else {
            s32 immediate_reply;
            gx9_ext_053f7b4c_pb5_usb_state_set(5u);
            immediate_reply = gx9_ext_053fbeee_pb5_usb_vendor_parse(
                RAM_U32(GX9_PB5_USB_CMD_CTX_ADDR + 0x08u),
                RAM_U32(GX9_PB5_USB_CMD_CTX_ADDR + 0x10u)
            );
            if (immediate_reply == 0) {
                u32 msg_ptr = gx9_ext_053fbf88_pb5_usb_get_msg_ptr();
                u32 route_kind = gx9_ext_053fbf8e_pb5_usb_get_route_kind();
                if (route_kind == 0x11u) {
                    u32 route_ev = gx9_ext_053fbf94_pb5_usb_get_route_event();
                    gx9_postboot5_post_mbx_envelope(0x5au, route_ev, msg_ptr);
                } else {
                    gx9_ext_053f77e0_pb5_usb_cmd_notify(0x14u, msg_ptr);
                }
            } else {
                u32 reply_buf = 0u;
                u32 reply_len = 0u;
                gx9_ext_053fbf64_usb_reply_get_buf(&reply_buf, &reply_len);
                gx9_ext_053ea84c_pb5_memcpy(GX9_PB5_USB_BULK_IN_BUF_ADDR, reply_buf, reply_len);
                gx9_ext_053f7b8c_usb_submit_bulk_in(GX9_PB5_USB_BULK_IN_BUF_ADDR, reply_len);
            }
        }
    }
    return 1u;
}

/* ========================================================================== */
/* Section 3: Class-3 Diagnostic Ring, Lens/Trace Workers, and Q5A Router     */
/* ========================================================================== */

/* @refactored GX9:0x0417351c */
u32 gx9_diag_log_error(u32 err_code) {
    u32 *hist_ring = U32_PTR(GX9_DIAG_HISTORY_RING_ADDR);
    u32 *last_ctx  = U32_PTR(GX9_DIAG_LAST_CODE_CTX_ADDR);
    u32 severity;
    u32 max_severity;

    gx9_arm_irq_disable();

    /* Preserves firmware forward shift across the 10-word diagnostic history. */
    for (u32 i = 0u; i < 9u; i++) {
        hist_ring[i + 1u] = hist_ring[i];
    }
    hist_ring[0] = err_code;

    severity = (err_code & 0xffffu) >> 12;
    if (severity <= ((last_ctx[1] & 0xffffu) >> 12)) {
        last_ctx[1] = err_code;
    }
    last_ctx[0] = err_code;
    last_ctx[3] = severity;

    max_severity = RAM_U16(GX9_EEP_DIAG_LEVEL_MASK_ADDR) & 0x7fffu;
    if (severity <= max_severity) {
        u32 sub_group = err_code & 0x0f00u;
        if (sub_group == 0x0f00u) {
            if (last_ctx[2] != 0u) {
                gx9_ext_041f2ce4_diag_trace_emit(err_code + 0x2c000000u);
            }
        } else if (sub_group == 0u || sub_group == 0x0200u) {
            last_ctx[2] = 1u;
            gx9_ext_041f2ce4_diag_trace_emit(err_code + 0x2c000000u);
        } else {
            last_ctx[2] = 0u;
        }

        u16 *eep_ring = U16_PTR(GX9_EEP_DIAG_RING_ADDR);
        for (u32 idx = 0x0fu; idx != 0u; idx--) {
            eep_ring[idx] = eep_ring[idx - 1u];
        }
        eep_ring[0] = (u16)err_code;
        gx9_ext_040d770e_diag_ring_commit(eep_ring + 0x38u);
    }

    return gx9_cpu_irq_restore(0u);
}

/* @refactored GX9:0x04063398 */
u32 gx9_lens_is_ready(void) {
    u32 lens_state = RAM_U32(GX9_C3_LENS_READY_CTX_ADDR + 0x78u);
    return (lens_state == 2u || lens_state == 4u) ? 1u : 0u;
}

/* @refactored GX9:0x040310e4 */
u32 gx9_c3_submit_mode3_request(u32 msg_ptr) {
    return gx9_ext_0406c82e_c3_request(3u, msg_ptr);
}

/* @refactored GX9:0x04038db2 */
u32 gx9_c3_trace_ring_init(u32 ring_size, u32 ring_base) {
    RAM_U32(GX9_C3_TRACE_RING_CTX_ADDR + 0x5cu) = 0u;
    RAM_U32(GX9_C3_TRACE_RING_CTX_ADDR + 0x50u) = ring_base;
    RAM_U32(GX9_C3_TRACE_RING_CTX_ADDR + 0x54u) = ring_size;
    RAM_U32(GX9_C3_TRACE_RING_CTX_ADDR + 0x58u) = ring_base;
    RAM_U32(GX9_C3_TRACE_RING_CTX_ADDR + 0x44u) = 0u;
    RAM_U32(GX9_C3_TRACE_RING_CTX_ADDR + 0x48u) = 0u;
    RAM_U32(GX9_C3_TRACE_RING_CTX_ADDR + 0x4cu) = ring_base;
    return GX9_C3_TRACE_RING_CTX_ADDR;
}

/* @refactored GX9:0x04038dd0 */
u32 gx9_c3_trace_ring_drain(u32 dst_addr) {
    u32 total_copied = 0u;
    u32 unwrapped_copied = 0u;
    u32 last_flag = 0u;

    RAM_U32(GX9_C3_TRACE_RING_CTX_ADDR + 0x48u) = 1u;
    while (unwrapped_copied < RAM_U32(GX9_C3_TRACE_RING_CTX_ADDR + 0x5cu)) {
        u32 read_ptr = RAM_U32(GX9_C3_TRACE_RING_CTX_ADDR + 0x4cu);
        u32 rec_body_len;
        u32 wrap_flag;

        gx9_memcpy(PTR32(dst_addr), PTR32(read_ptr), 4u);
        read_ptr += 4u;
        RAM_U32(GX9_C3_TRACE_RING_CTX_ADDR + 0x4cu) = read_ptr;

        rec_body_len = (u32)RAM_U16(read_ptr) + 2u;
        gx9_memcpy(PTR32(dst_addr + 4u), PTR32(read_ptr), rec_body_len);
        total_copied += rec_body_len + 4u;

        read_ptr += rec_body_len;
        RAM_U32(GX9_C3_TRACE_RING_CTX_ADDR + 0x4cu) = read_ptr;
        dst_addr += 4u + rec_body_len;

        wrap_flag = RAM_U32(GX9_C3_TRACE_RING_CTX_ADDR + 0x44u);
        last_flag = wrap_flag;
        if (wrap_flag == 1u) {
            last_flag = (u32)RAM_U16(read_ptr) - 0xffffu;
            if (last_flag == 0u) {
                RAM_U32(GX9_C3_TRACE_RING_CTX_ADDR + 0x4cu) =
                    RAM_U32(GX9_C3_TRACE_RING_CTX_ADDR + 0x50u);
                RAM_U32(GX9_C3_TRACE_RING_CTX_ADDR + 0x44u) = 0u;
            }
        } else {
            unwrapped_copied += rec_body_len + 4u;
        }
    }

    gx9_ext_040385fa_c3_trace_drain_done(RAM_U32(GX9_C3_TRACE_RING_CTX_ADDR + 0x5cu), last_flag);
    return total_copied;
}

/* @refactored GX9:0x0406df22 */
u32 gx9_c3_lens_serial_init_cb(void) {
    gx9_ext_0406dec0_c3_lens_serial_reset(GX9_C3_LENS_SERIAL_CTX_ADDR);
    RAM_U32(GX9_C3_LENS_SERIAL_CTX_ADDR + 0x1cu) = GX9_C3_LENS_SERIAL_CB_ADDR;
    return GX9_C3_LENS_SERIAL_CTX_ADDR;
}

/* @refactored GX9:0x0406df34 */
u32 gx9_c3_staging_buf_append(u32 src_addr, u32 len) {
    u32 write_cursor = RAM_U32(GX9_C3_STAGE_CTX_ADDR + 0x10u);
    if (write_cursor + len > GX9_C3_STAGE_BUF_LIMIT_ADDR) {
        return 1u;
    }
    gx9_memcpy(PTR32(write_cursor), PTR32(src_addr), len);
    RAM_U32(GX9_C3_STAGE_CTX_ADDR + 0x10u) = write_cursor + len;
    return 0u;
}

/* @refactored GX9:0x0406df5c */
u32 gx9_c3_cmd_stage_packet(lumix_usbmnt_msg_t *msg, const u8 *req_payload) {
    u8 err_flag = 0u;

    if (RAM_U8(GX9_C3_STAGE_CTX_ADDR) == 1u) {
        if (req_payload[1] == 0u) {
            if (gx9_c3_staging_buf_append((u32)(uintptr_t)(req_payload + 1u), 4u) != 0u) {
                err_flag = 1u;
            }
        } else {
            if (gx9_c3_staging_buf_append((u32)(uintptr_t)(req_payload + 1u), 10u) != 0u) {
                err_flag = 1u;
            } else {
                u32 body_len = FIELD_U16(req_payload, 9u);
                if (body_len != 0u &&
                    gx9_c3_staging_buf_append((u32)(uintptr_t)(req_payload + 0x0bu), body_len) != 0u) {
                    err_flag = 1u;
                }
            }
        }
    } else {
        err_flag = 1u;
    }

    msg->reply_data[4] = err_flag; /* +0x7f */
    msg->payload_len   = 5u;
    gx9_memcpy(msg->reply_data, msg->req_data, 4u);
    msg->reply_marker  = 0xc3u;
    return 0u;
}

/* @refactored GX9:0x0406dfc0 */
u32 gx9_c3_cmd_echo_reply(lumix_usbmnt_msg_t *msg) {
    gx9_memcpy(msg->reply_data, msg->req_data, 6u);
    msg->payload_len  = 6u;
    msg->reply_marker = 0xc3u;
    return 0u;
}

/* @refactored GX9:0x0406dfde */
u32 gx9_c3_cmd_debug_mode_ctl(lumix_usbmnt_msg_t *msg, const u8 *req_payload) {
    if (msg == NULL || req_payload == NULL) {
        return 0u;
    }

    switch (req_payload[0]) {
    case 0u:
        RAM_U8(GX9_C3_DBG_MODE_FLAG_ADDR) = 1u;
        break;
    case 1u:
        RAM_U8(GX9_C3_DBG_MODE_FLAG_ADDR) = 0u;
        break;
    case 2u:
        if (RAM_U8(GX9_C3_DBG_SUB_FLAG_B_ADDR) == 0u) {
            RAM_U8(GX9_C3_DBG_SUB_FLAG_A_ADDR) = 1u;
            gx9_ext_0411c7ca_c3_lens_op_trigger(0x15u, 1u, 0u);
        }
        break;
    case 3u:
        if (RAM_U8(GX9_C3_DBG_SUB_FLAG_B_ADDR) == 1u) {
            gx9_ext_0411c7ca_c3_lens_op_trigger(0x16u, 1u, 0u);
        }
        break;
    case 4u:
        RAM_U8(GX9_CAM_CAL_CTRL_BASE_ADDR + 0x509u) = 0u;
        break;
    case 5u:
        RAM_U8(GX9_CAM_CAL_CTRL_BASE_ADDR + 0x509u) = 1u;
        break;
    default:
        break;
    }

    gx9_memcpy(msg->reply_data, msg->req_data, 6u);
    msg->payload_len  = 6u;
    msg->reply_marker = 0xc3u;
    return 0u;
}

/* @refactored GX9:0x0406e04a */
u32 gx9_c3_staging_buf_reset(void) {
    RAM_U32(GX9_C3_STAGE_CTX_ADDR + 0x10u) = GX9_C3_STAGE_BUF_START_ADDR;
    RAM_U8(GX9_C3_STAGE_CTX_ADDR) = 1u;
    return GX9_C3_STAGE_CTX_ADDR;
}

/* @refactored GX9:0x0406e056 */
u32 gx9_c3_trace_capture_start(void) {
    RAM_U32(GX9_C3_STAGE_CTX_ADDR + 0x14u) = GX9_C3_STAGE_BUF_START_ADDR;
    RAM_U8(GX9_C3_STAGE_CTX_ADDR) = 2u;
    gx9_c3_trace_ring_init(0x2bc00u, GX9_C3_STAGE_BUF_LIMIT_ADDR);
    RAM_U32(GX9_C3_TRACE_RING_CTX_ADDR + 0x2cu) = 1u;
    return 1u;
}

/* @refactored GX9:0x0406e076 */
u32 gx9_c3_cmd_trace_ctl(lumix_usbmnt_msg_t *msg, const u8 *req_payload) {
    u8 sub_cmd = req_payload[0];

    msg->payload_len = 4u;

    switch (sub_cmd) {
    case 0x00u:
        gx9_c3_trace_ring_init(0x2bc00u, GX9_C3_STAGE_BUF_LIMIT_ADDR);
        RAM_U32(GX9_C3_TRACE_RING_CTX_ADDR + 0x2cu) = 1u;
        RAM_U8(GX9_C3_STAGE_CTX_ADDR) = 0u;
        break;

    case 0x01u:
        RAM_U32(GX9_C3_TRACE_RING_CTX_ADDR + 0x2cu) = 0u;
        /* fall through into trace drain */
        {
            u32 dst_addr = GX9_C3_TRACE_DRAIN_DST_ADDR;
            u32 drained_len = gx9_c3_trace_ring_drain(dst_addr);
            msg->payload_len = 0x0cu;
            gx9_memcpy(msg->reply_data + 4u, &dst_addr, 4u);    /* +0x7f */
            gx9_memcpy(msg->reply_data + 8u, &drained_len, 4u); /* +0x83 */
            RAM_U8(GX9_C3_STAGE_CTX_ADDR) = 0u;
        }
        break;

    case 0x02u: {
        u32 dst_addr = GX9_C3_TRACE_DRAIN_DST_ADDR;
        u32 drained_len = gx9_c3_trace_ring_drain(dst_addr);
        msg->payload_len = 0x0cu;
        gx9_memcpy(msg->reply_data + 4u, &dst_addr, 4u);    /* +0x7f */
        gx9_memcpy(msg->reply_data + 8u, &drained_len, 4u); /* +0x83 */
        RAM_U8(GX9_C3_STAGE_CTX_ADDR) = 0u;
        break;
    }

    case 0x10u:
        gx9_c3_staging_buf_reset();
        break;

    case 0x11u:
        gx9_c3_trace_capture_start();
        break;

    case 0x12u:
        msg->payload_len   = 5u;
        msg->reply_data[4] = RAM_U8(GX9_C3_STAGE_CTX_ADDR); /* +0x7f */
        break;

    default:
        break;
    }

    gx9_memcpy(msg->reply_data, msg->req_data, 4u);
    msg->reply_marker = 0xc3u;
    return 0u;
}

/* @refactored GX9:0x040b6f00 */
u32 gx9_c3_group1_selector_dispatch(u32 selector, const gx9_mbx_envelope_t *msg) {
    u32 payload = msg->payload;
    u32 index = selector & 0xffffu;

    switch (index) {
    case 0x01u: gx9_ext_040e6afc_c3_sel_01(); break;
    case 0x02u: gx9_ext_040df68e_c3_sel_02(); break;
    case 0x03u: gx9_ext_040df6c2_c3_sel_03(); break;
    case 0x04u: gx9_ext_041b6194_c3_sel_04(); break;
    case 0x05u: gx9_ext_040e6b3c_c3_sel_05_06(payload, 1u); break;
    case 0x06u: gx9_ext_040e6b3c_c3_sel_05_06(payload, 0u); break;
    case 0x07u: gx9_ext_041b61e0_c3_sel_07(); break;
    case 0x08u: gx9_ext_041b61e6_c3_sel_08(); break;
    case 0x09u: gx9_ext_040df6e8_c3_sel_09(); break;
    case 0x0au: gx9_ext_040df6ec_c3_sel_0a(); break;
    case 0x0bu:
        /* Invokes gx9_cam_b0_and_cal_packet_dispatch (0x040e6b54). */
        ((lumix_u32_fn1_t)(uintptr_t)0x040e6b54u)(payload);
        break;
    case 0x0cu: gx9_ext_04031082_c3_sel_0c_0d(payload, 1u); break;
    case 0x0du: gx9_ext_04031082_c3_sel_0c_0d(payload, 0u); break;
    case 0x0eu: gx9_ext_040310b4_c3_sel_0e(); break;
    case 0x0fu:
    case 0x10u: gx9_ext_040310b8_c3_sel_0f_10(); break;
    case 0x11u: gx9_ext_040310bc_c3_sel_11_12(payload, 1u); break;
    case 0x12u: gx9_ext_040310bc_c3_sel_11_12(payload, 0u); break;
    case 0x13u: gx9_ext_040310c0_c3_sel_13(); break;
    case 0x14u: gx9_ext_040310c4_c3_sel_14(); break;
    case 0x15u: gx9_c3_submit_mode3_request(payload); break;
    case 0x18u: gx9_ext_040e1f74_c3_sel_18(); break;
    case 0x19u: gx9_ext_040626a0_c3_sel_19(); break;
    case 0x1au:
        gx9_ext_04063c1a_c3_sel_1a_pre();
        gx9_ext_040e7164_c3_sel_1a_post(msg->dst_or_tag);
        break;
    case 0x1bu:
        gx9_ext_04063c2c_c3_sel_1b_pre();
        gx9_ext_040e7174_c3_sel_1b_post(msg->dst_or_tag);
        break;
    default:
        gx9_diag_log_error(0x5002u);
        gx9_diag_log_error((selector & 0xffu) | 0x5f00u);
        return 0u;
    }
    return 1u;
}

/* @refactored GX9:0x040b6fe2 */
u32 gx9_c3_selector_router(u32 selector, const gx9_mbx_envelope_t *msg) {
    u32 handled = 0u;

    if (msg == NULL) {
        gx9_diag_log_error(0x1126u);
    }

    switch (selector >> 28) {
    case 1u: handled = gx9_c3_group1_selector_dispatch(selector, msg); break;
    case 2u: handled = gx9_ext_040b6dcc_c3_group2_dispatch(selector, msg); break;
    case 3u: handled = gx9_ext_040b6832_c3_group3_dispatch(selector, msg); break;
    case 4u: handled = gx9_ext_040b5e14_c3_group4_dispatch(selector, msg); break;
    default: break;
    }

    if (handled != 0u) {
        return handled;
    }

    if (msg->dst_or_tag == 0xc1u) {
        return gx9_ext_040eb504_mbx_post_reply(
            0xc1u, GX9_C3_Q5A_REPLY_CTX_ADDR, 0x5au, 0x2cu, msg->event_id, 1u, 0u
        );
    }
    return msg->dst_or_tag;
}

/* @refactored GX9:0x040b704c */
u32 gx9_c3_event_to_selector_map(const gx9_mbx_envelope_t *msg) {
    u32 msg_class = msg->msg_class;
    u32 sender    = msg->sender_task;
    u32 ev        = msg->event_id;

    if (msg_class == 1u) {
        if (sender == 0x30u) {
            switch (ev) {
            case 0x30051u: return 0x3000008eu;
            case 0x30055u: return 0x3000008fu;
            case 0x30056u: return 0x30000090u;
            case 0x30057u: return 0x30000091u;
            case 0x30058u: return 0x30000092u;
            case 0x30059u: return 0x30000093u;
            default:       return 0u;
            }
        }
        if (sender != 0x2fu) {
            return 0u;
        }
        switch (ev) {
        case 0x2f001u: return 0x20000032u;
        case 0x2f002u: return 0x20000033u;
        case 0x2f003u: return 0x20000034u;
        case 0x2f006u: return 0x20000031u;
        case 0x2f008u: return 0x3000008au;
        case 0x2f009u: return 0x30000089u;
        case 0x2f00au: return 0x3000008bu;
        case 0x2f00bu: return 0x20000035u;
        case 0x2f00cu: return 0x20000036u;
        case 0x2f00fu: return 0x4000009du;
        case 0x2f010u: return 0x4000009eu;
        case 0x2f011u: return 0x4000009fu;
        case 0x2f017u: return 0x400000a1u;
        case 0x2f01du: return 0x400000a3u;
        case 0x2f021u: return 0x400000a5u;
        case 0x2f022u: return 0x400000a7u;
        case 0x2f027u: return 0x3000008cu;
        case 0x2f028u: return 0x3000008du;
        case 0x2f031u: return 0x20000037u;
        default:       return 0u;
        }
    }

    if (msg_class == 2u) {
        if (sender != 0x2fu) {
            return 0u;
        }
        switch (ev) {
        case 0x2f006u: return 0x20000031u;
        case 0x2f008u: return 0x3000008au;
        case 0x2f009u: return 0x30000089u;
        default:       return 0u;
        }
    }

    if (msg_class != 0u) {
        return 0u;
    }

    /* msg_class == 0: dispatch by sender_task */
    switch (sender) {
    case 0x2bu:
        return (ev == 0x2c40fu) ? 0x10000013u : 0u;

    case 0x2fu:
        switch (ev) {
        case 0x2c401u: return 0x3000006cu;
        case 0x2c402u: return 0x400000a8u;
        case 0x2c403u: return 0x3000006du;
        case 0x2c404u: return 0x3000006eu;
        case 0x2c406u: return 0x3000006fu;
        case 0x2c407u: return 0x30000070u;
        case 0x2c408u: return 0x30000071u;
        case 0x2c409u: return 0x30000072u;
        case 0x2c40au: return 0x30000073u;
        case 0x2c40bu: return 0x30000074u;
        case 0x2c40cu: return 0x20000030u;
        case 0x2c40eu: return 0x30000075u;
        case 0x2c412u: return 0x30000076u;
        case 0x2c415u: return 0x30000077u;
        case 0x2c417u: return 0x30000080u;
        case 0x2c418u: return 0x30000081u;
        case 0x2c419u: return 0x30000082u;
        case 0x2c41du: return 0x30000086u;
        case 0x2c41fu: return 0x30000087u;
        case 0x2c420u: return 0x30000088u;
        default:       return 0u;
        }

    case 0x30u:
        return (ev == 0x2c405u) ? 0x30000078u : 0u;

    case 0x6bu:
        if (ev == 0x2c410u) {
            return 0x10000014u;
        }
        if (ev == 0x2c411u) {
            return 0x10000015u;
        }
        return 0u;

    case 0xb6u:
        if (ev == 0x2c422u) { return 0x2000003au; }
        if (ev == 0x2c423u) { return 0x2000003bu; }
        if (ev == 0x2c424u) { return 0x2000003cu; }
        return 0u;

    case 0xe8u:
        switch (ev) {
        case 0x2c201u: return 0x20000025u;
        case 0x2c202u: return 0x20000026u;
        case 0x2c203u: return 0x20000020u;
        case 0x2c204u: return 0x10000001u;
        case 0x2c205u: return 0x10000002u;
        case 0x2c206u: return 0x10000003u;
        case 0x2c207u: return 0x10000004u;
        case 0x2c208u: return 0x10000007u;
        case 0x2c209u: return 0x10000008u;
        case 0x2c20au: return 0x1000000bu;
        case 0x2c20bu: return 0x20000021u;
        case 0x2c20cu: return 0x20000022u;
        case 0x2c20du: return 0x20000023u;
        case 0x2c20eu: return 0x20000024u;
        case 0x2c20fu: return 0x10000005u;
        case 0x2c210u: return 0x10000006u;
        case 0x2c211u: return 0x3000003du;
        case 0x2c212u: return 0x3000003eu;
        case 0x2c213u: return 0x3000003fu;
        case 0x2c214u: return 0x30000040u;
        case 0x2c215u: return 0x30000041u;
        case 0x2c216u: return 0x10000009u;
        case 0x2c217u: return 0x1000000au;
        case 0x2c218u: return 0x1000000cu;
        case 0x2c219u: return 0x1000000du;
        case 0x2c21au: return 0x1000000eu;
        case 0x2c21bu: return 0x1000000fu;
        case 0x2c21cu: return 0x10000010u;
        case 0x2c21du: return 0x10000011u;
        case 0x2c21eu: return 0x10000012u;
        case 0x2c21fu: return 0x30000051u;
        case 0x2c220u: return 0x30000052u;
        case 0x2c221u: return 0x30000053u;
        case 0x2c222u: return 0x30000054u;
        case 0x2c223u: return 0x30000055u;
        case 0x2c224u: return 0x20000027u;
        case 0x2c225u: return 0x20000028u;
        case 0x2c226u: return 0x20000029u;
        case 0x2c227u: return 0x2000002au;
        case 0x2c228u: return 0x2000002bu;
        case 0x2c229u: return 0x30000042u;
        case 0x2c22au: return 0x30000043u;
        case 0x2c22bu: return 0x30000044u;
        case 0x2c22cu: return 0x30000045u;
        case 0x2c22du: return 0x20000046u;
        case 0x2c22eu: return 0x20000047u;
        case 0x2c22fu: return 0x20000048u;
        case 0x2c230u: return 0x20000049u;
        case 0x2c231u: return 0x2000004au;
        case 0x2c232u: return 0x2000004bu;
        case 0x2c233u: return 0x2000004cu;
        case 0x2c301u: return 0x2000001du;
        case 0x2c302u: return 0x2000001cu;
        case 0x2c303u: return 0x2000001eu;
        case 0x2c304u: return 0x2000001fu;
        case 0x2c305u: return 0x3000004du;
        case 0x2c307u: return 0x3000004eu;
        case 0x2c308u: return 0x3000004fu;
        case 0x2c309u: return 0x30000050u;
        case 0x2c30au: return 0x30000056u;
        case 0x2c30bu: return 0x40000098u;
        case 0x2c30cu: return 0x40000099u;
        case 0x2c30du: return 0x4000009au;
        case 0x2c30eu: return 0x4000009bu;
        case 0x2c30fu: return 0x400000a2u;
        case 0x2c310u: return 0x400000a4u;
        case 0x2c311u: return 0x400000a6u;
        case 0x2c312u: return 0x30000057u;
        case 0x2c313u: return 0x30000058u;
        case 0x2c314u: return 0x30000059u;
        default:       return 0u;
        }

    case 0x2001u:
        switch (ev) {
        case 0x2c101u: return 0x2100002cu;
        case 0x2c102u: return 0x2100002du;
        case 0x2c103u: return 0x2100002eu;
        case 0x2c104u: return 0x2100002fu;
        case 0x2c105u: return 0x11000016u;
        case 0x2c106u: return 0x11000017u;
        case 0x2c107u: return 0x3000005cu;
        case 0x2c108u: return 0x3100005du;
        case 0x2c109u: return 0x3100005eu;
        case 0x2c10au: return 0x3100005fu;
        case 0x2c10bu: return 0x31000060u;
        case 0x2c10cu: return 0x31000061u;
        case 0x2c10du: return 0x31000062u;
        case 0x2c10eu: return 0x31000063u;
        case 0x2c10fu: return 0x31000064u;
        case 0x2c110u: return 0x31000065u;
        case 0x2c111u: return 0x3000006bu;
        case 0x2c112u: return 0x30000066u;
        case 0x2c113u: return 0x30000069u;
        case 0x2c114u: return 0x3000006au;
        case 0x2c115u: return 0x30000079u;
        case 0x2c116u: return 0x10000018u;
        case 0x2c117u: return 0x10000019u;
        case 0x2c118u: return 0x1000001au;
        case 0x2c119u: return 0x1000001bu;
        case 0x2c11au: return 0x3000005au;
        case 0x2c11bu: return 0x3000005bu;
        case 0x2c11cu: return 0x30000067u;
        case 0x2c11du: return 0x30000068u;
        case 0x2c11eu: return 0x3000007au;
        case 0x2c11fu: return 0x3000007bu;
        case 0x2c122u: return 0x3000007eu;
        case 0x2c123u: return 0x3000007fu;
        case 0x2c128u: return 0x30000095u;
        case 0x2c129u: return 0x30000096u;
        case 0x2c12au: return 0x30000097u;
        case 0x2c12bu: return 0x30000094u;
        default:       return 0u;
        }

    case 0x2002u:
        if (ev == 0x2c413u) { return 0x20000038u; }
        if (ev == 0x2c414u) { return 0x20000039u; }
        return 0u;

    default:
        return 0u;
    }
}

/* @refactored GX9:0x040b7694 */
u32 gx9_camera_q5a_task_loop(void) {
    gx9_mbx_envelope_t *msg_buf = (gx9_mbx_envelope_t *)PTR32(GX9_C3_Q5A_MSG_BUF_ADDR);

    gx9_ext_041b4cb4_bzero(msg_buf, 0x1200u);
    RAM_U32(GX9_C3_Q5A_STATE_CTX_ADDR + 0x1ecu) = 0xffffffffu;
    RAM_U32(GX9_C3_Q5A_STATE_CTX_ADDR + 0x1f4u) = 0xffffffffu;

    gx9_ext_04156300_q5a_subinit_0();
    gx9_ext_040aec4c_q5a_subinit_1();
    gx9_ext_040afddc_q5a_subinit_2();
    gx9_ext_04030894_q5a_subinit_3();
    gx9_ext_03fc5cf8_q5a_subinit_4();
    gx9_ext_040ab778_q5a_subinit_5();
    gx9_ext_041282b6_q5a_subinit_6();

    for (;;) {
        while (gx9_mbx_recv_envelope_timed(0x5au, msg_buf, 0xffffffffu) != 0u) {
            /* retry receive */
        }
        u32 selector = gx9_c3_event_to_selector_map(msg_buf);
        RAM_U32(GX9_C3_Q5A_MSG_BUF_ADDR + 0x14u) = selector;
        gx9_c3_selector_router(selector, msg_buf);
    }
}

/* ========================================================================== */
/* Section 4: Camera Queue 0x5A Root Event Dispatchers, Cal & Gyro Workers    */
/* ========================================================================== */

/* Shared helper for camera session finalize + UI refresh epilogue used by
 * gx9_cam_usb_session_route (0x0416ef98), gx9_cons_cam_op_complete_or_schedule
 * (0x0416fb8c), and gx9_cons_cam_op_complete (0x0416fbf4). */
static u32 gx9_cam_session_finish_and_refresh(u32 commit_mode) {
    u8 op_code = RAM_U8(GX9_CAM_USB_CTX_ADDR + 0x1du);

    RAM_U32(0x0613b10cu) = 0u;
    gx9_ext_041ab19c_osd_flag_clear(1u);
    gx9_ext_041ab19c_osd_flag_clear(0x3au);
    gx9_ext_041ab19c_osd_flag_clear(0x3fu);

    if (op_code == 0x01u || op_code == 0x12u) {
        gx9_ext_04021672_liveview_mode_set(1u);
        gx9_ext_041aa02e_cam_session_lv_stop(0u);
        gx9_ext_0416b072_cam_session_cleanup_lv();
        RAM_U32(0x0613b10cu + 0x0cu) = 0u;
    }
    if (op_code == 0x87u) {
        gx9_ext_04021672_liveview_mode_set(1u);
        gx9_ext_041aa02e_cam_session_lv_stop(0u);
        gx9_ext_0416b072_cam_session_cleanup_lv();
    }
    if (op_code == '8' || op_code == '9' || op_code == ':' || op_code == 'O') {
        gx9_ext_040748fe_cam_session_sub_38(0u);
    }
    if (op_code == 'L' || op_code == 'M' || op_code == 'U' ||
        op_code == 'V' || op_code == 'W' || op_code == 'X' || op_code == 'a') {
        gx9_cons_picture_mode_apply(0u, 1u);
        gx9_cons_settings_dirty_mark();
    }

    gx9_ext_0416bca2_cam_session_commit(commit_mode);
    return gx9_cons_ui_refresh_trigger();
}

/* @refactored GX9:0x03f6d0ec */
u32 gx9_cam_event_primary_dispatch(const gx9_mbx_envelope_t *msg) {
    u32 ev = msg->event_id;
    u32 payload = msg->payload;
    bool trigger_ui_refresh = false;
    bool free_payload = false;

    switch (ev) {
    case 0x00000001u:
        if (payload == 1u) {
            gx9_ext_041f133c_cons_flag16_check_cb();
        } else if (payload == 2u || payload == 5u) {
            gx9_ext_0419100e_cam_ev01_sub2_5();
        } else if (payload == 6u) {
            gx9_ext_04191788_cam_ev01_sub6();
        }
        return 1u;

    case 0x00000002u:
        gx9_ext_03f6d67e_cam_ev02_handler(payload);
        return 1u;

    case 0x00000003u:
        gx9_ext_0421f448_cam_trace_log(0x31000004u);
        if (gx9_cons_mode_slot_is_idle() == 0u) {
            gx9_cons_osd_flag_enable(0x0cu);
            gx9_ext_042b4ef0_cam_state_notify_a(1u, 0u);
            gx9_ext_04241ad4_cam_state_notify_b(1u, 0u);
            gx9_cons_ui_refresh_trigger();
        }
        gx9_ext_0418de96_cam_ui_mode_clear(0u);
        return 1u;

    case 0x00000004u:
        gx9_ext_0421f448_cam_trace_log(0x31000004u);
        gx9_ext_041ad2e8_cam_ev04_prep();
        if (gx9_ext_0414a5f2_cam_ev04_check_a() != 0u ||
            gx9_ext_041b17d6_cam_ev04_check_b() != 0u) {
            gx9_ext_041b17f4_cam_ev04_cleanup();
        }
        gx9_ext_0418de96_cam_ui_mode_clear(0u);
        gx9_ext_042b4ef0_cam_state_notify_a(1u, 0u);
        gx9_ext_04241ad4_cam_state_notify_b(1u, 0u);
        return 1u;

    case 0x0002c20au:
    case 0x0002f023u:
        gx9_ext_0416fa08_cam_q_usb_root(payload);
        return 1u;

    case 0x0002c301u:
        gx9_ext_041b161a_cam_ev_2c301_handler(2u);
        return 1u;

    case 0x0002c302u:
        gx9_ext_041b1610_cam_ev_2c302_handler(2u);
        return 1u;

    case 0x000e8001u:
        gx9_ext_041448a6_cam_ev_e8001_handler(payload);
        return 1u;

    case 0x000e8002u:
        gx9_ext_04144efa_cam_ev_e8002_handler(payload);
        free_payload = true;
        break;

    case 0x000e8003u:
        gx9_ext_041afb18_cam_ev_e8003_handler();
        return 1u;

    case 0x000e8004u:
        return 1u;

    case 0x000e8005u:
        trigger_ui_refresh = true;
        break;

    case 0x000e8006u:
        gx9_ext_041718f4_cam_ev_e8006_handler(msg->msg_class, payload);
        return 1u;

    case 0x000e8110u:
        gx9_cons_osd_flag_enable(0x32u);
        gx9_ext_0418de96_cam_ui_mode_clear(0u);
        gx9_ext_042b4ef0_cam_state_notify_a(1u, 0u);
        gx9_ext_04241ad4_cam_state_notify_b(1u, 0u);
        trigger_ui_refresh = true;
        break;

    case 0x000e8113u:
        gx9_ext_041ab218_osd_flag_pulse(0x32u);
        gx9_ext_0418df66_cam_ev_e8113_post();
        return 1u;

    case 0x000e8301u:
        gx9_ext_041a0864_cam_ev_param_apply(payload);
        trigger_ui_refresh = true;
        break;

    case 0x000e8303u:
        gx9_ext_0420d28c_cam_ev_e8303_handler(msg);
        return 1u;

    case 0x000e8304u:
        gx9_ext_0420d4fa_cam_ev_e8304_handler();
        return 1u;

    case 0x000e8305u:
        gx9_ext_0420d588_cam_ev_e8305_handler();
        free_payload = true;
        break;

    case 0x000e8306u: {
        u32 pkt[6] = { 0u };
        gx9_ext_041b4d08_memcpy_small(pkt, PTR32(payload), sizeof(pkt));
        u8 mode_byte = (u8)(pkt[4] & 0xffu);
        if (pkt[0] != 0u) {
            gx9_ext_041ad4ea_cam_ev_e8306_prep(mode_byte);
            gx9_cons_osd_flag_enable(0u);
            gx9_ext_0418de96_cam_ui_mode_clear(0u);
            gx9_ext_042b4ef0_cam_state_notify_a(1u, 0u);
            gx9_ext_04241ad4_cam_state_notify_b(1u, 0u);
            pkt[5] = 0u;
            pkt[2] = 0u;
        }
        gx9_ext_041b2742_cam_ev_e8306_commit(pkt[2], pkt[5], mode_byte);
        trigger_ui_refresh = true;
        break;
    }

    case 0x000e830au:
        RAM_U32(GX9_MAIN_SETTINGS_BASE_ADDR + 0x5e8u) = payload;
        trigger_ui_refresh = true;
        break;

    case 0x000e830bu:
        for (u32 slot = 0u; slot < 1u; slot++) {
            RAM_U8(GX9_MAIN_SETTINGS_BASE_ADDR + 0x5d9u + slot) = RAM_U8(payload + slot * 4u);
            gx9_ext_041a1268_cam_ev_e830b_apply(RAM_U32(payload + slot * 4u), 2u, slot);
        }
        trigger_ui_refresh = true;
        break;

    case 0x000e830eu: {
        const u32 *args = U32_PTR(payload);
        gx9_ext_041a0874_cam_ev_e830e_apply(args[0], args[1], args[2]);
        gx9_ext_0426bef2_cam_payload_free(payload);
        gx9_ext_0418c2dc_cam_ev_e830e_post();
        trigger_ui_refresh = true;
        break;
    }

    case 0x000e830fu:
        gx9_ext_0425134c_cam_ev_e830f_handler(payload);
        if (msg->sender_task != 0xe8u) {
            return 1u;
        }
        free_payload = true;
        break;

    case 0x000e8310u:
        gx9_ext_041a0864_cam_ev_param_apply(payload);
        gx9_ext_0418c31e_cam_ev_e8310_post();
        trigger_ui_refresh = true;
        break;

    case 0x000e8311u:
        gx9_ext_041ab218_osd_flag_pulse(0x170u);
        trigger_ui_refresh = true;
        break;

    case 0x000e8312u: {
        const u32 *args = U32_PTR(payload);
        gx9_ext_041a0888_cam_ev_e8312_apply(args[0], args[1], args[2]);
        gx9_ext_0426bef2_cam_payload_free(payload);
        trigger_ui_refresh = true;
        break;
    }

    case 0x000e8313u:
        gx9_ext_04251554_cam_ev_e8313_handler();
        return 1u;

    case 0x000e8314u:
        gx9_ext_042515d6_cam_ev_e8314_handler();
        return 1u;

    case 0x000e8410u:
        gx9_ext_0427fea2_cam_ev_e8410_handler(payload);
        return 1u;

    case 0x000e8417u:
        gx9_ext_041aa174_cam_ev_e8417_handler(payload);
        return 1u;

    case 0x000e841au:
        gx9_ext_040970aa_cam_ev_e841a(payload);
        return 1u;

    case 0x000e841bu:
        gx9_ext_0421bef8_cam_ev_e841b_handler(payload);
        return 1u;

    case 0x000e841eu:
        gx9_ext_04265732_cam_ev_e841e_handler(0xffffffffu);
        trigger_ui_refresh = true;
        break;

    case 0x000e842du:
        gx9_ext_041912fe_cam_ev_e842d_handler(payload);
        trigger_ui_refresh = true;
        break;

    case 0x000e8601u:
        gx9_ext_04259e30_cam_ev_e8601_handler(payload);
        return 1u;

    case 0x000e8602u:
        gx9_ext_04259e72_cam_ev_e8602_handler();
        return 1u;

    default:
        return 0u;
    }

    if (trigger_ui_refresh) {
        gx9_cons_ui_refresh_trigger();
    }
    if (free_payload) {
        gx9_ext_0426bef2_cam_payload_free(payload);
    }
    return 1u;
}

/* @refactored GX9:0x03f6d448 */
u32 gx9_cam_event_secondary_dispatch(const gx9_mbx_envelope_t *msg) {
    u32 action_code = 0u;
    u32 arg1 = msg->payload;
    u32 arg2 = 0u;
    u32 last_status = 0u;

    if (gx9_cam_event_primary_dispatch(msg) == 0u) {
        bool run_action = true;

        switch (msg->sender_task) {
        case 0x05u:
            gx9_ext_0409704c_cam_task05_handler(msg);
            run_action = false;
            break;

        case 0x09u:
            gx9_ext_041ad68c_cam_task09_handler(msg);
            run_action = false;
            break;

        case 0x0bu:
            gx9_ext_0425b7fa_cam_task0b_handler(msg);
            run_action = false;
            break;

        case 0x0eu:
            action_code = gx9_ext_04251708_cam_task0e_handler(msg);
            break;

        case 0x2bu:
            action_code = gx9_ext_03f778dc_cam_task2b_handler(msg);
            break;

        case 0x2cu:
        case 0x2fu:
        case 0x30u:
            action_code = gx9_ext_040a0294_cam_task_2c_2f_30(msg);
            break;

        case 0x6bu:
            action_code = gx9_ext_03f77b8c_cam_task6b_handler(msg);
            break;

        case 0xb4u:
            gx9_ext_042657b0_cam_task_b4_handler(msg);
            run_action = false;
            break;

        case 0xe9u:
            action_code = gx9_ext_04253290_cam_task_e9_handler(msg);
            break;

        case 0x3006u: {
            const u32 *src = U32_PTR(msg->payload);
            u32 in_pkt[4]  = { src[0], src[1], src[2], src[3] };
            u32 out_pkt[4] = { src[0], src[1], src[2], src[3] };

            gx9_ext_0426bef2_cam_payload_free(msg->payload);
            gx9_ext_0417aa2e_cam_3006_pre(in_pkt[1], 1u);
            if ((in_pkt[0] & 0xffu) != 0u) {
                if ((in_pkt[0] & 0xffu) == 1u) {
                    gx9_ext_0416adc2_cam_3006_sub1(in_pkt[1], in_pkt[2]);
                }
                run_action = false;
            } else {
                gx9_ext_0417b14c_cam_3006_xlate(in_pkt, out_pkt);
                action_code = out_pkt[1];
                arg1        = out_pkt[2];
                arg2        = out_pkt[3];
                if (gx9_ext_0418a088_cam_3006_filter(action_code, arg1, arg2) != 0u) {
                    run_action = false;
                }
            }
            break;
        }

        default: {
            u32 ev = msg->event_id;
            if ((ev - 0x000e841fu) < 0x0du) {
                action_code = gx9_ext_042b4ae2_cam_ev_range_handler(ev, msg->payload);
            }
            if (ev == 0x000e842cu) {
                gx9_ext_0419af2c_cam_ev_e842c_handler();
            }
            if (ev == 0x000e8438u) {
                action_code = gx9_ext_0414b0c2_cam_ev_e8438_handler(msg);
            }
            if (ev == 0x000e841du) {
                action_code = gx9_ext_0421bf42_cam_ev_e841d_handler(msg->payload);
            }
            break;
        }
        }

        if (run_action && action_code != 0u) {
            gx9_ext_04155a68_cam_action_dispatch(action_code, arg1, arg2);
        }
    }

    for (u32 slot = 0u; slot < 1u; slot++) {
        u32 slot_addr = GX9_MODE_SLOT_BASE_ADDR - 0x50u + slot;
        last_status = RAM_U8(slot_addr);
        if (last_status == 4u && gx9_ext_0426be72_cam_slot_busy_check() == 0u) {
            gx9_ext_041ad302_cam_slot_cleanup_a();
            gx9_ext_041ad31a_cam_slot_cleanup_b(slot);
            gx9_ext_042f2210_cam_slot_cleanup_c(slot);
            last_status = gx9_ext_04155d84_cam_slot_finish_notify(0u, slot);
            RAM_U8(slot_addr) = 5u;
        }
    }
    return last_status;
}

/* @refactored GX9:0x04003ab2 */
u32 gx9_cam_sensor_param_query(u32 param_id, u32 out_addr) {
    u8 cfg_buf[28];

    gx9_ext_04003bf4_sensor_cfg_init(cfg_buf);
    return gx9_ext_04003120_sensor_param_read(param_id, cfg_buf, out_addr);
}

/* @refactored GX9:0x040a2464 */
u32 gx9_cam_slot_state_update(u32 slot_idx, u32 activate) {
    u32 err_code;

    if (slot_idx >= 4u) {
        return gx9_diag_log_error(0x1227u);
    }

    u32 cur_mode = RAM_U32(GX9_CAM_CAL_CTRL_BASE_ADDR + 0x668u);
    if (activate == 0u) {
        if (RAM_U32(GX9_CAM_CAL_SLOT_ARRAY_ADDR + slot_idx * 4u) == 0u && slot_idx != 0u) {
            err_code = 0x9203u;
        } else if (cur_mode < 5u) {
            if (cur_mode == 3u) {
                RAM_U32(GX9_CAM_CAL_SLOT_ARRAY_ADDR + slot_idx * 4u) = 3u;
                return slot_idx;
            }
            RAM_U32(GX9_CAM_CAL_SLOT_ARRAY_ADDR + slot_idx * 4u) = 3u;
            u32 active_count = gx9_cam_slot_count_matching(1u);
            if (active_count != 0u) {
                return active_count;
            }
            u32 pending_count = gx9_cam_slot_count_matching(2u);
            if (pending_count == 0u) {
                RAM_U32(GX9_CAM_CAL_SLOT_STATE_ADDR + 0x18u) = 4u;
                return 4u;
            }
            return pending_count;
        } else {
            err_code = 0x1226u;
        }
    } else {
        if (cur_mode < 5u) {
            if (cur_mode == 0u || (cur_mode == 2u && slot_idx == 3u)) {
                RAM_U32(GX9_CAM_CAL_SLOT_STATE_ADDR + 0x18u) = 1u;
            }
            RAM_U32(GX9_CAM_CAL_SLOT_ARRAY_ADDR + slot_idx * 4u) = 1u;
            return slot_idx;
        }
        err_code = 0x1225u;
    }

    return gx9_diag_log_error(err_code);
}

/* @refactored GX9:0x040a24ea */
u32 gx9_cam_slot_is_active(u32 slot_idx) {
    return (RAM_U32(GX9_CAM_CAL_SLOT_ARRAY_ADDR + slot_idx * 4u) == 1u) ? 1u : 0u;
}

/* @refactored GX9:0x040a3026 */
u32 gx9_cam_slot_count_matching(u32 target_state) {
    u32 matches = 0u;
    for (u32 i = 0u; i < 4u; i++) {
        if (RAM_U32(GX9_CAM_CAL_SLOT_ARRAY_ADDR + i * 4u) == target_state) {
            matches = (matches + 1u) & 0xffu;
        }
    }
    return matches;
}

/* @refactored GX9:0x040bf3e0 */
u32 gx9_cam_usb_cal_cmd_dispatch(u32 req_addr, u32 reply_addr, u32 reply_len_addr) {
    u16 cmd_code = RAM_U16(req_addr);
    u8 arg_byte  = RAM_U8(req_addr + 2u);

    RAM_U8(reply_addr + 0u) = RAM_U8(req_addr + 0u);
    RAM_U8(reply_addr + 1u) = RAM_U8(req_addr + 1u);
    RAM_U16(reply_len_addr) = 2u;

    switch (cmd_code) {
    case 0x0101u:
        return 0x0101u;

    case 0x0102u: {
        u16 val;
        RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfbcu) |= 0x0040u;
        RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfc2u) &= 0xff7fu;
        gx9_cam_sensor_param_query(0u, GX9_CAM_CAL_QUERY_OUT_ADDR);
        val = (u16)(RAM_U16(GX9_EEP_BASE_03EA0000 + 0x5f6u) | 1u);
        RAM_U16(GX9_EEP_BASE_03EA0000 + 0x5f6u) = val;
        return val;
    }

    case 0x0201u:
        RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0x7e4u) = 0u;
        RAM_U16(GX9_EEP_CAL_EXT_57C0_ADDR) = 0u;
        return 0u;

    case 0x0202u: {
        u16 val = (u16)(RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0x7e4u) | 0xc001u);
        RAM_U16(GX9_CAM_CAL_STATUS_WORD_ADDR) = val;
        return val;
    }

    case 0x0203u:
        RAM_U16(GX9_CAM_CAL_STATUS_WORD_ADDR) =
            (u16)(RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0x7e4u) | 0xc002u);
        RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0x3b4u) = arg_byte;
        return GX9_CAM_CAL_CTRL_BASE_ADDR;

    case 0x0204u:
        RAM_U16(GX9_CAM_CAL_STATUS_WORD_ADDR) =
            (u16)(RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0x7e4u) | 0xc004u);
        RAM_U16(GX9_EEP_CAL_EXT_BASE_03F00000 + 0x57c2u) = arg_byte;
        return GX9_EEP_CAL_EXT_BASE_03F00000;

    case 0x0205u:
        RAM_U16(GX9_CAM_CAL_STATUS_WORD_ADDR) =
            (u16)(RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0x7e4u) | 0xc008u);
        RAM_U16(GX9_EEP_CAL_EXT_BASE_03F00000 + 0x57c4u) = arg_byte;
        return GX9_EEP_CAL_EXT_BASE_03F00000;

    case 0x0206u:
        RAM_U16(GX9_CAM_CAL_STATUS_WORD_ADDR) =
            (u16)(RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0x7e4u) | 0xc010u);
        RAM_U16(GX9_EEP_CAL_EXT_BASE_03F00000 + 0x57c6u) = arg_byte;
        return GX9_EEP_CAL_EXT_BASE_03F00000;

    case 0x0207u:
        RAM_U16(GX9_CAM_CAL_STATUS_WORD_ADDR) =
            (u16)(RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0x7e4u) | 0xc040u);
        RAM_U16(GX9_EEP_CAL_EXT_BASE_03F00000 + 0x57c8u) = arg_byte;
        return GX9_EEP_CAL_EXT_BASE_03F00000;

    case 0x0209u: {
        u16 pair0 = pack_u16(RAM_U8(req_addr + 3u), RAM_U8(req_addr + 2u));
        u16 pair1 = pack_u16(RAM_U8(req_addr + 5u), RAM_U8(req_addr + 4u));
        RAM_U16(GX9_CAM_CAL_STATUS_WORD_ADDR) =
            (u16)(RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0x7e4u) | 0xc200u);
        RAM_U16(GX9_EEP_CAL_EXT_57C0_ADDR + 0x0cu) = pair0;
        RAM_U16(GX9_EEP_CAL_EXT_57C0_ADDR + 0x0eu) = pair1;
        return GX9_EEP_CAL_EXT_57C0_ADDR + 0x0eu;
    }

    case 0x0701u:
    case 0x0702u:
    case 0x0703u:
    case 0x0705u:
    case 0x0706u:
        for (u32 i = 0u; i < 10u; i++) {
            RAM_U8(reply_addr + 2u + i) = RAM_U8(GX9_SYS_CAL_DATA_10B_ADDR + i);
        }
        RAM_U16(reply_len_addr) = 0x0cu;
        return 0x0cu;

    case 0x0103u:
    case 0x0704u:
    case 0x0801u:
    case 0x080bu:
    case 0x080cu:
    case 0x0901u:
    case 0x0902u:
    case 0x0903u:
    case 0x0905u:
    case 0x0913u:
    case 0x091au:
    case 0x091bu:
    case 0x09ffu:
    case 0x0a01u:
    case 0x0a02u:
        return gx9_cam_usb_cal_ext_trampoline(cmd_code, req_addr, reply_addr, reply_len_addr);

    default:
        if (cmd_code > 0x0206u && cmd_code < 0x0602u) {
            return 0x02fbu;
        }
        return cmd_code;
    }
}

/* Signed 16-bit clamp helper matching the firmware's gyro readout saturator. */
static u16 gx9_clamp_gyro_sample_s16(s32 sample) {
    if (sample >= 0x8000) {
        return 0x7fffu;
    }
    if (sample < -0x7fff) {
        return 0x8000u;
    }
    return (u16)(u32)sample;
}

/* @refactored GX9:0x040d28cc */
u32 gx9_cam_usb_cal_ext_handler(u32 cmd_code, u32 req_addr, u32 reply_addr, u32 reply_len_addr) {
    u16 ctrl_flags = RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfc2u);
    u16 *state     = U16_PTR(GX9_CAM_CAL_STATE_5F9B910_ADDR);
    u8  status_b   = (u8)state[2];

    switch (cmd_code) {
    case 0x0801u: {
        u8 sub = RAM_U8(req_addr + 2u);
        if (sub == 1u) {
            RAM_U8(reply_addr + 2u) = ((state[0] & 0x4000u) != 0u) ? 1u : 0u;
            state[0] |= 0x4000u;
            state[0x2eu] = (RAM_U8(req_addr + 3u) == 0u) ? 0u : 1u;
        } else if (sub == 2u) {
            RAM_U8(reply_addr + 2u) = (u8)state[2];
            RAM_U8(reply_addr + 3u) = RAM_U8(GX9_CAM_CAL_STATE_5F9B910_ADDR + 5u);
        } else if (sub == 3u) {
            u16 *dst_vals = U16_PTR(GX9_EEP_CAL_BASE_03EE0000 + 0x4e40u);
            u16 *src_vals = U16_PTR(GX9_EEP_CAL_BASE_03EE0000 + 0x4e60u);
            if (RAM_U8(req_addr + 3u) == 0u) {
                s32 num = (s32)RAM_U16(GX9_EEP_CAL_SCALE_PAIR_ADDR + 0u);
                s32 den = (s32)RAM_U16(GX9_EEP_CAL_SCALE_PAIR_ADDR + 2u);
                dst_vals[0] = (u16)((((num * (s32)src_vals[0] * 10) / den) + 5) / 10);
                dst_vals[1] = (u16)((((num * (s32)src_vals[1] * 10) / den) + 5) / 10);
                dst_vals[2] = (u16)((((num * (s32)src_vals[2] * 10) / den) + 5) / 10);
                dst_vals[3] = (u16)((((num * ((s32)src_vals[3] - 0x80) * 10) / den) + 0x505) / 10);
                dst_vals[4] = (u16)((((num * ((s32)src_vals[4] - 0x80) * 10) / den) + 0x505) / 10);
                dst_vals[5] = (u16)((((num * ((s32)src_vals[5] - 0x80) * 10) / den) + 0x505) / 10);
            } else {
                for (u32 i = 0u; i < 6u; i++) {
                    dst_vals[i] = src_vals[i];
                }
            }
        } else if (sub == 9u) {
            RAM_U8(reply_addr + 2u) = ((RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfc2u) & 4u) != 0u) ? 1u : 0u;
            RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfc2u) |= 4u;
            state[0] |= 0x0010u;
        }
        RAM_U16(reply_len_addr) = 0x26u;
        return 0x26u;
    }

    case 0x080cu: {
        u8 sub = RAM_U8(req_addr + 2u);
        if (sub == 1u) {
            RAM_U8(reply_addr + 2u) = ((ctrl_flags & 4u) != 0u) ? 1u : 0u;
            RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfc2u) |= 4u;
            state[0] |= 0x0010u;
        } else if (sub == 2u) {
            RAM_U8(reply_addr + 2u) = status_b;
        }
        RAM_U16(reply_len_addr) = 10u;
        return 10u;
    }

    case 0x0901u:
    case 0x0a01u:
        RAM_U8(GX9_CAM_CAL_STATE_5F9B910_ADDR + 6u) = 0u;
        return cmd_code;

    case 0x0902u:
    case 0x0903u:
    case 0x0904u:
    case 0x0905u:
    case 0x09ffu:
        if (RAM_U8(req_addr + 2u) == 1u) {
            u16 count = pack_u16(RAM_U8(req_addr + 4u), RAM_U8(req_addr + 3u));
            RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfc2u) = (u16)(ctrl_flags | 0x0020u);
            RAM_U8(GX9_CAM_CAL_STATE_5F9B910_ADDR + 6u) = 1u;
            state[0x1fu] = (count == 0u) ? 1u : count;
            state[0x1eu] = (u16)cmd_code;
        }
        return cmd_code;

    case 0x0913u: {
        u8 sub = RAM_U8(req_addr + 2u);
        if (sub == 0u) {
            RAM_U8(GX9_CAM_CAL_STATE_5F9B910_ADDR + 6u) = 0u;
            return cmd_code;
        }
        u16 ctrl_fc0 = RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfc0u);
        if (sub == 1u) {
            state[0x16u] = RAM_U8(req_addr + 3u);
            state[0x17u] = pack_u16(RAM_U8(req_addr + 6u), RAM_U8(req_addr + 5u));
            state[0x1au] = 0u;
            RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfc2u) = (u16)(ctrl_flags | 0x0010u);
            RAM_U16(GX9_CAM_CAL_MASK_WORD_ADDR) = (u16)(ctrl_fc0 & 0xbfffu);
        } else if (sub == 2u) {
            state[0x18u] = RAM_U16(req_addr + 3u);
            state[0x19u] = RAM_U16(req_addr + 5u);
            state[0x1au] = 0u;
            RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfc2u) = (u16)(ctrl_flags & 0xffefu);
            RAM_U16(GX9_CAM_CAL_MASK_WORD_ADDR) = (u16)(ctrl_fc0 | 0x4000u);
        } else {
            return ctrl_fc0;
        }
        RAM_U8(GX9_CAM_CAL_STATE_5F9B910_ADDR + 6u) = 1u;
        return ctrl_fc0;
    }

    case 0x091au:
        return cmd_code;

    case 0x091bu: {
        u8 sub = RAM_U8(req_addr + 2u);
        if (sub == 0x01u) {
            u32 mode = RAM_U8(req_addr + 3u);
            RAM_U32(GX9_CAM_CAL_STATE_5F9B910_ADDR + 0x38u) = mode;
            gx9_cam_gyro_cmd_enqueue(0xa2u, 2u, 0u, 0u);
            mode = RAM_U32(GX9_CAM_CAL_STATE_5F9B910_ADDR + 0x38u);
            if (mode == 0u) {
                RAM_U8(GX9_CAM_CAL_STATE_5F9B910_ADDR + 6u) = 0u;
            } else if (mode == 1u || mode == 5u) {
                state[0x16u] = RAM_U8(req_addr + 5u);
                state[0x17u] = pack_u16(RAM_U8(req_addr + 8u), RAM_U8(req_addr + 7u));
                state[0x1au] = RAM_U16(req_addr + 9u);
                RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfc2u) |= 0x0010u;
                RAM_U16(GX9_CAM_CAL_MASK_WORD_ADDR) =
                    (u16)(RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfc0u) & 0xbfffu);
                RAM_U8(GX9_CAM_CAL_STATE_5F9B910_ADDR + 6u) = 1u;
            } else if (mode == 4u) {
                state[0x16u] = RAM_U8(req_addr + 5u);
                RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfc2u) |= 0x0010u;
                RAM_U16(GX9_CAM_CAL_MASK_WORD_ADDR) =
                    (u16)(RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfc0u) & 0xbfffu);
                RAM_U8(GX9_CAM_CAL_STATE_5F9B910_ADDR + 6u) = 1u;
            } else if (mode == 2u || mode == 6u || mode == 7u || mode == 8u) {
                if (mode == 8u) {
                    gx9_cam_gyro_cmd_enqueue(0xa2u, 0x11u, 0u, 0u);
                }
                state[0x18u] = RAM_U16(req_addr + 5u);
                state[0x19u] = RAM_U16(req_addr + 7u);
                state[0x1au] = RAM_U16(req_addr + 9u);
                RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfc2u) &= 0xffefu;
                RAM_U16(GX9_CAM_CAL_MASK_WORD_ADDR) =
                    (u16)(RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfc0u) | 0x4000u);
                RAM_U8(GX9_CAM_CAL_STATE_5F9B910_ADDR + 6u) = 1u;
            } else if (mode == 3u) {
                u32 gx = 0u, gy = 0u, gz = 0u;
                u8 *reply = U8_PTR(reply_addr);

                gx9_cam_gyro_read_bank0(&gx, &gy, &gz);
                write_le16(reply + 0x02u, gx9_clamp_gyro_sample_s16((s32)gx));
                write_le16(reply + 0x04u, gx9_clamp_gyro_sample_s16((s32)gy));
                write_le16(reply + 0x06u, gx9_clamp_gyro_sample_s16((s32)gz));

                gx9_cam_gyro_read_bank1(&gx, &gy, &gz);
                write_le16(reply + 0x08u, gx9_clamp_gyro_sample_s16((s32)gx));
                write_le16(reply + 0x0au, gx9_clamp_gyro_sample_s16((s32)gy));
                write_le16(reply + 0x0cu, gx9_clamp_gyro_sample_s16((s32)gz));

                gx9_cam_gyro_read_bank2(&gx, &gy, &gz);
                write_le16(reply + 0x0eu, gx9_clamp_gyro_sample_s16((s32)gx));
                write_le16(reply + 0x10u, gx9_clamp_gyro_sample_s16((s32)gy));
                write_le16(reply + 0x12u, gx9_clamp_gyro_sample_s16((s32)gz));
            } else {
                state[0x1cu] = 0u;
                state[0x1du] = 0u;
                RAM_U8(GX9_CAM_CAL_STATE_5F9B910_ADDR + 6u) = 0u;
            }
        } else if (sub == 0xe0u) {
            u8 op = RAM_U8(req_addr + 3u);
            if (op == 1u) {
                state[0x3au] = RAM_U8(req_addr + 5u);
                state[1] |= 2u;
            } else if (op == 2u) {
                RAM_U8(reply_addr + 2u) = status_b;
                for (u32 i = 0u; i < 32u; i++) {
                    RAM_U8(reply_addr + 4u + i) = RAM_U8(GX9_EEP_CAL_TABLE_4FE0_ADDR + i);
                }
            }
        } else if (sub == 0xe1u) {
            u8 op = RAM_U8(req_addr + 3u);
            if (op == 1u) {
                state[0x0fu] = RAM_U8(req_addr + 5u);
                state[1] = (u16)((state[1] & 0xfff7u) | 4u);
                state[0x0eu] = 0u;
            } else if (op == 2u) {
                RAM_U8(reply_addr + 2u) = status_b;
            }
        } else if (sub == 0xfau) {
            u8 op = RAM_U8(req_addr + 3u);
            if (op == 1u) {
                state[1] |= 1u;
                state[0x2cu] = 0u;
            } else if (op == 2u) {
                RAM_U8(reply_addr + 2u) = status_b;
            }
        } else if (sub == 0xfeu) {
            RAM_U16(GX9_CAM_CAL_HW_REG_BASE_ADDR + 8u) |= 2u;
            state[0x5cu] = 0x00ffu;
        } else if (sub == 0xffu) {
            u16 w0 = RAM_U16(req_addr + 3u);
            u16 w1 = RAM_U16(req_addr + 5u);
            u16 w2 = RAM_U16(req_addr + 7u);
            u16 w3 = RAM_U16(req_addr + 9u);
            state[0x5cu] = w0;
            state[0x5du] = w1;
            state[0x5eu] = w2;
            state[0x5fu] = w3;
            gx9_cam_gyro_cmd_enqueue((u8)w0, w1, w2, w3);
            if (((u8)state[0x5cu] & 0x80u) != 0u) {
                state[0x60u] = 0u;
                state[0x61u] = 0u;
                state[0x62u] = 0u;
            } else {
                state[0x64u] = 1u;
                state[0x65u] = 0u;
            }
            RAM_U8(reply_addr + 2u) = RAM_U8(GX9_CAM_CAL_STATE_5F9B910_ADDR + 0xb8u);
            RAM_U8(reply_addr + 3u) = RAM_U8(GX9_CAM_CAL_STATE_5F9B910_ADDR + 0xb9u);
            for (u32 i = 0u; i < 6u; i++) {
                RAM_U8(reply_addr + 4u + i) = RAM_U8(GX9_CAM_CAL_STATE_5F9B910_ADDR + 0xc0u + i);
            }
        }
        RAM_U16(reply_len_addr) = 0x26u;
        return 0x26u;
    }

    case 0x0a02u: {
        u16 next_flags = (u16)(ctrl_flags | 8u);
        u8 sub = RAM_U8(req_addr + 2u);
        if (sub == 1u) {
            RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfc2u) = next_flags;
            RAM_U8(GX9_CAM_CAL_STATE_5F9B910_ADDR + 6u) = 1u;
            state[1] = (u16)(state[1] | 0x0020u);
            return state[1];
        }
        if (sub == 2u) {
            RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfc2u) = next_flags;
            RAM_U8(GX9_CAM_CAL_STATE_5F9B910_ADDR + 6u) = 1u;
            state[1] = (u16)(state[1] & 0xffdfu);
            return state[1];
        }
        return next_flags;
    }

    default:
        return cmd_code;
    }
}

/* @refactored GX9:0x040da044 */
u32 gx9_cam_usb_cal_ext_trampoline(u32 cmd_code, u32 req_addr, u32 reply_addr, u32 reply_len_addr) {
    return gx9_cam_usb_cal_ext_handler(cmd_code, req_addr, reply_addr, reply_len_addr);
}

/* @refactored GX9:0x040e6b54 */
u32 gx9_cam_b0_and_cal_packet_dispatch(u32 msg_ptr) {
    u8 unpack_a[4];
    u8 unpack_b[12];

    if (gx9_ext_0406c974_c3_validator(msg_ptr) != 0u) {
        return gx9_ext_0406c902_c3_b0_request(msg_ptr);
    }

    if (msg_ptr == 0u) {
        gx9_diag_log_error(0x124du);
    } else {
        gx9_memcpy(PTR32(GX9_CAM_CAL_PKT_BUF_ADDR), PTR32(msg_ptr), 8u);
    }

    RAM_U32(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfb4u) = 1u;
    u8 sub_op = RAM_U8(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfa9u);
    if (sub_op != 0x01u && sub_op != 0x1du) {
        gx9_ext_040da038_cal_pkt_prepare();
    }

    u8 pkt_type = RAM_U8(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfa8u);
    if (pkt_type != 0x30u) {
        return pkt_type;
    }

    gx9_ext_040be32c_cal_pkt_unpack(
        sub_op,
        GX9_CAM_CAL_DATA_BUF_ADDR + 0x4b2u,
        GX9_CAM_CAL_DATA_BUF_ADDR - 0x718u,
        GX9_CAM_CAL_DATA_BUF_ADDR + 0x4b0u,
        GX9_CAM_CAL_DATA_BUF_ADDR - 0x712u,
        GX9_CAM_CAL_DATA_BUF_ADDR - 0x70eu,
        GX9_CAM_CAL_DATA_BUF_ADDR - 0x75cu,
        GX9_CAM_CAL_DATA_BUF_ADDR,
        unpack_a,
        unpack_b
    );

    RAM_U8(0x05f7da90u + 0x24bu) = RAM_U8(GX9_CAM_CAL_DATA_BUF_ADDR);
    RAM_U8(GX9_CAM_CAL_CTRL_BASE_ADDR + 0x3fcu) = 0u;
    u16 ctrl_fbc = (u16)(RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfbcu) & 0xfff9u);
    RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfbcu) = (u16)(ctrl_fbc | 1u);
    RAM_U16(GX9_EEP_CAL_FLAG_1E34_ADDR) = 0x0fu;
    RAM_U8(0x05ecdec4u) = 0u;
    RAM_U16(0x05ec2a3cu + 4u) = 0u;

    sub_op = RAM_U8(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfa9u);

    if (sub_op < 0x0fu) {
        u32 target = 0x040be4dau + (u32)RAM_U8(0x040be4dau + sub_op) * 2u;
        return ((lumix_u32_fn0_t)(uintptr_t)target)();
    }

    switch (sub_op) {
    case 0x0fu:
        ctrl_fbc = (u16)(ctrl_fbc | 0x0081u);
        RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfbcu) = ctrl_fbc;
        return ctrl_fbc;

    case 0x11u:
        ctrl_fbc = (u16)(ctrl_fbc | 0x8001u);
        RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfbcu) = ctrl_fbc;
        return ctrl_fbc;

    case 0x16u:
        ctrl_fbc = (u16)(ctrl_fbc | 0x0009u);
        RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfbcu) = ctrl_fbc;
        return ctrl_fbc;

    case 0x17u:
        ctrl_fbc = (u16)(ctrl_fbc | 0x0011u);
        RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfbcu) = ctrl_fbc;
        return ctrl_fbc;

    case 0x1au:
    case 0x1fu:
    case 0x21u: {
        u32 src_word_addr = (sub_op == 0x1au) ? (GX9_EEP_BASE_03EA0000 + 0x1b40u)
                          : (sub_op == 0x1fu) ? (GX9_EEP_BASE_03EA0000 + 0x1b44u)
                                              : (GX9_EEP_BASE_03EA0000 + 0x1b42u);
        u16 status_val;
        RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0x3b4u) = RAM_U16(src_word_addr);
        status_val = (u16)(RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0x7e4u) | 0x8002u);
        RAM_U16(GX9_CAM_CAL_STATUS_WORD_ADDR) = status_val;
        return status_val;
    }

    case 0x64u:
        RAM_U8(0x05f7da90u + 0x24bu) = 4u;
        RAM_U8(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xb08u) = 4u;
        return gx9_ext_04255302_cal_64_exec(0u);

    case 0x74u: {
        u8 val = RAM_U8(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfadu);
        RAM_U8(GX9_CAM_CAL_CTRL_BASE_ADDR + 0x3fbu) = val;
        return val;
    }

    case 0x75u:
        RAM_U8(0x05f7da90u + 0x24bu) = 6u;
        RAM_U8(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xb08u) = 6u;
        RAM_U8(0x05f7da90u + 0x240u) |= 8u;
        RAM_U8(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfb0u) = 1u;
        return GX9_CAM_CAL_CTRL_BASE_ADDR;

    case 0x99u:
        RAM_U8(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xc2cu) = 0u;
        if (gx9_ext_04063a7c_cal_99_check() == 0u) {
            return 0u;
        }
        return gx9_ext_04063abe_cal_99_exec();

    case 0x9eu: {
        u32 sub_idx;
        RAM_U16(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfbcu) = (u16)(ctrl_fbc | 0x2001u);
        sub_idx = RAM_U8(GX9_CAM_CAL_CTRL_BASE_ADDR + 0xfadu);
        if (sub_idx < 5u) {
            u32 target = 0x040be796u + (u32)RAM_U8(0x040be796u + sub_idx) * 2u;
            return ((lumix_u32_fn0_t)(uintptr_t)target)();
        }
        return sub_idx;
    }

    case 0xeau:
    case 0xebu:
    case 0xecu:
    case 0xedu:
        return gx9_ext_040da03c_cal_pkt_ext_exec();

    default:
        if (sub_op >= 0x65u && sub_op < 0x71u) {
            u32 target = 0x040be52eu + (u32)RAM_U8(0x040be4c9u + sub_op) * 2u;
            return ((lumix_u32_fn0_t)(uintptr_t)target)();
        }
        if (sub_op >= 0x9fu && sub_op < 0xb9u) {
            u32 target = 0x040be5b8u + (u32)RAM_U8(0x040be519u + sub_op) * 2u;
            return ((lumix_u32_fn0_t)(uintptr_t)target)();
        }
        if (sub_op >= 0xeeu && sub_op < 0xf9u) {
            u32 target = 0x040be5f8u + (u32)RAM_U8(0x040be50au + sub_op) * 2u;
            return ((lumix_u32_fn0_t)(uintptr_t)target)();
        }
        if (sub_op == 0x71u) {
            return sub_op - 0x65u;
        }
        return sub_op;
    }
}

/* @refactored GX9:0x0413b23e */
u32 gx9_cam_gyro_cmd_enqueue(u32 cmd_id, u32 arg1, u32 arg2, u32 arg3) {
    if (cmd_id == 0u) {
        return 1u;
    }

    u32 wr_base = RAM_U32(GX9_GYRO_WR_PTR_ADDR);
    u32 rd_base = RAM_U32(GX9_GYRO_RD_PTR_ADDR);
    u32 wr_idx  = RAM_U32(wr_base + 0x200u);
    u32 rd_idx  = RAM_U32(rd_base + 0x5204u);

    if (((wr_idx + 1u) & 0x3fu) == (rd_idx & 0x3fu)) {
        return 0u;
    }

    u32 slot = wr_idx & 0x3fu;
    RAM_U16(wr_base + slot * 8u + 0u) = (u16)cmd_id;
    RAM_U16(wr_base + slot * 8u + 2u) = (u16)arg1;
    RAM_U16(wr_base + slot * 8u + 4u) = (u16)arg2;
    RAM_U16(wr_base + slot * 8u + 6u) = (u16)arg3;
    RAM_U32(wr_base + 0x200u) = wr_idx + 1u;
    RAM_U8(GX9_GYRO_CMD_COUNT_ARRAY_ADDR + cmd_id) += 1u;
    return 1u;
}

/* @refactored GX9:0x0413ba80 */
u32 gx9_cam_gyro_read_bank0(u32 *out_x, u32 *out_y, u32 *out_z) {
    u32 bank_ptr = RAM_U32(GX9_GYRO_CTX_PTR_ADDR + 0x40u);
    u32 z;

    *out_x = RAM_U32(bank_ptr + 0x4c8u);
    *out_y = RAM_U32(bank_ptr + 0x4ccu);
    z      = RAM_U32(bank_ptr + 0x4d0u);
    *out_z = z;
    return z;
}

/* @refactored GX9:0x0413ba9e */
u32 gx9_cam_gyro_read_bank1(u32 *out_x, u32 *out_y, u32 *out_z) {
    u32 bank_ptr = RAM_U32(GX9_GYRO_CTX_PTR_ADDR + 0x40u);
    u32 z;

    *out_x = RAM_U32(bank_ptr + 0x4d4u);
    *out_y = RAM_U32(bank_ptr + 0x4d8u);
    z      = RAM_U32(bank_ptr + 0x4dcu);
    *out_z = z;
    return z;
}

/* @refactored GX9:0x0413babc */
u32 gx9_cam_gyro_read_bank2(u32 *out_x, u32 *out_y, u32 *out_z) {
    u32 bank_ptr = RAM_U32(GX9_GYRO_CTX_PTR_ADDR + 0x40u);
    u32 z;

    *out_x = RAM_U32(bank_ptr + 0x4e0u);
    *out_y = RAM_U32(bank_ptr + 0x4e4u);
    z      = RAM_U32(bank_ptr + 0x4e8u);
    *out_z = z;
    return z;
}

/* @refactored GX9:0x0416ef98 */
u32 gx9_cam_usb_session_route(void) {
    RAM_U8(GX9_CAM_USB_ROUTE_CTX_ADDR - 0x27u) = 0u;
    for (u32 i = 0u; i < 10u; i++) {
        RAM_U8(GX9_MAIN_SETTINGS_BASE_ADDR + 0x348du + i) = 0u;
    }

    u8 op_id = RAM_U8(GX9_CAM_USB_ROUTE_CTX_ADDR - 0x1fu);
    if (gx9_ext_0416a604_cam_session_prop_get(op_id, 3u) != 0u) {
        op_id = RAM_U8(GX9_CAM_USB_ROUTE_CTX_ADDR - 0x1fu);
        if (op_id == 0x1du) {
            s8 delta = (s8)(gx9_ext_0416a604_cam_session_prop_get(0x1du, 8u) -
                            RAM_U8(GX9_CAM_USB_ROUTE_CTX_ADDR - 0x1du));
            gx9_ext_04171e98_cam_session_prop_apply(0u, delta);
        } else if (op_id != 0x10u && op_id != '!' && op_id != 'v') {
            s8 delta = (s8)(gx9_ext_0416a604_cam_session_prop_get(op_id, 8u) -
                            RAM_U8(GX9_CAM_USB_ROUTE_CTX_ADDR - 0x1du));
            gx9_ext_04171e98_cam_session_prop_apply(RAM_U8(0x0613b113u), delta);
        }
    }

    op_id = RAM_U8(GX9_CAM_USB_ROUTE_CTX_ADDR - 0x1fu);
    if (op_id < 0x8eu) {
        u32 target = (u32)((s32)0x0416f028u + RAM_S32(0x0416f028u + (u32)op_id * 4u));
        return ((lumix_u32_fn1_t)(uintptr_t)target)(GX9_CAM_USB_ROUTE_CTX_ADDR);
    }

    u32 phase = RAM_U8(GX9_CAM_USB_ROUTE_CTX_ADDR - 0x27u);
    if (phase == 1u) {
        RAM_U8(GX9_CAM_USB_ROUTE_CTX_ADDR + 0x5du) = 0u;
        RAM_U8(GX9_CAM_USB_ROUTE_CTX_ADDR + 0x5eu) = 0u;
        gx9_ext_0416a74a_cam_session_notify(1u, op_id, 2u);
        return gx9_cons_ui_refresh_trigger();
    }
    if (phase == 2u) {
        return gx9_cam_session_finish_and_refresh(0u);
    }
    if (phase == 3u) {
        return gx9_cam_session_finish_and_refresh(3u);
    }
    if (phase == 4u) {
        u8 sub_op = RAM_U8(GX9_CAM_USB_ROUTE_CTX_ADDR - 0x1fu);
        if (sub_op < 0x8cu) {
            u32 target = (u32)((s32)0x0416ed10u + RAM_S32(0x0416ed10u + (u32)sub_op * 4u));
            return ((lumix_u32_fn0_t)(uintptr_t)target)();
        }
        return 0u;
    }
    return phase;
}

/* @refactored GX9:0x0418dfde */
u32 gx9_cam_usb_mode_is_active(void) {
    return (RAM_U32(GX9_CAM_USB_ACTIVE_CTX_ADDR + 0x14u) != 0u) ? 1u : 0u;
}

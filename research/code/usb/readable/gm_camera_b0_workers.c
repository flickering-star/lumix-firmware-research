/* Readable C11 refactoring of Panasonic Lumix GM5 / GM1S / GM1 camera consumer
 * task, USBMNT B0 local workers, Class-3 lens-bridge helpers, and event/selector
 * dispatchers (cluster: gm_camera_b0_workers, 73 groups / 131 model entries).
 *
 * Canonical representative addresses in unified functions follow GM5; where
 * GM1S or GM1 use different RAM/ROM addresses or scalar constants, deltas are
 * documented inline. Functions whose control flow or mapping tables diverge
 * across models are provided as dedicated per-model variants.
 *
 * Descriptive protocol documentation only; not rebuildable camera firmware.
 */

#include "lumix_usb_common.h"

/* --------------------------------------------------------------------------
 * Local helper structs for readable field access
 * -------------------------------------------------------------------------- */

/* 16-byte RTOS mailbox envelope exchanged with camera queue 0x26 (GM5/GM1S)
 * or 0x27 (GM1). */
typedef struct {
    u16 src_queue;     /* +0x00: sender queue ID (e.g., 0x26 GM5/GM1S, 0x27 GM1) */
    u16 src_task;      /* +0x02: sender task ID (e.g., 0x1a GM5/GM1S, 0x1b GM1, 0x2001) */
    u32 event_id;      /* +0x04: event identifier (e.g., 0x1a201..0x1a314) */
    u32 payload;       /* +0x08: message pointer or inline scalar argument */
    u32 flags;         /* +0x0c: dispatch class / control flag (0, 1, or 2) */
} gm_cam_mbx_msg_t;

/* 8-byte open-addressed hash table slot used by the camera event mapper. */
typedef struct {
    u32 key_offset;    /* event_id - 0x1a200 (GM5/GM1S) or event_id - 0x1b200 (GM1) */
    u32 target_pc;     /* ROM handler label address selecting the mapped event ID */
} gm_cam_event_hash_entry_t;

/* --------------------------------------------------------------------------
 * External CPU / RTOS / Firmware Callee Declarations (GM5 canonical addresses
 * unless suffixed with model tag)
 * -------------------------------------------------------------------------- */

/* CPU status register (MN103 PSW) primitives modeled for IRQ mask/restore. */
extern u16 gm_cpu_read_and_mask_psw(void);
extern void gm_cpu_write_psw(u16 psw);

/* RTOS synchronization, queue, and mailbox primitives. */
extern u32 gm_ext_7bc79020_memset(void *dst, u32 fill_byte, u32 len);
extern u32 gm_ext_7bc88749_queue_recv(u32 queue_id, u32 timeout, void *out_msg);
extern u32 gm_ext_7be046bb_mbx_post_task(s32 dst_queue, void *envelope);
extern u32 gm_ext_7be02390_mbx_post_isr(s32 dst_queue, void *envelope);
extern u32 gm_ext_7be027a7_mutex_lock(s32 mutex_id);
extern u32 gm_ext_7be0805d_mutex_unlock(s32 mutex_id);
extern u32 gm_ext_7be013c5_flag_signal(s32 flag_id, u32 bits);
extern u32 gm_ext_7bd6cf5a_post_cam_event(u32 event_id, u32 flag, void *payload_ptr);

/* Diagnostic trace and commit helpers. */
extern void gm_ext_40247a73_diag_trace(u32 tagged_code);
extern u32  gm_ext_7bd6ce01_diag_map(u32 code16);
extern void gm_ext_7bd119e4_diag_commit(u32 mapped, void *ring_ctx);

/* USBMNT Class-3 / B0 entry points (refactored in sibling Class-3 module). */
extern u32 gm_ext_7bda4518_usbmnt_sig_check(u32 msg_ptr);
extern u32 gm_ext_7bda4482_usbmnt_b0_acceptor(u32 msg_ptr);
extern u32 gm_ext_7bda4541_c3_set_reply_marker(u32 ok_flag);
extern u32 gm_ext_7bda4364_c3_request(u32 mode, u32 msg_ptr);
extern u32 gm_ext_7bda4411_c3_fwupd_start(u32 msg_ptr);

/* B0 pair (1, 2) action execution and special-setter helpers. */
extern void gm_ext_7bd0907f_b0_action_prep(u32 mode, u32 cmd, void *scratch, u8 *reply_buf);
extern u32  gm_ext_7bd09315_b0_action_commit(u32 mode, void *scratch, void *ctx_buf);
extern void gm1_ext_7bd04029_b0_action_prep(u32 mode8, u32 cmd, void *ctx_buf, void *ctx_sub);
extern u32  gm1_ext_7bd040d0_b0_action_commit(u32 mode8, void *ctx_buf);
extern u32  gm_ext_7bd9aa6e_b0_special_slot_active(u32 slot_idx);

/* Non-USBMNT peer message helpers. */
extern void gm_ext_7bd8c9bb_peer_notify(u32 flag, u32 zero, u32 cb_addr);
extern u32  gm_ext_7bcb3bb9_peer_kick(u32 flag);
extern void gm1_ext_7bd85551_peer_notify(u32 flag, u32 zero, u32 cb_addr);
extern u32  gm1_ext_7bcb3568_peer_kick(u32 flag);

/* Lens-serial operation queue helpers. */
extern u32 gm_ext_7bd4bff6_lens_op_is_queued(u32 op_id);
extern u32 gm_ext_7bd4c032_lens_op_alloc_slot(u32 op_id);

/* Camera task init subsystem callees (GM5 canonical; GM1S/GM1 equivalents noted in body). */
extern u32 gm_ext_7bd0966c_cam_subinit_0(u32 sentinel);
extern u32 gm_ext_7bd5266d_cam_subinit_1(u32 prev);
extern u32 gm_ext_7bd9c074_cam_subinit_2(u32 prev);
extern u32 gm_ext_7bd05daf_cam_subinit_3(u32 prev);
extern u32 gm_ext_7bd6d297_cam_subinit_4(u32 prev);
extern u32 gm_ext_7bd64278_cam_subinit_5(u32 prev);
extern u32 gm_ext_7bd16faa_cam_subinit_6(u32 prev);

/* Group-3 dispatcher (outside this cluster). */
extern u32 gm_ext_7bd6a425_group3_dispatch(u32 selector, gm_cam_mbx_msg_t *msg);

/* Group-1 selector target callees (GM5 canonical). */
extern void gm_ext_7bd9b5ac_mode_sync_b14(u32 has_b14, u32 has_2700);
extern u32  gm_ext_7bd9b3f4_mode_sub1(u32 enable, u32 flag_b11);
extern void gm_ext_7bd9b465_mode_sub2(u32 state, u32 aux_mode);
extern u32  gm_ext_7bd9e3a4_mode_check_off(void);
extern void gm_ext_7bd9b59a_mode_notify_off(u32 off_flag);
extern void gm_ext_7bd9b58b_mode_set_pair(u32 active_23, u32 active_22);
extern void gm_ext_7bd9b5a3_mode_set_b13(u32 has_b13, u32 raw_b13);
extern void gm_ext_7bd52566_mode_leave(u32 zero);
extern void gm_ext_7bd5253a_mode_enter(u32 one);
extern void gm_ext_7bd6b159_mode_clear_idle(u32 zero, u32 low_byte);

extern u32 gm_ext_7bd54bd0_submode_prep(u32 arg);
extern u32 gm_ext_7bd9b8e0_submode_commit(u32 submode);

extern u32 gm_ext_7bda534e_sel02_target(u32 zero);
extern u32 gm_ext_7bd52636_sel05_06_target(u32 zero, u32 enable);
extern u32 gm_ext_7bd66de1_sel06_finish(u32 prev);
extern u32 gm_ext_7bcdf032_sel07_target(u32 arg);
extern u32 gm_ext_7bcdf181_sel08_target(u32 arg);
extern u32 gm_ext_7bda39ec_sel0c_target(u32 arg);
extern u32 gm_ext_7bd9fdf5_sel0d_target(u32 arg);

extern u32  gm_ext_7bd9b9fb_lens_gate_check1(void);
extern u32  gm_ext_7bd54bc0_lens_gate_check2(u32 status);
extern void gm_ext_7bd9fdea_lens_gate_prepare(void);
extern void gm_ext_7bd9fda2_lens_gate_apply(u32 enable);
extern u32  gm_ext_7bd99d50_lens_gate_finish(u32 enable);
extern u32  gm_ext_7bd9feec_lens_flag_apply(u32 arg, u32 enable);

extern void gm_ext_7bda24d7_lens_reset_step0(u32 code);
extern void gm_ext_7bcde187_lens_reset_step1(u32 one);
extern u32  gm_ext_7bcde190_lens_reset_step2(u32 one);
extern u32  gm_ext_7bce0113_lens_reset_step3(u32 prev);

/* GM1-specific Group-1 / job / timeout callees. */
extern u32  gm1_ext_7bd8c59b_mode_sub1(u32 enable, u32 flag_b11);
extern void gm1_ext_7bd8c60c_mode_sub2(u32 state, u32 aux_mode);
extern u32  gm1_ext_7bd8f03c_mode_check_off(void);
extern void gm1_ext_7bd8c71c_mode_notify_off(u32 off_flag);
extern void gm1_ext_7bd8c70d_mode_set_pair(u32 active_23, u32 active_22);
extern void gm1_ext_7bd8c725_mode_set_b13(u32 has_b13, u32 raw_b13);
extern void gm1_ext_7bd8c72e_mode_sync_b14(u32 has_b14, u32 has_2700);
extern void gm1_ext_7bd4dded_mode_leave(u32 zero);
extern void gm1_ext_7bd4ddc1_mode_enter(u32 one);
extern u32  gm1_ext_7bd66138_mode_clear_idle(u32 zero, u32 low_byte);

extern u32  gm1_ext_7bd50275_submode_prep(u32 arg);
extern u32  gm1_ext_7bd92e94_submode_check1(u32 prev);
extern u32  gm1_ext_7bd14cf3_submode_check2(u32 prev);
extern u32  gm1_ext_7bd16924_submode_extra(u32 zero);
extern u32  gm1_ext_7bd8ca64_submode_commit(u32 submode);

extern void gm1_ext_7bd92f76_lens_reset_step0(u32 code);
extern u32  gm1_ext_7bcdc0ba_lens_reset_step1(u32 one);
extern u32  gm1_ext_7bcdddb8_lens_reset_step2(u32 prev);

extern u32  gm1_ext_7bd679d3_timeout_base(u32 cmd);
extern u32  gm1_ext_7bcde9ad_timeout_busy_check(void);
extern void gm1_ext_7bd605c4_timeout_start(u32 zero);
extern u32  gm1_ext_7bd16cf8_timeout_set_active(u32 flag);
extern u32  gm1_ext_7bd16d4f_timeout_is_active(void);
extern u32  gm1_ext_7bd4de4a_timeout_poll_done(u32 code);
extern void gm1_ext_7bd605e7_timeout_stop(u32 zero);

extern void gm1_ext_7bd4e54c_job_prep(u32 code);
extern u32  gm1_ext_7bd06c4d_job_notify_prep(u32 saved_psw, void *desc);
extern void gm1_ext_7bd67ae2_job_notify_send(u32 ev);
extern u32  gm1_ext_7bd6025e_job_step(u32 step_arg, u32 count, void *job_buf);

/* Group-2 dispatcher callees — GM5. */
extern void gm5_ext_7bd1f9b7_g2_1a(gm_cam_mbx_msg_t *msg);
extern void gm5_ext_7bd1fa8a_g2_1b(gm_cam_mbx_msg_t *msg);
extern void gm5_ext_7bd52dde_g2_1c_1d(u32 mode);
extern void gm5_ext_7bd5044c_g2_23(gm_cam_mbx_msg_t *msg);
extern void gm5_ext_7bd53665_g2_24(gm_cam_mbx_msg_t *msg);
extern void gm5_ext_7bd5361a_g2_25(gm_cam_mbx_msg_t *msg);
extern void gm5_ext_7bd53689_g2_26(void);
extern void gm5_ext_7bd66d5f_g2_27_28(void);
extern void gm5_ext_7bd9ca1e_g2_29(u32 payload);
extern void gm5_ext_7bd9ca3a_g2_2a(void);
extern void gm5_ext_7bd9ca51_g2_2b(void);
extern void gm5_ext_7bd9ca70_g2_2c(void);
extern void gm5_ext_7bda4ba8_g2_2d(void);
extern void gm5_ext_7bce017a_g2_32(u32 payload);
extern void gm5_ext_7bd5144b_g2_33a(void);
extern void gm5_ext_7bd6cf19_g2_33b(u32 payload);
extern void gm5_ext_7bd5f190_g2_33c(u32 payload);
extern void gm5_ext_7bd51303_g2_34_36(u32 code, u32 one);
extern void gm5_ext_7bd653d8_g2_37_38(u32 payload16);
extern void gm5_ext_7bce0172_g2_39(void);
extern void gm5_ext_7bd6ce7b_g2_3a(void);
extern void gm5_ext_7bd64c43_g2_3b(void);
extern void gm5_ext_7bd66e12_g2_3c_3d(u32 payload, u32 flag);
extern void gm5_ext_7bd66ed7_g2_3e(void);
extern u32  gm5_ext_7bd9fc99_g2_48_49a(u32 mode);
extern u32  gm5_ext_7bd20832_g2_48b(u32 prev);
extern u32  gm5_ext_7bd9fca2_g2_48_49c(u32 prev);
extern void gm5_ext_7bda4352_g2_48d(u32 prev);
extern void gm5_ext_7bd6f1bb_g2_4a(u32 payload);
extern void gm5_ext_7bd6f325_g2_4b(void);
extern void gm5_ext_7bd6f3d2_g2_4c(void);
extern void gm5_ext_7bd6f41b_g2_4d(void);
extern void gm5_ext_7bd6f437_g2_4e(void);
extern u32  gm5_ext_7bd81da8_g2_4f(u32 cb_addr, void *cb_ctx);
extern u32  gm5_ext_7bd81e41_g2_50(u32 cb_addr, void *cb_ctx);
extern u32  gm5_ext_7bd9add0_g2_55a(void);
extern void gm5_ext_7bd9add9_g2_55b(u32 flag);
extern void gm5_ext_7bd64eae_g2_slot_notify(u32 one, void *slot_rec);
extern void gm5_ext_7bd51757_g2_57b(u32 one);
extern void gm5_ext_7bd6ade3_g2_55_59_tail(u32 selector);
extern void gm5_ext_7bd5188c_g2_5a(u32 zero);
extern void gm5_ext_7bc7bf29_g2_5b(void);
extern void gm5_ext_7bd66f3d_g2_5c(void);
extern void gm5_ext_7bd67064_g2_5d(u32 payload);
extern void gm5_ext_7bd6715b_g2_5e(u32 zero);
extern u32  gm5_ext_7bd64bb8_g2_5f_60a(u32 slot_idx);
extern u32  gm5_ext_7bd5138b_g2_60b(u32 prev);
extern void gm5_ext_7bd6cd09_g2_61(u32 zero);
extern u32  gm5_ext_7bd6b286_g2_62a(gm_cam_mbx_msg_t *msg);
extern void gm5_ext_7bd6cca9_g2_60_62_post(u32 ev);
extern void gm5_ext_7bd6cafe_g2_63a(gm_cam_mbx_msg_t *msg);
extern void gm5_ext_7bd64efc_g2_63b(u32 one, void *job_buf, void *slot_rec);

/* Group-2 dispatcher callees — GM1S. */
extern void gm1s_ext_7bd1eb8d_g2_1a(gm_cam_mbx_msg_t *msg);
extern void gm1s_ext_7bd1ec60_g2_1b(gm_cam_mbx_msg_t *msg);
extern void gm1s_ext_7bd519aa_g2_1c_1d(u32 mode);
extern void gm1s_ext_7bd4f024_g2_23(gm_cam_mbx_msg_t *msg);
extern void gm1s_ext_7bd52231_g2_24(gm_cam_mbx_msg_t *msg);
extern void gm1s_ext_7bd521e6_g2_25(gm_cam_mbx_msg_t *msg);
extern void gm1s_ext_7bd52255_g2_26(void);
extern void gm1s_ext_7bd656fe_g2_27_28(void);
extern void gm1s_ext_7bd92e7f_g2_29(u32 payload);
extern void gm1s_ext_7bd92e9b_g2_2a(void);
extern void gm1s_ext_7bd92eb2_g2_2b(void);
extern void gm1s_ext_7bd92ed1_g2_2c(void);
extern void gm1s_ext_7bd9afa3_g2_2d(void);
extern void gm1s_ext_7bcdfa48_g2_32(u32 payload);
extern void gm1s_ext_7bd50017_g2_33a(void);
extern void gm1s_ext_7bd6b843_g2_33b(u32 payload);
extern void gm1s_ext_7bd5dc6f_g2_33c(u32 payload);
extern void gm1s_ext_7bd4fecf_g2_34_36(u32 code, u32 one);
extern void gm1s_ext_7bd63d8d_g2_37_38(u32 payload16);
extern void gm1s_ext_7bcdfa40_g2_39(void);
extern void gm1s_ext_7bd6b7a5_g2_3a(void);
extern void gm1s_ext_7bd63610_g2_3b(void);
extern void gm1s_ext_7bd657b1_g2_3c_3d(u32 payload, u32 flag);
extern void gm1s_ext_7bd65876_g2_3e(void);
extern u32  gm1s_ext_7bd960af_g2_48_49a(u32 mode);
extern u32  gm1s_ext_7bd1f7d2_g2_48b(u32 prev);
extern u32  gm1s_ext_7bd960b8_g2_48_49c(u32 prev);
extern void gm1s_ext_7bd9a74d_g2_48d(u32 prev);
extern void gm1s_ext_7bd6dae5_g2_4a(u32 payload);
extern void gm1s_ext_7bd6dc4f_g2_4b(void);
extern void gm1s_ext_7bd6dcfc_g2_4c(void);
extern void gm1s_ext_7bd6dd45_g2_4d(void);
extern void gm1s_ext_7bd6dd61_g2_4e(void);
extern u32  gm1s_ext_7bd80360_g2_4f(u32 cb_addr, void *cb_ctx);
extern u32  gm1s_ext_7bd803f9_g2_50(u32 cb_addr, void *cb_ctx);
extern u32  gm1s_ext_7bdf8c1f_mutex_lock(s32 mutex_id);
extern u32  gm1s_ext_7bdfe4d5_mutex_unlock(s32 mutex_id);
extern u32  gm1s_ext_7bd912ee_g2_55a(void);
extern void gm1s_ext_7bd912f7_g2_55b(u32 flag);
extern void gm1s_ext_7bdf783d_flag_signal(s32 flag_id, u32 bits);
extern void gm1s_ext_7bd6387b_g2_slot_notify(u32 one, void *slot_rec);
extern void gm1s_ext_7bd50323_g2_57b(u32 one);
extern void gm1s_ext_7bd69767_g2_55_59_tail(u32 selector);
extern void gm1s_ext_7bd50458_g2_5a(u32 zero);
extern void gm1s_ext_7bc7b86a_g2_5b(void);
extern void gm1s_ext_7bd659f9_g2_5c(u32 payload);
extern void gm1s_ext_7bd65af0_g2_5d(u32 zero);
extern u32  gm1s_ext_7bd63585_g2_5e_5fa(u32 slot_idx);
extern u32  gm1s_ext_7bd4ff57_g2_5fb(u32 prev);
extern void gm1s_ext_7bd6b633_g2_60(u32 zero);
extern u32  gm1s_ext_7bd69c0a_g2_61a(gm_cam_mbx_msg_t *msg);
extern void gm1s_ext_7bd6b5d3_g2_5f_61_post(u32 ev);
extern void gm1s_ext_7bd6b428_g2_62a(gm_cam_mbx_msg_t *msg);
extern void gm1s_ext_7bd638c9_g2_62b(u32 one, void *job_buf, void *slot_rec);

/* Group-2 dispatcher callees — GM1. */
extern void gm1_ext_7bd1f378_g2_1b(gm_cam_mbx_msg_t *msg);
extern void gm1_ext_7bd1f443_g2_1c(gm_cam_mbx_msg_t *msg);
extern void gm1_ext_7bd4e677_g2_1d_1e(u32 mode);
extern void gm1_ext_7bd4bab7_g2_24(gm_cam_mbx_msg_t *msg);
extern void gm1_ext_7bd4ee03_g2_25(gm_cam_mbx_msg_t *msg);
extern void gm1_ext_7bd4edb8_g2_26(gm_cam_mbx_msg_t *msg);
extern void gm1_ext_7bd4ee27_g2_27(void);
extern void gm1_ext_7bd62198_g2_28_29(void);
extern void gm1_ext_7bd8db04_g2_2a(u32 payload);
extern void gm1_ext_7bd8db20_g2_2b(void);
extern void gm1_ext_7bd8db37_g2_2c(void);
extern void gm1_ext_7bd8db56_g2_2d(void);
extern void gm1_ext_7bd9535e_g2_2e(void);
extern void gm1_ext_7bcdde1b_g2_33(u32 payload);
extern void gm1_ext_7bd4cc41_g2_34a(void);
extern void gm1_ext_7bd5a8f6_g2_34b(u32 payload);
extern void gm1_ext_7bd4caf7_g2_35_37(u32 code, u32 one);
extern void gm1_ext_7bd60917_g2_38_39(u32 payload16);
extern void gm1_ext_7bcdde13_g2_3a(void);
extern void gm1_ext_7bd67ca7_g2_3b(void);
extern void gm1_ext_7bd5ff95_g2_3c(void);
extern void gm1_ext_7bd6224b_g2_3d_3e(u32 payload, u32 flag);
extern void gm1_ext_7bd62310_g2_3f(void);
extern void gm1_ext_7bd69616_g2_40(u32 payload);
extern void gm1_ext_7bd69780_g2_41(void);
extern void gm1_ext_7bd6982d_g2_42(void);
extern void gm1_ext_7bd69876_g2_43(void);
extern void gm1_ext_7bd69892_g2_44(void);
extern void gm1_ext_7bd7d45b_g2_45(u32 cb_addr, void *cb_ctx);
extern void gm1_ext_7bd7d4f4_g2_46a(void);
extern void gm1_ext_7bd67d39_g2_46b(u32 event_id, u32 one);
extern u32  gm1_ext_7bd8bfc2_g2_49a(void);
extern void gm1_ext_7bd8bfcb_g2_49b(u32 flag);
extern void gm1_ext_7bdf13e9_flag_signal(s32 flag_id, u32 bits);
extern void gm1_ext_7bd65dcd_g2_49_4d_tail(u32 selector);
extern void gm1_ext_7bd601bc_g2_slot_notify(u32 one, void *slot_rec);
extern void gm1_ext_7bd4d045_g2_4e(u32 zero);
extern void gm1_ext_7bc7adfd_g2_4f(void);
extern void gm1_ext_7bd62493_g2_50(u32 payload);
extern void gm1_ext_7bd6257f_g2_51(u32 zero);
extern u32  gm1_ext_7bd5ff0a_g2_52_53a(u32 slot_idx);
extern u32  gm1_ext_7bd4cb82_g2_53b(u32 prev);
extern void gm1_ext_7bd16d58_g2_54(u32 zero);
extern u32  gm1_ext_7bd66258_g2_55a(gm_cam_mbx_msg_t *msg);
extern void gm1_ext_7bd67264_g2_56b(u32 prev);
extern void gm1_ext_7bd60314_g2_57b(u32 one, void *job_buf, void *slot_rec);
extern void gm1_ext_7bd6632d_g2_58_5a(gm_cam_mbx_msg_t *msg);
extern void gm1_ext_7bd608bb_g2_59a(u32 byte_off, void *slot_rec);
extern void gm1_ext_7bd66bd4_g2_59b(u32 zero, gm_cam_mbx_msg_t *msg);

/* Group-4 dispatcher callees (GM5 canonical; GM1S/GM1 equivalents noted in body). */
extern void gm_ext_7bd6ffc6_g4_00_pre(void);
extern void gm_ext_7bd5ed13_g4_00(u32 payload);
extern void gm_ext_7bd5ed52_g4_01(u32 payload);
extern void gm_ext_7bd5eef0_g4_02(void);
extern void gm_ext_7bd6c94d_g4_03(void);
extern void gm_ext_7bd5eece_g4_05(u32 payload);
extern void gm_ext_7bd5eeed_g4_06(void);
extern void gm_ext_7bd5ed75_g4_07(u32 payload);
extern void gm_ext_7bd5f15d_g4_08(u32 payload);
extern void gm_ext_7bd5ef3c_g4_09(u32 payload);
extern void gm_ext_7bd5ef8f_g4_0a(u32 payload);
extern void gm_ext_7bd5efbd_g4_0b(u32 payload);
extern void gm_ext_7bd5efec_g4_0c(u32 payload);
extern void gm_ext_7bd5f024_g4_0d(u32 payload);
extern void gm_ext_7bd5f053_g4_0e(u32 payload);

/* --------------------------------------------------------------------------
 * Forward Declarations (internal cluster functions)
 * -------------------------------------------------------------------------- */

u32  gm_camera_log_diag(u32 diag_code);
u32  gm_camera_post_event(s16 dst_queue, u16 src_queue, gm_cam_mbx_msg_t *envelope,
                          u16 src_task, u32 event_id, u32 control_flag, u32 payload);
u32  gm_camera_group1_selector_dispatch(u32 selector, gm_cam_mbx_msg_t *msg);
u32  gm1_camera_group1_selector_dispatch(u32 selector, gm_cam_mbx_msg_t *msg);
u32  gm5_camera_group2_dispatch(u32 selector, gm_cam_mbx_msg_t *msg);
u32  gm1s_camera_group2_dispatch(u32 selector, gm_cam_mbx_msg_t *msg);
u32  gm1_camera_group2_dispatch(u32 selector, gm_cam_mbx_msg_t *msg);
u32  gm_camera_group4_dispatch(u32 selector, gm_cam_mbx_msg_t *msg);
u32  gm_camera_group_dispatcher(u32 selector, gm_cam_mbx_msg_t *msg);
u32  gm5_camera_event_mapper(const gm_cam_mbx_msg_t *msg);
u32  gm1s_camera_event_mapper(const gm_cam_mbx_msg_t *msg);
u32  gm1_camera_event_mapper(const gm_cam_mbx_msg_t *msg);
u32  gm_camera_task_init(void);

/* ==========================================================================
 * SECTION 1: Low-Level Runtime, IRQ Mask/Restore, and RTOS Context Helpers
 * ========================================================================== */

/* Byte-wise memory copy returning the last byte copied (or len if len == 0). */
/* @refactored GM5:0x7bc78fe0 GM1S:0x7bc78921 GM1:0x7bc781b2 */
u32 gm_b0_memcpy(u8 *dst, const u8 *src, u32 len)
{
    u8 *end = dst + len;
    u32 last_val = len;

    for (; dst < end; dst++, src++) {
        u8 byte = *src;
        last_val = (u32)byte;
        *dst = byte;
    }
    return last_val;
}

/* Unsigned-byte NUL-terminated string comparison (standard strcmp semantics). */
/* @refactored GM5:0x7bc79077 GM1S:0x7bc789b8 GM1:0x7bc78249 */
u32 gm_b0_strcmp(const u8 *lhs, const u8 *rhs)
{
    if (*lhs == *rhs) {
        do {
            if (*lhs == 0u) {
                break;
            }
            lhs++;
            rhs++;
        } while (*lhs == *rhs);
    }
    return (u32)*lhs - (u32)*rhs;
}

/* Disable interrupts on MN103 and return the previous 16-bit PSW
 * ((psw & 0xfff0) | (VF << 3) | (CF << 2) | (NF << 1) | ZF). */
/* @refactored GM5:0x7bd4ea9e GM1S:0x7bd4d676 GM1:0x7bd4931f */
u32 gm_b0_irq_mask_save_psw(void)
{
    return (u32)gm_cpu_read_and_mask_psw();
}

/* Restore a previously saved 16-bit MN103 PSW value. */
/* @refactored GM5:0x7bd4eaaa GM1S:0x7bd4d682 GM1:0x7bd4932b */
u32 gm_b0_irq_restore_psw(u32 saved_psw)
{
    u16 psw16 = (u16)(saved_psw & 0xffffu);
    gm_cpu_write_psw(psw16);
    return (u32)psw16;
}

/* Query whether execution is currently inside an ISR/interrupt context.
 * Per-core context pointer table:
 *   GM5/GM1S: 0x93f0003c (signed -0x6c0fffc4)
 *   GM1:      0x93f00030 (signed -0x6c0fffd0) */
/* @refactored GM5:0x7be06602 GM1S:0x7bdfca7a GM1:0x7bdf6c07 */
u32 gm_b0_is_isr_context(void)
{
    u32 core_idx = RAM_U32(0x00008050u);
    u32 ctx_desc = RAM_U32(0x93f0003cu + core_idx * 4u);
    u32 flag_ptr = RAM_U32(ctx_desc + 0x1cu);
    return (RAM_U8(flag_ptr) != 0u) ? 1u : 0u;
}

/* ==========================================================================
 * SECTION 2: Diagnostic Ring Logger & Mailbox Event Poster
 * ========================================================================== */

/* Record a diagnostic code in the camera task's 10-word history buffer, update
 * highest-severity latch, and forward trace/commit records if within threshold.
 * Model deltas:
 *   GM5:  hist=0x7038d760, sev=0x7038d75c, latch=0x70a93794/90/98, thr=0x7bfdd4c2,
 *         tag_base=0x1a000000, commit_ctx=0x7bfb0cf0
 *   GM1S: hist=0x7037c1fc, sev=0x7037c1f8, latch=0x70a795d0/cc/d4, thr=0x7bfdd4c2,
 *         tag_base=0x1a000000, commit_ctx=0x7bfb0cf0
 *   GM1:  hist=0x702cb148, sev=0x702cb144, latch=0x709303e4/e0/e8, thr=0x700181f6,
 *         tag_base=0x1b000000, commit_ctx=0x7000e224 */
/* @refactored GM5:0x7bd6cd16 GM1S:0x7bd6b640 GM1:0x7bd67b42 */
u32 gm_camera_log_diag(u32 diag_code)
{
    u32 saved_psw = gm_b0_irq_mask_save_psw();

    /* Original firmware shifts slots 0..8 forward sequentially into 1..9. */
    for (u32 i = 0u; i < 9u; i++) {
        u32 prev = RAM_U32(0x7038d760u + i * 4u);
        RAM_U32(0x7038d760u + (i + 1u) * 4u) = prev;
    }

    u32 severity = (diag_code & 0xf000u) >> 12;
    u32 latched_severity = (RAM_U32(0x70a93794u) & 0xf000u) >> 12;
    if (severity <= latched_severity) {
        RAM_U32(0x70a93794u) = diag_code;
    }

    RAM_U32(0x7038d75cu) = severity;
    RAM_U32(0x7038d760u) = diag_code;
    RAM_U32(0x70a93790u) = diag_code;

    if (severity <= (u32)(RAM_U16(0x7bfdd4c2u) & 0x7fffu)) {
        u32 category = diag_code & 0x0f00u;
        if (category != 0x0f00u) {
            RAM_U8(0x70a93798u) = (category == 0x0000u || category == 0x0200u) ? 1u : 0u;
        }
        if (RAM_U8(0x70a93798u) != 0u) {
            gm_ext_40247a73_diag_trace(diag_code + 0x1a000000u);
        }
        u32 mapped = gm_ext_7bd6ce01_diag_map(diag_code & 0xffffu);
        gm_ext_7bd119e4_diag_commit(mapped, PTR32(0x7bfb0cf0u));
    }

    return gm_b0_irq_restore_psw(saved_psw & 0xffffu);
}

/* Populate a 16-byte mailbox event envelope and post it using the task-context
 * or ISR-context RTOS API; logs diagnostic 0x1001 if posting fails.
 * Callees:
 *   GM5:  task=0x7be046bb, isr=0x7be02390
 *   GM1S: task=0x7bdfab33, isr=0x7bdf8808
 *   GM1:  task=0x7bdf4a42, isr=0x7bdf24e5 */
/* @refactored GM5:0x7bd6d142 GM1S:0x7bd6ba6c GM1:0x7bd67f21 */
u32 gm_camera_post_event(s16 dst_queue, u16 src_queue, gm_cam_mbx_msg_t *envelope,
                         u16 src_task, u32 event_id, u32 control_flag, u32 payload)
{
    envelope->src_queue = src_queue;
    envelope->src_task = src_task;
    envelope->event_id = event_id;
    envelope->flags = control_flag;
    envelope->payload = payload;

    u32 status;
    if ((gm_b0_is_isr_context() & 0xffu) == 0u) {
        status = gm_ext_7be046bb_mbx_post_task((s32)dst_queue, envelope);
    } else {
        status = gm_ext_7be02390_mbx_post_isr((s32)dst_queue, envelope);
    }

    if (status != 0u) {
        gm_camera_log_diag(0x1001u);
    }
    return status;
}

/* ==========================================================================
 * SECTION 3: USBMNT B0 Generic Pair & Special Workers + Class-3 Bridge
 * ========================================================================== */

/* Execute B0 generic pair (kind=1, action=2) backend action on GM5/GM1S via a
 * 40-byte stack scratch buffer.
 * Callees: GM5 (0x7bd0907f / 0x7bd09315), GM1S (0x7bd0843c / 0x7bd085de). */
/* @refactored GM5:0x7bd094fa GM1S:0x7bd087c3 */
u32 gm_b0_pair0102_action_exec(u32 mode, u32 cmd, void *ctx_buf, u8 *reply_buf)
{
    u8 scratch[40];
    gm_ext_7bd0907f_b0_action_prep(mode, cmd, scratch, reply_buf);
    return gm_ext_7bd09315_b0_action_commit(mode, scratch, ctx_buf);
}

/* Execute B0 generic pair (kind=1, action=2) backend action on GM1.
 * Initializes context header via 0x7bd04029, clears words +0x08..+0x14, and
 * commits via 0x7bd040d0. */
/* @refactored GM1:0x7bd0427f */
u32 gm1_b0_pair0102_action_exec(u32 mode, u32 cmd, void *ctx_buf, u8 *reply_buf)
{
    u32 mode8 = mode & 0xffu;
    gm1_ext_7bd04029_b0_action_prep(mode8, cmd, ctx_buf, (u8 *)ctx_buf + 4);
    FIELD_U32(ctx_buf, 0x08u) = 0u;
    FIELD_U32(ctx_buf, 0x0cu) = 0u;
    FIELD_U32(ctx_buf, 0x10u) = 0u;
    FIELD_U32(ctx_buf, 0x14u) = 0u;
    return gm1_ext_7bd040d0_b0_action_commit(mode8, ctx_buf);
}

/* Generic USBMNT B0 nested (kind, action) worker for GM5 and GM1S.
 * Echoes action/kind into reply_payload[0..1], declares 2-byte reply length,
 * and applies local effects for 0x0102 and 0x0201..0x0207.
 * Model RAM deltas:
 *   GM5:  rt_flag=0x7040a8fe, ctx=0x7040a3d4, ctrl=0x70409c6c, slot203=0x7040a910
 *   GM1S: rt_flag=0x703f855a, ctx=0x703f8030, ctrl=0x703f78c8, slot203=0x703f856c
 *   Shared settings table (GM5/GM1S): 0x7bfb05f6, 0x7bfdc340..0x7bfdc35c */
/* @refactored GM5:0x7bcb5391 GM1S:0x7bcb4f95 */
u32 gm_usbmnt_b0_generic_pairs(u16 *reply_len, const u8 *req_payload, u8 *reply_payload)
{
    u8 data_byte = req_payload[2];
    u16 pair = read_le16(req_payload);
    reply_payload[0] = req_payload[0];
    reply_payload[1] = req_payload[1];
    *reply_len = 2u;

    switch ((u32)pair) {
    case 0x0102u: {
        RAM_U16(0x7040a8feu) = (u16)(RAM_U16(0x7040a8feu) | 0x0040u);
        gm_b0_pair0102_action_exec(0u, 2u, PTR32(0x7040a3d4u), reply_payload);
        u32 updated = (u32)RAM_U16(0x7bfb05f6u) | 1u;
        RAM_U16(0x7bfb05f6u) = (u16)updated;
        return updated;
    }
    case 0x0201u:
        RAM_U16(0x7bfdc340u) = 0u;
        RAM_U16(0x70409c6cu) = 0u;
        return 0u;
    case 0x0202u: {
        u32 updated = (u32)RAM_U16(0x70409c6cu) | 0xc001u;
        RAM_U16(0x7bfdc35cu) = (u16)data_byte;
        RAM_U16(0x70409c6cu) = (u16)updated;
        return updated;
    }
    case 0x0203u: {
        u32 updated = (u32)RAM_U16(0x70409c6cu) | 0xc002u;
        RAM_U16(0x7040a910u) = (u16)data_byte;
        RAM_U16(0x70409c6cu) = (u16)updated;
        return updated;
    }
    case 0x0204u: {
        u32 updated = (u32)RAM_U16(0x70409c6cu) | 0xc004u;
        RAM_U16(0x7bfdc342u) = (u16)data_byte;
        RAM_U16(0x70409c6cu) = (u16)updated;
        return updated;
    }
    case 0x0205u: {
        u32 updated = (u32)RAM_U16(0x70409c6cu) | 0xc008u;
        RAM_U16(0x70409c6cu) = (u16)updated;
        RAM_U16(0x7bfdc344u) = (u16)data_byte;
        return updated;
    }
    case 0x0206u: {
        u32 updated = (u32)RAM_U16(0x70409c6cu) | 0xc010u;
        RAM_U16(0x70409c6cu) = (u16)updated;
        RAM_U16(0x7bfdc346u) = (u16)data_byte;
        return updated;
    }
    case 0x0207u: {
        u32 updated = (u32)RAM_U16(0x70409c6cu) | 0xc040u;
        RAM_U16(0x70409c6cu) = (u16)updated;
        RAM_U16(0x7bfdc348u) = (u16)data_byte;
        return updated;
    }
    default:
        return (u32)pair;
    }
}

/* Generic USBMNT B0 nested (kind, action) worker for GM1.
 * Differs from GM5/GM1S in pair 0x0102 by additionally clearing byte 0x7032e85f
 * before calling gm1_b0_pair0102_action_exec, and using GM1's 0x700170xx table. */
/* @refactored GM1:0x7bcb4e94 */
u32 gm1_usbmnt_b0_generic_pairs(u16 *reply_len, const u8 *req_payload, u8 *reply_payload)
{
    u8 data_byte = req_payload[2];
    u16 pair = read_le16(req_payload);
    reply_payload[0] = req_payload[0];
    reply_payload[1] = req_payload[1];
    *reply_len = 2u;

    switch ((u32)pair) {
    case 0x0102u: {
        RAM_U16(0x7032ec44u) = (u16)(RAM_U16(0x7032ec44u) | 0x0040u);
        RAM_U8(0x7032e85fu) = 0u;
        gm1_b0_pair0102_action_exec(0u, 2u, PTR32(0x7032e864u), reply_payload);
        u32 updated = (u32)RAM_U16(0x7000db2au) | 1u;
        RAM_U16(0x7000db2au) = (u16)updated;
        return updated;
    }
    case 0x0201u:
        RAM_U16(0x70017074u) = 0u;
        RAM_U16(0x7032e2ccu) = 0u;
        return 0u;
    case 0x0202u: {
        u32 updated = (u32)RAM_U16(0x7032e2ccu) | 0xc001u;
        RAM_U16(0x70017090u) = (u16)data_byte;
        RAM_U16(0x7032e2ccu) = (u16)updated;
        return updated;
    }
    case 0x0203u: {
        u32 updated = (u32)RAM_U16(0x7032e2ccu) | 0xc002u;
        RAM_U16(0x7032ec54u) = (u16)data_byte;
        RAM_U16(0x7032e2ccu) = (u16)updated;
        return updated;
    }
    case 0x0204u: {
        u32 updated = (u32)RAM_U16(0x7032e2ccu) | 0xc004u;
        RAM_U16(0x70017076u) = (u16)data_byte;
        RAM_U16(0x7032e2ccu) = (u16)updated;
        return updated;
    }
    case 0x0205u: {
        u32 updated = (u32)RAM_U16(0x7032e2ccu) | 0xc008u;
        RAM_U16(0x7032e2ccu) = (u16)updated;
        RAM_U16(0x70017078u) = (u16)data_byte;
        return updated;
    }
    case 0x0206u: {
        u32 updated = (u32)RAM_U16(0x7032e2ccu) | 0xc010u;
        RAM_U16(0x7032e2ccu) = (u16)updated;
        RAM_U16(0x7001707au) = (u16)data_byte;
        return updated;
    }
    case 0x0207u: {
        u32 updated = (u32)RAM_U16(0x7032e2ccu) | 0xc040u;
        RAM_U16(0x7032e2ccu) = (u16)updated;
        RAM_U16(0x7001707cu) = (u16)data_byte;
        return updated;
    }
    default:
        return (u32)pair;
    }
}

/* Special B0 lens-control state setter (invoked by B0 pair (2, 8) with
 * slot=2, enable=1). Manages slots 0..3 and state machine word.
 * Model RAM deltas:
 *   GM5:  state=0x70409b90, mode_out=0x70409b04, slots=0x70409b08, chk=0x7bd9aa6e
 *   GM1S: state=0x703f77ec, mode_out=0x703f7760, slots=0x703f7764, chk=0x7bd90f8c
 *   GM1:  state=0x7032e1ec, mode_out=0x7032e188, slots=0x7032e18c, chk=0x7bd8bc9e */
/* @refactored GM5:0x7bd99f93 GM1S:0x7bd904b1 GM1:0x7bd8b254 */
u32 gm_b0_special_setter(s32 slot, u32 enable_flag)
{
    u32 ctrl_state = RAM_U32(0x70409b90u);

    if (slot >= 4) {
        return gm_camera_log_diag(0x1227u);
    }

    u32 slot_off = (u32)slot * 4u;
    u32 slot_addr = 0x70409b08u + slot_off;

    if ((enable_flag & 0xffu) != 0u) {
        if (ctrl_state == 0u) {
            RAM_U32(0x70409b04u) = 1u;
        } else if (ctrl_state == 2u) {
            if (slot == 3) {
                RAM_U32(0x70409b04u) = 1u;
            }
        } else if (ctrl_state != 1u && ctrl_state != 3u && ctrl_state != 4u) {
            return gm_camera_log_diag(0x1225u);
        }
        RAM_U32(slot_addr) = 1u;
        return slot_off;
    }

    if (RAM_S32(slot_addr) == 0 && slot != 0) {
        return gm_camera_log_diag(0x9203u);
    }

    if (ctrl_state != 0u) {
        if (ctrl_state == 1u || ctrl_state == 2u || ctrl_state == 4u) {
            RAM_S32(slot_addr) = 3;
            u32 active1 = gm_ext_7bd9aa6e_b0_special_slot_active(1u) & 0xffu;
            if (active1 != 0u) {
                return active1;
            }
            u32 active2 = gm_ext_7bd9aa6e_b0_special_slot_active(2u) & 0xffu;
            if (active2 == 0u) {
                RAM_U32(0x70409b04u) = 4u;
                return 4u;
            }
            return active2;
        }
        if (ctrl_state != 3u) {
            return gm_camera_log_diag(0x1226u);
        }
    }

    RAM_S32(slot_addr) = 3;
    return 3u;
}

/* Query whether special B0 control slot `slot` equals 1.
 * Table bases: GM5=0x70409b08, GM1S=0x703f7764, GM1=0x7032e18c. */
/* @refactored GM5:0x7bd9a059 GM1S:0x7bd90577 GM1:0x7bd8b31a */
u32 gm_b0_special_query_flag(u32 slot)
{
    return (RAM_S32(0x70409b08u + slot * 4u) == 1) ? 1u : 0u;
}

/* Check whether the camera consumer runtime mode word permits USBMNT B0/Class-3
 * lens operations (mode == 2 or mode == 4).
 * Runtime mode word: GM5=0x7040cac8, GM1S=0x703fa724, GM1=0x703310d8. */
/* @refactored GM5:0x7bd9ff41 GM1S:0x7bd96357 GM1:0x7bd90bef */
u32 gm_usbmnt_b0_mode_gate(void)
{
    s32 runtime_mode = RAM_S32(0x7040cac8u);
    return (runtime_mode == 2 || runtime_mode == 4) ? 1u : 0u;
}

/* Submit an asynchronous lens-serial operation (e.g., op 50 fwupd / op 52 B4/C0/C2)
 * with completion callbacks into the 20-byte-stride operation slot table.
 * Table bases: GM5=0x70a91d24, GM1S=0x70a77b60, GM1=0x7092f1cc.
 * Callees: GM5 (7bd4bff6/7bd4c032), GM1S (7bd4abd4/7bd4ac10), GM1 (7bd46972/7bd469ae). */
/* @refactored GM5:0x7bd4c0e1 GM1S:0x7bd4acbf GM1:0x7bd46a5d */
u32 gm_lens_serial_op_submit(u32 op_id, u32 ok_cb_addr, u32 err_cb_addr)
{
    if ((gm_ext_7bd4bff6_lens_op_is_queued(op_id) & 0xffu) != 1u) {
        u32 slot = gm_ext_7bd4c032_lens_op_alloc_slot(op_id) & 0xffu;
        if (slot == 0xffu) {
            return 1u;
        }
        u32 entry_base = 0x70a91d24u + slot * 0x14u;
        RAM_U32(entry_base + 0x00u) = 1u;
        RAM_U32(entry_base + 0x04u) = ok_cb_addr;
        RAM_U32(entry_base + 0x08u) = err_cb_addr;
    }
    return 0u;
}

/* Class-3 C0/C2 op-52 error callback body (phase 10 -> 11, error marker 0x05).
 * Pending phase word: GM5=0x7040a8e8, GM1S=0x703f8544, GM1=0x7032ec30. */
/* @refactored GM5:0x7bda4ad3 GM1S:0x7bd9aece GM1:0x7bd95289 */
u32 gm_c3_c0c2_err_cb_body(void)
{
    if (RAM_S32(0x7040a8e8u) != 10) {
        gm_camera_log_diag(0x1241u);
    }
    gm_ext_7bda4541_c3_set_reply_marker(0u);
    RAM_S32(0x7040a8e8u) = 11;
    return 11u;
}

/* Class-3 B4 op-52 error callback body (phase 7 -> 8, error marker 0x05).
 * Pending phase word: GM5=0x7040a8e8, GM1S=0x703f8544, GM1=0x7032ec30. */
/* @refactored GM5:0x7bda4b30 GM1S:0x7bd9af2b GM1:0x7bd952e6 */
u32 gm_c3_b4_err_cb_body(void)
{
    if (RAM_S32(0x7040a8e8u) != 7) {
        gm_camera_log_diag(0x1243u);
    }
    gm_ext_7bda4541_c3_set_reply_marker(0u);
    RAM_S32(0x7040a8e8u) = 8;
    return 8u;
}

/* Class-3 lens firmware-update op-50 error callback body (status = 1, phase 2 -> 3).
 * Status/phase words:
 *   GM5:  status=0x7040a934, phase=0x7040a8e8
 *   GM1S: status=0x703f8590, phase=0x703f8544
 *   GM1:  status=0x7032ec78, phase=0x7032ec30 */
/* @refactored GM5:0x7bda4b81 GM1S:0x7bd9af7c GM1:0x7bd95337 */
u32 gm_c3_fwupd_err_cb_body(void)
{
    if (RAM_S32(0x7040a8e8u) != 2) {
        gm_camera_log_diag(0x1245u);
    }
    RAM_U32(0x7040a934u) = 1u;
    RAM_S32(0x7040a8e8u) = 3;
    return 3u;
}

/* Non-USBMNT peer message handler for GM5 and GM1S (copies 8 bytes).
 * Model deltas:
 *   GM5:  buf=0x7040a8de, flag=0x7040a8f0, notify=0x7bd8c9bb(cb=0x7bd99f6b), kick=0x7bcb3bb9
 *   GM1S: buf=0x703f853a, flag=0x703f854c, notify=0x7bd8a7d1(cb=0x7bd90489), kick=0x7bcb37af */
/* @refactored GM5:0x7bd99d5c GM1S:0x7bd9027c */
u32 gm_camera_non_usbmnt_msg_handler(const u8 *peer_msg)
{
    if (peer_msg == NULL) {
        gm_camera_log_diag(0x124du);
    } else {
        u8 *dst = U8_PTR(0x7040a8deu);
        for (u32 i = 0u; i < 8u; i++) {
            dst[i] = peer_msg[i];
        }
        if (RAM_U8(0x7040a8dfu) == 1u) {
            gm_ext_7bd8c9bb_peer_notify(1u, 0u, 0x7bd99f6bu);
        }
    }
    RAM_U32(0x7040a8f0u) = 1u;
    return gm_ext_7bcb3bb9_peer_kick(1u);
}

/* Non-USBMNT peer message handler for GM1 (copies 7 bytes instead of 8). */
/* @refactored GM1:0x7bd8b027 */
u32 gm1_camera_non_usbmnt_msg_handler(const u8 *peer_msg)
{
    if (peer_msg == NULL) {
        gm_camera_log_diag(0x124du);
    } else {
        u8 *dst = U8_PTR(0x7032ec27u);
        for (u32 i = 0u; i < 7u; i++) {
            dst[i] = peer_msg[i];
        }
        if (RAM_U8(0x7032ec28u) == 1u) {
            gm1_ext_7bd85551_peer_notify(1u, 0u, 0x7bd8b22cu);
        }
    }
    RAM_U32(0x7032ec38u) = 1u;
    return gm1_ext_7bcb3568_peer_kick(1u);
}

/* Group-1 selector 9 consumer: distinguishes "USBMNT" messages (routed to the
 * B0 acceptor) from non-USB peer inputs (routed to the peer message handler).
 * Callees:
 *   GM5:  sig=0x7bda4518, peer=0x7bd99d5c, b0=0x7bda4482
 *   GM1S: sig=0x7bd9a913, peer=0x7bd9027c, b0=0x7bd9a87d
 *   GM1:  sig=0x7bd94cce, peer=0x7bd8b027, b0=0x7bd94c38 */
/* @refactored GM5:0x7bd1fd59 GM1S:0x7bd1ef2f GM1:0x7bd1f710 */
u32 gm_camera_usb_event_consumer(u32 msg_ptr)
{
    if ((gm_ext_7bda4518_usbmnt_sig_check(msg_ptr) & 0xffu) == 0u) {
        return gm_camera_non_usbmnt_msg_handler((const u8 *)PTR32(msg_ptr));
    }
    return gm_ext_7bda4482_usbmnt_b0_acceptor(msg_ptr);
}

/* ==========================================================================
 * SECTION 4: Group-1 Selector Handler Callees, Mode Sync & GM1 Job/Timeout
 * ========================================================================== */

/* Synchronize camera operating-mode bitmask across mode/lens/status subsystems
 * under the mode mutex (Group-1 selector 0x01) on GM5 and GM1S.
 * Model deltas:
 *   GM5:  mutex_id=*(s32*)0x7be3e71c, lock=0x7be027a7, unlock=0x7be0805d,
 *         prev_lo=0x70a916f4, latched=0x70a916f8, clr_byte=0x7040bd87,
 *         track0=0x70364370, track1=0x70364371, mirror=0x70364498/99/9a,
 *         callees=7bd9b5ac/7bd9b3f4/7bd9b465/7bd9e3a4/7bd9b59a/7bd9b58b/
 *                 7bd9b5a3/7bd52566/7bd5253a/7bd6b159
 *   GM1S: mutex_id=*(s32*)0x7be344c0, lock=0x7bdf8c1f, unlock=0x7bdfe4d5,
 *         prev_lo=0x70a77538, latched=0x70a7753c, clr_byte=0x703f99e3,
 *         track0=0x70352e18, track1=0x70352e19, mirror=0x70352f2c/2d/2e,
 *         callees=7bd91a83/7bd918cb/7bd9193c/7bd947cc/7bd91a71/7bd91a62/
 *                 7bd91a7a/7bd51132/7bd51106/7bd69add */
/* @refactored GM5:0x7bd1faee GM1S:0x7bd1ecc4 */
u32 gm_camera_mode_update(u32 mode_flags)
{
    gm_ext_7be027a7_mutex_lock(RAM_S32(0x7be3e71cu));

    u32 flag_b11 = ((mode_flags & 0x0800u) != 0u) ? 1u : 0u;
    bool entered_mode1 = false;
    bool entered_off = false;
    u8 notify_off = 0u;
    u32 aux_mode = 1u;
    if ((mode_flags & 0x0400u) == 0u) {
        aux_mode = ((mode_flags & 0x8000u) != 0u) ? 2u : 0u;
    }

    gm_ext_7bd9b5ac_mode_sync_b14(((mode_flags & 0x4000u) != 0u) ? 1u : 0u,
                                  ((mode_flags & 0x2700u) != 0u) ? 1u : 0u);

    if ((mode_flags & 2u) != 0u) {
        gm_ext_7bd9b3f4_mode_sub1(1u, flag_b11);
    }

    if ((mode_flags & 4u) != 0u) {
        gm_ext_7bd9b465_mode_sub2(2u, aux_mode);
    } else if ((mode_flags & 1u) != 0u) {
        gm_ext_7bd9b465_mode_sub2(1u, aux_mode);
        entered_mode1 = true;
    }

    if ((mode_flags & 0xffu) == 0u) {
        gm_ext_7bd9b3f4_mode_sub1(0u, flag_b11);
        gm_ext_7bd9b465_mode_sub2(0u, aux_mode);
        entered_off = true;
    } else {
        u32 prev_lo = RAM_U32(0x70a916f4u);
        if ((prev_lo & 5u) != 0u && (mode_flags & 5u) == 0u) {
            gm_ext_7bd9b465_mode_sub2(0u, aux_mode);
            entered_off = true;
        } else if ((prev_lo & 2u) != 0u && (mode_flags & 2u) == 0u) {
            gm_ext_7bd9b3f4_mode_sub1(0u, flag_b11);
        }
    }

    if (entered_off) {
        if ((gm_ext_7bd9e3a4_mode_check_off() & 0xffu) == 0u && RAM_S8(0x70a916f8u) == 1) {
            notify_off = 1u;
        }
    } else if (entered_mode1) {
        u32 hi_byte = mode_flags & 0xff00u;
        RAM_S8(0x70a916f8u) = (hi_byte == 0x0100u || hi_byte == 0x0300u) ? 1 : 0;
    } else {
        RAM_S8(0x70a916f8u) = 0;
    }

    gm_ext_7bd9b59a_mode_notify_off((u32)notify_off);
    RAM_U32(0x70a916f4u) = mode_flags & 0xffu;

    u32 active_23 = ((mode_flags & 0x2300u) != 0u) ? 1u : 0u;
    u32 active_22 = ((mode_flags & 0x2200u) != 0u) ? 1u : 0u;
    gm_ext_7bd9b58b_mode_set_pair(active_23, active_22);
    if (active_23 == 0u) {
        RAM_U8(0x7040bd87u) = 0u;
    }
    gm_ext_7bd9b5a3_mode_set_b13(((mode_flags & 0x2000u) != 0u) ? 1u : 0u,
                                 mode_flags & 0x2000u);

    if (active_23 != (u32)RAM_U8(0x70364370u)) {
        if (active_23 == 0u) {
            gm_ext_7bd52566_mode_leave(0u);
        } else {
            gm_ext_7bd5253a_mode_enter(active_23);
        }
        RAM_U8(0x70364370u) = (u8)active_23;
    }
    if (active_22 != (u32)RAM_U8(0x70364371u)) {
        RAM_U8(0x70364371u) = (u8)active_22;
    }

    RAM_U8(0x70364498u) = (u8)active_23;
    RAM_U8(0x70364499u) = (u8)active_22;
    u32 low_byte = mode_flags & 0xffu;
    RAM_U8(0x7036449au) = (low_byte != 0u) ? 1u : 0u;

    if ((mode_flags & 0x0300u) == 0u) {
        gm_ext_7bd6b159_mode_clear_idle(0u, low_byte);
    }

    return gm_ext_7be0805d_mutex_unlock(RAM_S32(0x7be3e71cu));
}

/* Synchronize camera operating-mode bitmask on GM1 (Group-1 selector 0x01).
 * Differs from GM5/GM1S by omitting the outer mutex lock/unlock and invoking
 * mode_sync_b14 after mode_set_b13 rather than at entry. */
/* @refactored GM1:0x7bd1f4a7 */
u32 gm1_camera_mode_update(u32 mode_flags)
{
    u32 flag_b11 = ((mode_flags & 0x0800u) != 0u) ? 1u : 0u;
    u32 flag_b15 = ((mode_flags & 0x8000u) != 0u) ? 1u : 0u;
    bool entered_mode1 = false;
    bool entered_off = false;
    u8 notify_off = 0u;
    u32 aux_mode = 1u;
    if ((mode_flags & 0x0400u) == 0u) {
        aux_mode = (flag_b15 == 1u) ? 2u : 0u;
    }

    if ((mode_flags & 2u) != 0u) {
        gm1_ext_7bd8c59b_mode_sub1(1u, flag_b11);
    }

    if ((mode_flags & 4u) != 0u) {
        gm1_ext_7bd8c60c_mode_sub2(2u, aux_mode);
    } else if ((mode_flags & 1u) != 0u) {
        gm1_ext_7bd8c60c_mode_sub2(1u, aux_mode);
        entered_mode1 = true;
    }

    if ((mode_flags & 0xffu) == 0u) {
        gm1_ext_7bd8c59b_mode_sub1(0u, flag_b11);
        gm1_ext_7bd8c60c_mode_sub2(0u, aux_mode);
        entered_off = true;
    } else {
        u32 prev_lo = RAM_U32(0x7092ebb4u);
        if ((prev_lo & 5u) != 0u && (mode_flags & 5u) == 0u) {
            gm1_ext_7bd8c60c_mode_sub2(0u, aux_mode);
            entered_off = true;
        } else if ((prev_lo & 2u) != 0u && (mode_flags & 2u) == 0u) {
            gm1_ext_7bd8c59b_mode_sub1(0u, flag_b11);
        }
    }

    if (entered_off) {
        if ((gm1_ext_7bd8f03c_mode_check_off() & 0xffu) == 0u && RAM_S8(0x7092ebb8u) == 1) {
            notify_off = 1u;
        }
    } else if (entered_mode1) {
        u32 hi_byte = mode_flags & 0xff00u;
        RAM_S8(0x7092ebb8u) = (hi_byte == 0x0100u || hi_byte == 0x0300u) ? 1 : 0;
    } else {
        RAM_S8(0x7092ebb8u) = 0;
    }

    gm1_ext_7bd8c71c_mode_notify_off((u32)notify_off);
    RAM_U32(0x7092ebb4u) = mode_flags & 0xffu;

    u32 active_23 = ((mode_flags & 0x2300u) != 0u) ? 1u : 0u;
    u32 active_22 = ((mode_flags & 0x2200u) != 0u) ? 1u : 0u;
    gm1_ext_7bd8c70d_mode_set_pair(active_23, active_22);
    if (active_23 == 0u) {
        RAM_U8(0x7033085bu) = 0u;
    }
    gm1_ext_7bd8c725_mode_set_b13(((mode_flags & 0x2000u) != 0u) ? 1u : 0u,
                                  mode_flags & 0x2000u);
    gm1_ext_7bd8c72e_mode_sync_b14(((mode_flags & 0x4000u) != 0u) ? 1u : 0u,
                                   ((mode_flags & 0x2700u) != 0u) ? 1u : 0u);

    if (active_23 != (u32)RAM_U8(0x702a1548u)) {
        if (active_23 == 0u) {
            gm1_ext_7bd4dded_mode_leave(0u);
        } else {
            gm1_ext_7bd4ddc1_mode_enter(active_23);
        }
        RAM_U8(0x702a1548u) = (u8)active_23;
    }
    if (active_22 != (u32)RAM_U8(0x702a1549u)) {
        RAM_U8(0x702a1549u) = (u8)active_22;
    }

    RAM_U8(0x702a1648u) = (u8)active_23;
    RAM_U8(0x702a1649u) = (u8)active_22;
    RAM_U8(0x702a164au) = ((mode_flags & 0xffu) != 0u) ? 1u : 0u;

    u32 hi_mask = mode_flags & 0x0300u;
    if (hi_mask == 0u) {
        return gm1_ext_7bd66138_mode_clear_idle(0u, mode_flags & 0xffu);
    }
    return hi_mask;
}

/* Submode transition handler (Group-1 selectors 0x03=enable, 0x04=disable)
 * on GM5 and GM1S.
 * Callees: GM5 (0x7bd54bd0 / 0x7bd9b8e0), GM1S (0x7bd5379c / 0x7bd91da3). */
/* @refactored GM5:0x7bd1fd2c GM1S:0x7bd1ef02 */
u32 gm_camera_submode_set(u32 submode_req, u32 enable_flag)
{
    u32 prep_res = gm_ext_7bd54bd0_submode_prep(4u);
    u32 submode;

    if ((enable_flag & 0xffu) == 0u) {
        submode = 0u;
    } else if (submode_req == 0u) {
        submode = 1u;
    } else if (submode_req == 1u) {
        submode = 2u;
    } else {
        return prep_res;
    }
    return gm_ext_7bd9b8e0_submode_commit(submode);
}

/* Submode transition handler (Group-1 selectors 0x03/0x04) on GM1.
 * Performs additional pre-commit gate checks (7bd92e94/7bd14cf3/7bd16924) when
 * enabling. */
/* @refactored GM1:0x7bd1f6c3 */
u32 gm1_camera_submode_set(u32 submode_req, u32 enable_flag)
{
    u32 prep_res = gm1_ext_7bd50275_submode_prep(4u);
    u32 submode = 0u;

    if ((enable_flag & 0xffu) != 0u) {
        u32 chk1 = gm1_ext_7bd92e94_submode_check1(prep_res) & 0xffu;
        if (chk1 != 0u) {
            u32 chk2 = gm1_ext_7bd14cf3_submode_check2(chk1) & 0xffu;
            if (chk2 != 0u) {
                submode = gm1_ext_7bd16924_submode_extra(0u);
            }
        }
        if (submode_req == 0u) {
            submode = 1u;
        } else if (submode_req == 1u) {
            submode = 2u;
        } else {
            return submode;
        }
    }
    return gm1_ext_7bd8ca64_submode_commit(submode);
}

/* Group-1 selector 0x02 target wrapper.
 * Callees: GM5=0x7bda534e, GM1S=0x7bd9b749, GM1=0x7bd95b8f. */
/* @refactored GM5:0x7bd5257a GM1S:0x7bd51146 GM1:0x7bd4de01 */
u32 gm_cam_sel02_handler(void)
{
    return gm_ext_7bda534e_sel02_target(0u);
}

/* Group-1 selector 0x05 target wrapper (enable = 1).
 * Callees: GM5=0x7bd52636, GM1S=0x7bd51202, GM1=0x7bd4ded0. */
/* @refactored GM5:0x7bd525a7 GM1S:0x7bd51173 GM1:0x7bd4de2e */
u32 gm_cam_sel05_handler(void)
{
    return gm_ext_7bd52636_sel05_06_target(0u, 1u);
}

/* Group-1 selector 0x06 target wrapper (enable = 0 followed by finish step).
 * Callees: GM5 (7bd52636/7bd66de1), GM1S (7bd51202/7bd65780), GM1 (7bd4ded0/7bd6221a). */
/* @refactored GM5:0x7bd525b2 GM1S:0x7bd5117e GM1:0x7bd4de39 */
u32 gm_cam_sel06_handler(void)
{
    u32 prev = gm_ext_7bd52636_sel05_06_target(0u, 0u);
    return gm_ext_7bd66de1_sel06_finish(prev);
}

/* Group-1 selector 0x07 forwarding thunk.
 * Callees: GM5=0x7bcdf032, GM1S=0x7bcde92f, GM1=0x7bcdcdfb. */
/* @refactored GM5:0x7bce0162 GM1S:0x7bcdfa30 GM1:0x7bcdde03 */
u32 gm_cam_sel07_handler(u32 arg)
{
    return gm_ext_7bcdf032_sel07_target(arg);
}

/* Group-1 selector 0x08 forwarding thunk.
 * Callees: GM5=0x7bcdf181, GM1S=0x7bcdea7e, GM1=0x7bcdcf4a. */
/* @refactored GM5:0x7bce016a GM1S:0x7bcdfa38 GM1:0x7bcdde0b */
u32 gm_cam_sel08_handler(u32 arg)
{
    return gm_ext_7bcdf181_sel08_target(arg);
}

/* Group-1 selectors 0x0a (enable=1) and 0x0b (enable=0) lens-gate controller.
 * Model deltas:
 *   GM5:  flag1=0x7040be11, flag2=0x7040bda8, callees=7bd9b9fb/7bd54bc0/7bd9fdea/7bd9fda2/7bd99d50
 *   GM1S: flag1=0x703f9a6d, flag2=0x703f9a04, callees=7bd91ebe/7bd5378c/7bd96200/7bd961b8/7bd90270
 *   GM1:  flag1=0x703308d5, flag2=0x70330870, callees=7bd8cb7f/7bd50265/7bd90a98/7bd90a50/7bd8b01b */
/* @refactored GM5:0x7bd9c998 GM1S:0x7bd92df9 GM1:0x7bd8da7e */
u32 gm_cam_sel0a_0b_lens_gate(u32 arg, u32 enable_flag)
{
    u32 enable = enable_flag & 0xffu;

    if (enable != 0u) {
        bool should_prepare = false;
        if ((arg & 0xffu) == 0u &&
            (RAM_U8(0x7040be11u) != 1u || RAM_U8(0x7040bda8u) != 0x12u)) {
            u32 chk1 = gm_ext_7bd9b9fb_lens_gate_check1() & 0xffu;
            if (chk1 == 0u) {
                should_prepare = true;
            } else if ((gm_ext_7bd54bc0_lens_gate_check2(chk1) & 0xffu) == 0u) {
                should_prepare = true;
            }
        } else {
            should_prepare = true;
        }
        if (should_prepare) {
            gm_ext_7bd9fdea_lens_gate_prepare();
        }
    }

    gm_ext_7bd9fda2_lens_gate_apply(enable);
    return gm_ext_7bd99d50_lens_gate_finish(enable);
}

/* Group-1 selector 0x0c forwarding thunk.
 * Callees: GM5=0x7bda39ec, GM1S=0x7bd99de7, GM1=0x7bd9429d. */
/* @refactored GM5:0x7bd9c9e7 GM1S:0x7bd92e48 GM1:0x7bd8dacd */
u32 gm_cam_sel0c_handler(u32 arg)
{
    return gm_ext_7bda39ec_sel0c_target(arg);
}

/* Group-1 selector 0x0d/0x0e (default) forwarding thunk.
 * Callees: GM5=0x7bd9fdf5, GM1S=0x7bd9620b, GM1=0x7bd90aa3. */
/* @refactored GM5:0x7bd9c9ef GM1S:0x7bd92e50 GM1:0x7bd8dad5 */
u32 gm_cam_sel0d_handler(u32 arg)
{
    return gm_ext_7bd9fdf5_sel0d_target(arg);
}

/* Group-1 selectors 0x0f (enable=1) and 0x10 (enable=0) lens-flag wrapper.
 * Callees: GM5=0x7bd9feec, GM1S=0x7bd96302, GM1=0x7bd90b9a. */
/* @refactored GM5:0x7bd9c9f7 GM1S:0x7bd92e58 GM1:0x7bd8dadd */
u32 gm_cam_sel0f_10_lens_flag(u32 arg, u32 enable_flag)
{
    return gm_ext_7bd9feec_lens_flag_apply(arg, enable_flag & 0xffu);
}

/* Group-1 selector 0x11: Class-3 lens firmware-update start thunk.
 * Callees: GM5=0x7bda4411, GM1S=0x7bd9a80c, GM1=0x7bd94bc7. */
/* @refactored GM5:0x7bd9ca00 GM1S:0x7bd92e61 GM1:0x7bd8dae6 */
u32 gm_cam_sel11_c3_fwupd_start(u32 msg_ptr)
{
    return gm_ext_7bda4411_c3_fwupd_start(msg_ptr);
}

/* Group-1 selector 0x12: Class-3 lens bridge request (mode = 2).
 * Callees: GM5=0x7bda4364, GM1S=0x7bd9a75f, GM1=0x7bd94b1a. */
/* @refactored GM5:0x7bd9ca08 GM1S:0x7bd92e69 GM1:0x7bd8daee */
u32 gm_cam_sel12_c3_mode2(u32 msg_ptr)
{
    return gm_ext_7bda4364_c3_request(2u, msg_ptr);
}

/* Group-1 selector 0x13: Class-3 lens bridge request (mode = 3).
 * Callees: GM5=0x7bda4364, GM1S=0x7bd9a75f, GM1=0x7bd94b1a. */
/* @refactored GM5:0x7bd9ca13 GM1S:0x7bd92e74 GM1:0x7bd8daf9 */
u32 gm_cam_sel13_c3_mode3(u32 msg_ptr)
{
    return gm_ext_7bda4364_c3_request(3u, msg_ptr);
}

/* Group-1 selector 0x16: lens reset sequence on GM5 and GM1S.
 * Model deltas:
 *   GM5:  ram=0x7040ca9c/cb80/cb84, callees=7bda24d7/7bcde187/7bcde190/7bce0113
 *   GM1S: ram=0x703fa6f8/a7dc/a7e0, callees=7bd988d2/7bcddb13/7bcddb1c/7bcdf9e1 */
/* @refactored GM5:0x7bda2b07 GM1S:0x7bd98f02 */
u32 gm_cam_sel16_lens_reset(void)
{
    RAM_U32(0x7040ca9cu) = 0u;
    RAM_U32(0x7040cb80u) = 1u;
    RAM_U32(0x7040cb84u) = 0u;
    gm_ext_7bda24d7_lens_reset_step0(0xcu);
    gm_ext_7bcde187_lens_reset_step1(1u);
    u32 prev = gm_ext_7bcde190_lens_reset_step2(1u);
    return gm_ext_7bce0113_lens_reset_step3(prev);
}

/* Group-1 selector 0x17: lens reset sequence on GM1 (code 8, extra clear word). */
/* @refactored GM1:0x7bd935c4 */
u32 gm1_cam_sel17_lens_reset(void)
{
    RAM_U32(0x70330f88u) = 0u;
    RAM_U32(0x7033117cu) = 1u;
    RAM_U32(0x70331180u) = 0u;
    gm1_ext_7bd92f76_lens_reset_step0(8u);
    RAM_U32(0x70331184u) = 0u;
    u32 prev = gm1_ext_7bcdc0ba_lens_reset_step1(1u);
    return gm1_ext_7bcdddb8_lens_reset_step2(prev);
}

/* Clear camera lens runtime flag pair (inlined into selector 0x17..0x19 on
 * GM5/GM1S and selector 0x1a on GM1).
 * Model RAM deltas:
 *   GM5:  0x7040ca9c / 0x7040cae0
 *   GM1S: 0x703fa6f8 / 0x703fa73c
 *   GM1:  0x70330f88 / 0x703310f0 */
/* @refactored GM5:0x7bda1386 GM1S:0x7bd97781 GM1:0x7bd91f1f */
u32 gm_cam_clear_lens_runtime_flags(void)
{
    RAM_U32(0x7040ca9cu) = 0u;
    RAM_U32(0x7040cae0u) = 0u;
    return 0u;
}

/* Group-1 selector 0x18: latch header word and post camera event 0x1a22c.
 * Model deltas:
 *   GM5:  slot=0x70364490, post=0x7bd6cf5a
 *   GM1S: slot=0x70352f24, post=0x7bd6b884 */
/* @refactored GM5:0x7bd2084d GM1S:0x7bd1f7ed */
u32 gm_cam_sel18_post_event_1a22c(u32 header_word)
{
    RAM_U32(0x70364490u) = header_word;
    return gm_ext_7bd6cf5a_post_cam_event(0x1a22cu, 1u, PTR32(0x70364490u));
}

/* Group-1 selector 0x19: latch header word and post camera event 0x1a22d.
 * Model deltas:
 *   GM5:  slot=0x70364494, post=0x7bd6cf5a
 *   GM1S: slot=0x70352f28, post=0x7bd6b884 */
/* @refactored GM5:0x7bd2086b GM1S:0x7bd1f80b */
u32 gm_cam_sel19_post_event_1a22d(u32 header_word)
{
    RAM_U32(0x70364494u) = header_word;
    return gm_ext_7bd6cf5a_post_cam_event(0x1a22du, 1u, PTR32(0x70364494u));
}

/* Copy a 79-word (0x4f * 4 = 316-byte) job descriptor from msg->payload into
 * GM1's staging buffer 0x705787a8 (inlined in GM1 selector 0x18 and Group-2 0x57). */
/* @refactored GM1:0x7bd67955 */
u32 gm1_cam_copy_job_payload(const gm_cam_mbx_msg_t *msg)
{
    const u32 *src = (const u32 *)PTR32(msg->payload);
    u32 *dst = U32_PTR(0x705787a8u);
    u32 last_word = 0u;

    for (u32 i = 0u; i < 0x4fu; i++) {
        last_word = src[i];
        dst[i] = last_word;
    }
    return last_word;
}

/* GM1 camera job timeout controller (cmd: 0=reset, 1=start, 2=tick, 3=poll,
 * 4/5=busy-gated tick). Logs diagnostic 0x104d on tick overflow and stops the
 * timer under IRQ mask. */
/* @refactored GM1:0x7bd4c028 */
u32 gm1_cam_timeout_ctrl(u32 cmd)
{
    u32 tick_limit = gm1_ext_7bd679d3_timeout_base(cmd) * 5u;

    if (cmd == 4u || cmd == 5u) {
        u32 busy = gm1_ext_7bcde9ad_timeout_busy_check() & 0xffu;
        if (busy != 0u) {
            return busy;
        }
        cmd = 2u;
    }

    if (cmd == 0u) {
        RAM_U16(0x702bee74u) = 0u;
        return 0u;
    }
    if (cmd == 1u) {
        RAM_U16(0x702bee74u) = 0u;
        gm1_ext_7bd605c4_timeout_start(0u);
        return gm1_ext_7bd16cf8_timeout_set_active(1u);
    }
    if (cmd == 2u) {
        RAM_U16(0x702bee74u) = (u16)(RAM_U16(0x702bee74u) + 1u);
    }

    if ((gm1_ext_7bd16d4f_timeout_is_active() & 0xffu) == 0u) {
        return 0u;
    }

    bool should_stop = false;
    u32 result = gm1_ext_7bd4de4a_timeout_poll_done(3u) & 0xffu;
    if (result != 0u) {
        should_stop = true;
    } else if (cmd == 2u) {
        u32 elapsed = (u32)RAM_U16(0x702bee74u);
        result = elapsed;
        if (elapsed > tick_limit) {
            result = gm_camera_log_diag(0x104du);
            should_stop = true;
        }
    }

    if (should_stop) {
        u32 saved_psw = gm_b0_irq_mask_save_psw();
        RAM_U16(0x702bee74u) = 0u;
        gm1_ext_7bd605e7_timeout_stop(0u);
        gm1_ext_7bd16cf8_timeout_set_active(0u);
        result = gm_b0_irq_restore_psw(saved_psw & 0xffffu);
    }
    return result;
}

/* GM1 camera job start helper (Group-1 selector 0x18). */
/* @refactored GM1:0x7bd601db */
u32 gm1_cam_job_start(void *job_buf)
{
    u32 notify_desc[3] = { 0x1000u, 0u, 0u };

    gm1_ext_7bd4e54c_job_prep(3u);

    if (RAM_S32(0x702c8078u) == 0) {
        RAM_S32(0x702c8078u) = 1;
        if (FIELD_S32(job_buf, 0x0cu) == -1 && FIELD_S32(job_buf, 0x08u) == 0) {
            RAM_U32(0x702c807cu) = 1u;
        }
    } else {
        gm_camera_log_diag(0x1125u);
    }

    u32 count = FIELD_U32(job_buf, 0x08u);
    u32 step_arg = 0u;
    if ((u32)(FIELD_S32(job_buf, 0x0cu) + 1) == count || FIELD_S8(job_buf, 0x10u) != 0) {
        u32 saved_psw = gm_b0_irq_mask_save_psw();
        u32 ev = gm1_ext_7bd06c4d_job_notify_prep(saved_psw, notify_desc);
        gm1_ext_7bd67ae2_job_notify_send(ev);
        step_arg = gm_b0_irq_restore_psw(saved_psw & 0xffffu);
    }
    return gm1_ext_7bd6025e_job_step(step_arg, count, job_buf);
}

/* GM1 camera job poll-and-advance helper (Group-1 selector 0x19). */
/* @refactored GM1:0x7bd6272f */
u32 gm1_cam_job_poll_step(void *job_buf)
{
    if ((gm1_ext_7bd16d4f_timeout_is_active() & 0xffu) != 0u) {
        u32 job_state = RAM_U32(0x702c8078u);
        if (job_state != 0u) {
            gm1_ext_7bd6025e_job_step(job_state, 0u, job_buf);
            return gm1_cam_timeout_ctrl(5u);
        }
    }
    return 0u;
}

/* ==========================================================================
 * SECTION 5: Group-1, Group-2, Group-4, and Top-Level Group Dispatchers
 * ========================================================================== */

/* Group-1 selector dispatcher (selectors 0x01..0x19) for GM5 and GM1S.
 * Selector 0x09 routes USBMNT / non-USB peer frames to gm_camera_usb_event_consumer.
 * Selectors 0x14/0x15 or out-of-range values log diagnostics 0x5002 and
 * (0x5f00 | (selector & 0xff)) and return 0.
 * Jump tables: GM5=0x7be2c490, GM1S=0x7be22524. */
/* @refactored GM5:0x7bd6a19c GM1S:0x7bd68b28 */
u32 gm_camera_group1_selector_dispatch(u32 selector, gm_cam_mbx_msg_t *msg)
{
    u32 payload = msg->payload;
    u32 sel = selector & 0xffffu;

    if (sel == 0u || sel > 0x19u || sel == 0x14u || sel == 0x15u) {
        gm_camera_log_diag(0x5002u);
        gm_camera_log_diag((selector & 0xffu) | 0x5f00u);
        return 0u;
    }

    switch (sel) {
    case 0x01u:
        gm_camera_mode_update(payload);
        break;
    case 0x02u:
        gm_cam_sel02_handler();
        break;
    case 0x03u:
        gm_camera_submode_set(payload, 1u);
        break;
    case 0x04u:
        gm_camera_submode_set(payload, 0u);
        break;
    case 0x05u:
        gm_cam_sel05_handler();
        break;
    case 0x06u:
        gm_cam_sel06_handler();
        break;
    case 0x07u:
        gm_cam_sel07_handler(payload);
        break;
    case 0x08u:
        gm_cam_sel08_handler(1u);
        break;
    case 0x09u:
        gm_camera_usb_event_consumer(payload);
        break;
    case 0x0au:
        gm_cam_sel0a_0b_lens_gate(payload & 0xffu, 1u);
        break;
    case 0x0bu:
        gm_cam_sel0a_0b_lens_gate(payload & 0xffu, 0u);
        break;
    case 0x0cu:
        gm_cam_sel0c_handler(payload);
        break;
    case 0x0fu:
        gm_cam_sel0f_10_lens_flag(payload, 1u);
        break;
    case 0x10u:
        gm_cam_sel0f_10_lens_flag(payload, 0u);
        break;
    case 0x11u:
        gm_cam_sel11_c3_fwupd_start(payload);
        break;
    case 0x12u:
        gm_cam_sel12_c3_mode2(payload);
        break;
    case 0x13u:
        gm_cam_sel13_c3_mode3(payload);
        break;
    case 0x16u:
        gm_cam_sel16_lens_reset();
        break;
    case 0x17u:
        gm_cam_clear_lens_runtime_flags();
        break;
    case 0x18u:
        gm_cam_clear_lens_runtime_flags();
        gm_cam_sel18_post_event_1a22c(FIELD_U32(msg, 0u));
        break;
    case 0x19u:
        gm_cam_clear_lens_runtime_flags();
        gm_cam_sel19_post_event_1a22d(FIELD_U32(msg, 0u));
        break;
    default:
        /* Selectors 0x0d and 0x0e */
        gm_cam_sel0d_handler(payload);
        break;
    }
    return 1u;
}

/* Group-1 selector dispatcher (selectors 0x01..0x1a) for GM1.
 * Jump table: 0x7be1e788. Differs from GM5/GM1S in selectors 0x16..0x1a
 * (timeout/job staging and shifted lens-reset/clear slots). */
/* @refactored GM1:0x7bd65232 */
u32 gm1_camera_group1_selector_dispatch(u32 selector, gm_cam_mbx_msg_t *msg)
{
    u32 payload = msg->payload;
    u32 sel = selector & 0xffffu;

    if (sel == 0u || sel > 0x1au || sel == 0x14u || sel == 0x15u) {
        gm_camera_log_diag(0x5002u);
        gm_camera_log_diag((selector & 0xffu) | 0x5f00u);
        return 0u;
    }

    switch (sel) {
    case 0x01u:
        gm1_camera_mode_update(payload);
        break;
    case 0x02u:
        gm_cam_sel02_handler();
        break;
    case 0x03u:
        gm1_camera_submode_set(payload, 1u);
        break;
    case 0x04u:
        gm1_camera_submode_set(payload, 0u);
        break;
    case 0x05u:
        gm_cam_sel05_handler();
        break;
    case 0x06u:
        gm_cam_sel06_handler();
        break;
    case 0x07u:
        gm_cam_sel07_handler(payload);
        break;
    case 0x08u:
        gm_cam_sel08_handler(1u);
        break;
    case 0x09u:
        gm_camera_usb_event_consumer(payload);
        break;
    case 0x0au:
        gm_cam_sel0a_0b_lens_gate(payload & 0xffu, 1u);
        break;
    case 0x0bu:
        gm_cam_sel0a_0b_lens_gate(payload & 0xffu, 0u);
        break;
    case 0x0cu:
        gm_cam_sel0c_handler(payload);
        break;
    case 0x0fu:
        gm_cam_sel0f_10_lens_flag(payload, 1u);
        break;
    case 0x10u:
        gm_cam_sel0f_10_lens_flag(payload, 0u);
        break;
    case 0x11u:
        gm_cam_sel11_c3_fwupd_start(payload);
        break;
    case 0x12u:
        gm_cam_sel12_c3_mode2(payload);
        break;
    case 0x13u:
        gm_cam_sel13_c3_mode3(payload);
        break;
    case 0x16u:
        gm1_cam_timeout_ctrl(3u);
        break;
    case 0x17u:
        gm1_cam_sel17_lens_reset();
        break;
    case 0x18u:
        gm1_cam_copy_job_payload(msg);
        gm1_cam_job_start(PTR32(0x705787a8u));
        gm1_cam_timeout_ctrl(4u);
        break;
    case 0x19u:
        gm1_cam_job_poll_step(PTR32(0x705787a8u));
        break;
    case 0x1au:
        RAM_U32(0x70330f88u) = 0u;
        RAM_U32(0x703310f0u) = 0u;
        break;
    default:
        /* Selectors 0x0d and 0x0e */
        gm_cam_sel0d_handler(payload);
        break;
    }
    return 1u;
}

/* Group-2 camera event dispatcher (selectors 0x1a..0x63) for GM5.
 * Jump table: 0x7be2c4f4 (0x4a entries covering 0x1a..0x63).
 * Active slot index is RAM_U32(0x70685e88) (fallback 0x70685e8c when -1);
 * slot record table base is 0x7068538c (stride 0x74). */
/* @refactored GM5:0x7bd6a2c2 */
u32 gm5_camera_group2_dispatch(u32 selector, gm_cam_mbx_msg_t *msg)
{
    u32 sel = selector & 0xffffu;
    u32 active_slot = RAM_U32(0x70685e88u);

    if (sel < 0x1au || sel > 0x63u) {
        gm_camera_log_diag(0x5003u);
        return 0u;
    }

    switch (sel) {
    case 0x1au:
        gm5_ext_7bd1f9b7_g2_1a(msg);
        break;
    case 0x1bu:
        gm5_ext_7bd1fa8a_g2_1b(msg);
        break;
    case 0x1cu:
        gm5_ext_7bd52dde_g2_1c_1d(0u);
        break;
    case 0x1du:
        gm5_ext_7bd52dde_g2_1c_1d(2u);
        break;
    case 0x23u:
        gm5_ext_7bd5044c_g2_23(msg);
        break;
    case 0x24u:
        gm5_ext_7bd53665_g2_24(msg);
        break;
    case 0x25u:
        gm5_ext_7bd5361a_g2_25(msg);
        break;
    case 0x26u:
        gm5_ext_7bd53689_g2_26();
        break;
    case 0x27u:
    case 0x28u:
        gm5_ext_7bd66d5f_g2_27_28();
        break;
    case 0x29u:
        gm5_ext_7bd9ca1e_g2_29(msg->payload);
        break;
    case 0x2au:
        gm5_ext_7bd9ca3a_g2_2a();
        break;
    case 0x2bu:
        gm5_ext_7bd9ca51_g2_2b();
        break;
    case 0x2cu:
        gm5_ext_7bd9ca70_g2_2c();
        break;
    case 0x2du:
        gm5_ext_7bda4ba8_g2_2d();
        break;
    case 0x32u:
        gm5_ext_7bce017a_g2_32(msg->payload);
        break;
    case 0x33u:
        gm5_ext_7bd5144b_g2_33a();
        gm5_ext_7bd6cf19_g2_33b(msg->payload);
        gm5_ext_7bd5f190_g2_33c(msg->payload);
        break;
    case 0x34u:
        gm5_ext_7bd51303_g2_34_36(8u, 1u);
        break;
    case 0x35u:
    case 0x36u:
        gm5_ext_7bd51303_g2_34_36(9u, 1u);
        break;
    case 0x37u:
    case 0x38u:
        gm5_ext_7bd653d8_g2_37_38(msg->payload & 0xffffu);
        break;
    case 0x39u:
        gm5_ext_7bce0172_g2_39();
        break;
    case 0x3au:
        gm5_ext_7bd6ce7b_g2_3a();
        break;
    case 0x3bu:
        gm5_ext_7bd64c43_g2_3b();
        break;
    case 0x3cu:
        gm5_ext_7bd66e12_g2_3c_3d(msg->payload, 1u);
        break;
    case 0x3du:
        gm5_ext_7bd66e12_g2_3c_3d(msg->payload, 0u);
        break;
    case 0x3eu:
        gm5_ext_7bd66ed7_g2_3e();
        break;
    case 0x48u: {
        u32 st = gm5_ext_7bd9fc99_g2_48_49a(3u);
        st = gm5_ext_7bd20832_g2_48b(st);
        st = gm5_ext_7bd9fca2_g2_48_49c(st);
        gm5_ext_7bda4352_g2_48d(st);
        break;
    }
    case 0x49u: {
        u32 st = gm5_ext_7bd9fc99_g2_48_49a(4u);
        gm5_ext_7bd9fca2_g2_48_49c(st);
        break;
    }
    case 0x4au:
        gm5_ext_7bd6f1bb_g2_4a(msg->payload);
        break;
    case 0x4bu:
        gm5_ext_7bd6f325_g2_4b();
        break;
    case 0x4cu:
        gm5_ext_7bd6f3d2_g2_4c();
        break;
    case 0x4du:
        gm5_ext_7bd6f41b_g2_4d();
        break;
    case 0x4eu:
        gm5_ext_7bd6f437_g2_4e();
        break;
    case 0x4fu: {
        u32 cb_ctx[2] = { 0u, 0u };
        if (gm5_ext_7bd81da8_g2_4f(0x7bd6cc3cu, cb_ctx) != 0u) {
            gm_camera_log_diag(0x1125u);
        }
        break;
    }
    case 0x50u: {
        u32 cb_ctx[2] = { 0u, 0x7bd6cc51u };
        if (gm5_ext_7bd81e41_g2_50(0x7bd6cc51u, cb_ctx) != 0u) {
            gm_camera_log_diag(0x1125u);
        }
        break;
    }
    case 0x51u:
        RAM_U8(0x7040bd87u) = 1u;
        break;
    case 0x52u:
        RAM_U8(0x7040bd87u) = 0u;
        break;
    case 0x53u:
    case 0x54u:
        gm_camera_log_diag(0x5004u);
        return 0u;
    case 0x55u: {
        gm_ext_7be027a7_mutex_lock(RAM_S32(0x7be3e71cu));
        u32 flag = gm5_ext_7bd9add0_g2_55a() & 0xffu;
        if (flag != 0u) {
            gm5_ext_7bd9add9_g2_55b(flag);
            gm_ext_7be013c5_flag_signal(RAM_S32(0x7be3e3c4u), 0u);
        }
        gm5_ext_7bd6ade3_g2_55_59_tail(selector);
        gm_ext_7be0805d_mutex_unlock(RAM_S32(0x7be3e71cu));
        break;
    }
    case 0x56u: {
        u32 slot0 = (active_slot == 0xffffffffu) ? RAM_U32(0x70685e8cu) : active_slot;
        RAM_U8(slot0 * 0x74u + 0x706853f1u) = 1u;
        u32 slot1 = RAM_U32(0x70685e88u);
        if (slot1 == 0xffffffffu) {
            slot1 = RAM_U32(0x70685e8cu);
        }
        RAM_U8(slot1 * 0x74u + 0x706853f0u) = 1u;
        gm5_ext_7bd64eae_g2_slot_notify(1u, PTR32(slot1 * 0x74u + 0x7068538cu));
        break;
    }
    case 0x57u: {
        u32 slot = (active_slot == 0xffffffffu) ? RAM_U32(0x70685e8cu) : active_slot;
        RAM_U8(slot * 0x74u + 0x706853efu) = 1u;
        gm5_ext_7bd64eae_g2_slot_notify(1u, PTR32(slot * 0x74u + 0x7068538cu));
        gm5_ext_7bd51757_g2_57b(1u);
        break;
    }
    case 0x58u: {
        u32 slot = (active_slot == 0xffffffffu) ? RAM_U32(0x70685e8cu) : active_slot;
        RAM_U8(slot * 0x74u + 0x706853f0u) = 1u;
        break;
    }
    case 0x59u:
        gm_ext_7be027a7_mutex_lock(RAM_S32(0x7be3e71cu));
        gm5_ext_7bd6ade3_g2_55_59_tail(selector);
        gm_ext_7be0805d_mutex_unlock(RAM_S32(0x7be3e71cu));
        break;
    case 0x5au:
        gm5_ext_7bd5188c_g2_5a(0u);
        break;
    case 0x5bu:
        gm5_ext_7bc7bf29_g2_5b();
        break;
    case 0x5cu:
        gm5_ext_7bd66f3d_g2_5c();
        break;
    case 0x5du:
        gm5_ext_7bd67064_g2_5d(msg->payload);
        break;
    case 0x5eu:
        gm5_ext_7bd6715b_g2_5e(0u);
        break;
    case 0x5fu: {
        u32 slot = (active_slot == 0xffffffffu) ? RAM_U32(0x70685e8cu) : active_slot;
        gm5_ext_7bd64bb8_g2_5f_60a(slot);
        break;
    }
    case 0x60u: {
        u32 slot = (active_slot == 0xffffffffu) ? RAM_U32(0x70685e8cu) : active_slot;
        u32 st = gm5_ext_7bd64bb8_g2_5f_60a(slot);
        u32 ev = gm5_ext_7bd5138b_g2_60b(st);
        gm5_ext_7bd6cca9_g2_60_62_post(ev);
        break;
    }
    case 0x61u:
        gm5_ext_7bd6cd09_g2_61(0u);
        break;
    case 0x62u: {
        u32 ev = gm5_ext_7bd6b286_g2_62a(msg);
        gm5_ext_7bd6cca9_g2_60_62_post(ev);
        break;
    }
    case 0x63u:
        gm5_ext_7bd6cafe_g2_63a(msg);
        gm5_ext_7bd64efc_g2_63b(1u, PTR32(0x70685b1cu),
                                PTR32(RAM_U32(0x70685e8cu) * 0x74u + 0x7068538cu));
        break;
    default:
        gm_camera_log_diag(0x5003u);
        return 0u;
    }
    return 1u;
}

/* Group-2 camera event dispatcher (selectors 0x1a..0x62) for GM1S.
 * Jump table: 0x7be22588. Differs from GM5 by omitting selector 0x5c's no-arg
 * handler, shifting selectors 0x5c..0x62 down by one slot. */
/* @refactored GM1S:0x7bd68c4e */
u32 gm1s_camera_group2_dispatch(u32 selector, gm_cam_mbx_msg_t *msg)
{
    u32 sel = selector & 0xffffu;
    u32 active_slot = RAM_U32(0x706720a0u);

    if (sel < 0x1au || sel > 0x62u) {
        gm_camera_log_diag(0x5003u);
        return 0u;
    }

    switch (sel) {
    case 0x1au:
        gm1s_ext_7bd1eb8d_g2_1a(msg);
        break;
    case 0x1bu:
        gm1s_ext_7bd1ec60_g2_1b(msg);
        break;
    case 0x1cu:
        gm1s_ext_7bd519aa_g2_1c_1d(0u);
        break;
    case 0x1du:
        gm1s_ext_7bd519aa_g2_1c_1d(2u);
        break;
    case 0x23u:
        gm1s_ext_7bd4f024_g2_23(msg);
        break;
    case 0x24u:
        gm1s_ext_7bd52231_g2_24(msg);
        break;
    case 0x25u:
        gm1s_ext_7bd521e6_g2_25(msg);
        break;
    case 0x26u:
        gm1s_ext_7bd52255_g2_26();
        break;
    case 0x27u:
    case 0x28u:
        gm1s_ext_7bd656fe_g2_27_28();
        break;
    case 0x29u:
        gm1s_ext_7bd92e7f_g2_29(msg->payload);
        break;
    case 0x2au:
        gm1s_ext_7bd92e9b_g2_2a();
        break;
    case 0x2bu:
        gm1s_ext_7bd92eb2_g2_2b();
        break;
    case 0x2cu:
        gm1s_ext_7bd92ed1_g2_2c();
        break;
    case 0x2du:
        gm1s_ext_7bd9afa3_g2_2d();
        break;
    case 0x32u:
        gm1s_ext_7bcdfa48_g2_32(msg->payload);
        break;
    case 0x33u:
        gm1s_ext_7bd50017_g2_33a();
        gm1s_ext_7bd6b843_g2_33b(msg->payload);
        gm1s_ext_7bd5dc6f_g2_33c(msg->payload);
        break;
    case 0x34u:
        gm1s_ext_7bd4fecf_g2_34_36(8u, 1u);
        break;
    case 0x35u:
    case 0x36u:
        gm1s_ext_7bd4fecf_g2_34_36(9u, 1u);
        break;
    case 0x37u:
    case 0x38u:
        gm1s_ext_7bd63d8d_g2_37_38(msg->payload & 0xffffu);
        break;
    case 0x39u:
        gm1s_ext_7bcdfa40_g2_39();
        break;
    case 0x3au:
        gm1s_ext_7bd6b7a5_g2_3a();
        break;
    case 0x3bu:
        gm1s_ext_7bd63610_g2_3b();
        break;
    case 0x3cu:
        gm1s_ext_7bd657b1_g2_3c_3d(msg->payload, 1u);
        break;
    case 0x3du:
        gm1s_ext_7bd657b1_g2_3c_3d(msg->payload, 0u);
        break;
    case 0x3eu:
        gm1s_ext_7bd65876_g2_3e();
        break;
    case 0x48u: {
        u32 st = gm1s_ext_7bd960af_g2_48_49a(3u);
        st = gm1s_ext_7bd1f7d2_g2_48b(st);
        st = gm1s_ext_7bd960b8_g2_48_49c(st);
        gm1s_ext_7bd9a74d_g2_48d(st);
        break;
    }
    case 0x49u: {
        u32 st = gm1s_ext_7bd960af_g2_48_49a(4u);
        gm1s_ext_7bd960b8_g2_48_49c(st);
        break;
    }
    case 0x4au:
        gm1s_ext_7bd6dae5_g2_4a(msg->payload);
        break;
    case 0x4bu:
        gm1s_ext_7bd6dc4f_g2_4b();
        break;
    case 0x4cu:
        gm1s_ext_7bd6dcfc_g2_4c();
        break;
    case 0x4du:
        gm1s_ext_7bd6dd45_g2_4d();
        break;
    case 0x4eu:
        gm1s_ext_7bd6dd61_g2_4e();
        break;
    case 0x4fu: {
        u32 cb_ctx[2] = { 0u, 0u };
        if (gm1s_ext_7bd80360_g2_4f(0x7bd6b566u, cb_ctx) != 0u) {
            gm_camera_log_diag(0x1125u);
        }
        break;
    }
    case 0x50u: {
        u32 cb_ctx[2] = { 0u, 0x7bd6b57bu };
        if (gm1s_ext_7bd803f9_g2_50(0x7bd6b57bu, cb_ctx) != 0u) {
            gm_camera_log_diag(0x1125u);
        }
        break;
    }
    case 0x51u:
        RAM_U8(0x703f99e3u) = 1u;
        break;
    case 0x52u:
        RAM_U8(0x703f99e3u) = 0u;
        break;
    case 0x53u:
    case 0x54u:
        gm_camera_log_diag(0x5004u);
        return 0u;
    case 0x55u: {
        gm1s_ext_7bdf8c1f_mutex_lock(RAM_S32(0x7be344c0u));
        u32 flag = gm1s_ext_7bd912ee_g2_55a() & 0xffu;
        if (flag != 0u) {
            gm1s_ext_7bd912f7_g2_55b(flag);
            gm1s_ext_7bdf783d_flag_signal(RAM_S32(0x7be3416cu), 0u);
        }
        gm1s_ext_7bd69767_g2_55_59_tail(selector);
        gm1s_ext_7bdfe4d5_mutex_unlock(RAM_S32(0x7be344c0u));
        break;
    }
    case 0x56u: {
        u32 slot0 = (active_slot == 0xffffffffu) ? RAM_U32(0x706720a4u) : active_slot;
        RAM_U8(slot0 * 0x74u + 0x70671609u) = 1u;
        u32 slot1 = RAM_U32(0x706720a0u);
        if (slot1 == 0xffffffffu) {
            slot1 = RAM_U32(0x706720a4u);
        }
        RAM_U8(slot1 * 0x74u + 0x70671608u) = 1u;
        gm1s_ext_7bd6387b_g2_slot_notify(1u, PTR32(slot1 * 0x74u + 0x706715a4u));
        break;
    }
    case 0x57u: {
        u32 slot = (active_slot == 0xffffffffu) ? RAM_U32(0x706720a4u) : active_slot;
        RAM_U8(slot * 0x74u + 0x70671607u) = 1u;
        gm1s_ext_7bd6387b_g2_slot_notify(1u, PTR32(slot * 0x74u + 0x706715a4u));
        gm1s_ext_7bd50323_g2_57b(1u);
        break;
    }
    case 0x58u: {
        u32 slot = (active_slot == 0xffffffffu) ? RAM_U32(0x706720a4u) : active_slot;
        RAM_U8(slot * 0x74u + 0x70671608u) = 1u;
        break;
    }
    case 0x59u:
        gm1s_ext_7bdf8c1f_mutex_lock(RAM_S32(0x7be344c0u));
        gm1s_ext_7bd69767_g2_55_59_tail(selector);
        gm1s_ext_7bdfe4d5_mutex_unlock(RAM_S32(0x7be344c0u));
        break;
    case 0x5au:
        gm1s_ext_7bd50458_g2_5a(0u);
        break;
    case 0x5bu:
        gm1s_ext_7bc7b86a_g2_5b();
        break;
    case 0x5cu:
        gm1s_ext_7bd659f9_g2_5c(msg->payload);
        break;
    case 0x5du:
        gm1s_ext_7bd65af0_g2_5d(0u);
        break;
    case 0x5eu: {
        u32 slot = (active_slot == 0xffffffffu) ? RAM_U32(0x706720a4u) : active_slot;
        gm1s_ext_7bd63585_g2_5e_5fa(slot);
        break;
    }
    case 0x5fu: {
        u32 slot = (active_slot == 0xffffffffu) ? RAM_U32(0x706720a4u) : active_slot;
        u32 st = gm1s_ext_7bd63585_g2_5e_5fa(slot);
        u32 ev = gm1s_ext_7bd4ff57_g2_5fb(st);
        gm1s_ext_7bd6b5d3_g2_5f_61_post(ev);
        break;
    }
    case 0x60u:
        gm1s_ext_7bd6b633_g2_60(0u);
        break;
    case 0x61u: {
        u32 ev = gm1s_ext_7bd69c0a_g2_61a(msg);
        gm1s_ext_7bd6b5d3_g2_5f_61_post(ev);
        break;
    }
    case 0x62u:
        gm1s_ext_7bd6b428_g2_62a(msg);
        gm1s_ext_7bd638c9_g2_62b(1u, PTR32(0x70671d34u),
                                 PTR32(RAM_U32(0x706720a4u) * 0x74u + 0x706715a4u));
        break;
    default:
        gm_camera_log_diag(0x5003u);
        return 0u;
    }
    return 1u;
}

/* Group-2 camera event dispatcher (selectors 0x1b..0x5a) for GM1.
 * Jump table: 0x7be1e7f0 (0x40 entries covering 0x1b..0x5a).
 * Active slot index is RAM_U32(0x70578b08) (fallback 0x70578b0c when -1);
 * slot record table base is 0x705780e8 (stride 0x68). */
/* @refactored GM1:0x7bd65362 */
u32 gm1_camera_group2_dispatch(u32 selector, gm_cam_mbx_msg_t *msg)
{
    u32 sel = selector & 0xffffu;
    u32 active_slot = RAM_U32(0x70578b08u);

    if (sel < 0x1bu || sel > 0x5au) {
        gm_camera_log_diag(0x5003u);
        return 0u;
    }

    switch (sel) {
    case 0x1bu:
        gm1_ext_7bd1f378_g2_1b(msg);
        break;
    case 0x1cu:
        gm1_ext_7bd1f443_g2_1c(msg);
        break;
    case 0x1du:
        gm1_ext_7bd4e677_g2_1d_1e(0u);
        break;
    case 0x1eu:
        gm1_ext_7bd4e677_g2_1d_1e(2u);
        break;
    case 0x24u:
        gm1_ext_7bd4bab7_g2_24(msg);
        break;
    case 0x25u:
        gm1_ext_7bd4ee03_g2_25(msg);
        break;
    case 0x26u:
        gm1_ext_7bd4edb8_g2_26(msg);
        break;
    case 0x27u:
        gm1_ext_7bd4ee27_g2_27();
        break;
    case 0x28u:
    case 0x29u:
        gm1_ext_7bd62198_g2_28_29();
        break;
    case 0x2au:
        gm1_ext_7bd8db04_g2_2a(msg->payload);
        break;
    case 0x2bu:
        gm1_ext_7bd8db20_g2_2b();
        break;
    case 0x2cu:
        gm1_ext_7bd8db37_g2_2c();
        break;
    case 0x2du:
        gm1_ext_7bd8db56_g2_2d();
        break;
    case 0x2eu:
        gm1_ext_7bd9535e_g2_2e();
        break;
    case 0x33u:
        gm1_ext_7bcdde1b_g2_33(msg->payload);
        break;
    case 0x34u:
        gm1_ext_7bd4cc41_g2_34a();
        gm1_ext_7bd5a8f6_g2_34b(msg->payload);
        break;
    case 0x35u:
        gm1_ext_7bd4caf7_g2_35_37(7u, 1u);
        break;
    case 0x36u:
    case 0x37u:
        gm1_ext_7bd4caf7_g2_35_37(8u, 1u);
        break;
    case 0x38u:
    case 0x39u:
        gm1_ext_7bd60917_g2_38_39(msg->payload & 0xffffu);
        break;
    case 0x3au:
        gm1_ext_7bcdde13_g2_3a();
        break;
    case 0x3bu:
        gm1_ext_7bd67ca7_g2_3b();
        break;
    case 0x3cu:
        gm1_ext_7bd5ff95_g2_3c();
        break;
    case 0x3du:
        gm1_ext_7bd6224b_g2_3d_3e(msg->payload, 1u);
        break;
    case 0x3eu:
        gm1_ext_7bd6224b_g2_3d_3e(msg->payload, 0u);
        break;
    case 0x3fu:
        gm1_ext_7bd62310_g2_3f();
        break;
    case 0x40u:
        gm1_ext_7bd69616_g2_40(msg->payload);
        break;
    case 0x41u:
        gm1_ext_7bd69780_g2_41();
        break;
    case 0x42u:
        gm1_ext_7bd6982d_g2_42();
        break;
    case 0x43u:
        gm1_ext_7bd69876_g2_43();
        break;
    case 0x44u:
        gm1_ext_7bd69892_g2_44();
        break;
    case 0x45u: {
        u32 cb_ctx[2] = { 0u, 0u };
        gm1_ext_7bd7d45b_g2_45(0x7bd67a94u, cb_ctx);
        break;
    }
    case 0x46u:
        gm1_ext_7bd7d4f4_g2_46a();
        gm1_ext_7bd67d39_g2_46b(0x1b229u, 1u);
        break;
    case 0x47u:
        RAM_U8(0x7033085bu) = 1u;
        break;
    case 0x48u:
        RAM_U8(0x7033085bu) = 0u;
        break;
    case 0x49u: {
        u32 flag = gm1_ext_7bd8bfc2_g2_49a() & 0xffu;
        if (flag != 0u) {
            gm1_ext_7bd8bfcb_g2_49b(flag);
            gm1_ext_7bdf13e9_flag_signal(RAM_S32(0x7be29ea8u), 0u);
        }
        gm1_ext_7bd65dcd_g2_49_4d_tail(selector);
        break;
    }
    case 0x4du:
        gm1_ext_7bd65dcd_g2_49_4d_tail(selector);
        break;
    case 0x4au: {
        u32 slot0 = (active_slot == 0xffffffffu) ? RAM_U32(0x70578b0cu) : active_slot;
        RAM_U8(slot0 * 0x68u + 0x70578141u) = 1u;
        u32 slot1 = RAM_U32(0x70578b08u);
        if (slot1 == 0xffffffffu) {
            slot1 = RAM_U32(0x70578b0cu);
        }
        RAM_U8(slot1 * 0x68u + 0x70578140u) = 1u;
        gm1_ext_7bd601bc_g2_slot_notify(1u, PTR32(slot1 * 0x68u + 0x705780e8u));
        break;
    }
    case 0x4bu: {
        u32 slot = (active_slot == 0xffffffffu) ? RAM_U32(0x70578b0cu) : active_slot;
        RAM_U8(slot * 0x68u + 0x7057813fu) = 1u;
        gm1_ext_7bd601bc_g2_slot_notify(1u, PTR32(slot * 0x68u + 0x705780e8u));
        break;
    }
    case 0x4cu: {
        u32 slot = (active_slot == 0xffffffffu) ? RAM_U32(0x70578b0cu) : active_slot;
        RAM_U8(slot * 0x68u + 0x70578140u) = 1u;
        break;
    }
    case 0x4eu:
        gm1_ext_7bd4d045_g2_4e(0u);
        break;
    case 0x4fu:
        gm1_ext_7bc7adfd_g2_4f();
        break;
    case 0x50u:
        gm1_ext_7bd62493_g2_50(msg->payload);
        break;
    case 0x51u:
        gm1_ext_7bd6257f_g2_51(0u);
        break;
    case 0x52u: {
        u32 slot = (active_slot == 0xffffffffu) ? RAM_U32(0x70578b0cu) : active_slot;
        gm1_ext_7bd5ff0a_g2_52_53a(slot);
        break;
    }
    case 0x53u: {
        u32 slot = (active_slot == 0xffffffffu) ? RAM_U32(0x70578b0cu) : active_slot;
        u32 st = gm1_ext_7bd5ff0a_g2_52_53a(slot);
        u32 ev = gm1_ext_7bd4cb82_g2_53b(st);
        gm1_ext_7bd67ae2_job_notify_send(ev);
        break;
    }
    case 0x54u:
        gm1_ext_7bd16d58_g2_54(0u);
        break;
    case 0x55u: {
        u32 ev = gm1_ext_7bd66258_g2_55a(msg);
        gm1_ext_7bd67ae2_job_notify_send(ev);
        break;
    }
    case 0x56u: {
        u32 copied = gm1_cam_copy_job_payload(msg);
        gm1_ext_7bd67264_g2_56b(copied);
        u32 tmo = gm1_cam_timeout_ctrl(2u);
        gm1_ext_7bd6025e_job_step(tmo, 0u, PTR32(0x705787a8u));
        break;
    }
    case 0x57u:
        gm1_cam_copy_job_payload(msg);
        gm1_ext_7bd60314_g2_57b(1u, PTR32(0x705787a8u),
                                PTR32(RAM_U32(0x70578b0cu) * 0x68u + 0x705780e8u));
        break;
    case 0x58u:
    case 0x5au:
        gm1_ext_7bd6632d_g2_58_5a(msg);
        break;
    case 0x59u: {
        u32 byte_off = RAM_U32(0x70578b0cu) * 0x68u;
        gm1_ext_7bd608bb_g2_59a(byte_off, PTR32(byte_off + 0x705780e8u));
        gm1_ext_7bd66bd4_g2_59b(0u, msg);
        break;
    }
    default:
        gm_camera_log_diag(0x5003u);
        return 0u;
    }
    return 1u;
}

/* Group-4 camera event dispatcher (15-slot table, offset +4 invalid -> 0x5005).
 * Model selector ranges, jump tables, and callee tables:
 *   GM5:  0x92..0xa0 (table 0x7be2c6f4; invalid=0x96; callees 7bd6ffc6/7bd5ed13..7bd5f053)
 *   GM1S: 0x91..0x9f (table 0x7be22784; invalid=0x95; callees 7bd6e8f0/7bd5d7f2..7bd5db32)
 *   GM1:  0x89..0x97 (table 0x7be1e9a8; invalid=0x8d; callees 7bd6a357/7bd5a460..7bd5a7c0) */
/* @refactored GM5:0x7bd6aa2d GM1S:0x7bd693b1 GM1:0x7bd65a05 */
u32 gm_camera_group4_dispatch(u32 selector, gm_cam_mbx_msg_t *msg)
{
    u32 sel = selector & 0xffffu;
    if (sel < 0x92u || sel > 0xa0u || sel == 0x96u) {
        gm_camera_log_diag(0x5005u);
        return 0u;
    }

    switch (sel - 0x92u) {
    case 0x00u:
        gm_ext_7bd6ffc6_g4_00_pre();
        gm_ext_7bd5ed13_g4_00(msg->payload);
        break;
    case 0x01u:
        gm_ext_7bd5ed52_g4_01(msg->payload);
        break;
    case 0x02u:
        gm_ext_7bd5eef0_g4_02();
        break;
    case 0x03u:
        gm_ext_7bd6c94d_g4_03();
        break;
    case 0x05u:
        gm_ext_7bd5eece_g4_05(msg->payload);
        break;
    case 0x06u:
        gm_ext_7bd5eeed_g4_06();
        break;
    case 0x07u:
        gm_ext_7bd5ed75_g4_07(msg->payload);
        break;
    case 0x08u:
        gm_ext_7bd5f15d_g4_08(msg->payload);
        break;
    case 0x09u:
        gm_ext_7bd5ef3c_g4_09(msg->payload);
        break;
    case 0x0au:
        gm_ext_7bd5ef8f_g4_0a(msg->payload);
        break;
    case 0x0bu:
        gm_ext_7bd5efbd_g4_0b(msg->payload);
        break;
    case 0x0cu:
        gm_ext_7bd5efec_g4_0c(msg->payload);
        break;
    case 0x0du:
        gm_ext_7bd5f024_g4_0d(msg->payload);
        break;
    case 0x0eu:
        gm_ext_7bd5f053_g4_0e(msg->payload);
        break;
    default:
        gm_camera_log_diag(0x5005u);
        return 0u;
    }
    return 1u;
}

/* Top-level camera event group dispatcher: routes by top nibble (bits 31..28)
 * to Group-1/2/3/4 and echoes unhandled events from the main controller queue
 * back to the sender.
 * Model deltas:
 *   GM5:  last_ev=0x7038cc68, reply_env=0x7038cc6c, echo_src=8,  self_q=0x26, self_t=0x1a, g3=0x7bd6a425
 *   GM1S: last_ev=0x7037b704, reply_env=0x7037b708, echo_src=8,  self_q=0x26, self_t=0x1a, g3=0x7bd68db1
 *   GM1:  last_ev=0x702caa10, reply_env=0x702caa14, echo_src=9,  self_q=0x27, self_t=0x1b, g3=0x7bd6548b */
/* @refactored GM5:0x7bd6a114 GM1S:0x7bd68aa0 GM1:0x7bd651a3 */
u32 gm_camera_group_dispatcher(u32 selector, gm_cam_mbx_msg_t *msg)
{
    if (msg == NULL) {
        gm_camera_log_diag(0x1126u);
    }

    u32 group = selector >> 28;
    RAM_U32(0x7038cc68u) = selector;

    u32 handled;
    if (group == 1u) {
        handled = gm_camera_group1_selector_dispatch(selector, msg);
    } else if (group == 2u) {
        handled = gm5_camera_group2_dispatch(selector, msg);
    } else if (group == 3u) {
        handled = gm_ext_7bd6a425_group3_dispatch(selector, msg);
    } else if (group == 4u) {
        handled = gm_camera_group4_dispatch(selector, msg);
    } else {
        handled = 0u;
    }

    handled &= 0xffu;
    if (handled == 0u) {
        u32 src_queue = (u32)msg->src_queue;
        handled = src_queue;
        if (src_queue == 8u) {
            handled = gm_camera_post_event((s16)msg->src_queue, 0x26u,
                                           (gm_cam_mbx_msg_t *)PTR32(0x7038cc6cu),
                                           0x1au, msg->event_id, 1u, 0u);
        }
    }
    return handled;
}


/* ==========================================================================
 * SECTION 6: Camera Event Mappers (GM5 / GM1S / GM1)
 * ========================================================================== */

/* Map an incoming camera mailbox message (flags, src_task, event_id) to a
 * tagged internal group/selector code ((group << 28) | selector) on GM5.
 * For flags == 0 and src_task == 8, probes a 128-slot open-addressed ROM hash
 * table at 0x7be2c090..0x7be2c48f keyed by (event_id - 0x1a200). */
/* @refactored GM5:0x7bd699b7 */
u32 gm5_camera_event_mapper(const gm_cam_mbx_msg_t *msg)
{
    u32 flags = msg->flags;
    u16 src_task = msg->src_task;
    u32 event_id = msg->event_id;

    if (flags == 1u) {
        if (src_task == 0x23u) {
            switch (event_id) {
            case 0x23051u: return 0x30000086u;
            case 0x23054u: return 0x30000088u;
            case 0x23055u: return 0x30000087u;
            case 0x23056u: return 0x30000089u;
            default:       return 0u;
            }
        }
        if (src_task != 0x1eu || event_id < 0x1e001u) {
            return 0u;
        }
        switch (event_id) {
        case 0x1e001u: return 0x20000034u;
        case 0x1e002u: return 0x20000035u;
        case 0x1e003u: return 0x20000036u;
        case 0x1e006u: return 0x20000033u;
        case 0x1e007u: return 0x30000082u;
        case 0x1e008u: return 0x30000081u;
        case 0x1e009u: return 0x30000083u;
        case 0x1e00au: return 0x20000037u;
        case 0x1e00bu: return 0x20000038u;
        case 0x1e011u: return 0x40000097u;
        case 0x1e012u: return 0x40000098u;
        case 0x1e013u: return 0x40000099u;
        case 0x1e016u: return 0x4000009au;
        case 0x1e025u: return 0x4000009cu;
        case 0x1e029u: return 0x4000009eu;
        case 0x1e02au: return 0x400000a0u;
        case 0x1e032u: return 0x30000084u;
        case 0x1e033u: return 0x30000085u;
        case 0x1e03du: return 0x20000039u;
        default:       return 0u;
        }
    }

    if (flags == 2u) {
        if (src_task != 0x1eu) {
            return 0u;
        }
        switch (event_id) {
        case 0x1e006u: return 0x20000033u;
        case 0x1e007u: return 0x30000082u;
        case 0x1e008u: return 0x30000081u;
        default:       return 0u;
        }
    }

    if (flags != 0u) {
        return 0u;
    }

    if (src_task == 8u) {
        if (event_id < 0x1a201u || event_id > 0x1a314u) {
            return 0u;
        }
        u32 key = event_id - 0x1a200u;
        const gm_cam_event_hash_entry_t *table =
            (const gm_cam_event_hash_entry_t *)PTR32(0x7be2c090u);
        u32 slot_idx = key & 0x7fu;

        for (;;) {
            u32 entry_key = table[slot_idx].key_offset;
            if (entry_key == key) {
                switch (table[slot_idx].target_pc) {
                case 0x7bd69a50u: return 0x2000001au;
                case 0x7bd69a59u: return 0x2000001bu;
                case 0x7bd69a62u: return 0x2000001cu;
                case 0x7bd69a6bu: return 0x2000001du;
                case 0x7bd69a74u: return 0x3000004au;
                case 0x7bd69a7du: return 0x3000004bu;
                case 0x7bd69a86u: return 0x3000004cu;
                case 0x7bd69a8fu: return 0x3000004du;
                case 0x7bd69a98u: return 0x3000004eu;
                case 0x7bd69aa1u: return 0x3000004fu;
                case 0x7bd69aaau: return 0x30000050u;
                case 0x7bd69ab3u: return 0x40000092u;
                case 0x7bd69abcu: return 0x40000093u;
                case 0x7bd69ac5u: return 0x40000094u;
                case 0x7bd69aceu: return 0x40000095u;
                case 0x7bd69ad7u: return 0x4000009bu;
                case 0x7bd69ae0u: return 0x4000009du;
                case 0x7bd69ae9u: return 0x4000009fu;
                case 0x7bd69af2u: return 0x30000051u;
                case 0x7bd69afbu: return 0x30000052u;
                case 0x7bd69b04u: return 0x30000053u;
                case 0x7bd69b0du: return 0x3000003fu;
                case 0x7bd69b16u: return 0x30000040u;
                case 0x7bd69b1fu: return 0x30000041u;
                case 0x7bd69b28u: return 0x30000042u;
                case 0x7bd69b31u: return 0x30000043u;
                case 0x7bd69b3au: return 0x2000001eu;
                case 0x7bd69b43u: return 0x2000001fu;
                case 0x7bd69b4cu: return 0x20000020u;
                case 0x7bd69b55u: return 0x20000021u;
                case 0x7bd69b5eu: return 0x20000022u;
                case 0x7bd69b67u: return 0x20000023u;
                case 0x7bd69b70u: return 0x20000024u;
                case 0x7bd69b79u: return 0x20000025u;
                case 0x7bd69b82u: return 0x20000026u;
                case 0x7bd69b8bu: return 0x20000027u;
                case 0x7bd69b94u: return 0x20000028u;
                case 0x7bd69b9du: return 0x10000001u;
                case 0x7bd69ba6u: return 0x10000002u;
                case 0x7bd69bafu: return 0x10000003u;
                case 0x7bd69bb8u: return 0x10000004u;
                case 0x7bd69bc1u: return 0x10000005u;
                case 0x7bd69bcau: return 0x10000006u;
                case 0x7bd69bd3u: return 0x10000007u;
                case 0x7bd69bdcu: return 0x10000008u;
                case 0x7bd69be5u: return 0x10000009u;
                case 0x7bd69beeu: return 0x1000000au;
                case 0x7bd69bf7u: return 0x1000000bu;
                case 0x7bd69c00u: return 0x1000000cu;
                case 0x7bd69c09u: return 0x1000000du;
                case 0x7bd69c12u: return 0x1000000eu;
                case 0x7bd69c1bu: return 0x1000000fu;
                case 0x7bd69c24u: return 0x10000010u;
                case 0x7bd69c2du: return 0x20000029u;
                case 0x7bd69c36u: return 0x2000002au;
                case 0x7bd69c3fu: return 0x2000002bu;
                case 0x7bd69c48u: return 0x2000002cu;
                case 0x7bd69c51u: return 0x2000002du;
                case 0x7bd69c5au: return 0x30000044u;
                case 0x7bd69c63u: return 0x30000045u;
                case 0x7bd69c6cu: return 0x30000046u;
                case 0x7bd69c75u: return 0x30000047u;
                case 0x7bd69c7eu: return 0x20000048u;
                case 0x7bd69c87u: return 0x20000049u;
                default:          break;
                }
            }
            if (entry_key == 0u) {
                break;
            }
            slot_idx = (slot_idx + 1u) & 0x7fu;
        }
        return 0u;
    }

    if (src_task == 0x2001u) {
        if (event_id < 0x1a101u) {
            return 0u;
        }
        switch (event_id) {
        case 0x1a101u: return 0x2100002eu;
        case 0x1a102u: return 0x2100002fu;
        case 0x1a103u: return 0x21000030u;
        case 0x1a104u: return 0x21000031u;
        case 0x1a105u: return 0x11000014u;
        case 0x1a106u: return 0x11000015u;
        case 0x1a107u: return 0x30000057u;
        case 0x1a108u: return 0x31000058u;
        case 0x1a109u: return 0x30000059u;
        case 0x1a10au: return 0x3100005au;
        case 0x1a10bu: return 0x3100005bu;
        case 0x1a10cu: return 0x3100005cu;
        case 0x1a10du: return 0x3100005du;
        case 0x1a10eu: return 0x3100005eu;
        case 0x1a10fu: return 0x3100005fu;
        case 0x1a110u: return 0x31000060u;
        case 0x1a111u: return 0x31000061u;
        case 0x1a112u: return 0x31000062u;
        case 0x1a118u: return 0x3000006au;
        case 0x1a119u: return 0x30000063u;
        case 0x1a11au: return 0x30000065u;
        case 0x1a11bu: return 0x30000069u;
        case 0x1a11cu: return 0x30000076u;
        case 0x1a11du: return 0x30000066u;
        case 0x1a11eu: return 0x30000067u;
        case 0x1a11fu: return 0x30000068u;
        case 0x1a120u: return 0x10000016u;
        case 0x1a121u: return 0x10000017u;
        case 0x1a122u: return 0x10000018u;
        case 0x1a123u: return 0x10000019u;
        case 0x1a124u: return 0x30000054u;
        case 0x1a125u: return 0x30000055u;
        case 0x1a126u: return 0x30000056u;
        case 0x1a127u: return 0x30000064u;
        case 0x1a129u: return 0x30000078u;
        case 0x1a12au: return 0x30000079u;
        case 0x1a12bu: return 0x3000007au;
        case 0x1a12cu: return 0x3000007bu;
        case 0x1a12du: return 0x3000007cu;
        case 0x1a131u: return 0x3000008bu;
        case 0x1a132u: return 0x3000008cu;
        case 0x1a133u: return 0x3000008du;
        case 0x1a134u: return 0x3000008eu;
        case 0x1a138u: return 0x3000008au;
        case 0x1a13au: return 0x30000077u;
        default:       return 0u;
        }
    }

    if (src_task == 0x2002u) {
        if (event_id == 0x1a410u) {
            return 0x2000003au;
        }
        if (event_id == 0x1a411u) {
            return 0x2000003bu;
        }
        return 0u;
    }

    if (src_task == 0x1eu) {
        if (event_id < 0x1a401u) {
            return 0u;
        }
        switch (event_id) {
        case 0x1a401u: return 0x3000006bu;
        case 0x1a402u: return 0x3000006cu;
        case 0x1a404u: return 0x3000006du;
        case 0x1a405u: return 0x3000006eu;
        case 0x1a406u: return 0x3000006fu;
        case 0x1a407u: return 0x30000070u;
        case 0x1a408u: return 0x30000071u;
        case 0x1a409u: return 0x20000032u;
        case 0x1a40bu: return 0x30000072u;
        case 0x1a40fu: return 0x30000073u;
        case 0x1a412u: return 0x30000074u;
        case 0x1a414u: return 0x3000007du;
        case 0x1a415u: return 0x3000007eu;
        case 0x1a416u: return 0x3000007fu;
        case 0x1a417u: return 0x30000080u;
        default:       return 0u;
        }
    }

    if (src_task == 0x23u) {
        return (event_id == 0x1a403u) ? 0x30000075u : 0u;
    }
    if (src_task == 9u) {
        return (event_id == 0x1a40cu) ? 0x10000011u : 0u;
    }
    if (src_task == 0x14u) {
        if (event_id == 0x1a40du) {
            return 0x10000012u;
        }
        if (event_id == 0x1a40eu) {
            return 0x10000013u;
        }
        return 0u;
    }
    if (src_task == 0x3bu) {
        if (event_id == 0x1a418u) {
            return 0x2000003cu;
        }
        if (event_id == 0x1a419u) {
            return 0x2000003du;
        }
        if (event_id == 0x1a41au) {
            return 0x2000003eu;
        }
    }
    return 0u;
}

/* Map an incoming camera mailbox message to a tagged group/selector code on GM1S.
 * For flags == 0 and src_task == 8, probes a 64-slot open-addressed ROM hash
 * table at 0x7be22324..0x7be22523 keyed by (event_id - 0x1a200). */
/* @refactored GM1S:0x7bd6834c */
u32 gm1s_camera_event_mapper(const gm_cam_mbx_msg_t *msg)
{
    u32 flags = msg->flags;
    u16 src_task = msg->src_task;
    u32 event_id = msg->event_id;

    if (flags == 1u) {
        if (src_task == 0x23u) {
            switch (event_id) {
            case 0x23051u: return 0x30000085u;
            case 0x23054u: return 0x30000087u;
            case 0x23055u: return 0x30000086u;
            case 0x23056u: return 0x30000088u;
            default:       return 0u;
            }
        }
        if (src_task != 0x1eu || event_id < 0x1e001u) {
            return 0u;
        }
        switch (event_id) {
        case 0x1e001u: return 0x20000034u;
        case 0x1e002u: return 0x20000035u;
        case 0x1e003u: return 0x20000036u;
        case 0x1e006u: return 0x20000033u;
        case 0x1e007u: return 0x30000081u;
        case 0x1e008u: return 0x30000080u;
        case 0x1e009u: return 0x30000082u;
        case 0x1e00au: return 0x20000037u;
        case 0x1e00bu: return 0x20000038u;
        case 0x1e011u: return 0x40000096u;
        case 0x1e012u: return 0x40000097u;
        case 0x1e013u: return 0x40000098u;
        case 0x1e016u: return 0x40000099u;
        case 0x1e025u: return 0x4000009bu;
        case 0x1e029u: return 0x4000009du;
        case 0x1e02au: return 0x4000009fu;
        case 0x1e032u: return 0x30000083u;
        case 0x1e033u: return 0x30000084u;
        case 0x1e03du: return 0x20000039u;
        default:       return 0u;
        }
    }

    if (flags == 2u) {
        if (src_task != 0x1eu) {
            return 0u;
        }
        switch (event_id) {
        case 0x1e006u: return 0x20000033u;
        case 0x1e007u: return 0x30000081u;
        case 0x1e008u: return 0x30000080u;
        default:       return 0u;
        }
    }

    if (flags != 0u) {
        return 0u;
    }

    if (src_task == 8u) {
        if (event_id < 0x1a201u || event_id > 0x1a314u) {
            return 0u;
        }
        u32 key = event_id - 0x1a200u;
        const gm_cam_event_hash_entry_t *table =
            (const gm_cam_event_hash_entry_t *)PTR32(0x7be22324u);
        u32 slot_idx = key & 0x3fu;

        for (;;) {
            u32 entry_key = table[slot_idx].key_offset;
            if (entry_key == key) {
                switch (table[slot_idx].target_pc) {
                case 0x7bd683e5u: return 0x2000001au;
                case 0x7bd683eeu: return 0x2000001bu;
                case 0x7bd683f7u: return 0x2000001cu;
                case 0x7bd68400u: return 0x2000001du;
                case 0x7bd68409u: return 0x3000004au;
                case 0x7bd68412u: return 0x3000004bu;
                case 0x7bd6841bu: return 0x3000004cu;
                case 0x7bd68424u: return 0x3000004du;
                case 0x7bd6842du: return 0x3000004eu;
                case 0x7bd68436u: return 0x3000004fu;
                case 0x7bd6843fu: return 0x30000050u;
                case 0x7bd68448u: return 0x40000091u;
                case 0x7bd68451u: return 0x40000092u;
                case 0x7bd6845au: return 0x40000093u;
                case 0x7bd68463u: return 0x40000094u;
                case 0x7bd6846cu: return 0x4000009au;
                case 0x7bd68475u: return 0x4000009cu;
                case 0x7bd6847eu: return 0x4000009eu;
                case 0x7bd68487u: return 0x30000051u;
                case 0x7bd68490u: return 0x30000052u;
                case 0x7bd68499u: return 0x3000003fu;
                case 0x7bd684a2u: return 0x30000040u;
                case 0x7bd684abu: return 0x30000041u;
                case 0x7bd684b4u: return 0x30000042u;
                case 0x7bd684bdu: return 0x30000043u;
                case 0x7bd684c6u: return 0x2000001eu;
                case 0x7bd684cfu: return 0x2000001fu;
                case 0x7bd684d8u: return 0x20000020u;
                case 0x7bd684e1u: return 0x20000021u;
                case 0x7bd684eau: return 0x20000022u;
                case 0x7bd684f3u: return 0x20000023u;
                case 0x7bd684fcu: return 0x20000024u;
                case 0x7bd68505u: return 0x20000025u;
                case 0x7bd6850eu: return 0x20000026u;
                case 0x7bd68517u: return 0x20000027u;
                case 0x7bd68520u: return 0x20000028u;
                case 0x7bd68529u: return 0x10000001u;
                case 0x7bd68532u: return 0x10000002u;
                case 0x7bd6853bu: return 0x10000003u;
                case 0x7bd68544u: return 0x10000004u;
                case 0x7bd6854du: return 0x10000005u;
                case 0x7bd68556u: return 0x10000006u;
                case 0x7bd6855fu: return 0x10000007u;
                case 0x7bd68568u: return 0x10000008u;
                case 0x7bd68571u: return 0x10000009u;
                case 0x7bd6857au: return 0x1000000au;
                case 0x7bd68583u: return 0x1000000bu;
                case 0x7bd6858cu: return 0x1000000cu;
                case 0x7bd68595u: return 0x1000000du;
                case 0x7bd6859eu: return 0x1000000eu;
                case 0x7bd685a7u: return 0x1000000fu;
                case 0x7bd685b0u: return 0x10000010u;
                case 0x7bd685b9u: return 0x20000029u;
                case 0x7bd685c2u: return 0x2000002au;
                case 0x7bd685cbu: return 0x2000002bu;
                case 0x7bd685d4u: return 0x2000002cu;
                case 0x7bd685ddu: return 0x2000002du;
                case 0x7bd685e6u: return 0x30000044u;
                case 0x7bd685efu: return 0x30000045u;
                case 0x7bd685f8u: return 0x30000046u;
                case 0x7bd68601u: return 0x30000047u;
                case 0x7bd6860au: return 0x20000048u;
                case 0x7bd68613u: return 0x20000049u;
                default:          break;
                }
            }
            if (entry_key == 0u) {
                break;
            }
            slot_idx = (slot_idx + 1u) & 0x3fu;
        }
        return 0u;
    }

    if (src_task == 0x2001u) {
        if (event_id < 0x1a101u) {
            return 0u;
        }
        switch (event_id) {
        case 0x1a101u: return 0x2100002eu;
        case 0x1a102u: return 0x2100002fu;
        case 0x1a103u: return 0x21000030u;
        case 0x1a104u: return 0x21000031u;
        case 0x1a105u: return 0x11000014u;
        case 0x1a106u: return 0x11000015u;
        case 0x1a107u: return 0x30000056u;
        case 0x1a108u: return 0x31000057u;
        case 0x1a109u: return 0x30000058u;
        case 0x1a10au: return 0x31000059u;
        case 0x1a10bu: return 0x3100005au;
        case 0x1a10cu: return 0x3100005bu;
        case 0x1a10du: return 0x3100005cu;
        case 0x1a10eu: return 0x3100005du;
        case 0x1a10fu: return 0x3100005eu;
        case 0x1a110u: return 0x3100005fu;
        case 0x1a111u: return 0x31000060u;
        case 0x1a112u: return 0x31000061u;
        case 0x1a118u: return 0x30000069u;
        case 0x1a119u: return 0x30000062u;
        case 0x1a11au: return 0x30000064u;
        case 0x1a11bu: return 0x30000068u;
        case 0x1a11cu: return 0x30000075u;
        case 0x1a11du: return 0x30000065u;
        case 0x1a11eu: return 0x30000066u;
        case 0x1a11fu: return 0x30000067u;
        case 0x1a120u: return 0x10000016u;
        case 0x1a121u: return 0x10000017u;
        case 0x1a122u: return 0x10000018u;
        case 0x1a123u: return 0x10000019u;
        case 0x1a124u: return 0x30000053u;
        case 0x1a125u: return 0x30000054u;
        case 0x1a126u: return 0x30000055u;
        case 0x1a127u: return 0x30000063u;
        case 0x1a129u: return 0x30000077u;
        case 0x1a12au: return 0x30000078u;
        case 0x1a12bu: return 0x30000079u;
        case 0x1a12cu: return 0x3000007au;
        case 0x1a12du: return 0x3000007bu;
        case 0x1a131u: return 0x3000008au;
        case 0x1a132u: return 0x3000008bu;
        case 0x1a133u: return 0x3000008cu;
        case 0x1a134u: return 0x3000008du;
        case 0x1a138u: return 0x30000089u;
        case 0x1a13au: return 0x30000076u;
        default:       return 0u;
        }
    }

    if (src_task == 0x2002u) {
        if (event_id == 0x1a410u) {
            return 0x2000003au;
        }
        if (event_id == 0x1a411u) {
            return 0x2000003bu;
        }
        return 0u;
    }

    if (src_task == 0x1eu) {
        if (event_id < 0x1a401u) {
            return 0u;
        }
        switch (event_id) {
        case 0x1a401u: return 0x3000006au;
        case 0x1a402u: return 0x3000006bu;
        case 0x1a404u: return 0x3000006cu;
        case 0x1a405u: return 0x3000006du;
        case 0x1a406u: return 0x3000006eu;
        case 0x1a407u: return 0x3000006fu;
        case 0x1a408u: return 0x30000070u;
        case 0x1a409u: return 0x20000032u;
        case 0x1a40bu: return 0x30000071u;
        case 0x1a40fu: return 0x30000072u;
        case 0x1a412u: return 0x30000073u;
        case 0x1a414u: return 0x3000007cu;
        case 0x1a415u: return 0x3000007du;
        case 0x1a416u: return 0x3000007eu;
        case 0x1a417u: return 0x3000007fu;
        default:       return 0u;
        }
    }

    if (src_task == 0x23u) {
        return (event_id == 0x1a403u) ? 0x30000074u : 0u;
    }
    if (src_task == 9u) {
        return (event_id == 0x1a40cu) ? 0x10000011u : 0u;
    }
    if (src_task == 0x14u) {
        if (event_id == 0x1a40du) {
            return 0x10000012u;
        }
        if (event_id == 0x1a40eu) {
            return 0x10000013u;
        }
        return 0u;
    }
    if (src_task == 0x3bu) {
        if (event_id == 0x1a418u) {
            return 0x2000003cu;
        }
        if (event_id == 0x1a419u) {
            return 0x2000003du;
        }
        if (event_id == 0x1a41au) {
            return 0x2000003eu;
        }
    }
    return 0u;
}

/* Map an incoming camera mailbox message to a tagged group/selector code on GM1.
 * Uses GM1's shifted sender IDs (9, 10, 0x15, 0x1f, 0x24, 0x47, 0x2001/0x2002)
 * and 0x1bxxx event namespace; for flags == 0 and src_task == 9, probes a
 * 64-slot open-addressed ROM hash table at 0x7be1e588..0x7be1e787. */
/* @refactored GM1:0x7bd64a88 */
u32 gm1_camera_event_mapper(const gm_cam_mbx_msg_t *msg)
{
    u32 flags = msg->flags;
    u16 src_task = msg->src_task;
    u32 event_id = msg->event_id;

    if (flags == 1u) {
        if (src_task == 0x24u) {
            switch (event_id) {
            case 0x24051u: return 0x30000080u;
            case 0x24054u: return 0x30000082u;
            case 0x24055u: return 0x30000081u;
            case 0x24056u: return 0x30000083u;
            default:       return 0u;
            }
        }
        if (src_task != 0x1fu || event_id < 0x1f001u) {
            return 0u;
        }
        switch (event_id) {
        case 0x1f001u: return 0x20000035u;
        case 0x1f002u: return 0x20000036u;
        case 0x1f003u: return 0x20000037u;
        case 0x1f006u: return 0x20000034u;
        case 0x1f007u: return 0x3000007cu;
        case 0x1f009u: return 0x3000007du;
        case 0x1f00au: return 0x20000038u;
        case 0x1f00bu: return 0x20000039u;
        case 0x1f011u: return 0x4000008eu;
        case 0x1f012u: return 0x4000008fu;
        case 0x1f013u: return 0x40000090u;
        case 0x1f016u: return 0x40000091u;
        case 0x1f025u: return 0x40000093u;
        case 0x1f029u: return 0x40000095u;
        case 0x1f02au: return 0x40000097u;
        case 0x1f032u: return 0x3000007eu;
        case 0x1f033u: return 0x3000007fu;
        case 0x1f03du: return 0x2000003au;
        default:       return 0u;
        }
    }

    if (flags == 2u) {
        if (src_task != 0x1fu) {
            return 0u;
        }
        if (event_id == 0x1f007u) {
            return 0x3000007cu;
        }
        if (event_id == 0x1f006u) {
            return 0x20000034u;
        }
        return 0u;
    }

    if (flags != 0u) {
        return 0u;
    }

    if (src_task == 9u) {
        if (event_id < 0x1b201u || event_id > 0x1b314u) {
            return 0u;
        }
        u32 key = event_id - 0x1b200u;
        const gm_cam_event_hash_entry_t *table =
            (const gm_cam_event_hash_entry_t *)PTR32(0x7be1e588u);
        u32 slot_idx = key & 0x3fu;

        for (;;) {
            u32 entry_key = table[slot_idx].key_offset;
            if (entry_key == key) {
                switch (table[slot_idx].target_pc) {
                case 0x7bd64b21u: return 0x2000001bu;
                case 0x7bd64b2au: return 0x2000001cu;
                case 0x7bd64b33u: return 0x2000001du;
                case 0x7bd64b3cu: return 0x2000001eu;
                case 0x7bd64b45u: return 0x30000049u;
                case 0x7bd64b4eu: return 0x3000004au;
                case 0x7bd64b57u: return 0x3000004bu;
                case 0x7bd64b60u: return 0x3000004cu;
                case 0x7bd64b69u: return 0x3000004du;
                case 0x7bd64b72u: return 0x3000004eu;
                case 0x7bd64b7bu: return 0x3000004fu;
                case 0x7bd64b84u: return 0x40000089u;
                case 0x7bd64b8du: return 0x4000008au;
                case 0x7bd64b96u: return 0x4000008bu;
                case 0x7bd64b9fu: return 0x4000008cu;
                case 0x7bd64ba8u: return 0x40000092u;
                case 0x7bd64bb1u: return 0x40000094u;
                case 0x7bd64bbau: return 0x40000096u;
                case 0x7bd64bc3u: return 0x30000050u;
                case 0x7bd64bccu: return 0x30000051u;
                case 0x7bd64bd5u: return 0x30000040u;
                case 0x7bd64bdeu: return 0x30000041u;
                case 0x7bd64be7u: return 0x30000042u;
                case 0x7bd64bf0u: return 0x30000043u;
                case 0x7bd64bf9u: return 0x30000044u;
                case 0x7bd64c02u: return 0x2000001fu;
                case 0x7bd64c0bu: return 0x20000020u;
                case 0x7bd64c14u: return 0x20000021u;
                case 0x7bd64c1du: return 0x20000022u;
                case 0x7bd64c26u: return 0x20000023u;
                case 0x7bd64c2fu: return 0x20000024u;
                case 0x7bd64c38u: return 0x20000025u;
                case 0x7bd64c41u: return 0x20000026u;
                case 0x7bd64c4au: return 0x20000027u;
                case 0x7bd64c53u: return 0x20000028u;
                case 0x7bd64c5cu: return 0x20000029u;
                case 0x7bd64c65u: return 0x10000001u;
                case 0x7bd64c6eu: return 0x10000002u;
                case 0x7bd64c77u: return 0x10000003u;
                case 0x7bd64c80u: return 0x10000004u;
                case 0x7bd64c89u: return 0x10000005u;
                case 0x7bd64c92u: return 0x10000006u;
                case 0x7bd64c9bu: return 0x10000007u;
                case 0x7bd64ca4u: return 0x10000008u;
                case 0x7bd64cadu: return 0x10000009u;
                case 0x7bd64cb6u: return 0x1000000au;
                case 0x7bd64cbfu: return 0x1000000bu;
                case 0x7bd64cc8u: return 0x1000000cu;
                case 0x7bd64cd1u: return 0x1000000du;
                case 0x7bd64cdau: return 0x1000000eu;
                case 0x7bd64ce3u: return 0x1000000fu;
                case 0x7bd64cecu: return 0x10000010u;
                case 0x7bd64cf5u: return 0x2000002au;
                case 0x7bd64cfeu: return 0x2000002bu;
                case 0x7bd64d07u: return 0x2000002cu;
                case 0x7bd64d10u: return 0x2000002du;
                case 0x7bd64d19u: return 0x2000002eu;
                case 0x7bd64d22u: return 0x30000045u;
                case 0x7bd64d2bu: return 0x30000046u;
                case 0x7bd64d34u: return 0x30000047u;
                case 0x7bd64d3du: return 0x30000048u;
                default:          break;
                }
            }
            if (entry_key == 0u) {
                break;
            }
            slot_idx = (slot_idx + 1u) & 0x3fu;
        }
        return 0u;
    }

    if (src_task == 0x2001u) {
        if (event_id < 0x1b101u) {
            return 0u;
        }
        switch (event_id) {
        case 0x1b101u: return 0x2100002fu;
        case 0x1b102u: return 0x21000030u;
        case 0x1b103u: return 0x21000031u;
        case 0x1b104u: return 0x21000032u;
        case 0x1b106u: return 0x30000055u;
        case 0x1b107u: return 0x31000056u;
        case 0x1b108u: return 0x31000057u;
        case 0x1b109u: return 0x31000058u;
        case 0x1b110u: return 0x31000059u;
        case 0x1b114u: return 0x3100005au;
        case 0x1b115u: return 0x3100005bu;
        case 0x1b119u: return 0x3100005cu;
        case 0x1b11au: return 0x3100005du;
        case 0x1b11bu: return 0x3100005eu;
        case 0x1b11fu: return 0x11000014u;
        case 0x1b120u: return 0x11000015u;
        case 0x1b121u: return 0x30000066u;
        case 0x1b122u: return 0x3000005fu;
        case 0x1b123u: return 0x30000061u;
        case 0x1b124u: return 0x30000065u;
        case 0x1b125u: return 0x30000072u;
        case 0x1b126u: return 0x30000062u;
        case 0x1b127u: return 0x30000063u;
        case 0x1b128u: return 0x30000064u;
        case 0x1b129u: return 0x10000016u;
        case 0x1b12au: return 0x10000017u;
        case 0x1b12bu: return 0x10000018u;
        case 0x1b12cu: return 0x10000019u;
        case 0x1b12du: return 0x1000001au;
        case 0x1b12eu: return 0x30000052u;
        case 0x1b12fu: return 0x30000053u;
        case 0x1b130u: return 0x30000054u;
        case 0x1b131u: return 0x30000060u;
        case 0x1b132u: return 0x30000073u;
        case 0x1b133u: return 0x30000074u;
        case 0x1b134u: return 0x30000075u;
        case 0x1b135u: return 0x30000076u;
        case 0x1b136u: return 0x30000077u;
        case 0x1b13au: return 0x30000085u;
        case 0x1b13bu: return 0x30000086u;
        case 0x1b13cu: return 0x30000087u;
        case 0x1b13du: return 0x30000088u;
        case 0x1b13eu: return 0x30000084u;
        default:       return 0u;
        }
    }

    if (src_task == 0x2002u) {
        if (event_id == 0x1b410u) {
            return 0x2000003bu;
        }
        if (event_id == 0x1b411u) {
            return 0x2000003cu;
        }
        return 0u;
    }

    if (src_task == 0x1fu) {
        if (event_id < 0x1b401u) {
            return 0u;
        }
        switch (event_id) {
        case 0x1b401u: return 0x30000067u;
        case 0x1b402u: return 0x30000068u;
        case 0x1b404u: return 0x30000069u;
        case 0x1b405u: return 0x3000006au;
        case 0x1b406u: return 0x3000006bu;
        case 0x1b407u: return 0x3000006cu;
        case 0x1b408u: return 0x3000006du;
        case 0x1b409u: return 0x20000033u;
        case 0x1b40bu: return 0x3000006eu;
        case 0x1b40fu: return 0x3000006fu;
        case 0x1b412u: return 0x30000070u;
        case 0x1b414u: return 0x30000078u;
        case 0x1b415u: return 0x30000079u;
        case 0x1b416u: return 0x3000007au;
        case 0x1b417u: return 0x3000007bu;
        default:       return 0u;
        }
    }

    if (src_task == 0x24u) {
        return (event_id == 0x1b403u) ? 0x30000071u : 0u;
    }
    if (src_task == 10u) {
        return (event_id == 0x1b40cu) ? 0x10000011u : 0u;
    }
    if (src_task == 0x15u) {
        if (event_id == 0x1b40du) {
            return 0x10000012u;
        }
        if (event_id == 0x1b40eu) {
            return 0x10000013u;
        }
        return 0u;
    }
    if (src_task == 0x47u) {
        if (event_id == 0x1b418u) {
            return 0x2000003du;
        }
        if (event_id == 0x1b419u) {
            return 0x2000003eu;
        }
        if (event_id == 0x1b41au) {
            return 0x2000003fu;
        }
    }
    return 0u;
}

/* ==========================================================================
 * SECTION 7: Camera Consumer Task Initialization & Queue Receiver Loop
 * ========================================================================== */

/* Zero-initialize the camera consumer task state workspace, reset the two
 * active-slot sentinels to -1, and run the 7 subsystem initialization hooks.
 * Model deltas:
 *   GM5:  base=0x70685378, len=0xb20, sentinels=0x70685e88/5e90,
 *         memset=0x7bc79020, subinits=7bd0966c/7bd5266d/7bd9c074/7bd05daf/7bd6d297/7bd64278/7bd16faa
 *   GM1S: base=0x70671590, len=0xb20, sentinels=0x706720a0/20a8,
 *         memset=0x7bc78961, subinits=7bd08902/7bd51239/7bd92511/7bd0519c/7bd6bbc1/7bd62caf/7bd161dc
 *   GM1:  base=0x705780d4, len=0xa44, sentinels=0x70578b08/8b10,
 *         memset=0x7bc781f2, subinits=7bd042be/7bd4df07/7bd8d22e/7bd0036b/7bd67fac/7bd5f633/7bd1732b */
/* @refactored GM5:0x7bd69959 GM1S:0x7bd682ee GM1:0x7bd64a2a */
u32 gm_camera_task_init(void)
{
    gm_ext_7bc79020_memset(PTR32(0x70685378u), 0u, 0xb20u);
    RAM_U32(0x70685e88u) = 0xffffffffu;
    RAM_U32(0x70685e90u) = 0xffffffffu;

    u32 status = gm_ext_7bd0966c_cam_subinit_0(0xffffffffu);
    status = gm_ext_7bd5266d_cam_subinit_1(status);
    status = gm_ext_7bd9c074_cam_subinit_2(status);
    status = gm_ext_7bd05daf_cam_subinit_3(status);
    status = gm_ext_7bd6d297_cam_subinit_4(status);
    status = gm_ext_7bd64278_cam_subinit_5(status);
    return gm_ext_7bd16faa_cam_subinit_6(status);
}

/* Main RTOS consumer task loop for the camera event mailbox queue: initializes
 * task state, blocks indefinitely on queue receive, maps each incoming envelope
 * into a group/selector tag, caches it at rx_msg + 0x10, and dispatches it.
 * Model deltas:
 *   GM5:  queue=0x26, rx_buf=0x70685378, mapped_slot=0x70685388,
 *         recv=0x7bc88749, mapper=gm5_camera_event_mapper
 *   GM1S: queue=0x26, rx_buf=0x70671590, mapped_slot=0x706715a0,
 *         recv=0x7bc8809c, mapper=gm1s_camera_event_mapper
 *   GM1:  queue=0x27, rx_buf=0x705780d4, mapped_slot=0x705780e4,
 *         recv=0x7bc8733f, mapper=gm1_camera_event_mapper */
/* @refactored GM5:0x7bd69922 GM1S:0x7bd682b7 GM1:0x7bd649d7 */
void gm_camera_queue_receiver_task(void)
{
    gm_cam_mbx_msg_t *rx_msg = (gm_cam_mbx_msg_t *)PTR32(0x70685378u);

    gm_camera_task_init();

    for (;;) {
        while (gm_ext_7bc88749_queue_recv(0x26u, 0xffffffffu, rx_msg) != 0u) {
        }
        u32 mapped_event = gm5_camera_event_mapper(rx_msg);
        RAM_U32(0x70685388u) = mapped_event;
        gm_camera_group_dispatcher(mapped_event, rx_msg);
    }
}

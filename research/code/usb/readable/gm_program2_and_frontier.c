/* Readable C11 refactoring of Panasonic Lumix GM5 / GM1S / GM1 USB firmware:
 * Program-2 calibration/adjustment state machine, lens capture & sensor crop
 * helpers, dual-core MN103/uITRON RTOS primitives, timer & Class-3 reply
 * dispatchers, and standard C memory/string helpers.
 *
 * Cluster: gm_program2_and_frontier (61 body groups, 106 model entries)
 * Primary reference addresses are GM5 (except GM1-only variants), with GM1S
 * and GM1 counterpart addresses and behavioral differences noted in comments.
 *
 * Descriptive protocol/firmware documentation only; NOT rebuildable firmware.
 */

#include "lumix_usb_common.h"

/* ============================================================================
 * Shared local structures
 * ============================================================================ */

typedef struct {
    u16 width;
    u16 height;
} gm_dim16_t;

typedef struct {
    u16 x;
    u16 y;
    u16 width;
    u16 height;
} gm_rect16_t;

typedef struct {
    u32 flags;
    u16 scale;
    u16 pad06;
    u32 mode;
    u32 reserved0c;
    u32 dim_x;
    u32 dim_y;
} gm_sensor_window_req_t;

/* ============================================================================
 * External native firmware declarations
 * ============================================================================ */

/* Standard C / CPU helpers */
extern void gm_memcpy(u32 len, u32 dst_addr, u32 src_addr);               /* GM5 7bc78fe0 / GM1S 7bc78921 / GM1 7bc781b2 */
extern u32  gm_cpu_read_psw(void);                                        /* MN103 PSW status register read */
extern void gm_diag_log_error(u32 error_code);                            /* GM5 7bd6cd16 / GM1S 7bd6b640 / GM1 7bd67b42 */
extern void gm_pool3_post_event(u32 src_id, u32 dst_id, u32 pool_id,      /* GM5 7bc8866b / GM1S 7bc87fbe */
                                u32 sub_id, u32 event_id, u32 msg_addr,
                                u32 timeout);

/* Timer subsystem (GM5 / GM1S 28-byte record vs GM1 20-byte record) */
extern u32 *gm_timer_find_slot(u32 timer_id);                             /* GM5 7bd20a8d / GM1S 7bd1fa2d */
extern u32 *gm_timer_alloc_slot(u32 timer_id);                            /* GM5 7bd20a73 / GM1S 7bd1fa13 */
extern u32  gm_timer_reset_slot(u32 tick_ms, u32 mode, u32 *slot,         /* GM5 7bd208b9 / GM1S 7bd1f859 */
                                u32 ticks, u32 aux);
extern void gm_timer_arm_slot(u32 timer_id, u32 *slot, u32 callback,      /* GM5 7bd20b8c / GM1S 7bd1fb2c */
                              u32 ticks, u32 aux, u32 token);

extern u32 *gm1_timer_find_slot(u32 timer_id);                            /* GM1 7bd20006 */
extern u32 *gm1_timer_alloc_slot(u32 timer_id);                           /* GM1 7bd1ffec */
extern u32  gm1_timer_reset_slot(u32 tick_ms, u32 mode, u32 *slot);       /* GM1 7bd1fe79 */
extern void gm1_timer_arm_slot(u32 timer_id, u32 ticks, u32 *slot,        /* GM1 7bd2009c */
                               u32 callback, u32 token);

/* Class-3 reply event queue helpers */
extern u32  gm_rtos_check_task_context(u32 task_id);                      /* GM5 7be06602 / GM1S 7bdfca7a / GM1 7bdf6c07 */
extern u32  gm_rtos_send_queue_task(u32 queue_id, u32 msg_addr);          /* GM5 7be046bb / GM1S 7bdfab33 / GM1 7bdf4a42 */
extern u32  gm_rtos_send_queue_isr(u32 queue_id, u32 msg_addr);           /* GM5 7be02390 / GM1S 7bdf8808 / GM1 7bdf24e5 */
extern u32  gm1_irq_disable_save(void);                                   /* GM1 7bd4931f */
extern void gm1_irq_restore(u32 saved_psw);                               /* GM1 7bd4932b */

/* Lens timer / event registration helpers */
extern u32  gm_lens_read_tick_counter(void);                              /* GM5 7bd469e4 / GM1S 7bd455c2 / GM1 7bd4167d */
extern u32  gm_lens_event_is_active(u32 event_id);                        /* GM5 7bd4bff6 / GM1S 7bd4abd4 / GM1 7bd46972 */
extern u32  gm_lens_event_find_slot(u32 event_id);                        /* GM5 7bd4c032 / GM1S 7bd4ac10 / GM1 7bd469ae */

/* Sensor / optical crop & coordinate scaling helpers */
extern void gm_sensor_query_window_base(u32 divisor, u32 scale_raw,       /* GM5 7bd530c6 / GM1S 7bd51c92 / GM1 7bd4e933 */
                                        u32 param_a0, u32 *out_dim_x);
extern void gm_sensor_query_window_height(u32 scale, u32 *dim_x,          /* GM5 7bd53ac0 / GM1S 7bd5268c / GM1 7bd4f24b */
                                          u32 *out_dim_y);
extern void gm_sensor_build_window_desc(u32 flags, u32 dim_x,             /* GM5 7bd548cf / GM1S 7bd5349b / GM1 7bd4ffc9 */
                                        u8 *desc_buf, u32 dim_y);
extern u32  gm_sensor_apply_window_desc(u32 target_out, u8 *desc_buf,     /* GM5 7bd53d39 / GM1S 7bd52905 / GM1 7bd4f4b0 */
                                        gm_sensor_window_req_t *req);

extern void gm_sensor_get_frame_size(u32 mode, u32 scale_raw,             /* GM5 7bd52fdd / GM1S 7bd51ba9 / GM1 7bd4e86c */
                                     u32 *out_wh_pair, u32 out_pos);
extern void gm_sensor_get_offset_table(u32 mode16, u8 *table_buf);        /* GM5 7bd52fea / GM1S 7bd51bb6 / GM1 7bd4e879 */
extern void gm_sensor_eval_offset_xy(u32 scale, s32 *out_y,               /* GM5 7bd53c6c / GM1S 7bd52838 / GM1 7bd4f3e3 */
                                     u8 *table_buf, s32 *out_x);

extern void gm1_sensor_open_ctx(u32 mode, u32 flags, u32 *out_ctx,        /* GM1 7bd7b09d */
                                u32 aspect_param);
extern void gm1_sensor_open_ctx_mode2(u32 mode, u32 flags, u32 *out_ctx,  /* GM1 7bd7b0c0 */
                                      u32 aspect_param);
extern void gm1_sensor_query_base_dims(u32 mode, gm_dim16_t *out_dims);   /* GM1 7bd821e7 */
extern void gm1_sensor_prepare_profile(u8 *profile_buf, u32 ctx_obj,      /* GM1 7bd7b260 */
                                       gm_dim16_t *base_dims);
extern void gm1_sensor_project_rect(gm_dim16_t *base_dims,                /* GM1 7bd7b2cd */
                                    gm_rect16_t *out_rect, u32 ctx_obj,
                                    u8 *profile_buf, u32 target_wh);
extern void gm1_sensor_clip_rect(u8 *scratch_box, gm_rect16_t *dst_rect,  /* GM1 7bd4f880 */
                                 gm_rect16_t *src_rect, u8 *profile_buf);
extern void gm1_sensor_lookup_aspect(u32 aspect_code, u32 zoom_factor,    /* GM1 7bd4fc47 */
                                     u32 *out_table, u16 *ref_height);
extern u32  gm1_sensor_release_ctx(u32 last_val, u32 ctx_obj);            /* GM1 7bd7a376 */

/* Dual-core MN103 / uITRON RTOS internal helpers */
extern void gm_rtos_spinlock_hook(u32 lock_id, u32 psw, u32 lock_addr,    /* GM5 7bdffb26 / GM1S 7bdf5f53 / GM1 7bdefbb7 */
                                  u8 *nest_ptr);
extern u32  gm_rtos_spinlock_dispatch_inner(u32 req_id, u32 arg_a0);      /* GM5 7bdff721 / GM1S 7bdf5b4e / GM1 7bdef7b2 */
extern void gm_rtos_enter_critical(u32 mask, u32 flags);                  /* GM5 7be02f6f / GM1S 7bdf93e7 / GM1 7bdf30c4 */
extern void gm_rtos_leave_critical(u32 arg0);                             /* GM5 7be02fe6 / GM1S 7bdf945e / GM1 7bdf313b */
extern u32  gm_rtos_sched_wait_delay(u32 wait_reason, u32 tcb_addr,       /* GM5 7be048e5 / GM1S 7bdfad5d / GM1 7bdf4dc0 */
                                     u32 node_addr);
extern u32  gm_rtos_check_sem_access(u32 obj_id, u32 max_id,              /* GM5 7be01d94 / GM1S 7bdf820c */
                                     u32 cfg_ptr);
extern u32  gm_rtos_check_obj_access(u32 obj_id, u32 max_id,              /* GM5 7be01dd1 / GM1S 7bdf8249 / GM1 7bdf1f26 */
                                     u32 cfg_ptr);
extern void gm_rtos_report_ctx_error(u32 err_code);                       /* GM5 7be01e34 / GM1S 7bdf82ac / GM1 7bdf1f89 */
extern u32  gm_rtos_wake_waiter(u32 status, u32 waiter_tcb,               /* GM5 7be0500c / GM1S 7bdfb484 / GM1 7bdf5470 */
                                u32 wait_queue_addr);
extern void gm_rtos_block_current(u32 wait_attr, u32 queue_head_addr,     /* GM5 7be04fb7 / GM1S 7bdfb42f / GM1 7bdf541b */
                                  u32 tcb_addr, u32 obj_addr);

/* Program-2 calibration/adjustment helpers (GM5 / GM1S) */
extern void gm_adj_pre_exit_hook(u32 arg);                                /* GM5 40253761 / GM1S 40250e0a */
extern u32  gm_save_action_request(u32 action);                           /* GM5 401f533d / GM1S 401f2f97 */
extern u32  gm_adj_query_pending_mode(u32 arg);                           /* GM5 401ffe20 / GM1S 401fdb0d */
extern u32  gm_adj_check_save_blocker(u32 mode_flag);                     /* GM5 402764f2 / GM1S 40274819 */
extern u32  gm_adj_check_cleanup_needed(u32 arg);                         /* GM5 400c2a9d / GM1S 400c2845 */
extern void gm_adj_cleanup_step_a(u32 arg);                               /* GM5 402375b5 / GM1S 40234f76 */
extern void gm_adj_cleanup_step_b(u32 arg);                               /* GM5 40237608 / GM1S 40234fc9 */
extern u32  gm_adj_request_mode_exit(u32 flag);                           /* GM5 401f38f0 / GM1S 401f15d7 */
extern u32  gm_adj_finalize_exit_state(u32 exit_code);                    /* GM5 4035b13e / GM1S 4034d37b */
extern void gm_adj_apply_result_state(u32 state_code);                    /* GM5 4036088d / GM1S 40352aca */
extern u32  gm_adj_post_ui_state(u32 state_id);                           /* GM5 40210dfe / GM1S 4020eae2 */
extern u32  gm_adj_map_result_code(u32 raw_result);                       /* GM5 4035efe7 / GM1S 40351224 */
extern u32  gm_adj_get_item_field(u32 item_id, u32 field_idx);            /* GM5 4035c13e / GM1S 4034e37b */
extern u32  gm_adj_select_fallback_action(u32 arg);                       /* GM5 4035f024 / GM1S 40351261 */
extern void gm_adj_dispatch_fallback_action(u32 action);                  /* GM5 4035a2f5 / GM1S 4034c574 */
extern void gm_adj_schedule_result_display(u32 display_code);             /* GM5 403602a2 / GM1S 403524df */
extern void gm_adj_clear_event_flag(u32 event_id);                        /* GM5 400c0a77 / GM1S 400c07d8 */
extern u32  gm_adj_get_item_error_code(u32 item_id);                      /* GM5 4035bef7 / GM1S 4034e134 */
extern u32  gm_adj_init_packet_stage1(u32 arg);                           /* GM5 4035fd0f / GM1S 40351f4c */
extern u32  gm_adj_init_packet_stage2(u32 arg);                           /* GM5 4035fd8f / GM1S 40351fcc */
extern u32  gm_adj_init_packet_stage3(u32 arg);                           /* GM5 403608b9 / GM1S 40352af6 */
extern void gm_adj_reset_display_overlay(u32 arg);                        /* GM5 40144854 / GM1S 40144349 */

/* Program-2 calibration/adjustment helpers (GM1-specific) */
extern u32  gm1_adj_is_ready(void);                                       /* GM1 4035f0a0 */
extern u32  gm1_adj_query_aux_flag(void);                                 /* GM1 40217ab1 */
extern u32  gm1_adj_read_calib_tag(u32 buf_addr, u32 flags);              /* GM1 401dd310 */
extern void gm1_adj_set_item_result(u32 item_id, u32 result_code);        /* GM1 4035b1d6 */
extern u32  gm1_adj_finish_item_status(u32 mode);                         /* GM1 4035d43a */
extern u32  gm1_adj_poll_mode_trigger(u32 arg);                           /* GM1 4035daa0 */
extern void gm1_adj_handle_substate4(u32 state);                          /* GM1 4035e2b7 */
extern u32  gm1_adj_query_item15_status(u32 arg);                         /* GM1 40217ad1 */
extern void gm1_adj_notify_step(u32 arg);                                 /* GM1 4035ce42 */
extern u32  gm1_adj_build_ui_transition(u32 code);                        /* GM1 40233b82 */
extern u32  gm1_adj_post_ui_state(u32 state_id);                          /* GM1 402262dc */
extern void gm1_adj_trigger_capture_step(u32 arg);                        /* GM1 4020892e */
extern u32  gm1_adj_check_busy(void);                                     /* GM1 4022f345 */
extern u32  gm1_adj_get_engine_state(u32 arg);                            /* GM1 400f6899 */
extern void gm1_adj_set_completion_flag(u32 flag);                        /* GM1 4035e5cc */
extern void gm1_adj_clear_capture_state(u32 arg);                         /* GM1 402088fa */
extern void gm1_adj_notify_completion(u32 flag);                          /* GM1 4023d641 */
extern void gm1_adj_post_mode_event(u32 group, u32 subcode);              /* GM1 40224287 */
extern u32  gm1_adj_check_item37_ready(void);                             /* GM1 40166f19 */
extern void gm1_adj_retry_timer_37(u32 delay_ms);                         /* GM1 4035e0dc */
extern u32  gm1_adj_set_engine_submode(u32 mode);                         /* GM1 4035efaa */
extern void gm1_adj_reset_item48_state(u32 arg);                          /* GM1 4035545f */
extern void gm1_adj_handle_item49_fallback(u32 mode);                     /* GM1 4035e962 */
extern u32  gm1_adj_query_device_code(u32 arg);                           /* GM1 400f8602 */
extern void gm1_adj_set_item49_error(u32 flag);                           /* GM1 4035ed5d */
extern void gm1_adj_cancel_pending_op(u32 handle, u32 flags);             /* GM1 4022ab83 */
extern void gm1_adj_release_item49_res(u32 arg);                          /* GM1 40126111 */
extern u32  gm1_adj_check_item49_done(u32 arg);                           /* GM1 40208ab1 */
extern void gm1_adj_retry_timer_49(u32 delay_ms);                         /* GM1 4035e14f */
extern u32  gm1_adj_query_item50_a(u32 arg);                              /* GM1 401593ad */
extern u32  gm1_adj_query_item50_b(u32 flag);                             /* GM1 401592fe */
extern void gm1_adj_send_item50_event(u32 flag, u32 event_id);            /* GM1 4035f1f8 */
extern u32  gm1_adj_query_item52_status(u32 arg);                         /* GM1 4035f4a2 */
extern void gm1_adj_handle_item52_status(u32 status);                     /* GM1 4035f49f */
extern void gm1_adj_apply_item5a_param(u32 param);                        /* GM1 4035f523 */
extern void gm1_adj_trigger_item62_done(u32 flag);                        /* GM1 4035f16a */
extern u32  gm1_adj_resolve_enter_state(u32 code);                        /* GM1 4021a263 */
extern u32  gm1_adj_compute_item0e_field8(u32 param);                     /* GM1 4035f132 */
extern u32  gm1_adj_next_item_in_chain(u32 cur_item);                     /* GM1 4035b92d */
extern u32  gm1_adj_query_item_state(u32 item_id);                        /* GM1 4035b66c */
extern void gm1_adj_prepare_advance_hook(u32 arg);                        /* GM1 4026a0d6 */
extern u32  gm1_adj_start_step(u32 item_id);                              /* GM1 4035d237 */
extern u32  gm1_adj_finish_sequence(u32 arg);                             /* GM1 4035b009 */

/* ============================================================================
 * Section 1: Standard C Library, Math & Constant Helpers
 * ============================================================================ */

/* Trivial identity helper returning its first register argument unchanged. */
/* @refactored GM1:0x7bd1b1b0 */
u32 gm_identity_u32(u32 value)
{
    return value;
}

/* Returns constant capability/mode identifier 8 (queried by USB Class-1 grp=3 sub=1). */
/* @refactored GM5:0x7bcc33bd GM1S:0x7bcc2cbc */
u32 gm_get_default_mode_code(void)
{
    return 8u;
}

/* Signed 32-bit absolute value (two's complement negation when negative). */
/* @refactored GM5:0x7bc78bb6 GM1S:0x7bc784f7 GM1:0x7bc77d88 */
u32 gm_abs_s32(u32 value)
{
    if ((s32)value < 0) {
        value = ~value + 1u;
    }
    return value;
}

/* Byte fill (native MN103 ABI: d0=fill_byte, d1=length, a0=dst). */
/* @refactored GM5:0x7bc79020 GM1S:0x7bc78961 GM1:0x7bc781f2 */
u32 gm_memset(u32 fill_byte, u32 length, u8 *dst)
{
    u8 *end = dst + length;
    while (dst < end) {
        *dst++ = (u8)fill_byte;
    }
    return fill_byte;
}

/* NUL-terminated string copy (native MN103 ABI: a0=dst, a1=src); returns 0. */
/* @refactored GM5:0x7bc79096 GM1S:0x7bc789d7 GM1:0x7bc78268 */
u32 gm_strcpy(char *dst, const char *src)
{
    char ch = *src;
    *dst = ch;
    while (ch != '\0') {
        src++;
        ch = *src;
        dst++;
        *dst = ch;
    }
    return 0u;
}

/* NUL-terminated string length (native MN103 ABI: a0=str). */
/* @refactored GM5:0x7bc790ae GM1S:0x7bc789ef GM1:0x7bc78280 */
u32 gm_strlen(const char *str)
{
    const char *cursor = str;
    while (*cursor != '\0') {
        cursor++;
    }
    return (u32)(cursor - str);
}

/* Bounded unsigned byte string comparison (native MN103 ABI: d0=max_len, a0=lhs, a1=rhs). */
/* @refactored GM5:0x7bc790ed GM1S:0x7bc78a2e GM1:0x7bc782bf */
u32 gm_strncmp(u32 max_len, const u8 *lhs, const u8 *rhs)
{
    const u8 *end = lhs + max_len;
    while (lhs < end) {
        if (*lhs != *rhs) {
            return (u32)*lhs - (u32)*rhs;
        }
        if (*lhs == 0u) {
            return 0u;
        }
        lhs++;
        rhs++;
    }
    return 0u;
}

/* Bounded string copy with zero padding (native MN103 ABI: d0=max_len, a0=dst, a1=src). */
/* @refactored GM5:0x7bc79111 GM1S:0x7bc78a52 GM1:0x7bc782e3 */
u32 gm_strncpy(u32 max_len, u8 *dst, const u8 *src)
{
    u8 *end = dst + max_len;
    u32 last_ch = max_len;
    while (dst < end) {
        last_ch = *src;
        if (last_ch == 0u) {
            break;
        }
        *dst++ = *src++;
    }
    while (dst < end) {
        last_ch = 0u;
        *dst++ = 0u;
    }
    return last_ch;
}

/* ============================================================================
 * Section 2: Timer Management & Class-3 Reply Event Dispatch
 * ============================================================================ */

/* Starts or re-arms a 10 ms-granularity software timer (28-byte record on GM5/GM1S).
 * Returns 0 on success or 0xffffffff if timer_id is 0 or no slot is available.
 */
/* @refactored GM5:0x7bd209ee GM1S:0x7bd1f98e */
u32 gm_timer_start(u32 timer_id, u32 duration_ms, u32 callback, u32 repeat_flag)
{
    if (timer_id == 0u) {
        return 0xffffffffu;
    }
    u32 *slot = gm_timer_find_slot(timer_id);
    if (slot == NULL) {
        slot = gm_timer_alloc_slot(timer_id);
        if (slot == NULL) {
            return 0xffffffffu;
        }
    }

    u32 ticks = duration_ms / 10u;
    if (ticks == 0u) {
        ticks = 1u;
    }
    u32 token = gm_timer_reset_slot(10u, 0u, slot, ticks, 0u);
    gm_timer_arm_slot(timer_id, slot, callback, ticks, 0u, token);
    if (repeat_flag == 1u) {
        *slot |= 2u;
    }
    return 0u;
}

/* GM1 variant of software timer start using the earlier 20-byte timer record layout. */
/* @refactored GM1:0x7bd1ff6c */
u32 gm_timer_start_gm1(u32 timer_id, u32 duration_ms, u32 callback, u32 repeat_flag)
{
    if (timer_id == 0u) {
        return 0xffffffffu;
    }
    u32 *slot = gm1_timer_find_slot(timer_id);
    if (slot == NULL) {
        slot = gm1_timer_alloc_slot(timer_id);
        if (slot == NULL) {
            return 0xffffffffu;
        }
    }

    u32 ticks = duration_ms / 10u;
    if (ticks == 0u) {
        ticks = 1u;
    }
    u32 token = gm1_timer_reset_slot(10u, 0u, slot);
    gm1_timer_arm_slot(timer_id, ticks, slot, callback, token);
    if (repeat_flag == 1u) {
        *slot |= 2u;
    }
    return 0u;
}

/* Posts a Class-3 completion event (B4 0x1a40d / C0-C2 0x1a40e) to queue 0x12.
 * Uses a 2-slot alternating 16-byte message ring (GM5: idx 0x70a937a8, buf 0x7038e124;
 * GM1S: idx 0x70a795e4, buf 0x7037cbc0). Interrupt disable/restore is inlined on GM5/GM1S.
 */
/* @refactored GM5:0x7bd6d04e GM1S:0x7bd6b978 */
u32 gm_class3_post_reply_b4_c0_c2(u32 event_id, u32 flags, u32 payload_ptr)
{
    u32 slot_idx = RAM_U32(0x70a937a8u);
    u32 msg_addr = 0x7038e124u + slot_idx * 0x10u;
    RAM_U32(0x70a937a8u) = (slot_idx + 1u) & 1u;

    RAM_U16(msg_addr + 0x00u) = 0x26u;
    RAM_U16(msg_addr + 0x02u) = 0x1au;
    RAM_U32(msg_addr + 0x04u) = event_id;
    RAM_U32(msg_addr + 0x08u) = payload_ptr;
    RAM_U32(msg_addr + 0x0cu) = flags;

    u32 status;
    if ((gm_rtos_check_task_context(0x1au) & 0xffu) == 0u) {
        status = gm_rtos_send_queue_task(0x12u, msg_addr);
    } else {
        status = gm_rtos_send_queue_isr(0x12u, msg_addr);
    }
    if (status != 0u) {
        gm_diag_log_error(0x1012u);
    }
    return status;
}

/* GM1 variant of B4/C0/C2 completion event poster: explicit IRQ lock/unlock,
 * header {0x27, 0x1b}, 2-slot ring at 0x702cbb08 (idx 0x709303f8), queue 0x13.
 */
/* @refactored GM1:0x7bd67e2d */
u32 gm_class3_post_reply_b4_c0_c2_gm1(u32 event_id, u32 flags, u32 payload_ptr)
{
    u32 saved_psw = gm1_irq_disable_save();
    u32 slot_idx = RAM_U32(0x709303f8u);
    u32 msg_addr = 0x702cbb08u + slot_idx * 0x10u;
    RAM_U32(0x709303f8u) = (slot_idx + 1u) & 1u;
    gm1_irq_restore(saved_psw & 0xffffu);

    RAM_U16(msg_addr + 0x00u) = 0x27u;
    RAM_U16(msg_addr + 0x02u) = 0x1bu;
    RAM_U32(msg_addr + 0x04u) = event_id;
    RAM_U32(msg_addr + 0x08u) = payload_ptr;
    RAM_U32(msg_addr + 0x0cu) = flags;

    u32 status;
    if ((gm_rtos_check_task_context(0x1bu) & 0xffu) == 0u) {
        status = gm_rtos_send_queue_task(0x13u, msg_addr);
    } else {
        status = gm_rtos_send_queue_isr(0x13u, msg_addr);
    }
    if (status != 0u) {
        gm_diag_log_error(0x1012u);
    }
    return status;
}

/* Posts a Class-3 firmware-update completion event (0x1a40c) to queue 9.
 * Uses a 2-slot alternating 16-byte ring (GM5: idx 0x70a937ac, buf 0x7038e144;
 * GM1S: idx 0x70a795e8, buf 0x7037cbe0).
 */
/* @refactored GM5:0x7bd6d0c8 GM1S:0x7bd6b9f2 */
u32 gm_class3_post_reply_fwupd(u32 event_id, u32 flags, u32 payload_ptr)
{
    u32 slot_idx = RAM_U32(0x70a937acu);
    u32 msg_addr = 0x7038e144u + slot_idx * 0x10u;
    RAM_U32(0x70a937acu) = (slot_idx + 1u) & 1u;

    RAM_U16(msg_addr + 0x00u) = 0x26u;
    RAM_U16(msg_addr + 0x02u) = 0x1au;
    RAM_U32(msg_addr + 0x04u) = event_id;
    RAM_U32(msg_addr + 0x08u) = payload_ptr;
    RAM_U32(msg_addr + 0x0cu) = flags;

    u32 status;
    if ((gm_rtos_check_task_context(0x1au) & 0xffu) == 0u) {
        status = gm_rtos_send_queue_task(9u, msg_addr);
    } else {
        status = gm_rtos_send_queue_isr(9u, msg_addr);
    }
    if (status != 0u) {
        gm_diag_log_error(0x1013u);
    }
    return status;
}

/* GM1 variant of firmware-update completion event poster: explicit IRQ lock/unlock,
 * header {0x27, 0x1b}, 2-slot ring at 0x702cbb28 (idx 0x709303fc), queue 10.
 */
/* @refactored GM1:0x7bd67ea7 */
u32 gm_class3_post_reply_fwupd_gm1(u32 event_id, u32 flags, u32 payload_ptr)
{
    u32 saved_psw = gm1_irq_disable_save();
    u32 slot_idx = RAM_U32(0x709303fcu);
    u32 msg_addr = 0x702cbb28u + slot_idx * 0x10u;
    RAM_U32(0x709303fcu) = (slot_idx + 1u) & 1u;
    gm1_irq_restore(saved_psw & 0xffffu);

    RAM_U16(msg_addr + 0x00u) = 0x27u;
    RAM_U16(msg_addr + 0x02u) = 0x1bu;
    RAM_U32(msg_addr + 0x04u) = event_id;
    RAM_U32(msg_addr + 0x08u) = payload_ptr;
    RAM_U32(msg_addr + 0x0cu) = flags;

    u32 status;
    if ((gm_rtos_check_task_context(0x1bu) & 0xffu) == 0u) {
        status = gm_rtos_send_queue_task(10u, msg_addr);
    } else {
        status = gm_rtos_send_queue_isr(10u, msg_addr);
    }
    if (status != 0u) {
        gm_diag_log_error(0x1013u);
    }
    return status;
}

/* ============================================================================
 * Section 3: Lens Capture Ring Buffer & 2-Hop Preparation Backends
 * ============================================================================ */

/* Latches the active lens-reply status byte into the capture-state global.
 * GM5: 0x70a91c63 <- 0x70380970; GM1S: 0x70a77a9f <- 0x7036f41c; GM1: 0x7092f10b <- 0x702bcfa4.
 */
/* @refactored GM5:0x7bd45704 GM1S:0x7bd442e2 GM1:0x7bd403a4 */
u32 gm_lens_capture_latch_status(void)
{
    u8 status = RAM_U8(0x70380970u);
    RAM_U8(0x70a91c63u) = status;
    return (u32)status;
}

/* Enables or disables lens-packet capture recording (0=off, 1=on).
 * GM5: 0x70a91c69; GM1S: 0x70a77aa5; GM1: 0x7092f111.
 */
/* @refactored GM5:0x7bd4607c GM1S:0x7bd44c5a GM1:0x7bd40d1a */
u32 gm_lens_capture_set_enable(u32 enable)
{
    RAM_U8(0x70a91c69u) = (u8)enable;
    return enable;
}

/* Initializes the lens-packet capture ring buffer descriptor.
 * GM5: base/cap/wr/cnt at 0x70a91c6c..0x70a91c78, wrap/busy/rd at 0x703806b8..0x703806bc.
 * GM1S: 0x70a77aa8..0x70a77ab4, 0x7036f164..0x7036f168.
 * GM1:  0x7092f114..0x7092f120, 0x702bccec..0x702bccf0.
 */
/* @refactored GM5:0x7bd46085 GM1S:0x7bd44c63 GM1:0x7bd40d23 */
u32 gm_lens_capture_init_ring(u32 capacity, u32 unused_d1, u32 buf_addr)
{
    RAM_U32(0x70a91c78u) = 0u;        /* recorded_bytes */
    RAM_U32(0x70a91c70u) = capacity;  /* ring_capacity */
    RAM_U32(0x70a91c6cu) = buf_addr;  /* ring_base */
    RAM_U32(0x70a91c74u) = buf_addr;  /* write_ptr */
    RAM_U32(0x703806bcu) = buf_addr;  /* read_ptr */
    RAM_U8(0x703806b8u)  = 0u;        /* wrapped_flag */
    RAM_U8(0x703806b9u)  = 0u;        /* drain_busy */
    return 0u;
}

/* Resets the lens-packet capture ring cursors and count back to the base address.
 * GM5: base 0x70a91c6c; GM1S: base 0x70a77aa8; GM1: base 0x7092f114.
 */
/* @refactored GM5:0x7bd460b4 GM1S:0x7bd44c92 GM1:0x7bd40d52 */
u32 gm_lens_capture_reset_ring(void)
{
    u32 base = RAM_U32(0x70a91c6cu);
    RAM_U32(0x70a91c78u) = 0u;
    RAM_U32(0x70a91c74u) = base;
    RAM_U32(0x703806bcu) = base;
    RAM_U8(0x703806b8u)  = 0u;
    RAM_U8(0x703806b9u)  = 0u;
    return 0u;
}

/* Drains all recorded variable-length lens packets from the capture ring into dst_addr.
 * Each packet is 4-byte header + u16 payload_len + payload_len bytes (total payload_len + 6).
 * When wrapped_flag == 1, a 0xffff sentinel halfword wraps read_ptr back to ring_base.
 * Resets the ring on completion and returns total bytes copied.
 */
/* @refactored GM5:0x7bd4624a GM1S:0x7bd44e28 GM1:0x7bd40ee3 */
u32 gm_lens_capture_drain_packets(u32 unused_d0, u32 unused_d1, u32 dst_addr)
{
    u32 total_copied = 0u;
    u32 linear_consumed = 0u;
    u32 dst_cursor = dst_addr;

    RAM_U8(0x703806b9u) = 1u; /* drain_busy */
    if (RAM_U32(0x70a91c78u) != 0u) {
        do {
            u32 read_ptr = RAM_U32(0x703806bcu);
            gm_memcpy(4u, dst_cursor, read_ptr);
            read_ptr += 4u;
            RAM_U32(0x703806bcu) = read_ptr;

            u16 payload_len = RAM_U16(read_ptr);
            u32 body_len = (u32)payload_len + 2u;
            gm_memcpy(body_len, dst_cursor + 4u, read_ptr);

            dst_cursor += 4u + body_len;
            read_ptr += body_len;
            u32 pkt_len = (u32)payload_len + 6u;
            total_copied += pkt_len;
            RAM_U32(0x703806bcu) = read_ptr;

            if (RAM_S8(0x703806b8u) == 1) {
                if (RAM_S16(read_ptr) == -1) {
                    RAM_U32(0x703806bcu) = RAM_U32(0x70a91c6cu);
                    RAM_S8(0x703806b8u) = 0;
                }
            } else {
                linear_consumed += pkt_len;
            }
        } while (linear_consumed < RAM_U32(0x70a91c78u));
    }

    gm_lens_capture_reset_ring();
    return total_copied;
}

/* Captures the current hardware tick count and sets the 24000-tick base period.
 * GM5/GM1S: timestamp 0x7bfb15e8, period 0x7bfb15ec; GM1: 0x7000eb1c, 0x7000eb20.
 */
/* @refactored GM5:0x7bd469fd GM1S:0x7bd455db GM1:0x7bd41696 */
u32 gm_lens_timer_init_period(void)
{
    RAM_U32(0x7bfb15e8u) = gm_lens_read_tick_counter();
    RAM_U32(0x7bfb15ecu) = 24000u;
    return 24000u;
}

/* Arms a lens/2-hop event slot if not already active (0=ok, 1=unknown event_id).
 * Slot table base (stride 0x14): GM5 0x70a91d24; GM1S 0x70a77b60; GM1 0x7092f1cc.
 */
/* @refactored GM5:0x7bd4c0a5 GM1S:0x7bd4ac83 GM1:0x7bd46a21 */
u32 gm_lens_event_trigger(u32 event_id)
{
    if ((gm_lens_event_is_active(event_id) & 0xffu) != 1u) {
        u32 slot = gm_lens_event_find_slot(event_id) & 0xffu;
        if (slot == 0xffu) {
            return 1u;
        }
        u32 entry_addr = 0x70a91d24u + slot * 0x14u;
        RAM_U32(entry_addr + 0x00u) = 1u;
        RAM_U32(entry_addr + 0x04u) = 0u;
        RAM_U32(entry_addr + 0x08u) = 0u;
    }
    return 0u;
}

/* ============================================================================
 * Section 4: Sensor / Optical Crop & Coordinate Scaling Helpers
 * ============================================================================ */

/* Computes and applies a scaled sensor/optical window descriptor (GM5/GM1S 5-arg form). */
/* @refactored GM5:0x7bd53171 GM1S:0x7bd51d3d */
u32 gm_sensor_compute_scaled_window(u32 unused_d0, u32 scale_x10, u32 src_param,
                                    u32 dst_param, u32 window_mode)
{
    u32 dim_x = 0u;
    u32 dim_y = 0u;
    u8 desc_buf[64];
    gm_sensor_window_req_t req;

    u32 scale = (scale_x10 & 0xffffu) / 10u;
    gm_sensor_query_window_base(10u, scale_x10, src_param, &dim_x);
    gm_sensor_query_window_height(scale, &dim_x, &dim_y);
    gm_sensor_build_window_desc(0u, dim_x, desc_buf, dim_y);

    req.flags = 0u;
    req.scale = (u16)scale;
    req.pad06 = 0u;
    req.mode = window_mode;
    req.reserved0c = 0u;
    req.dim_x = dim_x;
    req.dim_y = dim_y;
    return gm_sensor_apply_window_desc(dst_param, desc_buf, &req);
}

/* GM1 4-arg variant of scaled sensor window calculation (hardcodes window_mode = 3). */
/* @refactored GM1:0x7bd4e9de */
u32 gm_sensor_compute_scaled_window_gm1(u32 unused_d0, u32 scale_x10, u32 src_param,
                                        u32 dst_param)
{
    u32 dim_x = 0u;
    u32 dim_y = 0u;
    u8 desc_buf[64];
    gm_sensor_window_req_t req;

    u32 scale = (scale_x10 & 0xffffu) / 10u;
    gm_sensor_query_window_base(10u, scale_x10, src_param, &dim_x);
    gm_sensor_query_window_height(scale, &dim_x, &dim_y);
    gm_sensor_build_window_desc(0u, dim_x, desc_buf, dim_y);

    req.flags = 0u;
    req.scale = (u16)scale;
    req.pad06 = 0u;
    req.mode = 3u;
    req.reserved0c = 0u;
    req.dim_x = dim_x;
    req.dim_y = dim_y;
    return gm_sensor_apply_window_desc(dst_param, desc_buf, &req);
}

/* Computes scaled symmetric (x, y) optical/sensor offsets normalized against 0x47c x 0x2fe
 * (1148 x 766), writing (+dx, +dy) to out_pos and (-dx, -dy) to out_neg.
 */
/* @refactored GM5:0x7bd531be GM1S:0x7bd51d8a GM1:0x7bd4ea2b */
u32 gm_sensor_compute_symmetric_offset_pair(u32 mode, u32 scale_x10, u16 *out_neg, u16 *out_pos)
{
    s32 off_x = 0;
    s32 off_y = 0;
    u32 frame_wh[2] = {0u, 0u};
    u8 table_buf[32];

    u32 scale = (scale_x10 & 0xffffu) / 10u;
    gm_sensor_get_frame_size(mode, scale_x10, frame_wh, (u32)(uintptr_t)out_pos);
    gm_sensor_get_offset_table(mode & 0xffffu, table_buf);
    gm_sensor_eval_offset_xy(scale, &off_y, table_buf, &off_x);

    off_x = (s32)((u32)off_x * (frame_wh[0] >> 1));
    s64 qx = (s64)off_x / 0x47cLL;
    if (qx < 0x80000000LL && qx > -0x80000001LL) {
        off_x = (s32)qx;
    }

    off_y = (s32)((u32)off_y * (frame_wh[1] >> 1));
    s64 qy = (s64)off_y / 0x2feLL;
    if (qy < 0x80000000LL && qy > -0x80000001LL) {
        off_y = (s32)qy;
    }

    u16 neg_x = (u16)(~(u16)off_x + 1u);
    u16 neg_y = (u16)(~(u16)off_y + 1u);
    out_pos[0] = (u16)off_x;
    out_pos[1] = (u16)off_y;
    out_neg[0] = neg_x;
    out_neg[1] = neg_y;
    return (u32)neg_y;
}

/* Computes 4 pairs of even-aligned crop/aspect/zoom dimensions into out_metrics[0..7] on GM1:
 *   [0..1]: base clipped (w, h)
 *   [2..3]: aspect_param projected/clipped (w, h)
 *   [4..5]: reference-0x100 projected/clipped & rescaled (w, h)
 *   [6..7]: zoom-scaled base (w, h) divided by high byte of 0x70018206
 */
/* @refactored GM1:0x7bd4eab0 */
u32 gm_sensor_compute_crop_metrics_gm1(u32 mode, u32 scale_x10, u32 *out_metrics, u32 aspect_param)
{
    u32 ctx_obj = 0u;
    gm_dim16_t base_dims = {0u, 0u};
    u8 scratch_box[16];
    u8 profile_buf[8];
    gm_rect16_t rect_base = {0u, 0u, 0u, 0u};
    gm_rect16_t rect_aspect = {0u, 0u, 0u, 0u};
    u32 aspect_table[5] = {0u};

    u32 scale = (scale_x10 & 0xffffu) / 10u;
    s32 zoom_factor = (s32)((u32)RAM_U16(0x70018206u) >> 8);

    bool skip_base_query = false;
    if (mode == 2u) {
        gm1_sensor_open_ctx_mode2(2u, 0u, &ctx_obj, aspect_param);
        if (ctx_obj != 0u) {
            u32 vtable = RAM_U32(RAM_U32(ctx_obj + 8u));
            lumix_void_fn_t init_fn = (lumix_void_fn_t)(uintptr_t)RAM_U32(vtable + 0xcu);
            init_fn();
            skip_base_query = true;
        } else {
            gm1_sensor_open_ctx(0u, 0u, &ctx_obj, aspect_param);
            gm1_sensor_query_base_dims(0u, &base_dims);
        }
    } else if (mode == 1u) {
        gm1_sensor_open_ctx(1u, 0u, &ctx_obj, aspect_param);
        gm1_sensor_query_base_dims(1u, &base_dims);
    } else {
        gm1_sensor_open_ctx(mode, 0u, &ctx_obj, aspect_param);
        gm1_sensor_query_base_dims(0u, &base_dims);
    }
    (void)skip_base_query;

    gm1_sensor_prepare_profile(profile_buf, ctx_obj, &base_dims);
    gm1_sensor_project_rect(&base_dims, &rect_base, ctx_obj, profile_buf,
                            pack_u32(base_dims.height, base_dims.width));

    u16 pre_clip_w = rect_base.width;
    u16 pre_clip_h = rect_base.height;
    gm1_sensor_clip_rect(scratch_box, &rect_base, &rect_base, profile_buf);

    out_metrics[0] = (u32)(rect_base.width & 0xfffeu);
    out_metrics[1] = (u32)(rect_base.height & 0xfffeu);

    u32 zoom_w = (u32)rect_base.width * 10u;
    if (zoom_factor != 0 && (u64)zoom_w / (u64)(s64)zoom_factor < 0x80000000ULL) {
        zoom_w = (u32)((u64)zoom_w / (u64)(s64)zoom_factor);
    }
    out_metrics[6] = zoom_w & 0xfffffffeu;

    u32 zoom_h = (u32)rect_base.height * 10u;
    if (zoom_factor != 0 && (u64)zoom_h / (u64)(s64)zoom_factor < 0x80000000ULL) {
        zoom_h = (u32)((u64)zoom_h / (u64)(s64)zoom_factor);
    }
    out_metrics[7] = zoom_h & 0xfffffffeu;

    gm1_sensor_lookup_aspect(aspect_param & 0xffffu, (u32)zoom_factor, aspect_table, &rect_base.height);
    gm1_sensor_project_rect(&base_dims, &rect_aspect, ctx_obj, profile_buf, aspect_table[0]);
    gm1_sensor_clip_rect(scratch_box, &rect_aspect, &rect_aspect, profile_buf);
    out_metrics[2] = (u32)(rect_aspect.width & 0xfffeu);
    out_metrics[3] = (u32)(rect_aspect.height & 0xfffeu);

    gm1_sensor_lookup_aspect(0x100u, 0u, aspect_table, &rect_aspect.height);
    gm1_sensor_project_rect(&base_dims, &rect_aspect, ctx_obj, profile_buf, aspect_table[0]);
    gm1_sensor_clip_rect(scratch_box, &rect_aspect, &rect_aspect, profile_buf);

    if ((rect_aspect.height & 0xfffeu) == (pre_clip_h & 0xfffeu)) {
        u32 scaled_w = (u32)rect_aspect.width * 10u;
        if (scale != 0u && (u64)scaled_w / (u64)(s64)(s32)scale < 0x80000000ULL) {
            scaled_w = (u32)((u64)scaled_w / (u64)(s64)(s32)scale);
        }
        rect_aspect.width = (u16)scaled_w;
        s32 height_num = (s32)((scaled_w & 0xffffu) * (u32)rect_base.height);
        if (rect_base.width != 0u) {
            s64 q = (s64)height_num / (s64)(s32)(u32)rect_base.width;
            if (q < 0x80000000LL && q > -0x80000001LL) {
                height_num = (s32)q;
            }
        }
        rect_aspect.height = (u16)height_num;
    } else if ((rect_aspect.width & 0xfffeu) == (pre_clip_w & 0xfffeu)) {
        u32 scaled_h = (u32)rect_aspect.height * 10u;
        if (scale != 0u && (u64)scaled_h / (u64)(s64)(s32)scale < 0x80000000ULL) {
            scaled_h = (u32)((u64)scaled_h / (u64)(s64)(s32)scale);
        }
        rect_aspect.height = (u16)scaled_h;
        s32 width_num = (s32)((scaled_h & 0xffffu) * (u32)rect_base.width);
        if (rect_base.height != 0u) {
            s64 q = (s64)width_num / (s64)(s32)(u32)rect_base.height;
            if (q < 0x80000000LL && q > -0x80000001LL) {
                width_num = (s32)q;
            }
        }
        rect_aspect.width = (u16)width_num;
    }

    out_metrics[4] = (u32)(rect_aspect.width & 0xfffeu);
    u32 result = (u32)(rect_aspect.height & 0xfffeu);
    out_metrics[5] = result;
    if (ctx_obj != 0u) {
        result = gm1_sensor_release_ctx(result, ctx_obj);
    }
    return result;
}

/* ============================================================================
 * Section 5: Dual-Core MN103 / uITRON RTOS Primitives
 * ============================================================================ */

/* Acquires the inter-core hardware spinlock (0x93e00004 bit 0) with per-CPU
 * nesting depth tracking, executes the inner protected dispatch, and releases
 * the spinlock once nesting drops to zero.
 * Per-CPU nesting base: 0x93f00016 on GM5/GM1S, 0x93f00012 on GM1.
 */
/* @refactored GM5:0x7be004e7 GM1S:0x7bdf695f GM1:0x7bdf05c3 */
u32 gm_rtos_spinlock_call(u32 req_id, u32 unused_d1, u32 arg_a0)
{
    u32 cpu_id = RAM_U32(0x00008050u);
    u8 *nest_ptr = U8_PTR(0x93f00016u + cpu_id);

    if (*nest_ptr == 0u) {
        u8 prev;
        do {
            prev = RAM_U8(0x93e00004u);
            RAM_U8(0x93e00004u) = prev | 1u;
        } while ((prev & 1u) != 0u);
    }
    *nest_ptr = (u8)(*nest_ptr + 1u);

    gm_rtos_spinlock_hook(1u, gm_cpu_read_psw(), 0x93e00004u, nest_ptr);
    u32 result = gm_rtos_spinlock_dispatch_inner(req_id & 0xffffu, arg_a0);

    cpu_id = RAM_U32(0x00008050u);
    u8 *release_nest = U8_PTR(0x93f00016u + cpu_id);
    u32 depth = *release_nest;
    bool unlock = (depth == 0u);
    if (!unlock) {
        depth -= 1u;
        unlock = (depth == 0u);
    }
    *release_nest = (u8)depth;
    if (unlock) {
        RAM_U8(0x93e00004u) = RAM_U8(0x93e00004u) & 0xfeu;
    }
    return result & 0xffu;
}

/* uITRON dly_tsk(delay_ticks): suspends current task for delay_ticks + 1 ticks.
 * Returns 0 (E_OK), -25 (E_CTX) in non-task context, or -17 (E_PAR) if delay >= 0x7fffffff.
 * Per-CPU KCB pointer table base: 0x93f0003c on GM5/GM1S, 0x93f00030 on GM1.
 */
/* @refactored GM5:0x7be01bff GM1S:0x7bdf8077 GM1:0x7bdf1d4f */
u32 gm_rtos_dly_tsk(u32 delay_ticks)
{
    u32 cpu_id = RAM_U32(0x00008050u);
    u32 kcb = RAM_U32(0x93f0003cu + cpu_id * 4u);
    u8 *ctx_flag = U8_PTR(RAM_U32(kcb + 0x10u));

    if (*ctx_flag != 0u) {
        return 0xffffffe7u; /* E_CTX (-25) */
    }
    if (delay_ticks >= 0x7fffffffu) {
        return 0xffffffefu; /* E_PAR (-17) */
    }

    gm_rtos_enter_critical(0xffff8000u, 0u);

    cpu_id = RAM_U32(0x00008050u);
    kcb = RAM_U32(0x93f0003cu + cpu_id * 4u);
    u32 current_tcb = RAM_U32(RAM_U32(kcb + 0x60u));
    RAM_U32(current_tcb + 0x24u) = delay_ticks + 1u;

    /* Insert current TCB timer node (+0x1c/+0x20) at tail of delay list (kcb->+0x48). */
    u32 delay_head = RAM_U32(kcb + 0x48u);
    u32 node_addr = current_tcb + 0x1cu;
    u32 prev_tail = RAM_U32(delay_head + 4u);
    RAM_U32(node_addr + 0u) = delay_head;
    RAM_U32(node_addr + 4u) = prev_tail;
    RAM_U32(prev_tail + 0u) = node_addr;
    RAM_U32(delay_head + 4u) = node_addr;

    u32 sched_ret = gm_rtos_sched_wait_delay(2u, current_tcb, node_addr);
    u32 wait_status = RAM_U32(current_tcb + 0x40u);
    if (wait_status == 0xffffffceu) { /* E_TMOUT (-50) -> normal delay expiry */
        wait_status = 0u;
    }
    gm_rtos_leave_critical(sched_ret);
    return wait_status;
}

/* uITRON sig_sem(sem_id): releases one token to a semaphore or wakes a waiting task.
 * Returns 0 (E_OK), -25 (E_CTX), -18 (E_ID), -42 (E_NOEXS), or -43 (E_QOVR).
 */
/* @refactored GM5:0x7be0629d GM1S:0x7bdfc715 */
u32 gm_rtos_sig_sem(u32 sem_id_raw)
{
    u32 sem_id = (u32)(s32)(s16)sem_id_raw;
    u32 cpu_id = RAM_U32(0x00008050u);
    u32 cur_kcb = RAM_U32(0x93f0003cu + cpu_id * 4u);
    u32 ctx_state_addr = RAM_U32(cur_kcb + 0x1cu);

    if (RAM_U8(ctx_state_addr) != 0u || RAM_U8(ctx_state_addr + 1u) == 1u) {
        return 0xffffffe7u; /* E_CTX (-25) */
    }

    u32 domain = (sem_id & 0x7000u) >> 12;
    u32 index = sem_id & 0xfffu;
    if (domain >= RAM_U32(cur_kcb + 0x17cu) || index == 0u) {
        return 0xffffffeeu; /* E_ID (-18) */
    }

    u32 target_kcb = RAM_U32(0x93f0003cu + domain * 4u);
    u32 obj_cfg = RAM_U32(target_kcb + 0x3cu);
    s32 max_sem = (s32)RAM_S16(obj_cfg + 6u);
    if ((s32)index > max_sem) {
        return 0xffffffeeu; /* E_ID (-18) */
    }

    if (gm_rtos_check_sem_access(sem_id, (u32)max_sem, obj_cfg) == 0xffffffe7u) {
        gm_rtos_report_ctx_error(0xffffffe7u);
        return 0xffffffe7u;
    }

    gm_rtos_enter_critical(0xffff8000u, 0u);

    u32 sem_slot_addr = RAM_U32(target_kcb + 0xd0u) + (index - 1u) * 4u;
    u32 sem_cb = RAM_U32(sem_slot_addr);
    u16 sem_state = RAM_U16(sem_cb);
    if (sem_state == 0u) {
        gm_rtos_leave_critical((u32)sem_state);
        return 0xffffffd6u; /* E_NOEXS (-42) */
    }

    u32 wait_head = sem_cb + 4u;
    u32 first_waiter = RAM_U32(wait_head);
    u32 leave_arg;
    if (first_waiter == wait_head) {
        u32 cur_count = RAM_U32(sem_cb + 0x18u);
        u32 max_count = RAM_U32(sem_cb + 0x14u);
        if (cur_count >= max_count) {
            gm_rtos_leave_critical(max_count);
            return 0xffffffd5u; /* E_QOVR (-43) */
        }
        leave_arg = cur_count + 1u;
        RAM_U32(sem_cb + 0x18u) = leave_arg;
    } else {
        leave_arg = gm_rtos_wake_waiter(0u, first_waiter, sem_cb);
    }

    gm_rtos_leave_critical(leave_arg);
    return 0u;
}

/* uITRON snd_dtq(dtq_id, data): sends a 32-bit word to a data queue (direct handoff
 * to a waiting receiver, ring-buffer push, or sender block).
 * Per-CPU KCB pointer table base: 0x93f0003c on GM5/GM1S, 0x93f00030 on GM1.
 */
/* @refactored GM5:0x7be063ce GM1S:0x7bdfc846 GM1:0x7bdf69d3 */
u32 gm_rtos_snd_dtq(u32 dtq_id_raw, u32 data)
{
    u32 dtq_id = (u32)(s32)(s16)dtq_id_raw;
    u32 cpu_id = RAM_U32(0x00008050u);
    u32 cur_kcb = RAM_U32(0x93f0003cu + cpu_id * 4u);

    if (RAM_U8(RAM_U32(cur_kcb + 0x10u)) != 0u) {
        return 0xffffffe7u; /* E_CTX (-25) */
    }

    u32 domain = (dtq_id & 0x7000u) >> 12;
    u32 index = dtq_id & 0xfffu;
    if (domain >= RAM_U32(cur_kcb + 0x17cu) || index == 0u) {
        return 0xffffffeeu; /* E_ID (-18) */
    }

    u32 target_kcb = RAM_U32(0x93f0003cu + domain * 4u);
    u32 obj_cfg = RAM_U32(target_kcb + 0x3cu);
    s32 max_dtq = (s32)RAM_S16(obj_cfg + 0x0eu);
    if ((s32)index > max_dtq) {
        return 0xffffffeeu; /* E_ID (-18) */
    }

    if (gm_rtos_check_obj_access(dtq_id, (u32)max_dtq, obj_cfg) == 0xffffffe7u) {
        gm_rtos_report_ctx_error(0xffffffe7u);
        return 0xffffffe7u;
    }

    gm_rtos_enter_critical(0xffff8000u, 0u);

    u32 dtq_slot_addr = RAM_U32(target_kcb + 0xd8u) + (index - 1u) * 4u;
    u32 dtq_cb = RAM_U32(dtq_slot_addr);
    u32 result = 0u;
    u32 leave_arg = 0u;

    if (RAM_S16(dtq_cb) == 0) {
        result = 0xffffffd6u; /* E_NOEXS (-42) */
        leave_arg = result;
    } else {
        cpu_id = RAM_U32(0x00008050u);
        cur_kcb = RAM_U32(0x93f0003cu + cpu_id * 4u);
        u32 current_tcb = RAM_U32(RAM_U32(cur_kcb + 0x60u));

        u32 recv_head = dtq_cb + 0x0cu;
        u32 recv_waiter = RAM_U32(recv_head);
        if (recv_waiter != recv_head) {
            RAM_U32(recv_waiter + 0x60u) = data;
            leave_arg = gm_rtos_wake_waiter(0u, recv_waiter, recv_head);
        } else if (RAM_U32(dtq_cb + 0x2cu) != 0u) {
            u32 tail_ptr = RAM_U32(dtq_cb + 0x20u);
            RAM_U32(tail_ptr) = data;
            if (tail_ptr == RAM_U32(dtq_cb + 0x28u)) {
                RAM_U32(dtq_cb + 0x20u) = RAM_U32(dtq_cb + 0x1cu);
            } else {
                RAM_U32(dtq_cb + 0x20u) = tail_ptr + 4u;
            }
            leave_arg = RAM_U32(dtq_cb + 0x2cu) - 1u;
            RAM_U32(dtq_cb + 0x2cu) = leave_arg;
        } else {
            RAM_U16(dtq_cb + 2u) = 0x10u;
            RAM_U32(current_tcb + 0x60u) = data;
            gm_rtos_block_current((u32)RAM_U8(dtq_cb + 0x14u), dtq_cb + 4u, current_tcb, dtq_cb);
            leave_arg = RAM_U32(current_tcb + 0x40u);
            if (leave_arg != 0u) {
                result = leave_arg;
            }
        }
    }

    gm_rtos_leave_critical(leave_arg);
    return result;
}

/* uITRON wai_sem(sem_id): acquires a semaphore token or blocks the current task.
 * Returns 0 (E_OK), -25 (E_CTX), -18 (E_ID), -42 (E_NOEXS), or task wait status.
 */
/* @refactored GM5:0x7be0826e GM1S:0x7bdfe6e6 */
u32 gm_rtos_wai_sem(u32 sem_id_raw)
{
    u32 sem_id = (u32)(s32)(s16)sem_id_raw;
    u32 cpu_id = RAM_U32(0x00008050u);
    u32 cur_kcb = RAM_U32(0x93f0003cu + cpu_id * 4u);

    if (RAM_U8(RAM_U32(cur_kcb + 0x10u)) != 0u) {
        return 0xffffffe7u; /* E_CTX (-25) */
    }

    u32 domain = (sem_id & 0x7000u) >> 12;
    u32 index = sem_id & 0xfffu;
    if (domain >= RAM_U32(cur_kcb + 0x17cu) || index == 0u) {
        return 0xffffffeeu; /* E_ID (-18) */
    }

    u32 target_kcb = RAM_U32(0x93f0003cu + domain * 4u);
    u32 obj_cfg = RAM_U32(target_kcb + 0x3cu);
    s32 max_sem = (s32)RAM_S16(obj_cfg + 6u);
    if ((s32)index > max_sem) {
        return 0xffffffeeu; /* E_ID (-18) */
    }

    if (gm_rtos_check_obj_access(sem_id, (u32)max_sem, obj_cfg) == 0xffffffe7u) {
        gm_rtos_report_ctx_error(0xffffffe7u);
        return 0xffffffe7u;
    }

    gm_rtos_enter_critical(0xffff8000u, 0u);

    u32 sem_slot_addr = RAM_U32(target_kcb + 0xd0u) + (index - 1u) * 4u;
    u32 sem_cb = RAM_U32(sem_slot_addr);
    if (RAM_S16(sem_cb) == 0) {
        gm_rtos_leave_critical(0u);
        return 0xffffffd6u; /* E_NOEXS (-42) */
    }

    u32 cur_count = RAM_U32(sem_cb + 0x18u);
    u32 leave_arg = 0u;
    if (cur_count == 0u) {
        cpu_id = RAM_U32(0x00008050u);
        cur_kcb = RAM_U32(0x93f0003cu + cpu_id * 4u);
        u32 current_tcb = RAM_U32(RAM_U32(cur_kcb + 0x60u));
        RAM_U16(sem_cb + 2u) = 4u;
        gm_rtos_block_current((u32)RAM_U8(sem_cb + 0x0cu), sem_cb + 4u, current_tcb, sem_cb);
        u32 wait_status = RAM_U32(current_tcb + 0x40u);
        if (wait_status != 0u) {
            gm_rtos_leave_critical(wait_status);
            return RAM_U32(current_tcb + 0x40u);
        }
    } else {
        leave_arg = cur_count - 1u;
        RAM_U32(sem_cb + 0x18u) = leave_arg;
    }

    gm_rtos_leave_critical(leave_arg);
    return 0u;
}

/* ============================================================================
 * Section 6: Program-2 Factory Adjustment & Calibration State Machine
 * ============================================================================ */

/* Decodes a composite camera/calibration mode byte into (*out_base_mode, *out_submode).
 * Modes outside 0x21..0x49 pass through unchanged with submode 1.
 */
/* @refactored GM5:0x40358fa4 GM1S:0x4034b223 GM1:0x403591ca */
u32 gm_mode_decode_submode_pair(u32 mode_raw, u32 unused_d1, u8 *out_base_mode, u8 *out_submode)
{
    u8 mode = (u8)mode_raw;
    *out_base_mode = mode;
    *out_submode = 1u;

    if (mode < 0x21u || mode > 0x49u) {
        return (u32)mode;
    }

    u32 ret = ((u32)mode - 0x21u) * 4u;
    switch (mode) {
    case 0x21u: *out_base_mode = 0x21u; ret = 1u; break;
    case 0x35u: *out_base_mode = 3u;    ret = 2u; break;
    case 0x36u: *out_base_mode = 3u;    ret = 3u; break;
    case 0x37u: *out_base_mode = 3u;    ret = 4u; break;
    case 0x38u: *out_base_mode = 8u;    ret = 2u; break;
    case 0x39u: *out_base_mode = 8u;    ret = 3u; break;
    case 0x3au: *out_base_mode = 8u;    ret = 4u; break;
    case 0x3bu: *out_base_mode = 4u;    ret = 2u; break;
    case 0x3cu: *out_base_mode = 4u;    ret = 3u; break;
    case 0x3du: *out_base_mode = 4u;    ret = 4u; break;
    case 0x3eu: *out_base_mode = 6u;    ret = 2u; break;
    case 0x3fu: *out_base_mode = 6u;    ret = 4u; break;
    case 0x40u:
    case 0x42u: *out_base_mode = 2u;    ret = 2u; break;
    case 0x41u: *out_base_mode = 2u;    ret = 4u; break;
    case 0x43u: *out_base_mode = 2u;    ret = 3u; break;
    case 0x45u: *out_base_mode = 0xdu;  ret = 4u; break;
    case 0x49u: *out_base_mode = 0x34u; ret = 5u; break;
    default:
        return ret;
    }

    *out_submode = (u8)ret;
    return ret;
}

/* Returns (popcount(mask & 0xffff) + 1) across all 16 bits. */
/* @refactored GM5:0x403616c6 GM1S:0x40353903 */
u32 gm_adj_count_bitmask_plus_one(u32 mask)
{
    u16 count = 1u;
    u16 bit = 1u;
    for (int i = 0; i < 16; i++) {
        if ((bit & (u16)mask) != 0u) {
            count = (u16)(count + 1u);
        }
        bit = (u16)(bit << 1);
    }
    return (u32)count;
}

/* Returns 1 when calibration save-mode word 0x7bfd4a1e is neither 4 nor 5. */
/* @refactored GM5:0x403616e2 GM1S:0x4035391f */
u32 gm_adj_is_normal_save_mode(void)
{
    s16 mode_word = RAM_S16(0x7bfd4a1eu);
    return (u32)(mode_word != 5 && mode_word != 4);
}

/* Clears the two 10-byte calibration status display buffers and sets sentinel byte [10] = 2.
 * GM5: 0x701aef06, 0x701aef11; GM1S: 0x701aea82, 0x701aea8d.
 */
/* @refactored GM5:0x4035f852 GM1S:0x40351a8f */
u32 gm_adj_clear_status_buffers(void)
{
    u8 i = 0u;
    do {
        RAM_U8(0x701aef06u + i) = 0u;
        RAM_U8(0x701aef11u + i) = 0u;
        i++;
    } while (i < 10u);
    RAM_U8(0x701aef06u + i) = 2u;
    return (u32)i;
}

/* Updates the 4-bit status nibble for adjustment item_id in the 32-word status bank
 * (words 0..15 at 0x7bfd4a20..0x7bfd4a3e, words 16..31 at 0x7bfd4ae0..0x7bfd4afe).
 * Returns 0 if the nibble value changed, or 3 if unchanged / item or nibble invalid.
 * Descriptor table pointer: GM5 0x70a83708; GM1S 0x70a69584.
 */
/* @refactored GM5:0x4035b437 GM1S:0x4034d674 */
u32 gm_adj_set_item_nibble_status(u32 item_id, u32 new_status)
{
    u32 table_base = RAM_U32(0x70a83708u);
    u8 idx = 0u;
    do {
        u16 entry_id = RAM_U16(table_base + (u32)idx * 0x10u);
        if (entry_id == (item_id & 0xffu)) {
            break;
        }
        if (entry_id == 0xffu) {
            return 3u;
        }
        idx++;
    } while (idx < 0x40u);

    u32 entry_addr = table_base + (u32)idx * 0x10u;
    s8 nibble_sel = RAM_S8(entry_addr + 3u);
    u32 shift;
    if (nibble_sel == 1) {
        shift = 0u;
    } else if (nibble_sel == 2) {
        shift = 4u;
    } else if (nibble_sel == 3) {
        shift = 8u;
    } else if (nibble_sel == 4) {
        shift = 12u;
    } else {
        return 3u;
    }

    u16 mask = (u16)(0xfu << shift);
    u16 shifted_val = (u16)((new_status & 0xffffu) << shift);
    u8 word_idx = RAM_U8(entry_addr + 2u);
    u32 status_addr;
    if (word_idx < 0x10u) {
        status_addr = 0x7bfd4a20u + (u32)word_idx * 2u;
    } else if (word_idx < 0x20u) {
        status_addr = 0x7bfd4ae0u + (u32)(word_idx - 0x10u) * 2u;
    } else {
        return 3u;
    }

    u16 cur_word = RAM_U16(status_addr);
    if ((cur_word & mask) != shifted_val) {
        RAM_U16(status_addr) = (u16)((cur_word & (u16)~mask) | shifted_val);
        return 0u;
    }
    return 3u;
}

/* GM1 adjustment status nibble reader: queries the 4-bit status for item_id from
 * the 16-word bank at 0x70011754..0x70011772 using descriptor table 0x70921378.
 * Returns the extracted nibble (0..15) or 0xff if not found / invalid.
 */
/* @refactored GM1:0x4035b7e1 */
u32 gm_adj_get_item_nibble_status_gm1(u32 item_id)
{
    u32 table_base = RAM_U32(0x70921378u);
    u8 idx = 0u;
    do {
        u16 entry_id = RAM_U16(table_base + (u32)idx * 0x10u);
        if (entry_id == (item_id & 0xffu)) {
            break;
        }
        if (entry_id == 0xffu) {
            return 0xffu;
        }
        idx++;
    } while (idx < 0x40u);

    u32 entry_addr = table_base + (u32)idx * 0x10u;
    s8 nibble_sel = RAM_S8(entry_addr + 3u);
    u32 shift;
    if (nibble_sel == 1) {
        shift = 0u;
    } else if (nibble_sel == 2) {
        shift = 4u;
    } else if (nibble_sel == 3) {
        shift = 8u;
    } else if (nibble_sel == 4) {
        shift = 12u;
    } else {
        return 0xffu;
    }

    u8 word_idx = RAM_U8(entry_addr + 2u);
    if (word_idx >= 0x10u) {
        return 0xffu;
    }
    u16 word = RAM_U16(0x70011754u + (u32)word_idx * 2u);
    return ((u32)word >> shift) & 0xfu;
}

/* GM1 adjustment descriptor table field accessor (fields 0..9, returns 0xffff if invalid). */
/* @refactored GM1:0x4035b998 */
u32 gm_adj_get_item_field_gm1(u32 item_id, u32 field_idx)
{
    u32 table_base = RAM_U32(0x70921378u);
    u8 idx = 0u;
    do {
        u16 entry_id = RAM_U16(table_base + (u32)idx * 0x10u);
        if (entry_id == (item_id & 0xffu)) {
            break;
        }
        if (entry_id == 0xffu) {
            return 0xffffu;
        }
        idx++;
    } while (idx < 0x40u);

    u32 entry_addr = table_base + (u32)idx * 0x10u;
    u32 result;
    switch (field_idx & 0xffu) {
    case 0u: result = RAM_U16(entry_addr + 0u);  break;
    case 1u: result = RAM_U8(entry_addr + 2u);   break;
    case 2u: result = RAM_U8(entry_addr + 3u);   break;
    case 3u: result = RAM_U16(entry_addr + 4u);  break;
    case 4u: result = RAM_U8(entry_addr + 6u);   break;
    case 5u: result = RAM_U8(entry_addr + 7u);   break;
    case 6u: result = RAM_U8(entry_addr + 8u);   break;
    case 7u: result = RAM_U8(entry_addr + 9u);   break;
    case 8u:
        if (RAM_S8(0x70921380u) == 0x28) {
            result = RAM_U16(0x7001952cu);
        } else if (RAM_S8(0x70921380u) == 0x0e && RAM_S16(0x70011752u) == 0) {
            result = gm1_adj_compute_item0e_field8(RAM_U16(0x7001937cu));
        } else {
            result = RAM_U8(entry_addr + 10u);
        }
        break;
    case 9u: result = RAM_U8(entry_addr + 11u);  break;
    default:
        return 0xffffu;
    }
    return result & 0xffffu;
}

/* GM1 helper: walks the adjustment item chain starting at 0x70921380 to find the
 * next item in state 3 and returns its descriptor field 7 (or 0xf if chain ends).
 */
/* @refactored GM1:0x4035d190 */
u32 gm_adj_find_next_pending_field7_gm1(void)
{
    u32 item = RAM_U8(0x70921380u);
    for (;;) {
        item = gm1_adj_next_item_in_chain(item & 0xffu) & 0xffu;
        if (item == 0xffu || item == 0xfeu || item == 0xfdu) {
            return 0xfu;
        }
        if ((gm1_adj_query_item_state(item) & 0xffu) == 3u) {
            return gm_adj_get_item_field_gm1(item, 7u) & 0xffu;
        }
    }
}

/* GM1 helper: resets active step state, advances along the adjustment chain to the
 * next pending (state 3) item, and either starts that step or completes the sequence.
 */
/* @refactored GM1:0x4035d1cd */
u32 gm_adj_advance_to_next_pending_gm1(u32 trigger_arg)
{
    RAM_U8(0x708fc05cu)  = 10u;
    RAM_U32(0x70102954u) = 0u;
    RAM_U32(0x70102958u) = 0u;
    RAM_U8(0x709063dau)  = 0u;
    gm1_adj_prepare_advance_hook(0u);

    for (;;) {
        u32 next_item = gm1_adj_next_item_in_chain(RAM_U8(0x70921380u)) & 0xffu;
        if (next_item == 0xffu || next_item == 0xfeu || next_item == 0xfdu) {
            return gm1_adj_finish_sequence(0u);
        }
        u32 state = gm1_adj_query_item_state(next_item) & 0xffu;
        RAM_U8(0x70921380u) = (u8)next_item;
        if (state == 3u) {
            return gm1_adj_start_step(next_item);
        }
    }
}

/* Arms one-shot adjustment timeout timer ID 3 for timeout_ticks * 10 ms (GM5/GM1S).
 * Flag/callback: GM5 0x70a8374c / 0x40360302; GM1S 0x70a695c8 / 0x4035253f.
 */
/* @refactored GM5:0x403602e2 GM1S:0x4035251f */
u32 gm_adj_start_timeout_timer(u32 timeout_ticks)
{
    RAM_U8(0x70a8374cu) = 1u;
    return gm_timer_start(3u, timeout_ticks * 10u, 0x40360302u, 0u);
}

/* GM1 variant of adjustment timeout timer start (flag 0x709213a4, callback 0x4035e080). */
/* @refactored GM1:0x4035e060 */
u32 gm_adj_start_timeout_timer_gm1(u32 timeout_ticks)
{
    RAM_U8(0x709213a4u) = 1u;
    return gm_timer_start_gm1(3u, timeout_ticks * 10u, 0x4035e080u, 0u);
}

/* GM1 helper: clears active adjustment run-gate flags when flag 0x702490e4 is armed. */
/* @refactored GM1:0x4035e5b2 */
u32 gm_adj_clear_active_flag_gm1(void)
{
    if (RAM_S8(0x702490e4u) != 0) {
        RAM_S8(0x702490e4u) = 0;
        RAM_U8(0x7092137eu) = 0u;
    }
    return 0u;
}

/* GM1 helper: enters adjustment item 0x62 and triggers UI mode transition if allowed. */
/* @refactored GM1:0x4035afab */
u32 gm_adj_enter_mode_gm1(void)
{
    RAM_U32(0x70102954u) = 1u;
    RAM_U8(0x70921380u)  = 0x62u;
    RAM_U8(0x7092137fu)  = 1u;

    if (RAM_S16(0x7001174eu) != 1 && RAM_U8(0x709024bau) == 0u) {
        RAM_U32(0x70102954u) = 1u;
        RAM_U8(0x7092137fu)  = 1u;
        RAM_U8(0x70921380u)  = 0x62u;
        return 1u;
    }

    u32 cur_mode = RAM_U8(0x7000d860u);
    if (cur_mode != 2u) {
        RAM_U8(0x708fc05cu) = 0x11u;
        u32 next_state = RAM_U16(0x70011752u);
        if (next_state != 5u) {
            next_state = gm1_adj_resolve_enter_state(6u);
        }
        cur_mode = gm1_adj_post_ui_state(next_state);
    }
    return cur_mode;
}

/* GM1 Program-2 adjustment poll/tick dispatcher across all adjustment items (0x02..0x62). */
/* @refactored GM1:0x4035a260 */
u32 gm_adj_poll_item_completion_gm1(void)
{
    if ((gm1_adj_is_ready() & 0xffu) == 0u) {
        return 1u;
    }
    if (RAM_S8(0x7092137eu) != 1) {
        return 1u;
    }

    u8 item = RAM_U8(0x70921380u);
    if (item < 2u || item > 0x62u) {
        gm1_adj_notify_step((u32)item);
        return 1u;
    }

    u32 notify_arg = ((u32)item - 2u) * 4u;
    switch (item) {
    case 0x02u:
    case 0x06u:
    case 0x19u:
    case 0x47u:
        return 1u;

    case 0x07u:
    case 0x11u:
    case 0x12u:
    case 0x2au:
    case 0x3bu:
    case 0x3cu:
    case 0x3du:
    case 0x3fu:
    case 0x46u:
    case 0x4du:
        if (RAM_S8(0x7092137fu) != 1) {
            return 1u;
        }
        notify_arg = 1u;
        break;

    case 0x08u:
    case 0x0eu:
    case 0x23u:
        if (RAM_S8(0x7092137fu) != 1) {
            return 1u;
        }
        notify_arg = gm1_adj_poll_mode_trigger(1u);
        break;

    case 0x0bu:
        if ((gm1_adj_query_aux_flag() & 0xffu) != 1u) {
            return 1u;
        }
        notify_arg = 1u;
        break;

    case 0x0cu:
        RAM_U8(0x70921385u) = 1u;
        notify_arg = 1u;
        break;

    case 0x0du:
        if (gm1_adj_read_calib_tag(0x70248cd8u, 0u) == 0u) {
            if (RAM_S8(0x70248cdcu) != '\n' ||
                RAM_S8(0x70248cddu) != '\n' ||
                RAM_S8(0x70248cdeu) != '\n') {
                gm1_adj_set_item_result(RAM_U8(0x70921380u), 0xfu);
                gm1_adj_finish_item_status(0u);
                return 1u;
            }
            gm1_adj_set_item_result(RAM_U8(0x70921380u), 3u);
        } else {
            gm1_adj_set_item_result(RAM_U8(0x70921380u), 2u);
        }
        gm1_adj_finish_item_status(3u);
        return 1u;

    case 0x13u:
    case 0x26u:
    case 0x27u:
        if (RAM_S8(0x7092137fu) != 1) {
            return 1u;
        }
        notify_arg = RAM_U8(0x70921396u);
        if (notify_arg > 2u) {
            if (notify_arg == 4u) {
                gm1_adj_handle_substate4(4u);
            }
            return 1u;
        }
        break;

    case 0x15u:
        if (RAM_S8(0x7092137fu) == 1) {
            u32 status = gm1_adj_query_item15_status(1u) & 0xffu;
            if (status == 0u) {
                gm1_adj_set_item_result(0x15u, 2u);
                gm1_adj_finish_item_status(3u);
            } else {
                gm1_adj_notify_step(status);
            }
        }
        gm1_adj_post_ui_state(gm1_adj_build_ui_transition(4u));
        return 1u;

    case 0x18u:
        if (RAM_S8(0x7092137fu) == 1) {
            notify_arg = 1u;
            break;
        }
        if (RAM_S8(0x7092137fu) == 3) {
            gm_adj_advance_to_next_pending_gm1(3u);
        }
        return 1u;

    case 0x25u:
    case 0x28u:
    case 0x4au:
        if (RAM_S8(0x7092137fu) == 1) {
            gm1_adj_trigger_capture_step(0u);
        }
        return 1u;

    case 0x35u:
        if ((gm1_adj_check_busy() & 0xffu) != 0u) {
            return 0u;
        }
        if ((gm1_adj_get_engine_state(0u) & 0xffu) == 10u) {
            RAM_U8(0x708fc05cu) = 0u;
            gm1_adj_set_completion_flag(1u);
            gm1_adj_clear_capture_state(0u);
            RAM_U8(0x7000d761u) = 1u;
            RAM_U8(0x70102d0du) = 1u;
            gm1_adj_notify_completion(1u);
            gm1_adj_post_mode_event(2u, 9u);
            return 1u;
        }
        gm1_adj_set_completion_flag(0u);
        gm1_adj_post_mode_event(1u, 0u);
        return 1u;

    case 0x36u:
        if (RAM_S8(0x7092137fu) != 1) {
            return 1u;
        }
        RAM_S8(0x7092137fu) = 2;
        gm1_adj_post_mode_event(2u, 0u);
        return 1u;

    case 0x37u:
        if ((gm1_adj_check_item37_ready() & 0xffu) == 0u) {
            gm1_adj_retry_timer_37(200u);
            return 1u;
        }
        if (RAM_S8(0x702490e7u) == 0) {
            RAM_S8(0x702490e7u) = 1;
            notify_arg = 1u;
            break;
        }
        if (RAM_S8(0x702490e7u) == 2) {
            notify_arg = 2u;
            break;
        }
        return 1u;

    case 0x38u:
        if ((gm1_adj_get_engine_state(notify_arg) & 0xffu) != 10u) {
            return 1u;
        }
        RAM_U8(0x708fc05cu) = 0u;
        notify_arg = 0u;
        break;

    case 0x3au:
        break;

    case 0x45u:
        if ((gm1_adj_get_engine_state(notify_arg) & 0xffu) == 10u) {
            RAM_U8(0x708fc05cu) = 0u;
            gm1_adj_set_engine_submode(5u);
            return 1u;
        }
        gm1_adj_set_engine_submode(0u);
        gm1_adj_set_item_result(RAM_U8(0x70921380u), 0xfu);
        gm1_adj_finish_item_status(0u);
        return 1u;

    case 0x48u:
        if ((gm1_adj_get_engine_state(notify_arg) & 0xffu) != 10u) {
            gm1_adj_set_completion_flag(0u);
            gm1_adj_post_mode_event(1u, 0u);
            return 1u;
        }
        gm1_adj_reset_item48_state(0u);
        RAM_U8(0x708fc05cu) = 0u;
        gm1_adj_set_completion_flag(1u);
        RAM_U8(0x7000d761u) = 1u;
        RAM_U8(0x70102d0du) = 1u;
        gm1_adj_notify_completion(1u);
        gm1_adj_post_mode_event(2u, 0u);
        return 1u;

    case 0x49u:
        if ((gm1_adj_check_busy() & 0xffu) != 0u) {
            return 0u;
        }
        if ((gm1_adj_get_engine_state(0u) & 0xffu) != 10u) {
            s32 state_sel = (RAM_S32(0x709026d4u) == 0) ? RAM_S32(0x709026c0u) : 6;
            if (state_sel != 2) {
                gm1_adj_handle_item49_fallback(gm1_adj_set_engine_submode(0u));
                return 1u;
            }
            if ((gm1_adj_query_device_code(2u) & 0xffffu) == 0x3005u) {
                gm1_adj_set_item49_error(1u);
                gm1_adj_cancel_pending_op(RAM_U32(0x70101740u), 0u);
                gm1_adj_release_item49_res(0u);
            }
            return 1u;
        }
        if ((gm1_adj_check_item49_done(10u) & 0xffu) == 0u) {
            gm1_adj_retry_timer_49(200u);
            return 1u;
        }
        RAM_U8(0x708fc05cu) = 0u;
        gm1_adj_post_mode_event(2u, 9u);
        return 1u;

    case 0x4eu:
        if ((gm1_adj_get_engine_state(notify_arg) & 0xffu) == 10u) {
            RAM_U8(0x708fc05cu) = 0u;
        }
        return 1u;

    case 0x4fu: {
        u32 status = gm1_adj_get_engine_state(notify_arg) & 0xffu;
        if (status == 10u) {
            RAM_U8(0x708fc05cu) = 0u;
            notify_arg = 0u;
        } else {
            notify_arg = status;
        }
        break;
    }

    case 0x50u: {
        u32 step_a = gm1_adj_query_item50_a(notify_arg) & 0xffu;
        u32 step_b = gm1_adj_query_item50_b(step_a);
        notify_arg = 0u;
        if (step_b != 0u) {
            gm1_adj_send_item50_event(1u, 0xa207u);
            gm1_adj_set_item_result(RAM_U8(0x70921380u), 2u);
            notify_arg = gm1_adj_finish_item_status(3u);
        }
        break;
    }

    case 0x52u: {
        u32 status = gm1_adj_query_item52_status(notify_arg) & 0xffu;
        if (status != 0u) {
            gm1_adj_handle_item52_status(status);
            return 1u;
        }
        notify_arg = 0u;
        break;
    }

    case 0x5au:
        gm1_adj_apply_item5a_param(RAM_U16(0x7001939cu));
        return 1u;

    case 0x62u:
        if (RAM_S16(0x700193b2u) == 1) {
            gm1_adj_trigger_item62_done(1u);
        }
        return 1u;

    default:
        break;
    }

    gm1_adj_notify_step(notify_arg);
    return 1u;
}

/* Evaluates exit conditions for Program-2 adjustment mode, flushing pending settings
 * when dirty (0x70000320 != 0) and dispatching either cleanup exit or final transition.
 * GM5 globals: 0x70a68fba, 0x70a67552, 0x70a8370e.
 * GM1S globals: 0x70a4f6ee, 0x70a4dc86, 0x70a6958a.
 */
/* @refactored GM5:0x4035b19d GM1S:0x4034d3da */
u32 gm_adj_check_exit_and_save(void)
{
    RAM_U8(0x70a68fbau) = 0u;
    gm_adj_pre_exit_hook(0u);

    if (RAM_S8(0x70000320u) != 0) {
        u16 save_mode = RAM_U16(0x7bfd4a1eu);
        if (save_mode != 5u && save_mode != 4u) {
            gm_save_action_request(1u);
        }
    }

    u32 exit_code = (RAM_U8(0x70a67552u) == 0u) ? 1u : 0u;
    if (exit_code == 0u) {
        u32 pending = gm_adj_query_pending_mode(0u) & 0xffu;
        if (pending == 0xffu) {
            exit_code = 0xffu;
        } else if ((gm_adj_is_normal_save_mode() & 0xffu) != 0u) {
            if (gm_adj_check_save_blocker(1u) == 0u &&
                (gm_adj_check_cleanup_needed(0u) & 0xffu) != 0u) {
                gm_adj_cleanup_step_a(0u);
                gm_adj_cleanup_step_b(0u);
            }
            return gm_adj_request_mode_exit(1u);
        } else {
            u8 ready_flag = RAM_U8(0x70a8370eu);
            if (ready_flag != 1u) {
                return (u32)ready_flag;
            }
            exit_code = 1u;
        }
    }

    return gm_adj_finalize_exit_state(exit_code);
}

/* Evaluates the completion status of an active adjustment step and schedules the
 * corresponding pass/fail display code or fallback action.
 * GM5 globals: 0x70a68fba, 0x701aeee6/ea, 0x701aef04/05, 0x70a83710/12, 0x70a1fa20.
 * GM1S globals: 0x70a4f6ee, 0x701aea62/66, 0x701aea80/81, 0x70a6958c/8e, 0x70a0b914.
 */
/* @refactored GM5:0x4035f0fe GM1S:0x4035133b */
u32 gm_adj_handle_step_result(void)
{
    if (RAM_S16(0x7bfd4a1au) != 1) {
        RAM_U8(0x70a68fbau) = 1u;
    }
    RAM_U8(0x701aeee6u) = 0u;
    RAM_U8(0x701aeeeau) = (RAM_S16(0x7bfd4a1eu) == 5) ? 0u : 0xfu;

    u8 raw_result = RAM_U8(0x70a83712u);
    if (raw_result == 1u) {
        RAM_U8(0x701aef05u) = 0u;
        RAM_U8(0x701aef04u) = 3u;
        gm_adj_apply_result_state(3u);
        RAM_U8(0x70a1fa20u) = 0xbu;
        return gm_adj_post_ui_state(0xbu);
    }

    u32 mapped_res = gm_adj_map_result_code(raw_result) & 0xffu;
    u8 item = RAM_U8(0x70a83710u);
    u32 expected = gm_adj_get_item_field(item, 7u) & 0xffffu;
    u32 display_code;

    if (mapped_res == expected) {
        if (item == 0x40u || item == 0x19u || item == 0x0cu ||
            item == 0x23u || item == 0x44u || item == 0x50u || item == 0x65u) {
            RAM_U8(0x701aef04u) = 3u;
        } else {
            RAM_U8(0x701aef04u) = 1u;
        }

        display_code = RAM_U16(0x7bfde7e0u);
        if (display_code == 0u) {
            u32 action = gm_adj_select_fallback_action(0u);
            gm_adj_dispatch_fallback_action(action);
            RAM_U8(0x70a1fa20u) = 0xbu;
            return 0xbu;
        }
        if (item == 0x11u || item == 0x17u || item == 0x46u || item == 0x4du) {
            display_code = RAM_U16(0x7bfde7eeu);
        } else if (item == 0x19u) {
            display_code = RAM_U16(0x7bfde7e2u);
        }
    } else {
        RAM_U8(0x701aef05u) = 0u;
        RAM_U8(0x701aef04u) = 3u;
        if (item == 0x11u || item == 0x17u || item == 0x46u || item == 0x4du) {
            display_code = RAM_U16(0x7bfde7f2u);
        } else if (item == 0x12u || item == 0x6bu) {
            display_code = RAM_U16(0x7bfde7e8u);
        } else {
            display_code = RAM_U16(0x7bfde7e2u);
        }
    }

    gm_adj_schedule_result_display(display_code);
    RAM_U8(0x70a1fa20u) = 0xbu;
    return 0xbu;
}

/* Completes an active adjustment step, clearing pending events (1, 0x3a, 0x3f),
 * running either the phase-3 result evaluator or phase-4 error transition, and
 * posting the resulting UI state update.
 * GM5 globals: 0x701aeee4/e6/ea, 0x701aef04/05, 0x70a8370f/10, 0x70a68fba, 0x70a1fa20.
 * GM1S globals: 0x701aea60/62/66, 0x701aea80/81, 0x70a6958b/8c, 0x70a4f6ee, 0x70a0b914.
 */
/* @refactored GM5:0x4035f324 GM1S:0x40351561 */
u32 gm_adj_finish_step_and_notify(void)
{
    RAM_U8(0x701aeee4u) = 0u;
    gm_adj_clear_event_flag(1u);
    gm_adj_clear_event_flag(0x3au);
    gm_adj_clear_event_flag(0x3fu);

    u32 next_ui_state;
    if (RAM_S8(0x70a8370fu) == 3) {
        u16 save_mode = RAM_U16(0x7bfd4a1eu);
        if (save_mode != 5u && save_mode != 4u) {
            gm_save_action_request(1u);
        }
        next_ui_state = gm_adj_handle_step_result();
    } else {
        RAM_U8(0x701aef05u) = 0u;
        if (RAM_S16(0x7bfd4a1au) != 1) {
            RAM_U8(0x70a68fbau) = 3u;
        }
        u32 apply_arg = 0u;
        if ((gm_adj_is_normal_save_mode() & 0xffu) != 0u) {
            apply_arg = gm_save_action_request(1u);
        }
        gm_adj_apply_result_state(apply_arg);
        RAM_U8(0x701aeee6u) = 1u;
        RAM_U8(0x701aef04u) = 2u;
        RAM_S8(0x70a8370fu) = 4;
        RAM_U8(0x701aeeeau) = (u8)gm_adj_get_item_error_code(RAM_U8(0x70a83710u));
        next_ui_state = 0xbu;
        RAM_U8(0x70a1fa20u) = 0xbu;
    }

    return gm_adj_post_ui_state(next_ui_state);
}

/* Dispatches entry into the current adjustment item (RAM_U8(0x70a83710)):
 * probes a 32-slot open-addressing handler hash table (GM5: 0x4061d648..0x4061d747,
 * GM1S: 0x40603a0c..0x40603b0b) for items 2..0x75; if no custom handler matches,
 * populates the default adjustment command packet and runs the 3-stage init pipeline.
 */
/* @refactored GM5:0x4035f87b GM1S:0x40351ab8 */
u32 gm_adj_dispatch_item_entry(void)
{
    u32 table_base = RAM_U32(0x70a83708u);
    u8 target_item = RAM_U8(0x70a83710u);
    u32 entry_id = 0u;
    u8 idx = 0u;

    do {
        entry_id = RAM_U16(table_base + (u32)idx * 0x10u);
        if (entry_id == target_item) {
            break;
        }
        idx++;
    } while (idx < 0x40u);

    if (idx == 0xffu) {
        return entry_id;
    }

    u32 item = RAM_U8(0x70a83710u);
    if (item > 1u && item < 0x76u) {
        u32 key = item - 1u;
        u32 hash_base = 0x4061d648u;
        u32 hash_last = 0x4061d747u;
        u32 slot_addr = hash_base + (key & 0x1fu) * 8u;

        for (;;) {
            u32 slot_key = RAM_U32(slot_addr);
            if (slot_key == key) {
                lumix_u32_fn2_t handler = (lumix_u32_fn2_t)(uintptr_t)RAM_U32(slot_addr + 4u);
                return handler(slot_key, key);
            }
            if (slot_key == 0u) {
                break;
            }
            slot_addr += 8u;
            if (slot_addr > hash_last) {
                slot_addr = hash_base;
            }
        }
    }

    RAM_U8(0x7bfb0a3au) = 0u;
    RAM_U8(0x70a8370fu) = 1u;
    RAM_U8(0x701aeee4u) = 1u;

    u32 desc = table_base + (u32)idx * 0x10u;
    RAM_U8(0x702fd8e4u)  = RAM_U8(desc + 7u);
    RAM_U8(0x702fd8e5u)  = RAM_U8(desc + 6u);
    RAM_U8(0x702fd8e6u)  = 0u;
    RAM_U8(0x70a83746u)  = 0u;
    RAM_U16(0x70a8370cu) = RAM_U16(desc + 4u);
    RAM_U8(0x701aef04u)  = RAM_U8(desc + 8u);
    RAM_U8(0x70a83711u)  = RAM_U8(desc + 10u);
    RAM_U8(0x70a8372fu)  = RAM_U8(desc + 11u);
    RAM_U8(0x701aeee5u)  = RAM_U8(0x70a83710u);
    RAM_U8(0x701aef05u)  = 0u;
    RAM_U8(0x701aefe0u)  = 0u;
    RAM_U8(0x702fd8e9u)  = 0u;
    RAM_U8(0x702fd8eau)  = 0u;
    RAM_U8(0x701aef02u)  = idx;

    u32 stage = gm_adj_init_packet_stage1(0u);
    stage = gm_adj_init_packet_stage2(stage);
    stage = gm_adj_init_packet_stage3(stage);
    return gm_adj_post_ui_state(stage);
}

/* Selects and posts the next adjustment UI state from the current item and error flag.
 * GM5 globals: 0x701adcb1, 0x70a83710, 0x701aeee6, 0x70a1fa20.
 * GM1S globals: 0x701ad82d, 0x70a6958c, 0x701aea62, 0x70a0b914.
 */
/* @refactored GM5:0x4035fcaf GM1S:0x40351eec */
u32 gm_adj_select_next_ui_state(void)
{
    u32 next_state;
    if (RAM_S8(0x701adcb1u) == 1) {
        next_state = 0u;
    } else {
        u8 item = RAM_U8(0x70a83710u);
        if (item == 0xa0u) {
            return gm_adj_post_ui_state(0xa0u);
        }
        if (item == 0x02u || item == 0x16u || item == 0x51u) {
            next_state = (RAM_S8(0x701aeee6u) == 1) ? 0xbu : 0xeu;
        } else if (item == 0xa2u) {
            next_state = 0x11u;
        } else {
            next_state = (RAM_S8(0x701aeee6u) == 1) ? 0xbu : 10u;
        }
    }

    RAM_U8(0x70a1fa20u) = (u8)next_state;
    return gm_adj_post_ui_state(next_state);
}

/* Logs a 4-word trace entry and posts a local B0 reply event (0x1a208) to Pool 3,
 * then increments and returns the packet sequence counter.
 * GM5: timestamp 0x702ffcec, ring_ptr 0x70303cec, msg 0x702fd8e4, seq 0x702fd8ea.
 * GM1S: timestamp 0x702ee818, ring_ptr 0x702f2818, msg 0x702ec5c4, seq 0x702ec5ca.
 */
/* @refactored GM5:0x40360440 GM1S:0x4035267d */
u32 gm_adj_post_b0_reply_event(void)
{
    u32 timestamp = RAM_U32(0x702ffcecu);
    u16 trace_idx = RAM_U16(0x7bfb08a2u);
    u32 trace_addr = RAM_U32(0x70303cecu) + (u32)trace_idx * 4u;

    RAM_U32(trace_addr + 0x00u) = 0x26000000u;
    RAM_U32(trace_addr + 0x04u) = 0x0001a208u;
    RAM_U32(trace_addr + 0x08u) = 0x702fd8e4u;
    RAM_U32(trace_addr + 0x0cu) = timestamp;

    trace_idx = (u16)(trace_idx + 4u);
    if (trace_idx > 0xfffu) {
        trace_idx = 0u;
    }
    RAM_U16(0x7bfb08a2u) = trace_idx;

    gm_pool3_post_event(0x26u, 8u, 8u, 0u, 0x0001a208u, 0x702fd8e4u, 0xffffffffu);

    u32 next_seq = (u32)RAM_U8(0x702fd8eau) + 1u;
    RAM_U8(0x702fd8eau) = (u8)next_seq;
    return next_seq;
}

/* Resets adjustment pending state and display overlay, marking completion slot 0xff.
 * GM5 globals: 0x70a68fba, 0x70a8374d; GM1S globals: 0x70a4f6ee, 0x70a695c9.
 */
/* @refactored GM5:0x4036050a GM1S:0x40352747 */
u32 gm_adj_abort_reset_state(void)
{
    RAM_U8(0x70a68fbau) = 0u;
    gm_adj_reset_display_overlay(0u);
    RAM_U8(0x70a8374du) = 0xffu;
    return 0xffu;
}

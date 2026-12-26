/* Refactored readable C11 module: Panasonic Lumix GX9 Operation Engine Leaves.
 *
 * Covers 73 GX9 ARM/Thumb functions (gx9_operation_engine_leaves cluster,
 * GX9 v1.4 ROM base 0x03e80000):
 *   - Low-level memory zero/copy and IRQ-guarded release primitives
 *   - High-speed lens-mount bus control, frame-rate query, and EEPROM flags
 *   - Script sequence command parser, tick sequencer, and peripheral shading LUT
 *   - Lens capability checks, status-buffer clearing, and shading-table upload
 *   - Operation queue table (0x05ecb4f8), 5-slot active bank & 10-slot deferred
 *     ring (0x0621a400), and step-machine launch helpers
 *   - Focus, drive, and iris mode packet setters & multi-axis request coalescers
 *   - Common lifecycle and 4-mode TBB operation state-machine dispatchers
 *     (sync-live, sync-standby, async-normal, async-restricted)
 *   - Subframe timing budget, scheduler priority selection, and VSYNC main tick
 *   - OIS / Dual-IS mode selection, crop sync, and pending reset controllers
 *
 * Descriptive protocol-analysis C11 only; not rebuildable camera firmware.
 */
#include "lumix_usb_common.h"

/* ========================================================================== */
/* Typed Helper Accessors and Struct Layouts (GX9 v1.4 RAM / ROM Map)         */
/* ========================================================================== */

#define RAM_F64(addr)          (*(volatile double *)(uintptr_t)(u32)(addr))
#define FIELD_PTR32(base, off) ((void *)(uintptr_t)FIELD_U32((base), (off)))

typedef struct {
    u32 op_id;            /* +0x00: operation ID (0xff terminates queue table) */
    u32 state;            /* +0x04: 0=idle, 1=queued/pending, 2=active */
    u32 arg1;             /* +0x08: primary argument or completion callback */
    u32 arg2;             /* +0x0c: secondary argument or cancel/abort callback */
    u8  allow_when_idle;  /* +0x10: 1 if enqueue allowed when mount is idle */
    u8  pad[3];           /* +0x11..+0x13 */
} gx9_op_entry_t;

typedef struct {
    u32 op_id;            /* +0x00: deferred operation ID (0 = empty slot) */
    u32 arg1;             /* +0x04: deferred argument 1 / callback */
    u32 arg2;             /* +0x08: deferred argument 2 / callback */
} gx9_op_deferred_entry_t;

typedef struct {
    u16 value;            /* +0x00: register value bits */
    u16 mask;             /* +0x02: inverted clear mask */
} gx9_bus_masked_reg_t;

/* ========================================================================== */
/* GX9 v1.4 Global RAM State and ROM Step-Sequence Table Addresses            */
/* ========================================================================== */

/* Core lens/camera operation contexts */
#define GX9_LENS_CTX_BASE                0x0634fcb8u
#define GX9_LENS_FPS_CTX_PRIMARY         0x063509b4u /* GX9_LENS_CTX_BASE + 0xcfc */
#define GX9_LENS_FPS_CTX_SECONDARY       0x06350a04u /* GX9_LENS_CTX_BASE + 0xd4c */
#define GX9_SHADING_COMP_FLAGS_ADDR      0x06350c5eu /* GX9_LENS_CTX_BASE + 0xfa6 */
#define GX9_SENSOR_CTRL_CTX_BASE         0x06352e08u
#define GX9_SHADING_LUT_WORK_BASE        0x05f7da90u
#define GX9_OIS_CROP_CTRL_CTX_BASE       0x05fa2da0u
#define GX9_OIS_SCALE_CTX_BASE           0x05ec4c28u
#define GX9_MOUNT_LINK_STATE_ADDR        0x05ec5f30u
#define GX9_LENS_STATUS_BUF_PTR_ADDR     0x05ec67d0u
#define GX9_MOUNT_EEPROM_CACHE_BASE      0x05ecd73au
#define GX9_ABORT_MONITOR_ENABLE_ADDR    0x05ece35fu

/* Lens bus & auxiliary flags (0x05ecb200..0x05ecb4bf) */
#define GX9_BUS_STATE_BASE               0x05ecb200u
#define GX9_BUS_RESET_FLAG_ADDR          0x05ecb208u
#define GX9_BUS_MODE_CACHED_ADDR         0x05ecb266u
#define GX9_BUS_OP17_HOOK_CB_ADDR        0x05ecb26cu
#define GX9_BUS_CHUNK_STATUS_ADDR        0x05ecb27eu
#define GX9_LENS_SUBSTATE_BASE           0x05ecb280u
#define GX9_OP11_PENDING_FLAG_ADDR       0x05ecb28du
#define GX9_SHADING_DELAY_CNT_ADDR       0x05ecb2b0u
#define GX9_SYNC_MODE_ACTIVE_ADDR        0x05ecb2c4u
#define GX9_MOUNT_READY_FLAG_ADDR        0x05ecb2c8u
#define GX9_SUBFRAME_OVERRIDE_ADDR       0x05ecb2d0u
#define GX9_MOUNT_DETACH_FLAG_ADDR       0x05ecb2d4u
#define GX9_OIS_UPDATE_REQ_FLAG_ADDR     0x05ecb2dcu
#define GX9_SHADING_REQ_FLAG_ADDR        0x05ecb2ecu
#define GX9_BUS_POLL_SUPPRESS_ADDR       0x05ecb2f4u
#define GX9_DRIVE_BUSY_FLAG_ADDR         0x05ecb2fcu
#define GX9_OIS_CTRL_BASE                0x05ecb300u
#define GX9_FOCUS_DRIVE_ACTIVE_ADDR      0x05ecb304u
#define GX9_SHADING_HOLD_FLAG_ADDR       0x05ecb30cu
#define GX9_OP17_ALLOW_FLAG_ADDR         0x05ecb318u
#define GX9_LENS_CAPS_CTX_BASE           0x05ecb380u
#define GX9_LENS_FW_VER_PTR_ADDR         0x05ecb3f4u
#define GX9_SCRIPT_CTRL_BASE             0x05ecb45cu

/* Operation engine scheduler header (0x05ecb4c0) & queue table (0x05ecb4f8) */
#define GX9_SCHED_BASE                   0x05ecb4c0u
#define GX9_SCHED_MODE_FLAG_07_ADDR      0x05ecb4c7u
#define GX9_SCHED_STEP_STATE_ADDR        0x05ecb4dcu
#define GX9_SCHED_QUEUE_BASE             0x05ecb4f8u

/* Lens communication buffers & active/deferred operation slots (0x06219xxx..0x0621axxx) */
#define GX9_BUS_ERROR_PKT_BASE           0x06219478u
#define GX9_LENS_CMD_PKT_BASE            0x062194a0u
#define GX9_LENS_INFO_PTRS_BASE          0x0621a1a8u
#define GX9_MOUNT_FLAGS_BASE             0x0621a2b8u
#define GX9_SCRIPT_CMD_BUF_BASE          0x0621a358u
#define GX9_ACTIVE_SLOTS_BASE            0x0621a400u /* 5 x 20-byte gx9_op_entry_t */
#define GX9_ACTIVE_SLOT1_BASE            0x0621a414u /* focus coalesced slot */
#define GX9_ACTIVE_SLOT2_BASE            0x0621a428u /* drive coalesced slot */
#define GX9_ACTIVE_SLOT3_BASE            0x0621a43cu /* iris coalesced slot */
#define GX9_ACTIVE_SLOT4_BASE            0x0621a450u /* OIS/flag coalesced slot */
#define GX9_DEFERRED_QUEUE_BASE          0x0621a464u /* 10 x 12-byte deferred entries */

/* Aux/other RAM globals referenced by scheduler/script */
#define GX9_REC_MODE_STATUS_BASE         0x06126b28u
#define GX9_SCRIPT_PAYLOAD_MAGIC         0x193d6800u
#define GX9_SCRIPT_CB_ARG_A              0x0406e147u
#define GX9_SCRIPT_CB_ARG_B              0x0406e1e1u
#define GX9_BUS_ERROR_RECOVERY_CB        0x0411c889u

/* GX9 v1.4 ROM tables: lens shading, frame-rate LUT, and step-machine tables */
#define GX9_ROM_FALLBACK_STATE_ADDR      0x03ea41e2u
#define GX9_ROM_FOCUS_STEP_WORD_ADDR     0x03f0acb4u
#define GX9_ROM_SHADING_CFG_BASE         0x03f0b580u
#define GX9_ROM_FPS_TABLE_BASE           0x0467d29cu
#define GX9_ROM_SHADING_IDX_MAP_BASE     0x0469e9e5u
#define GX9_ROM_SHADING_WEIGHT_BASE      0x0469ea16u
#define GX9_ROM_SHADING_ROW_HDR_A        0x0469ea76u
#define GX9_ROM_SHADING_ROW_HDR_B        0x0469ea94u

/* GX9 v1.4 ROM step-sequence handler tables (NULL-terminated Thumb fn lists) */
#define GX9_STEP_SEQ_CHUNK_XFER          0x0461b2ccu
#define GX9_STEP_SEQ_DETACH_INIT         0x0461b340u
#define GX9_STEP_SEQ_STANDBY_OP07        0x0461b348u
#define GX9_STEP_SEQ_LIVE_OP07           0x0461b358u
#define GX9_STEP_SEQ_ASYNC_OP07          0x0461b36cu
#define GX9_STEP_SEQ_COMMON_OP01         0x0461b3b4u
#define GX9_STEP_SEQ_IDLE_DEFAULT        0x0461b3d4u
#define GX9_STEP_SEQ_COMMON_OP02_04      0x0461b3d8u
#define GX9_STEP_SEQ_OP0B_EXEC           0x0461b5c8u
#define GX9_STEP_SEQ_COMMON_OP03         0x0461f280u
#define GX9_STEP_SEQ_ASYNC_OP1D          0x0461f290u
#define GX9_STEP_SEQ_IDLE_SYNC_END       0x0461f2c4u
#define GX9_STEP_SEQ_OP15_17_FAST        0x0461f2ccu
#define GX9_STEP_SEQ_OP16_STOP           0x0461f2f4u
#define GX9_STEP_SEQ_ASYNC_OP1B          0x0461f344u
#define GX9_STEP_SEQ_ASYNC_OP1C          0x0461f350u
#define GX9_STEP_SEQ_OP1B_1C_ALT         0x0461f35cu
#define GX9_STEP_SEQ_OP1B_1C_STD         0x0461f370u
#define GX9_STEP_SEQ_OP1E_MULTI          0x0461f38cu
#define GX9_STEP_SEQ_OP0C_EXEC           0x0461f3b4u
#define GX9_STEP_SEQ_ASYNC_OP0C          0x0461f438u
#define GX9_STEP_SEQ_RESTRICTED_OP1F     0x0461f48cu
#define GX9_STEP_SEQ_ASYNC_OP1F          0x0461f4b8u
#define GX9_STEP_SEQ_RESTRICTED_OP20     0x0461f4c0u
#define GX9_STEP_SEQ_LIVE_COMMIT         0x0461f4f8u
#define GX9_STEP_SEQ_ASYNC_OP24          0x0461f51cu
#define GX9_STEP_SEQ_STANDBY_OP26        0x0461f528u
#define GX9_STEP_SEQ_ASYNC_OP26          0x0461f530u
#define GX9_STEP_SEQ_STANDBY_OP27_B      0x0461f580u
#define GX9_STEP_SEQ_LIVE_OP27_A         0x0461f5ecu
#define GX9_STEP_SEQ_ASYNC_OP27_B        0x0461f66cu
#define GX9_STEP_SEQ_OP27_A_SHARED       0x0461f6b4u
#define GX9_STEP_SEQ_STANDBY_OP2C        0x0461f6bcu
#define GX9_STEP_SEQ_STANDBY_OP2D        0x0461f6c8u
#define GX9_STEP_SEQ_STANDBY_OP2E        0x0461f6d4u
#define GX9_STEP_SEQ_STANDBY_OP2F        0x0461f6e0u
#define GX9_STEP_SEQ_STANDBY_OP30        0x0461f6e8u
#define GX9_STEP_SEQ_OP3B_SHARED         0x0461f6f0u
#define GX9_STEP_SEQ_LIVE_OP42           0x0461f6f8u
#define GX9_STEP_SEQ_STANDBY_OP29        0x0461f72cu
#define GX9_STEP_SEQ_ASYNC_OP29          0x0461f758u
#define GX9_STEP_SEQ_OP39_SHARED         0x0461f79cu
#define GX9_STEP_SEQ_OP3A_SHARED         0x0461f7a4u
#define GX9_STEP_SEQ_ABORT_EXEC          0x0461f7b8u
#define GX9_STEP_SEQ_OP43_SHARED         0x0461f7d8u
#define GX9_STEP_SEQ_OP44_SHARED         0x0461f7f4u
#define GX9_STEP_SEQ_STANDBY_OP36        0x0461f800u
#define GX9_STEP_SEQ_STANDBY_OP37        0x0461f814u

/* ========================================================================== */
/* External Firmware & Architecture Declarations                              */
/* ========================================================================== */

extern void gx9_arch_enable_irq(void);
extern void gx9_arch_preload_data(const void *addr);

extern u32  gx9_ext_ois_is_still_active(void);                            /* 0x03ff44ce */
extern u32  gx9_ext_bus_get_mode(void);                                   /* 0x04037dc8 */
extern u32  gx9_ext_bus_read_status_flags(u32 arg);                       /* 0x04037fbc */
extern u32  gx9_ext_bus_write_masked_reg(const gx9_bus_masked_reg_t *r);  /* 0x04037fc4 */
extern void gx9_ext_bus_prepare_rx(void);                                 /* 0x0403839c */
extern void gx9_ext_bus_prepare_tx(void);                                 /* 0x04038530 */
extern u32  gx9_ext_bus_submit_error_pkt(u32 a0, u32 a1, u32 a2, u32 a3); /* 0x040387a4 */
extern void gx9_ext_bus_handle_op18_sync(u32 flag, u32 ctx);              /* 0x04038928 */
extern u32  gx9_ext_bus_update_sync_timing(u32 mode_id);                  /* 0x04038a5c */
extern u32  gx9_ext_bus_query_mode_for_op(u32 op_id);                     /* 0x04039bde */
extern u32  gx9_ext_shading_is_lens_valid(void);                          /* 0x040a31b4 */
extern void gx9_ext_shading_lock_prepare(u32 arg);                        /* 0x040a3650 */
extern u32  gx9_ext_vsync_check_remaining_us(s32 budget_us);              /* 0x040b1f4a */
extern u32  gx9_ext_op_clear_active_slots(void);                          /* 0x0411c614 */
extern u32  gx9_ext_op_enqueue_simple(u32 op_id);                         /* 0x0411c7ca */
extern u32  gx9_ext_op_complete_current(void);                            /* 0x0411c8ac */
extern u32  gx9_ext_op_run_step_machine(u32 sched_base, u32 bus_base);    /* 0x0411c8fe */
extern u32  gx9_ext_op_is_fast_comm_mode(u32 comm_mode);                  /* 0x0411d0b0 */
extern u32  gx9_ext_op_is_high_speed_eligible(void);                      /* 0x0411de38 */
extern u32  gx9_ext_ois_is_override_active(void);                         /* 0x0411e2d0 */
extern void gx9_ext_mount_eeprom_read(u32 bank, u32 off, void *dst);      /* 0x0412bd4a */
extern void gx9_ext_mount_eeprom_write(u32 bank, u32 off, void *src);     /* 0x0412be00 */
extern u32  gx9_ext_sensor_is_video_mode(void);                           /* 0x0418161e */
extern u32  gx9_ext_shading_decode_block(u32 grp, u32 ch, u32 dst_addr);  /* 0x041830ce */
extern void gx9_ext_shading_upload_plane(u32 src, u32 dst, u32 plane_id); /* 0x0418322e */
extern u32  gx9_ext_ois_is_movie_active(void);                            /* 0x0418391e */
extern void gx9_ext_ois_mark_dirty_and_enqueue(void);                     /* 0x0418421c */
extern void gx9_ext_shading_compute_curve(u16 *curve_out);                /* 0x0418593c */
extern u32  gx9_ext_fps_use_dynamic_query(void);                          /* 0x041aed58 */
extern u32  gx9_ext_fps_query_dynamic(u32 ctx, u32 *hz_out, u32 *aux);    /* 0x041aed60 */
extern u32  gx9_ext_irq_disable_save(void);                               /* 0x041b1b4c */
extern void gx9_ext_sync_obj_release_core(u32 obj);                       /* 0x041b1ba4 */
extern u32  gx9_ext_sync_obj_get_result(u32 obj);                         /* 0x041b1bd4 */
extern void gx9_ext_memcpy_bytes(u32 dst, u32 src, u32 len);              /* 0x041b1cb0 */
extern u32  gx9_ext_ois_get_stabilizer_mode(void);                        /* 0x041c413c */
extern void gx9_ext_shading_get_sensor_info(u8 *info_out, u32 flags);     /* 0x041f84ee */

/* ========================================================================== */
/* Internal Forward Declarations                                              */
/* ========================================================================== */

u32 gx9_op_fast_memzero(u32 dst_addr, u32 byte_len);
u32 gx9_op_bus_is_high_speed_ready(u32 arg);
u32 gx9_op_bus_poll_and_dispatch_packet(void);
u32 gx9_op_bus_set_transfer_mode(u32 mode);
u32 gx9_op_bus_set_script_hook(u32 hook_val);
u32 gx9_op_lens_prepare_chunk_and_run(void);
u32 gx9_op_check_mount_eeprom_flag(void);
u32 gx9_op_get_sensor_drive_mode(void);
u32 gx9_op_query_frame_rate_hz(u32 fps_ctx_addr);
u32 gx9_op_script_parse_command_entry(u32 out_cmd_addr, u32 entry_addr);
u32 gx9_op_script_tick_sequencer(void);
u32 gx9_op_update_peripheral_shading_lut(u32 arg);
u32 gx9_op_is_af_override_active(void);
u32 gx9_op_clear_lens_status_buffers(void);
u32 gx9_op_toggle_lens_shading_table_upload(void);
u32 gx9_op_queue_find_index(u32 op_id);
u32 gx9_op_queue_validate_enqueue_index(u32 op_id);
u32 gx9_op_queue_cancel_all_pending(void);
u32 gx9_op_is_immediate_dispatch_allowed(u32 op_id);
u32 gx9_op_queue_submit_request(u32 op_id, u32 arg1, u32 arg2);
u32 gx9_op_queue_get_entry_state(u32 op_id);
u32 gx9_op_scheduler_has_pending_work(void);
u32 gx9_op_active_slots_invoke_callbacks_and_clear(void);
u32 gx9_op_step_machine_start_sequence(u32 seq_table_addr);
u32 gx9_op_slot0_invoke_and_clear_callbacks(void);
u32 gx9_op_bus_mode_changed_for_request(u32 op_id);
u32 gx9_op_focus_set_mode_1(void);
u32 gx9_op_focus_set_mode_2(void);
u32 gx9_op_focus_set_mode_3(void);
u32 gx9_op_focus_set_mode_4(void);
u32 gx9_op_focus_set_mode_5(void);
u32 gx9_op_focus_set_mode_6(void);
u32 gx9_op_focus_set_mode_idle(void);
u32 gx9_op_drive_set_mode_1(void);
u32 gx9_op_drive_set_mode_2(void);
u32 gx9_op_drive_set_mode_idle(void);
u32 gx9_op_iris_set_mode_1(void);
u32 gx9_op_iris_set_mode_2(void);
u32 gx9_op_iris_set_mode_3(void);
u32 gx9_op_iris_set_mode_idle(void);
u32 gx9_op_iris_set_mode_hold(void);
u32 gx9_op_queue_cancel_focus_range(void);
u32 gx9_op_coalesce_focus_requests(void);
u32 gx9_op_coalesce_iris_requests(void);
u32 gx9_op_coalesce_ois_flag_requests(void);
u32 gx9_op_coalesce_drive_requests(void);
u32 gx9_op_dispatch_common_lifecycle_ops(void);
u32 gx9_op_dispatch_sync_live_ops(void);
u32 gx9_op_dispatch_sync_standby_ops(void);
u32 gx9_op_dispatch_async_normal_ops(void);
u32 gx9_op_dispatch_async_restricted_ops(void);
u32 gx9_op_check_subframe_timing_budget(u32 subframe_idx);
u32 gx9_op_select_next_pending_entry(u32 subframe_idx);
u32 gx9_op_dispatch_next_queued_op(u32 subframe_idx);
u32 gx9_op_compute_subframe_period(void);
u32 gx9_op_update_high_speed_sync_state(void);
u32 gx9_op_is_subframe_dispatch_allowed(u32 subframe_idx);
u32 gx9_op_poll_bus_sync_packet(u32 subframe_idx);
u32 gx9_op_trigger_abort_sequence(void);
u32 gx9_op_dispatch_priority_slot0(void);
u32 gx9_op_poll_shading_table_ready(void);
u32 gx9_op_compute_active_subframe_count(void);
u32 gx9_op_ois_process_pending_reset(void);
u32 gx9_op_ois_update_mode_and_crop(void);
u32 gx9_op_ois_check_trigger_and_queue(void);

/* Shared inline helper: write 2-bit lens bus sync mode via 0x04037dd4 pattern */
static inline u32 gx9_bus_write_sync_mode_bits(u32 mode_bits)
{
    gx9_bus_masked_reg_t cmd;
    cmd.value = (u16)(mode_bits & 0x3u);
    cmd.mask = 0xfffcu;
    return gx9_ext_bus_write_masked_reg(&cmd);
}

/* Shared inline helper: copy a 20-byte operation entry into an active slot */
static inline void gx9_op_copy_entry(gx9_op_entry_t *dst, const gx9_op_entry_t *src)
{
    dst->op_id = src->op_id;
    dst->state = src->state;
    dst->arg1 = src->arg1;
    dst->arg2 = src->arg2;
    dst->allow_when_idle = src->allow_when_idle;
}

/* Shared inline helper: tail crop-mode reset (inlined 0x04139374) */
static inline u32 gx9_ois_reset_crop_scale(void)
{
    RAM_F64(GX9_OIS_SCALE_CTX_BASE + 0x90u) = 1.0;
    u32 target_addr = RAM_U32(GX9_OIS_SCALE_CTX_BASE + 0x3cu);
    RAM_S32(target_addr + 0x88u) = (s32)(1048576.0 * 1.0);
    return target_addr;
}

/* ========================================================================== */
/* Section 1: Low-Level Memory & Interrupt Primitives                         */
/* ========================================================================== */

/* @refactored GX9:0x041b1bec */
u32 gx9_op_atomic_release_and_restore_irq(u32 sync_obj)
{
    u32 prev_irq_masked = gx9_ext_irq_disable_save();
    gx9_ext_sync_obj_release_core(sync_obj);
    u32 result = gx9_ext_sync_obj_get_result(sync_obj);
    if (prev_irq_masked == 0u) {
        gx9_arch_enable_irq();
    }
    return result;
}

/* @refactored GX9:0x041b4cb4 */
u32 gx9_op_fast_memzero(u32 dst_addr, u32 byte_len)
{
    u32 cur = dst_addr;
    u32 rem = byte_len;

    while (rem >= 32u) {
        RAM_U32(cur + 0x00u) = 0u;
        RAM_U32(cur + 0x04u) = 0u;
        RAM_U32(cur + 0x08u) = 0u;
        RAM_U32(cur + 0x0cu) = 0u;
        RAM_U32(cur + 0x10u) = 0u;
        RAM_U32(cur + 0x14u) = 0u;
        RAM_U32(cur + 0x18u) = 0u;
        RAM_U32(cur + 0x1cu) = 0u;
        cur += 32u;
        rem -= 32u;
    }
    if ((rem & 16u) != 0u) {
        RAM_U32(cur + 0x00u) = 0u;
        RAM_U32(cur + 0x04u) = 0u;
        RAM_U32(cur + 0x08u) = 0u;
        RAM_U32(cur + 0x0cu) = 0u;
        cur += 16u;
    }
    if ((rem & 8u) != 0u) {
        RAM_U32(cur + 0x00u) = 0u;
        RAM_U32(cur + 0x04u) = 0u;
        cur += 8u;
    }
    if ((rem & 4u) != 0u) {
        RAM_U32(cur) = 0u;
        cur += 4u;
    }
    if ((rem & 3u) == 0u) {
        return cur;
    }
    if ((rem & 2u) != 0u) {
        RAM_U16(cur) = 0u;
        cur += 2u;
    }
    if ((rem & 1u) != 0u) {
        RAM_U8(cur) = 0u;
        cur += 1u;
    }
    return cur;
}

/* @refactored GX9:0x041b4d08 */
u32 gx9_op_fast_memcpy(u32 dst_addr, u32 src_addr, u32 byte_len)
{
    u32 dst = dst_addr;
    u32 src = src_addr;
    u32 rem = byte_len;

    if (rem >= 32u) {
        while (rem >= 160u) {
            gx9_arch_preload_data(PTR32(src + 0x80u));
            u32 w0 = RAM_U32(src + 0x00u);
            u32 w1 = RAM_U32(src + 0x04u);
            u32 w2 = RAM_U32(src + 0x08u);
            u32 w3 = RAM_U32(src + 0x0cu);
            u32 w4 = RAM_U32(src + 0x10u);
            u32 w5 = RAM_U32(src + 0x14u);
            u32 w6 = RAM_U32(src + 0x18u);
            u32 w7 = RAM_U32(src + 0x1cu);
            src += 32u;
            RAM_U32(dst + 0x00u) = w0;
            RAM_U32(dst + 0x04u) = w1;
            RAM_U32(dst + 0x08u) = w2;
            RAM_U32(dst + 0x0cu) = w3;
            RAM_U32(dst + 0x10u) = w4;
            RAM_U32(dst + 0x14u) = w5;
            RAM_U32(dst + 0x18u) = w6;
            RAM_U32(dst + 0x1cu) = w7;
            dst += 32u;
            rem -= 32u;
        }
        while (rem >= 32u) {
            u32 w0 = RAM_U32(src + 0x00u);
            u32 w1 = RAM_U32(src + 0x04u);
            u32 w2 = RAM_U32(src + 0x08u);
            u32 w3 = RAM_U32(src + 0x0cu);
            u32 w4 = RAM_U32(src + 0x10u);
            u32 w5 = RAM_U32(src + 0x14u);
            u32 w6 = RAM_U32(src + 0x18u);
            u32 w7 = RAM_U32(src + 0x1cu);
            src += 32u;
            RAM_U32(dst + 0x00u) = w0;
            RAM_U32(dst + 0x04u) = w1;
            RAM_U32(dst + 0x08u) = w2;
            RAM_U32(dst + 0x0cu) = w3;
            RAM_U32(dst + 0x10u) = w4;
            RAM_U32(dst + 0x14u) = w5;
            RAM_U32(dst + 0x18u) = w6;
            RAM_U32(dst + 0x1cu) = w7;
            dst += 32u;
            rem -= 32u;
        }
    }
    if ((rem & 16u) != 0u) {
        u32 w0 = RAM_U32(src + 0x00u);
        u32 w1 = RAM_U32(src + 0x04u);
        u32 w2 = RAM_U32(src + 0x08u);
        u32 w3 = RAM_U32(src + 0x0cu);
        src += 16u;
        RAM_U32(dst + 0x00u) = w0;
        RAM_U32(dst + 0x04u) = w1;
        RAM_U32(dst + 0x08u) = w2;
        RAM_U32(dst + 0x0cu) = w3;
        dst += 16u;
    }
    if ((rem & 8u) != 0u) {
        u32 w0 = RAM_U32(src + 0x00u);
        u32 w1 = RAM_U32(src + 0x04u);
        src += 8u;
        RAM_U32(dst + 0x00u) = w0;
        RAM_U32(dst + 0x04u) = w1;
        dst += 8u;
    }
    if ((rem & 4u) != 0u) {
        RAM_U32(dst) = RAM_U32(src);
        src += 4u;
        dst += 4u;
    }
    if ((rem & 3u) == 0u) {
        return dst;
    }
    u16 tail_h = 0u;
    u8 tail_b = 0u;
    if ((rem & 2u) != 0u) {
        tail_h = RAM_U16(src);
        src += 2u;
    }
    if ((rem & 1u) != 0u) {
        tail_b = RAM_U8(src);
    }
    if ((rem & 2u) != 0u) {
        RAM_U16(dst) = tail_h;
        dst += 2u;
    }
    if ((rem & 1u) != 0u) {
        RAM_U8(dst) = tail_b;
        dst += 1u;
    }
    return dst;
}

/* ========================================================================== */
/* Section 2: Lens Bus, Frame-Rate & Hardware Helper Leaves                   */
/* ========================================================================== */

/* @refactored GX9:0x04037d78 */
u32 gx9_op_bus_is_high_speed_ready(u32 arg)
{
    u32 flags = gx9_ext_bus_read_status_flags(arg);
    return (flags & 0x3fu) >> 5;
}

/* @refactored GX9:0x040388fc */
u32 gx9_op_bus_poll_and_dispatch_packet(void)
{
    u32 bus_mode = gx9_ext_bus_get_mode();
    if (bus_mode == 0u) {
        return gx9_bus_write_sync_mode_bits(3u);
    }
    return bus_mode;
}

/* @refactored GX9:0x04038cd2 */
u32 gx9_op_bus_set_transfer_mode(u32 mode)
{
    RAM_U8(GX9_BUS_STATE_BASE + 0x05u) = (u8)mode;
    return mode;
}

/* @refactored GX9:0x04038dac */
u32 gx9_op_bus_set_script_hook(u32 hook_val)
{
    RAM_U32(GX9_BUS_STATE_BASE + 0x2cu) = hook_val;
    return hook_val;
}

/* @refactored GX9:0x0403ac40 */
u32 gx9_op_lens_prepare_chunk_and_run(void)
{
    u32 src_cursor = RAM_U32(GX9_LENS_CTX_BASE + 0xc54u);
    gx9_ext_memcpy_bytes(GX9_LENS_CTX_BASE + 0xc5cu, src_cursor, 0x20u);
    RAM_U32(GX9_LENS_CTX_BASE + 0xc54u) = src_cursor + 0x20u;
    RAM_S32(GX9_LENS_CTX_BASE + 0xc58u) -= 0x40;
    RAM_U8(GX9_LENS_CTX_BASE + 0xc7cu) = 0u;
    RAM_U8(GX9_BUS_CHUNK_STATUS_ADDR) = 0u;
    return gx9_op_step_machine_start_sequence(GX9_STEP_SEQ_CHUNK_XFER);
}

/* @refactored GX9:0x0412caec */
u32 gx9_op_check_mount_eeprom_flag(void)
{
    if (RAM_U8(GX9_MOUNT_EEPROM_CACHE_BASE + 7u) == 0u) {
        gx9_ext_mount_eeprom_read(0x0cu, 0x0cu, PTR32(GX9_MOUNT_EEPROM_CACHE_BASE + 6u));
        RAM_U8(GX9_MOUNT_EEPROM_CACHE_BASE + 7u) =
            (u8)(RAM_U8(GX9_MOUNT_EEPROM_CACHE_BASE + 6u) & 0xdfu);
        gx9_ext_mount_eeprom_write(0x0cu, 0x0cu, PTR32(GX9_MOUNT_EEPROM_CACHE_BASE + 7u));
        RAM_U8(GX9_MOUNT_EEPROM_CACHE_BASE + 7u) = 1u;
    }
    return (RAM_U8(GX9_MOUNT_EEPROM_CACHE_BASE + 6u) & 0x20u) != 0u ? 1u : 0u;
}

/* @refactored GX9:0x0418161a */
u32 gx9_op_get_sensor_drive_mode(void)
{
    return (u32)RAM_U8(GX9_SENSOR_CTRL_CTX_BASE + 0x10eu);
}

/* @refactored GX9:0x041aedbe */
u32 gx9_op_query_frame_rate_hz(u32 fps_ctx_addr)
{
    const u16 *fps_table = U16_PTR(GX9_ROM_FPS_TABLE_BASE);
    if (fps_ctx_addr == 0u) {
        return (u32)fps_table[0];
    }
    if (gx9_ext_fps_use_dynamic_query() == 0u) {
        s32 idx = RAM_S32(fps_ctx_addr + 0x24u);
        return (u32)fps_table[idx];
    }
    u32 hz_out = 0u;
    u32 aux_out = 0u;
    if (gx9_ext_fps_query_dynamic(fps_ctx_addr, &hz_out, &aux_out) == 0u) {
        return gx9_op_query_frame_rate_hz(fps_ctx_addr);
    }
    return hz_out;
}

/* ========================================================================== */
/* Section 3: Script Sequence Playback & Peripheral Shading Compensation      */
/* ========================================================================== */

/* @refactored GX9:0x0406dec0 */
u32 gx9_op_script_parse_command_entry(u32 out_cmd_addr, u32 entry_addr)
{
    const u8 *entry = U8_PTR(entry_addr);
    RAM_U16(GX9_SCRIPT_CTRL_BASE + 4u) = 0u;
    gx9_ext_bus_prepare_rx();
    gx9_ext_bus_prepare_tx();

    if (entry[7] == 1u) {
        gx9_op_bus_set_transfer_mode(0u);
    } else if (entry[7] == 2u) {
        gx9_op_bus_set_transfer_mode(1u);
    }

    gx9_op_fast_memzero(out_cmd_addr, 0x28u);

    RAM_U16(out_cmd_addr + 0x04u) = read_be16(entry + 1);
    RAM_U16(out_cmd_addr + 0x06u) = read_le16(entry + 3);
    RAM_U32(out_cmd_addr + 0x08u) = GX9_SCRIPT_CTRL_BASE + 4u;
    u16 payload_len = read_le16(entry + 9);
    RAM_U16(out_cmd_addr + 0x12u) = payload_len;
    RAM_U32(out_cmd_addr + 0x14u) = entry_addr + 0x0bu;
    RAM_U32(out_cmd_addr + 0x0cu) = GX9_SCRIPT_PAYLOAD_MAGIC;
    return (u32)payload_len;
}

/* @refactored GX9:0x0406e15c */
u32 gx9_op_script_tick_sequencer(void)
{
    u32 state = (u32)RAM_U8(GX9_SCRIPT_CTRL_BASE);
    if (state != 2u) {
        return state;
    }

    u16 wait_ticks = RAM_U16(GX9_SCRIPT_CTRL_BASE + 2u);
    if (wait_ticks != 0u) {
        u32 next_ticks = (u32)(wait_ticks - 1u);
        RAM_U16(GX9_SCRIPT_CTRL_BASE + 2u) = (u16)next_ticks;
        return next_ticks;
    }

    if (RAM_U32(GX9_SCRIPT_CTRL_BASE + 0x0cu) == 1u) {
        return 1u;
    }

    u32 cursor = RAM_U32(GX9_SCRIPT_CTRL_BASE + 0x14u);
    u32 end_ptr = RAM_U32(GX9_SCRIPT_CTRL_BASE + 0x10u);
    if (cursor == end_ptr) {
        gx9_op_bus_set_script_hook(0u);
        RAM_U8(GX9_SCRIPT_CTRL_BASE) = 3u;
        return 0u;
    }

    u8 opcode = RAM_U8(cursor);
    if (opcode != 0u) {
        u32 payload_len = gx9_op_script_parse_command_entry(
            GX9_SCRIPT_CMD_BUF_BASE, cursor - 1u);
        RAM_U32(GX9_SCRIPT_CTRL_BASE + 0x14u) = cursor + payload_len + 10u;
        RAM_U32(GX9_SCRIPT_CTRL_BASE + 0x0cu) = 1u;
        return gx9_op_queue_submit_request(0x3au, GX9_SCRIPT_CB_ARG_B, GX9_SCRIPT_CB_ARG_A);
    }

    u8 ctrl_type = RAM_U8(cursor + 1u);
    if (ctrl_type == 1u) {
        u16 delay = RAM_U16(cursor + 2u);
        RAM_U16(GX9_SCRIPT_CTRL_BASE + 2u) = delay;
        if (delay != 0u) {
            RAM_U16(GX9_SCRIPT_CTRL_BASE + 2u) = (u16)(delay - 1u);
        }
    } else if (ctrl_type == 0u) {
        gx9_op_bus_set_script_hook(0u);
        RAM_U8(GX9_SCRIPT_CTRL_BASE) = 3u;
    }

    u32 next_cursor = RAM_U32(GX9_SCRIPT_CTRL_BASE + 0x14u) + 4u;
    RAM_U32(GX9_SCRIPT_CTRL_BASE + 0x14u) = next_cursor;
    return next_cursor;
}

/* @refactored GX9:0x040a36c8 */
u32 gx9_op_update_peripheral_shading_lut(u32 arg)
{
    u16 radial_curve[20];
    u8 sensor_info[8];

    gx9_ext_shading_lock_prepare(arg);
    gx9_ext_shading_get_sensor_info(sensor_info, 1u);

    u32 lut_base = GX9_SHADING_LUT_WORK_BASE;
    bool disable_shading = false;
    if ((RAM_U16(GX9_ROM_SHADING_CFG_BASE) & 0x33u) == 0u) {
        disable_shading = true;
    } else if (gx9_ext_shading_is_lens_valid() == 0u) {
        disable_shading = true;
    } else if (RAM_U8(GX9_SENSOR_CTRL_CTX_BASE + 0x90u) == 0u &&
               RAM_U8(GX9_SENSOR_CTRL_CTX_BASE + 0x91u) == 0u) {
        disable_shading = true;
    }

    if (disable_shading) {
        RAM_U16(GX9_SHADING_COMP_FLAGS_ADDR) =
            (u16)(RAM_U16(GX9_LENS_CTX_BASE + 0xfa6u) & 0xfffcu);
        RAM_U32(lut_base + 0x3f4u) = 1u;
        RAM_U16(lut_base + 0xa60u) = 0x3fffu;
        RAM_U16(lut_base + 0xa62u) = 0x3fffu;
        RAM_U16(lut_base + 0x3f8u) = 0x3fffu;
        RAM_U16(lut_base + 0x3fau) = 0x3fffu;
        return 0u;
    }

    RAM_U16(GX9_SHADING_COMP_FLAGS_ADDR) =
        (u16)(RAM_U16(GX9_LENS_CTX_BASE + 0xfa6u) | 2u);
    RAM_U16(lut_base + 0xa60u) = 0x3fffu;
    RAM_U16(lut_base + 0xa62u) = 0x3fffu;
    RAM_U16(lut_base + 0xa98u) = 0x71u;

    for (u32 i = 0u; i < 14u; i++) {
        RAM_U16(lut_base + 0xa64u + i * 2u) = RAM_U16(GX9_ROM_SHADING_ROW_HDR_A + i * 2u);
    }
    RAM_U16(lut_base + 0xa9au) = 0x75u;
    for (u32 i = 0u; i < 10u; i++) {
        RAM_U16(lut_base + 0xa82u + i * 2u) = RAM_U16(GX9_ROM_SHADING_ROW_HDR_B + i * 2u);
    }

    RAM_U32(lut_base + 0xa9cu) = 0u;
    RAM_U32(lut_base + 0xaa0u) = 1u;
    RAM_U32(lut_base + 0xaa4u) = 2u;
    RAM_U32(lut_base + 0xaa8u) = 3u;
    RAM_U32(lut_base + 0xaacu) = 2u;
    RAM_U32(lut_base + 0xab0u) = 1u;
    RAM_U16(lut_base + 0xab4u) = RAM_U16(GX9_ROM_SHADING_CFG_BASE + 4u);
    RAM_U16(lut_base + 0xabcu) = 1u;
    RAM_U16(lut_base + 0xabeu) = 0u;
    RAM_U32(lut_base + 0xab8u) = 2u;
    RAM_U32(lut_base + 0x10c4u) = 2u;
    RAM_U32(lut_base + 0x450u) = 2u;
    RAM_U32(lut_base + 0xa5cu) = 2u;

    if (RAM_U32(GX9_LENS_CTX_BASE + 0x578u) == 1u) {
        gx9_ext_shading_compute_curve(radial_curve);
    } else {
        for (u32 i = 0u; i < 16u; i++) {
            radial_curve[i] = RAM_U16(GX9_LENS_CTX_BASE + 0xb54u + i * 2u);
        }
        u16 tail_val = RAM_U16(GX9_LENS_CTX_BASE + 0xb72u);
        for (u32 i = 16u; i < 20u; i++) {
            radial_curve[i] = tail_val;
        }
    }

    RAM_U16(GX9_SHADING_COMP_FLAGS_ADDR) =
        (u16)(RAM_U16(GX9_LENS_CTX_BASE + 0xfa6u) | 1u);
    u16 gain_scale = RAM_U16(GX9_ROM_SHADING_CFG_BASE + 2u);

    /* Populate upper-left quadrant (8 rows x 6 cols) across all 4 Bayer planes */
    for (u32 row = 0u; row < 8u; row++) {
        for (u32 col = 0u; col < 6u; col++) {
            if (row == 7u && col == 5u) {
                RAM_U16(lut_base + 0xb76u) = 0x400u;
                RAM_U16(lut_base + 0xcf6u) = 0x400u;
                RAM_U16(lut_base + 0xe76u) = 0x400u;
                RAM_U16(lut_base + 0xff6u) = 0x400u;
            } else {
                u32 idx = RAM_U8(GX9_ROM_SHADING_IDX_MAP_BASE + col * 8u + row);
                u32 weight = RAM_U16(GX9_ROM_SHADING_WEIGHT_BASE + col * 16u + row * 2u);
                s32 interp;
                if (idx < 19u) {
                    interp = (s32)(weight * radial_curve[idx + 1u] +
                                   (0x400u - weight) * radial_curve[idx]);
                } else {
                    interp = (s32)(weight * radial_curve[19] +
                                   (0x400u - weight) * radial_curve[18]);
                }
                u32 gain = (u32)(interp >> 10);
                if (gain > 0x8000u) {
                    gain = 0x8000u;
                } else if (gain < 0x2000u) {
                    gain = 0x2000u;
                }
                if (gain_scale < 0x100u) {
                    gain = (((gain - 0x2000u) * (u32)gain_scale) >> 8) + 0x2000u;
                }
                gain >>= 3;
                if (gain > 0xfffu) {
                    gain = 0xfffu;
                }
                u32 cell = lut_base + row * 0x18u + col * 2u;
                RAM_U16(cell + 0xac4u) = (u16)gain;
                RAM_U16(cell + 0xc44u) = (u16)gain;
                RAM_U16(cell + 0xdc4u) = (u16)gain;
                RAM_U16(cell + 0xf44u) = (u16)gain;
            }
        }
    }

    /* Mirror vertically into lower 7 rows (rows 8..14 from rows 6..0) */
    for (u32 row = 0u; row < 7u; row++) {
        for (u32 col = 0u; col < 6u; col++) {
            u32 src_cell = lut_base + (6u - row) * 0x18u + col * 2u;
            u32 dst_cell = lut_base + row * 0x18u + col * 2u;
            RAM_U16(dst_cell + 0xb84u) = RAM_U16(src_cell + 0xac4u);
            RAM_U16(dst_cell + 0xd04u) = RAM_U16(src_cell + 0xc44u);
            RAM_U16(dst_cell + 0xe84u) = RAM_U16(src_cell + 0xdc4u);
            RAM_U16(dst_cell + 0x1004u) = RAM_U16(src_cell + 0xf44u);
        }
    }

    /* Mirror horizontally across all 15 rows (cols 6..10 from cols 4..0) */
    for (u32 row = 0u; row < 15u; row++) {
        u32 row_base = lut_base + row * 0x18u;
        for (u32 col = 0u; col < 5u; col++) {
            u32 src_cell = row_base + (4u - col) * 2u;
            u32 dst_cell = row_base + col * 2u;
            RAM_U16(dst_cell + 0xad0u) = RAM_U16(src_cell + 0xac4u);
            RAM_U16(dst_cell + 0xc50u) = RAM_U16(src_cell + 0xc44u);
            RAM_U16(dst_cell + 0xdd0u) = RAM_U16(src_cell + 0xdc4u);
            RAM_U16(dst_cell + 0xf50u) = RAM_U16(src_cell + 0xf44u);
        }
    }

    RAM_U32(lut_base + 0xac0u) = 2u;
    RAM_U32(lut_base + 0x458u) = 2u;
    return 5u;
}

/* ========================================================================== */
/* Section 4: Lens Capability, Status Buffers & Shading-Table Upload          */
/* ========================================================================== */

/* @refactored GX9:0x0417fa16 */
u32 gx9_op_is_af_override_active(void)
{
    if (RAM_U32(GX9_LENS_SUBSTATE_BASE + 0x44u) != 1u) {
        return 0u;
    }
    u32 fw_ver_addr = RAM_U32(GX9_LENS_CAPS_CTX_BASE + 0x74u);
    if (RAM_U16(fw_ver_addr) <= 0x1209u) {
        return 0u;
    }
    u32 cap_table = RAM_U32(GX9_LENS_INFO_PTRS_BASE);
    if ((RAM_U16(cap_table + 2u) & 0x1000u) == 0u) {
        return 0u;
    }
    return 1u;
}

/* @refactored GX9:0x0417fa3e */
u32 gx9_op_clear_lens_status_buffers(void)
{
    u32 status_base = RAM_U32(GX9_LENS_STATUS_BUF_PTR_ADDR);
    for (u32 i = 0u; i < 6u; i++) {
        RAM_U8(status_base + 0x04u + i) = 0u;
    }
    u32 end_addr = status_base + 0x34u;
    for (u32 i = 0u; i < 14u; i++) {
        RAM_U8(end_addr) = 0u;
        end_addr += 1u;
    }
    return end_addr;
}

/* @refactored GX9:0x04183378 */
u32 gx9_op_toggle_lens_shading_table_upload(void)
{
    u32 work_buf = RAM_U32(GX9_LENS_CTX_BASE + 0x4b0u);
    u32 cap_table = RAM_U32(GX9_LENS_INFO_PTRS_BASE);
    u32 group_count = (u32)RAM_U8(cap_table + 0x2fu) + 1u;
    u8 phase = RAM_U8(GX9_LENS_SUBSTATE_BASE + 0x17u);

    if (phase == 0u) {
        RAM_U8(GX9_LENS_SUBSTATE_BASE + 0x17u) = 1u;
        u32 plane0_dst = RAM_U32(GX9_LENS_CTX_BASE + 0x4b4u);
        u32 plane1_dst = RAM_U32(GX9_LENS_CTX_BASE + 0x4b8u);
        for (u32 grp = 0u; grp < group_count; grp++) {
            for (u32 ch = 0u; ch < 4u; ch++) {
                if (gx9_ext_shading_decode_block(grp & 0xffu, ch & 0xffu, work_buf) != 0u) {
                    return 0xffu;
                }
                gx9_ext_shading_upload_plane(work_buf, plane0_dst, 0u);
                plane0_dst += 0x24u;
                gx9_ext_shading_upload_plane(work_buf, plane1_dst, 1u);
                plane1_dst += 0x24u;
                work_buf += 8u;
            }
        }
    } else if (phase == 1u) {
        RAM_U8(GX9_LENS_SUBSTATE_BASE + 0x17u) = 0u;
        u32 plane5_dst = RAM_U32(GX9_LENS_CTX_BASE + 0x4c4u);
        for (u32 grp = 0u; grp < group_count; grp++) {
            for (u32 ch = 0u; ch < 4u; ch++) {
                gx9_ext_shading_upload_plane(work_buf, plane5_dst, 5u);
                plane5_dst += 0x24u;
                work_buf += 8u;
            }
        }
    }
    return (u32)RAM_U8(GX9_LENS_SUBSTATE_BASE + 0x17u);
}

/* ========================================================================== */
/* Section 5: Operation Queue, Deferred Ring & Scheduler State Helpers        */
/* ========================================================================== */

/* @refactored GX9:0x0411e31a */
u32 gx9_op_queue_find_index(u32 op_id)
{
    u32 target = op_id;
    gx9_op_entry_t *queue = (gx9_op_entry_t *)PTR32(GX9_SCHED_QUEUE_BASE);

    for (;;) {
        for (u32 idx = 0u; queue[idx].op_id != 0xffu; idx++) {
            if (queue[idx].op_id == target) {
                return idx;
            }
        }
        /* Fallback sentinel: search for op_id 0 (entry 0) if not found */
        target = 0u;
    }
}

/* @refactored GX9:0x0411e338 */
u32 gx9_op_queue_validate_enqueue_index(u32 op_id)
{
    u32 idx = gx9_op_queue_find_index(op_id) & 0xffu;

    if (op_id == 6u) {
        u32 link_state = RAM_U32(GX9_MOUNT_LINK_STATE_ADDR);
        if (link_state != 1u && link_state != 3u && link_state != 4u) {
            return idx;
        }
        return 0xffu;
    }

    if (op_id == 4u || op_id == 1u) {
        u32 link_state = RAM_U32(GX9_MOUNT_LINK_STATE_ADDR);
        if (link_state == 3u || link_state == 1u) {
            return 0xffu;
        }
    }

    if (RAM_U32(GX9_MOUNT_READY_FLAG_ADDR) == 0u) {
        gx9_op_entry_t *queue = (gx9_op_entry_t *)PTR32(GX9_SCHED_QUEUE_BASE);
        if (queue[idx].allow_when_idle != 1u) {
            return 0xffu;
        }
    } else if (RAM_U8(GX9_SCHED_BASE + 3u) == 1u) {
        u32 op38_idx = gx9_op_queue_find_index(0x38u);
        if ((s32)op38_idx < (s32)idx) {
            return 0xffu;
        }
    }
    return idx;
}

/* @refactored GX9:0x0411c5ec */
u32 gx9_op_queue_complete_entry(u32 slot_addr)
{
    gx9_op_entry_t *slot = (gx9_op_entry_t *)PTR32(slot_addr);
    gx9_op_entry_t *queue = (gx9_op_entry_t *)PTR32(GX9_SCHED_QUEUE_BASE);
    u32 idx = gx9_op_queue_find_index(slot->op_id);

    queue[idx].state = 0u;
    queue[idx].arg1 = 0u;
    queue[idx].arg2 = 0u;

    slot->op_id = 0u;
    slot->state = 0u;
    slot->arg1 = 0u;
    slot->arg2 = 0u;
    return 0u;
}

/* @refactored GX9:0x0411c664 */
u32 gx9_op_queue_cancel_all_pending(void)
{
    gx9_op_entry_t *queue = (gx9_op_entry_t *)PTR32(GX9_SCHED_QUEUE_BASE);

    /* Skip index 0 (sentinel slot); cancel all entries from index 1 to 0xff */
    for (u32 idx = 1u; queue[idx].op_id != 0xffu; idx++) {
        if (queue[idx].state == 1u && queue[idx].arg2 != 0u) {
            lumix_void_fn_t cancel_cb = (lumix_void_fn_t)(uintptr_t)queue[idx].arg2;
            cancel_cb();
        }
        queue[idx].state = 0u;
        queue[idx].arg1 = 0u;
        queue[idx].arg2 = 0u;
    }
    return 0xffu;
}

/* @refactored GX9:0x0411c68a */
u32 gx9_op_deferred_queue_clear(void)
{
    gx9_op_deferred_entry_t *ring =
        (gx9_op_deferred_entry_t *)PTR32(GX9_DEFERRED_QUEUE_BASE);
    for (u32 i = 0u; i < 10u; i++) {
        ring[i].op_id = 0u;
        ring[i].arg1 = 0u;
        ring[i].arg2 = 0u;
    }
    return 10u;
}

/* @refactored GX9:0x0411c6b4 */
u32 gx9_op_scheduler_reset_state(void)
{
    RAM_U32(GX9_SCHED_BASE + 0x18u) = GX9_STEP_SEQ_IDLE_DEFAULT;
    RAM_U32(GX9_SCHED_STEP_STATE_ADDR) = 0xffu;
    RAM_U8(GX9_SCHED_BASE + 0x04u) = 1u;
    RAM_U8(GX9_LENS_CTX_BASE + 0xc2du) = 0u;
    RAM_U8(GX9_SCHED_BASE + 0x05u) = 0u;
    RAM_U8(GX9_SCHED_BASE + 0x06u) = 0u;
    RAM_U8(GX9_SCHED_MODE_FLAG_07_ADDR) = 0u;
    RAM_U8(GX9_SCHED_BASE + 0x03u) = 0u;
    return GX9_SCHED_BASE;
}

/* @refactored GX9:0x0411c6d6 */
u32 gx9_op_queue_is_op38_pending(void)
{
    gx9_op_entry_t *queue = (gx9_op_entry_t *)PTR32(GX9_SCHED_QUEUE_BASE);
    u32 idx = gx9_op_queue_find_index(0x38u);
    return (queue[idx].state != 0u) ? 1u : 0u;
}

/* @refactored GX9:0x0411c6f2 */
u32 gx9_op_is_immediate_dispatch_allowed(u32 op_id)
{
    if (((RAM_U8(GX9_LENS_CTX_BASE + 0x45du) & 1u) == 0u) &&
        (RAM_U8(GX9_LENS_CTX_BASE + 0xc44u) == 0u)) {
        return 1u;
    }

    switch (op_id) {
    case 0x06u:
    case 0x07u:
    case 0x08u:
    case 0x09u:
    case 0x10u:
    case 0x15u:
    case 0x16u:
    case 0x17u:
    case 0x18u:
    case 0x1du:
    case 0x1fu:
    case 0x20u:
    case 0x21u:
    case 0x22u:
    case 0x23u:
    case 0x25u:
    case 0x32u:
    case 0x33u:
    case 0x34u:
    case 0x35u:
    case 0x42u:
        return 1u;
    default:
        return 0u;
    }
}

/* @refactored GX9:0x0411c760 */
u32 gx9_op_queue_submit_request(u32 op_id, u32 arg1, u32 arg2)
{
    if (gx9_op_is_immediate_dispatch_allowed(op_id) == 0u) {
        gx9_op_deferred_entry_t *ring =
            (gx9_op_deferred_entry_t *)PTR32(GX9_DEFERRED_QUEUE_BASE);
        for (u32 i = 0u; i < 10u; i++) {
            if (ring[i].op_id == 0u) {
                RAM_U8(GX9_SCHED_BASE) = 1u;
                ring[i].op_id = op_id;
                ring[i].arg1 = arg1;
                ring[i].arg2 = arg2;
                return 0u;
            }
        }
    }

    u32 idx = gx9_op_queue_validate_enqueue_index(op_id);
    if (idx == 0xffu) {
        return 1u;
    }
    gx9_op_entry_t *queue = (gx9_op_entry_t *)PTR32(GX9_SCHED_QUEUE_BASE);
    queue[idx].state = 1u;
    queue[idx].arg1 = arg1;
    queue[idx].arg2 = arg2;
    return 0u;
}

/* @refactored GX9:0x0411c7d0 */
u32 gx9_op_deferred_queue_flush(void)
{
    if (RAM_U8(GX9_SCHED_BASE) != 1u) {
        return GX9_SCHED_BASE;
    }

    RAM_U8(GX9_SCHED_BASE) = 0u;
    gx9_op_deferred_entry_t *ring =
        (gx9_op_deferred_entry_t *)PTR32(GX9_DEFERRED_QUEUE_BASE);
    gx9_op_entry_t *queue = (gx9_op_entry_t *)PTR32(GX9_SCHED_QUEUE_BASE);
    u32 last_cleared_ptr = 0u;

    for (u32 i = 0u; i < 10u; i++) {
        last_cleared_ptr = 0u;
        if (ring[i].op_id != 0u) {
            u32 idx = gx9_op_queue_find_index(ring[i].op_id) & 0xffu;
            queue[idx].state = 1u;
            queue[idx].arg1 = ring[i].arg1;
            queue[idx].arg2 = ring[i].arg2;
            ring[i].op_id = 0u;
            ring[i].arg1 = 0u;
            ring[i].arg2 = 0u;
            last_cleared_ptr = GX9_DEFERRED_QUEUE_BASE + i * 0x0cu;
        }
    }
    return last_cleared_ptr;
}

/* @refactored GX9:0x0411c828 */
u32 gx9_op_queue_get_entry_state(u32 op_id)
{
    gx9_op_entry_t *queue = (gx9_op_entry_t *)PTR32(GX9_SCHED_QUEUE_BASE);
    u32 idx = gx9_op_queue_find_index(op_id);
    return queue[idx].state;
}

/* @refactored GX9:0x0411c83c */
u32 gx9_op_scheduler_has_pending_work(void)
{
    if (RAM_S16(GX9_REC_MODE_STATUS_BASE + 0x210u) == 1) {
        return 1u;
    }
    if (RAM_U8(GX9_SCHED_MODE_FLAG_07_ADDR) == 1u &&
        RAM_U8(GX9_SCHED_BASE + 0x01u) == 1u &&
        RAM_U8(GX9_LENS_CTX_BASE + 0xc2eu) == 0u) {
        return 0u;
    }

    gx9_op_entry_t *queue = (gx9_op_entry_t *)PTR32(GX9_SCHED_QUEUE_BASE);
    for (u32 idx = 0u; queue[idx].op_id != 0xffu; idx++) {
        if (queue[idx].state != 0u) {
            return 1u;
        }
    }
    return 0u;
}

/* @refactored GX9:0x0411c93e */
u32 gx9_op_active_slots_invoke_callbacks_and_clear(void)
{
    gx9_op_entry_t *slots = (gx9_op_entry_t *)PTR32(GX9_ACTIVE_SLOTS_BASE);
    for (u32 i = 0u; i < 5u; i++) {
        if (slots[i].arg2 != 0u) {
            lumix_void_fn_t cb = (lumix_void_fn_t)(uintptr_t)slots[i].arg2;
            cb();
        }
    }
    return gx9_ext_op_clear_active_slots();
}

/* @refactored GX9:0x0411c980 */
u32 gx9_op_step_machine_start_sequence(u32 seq_table_addr)
{
    RAM_U8(GX9_BUS_STATE_BASE + 0x07u) = 1u;
    RAM_U32(GX9_SCHED_BASE + 0x18u) = seq_table_addr;
    return gx9_ext_op_run_step_machine(GX9_SCHED_BASE, GX9_BUS_STATE_BASE);
}

/* @refactored GX9:0x0411d130 */
u32 gx9_op_slot0_invoke_and_clear_callbacks(void)
{
    gx9_op_entry_t *slot0 = (gx9_op_entry_t *)PTR32(GX9_ACTIVE_SLOTS_BASE);
    if (slot0->arg1 != 0u) {
        lumix_void_fn_t cb = (lumix_void_fn_t)(uintptr_t)slot0->arg1;
        cb();
        slot0->arg1 = 0u;
        if (slot0->arg2 != 0u) {
            slot0->arg2 = 0u;
        }
    }
    return 0u;
}

/* @refactored GX9:0x0411d14e */
u32 gx9_op_bus_mode_changed_for_request(u32 op_id)
{
    u32 new_mode = gx9_ext_bus_query_mode_for_op(op_id);
    if (new_mode == (u32)RAM_U8(GX9_BUS_MODE_CACHED_ADDR)) {
        return 0u;
    }
    return 1u;
}

/* ========================================================================== */
/* Section 6: Focus, Zoom, Iris & Drive Packet Parameter Setters              */
/* ========================================================================== */

/* @refactored GX9:0x0411c996 */
u32 gx9_op_focus_set_mode_1(void)
{
    u32 fw_ver_addr = RAM_U32(GX9_LENS_FW_VER_PTR_ADDR);
    RAM_U8(GX9_LENS_CTX_BASE + 0x58au) = (RAM_U16(fw_ver_addr) < 0x121au) ? 1u : 0x21u;
    RAM_U16(GX9_LENS_CMD_PKT_BASE + 0x06u) = RAM_U16(GX9_LENS_CTX_BASE + 0x41cu);
    RAM_U16(GX9_LENS_CMD_PKT_BASE + 0x08u) = RAM_U16(GX9_LENS_CTX_BASE + 0x41eu);
    return GX9_LENS_CMD_PKT_BASE;
}

/* @refactored GX9:0x0411c9ca */
u32 gx9_op_focus_set_mode_2(void)
{
    u32 fw_ver_addr = RAM_U32(GX9_LENS_FW_VER_PTR_ADDR);
    RAM_U8(GX9_LENS_CTX_BASE + 0x58au) = (RAM_U16(fw_ver_addr) < 0x121au) ? 2u : 0x22u;
    RAM_U16(GX9_LENS_CMD_PKT_BASE + 0x06u) = RAM_U16(GX9_LENS_CTX_BASE + 0x412u);
    RAM_U16(GX9_LENS_CMD_PKT_BASE + 0x08u) = RAM_U16(GX9_LENS_CTX_BASE + 0x414u);
    return GX9_LENS_CMD_PKT_BASE;
}

/* @refactored GX9:0x0411ca28 */
u32 gx9_op_focus_set_mode_3(void)
{
    u32 fw_ver_addr = RAM_U32(GX9_LENS_FW_VER_PTR_ADDR);
    RAM_U8(GX9_LENS_CTX_BASE + 0x58au) = (RAM_U16(fw_ver_addr) < 0x121au) ? 3u : 0x23u;
    RAM_U16(GX9_LENS_CMD_PKT_BASE + 0x06u) = RAM_U16(GX9_LENS_CTX_BASE + 0x410u);

    u8 ctrl_flags = RAM_U8(GX9_LENS_CTX_BASE + 0x590u);
    if (RAM_U8(GX9_LENS_CTX_BASE + 0x416u) == 1u) {
        ctrl_flags |= 1u;
    } else {
        ctrl_flags &= 0xfeu;
    }
    RAM_U8(GX9_LENS_CTX_BASE + 0x590u) = ctrl_flags;
    RAM_U16(GX9_LENS_CMD_PKT_BASE + 0x08u) = (u16)ctrl_flags;
    return (u32)ctrl_flags;
}

/* @refactored GX9:0x0411ca74 */
u32 gx9_op_focus_set_mode_4(void)
{
    u32 fw_ver_addr = RAM_U32(GX9_LENS_FW_VER_PTR_ADDR);
    RAM_U8(GX9_LENS_CTX_BASE + 0x58au) = (RAM_U16(fw_ver_addr) < 0x121au) ? 4u : 0x24u;
    RAM_U16(GX9_LENS_CMD_PKT_BASE + 0x06u) = RAM_U16(GX9_LENS_CTX_BASE + 0x410u);
    RAM_U16(GX9_LENS_CMD_PKT_BASE + 0x08u) = RAM_U16(GX9_LENS_CTX_BASE + 0x418u);
    return GX9_LENS_CMD_PKT_BASE;
}

/* @refactored GX9:0x0411caa8 */
u32 gx9_op_focus_set_mode_5(void)
{
    u32 fw_ver_addr = RAM_U32(GX9_LENS_FW_VER_PTR_ADDR);
    RAM_U8(GX9_LENS_CTX_BASE + 0x58au) = (RAM_U16(fw_ver_addr) < 0x121au) ? 5u : 0x25u;
    RAM_U16(GX9_LENS_CMD_PKT_BASE + 0x06u) = RAM_U16(GX9_LENS_CTX_BASE + 0x420u);
    RAM_U16(GX9_LENS_CMD_PKT_BASE + 0x08u) = (u16)RAM_U8(GX9_LENS_CTX_BASE + 0x590u);
    return GX9_LENS_CMD_PKT_BASE;
}

/* @refactored GX9:0x0411cadc */
u32 gx9_op_focus_set_mode_6(void)
{
    u32 fw_ver_addr = RAM_U32(GX9_LENS_FW_VER_PTR_ADDR);
    RAM_U8(GX9_LENS_CTX_BASE + 0x58au) = (RAM_U16(fw_ver_addr) < 0x121au) ? 6u : 0x26u;
    RAM_U16(GX9_LENS_CMD_PKT_BASE + 0x06u) = (u16)RAM_U8(GX9_LENS_CTX_BASE + 0x594u);
    RAM_U16(GX9_LENS_CMD_PKT_BASE + 0x08u) = 0u;
    return GX9_LENS_CMD_PKT_BASE;
}

/* @refactored GX9:0x0411e436 */
u32 gx9_op_focus_set_mode_idle(void)
{
    RAM_U8(GX9_LENS_CTX_BASE + 0x58au) = 0xffu;
    RAM_U16(GX9_LENS_CMD_PKT_BASE + 0x06u) = 0u;
    RAM_U16(GX9_LENS_CMD_PKT_BASE + 0x08u) = 0u;
    return GX9_LENS_CMD_PKT_BASE;
}

/* @refactored GX9:0x0411e448 */
u32 gx9_op_drive_set_mode_1(void)
{
    RAM_U8(GX9_LENS_CTX_BASE + 0x58bu) = 1u;
    return 1u;
}

/* @refactored GX9:0x0411e452 */
u32 gx9_op_drive_set_mode_2(void)
{
    RAM_U8(GX9_LENS_CTX_BASE + 0x58bu) = 2u;
    return 2u;
}

/* @refactored GX9:0x0411e45c */
u32 gx9_op_drive_set_mode_idle(void)
{
    RAM_U8(GX9_LENS_CTX_BASE + 0x58bu) = 0xffu;
    return 0xffu;
}

/* @refactored GX9:0x0411e466 */
u32 gx9_op_iris_set_mode_1(void)
{
    RAM_U8(GX9_LENS_CTX_BASE + 0x58cu) = 1u;
    u8 val = RAM_U8(GX9_LENS_CTX_BASE + 0x440u);
    RAM_U16(GX9_LENS_CTX_BASE + 0x58eu) = (u16)val;
    return (u32)val;
}

/* @refactored GX9:0x0411e47a */
u32 gx9_op_iris_set_mode_2(void)
{
    RAM_U8(GX9_LENS_CTX_BASE + 0x58cu) = 2u;
    u16 val = RAM_U16(GX9_LENS_CTX_BASE + 0x442u);
    RAM_U16(GX9_LENS_CTX_BASE + 0x58eu) = val;
    return (u32)val;
}

/* @refactored GX9:0x0411e48e */
u32 gx9_op_iris_set_mode_3(void)
{
    RAM_U8(GX9_LENS_CTX_BASE + 0x58cu) = 3u;
    u8 val = RAM_U8(GX9_LENS_CTX_BASE + 0x597u);
    RAM_U16(GX9_LENS_CTX_BASE + 0x58eu) = (u16)val;
    return (u32)val;
}

/* @refactored GX9:0x0411e4a2 */
u32 gx9_op_iris_set_mode_idle(void)
{
    RAM_U8(GX9_LENS_CTX_BASE + 0x58cu) = 0xffu;
    RAM_U16(GX9_LENS_CTX_BASE + 0x58eu) = 0u;
    return 0u;
}

/* @refactored GX9:0x0411e4b2 */
u32 gx9_op_iris_set_mode_hold(void)
{
    RAM_U8(GX9_LENS_CTX_BASE + 0x58cu) = 0xfeu;
    RAM_U16(GX9_LENS_CTX_BASE + 0x58eu) = 0u;
    return 0u;
}

/* @refactored GX9:0x0411e4c2 */
u32 gx9_op_queue_cancel_focus_range(void)
{
    gx9_op_entry_t *queue = (gx9_op_entry_t *)PTR32(GX9_SCHED_QUEUE_BASE);
    u32 start_idx = gx9_op_queue_find_index(0x1fu) & 0xffu;
    u32 end_idx = gx9_op_queue_find_index(0x25u) & 0xffu;
    u32 last_result = end_idx;

    for (u32 idx = start_idx; idx <= end_idx; idx = (idx + 1u) & 0xffu) {
        u32 st = queue[idx].state;
        last_result = st;
        if (st == 1u) {
            last_result = 0u;
            if (queue[idx].arg2 != 0u) {
                lumix_u32_fn0_t cancel_cb = (lumix_u32_fn0_t)(uintptr_t)queue[idx].arg2;
                last_result = cancel_cb();
            }
            queue[idx].state = 0u;
            queue[idx].arg1 = 0u;
            queue[idx].arg2 = 0u;
        }
    }
    return last_result;
}

/* ========================================================================== */
/* Section 7: Multi-Axis Operation Coalescers                                 */
/* ========================================================================== */

/* @refactored GX9:0x0411cc32 */
u32 gx9_op_coalesce_focus_requests(void)
{
    gx9_op_entry_t *queue = (gx9_op_entry_t *)PTR32(GX9_SCHED_QUEUE_BASE);
    u32 chosen_idx;

    if (queue[gx9_op_queue_find_index(0x1fu)].state == 1u) {
        chosen_idx = gx9_op_queue_find_index(0x1fu) & 0xffu;
        gx9_op_focus_set_mode_3();
    } else if (queue[gx9_op_queue_find_index(0x20u)].state == 1u) {
        chosen_idx = gx9_op_queue_find_index(0x20u) & 0xffu;
        gx9_op_focus_set_mode_4();
    } else if (queue[gx9_op_queue_find_index(0x21u)].state == 1u) {
        chosen_idx = gx9_op_queue_find_index(0x21u) & 0xffu;
        gx9_op_focus_set_mode_1();
    } else if (queue[gx9_op_queue_find_index(0x22u)].state == 1u) {
        chosen_idx = gx9_op_queue_find_index(0x22u) & 0xffu;
        gx9_op_focus_set_mode_2();
    } else if (queue[gx9_op_queue_find_index(0x23u)].state == 1u) {
        chosen_idx = gx9_op_queue_find_index(0x23u) & 0xffu;
        gx9_op_focus_set_mode_5();
    } else if (queue[gx9_op_queue_find_index(0x25u)].state == 1u) {
        chosen_idx = gx9_op_queue_find_index(0x25u) & 0xffu;
        gx9_op_focus_set_mode_idle();
    } else {
        return 0u;
    }

    if (chosen_idx == 0u) {
        return 0u;
    }
    gx9_op_copy_entry((gx9_op_entry_t *)PTR32(GX9_ACTIVE_SLOT1_BASE), &queue[chosen_idx]);
    return 1u;
}

/* @refactored GX9:0x0411cd2c */
u32 gx9_op_coalesce_iris_requests(void)
{
    gx9_op_entry_t *queue = (gx9_op_entry_t *)PTR32(GX9_SCHED_QUEUE_BASE);
    u32 chosen_idx;

    if (queue[gx9_op_queue_find_index(0x2cu)].state == 1u) {
        chosen_idx = gx9_op_queue_find_index(0x2cu) & 0xffu;
        gx9_op_iris_set_mode_1();
    } else if (queue[gx9_op_queue_find_index(0x2du)].state == 1u) {
        chosen_idx = gx9_op_queue_find_index(0x2du) & 0xffu;
        gx9_op_iris_set_mode_2();
    } else if (queue[gx9_op_queue_find_index(0x2eu)].state == 1u) {
        chosen_idx = gx9_op_queue_find_index(0x2eu) & 0xffu;
        gx9_op_iris_set_mode_3();
    } else if (queue[gx9_op_queue_find_index(0x2fu)].state == 1u) {
        chosen_idx = gx9_op_queue_find_index(0x2fu) & 0xffu;
        gx9_op_iris_set_mode_idle();
    } else if (queue[gx9_op_queue_find_index(0x30u)].state == 1u) {
        chosen_idx = gx9_op_queue_find_index(0x30u) & 0xffu;
        gx9_op_iris_set_mode_hold();
    } else {
        return 0u;
    }

    if (chosen_idx == 0u) {
        return 0u;
    }
    gx9_op_copy_entry((gx9_op_entry_t *)PTR32(GX9_ACTIVE_SLOT3_BASE), &queue[chosen_idx]);
    return 1u;
}

/* @refactored GX9:0x0411ce2c */
u32 gx9_op_coalesce_ois_flag_requests(void)
{
    gx9_op_entry_t *queue = (gx9_op_entry_t *)PTR32(GX9_SCHED_QUEUE_BASE);
    u32 chosen_idx;
    u16 ctrl_word;

    if (queue[gx9_op_queue_find_index(0x32u)].state == 1u) {
        chosen_idx = gx9_op_queue_find_index(0x32u) & 0xffu;
        RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) =
            (u8)((RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) & 0xfdu) | 1u);
        ctrl_word = (u16)(RAM_U16(GX9_LENS_CTX_BASE + 0xc42u) | 0x1010u);
    } else if (queue[gx9_op_queue_find_index(0x33u)].state == 1u) {
        chosen_idx = gx9_op_queue_find_index(0x33u) & 0xffu;
        RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) &= 0xfcu;
        ctrl_word = (u16)(RAM_U16(GX9_LENS_CTX_BASE + 0xc42u) & 0xefefu);
    } else if (queue[gx9_op_queue_find_index(0x34u)].state == 1u) {
        chosen_idx = gx9_op_queue_find_index(0x34u) & 0xffu;
        RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) =
            (u8)((RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) | 1u) & 0xfdu);
        ctrl_word = (u16)(RAM_U16(GX9_LENS_CTX_BASE + 0xc42u) & 0xffefu);
    } else if (queue[gx9_op_queue_find_index(0x35u)].state == 1u) {
        chosen_idx = gx9_op_queue_find_index(0x35u) & 0xffu;
        RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) =
            (u8)((RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) & 0xfeu) & 0xfdu);
        ctrl_word = (u16)(RAM_U16(GX9_LENS_CTX_BASE + 0xc42u) & 0xffefu);
    } else {
        return 0u;
    }

    RAM_U16(GX9_LENS_CTX_BASE + 0xc42u) = ctrl_word;
    if (chosen_idx == 0u) {
        return 0u;
    }
    gx9_op_copy_entry((gx9_op_entry_t *)PTR32(GX9_ACTIVE_SLOT4_BASE), &queue[chosen_idx]);
    return 1u;
}

/* @refactored GX9:0x0411cf3a */
u32 gx9_op_coalesce_drive_requests(void)
{
    gx9_op_entry_t *queue = (gx9_op_entry_t *)PTR32(GX9_SCHED_QUEUE_BASE);
    u32 chosen_idx;

    if (queue[gx9_op_queue_find_index(0x26u)].state == 1u) {
        chosen_idx = gx9_op_queue_find_index(0x26u) & 0xffu;
        u32 cap_table = RAM_U32(GX9_LENS_INFO_PTRS_BASE);
        if ((RAM_U8(cap_table) & 0x20u) == 0u) {
            gx9_op_drive_set_mode_2();
        } else {
            gx9_op_drive_set_mode_1();
        }
    } else if (queue[gx9_op_queue_find_index(0x29u)].state == 1u) {
        chosen_idx = gx9_op_queue_find_index(0x29u) & 0xffu;
        gx9_op_drive_set_mode_1();
    } else {
        return 0u;
    }

    if (chosen_idx == 0u) {
        return 0u;
    }
    gx9_op_copy_entry((gx9_op_entry_t *)PTR32(GX9_ACTIVE_SLOT2_BASE), &queue[chosen_idx]);
    return 1u;
}

/* ========================================================================== */
/* Section 8: Operation State-Machine Dispatchers                             */
/* ========================================================================== */

/* @refactored GX9:0x0411cfec */
u32 gx9_op_dispatch_common_lifecycle_ops(void)
{
    gx9_op_entry_t *slot0 = (gx9_op_entry_t *)PTR32(GX9_ACTIVE_SLOTS_BASE);
    u32 op_id = slot0->op_id;

    if (RAM_U8(GX9_SCHED_BASE + 0x03u) == 1u) {
        u32 cur_idx = gx9_op_queue_find_index(op_id) & 0xffu;
        u32 op38_idx = gx9_op_queue_find_index(0x38u);
        if ((s32)op38_idx < (s32)cur_idx) {
            return 1u;
        }
    }

    switch (op_id) {
    case 0x01u:
        RAM_U8(GX9_SCHED_BASE + 0x03u) = 1u;
        gx9_op_step_machine_start_sequence(GX9_STEP_SEQ_COMMON_OP01);
        return 1u;

    case 0x02u:
    case 0x04u:
        RAM_U8(GX9_SCHED_BASE + 0x06u) = 1u;
        RAM_U32(GX9_SCHED_STEP_STATE_ADDR) = 0xffu;
        gx9_op_bus_set_transfer_mode(0u);
        gx9_op_step_machine_start_sequence(GX9_STEP_SEQ_COMMON_OP02_04);
        return 1u;

    case 0x03u:
        RAM_U32(GX9_SCHED_STEP_STATE_ADDR) = 0xffu;
        gx9_op_step_machine_start_sequence(GX9_STEP_SEQ_COMMON_OP03);
        return 1u;

    case 0x09u:
        RAM_U8(GX9_SCHED_BASE + 0x08u) = 1u;
        /* fall through to shared mount link reset / detach handling (op 0x06) */
    case 0x06u: {
        u32 link_state = RAM_U32(GX9_MOUNT_LINK_STATE_ADDR);
        if (link_state == 2u) {
            RAM_U32(GX9_MOUNT_DETACH_FLAG_ADDR) = 0u;
            gx9_ext_op_complete_current();
        } else {
            if (link_state == 4u || link_state == 3u) {
                RAM_U32(GX9_MOUNT_DETACH_FLAG_ADDR) = 1u;
            }
            RAM_U32(GX9_SCHED_STEP_STATE_ADDR) = 0xffu;
            if (gx9_op_check_mount_eeprom_flag() == 0u) {
                RAM_U16(GX9_ROM_FALLBACK_STATE_ADDR) = 0xffu;
                RAM_U16(GX9_ROM_FALLBACK_STATE_ADDR + 2u) = 0u;
                RAM_U16(GX9_ROM_FALLBACK_STATE_ADDR + 4u) = 0u;
            }
            gx9_op_step_machine_start_sequence(GX9_STEP_SEQ_DETACH_INIT);
        }
        RAM_U32(GX9_MOUNT_LINK_STATE_ADDR) = 0u;
        return 1u;
    }

    case 0x13u:
        RAM_U8(GX9_SCHED_BASE + 0x04u) = 0u;
        gx9_ext_op_complete_current();
        return 1u;

    case 0x14u:
        RAM_U8(GX9_SCHED_BASE + 0x04u) = 1u;
        gx9_ext_op_complete_current();
        return 1u;

    default:
        return 0u;
    }
}

/* Shared helper for default sync-live idle completion (0x0411d10e) */
static u32 gx9_op_sync_live_finish_or_idle(void)
{
    if (RAM_U8(GX9_SCHED_BASE + 0x01u) != 0u &&
        RAM_U32(GX9_SCHED_BASE + 0x28u) != 0u) {
        return gx9_ext_op_complete_current();
    }
    RAM_U32(GX9_SCHED_BASE + 0x34u) = 1u;
    if (RAM_U8(GX9_SCHED_MODE_FLAG_07_ADDR) == 1u) {
        RAM_U8(GX9_BUS_RESET_FLAG_ADDR) = 1u;
    }
    return gx9_op_step_machine_start_sequence(GX9_STEP_SEQ_IDLE_SYNC_END);
}

/* @refactored GX9:0x0411d164 */
u32 gx9_op_dispatch_sync_live_ops(void)
{
    if (gx9_op_dispatch_common_lifecycle_ops() == 1u) {
        return 1u;
    }

    gx9_op_entry_t *slot0 = (gx9_op_entry_t *)PTR32(GX9_ACTIVE_SLOTS_BASE);
    u32 op_id = slot0->op_id;
    u32 seq_table = GX9_STEP_SEQ_LIVE_COMMIT;

    switch (op_id) {
    case 0x08u:
        RAM_U8(GX9_SCHED_BASE + 0x05u) = 1u;
        /* fall through */
    case 0x07u:
        seq_table = GX9_STEP_SEQ_LIVE_OP07;
        break;

    case 0x38u:
        gx9_op_clear_lens_status_buffers();
        return gx9_op_lens_prepare_chunk_and_run();

    case 0x0bu:
        gx9_op_coalesce_drive_requests();
        gx9_op_coalesce_iris_requests();
        gx9_op_coalesce_ois_flag_requests();
        if (RAM_U32(GX9_LENS_CTX_BASE + 0xc30u) == 1u ||
            gx9_op_is_af_override_active() != 0u) {
            gx9_op_focus_set_mode_idle();
        } else if (RAM_U32(GX9_LENS_CTX_BASE + 0xc30u) == 2u) {
            gx9_op_queue_cancel_focus_range();
            gx9_op_focus_set_mode_6();
        }
        if (RAM_U32(GX9_LENS_CTX_BASE + 0xc30u) == 0u) {
            gx9_op_coalesce_focus_requests();
        }
        seq_table = GX9_STEP_SEQ_OP0B_EXEC;
        break;

    case 0x0cu:
        gx9_op_coalesce_drive_requests();
        gx9_op_coalesce_iris_requests();
        seq_table = GX9_STEP_SEQ_OP0C_EXEC;
        break;

    case 0x0du: {
        gx9_op_coalesce_drive_requests();
        gx9_op_coalesce_iris_requests();
        gx9_op_coalesce_ois_flag_requests();
        u32 step_tbl = RAM_U32(GX9_LENS_INFO_PTRS_BASE + 0x74u);
        u8 step_idx = RAM_U8(GX9_MOUNT_FLAGS_BASE + 0x04u);
        u16 half_step = (u16)(RAM_U16(step_tbl + (u32)step_idx * 2u) >> 1);
        if (RAM_U8(GX9_LENS_CTX_BASE + 0x430u) != 1u) {
            half_step = (u16)(0u - half_step);
        }
        RAM_U8(GX9_LENS_CTX_BASE + 0x58au) = 2u;
        RAM_U16(GX9_LENS_CMD_PKT_BASE + 0x06u) = 0x10aau;
        RAM_U16(GX9_LENS_CMD_PKT_BASE + 0x08u) = half_step;
        RAM_U32(GX9_SHADING_HOLD_FLAG_ADDR) = 1u;
        RAM_U16(GX9_SHADING_DELAY_CNT_ADDR) = 2u;
        break;
    }

    case 0x0eu:
        gx9_op_coalesce_drive_requests();
        gx9_op_coalesce_iris_requests();
        gx9_op_coalesce_ois_flag_requests();
        RAM_U8(GX9_LENS_CTX_BASE + 0x58au) = 4u;
        RAM_U16(GX9_LENS_CMD_PKT_BASE + 0x06u) =
            (RAM_U8(GX9_LENS_CTX_BASE + 0x430u) == 1u) ? 0x7fffu : 0x8000u;
        RAM_U16(GX9_LENS_CMD_PKT_BASE + 0x08u) = RAM_U16(GX9_ROM_FOCUS_STEP_WORD_ADDR);
        RAM_U32(GX9_FOCUS_DRIVE_ACTIVE_ADDR) = 1u;
        break;

    case 0x0fu:
        gx9_op_coalesce_drive_requests();
        gx9_op_coalesce_iris_requests();
        gx9_op_coalesce_ois_flag_requests();
        gx9_op_focus_set_mode_idle();
        RAM_U32(GX9_FOCUS_DRIVE_ACTIVE_ADDR) = 0u;
        break;

    case 0x11u:
        RAM_U8(GX9_OP11_PENDING_FLAG_ADDR) = 1u;
        return gx9_op_sync_live_finish_or_idle();

    case 0x15u:
    case 0x17u: {
        if (op_id == 0x15u || gx9_op_bus_mode_changed_for_request(op_id) != 0u) {
            u32 comm_mode = RAM_U32(GX9_LENS_CTX_BASE + 0xc48u);
            bool use_fast = (gx9_ext_op_is_fast_comm_mode(comm_mode) == 1u);
            if (!use_fast) {
                u32 cap_ptr = RAM_U32(GX9_LENS_INFO_PTRS_BASE + 0xe4u);
                if (comm_mode == 0x13u) {
                    use_fast = (RAM_U8(cap_ptr + 2u) & 0x02u) != 0u;
                } else if (comm_mode == 0x04u) {
                    use_fast = (RAM_U8(cap_ptr) & 0x04u) != 0u;
                }
            }
            seq_table = use_fast ? GX9_STEP_SEQ_OP15_17_FAST : GX9_STEP_SEQ_OP16_STOP;
            break;
        }
        /* fall through to op 0x31 handling */
    }
    case 0x31u:
        if (RAM_U32(GX9_SCHED_BASE + 0x28u) != 0u) {
            return gx9_ext_op_complete_current();
        }
        return gx9_op_sync_live_finish_or_idle();

    case 0x16u:
        if ((RAM_U16(GX9_MOUNT_FLAGS_BASE) & 0x8000u) == 0u) {
            RAM_U8(GX9_LENS_CTX_BASE + 0xc2du) = 0u;
            RAM_U8(GX9_LENS_CTX_BASE + 0x4f3u) = 2u;
            gx9_op_queue_cancel_all_pending();
        }
        seq_table = GX9_STEP_SEQ_OP16_STOP;
        break;

    case 0x18u: {
        u8 flag = RAM_U8(GX9_LENS_CTX_BASE + 0xc2du);
        u32 ctx = GX9_DRIVE_BUSY_FLAG_ADDR;
        if (flag == 1u) {
            RAM_U8(GX9_LENS_CTX_BASE + 0xc2du) = 0u;
            ctx = GX9_LENS_CTX_BASE;
        }
        gx9_ext_bus_handle_op18_sync(flag, ctx);
        u16 drive_state = RAM_U16(GX9_LENS_CTX_BASE + 0xb74u);
        if ((drive_state != 2u && drive_state != 1u) ||
            RAM_U32(GX9_SCHED_BASE + 0x28u) != 0u) {
            return gx9_ext_op_complete_current();
        }
        gx9_op_slot0_invoke_and_clear_callbacks();
        return gx9_op_sync_live_finish_or_idle();
    }

    case 0x1bu:
        RAM_U32(GX9_SCHED_BASE + 0x30u) = 1u;
        /* fall through */
    case 0x1cu: {
        if (op_id == 0x1cu) {
            RAM_U32(GX9_SCHED_BASE + 0x30u) = 0u;
        }
        u32 comm_mode = RAM_U32(GX9_LENS_CTX_BASE + 0xc48u);
        bool use_alt = (gx9_ext_op_is_fast_comm_mode(comm_mode) == 1u);
        if (!use_alt && comm_mode == 0x13u) {
            u32 cap_ptr = RAM_U32(GX9_LENS_INFO_PTRS_BASE + 0xe4u);
            if ((RAM_U8(cap_ptr + 2u) & 0x02u) != 0u) {
                if (gx9_ext_sensor_is_video_mode() == 0u ||
                    op_id != 0x1bu ||
                    gx9_op_get_sensor_drive_mode() != 0x30u) {
                    use_alt = true;
                }
            }
        }
        if (use_alt) {
            if (RAM_S16(GX9_LENS_CTX_BASE + 0xb74u) == 2) {
                gx9_op_coalesce_focus_requests();
                gx9_op_coalesce_drive_requests();
                gx9_op_coalesce_iris_requests();
                gx9_op_coalesce_ois_flag_requests();
            }
            seq_table = GX9_STEP_SEQ_OP1B_1C_ALT;
        } else {
            seq_table = GX9_STEP_SEQ_OP1B_1C_STD;
        }
        break;
    }

    case 0x1du:
    case 0x24u:
    case 0x36u:
    case 0x37u:
    case 0x39u:
    case 0x3bu:
        return gx9_op_active_slots_invoke_callbacks_and_clear();

    case 0x1eu:
        RAM_U8(GX9_SCHED_BASE + 0x09u) = 0u;
        if (gx9_op_coalesce_focus_requests() == 1u) {
            RAM_U8(GX9_SCHED_BASE + 0x09u) = 1u;
        }
        if (gx9_op_coalesce_drive_requests() == 1u) {
            RAM_U8(GX9_SCHED_BASE + 0x09u) = 1u;
        }
        if (gx9_op_coalesce_iris_requests() == 1u) {
            RAM_U8(GX9_SCHED_BASE + 0x09u) = 1u;
        }
        if (gx9_op_coalesce_ois_flag_requests() == 1u) {
            RAM_U8(GX9_SCHED_BASE + 0x09u) = 1u;
        }
        seq_table = GX9_STEP_SEQ_OP1E_MULTI;
        break;

    case 0x1fu:
        gx9_op_coalesce_drive_requests();
        gx9_op_coalesce_iris_requests();
        gx9_op_coalesce_ois_flag_requests();
        gx9_op_focus_set_mode_3();
        break;

    case 0x20u:
        gx9_op_coalesce_drive_requests();
        gx9_op_coalesce_iris_requests();
        gx9_op_coalesce_ois_flag_requests();
        gx9_op_focus_set_mode_4();
        break;

    case 0x21u:
        gx9_op_coalesce_drive_requests();
        gx9_op_coalesce_iris_requests();
        gx9_op_coalesce_ois_flag_requests();
        gx9_op_focus_set_mode_1();
        break;

    case 0x22u:
        gx9_op_coalesce_drive_requests();
        gx9_op_coalesce_iris_requests();
        gx9_op_coalesce_ois_flag_requests();
        gx9_op_focus_set_mode_2();
        break;

    case 0x23u:
        gx9_op_coalesce_drive_requests();
        gx9_op_coalesce_iris_requests();
        gx9_op_coalesce_ois_flag_requests();
        gx9_op_focus_set_mode_5();
        break;

    case 0x25u:
        gx9_op_coalesce_drive_requests();
        gx9_op_coalesce_iris_requests();
        gx9_op_coalesce_ois_flag_requests();
        gx9_op_focus_set_mode_idle();
        break;

    case 0x26u: {
        gx9_op_coalesce_iris_requests();
        gx9_op_coalesce_ois_flag_requests();
        u32 cap_table = RAM_U32(GX9_LENS_INFO_PTRS_BASE);
        if ((RAM_U8(cap_table) & 0x20u) != 0u) {
            gx9_op_drive_set_mode_1();
        } else {
            gx9_op_drive_set_mode_2();
        }
        break;
    }

    case 0x27u:
        RAM_U32(GX9_DRIVE_BUSY_FLAG_ADDR) = 1u;
        if (RAM_S16(GX9_LENS_CTX_BASE + 0xb74u) == 2 &&
            RAM_U16(GX9_LENS_CTX_BASE + 0x500u) == 0x1005u) {
            seq_table = GX9_STEP_SEQ_LIVE_OP27_A;
        } else {
            seq_table = GX9_STEP_SEQ_LIVE_OP27_A + 0x0cu;
        }
        break;

    case 0x29u:
        RAM_U32(GX9_DRIVE_BUSY_FLAG_ADDR) = 0u;
        gx9_op_coalesce_iris_requests();
        gx9_op_coalesce_ois_flag_requests();
        gx9_op_drive_set_mode_1();
        break;

    case 0x2cu:
        gx9_op_iris_set_mode_1();
        break;

    case 0x2du:
        gx9_op_iris_set_mode_2();
        break;

    case 0x2eu:
        gx9_op_iris_set_mode_3();
        break;

    case 0x2fu:
        gx9_op_iris_set_mode_idle();
        break;

    case 0x30u:
        gx9_op_iris_set_mode_hold();
        break;

    case 0x32u:
        if (RAM_U32(GX9_SCHED_STEP_STATE_ADDR) == 0u) {
            gx9_op_focus_set_mode_6();
        } else {
            gx9_op_focus_set_mode_idle();
        }
        gx9_op_drive_set_mode_idle();
        RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) =
            (u8)((RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) & 0xfdu) | 1u);
        RAM_U16(GX9_LENS_CTX_BASE + 0xc42u) |= 0x1010u;
        break;

    case 0x33u:
        if (RAM_U32(GX9_SCHED_STEP_STATE_ADDR) == 0u) {
            gx9_op_focus_set_mode_6();
        } else {
            gx9_op_focus_set_mode_idle();
        }
        gx9_op_drive_set_mode_idle();
        RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) &= 0xfcu;
        RAM_U16(GX9_LENS_CTX_BASE + 0xc42u) &= 0xefefu;
        break;

    case 0x34u:
        RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) =
            (u8)((RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) | 1u) & 0xfdu);
        RAM_U16(GX9_LENS_CTX_BASE + 0xc42u) &= 0xffefu;
        break;

    case 0x35u:
        RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) =
            (u8)((RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) & 0xfeu) & 0xfdu);
        RAM_U16(GX9_LENS_CTX_BASE + 0xc42u) &= 0xffefu;
        break;

    case 0x3au:
        seq_table = GX9_STEP_SEQ_OP3A_SHARED;
        break;

    case 0x42u:
        if (RAM_U8(GX9_LENS_CTX_BASE + 0x4f3u) == 0u) {
            RAM_U8(GX9_LENS_CTX_BASE + 0xc2cu) = 1u;
            return gx9_ext_op_complete_current();
        }
        RAM_U8(GX9_LENS_CTX_BASE + 0xc2cu) = 0u;
        seq_table = GX9_STEP_SEQ_LIVE_OP42;
        break;

    case 0x43u:
        if (RAM_U8(GX9_LENS_CTX_BASE + 0x4f3u) != 1u) {
            return gx9_ext_op_complete_current();
        }
        seq_table = GX9_STEP_SEQ_OP43_SHARED;
        break;

    case 0x44u:
        if (RAM_U8(GX9_LENS_CTX_BASE + 0x4f3u) != 1u) {
            return gx9_ext_op_complete_current();
        }
        seq_table = GX9_STEP_SEQ_OP44_SHARED;
        break;

    default:
        return gx9_op_sync_live_finish_or_idle();
    }

    return gx9_op_step_machine_start_sequence(seq_table);
}

/* @refactored GX9:0x0411d6a4 */
u32 gx9_op_dispatch_sync_standby_ops(void)
{
    if (gx9_op_dispatch_common_lifecycle_ops() == 1u) {
        return 1u;
    }

    gx9_op_entry_t *slot0 = (gx9_op_entry_t *)PTR32(GX9_ACTIVE_SLOTS_BASE);
    u32 op_id = slot0->op_id;
    u32 seq_table = GX9_STEP_SEQ_STANDBY_OP27_B;

    switch (op_id) {
    case 0x08u:
        RAM_U8(GX9_SCHED_BASE + 0x05u) = 1u;
        /* fall through */
    case 0x07u:
        seq_table = GX9_STEP_SEQ_STANDBY_OP07;
        break;

    case 0x38u:
        gx9_op_clear_lens_status_buffers();
        return gx9_op_lens_prepare_chunk_and_run();

    case 0x0bu:
        seq_table = GX9_STEP_SEQ_OP0B_EXEC;
        break;

    case 0x15u:
    case 0x17u: {
        if (RAM_U8(GX9_LENS_CTX_BASE + 0xc2du) == 1u) {
            RAM_U8(GX9_LENS_CTX_BASE + 0xc2du) = 0u;
        }
        if (RAM_U8(GX9_LENS_CTX_BASE + 0x4f3u) == 2u) {
            RAM_U8(GX9_LENS_CTX_BASE + 0x4f3u) = 1u;
            RAM_U8(GX9_SCHED_BASE + 0x06u) = 1u;
        }
        u32 comm_mode = RAM_U32(GX9_LENS_CTX_BASE + 0xc48u);
        bool use_fast = (gx9_ext_op_is_fast_comm_mode(comm_mode) == 1u);
        if (!use_fast) {
            u32 cap_ptr = RAM_U32(GX9_LENS_INFO_PTRS_BASE + 0xe4u);
            if (comm_mode == 0x13u) {
                use_fast = (RAM_U8(cap_ptr + 2u) & 0x02u) != 0u;
            } else if (comm_mode == 0x04u) {
                use_fast = (RAM_U8(cap_ptr) & 0x04u) != 0u;
            }
        }
        if (use_fast) {
            seq_table = GX9_STEP_SEQ_OP15_17_FAST;
        } else {
            RAM_U8(GX9_SCHED_BASE + 0x06u) = 0u;
            seq_table = GX9_STEP_SEQ_OP16_STOP;
        }
        break;
    }

    case 0x16u:
        if ((RAM_U16(GX9_MOUNT_FLAGS_BASE) & 0x8000u) == 0u) {
            RAM_U8(GX9_LENS_CTX_BASE + 0xc2du) = 0u;
            RAM_U8(GX9_LENS_CTX_BASE + 0x4f3u) = 2u;
            gx9_op_queue_cancel_all_pending();
            seq_table = GX9_STEP_SEQ_OP16_STOP + 0x28u;
            break;
        }
        return gx9_ext_op_complete_current();

    case 0x18u:
        if (RAM_U8(GX9_LENS_CTX_BASE + 0xc2du) == 1u) {
            RAM_U8(GX9_LENS_CTX_BASE + 0xc2du) = 0u;
        }
        return gx9_ext_op_complete_current();

    case 0x1bu:
        RAM_U32(GX9_SCHED_BASE + 0x30u) = 1u;
        return gx9_op_active_slots_invoke_callbacks_and_clear();

    case 0x1cu: {
        RAM_U32(GX9_SCHED_BASE + 0x30u) = 0u;
        if (RAM_U8(GX9_LENS_CTX_BASE + 0x4f3u) != 1u) {
            return gx9_ext_op_complete_current();
        }
        u32 comm_mode = RAM_U32(GX9_LENS_CTX_BASE + 0xc48u);
        bool use_alt = (gx9_ext_op_is_fast_comm_mode(comm_mode) == 1u);
        if (!use_alt && comm_mode == 0x13u) {
            u32 cap_ptr = RAM_U32(GX9_LENS_INFO_PTRS_BASE + 0xe4u);
            use_alt = (RAM_U8(cap_ptr + 2u) & 0x02u) != 0u;
        }
        if (use_alt) {
            gx9_op_coalesce_focus_requests();
            gx9_op_coalesce_drive_requests();
            gx9_op_coalesce_iris_requests();
            gx9_op_coalesce_ois_flag_requests();
            seq_table = GX9_STEP_SEQ_OP1B_1C_ALT;
        } else {
            seq_table = GX9_STEP_SEQ_OP1B_1C_STD;
        }
        break;
    }

    case 0x1eu:
        if (RAM_U8(GX9_LENS_CTX_BASE + 0xc2du) == 1u) {
            RAM_U8(GX9_LENS_CTX_BASE + 0xc2du) = 0u;
        }
        RAM_U8(GX9_SCHED_BASE + 0x09u) = 0u;
        seq_table = GX9_STEP_SEQ_OP1E_MULTI;
        break;

    case 0x26u:
        seq_table = GX9_STEP_SEQ_STANDBY_OP26;
        break;

    case 0x27u:
        if (RAM_U8(GX9_LENS_CTX_BASE + 0x446u) == 1u) {
            seq_table = GX9_STEP_SEQ_OP27_A_SHARED;
        } else {
            RAM_U32(GX9_DRIVE_BUSY_FLAG_ADDR) = 1u;
            seq_table = GX9_STEP_SEQ_STANDBY_OP27_B;
        }
        break;

    case 0x29u:
        RAM_U32(GX9_DRIVE_BUSY_FLAG_ADDR) = 0u;
        seq_table = GX9_STEP_SEQ_STANDBY_OP29;
        if (RAM_U8(GX9_LENS_CTX_BASE + 0x445u) == 1u) {
            seq_table += 0x18u;
        }
        break;

    case 0x2cu:
        seq_table = GX9_STEP_SEQ_STANDBY_OP2C;
        break;
    case 0x2du:
        seq_table = GX9_STEP_SEQ_STANDBY_OP2D;
        break;
    case 0x2eu:
        seq_table = GX9_STEP_SEQ_STANDBY_OP2E;
        break;
    case 0x2fu:
        seq_table = GX9_STEP_SEQ_STANDBY_OP2F;
        break;
    case 0x30u:
        seq_table = GX9_STEP_SEQ_STANDBY_OP30;
        break;

    case 0x32u:
        RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) =
            (u8)((RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) & 0xfdu) | 1u);
        RAM_U16(GX9_LENS_CTX_BASE + 0xc42u) |= 0x1010u;
        return gx9_ext_op_complete_current();

    case 0x33u:
        RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) &= 0xfcu;
        RAM_U16(GX9_LENS_CTX_BASE + 0xc42u) &= 0xefefu;
        return gx9_ext_op_complete_current();

    case 0x34u:
        RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) =
            (u8)((RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) | 1u) & 0xfdu);
        RAM_U16(GX9_LENS_CTX_BASE + 0xc42u) &= 0xffefu;
        return gx9_ext_op_complete_current();

    case 0x35u:
        RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) =
            (u8)((RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) & 0xfeu) & 0xfdu);
        RAM_U16(GX9_LENS_CTX_BASE + 0xc42u) &= 0xffefu;
        return gx9_ext_op_complete_current();

    case 0x36u:
        seq_table = GX9_STEP_SEQ_STANDBY_OP36;
        break;
    case 0x37u:
        seq_table = GX9_STEP_SEQ_STANDBY_OP37;
        break;
    case 0x39u:
        seq_table = GX9_STEP_SEQ_OP39_SHARED;
        break;
    case 0x3au:
        seq_table = GX9_STEP_SEQ_OP3A_SHARED;
        break;
    case 0x3bu:
        seq_table = GX9_STEP_SEQ_OP3B_SHARED;
        break;

    case 0x11u:
        RAM_U8(GX9_OP11_PENDING_FLAG_ADDR) = 1u;
        /* fall through */
    case 0x10u:
    case 0x31u:
        RAM_U32(GX9_SCHED_BASE + 0x34u) = 1u;
        seq_table = GX9_STEP_SEQ_IDLE_SYNC_END;
        break;

    case 0x43u:
        if (RAM_U8(GX9_LENS_CTX_BASE + 0x4f3u) != 1u) {
            return gx9_ext_op_complete_current();
        }
        seq_table = GX9_STEP_SEQ_OP43_SHARED;
        break;

    case 0x44u:
        if (RAM_U8(GX9_LENS_CTX_BASE + 0x4f3u) != 1u) {
            return gx9_ext_op_complete_current();
        }
        seq_table = GX9_STEP_SEQ_OP44_SHARED;
        break;

    case 0x0cu:
    case 0x0du:
    case 0x0eu:
    case 0x0fu:
    case 0x1du:
    case 0x1fu:
    case 0x20u:
    case 0x21u:
    case 0x22u:
    case 0x23u:
    case 0x24u:
    case 0x25u:
    case 0x42u:
        return gx9_op_active_slots_invoke_callbacks_and_clear();

    default:
        return gx9_ext_op_complete_current();
    }

    return gx9_op_step_machine_start_sequence(seq_table);
}

/* @refactored GX9:0x0411d92e */
u32 gx9_op_dispatch_async_normal_ops(void)
{
    if (gx9_op_dispatch_common_lifecycle_ops() == 1u) {
        return 1u;
    }

    gx9_op_entry_t *slot0 = (gx9_op_entry_t *)PTR32(GX9_ACTIVE_SLOTS_BASE);
    u32 op_id = slot0->op_id;
    u32 seq_table = GX9_STEP_SEQ_ASYNC_OP1C;

    switch (op_id) {
    case 0x08u:
        RAM_U8(GX9_SCHED_BASE + 0x05u) = 1u;
        /* fall through */
    case 0x07u:
        seq_table = GX9_STEP_SEQ_ASYNC_OP07;
        break;

    case 0x38u:
        gx9_op_clear_lens_status_buffers();
        return gx9_op_lens_prepare_chunk_and_run();

    case 0x0bu:
        seq_table = GX9_STEP_SEQ_OP0B_EXEC;
        break;

    case 0x0cu:
        seq_table = GX9_STEP_SEQ_ASYNC_OP0C;
        break;

    case 0x11u:
        RAM_U8(GX9_OP11_PENDING_FLAG_ADDR) = 1u;
        /* fall through */
    case 0x10u:
    case 0x31u:
        seq_table = GX9_STEP_SEQ_IDLE_SYNC_END;
        break;

    case 0x17u: {
        if (RAM_U8(GX9_LENS_CTX_BASE + 0xc2du) == 1u) {
            RAM_U8(GX9_LENS_CTX_BASE + 0xc2du) = 0u;
        }
        u32 hook_addr = RAM_U32(GX9_BUS_OP17_HOOK_CB_ADDR);
        if (hook_addr != 0u) {
            lumix_void_fn_t hook_cb = (lumix_void_fn_t)(uintptr_t)hook_addr;
            hook_cb();
        }
        return gx9_ext_op_complete_current();
    }

    case 0x18u:
        if (RAM_U8(GX9_LENS_CTX_BASE + 0xc2du) == 1u) {
            RAM_U8(GX9_LENS_CTX_BASE + 0xc2du) = 0u;
        }
        return gx9_ext_op_complete_current();

    case 0x1bu:
        RAM_U32(GX9_SCHED_BASE + 0x30u) = 1u;
        seq_table = GX9_STEP_SEQ_ASYNC_OP1B;
        break;

    case 0x1cu:
        RAM_U32(GX9_SCHED_BASE + 0x30u) = 0u;
        seq_table = GX9_STEP_SEQ_ASYNC_OP1C;
        break;

    case 0x1du:
        if (RAM_U32(GX9_SCHED_STEP_STATE_ADDR) != 1u) {
            return gx9_ext_op_complete_current();
        }
        seq_table = GX9_STEP_SEQ_ASYNC_OP1D;
        break;

    case 0x1fu:
        seq_table = GX9_STEP_SEQ_ASYNC_OP1F;
        break;

    case 0x24u:
        seq_table = GX9_STEP_SEQ_ASYNC_OP24;
        break;

    case 0x26u:
        seq_table = GX9_STEP_SEQ_ASYNC_OP26;
        break;

    case 0x27u:
        if (RAM_U8(GX9_LENS_CTX_BASE + 0x446u) == 1u) {
            seq_table = GX9_STEP_SEQ_OP27_A_SHARED;
        } else {
            seq_table = GX9_STEP_SEQ_ASYNC_OP27_B;
        }
        break;

    case 0x29u:
        if (RAM_U32(GX9_LENS_CTX_BASE + 0x43cu) == 1u) {
            RAM_U8(GX9_BUS_RESET_FLAG_ADDR) = 1u;
        }
        seq_table = GX9_STEP_SEQ_ASYNC_OP29;
        if (RAM_U8(GX9_LENS_CTX_BASE + 0x445u) == 1u) {
            seq_table += 0x0cu;
        }
        break;

    case 0x39u:
        seq_table = GX9_STEP_SEQ_OP39_SHARED;
        break;
    case 0x3au:
        seq_table = GX9_STEP_SEQ_OP3A_SHARED;
        break;
    case 0x3bu:
        seq_table = GX9_STEP_SEQ_OP3B_SHARED;
        break;

    case 0x0du:
    case 0x0eu:
    case 0x0fu:
    case 0x15u:
    case 0x16u:
    case 0x1eu:
    case 0x20u:
    case 0x21u:
    case 0x22u:
    case 0x23u:
    case 0x25u:
    case 0x2cu:
    case 0x2du:
    case 0x2eu:
    case 0x2fu:
    case 0x30u:
    case 0x32u:
    case 0x33u:
    case 0x34u:
    case 0x35u:
    case 0x36u:
    case 0x42u:
        return gx9_op_active_slots_invoke_callbacks_and_clear();

    default:
        return gx9_ext_op_complete_current();
    }

    return gx9_op_step_machine_start_sequence(seq_table);
}

/* @refactored GX9:0x0411e50c */
u32 gx9_op_dispatch_async_restricted_ops(void)
{
    if (gx9_op_dispatch_common_lifecycle_ops() == 1u) {
        return 1u;
    }

    gx9_op_entry_t *slot0 = (gx9_op_entry_t *)PTR32(GX9_ACTIVE_SLOTS_BASE);
    u32 op_id = slot0->op_id;
    u32 seq_table;

    switch (op_id) {
    case 0x07u:
        seq_table = GX9_STEP_SEQ_ASYNC_OP07;
        break;

    case 0x1du:
        seq_table = GX9_STEP_SEQ_ASYNC_OP1D;
        break;

    case 0x1fu:
        seq_table = GX9_STEP_SEQ_RESTRICTED_OP1F;
        break;

    case 0x20u:
        seq_table = GX9_STEP_SEQ_RESTRICTED_OP20;
        break;

    case 0x10u:
    case 0x31u:
        if (RAM_U8(GX9_LENS_CTX_BASE + 0xc2du) == 0u) {
            RAM_U8(GX9_BUS_RESET_FLAG_ADDR) = 1u;
        }
        seq_table = GX9_STEP_SEQ_IDLE_SYNC_END;
        break;

    case 0x08u:
    case 0x0bu:
    case 0x0cu:
    case 0x0du:
    case 0x0eu:
    case 0x0fu:
    case 0x11u:
    case 0x15u:
    case 0x16u:
    case 0x17u:
    case 0x18u:
    case 0x1bu:
    case 0x1cu:
    case 0x1eu:
    case 0x21u:
    case 0x22u:
    case 0x23u:
    case 0x24u:
    case 0x25u:
    case 0x26u:
    case 0x27u:
    case 0x29u:
    case 0x2cu:
    case 0x2du:
    case 0x2eu:
    case 0x2fu:
    case 0x30u:
    case 0x32u:
    case 0x33u:
    case 0x34u:
    case 0x35u:
    case 0x36u:
    case 0x38u:
    case 0x39u:
    case 0x3au:
    case 0x3bu:
    case 0x42u:
    case 0x43u:
    case 0x44u:
        return gx9_op_active_slots_invoke_callbacks_and_clear();

    default:
        return gx9_ext_op_complete_current();
    }

    return gx9_op_step_machine_start_sequence(seq_table);
}

/* ========================================================================== */
/* Section 9: Frame-Rate Timing, Scheduling & Main VSYNC Coordinator          */
/* ========================================================================== */

/* @refactored GX9:0x0411da4c */
u32 gx9_op_check_subframe_timing_budget(u32 subframe_idx)
{
    s32 budget_us = 0;

    if ((RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) & 0x04u) != 0u) {
        if (RAM_S16(GX9_LENS_CTX_BASE + 0xb74u) == 2) {
            u16 mode_code = RAM_U16(GX9_LENS_CTX_BASE + 0x500u);
            if (mode_code == 0x1001u || mode_code == 0x1002u || mode_code == 0x1004u) {
                budget_us = 6000;
            } else {
                budget_us = 5000;
            }
        } else {
            budget_us = 5000;
        }
    }

    u32 fps_hz = gx9_op_query_frame_rate_hz(GX9_LENS_FPS_CTX_PRIMARY);
    u32 cap_ptr = RAM_U32(GX9_LENS_INFO_PTRS_BASE + 0xe4u);

    if (fps_hz == 120u) {
        if ((RAM_U8(cap_ptr) & 0x08u) == 0u) {
            if (subframe_idx == 1u) {
                return 1u;
            }
            u16 mode_code = RAM_U16(GX9_LENS_CTX_BASE + 0x500u);
            if (RAM_S16(GX9_LENS_CTX_BASE + 0xb74u) == 2 &&
                (mode_code == 0x1003u || mode_code > 0x1004u)) {
                budget_us = 4000;
            } else {
                budget_us = 5000;
            }
        } else {
            budget_us = 3000;
        }
    } else {
        fps_hz = gx9_op_query_frame_rate_hz(GX9_LENS_FPS_CTX_PRIMARY);
        if (fps_hz != 240u) {
            if (budget_us == 0) {
                return 1u;
            }
        } else if ((RAM_U8(cap_ptr) & 0x10u) != 0u) {
            budget_us = 0x61f;
        } else if (subframe_idx == 1u) {
            return 1u;
        } else {
            budget_us = 3000;
        }
    }

    if (gx9_ext_vsync_check_remaining_us(budget_us) == 0u) {
        return 1u;
    }
    RAM_U8(GX9_LENS_CTX_BASE + 0xc2eu) = 0u;
    return 0u;
}

/* @refactored GX9:0x0411dbc2 */
u32 gx9_op_select_next_pending_entry(u32 subframe_idx)
{
    gx9_op_entry_t *queue = (gx9_op_entry_t *)PTR32(GX9_SCHED_QUEUE_BASE);
    gx9_op_entry_t *selected = queue;

    while (selected->op_id != 0xffu) {
        if (selected->state == 1u) {
            if (RAM_U32(GX9_SYNC_MODE_ACTIVE_ADDR) == 1u) {
                break;
            }
            if (gx9_op_is_immediate_dispatch_allowed(selected->op_id) == 1u) {
                return (u32)(uintptr_t)selected;
            }
        }
        selected++;
    }

    if (RAM_U8(GX9_SCHED_MODE_FLAG_07_ADDR) == 0u) {
        return (u32)(uintptr_t)selected;
    }

    if (RAM_U8(GX9_SCHED_BASE + 0x01u) == 1u &&
        gx9_op_query_frame_rate_hz(GX9_LENS_FPS_CTX_PRIMARY) != 48u &&
        selected->op_id == 0x10u) {
        u32 op1e_idx = gx9_op_queue_find_index(0x1eu) & 0xffu;
        if (queue[op1e_idx].state == 1u) {
            selected->state = 0u;
            RAM_U8(GX9_SCHED_BASE + 0x0bu) = 1u;
            selected = &queue[op1e_idx];
        }
        return (u32)(uintptr_t)selected;
    }

    u32 op_id = selected->op_id;
    bool force_op10 = false;
    if (op_id == 0x17u &&
        RAM_S16(GX9_LENS_CTX_BASE + 0xb74u) == 2 &&
        RAM_S16(GX9_SCHED_BASE + 0x14u) != 0) {
        force_op10 = true;
    }

    if (!force_op10) {
        if (RAM_U8(GX9_SCHED_BASE + 0x10u) == 0u &&
            RAM_U8(GX9_SCHED_BASE + 0x11u) == 0u) {
            RAM_U8(GX9_SCHED_BASE + 0x10u) = (u8)gx9_op_queue_find_index(0x0bu);
            RAM_U8(GX9_SCHED_BASE + 0x11u) = (u8)gx9_op_queue_find_index(0x29u);
        }

        u8 cur_idx = (u8)gx9_op_queue_find_index(op_id);
        u8 min_idx = RAM_U8(GX9_SCHED_BASE + 0x10u);
        u8 max_idx = RAM_U8(GX9_SCHED_BASE + 0x11u);
        if (cur_idx < min_idx || cur_idx > max_idx) {
            if (selected->op_id != 0x17u ||
                RAM_S16(GX9_LENS_CTX_BASE + 0xb74u) != 0 ||
                RAM_U32(GX9_OP17_ALLOW_FLAG_ADDR) == 0u) {
                return (u32)(uintptr_t)selected;
            }
        } else if (RAM_U8(GX9_SCHED_BASE + 0x01u) == 1u &&
                   RAM_U8(GX9_LENS_CTX_BASE + 0xc2eu) == 0u) {
            RAM_U8(GX9_BUS_RESET_FLAG_ADDR) = 1u;
        }

        if (gx9_op_check_subframe_timing_budget(subframe_idx) == 1u &&
            gx9_op_bus_is_high_speed_ready(0u) == 1u) {
            if (RAM_S16(GX9_LENS_CTX_BASE + 0xb74u) == 0 &&
                RAM_S16(GX9_LENS_CTX_BASE + 0x500u) == 0x1010 &&
                selected->op_id == 0x0bu) {
                if ((RAM_U16(GX9_MOUNT_FLAGS_BASE) & 0x0200u) == 0u) {
                    return (u32)(uintptr_t)selected;
                }
            } else if (selected->op_id != 0x17u) {
                return (u32)(uintptr_t)selected;
            }
        }
    }

    u32 op10_idx = gx9_op_queue_find_index(0x10u) & 0xffu;
    queue[op10_idx].state = 1u;
    return (u32)(uintptr_t)&queue[op10_idx];
}

/* @refactored GX9:0x0411dcf8 */
u32 gx9_op_dispatch_next_queued_op(u32 subframe_idx)
{
    if (gx9_op_dispatch_priority_slot0() == 1u) {
        return 1u;
    }

    gx9_op_entry_t *slot0 = (gx9_op_entry_t *)PTR32(GX9_ACTIVE_SLOTS_BASE);
    if (slot0->state != 0u) {
        return slot0->state;
    }

    gx9_op_entry_t *entry =
        (gx9_op_entry_t *)(uintptr_t)gx9_op_select_next_pending_entry(subframe_idx);
    u32 op_id = entry->op_id;
    if ((RAM_U8(GX9_LENS_CTX_BASE + 0x46fu) == 1u && (op_id - 2u) >= 9u) ||
        op_id == 0xffu) {
        return (u32)(uintptr_t)entry;
    }

    entry->state = 2u;
    gx9_op_copy_entry(slot0, entry);

    if (RAM_U32(GX9_SYNC_MODE_ACTIVE_ADDR) == 1u) {
        if (RAM_U8(GX9_SCHED_MODE_FLAG_07_ADDR) == 1u) {
            return gx9_op_dispatch_sync_live_ops();
        }
        return gx9_op_dispatch_sync_standby_ops();
    }

    if (RAM_U32(GX9_SCHED_STEP_STATE_ADDR) == 1u &&
        (((RAM_U8(GX9_LENS_CTX_BASE + 0x45du) & 1u) != 0u) ||
         RAM_U8(GX9_LENS_CTX_BASE + 0xc44u) == 1u)) {
        return gx9_op_dispatch_async_restricted_ops();
    }
    return gx9_op_dispatch_async_normal_ops();
}

/* @refactored GX9:0x0411dd8a */
u32 gx9_op_compute_subframe_period(void)
{
    u32 fps_hz = gx9_op_query_frame_rate_hz(GX9_LENS_FPS_CTX_PRIMARY);
    u32 sync_active = RAM_U32(GX9_SYNC_MODE_ACTIVE_ADDR);
    u8 hs_active = RAM_U8(GX9_SCHED_BASE + 0x01u);

    switch (fps_hz) {
    case 24u:
    case 25u:
    case 30u:
        return (sync_active == 1u) ? 1u : 3u;

    case 48u:
        if (hs_active == 1u) {
            return 2u;
        }
        return (sync_active == 1u) ? 1u : 5u;

    case 50u:
        return (sync_active == 1u) ? 1u : 5u;

    case 60u:
        return (sync_active == 1u) ? 1u : 6u;

    case 120u:
        if (sync_active == 0u) {
            return 12u;
        }
        return (hs_active == 1u) ? 2u : 1u;

    case 230u:
        return (sync_active == 1u) ? 4u : 23u;

    case 240u:
        if (sync_active == 0u) {
            return 24u;
        }
        return (hs_active == 1u) ? 2u : 1u;

    case 480u:
        return (hs_active == 1u) ? 2u : 1u;

    default:
        if (sync_active == 1u) {
            return 1u;
        }
        fps_hz = gx9_op_query_frame_rate_hz(GX9_LENS_FPS_CTX_PRIMARY);
        return ((fps_hz + 9u) / 10u) & 0xffu;
    }
}

/* @refactored GX9:0x0411df72 */
u32 gx9_op_update_high_speed_sync_state(void)
{
    u32 drive_mode = gx9_op_get_sensor_drive_mode();

    if (RAM_U8(GX9_SCHED_BASE + 0x01u) == 1u) {
        bool drop_hs = false;
        if (gx9_ext_sensor_is_video_mode() == 0u &&
            gx9_ext_op_is_high_speed_eligible() != 0u &&
            gx9_ext_op_is_fast_comm_mode(RAM_U32(GX9_LENS_CTX_BASE + 0xc48u)) != 0u &&
            gx9_op_query_frame_rate_hz(GX9_LENS_FPS_CTX_PRIMARY) != 48u) {
            drop_hs = true;
        } else if (gx9_ext_sensor_is_video_mode() != 0u &&
                   RAM_U32(GX9_SCHED_BASE + 0x30u) != 0u &&
                   drive_mode != 2u && drive_mode != 12u && drive_mode != 24u) {
            drop_hs = true;
        } else if (gx9_ext_sensor_is_video_mode() != 0u &&
                   RAM_U32(GX9_SCHED_BASE + 0x30u) == 0u &&
                   gx9_ext_op_is_high_speed_eligible() != 0u &&
                   gx9_ext_op_is_fast_comm_mode(RAM_U32(GX9_LENS_CTX_BASE + 0xc48u)) != 0u) {
            drop_hs = true;
        }
        if (drop_hs) {
            RAM_U8(GX9_SCHED_BASE + 0x02u) = 0u;
        }
    }

    u32 fps_60 = gx9_op_query_frame_rate_hz(GX9_LENS_FPS_CTX_PRIMARY);
    if (fps_60 == 60u && RAM_U8(GX9_SCHED_BASE + 0x02u) == 1u) {
        return 1u;
    }

    u32 fps_hi = gx9_op_query_frame_rate_hz(GX9_LENS_FPS_CTX_PRIMARY);
    if ((fps_hi == 240u ||
         gx9_op_query_frame_rate_hz(GX9_LENS_FPS_CTX_PRIMARY) == 480u) &&
        RAM_U8(GX9_SCHED_BASE + 0x02u) == 0u &&
        RAM_U8(GX9_SCHED_BASE + 0x01u) == 1u) {
        return 1u;
    }

    u8 next_mode = RAM_U8(GX9_SCHED_BASE + 0x02u);
    RAM_U8(GX9_SCHED_BASE + 0x01u) = next_mode;
    return (u32)next_mode;
}

/* @refactored GX9:0x0411e014 */
u32 gx9_op_is_subframe_dispatch_allowed(u32 subframe_idx)
{
    if (RAM_U32(GX9_MOUNT_READY_FLAG_ADDR) == 0u ||
        RAM_U32(GX9_SYNC_MODE_ACTIVE_ADDR) != 1u ||
        gx9_op_query_frame_rate_hz(GX9_LENS_FPS_CTX_PRIMARY) != 230u ||
        subframe_idx == 2u ||
        subframe_idx == 4u) {
        return 1u;
    }
    return 0u;
}

/* @refactored GX9:0x0411e040 */
u32 gx9_op_poll_bus_sync_packet(u32 subframe_idx)
{
    if (gx9_op_bus_is_high_speed_ready(subframe_idx) == 0u) {
        return 0u;
    }
    if (RAM_U32(GX9_BUS_POLL_SUPPRESS_ADDR) != 0u) {
        return RAM_U32(GX9_BUS_POLL_SUPPRESS_ADDR);
    }
    if (RAM_U32(GX9_SYNC_MODE_ACTIVE_ADDR) != 1u) {
        return RAM_U32(GX9_SYNC_MODE_ACTIVE_ADDR);
    }

    u32 mode_flag = RAM_U8(GX9_SCHED_MODE_FLAG_07_ADDR);
    if (mode_flag != 1u) {
        return mode_flag;
    }

    u32 primary_fps = gx9_op_query_frame_rate_hz(GX9_LENS_FPS_CTX_PRIMARY);
    u32 secondary_fps = gx9_op_query_frame_rate_hz(GX9_LENS_FPS_CTX_SECONDARY);

    if (RAM_U8(GX9_SCHED_BASE + 0x01u) == 1u) {
        if (primary_fps == secondary_fps) {
            if (subframe_idx == 2u) {
                u32 bus_mode = gx9_ext_bus_get_mode();
                if (bus_mode == 3u) {
                    return gx9_bus_write_sync_mode_bits(0u);
                }
                return bus_mode;
            }
        } else {
            gx9_ext_bus_update_sync_timing(RAM_U32(GX9_LENS_CTX_BASE + 0xc48u));
        }
        return gx9_op_bus_poll_and_dispatch_packet();
    }

    if (primary_fps != secondary_fps && RAM_U8(GX9_SCHED_BASE + 0x02u) == 1u) {
        gx9_ext_bus_update_sync_timing(RAM_U32(GX9_LENS_CTX_BASE + 0xc48u));
        u32 bus_mode = gx9_ext_bus_get_mode();
        if (bus_mode == 3u) {
            return gx9_bus_write_sync_mode_bits(0u);
        }
        return bus_mode;
    }

    return secondary_fps;
}

/* @refactored GX9:0x0411e0c8 */
u32 gx9_op_trigger_abort_sequence(void)
{
    RAM_U32(GX9_SCHED_BASE + 0x24u) = 1u;
    RAM_U32(GX9_SCHED_BASE + 0x20u) = 0u;
    if (RAM_U8(GX9_LENS_CTX_BASE + 0x4f3u) == 0u) {
        return gx9_ext_op_complete_current();
    }
    return gx9_op_step_machine_start_sequence(GX9_STEP_SEQ_ABORT_EXEC);
}

/* @refactored GX9:0x0411e0e4 */
u32 gx9_op_main_vsync_tick(void)
{
    if (gx9_op_query_frame_rate_hz(GX9_LENS_FPS_CTX_PRIMARY) != 480u) {
        if (gx9_op_poll_shading_table_ready() == 0u) {
            return 0u;
        }
        gx9_op_update_peripheral_shading_lut(0u);
    }

    if (RAM_U32(GX9_SYNC_MODE_ACTIVE_ADDR) == 1u &&
        (RAM_U16(GX9_MOUNT_FLAGS_BASE) & 0x8000u) == 0u &&
        RAM_U32(GX9_SCHED_BASE + 0x12cu) == 1u) {
        gx9_op_entry_t *slot0 = (gx9_op_entry_t *)PTR32(GX9_ACTIVE_SLOTS_BASE);
        if (slot0->arg2 != 0u) {
            lumix_void_fn_t cb = (lumix_void_fn_t)(uintptr_t)slot0->arg2;
            cb();
        }
        RAM_U32(GX9_SCHED_BASE + 0xf0u) = 0u;
    }

    gx9_op_script_tick_sequencer();

    RAM_U8(GX9_SCHED_BASE + 0x0cu) = (u8)(RAM_U8(GX9_SCHED_BASE + 0x0cu) + 1u);
    RAM_U32(GX9_SCHED_BASE + 0x28u) = 0u;

    u32 active_subframes = gx9_op_compute_active_subframe_count();
    s16 cooldown = (s16)(RAM_S16(GX9_SCHED_BASE + 0x14u) - 1);
    RAM_S16(GX9_SCHED_BASE + 0x14u) = (cooldown < 0) ? 0 : cooldown;

    RAM_U8(GX9_SCHED_BASE + 0x0du) =
        (RAM_U8(GX9_SCHED_BASE + 0x0cu) < active_subframes) ? 0u : 1u;

    if (RAM_U32(GX9_SHADING_HOLD_FLAG_ADDR) != 0u) {
        u16 delay_cnt = RAM_U16(GX9_SHADING_DELAY_CNT_ADDR);
        if (delay_cnt == 0u) {
            RAM_U32(GX9_SHADING_HOLD_FLAG_ADDR) = 0u;
        } else {
            RAM_U16(GX9_SHADING_DELAY_CNT_ADDR) = (u16)(delay_cnt - 1u);
        }
    }

    gx9_op_ois_process_pending_reset();
    if (gx9_op_query_frame_rate_hz(GX9_LENS_FPS_CTX_PRIMARY) != 480u) {
        gx9_op_ois_update_mode_and_crop();
    }

    if ((gx9_op_scheduler_has_pending_work() == 0u ||
         gx9_op_queue_get_entry_state(0x0bu) == 1u) &&
        (RAM_U8(GX9_SCHED_BASE + 0x01u) == 0u ||
         RAM_U8(GX9_SCHED_BASE + 0x0cu) == 1u)) {
        gx9_op_ois_check_trigger_and_queue();
    }

    u8 cur_tick = RAM_U8(GX9_SCHED_BASE + 0x0cu);
    if (gx9_op_scheduler_has_pending_work() == 1u || active_subframes == 0u) {
        gx9_op_entry_t *next_entry =
            (gx9_op_entry_t *)(uintptr_t)gx9_op_select_next_pending_entry((u32)cur_tick);
        if (next_entry->op_id == 0x31u && active_subframes != 0u) {
            RAM_U8(GX9_SCHED_BASE + 0x12u) = (u8)active_subframes;
            if ((u32)cur_tick < active_subframes) {
                RAM_U32(GX9_SCHED_BASE + 0x28u) = 1u;
                RAM_U8(GX9_LENS_CTX_BASE + 0x4e0u) = 0u;
            } else {
                RAM_U32(GX9_SCHED_BASE + 0x28u) = 0u;
            }
        } else {
            RAM_U8(GX9_LENS_CTX_BASE + 0x4e0u) = 0u;
            RAM_U8(GX9_SCHED_BASE + 0x12u) = (u8)gx9_op_compute_subframe_period();
        }
    } else {
        RAM_U8(GX9_SCHED_BASE + 0x12u) = (u8)active_subframes;
        if ((u32)cur_tick < active_subframes) {
            RAM_U32(GX9_SCHED_BASE + 0x28u) = 1u;
            RAM_U8(GX9_LENS_CTX_BASE + 0x4e0u) = 0u;
        } else {
            RAM_U32(GX9_SCHED_BASE + 0x28u) = 0u;
            u32 idle_op = (RAM_U32(GX9_MOUNT_READY_FLAG_ADDR) == 0u) ? 0x11u : 0x10u;
            gx9_ext_op_enqueue_simple(idle_op);
        }
    }

    bool skip_dispatch = false;
    if (RAM_U8(GX9_ABORT_MONITOR_ENABLE_ADDR) == 1u) {
        if (RAM_U32(GX9_SCHED_BASE + 0x20u) == 1u) {
            gx9_op_trigger_abort_sequence();
            skip_dispatch = true;
        } else if (RAM_U32(GX9_SCHED_BASE + 0x24u) != 0u) {
            skip_dispatch = true;
        }
    }

    if (!skip_dispatch) {
        u32 tick_val = (u32)RAM_U8(GX9_SCHED_BASE + 0x0cu);
        if (gx9_op_is_subframe_dispatch_allowed(tick_val) == 1u) {
            gx9_op_dispatch_next_queued_op(tick_val);
        }
    }

    if (RAM_U32(GX9_SCHED_BASE + 0x2cu) == 0u) {
        gx9_op_poll_bus_sync_packet((u32)RAM_U8(GX9_SCHED_BASE + 0x0cu));
    } else {
        RAM_U32(GX9_SCHED_BASE + 0x2cu) = 0u;
    }

    if (RAM_U8(GX9_SCHED_BASE + 0x12u) <= RAM_U8(GX9_SCHED_BASE + 0x0cu)) {
        RAM_U8(GX9_SCHED_BASE + 0x0cu) = 0u;
    }

    u32 drive_busy = RAM_U32(GX9_DRIVE_BUSY_FLAG_ADDR);
    if (drive_busy == 1u) {
        u32 op29_state = gx9_op_queue_get_entry_state(0x29u);
        if (op29_state == 1u) {
            RAM_U32(GX9_DRIVE_BUSY_FLAG_ADDR) = 0u;
        }
        return op29_state;
    }
    return drive_busy;
}

/* @refactored GX9:0x0411e59c */
u32 gx9_op_dispatch_priority_slot0(void)
{
    gx9_op_entry_t *queue0 = (gx9_op_entry_t *)PTR32(GX9_SCHED_QUEUE_BASE);
    if (queue0->state != 1u) {
        return 0u;
    }

    gx9_op_entry_t *slot0 = (gx9_op_entry_t *)PTR32(GX9_ACTIVE_SLOTS_BASE);
    if (slot0->state == 2u && slot0->arg2 != 0u) {
        lumix_void_fn_t abort_cb = (lumix_void_fn_t)(uintptr_t)slot0->arg2;
        abort_cb();
    }

    queue0->state = 2u;
    gx9_op_copy_entry(slot0, queue0);
    gx9_op_dispatch_common_lifecycle_ops();
    return 1u;
}

/* @refactored GX9:0x0411e5da */
u32 gx9_op_poll_shading_table_ready(void)
{
    if (RAM_U32(GX9_SYNC_MODE_ACTIVE_ADDR) == 0u ||
        RAM_U8(GX9_LENS_CTX_BASE + 0x4f4u) == 1u ||
        RAM_U32(GX9_SHADING_REQ_FLAG_ADDR) == 0u) {
        return 1u;
    }

    u32 cap_table = RAM_U32(GX9_LENS_INFO_PTRS_BASE);
    u32 lens_class = (u32)(RAM_U16(cap_table) & 0x3ffu) >> 8;
    if (lens_class == 2u) {
        return 1u;
    }

    u32 upload_st = gx9_op_toggle_lens_shading_table_upload();
    if (upload_st != 0u) {
        if (upload_st == 0xffu) {
            u8 prev_err = RAM_U8(GX9_BUS_STATE_BASE + 0x02u);
            if (prev_err == 0x32u) {
                RAM_U16(GX9_BUS_STATE_BASE + 0x18u) =
                    (u16)(RAM_U16(GX9_BUS_STATE_BASE + 0x18u) + 1u);
            } else {
                RAM_U16(GX9_BUS_STATE_BASE + 0x18u) = 0u;
            }
            RAM_U8(GX9_BUS_STATE_BASE + 0x02u) = 0x32u;

            u32 err_cnt = (u32)RAM_U16(GX9_BUS_STATE_BASE + 0x18u);
            if (RAM_U32(GX9_BUS_STATE_BASE + 0x1cu) != 0xf000u) {
                RAM_U32(GX9_BUS_ERROR_PKT_BASE + 0x20u) = GX9_BUS_ERROR_RECOVERY_CB;
                RAM_U16(GX9_BUS_ERROR_PKT_BASE + 0x04u) = (u16)err_cnt;
                RAM_U32(GX9_BUS_STATE_BASE + 0x1cu) = 0u;
            }
            gx9_ext_bus_submit_error_pkt(0u, GX9_BUS_STATE_BASE, 0u, err_cnt);
        }
        return 0u;
    }

    RAM_U8(GX9_LENS_CTX_BASE + 0x4f4u) = 1u;
    return 1u;
}

/* @refactored GX9:0x0411e62a */
u32 gx9_op_compute_active_subframe_count(void)
{
    if (RAM_U32(GX9_SCHED_BASE + 0x2cu) == 0u) {
        gx9_op_update_high_speed_sync_state();
    }

    if ((RAM_U32(GX9_MOUNT_READY_FLAG_ADDR) != 0u ||
         RAM_U32(GX9_SUBFRAME_OVERRIDE_ADDR) != 0u) &&
        RAM_U8(GX9_LENS_CTX_BASE + 0x46fu) != 1u &&
        RAM_U32(GX9_LENS_CTX_BASE + 0x408u) != 1u &&
        RAM_U8(GX9_SCHED_BASE + 0x04u) != 0u &&
        RAM_U8(GX9_SCHED_BASE + 0x03u) != 1u &&
        RAM_U32(GX9_SCHED_BASE + 0x24u) != 1u) {
        if (RAM_U8(GX9_SCHED_BASE + 0x0au) == 1u) {
            RAM_U8(GX9_SCHED_BASE + 0x0au) = 0u;
            return 0u;
        }
        if (RAM_U32(GX9_SYNC_MODE_ACTIVE_ADDR) == 0u &&
            (((RAM_U8(GX9_LENS_CTX_BASE + 0x45du) & 1u) != 0u) ||
             ((RAM_U8(GX9_LENS_CTX_BASE + 0x7e2u) & 0x02u) != 0u))) {
            return 1u;
        }
        return gx9_op_compute_subframe_period();
    }
    return 0u;
}

/* ========================================================================== */
/* Section 10: OIS / Stabilizer Mode & Guard Controllers                      */
/* ========================================================================== */

/* @refactored GX9:0x0418423c */
u32 gx9_op_ois_process_pending_reset(void)
{
    if (RAM_U32(GX9_OIS_CTRL_BASE + 0x10u) == 0u ||
        RAM_U32(GX9_LENS_CTX_BASE + 0x5e8u) != 0u) {
        return GX9_OIS_CTRL_BASE;
    }

    RAM_U32(GX9_OIS_CTRL_BASE + 0x10u) = 0u;
    if (RAM_U32(GX9_OIS_CTRL_BASE) == 0u) {
        return GX9_OIS_CTRL_BASE;
    }

    RAM_U32(GX9_OIS_CTRL_BASE) = 0u;
    RAM_U32(GX9_OIS_CTRL_BASE + 0x14u) = 1u;
    RAM_U16(GX9_LENS_CTX_BASE + 0xc42u) |= 1u;
    RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) |= 8u;
    RAM_U8(GX9_LENS_CTX_BASE + 0xc82u) = 0u;
    RAM_U32(GX9_OIS_UPDATE_REQ_FLAG_ADDR) = 1u;

    u32 op0b_state = gx9_op_queue_get_entry_state(0x0bu);
    if (op0b_state != 0u) {
        return op0b_state;
    }
    return gx9_op_queue_submit_request(0x0bu, 0u, 0u);
}

/* Helper mirroring tail-called 0x041c4328 (Dual-IS mode apply) */
static u32 gx9_ois_apply_dual_is_mode(u32 dual_is_cmd)
{
    gx9_ext_ois_get_stabilizer_mode();
    if (dual_is_cmd == 0x40u) {
        RAM_U32(GX9_OIS_CROP_CTRL_CTX_BASE + 0x34u) = 7u;
        return GX9_OIS_CROP_CTRL_CTX_BASE;
    }
    if (dual_is_cmd != 0u) {
        return GX9_OIS_CROP_CTRL_CTX_BASE;
    }
    RAM_U32(GX9_OIS_CROP_CTRL_CTX_BASE + 0x34u) = 0u;
    return gx9_ois_reset_crop_scale();
}

/* Helper mirroring tail-called 0x041c4354 (OIS crop mode apply) */
static u32 gx9_ois_apply_crop_mode(u32 mode_cmd)
{
    if (mode_cmd == 4u) {
        RAM_U32(GX9_OIS_CROP_CTRL_CTX_BASE + 0x34u) = 3u;
        return 3u;
    }
    if (mode_cmd == 0x40u) {
        RAM_U32(GX9_OIS_CROP_CTRL_CTX_BASE + 0x34u) = 6u;
        return 6u;
    }
    if (mode_cmd != 0u) {
        return mode_cmd;
    }
    RAM_U32(GX9_OIS_CROP_CTRL_CTX_BASE + 0x34u) = 0u;
    return gx9_ois_reset_crop_scale();
}

/* @refactored GX9:0x041844cc */
u32 gx9_op_ois_update_mode_and_crop(void)
{
    /* Phase 1: determine target OIS mode (+0x24) and Dual-IS sub-mode (+0x28) */
    if (RAM_U8(GX9_LENS_CTX_BASE + 0x4f3u) == 1u) {
        s16 drive_state = RAM_S16(GX9_LENS_CTX_BASE + 0xb74u);
        u32 status_ptr = RAM_U32(GX9_LENS_CTX_BASE + 0x4d0u);
        u8 ois_avail = (u8)(RAM_U8(status_ptr + 2u) & 1u);

        if (drive_state == 2 || drive_state == 3) {
            if (ois_avail == 0u) {
                RAM_U32(GX9_OIS_CTRL_BASE + 0x24u) = 2u;
                RAM_U32(GX9_OIS_CTRL_BASE + 0x28u) = 0u;
            } else if (RAM_U8(GX9_SENSOR_CTRL_CTX_BASE + 0x1cu) == 0u) {
                RAM_U32(GX9_OIS_CTRL_BASE + 0x24u) = 0u;
                RAM_U32(GX9_OIS_CTRL_BASE + 0x28u) = 0u;
            } else {
                u32 cap_table = RAM_U32(GX9_LENS_INFO_PTRS_BASE);
                u16 focal_mm = RAM_U16(cap_table + 0x32u);
                u32 ois_cap_ptr = RAM_U32(GX9_LENS_CTX_BASE + 0x4d4u);
                u8 ois_cap_bits = RAM_U8(ois_cap_ptr);
                u32 still_on = gx9_ext_ois_is_still_active();

                if (still_on == 0u) {
                    u32 movie_on = gx9_ext_ois_is_movie_active();
                    u32 override_on = (movie_on == 0u) ? gx9_ext_ois_is_override_active() : 0u;

                    if (movie_on == 0u && override_on == 0u) {
                        RAM_U32(GX9_OIS_CTRL_BASE + 0x24u) = 0u;
                        if (gx9_ext_ois_get_stabilizer_mode() == 2u &&
                            (ois_cap_bits & 0x0cu) != 0u &&
                            focal_mm < 61u) {
                            RAM_U32(GX9_OIS_CTRL_BASE + 0x28u) = 1u;
                        } else {
                            RAM_U32(GX9_OIS_CTRL_BASE + 0x28u) = 0u;
                        }
                    } else if (movie_on == 0u && RAM_U32(GX9_OIS_CTRL_BASE + 0x48u) == 1u) {
                        RAM_U32(GX9_OIS_CTRL_BASE + 0x24u) = 2u;
                    } else {
                        u32 stab_mode = gx9_ext_ois_get_stabilizer_mode();
                        if ((stab_mode == 1u || gx9_ext_ois_get_stabilizer_mode() == 2u) &&
                            (ois_cap_bits & 0x0cu) != 0u) {
                            RAM_U32(GX9_OIS_CTRL_BASE + 0x24u) = 1u;
                        } else if (focal_mm > 200u) {
                            RAM_U32(GX9_OIS_CTRL_BASE + 0x24u) = 0u;
                        } else {
                            RAM_U32(GX9_OIS_CTRL_BASE + 0x24u) = 2u;
                        }
                    }
                } else {
                    if (RAM_U32(GX9_OIS_CTRL_BASE + 0x48u) == 1u) {
                        RAM_U32(GX9_OIS_CTRL_BASE + 0x24u) = 2u;
                    } else {
                        u32 stab_mode = gx9_ext_ois_get_stabilizer_mode();
                        bool stab_ok = (stab_mode == 1u ||
                                        gx9_ext_ois_get_stabilizer_mode() == 2u);
                        if (stab_ok &&
                            (ois_cap_bits & 0x0cu) != 0u &&
                            gx9_ext_sensor_is_video_mode() == 0u) {
                            RAM_U32(GX9_OIS_CTRL_BASE + 0x24u) = 1u;
                        } else if (focal_mm > 200u) {
                            RAM_U32(GX9_OIS_CTRL_BASE + 0x24u) = 0u;
                        } else {
                            RAM_U32(GX9_OIS_CTRL_BASE + 0x24u) = 2u;
                        }
                    }
                }
            }
        } else if (ois_avail == 0u) {
            RAM_U32(GX9_OIS_CTRL_BASE + 0x24u) = 2u;
            RAM_U32(GX9_OIS_CTRL_BASE + 0x28u) = 0u;
        } else {
            RAM_U32(GX9_OIS_CTRL_BASE + 0x24u) = 0u;
            RAM_U32(GX9_OIS_CTRL_BASE + 0x28u) = 0u;
        }
    }

    /* Phase 2: apply lens OIS flags (+0xc42 / +0xb28 / +0xc82) and crop scale */
    if (RAM_U8(GX9_LENS_CTX_BASE + 0x4f3u) != 1u) {
        if (RAM_U8(GX9_LENS_CTX_BASE + 0xc82u) == 0u) {
            return GX9_OIS_CTRL_BASE;
        }
        RAM_U32(GX9_OIS_CTRL_BASE + 0x28u) = 0u;
        RAM_U8(GX9_LENS_CTX_BASE + 0xc82u) = 0u;
        if (gx9_ext_ois_get_stabilizer_mode() == 2u) {
            return gx9_ois_apply_dual_is_mode(0u);
        }
        return gx9_ois_apply_crop_mode(0u);
    }

    u32 lock_val = RAM_U32(GX9_OIS_CTRL_BASE + 0x2cu);
    if (lock_val != 0u) {
        return lock_val;
    }

    bool any_ois_active = (gx9_ext_ois_is_still_active() != 0u ||
                           gx9_ext_ois_is_movie_active() != 0u ||
                           gx9_ext_ois_is_override_active() != 0u);

    if (!any_ois_active) {
        if ((RAM_U16(GX9_LENS_CTX_BASE + 0xc42u) & 0x0020u) != 0u) {
            RAM_U16(GX9_LENS_CTX_BASE + 0xc42u) &= 0xffdfu;
        }
        if (RAM_U32(GX9_OIS_CTRL_BASE) != 0u &&
            RAM_U8(GX9_SENSOR_CTRL_CTX_BASE + 0x1bfu) == 0u) {
            RAM_U32(GX9_OIS_CTRL_BASE + 0x14u) = 1u;
            RAM_U32(GX9_OIS_CTRL_BASE) = 0u;
            RAM_U16(GX9_LENS_CTX_BASE + 0xc42u) |= 1u;
            RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) |= 8u;
            RAM_U32(GX9_OIS_CTRL_BASE + 0x50u) = 0u;
            RAM_U32(GX9_OIS_CTRL_BASE + 0x54u) = 0u;
            gx9_ext_ois_mark_dirty_and_enqueue();
        }
        if (RAM_U8(GX9_SENSOR_CTRL_CTX_BASE + 0x1bfu) == 1u) {
            u32 cur_sync = RAM_U32(GX9_OIS_CTRL_BASE + 0x50u);
            if (cur_sync == 1u &&
                (RAM_U32(GX9_OIS_CTRL_BASE + 0x54u) == 0u ||
                 RAM_U32(GX9_OIS_CTRL_BASE) == 0u)) {
                RAM_U32(GX9_OIS_CTRL_BASE) = 1u;
                RAM_U16(GX9_LENS_CTX_BASE + 0xc42u) &= 0xfffeu;
                RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) &= 0xf7u;
                gx9_ext_ois_mark_dirty_and_enqueue();
            }
            RAM_U32(GX9_OIS_CTRL_BASE + 0x54u) = cur_sync;
        }

        if (gx9_ext_ois_get_stabilizer_mode() == 2u) {
            u32 sub_mode = RAM_U32(GX9_OIS_CTRL_BASE + 0x28u);
            if (sub_mode == 0u) {
                if (RAM_U8(GX9_LENS_CTX_BASE + 0xc82u) == 0u) {
                    return 0u;
                }
                RAM_U8(GX9_LENS_CTX_BASE + 0xc82u) = 0u;
                return gx9_ois_apply_dual_is_mode(0u);
            }
            if (sub_mode != 1u) {
                return sub_mode;
            }
            if (RAM_U8(GX9_LENS_CTX_BASE + 0xc82u) == 0x80u) {
                return 0x80u;
            }
            RAM_U8(GX9_LENS_CTX_BASE + 0xc82u) = 0x80u;
            return gx9_ois_apply_dual_is_mode(0x40u);
        }

        if (RAM_U8(GX9_LENS_CTX_BASE + 0xc82u) == 0u) {
            return 0u;
        }
        RAM_U8(GX9_LENS_CTX_BASE + 0xc82u) = 0u;
        return gx9_ois_apply_crop_mode(0u);
    }

    /* Active OIS path */
    if ((RAM_U16(GX9_LENS_CTX_BASE + 0xc42u) & 0x0020u) == 0u) {
        RAM_U16(GX9_LENS_CTX_BASE + 0xc42u) |= 0x0020u;
    }

    u32 target_mode = RAM_U32(GX9_OIS_CTRL_BASE + 0x24u);
    if (target_mode == 0u) {
        if (RAM_U32(GX9_OIS_CTRL_BASE) != 0u) {
            RAM_U32(GX9_OIS_CTRL_BASE + 0x14u) = 1u;
            RAM_U32(GX9_OIS_CTRL_BASE) = 0u;
            RAM_U16(GX9_LENS_CTX_BASE + 0xc42u) |= 1u;
            RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) |= 8u;
            gx9_ext_ois_mark_dirty_and_enqueue();
        }
        if (RAM_U8(GX9_LENS_CTX_BASE + 0xc82u) == 0u) {
            return 0u;
        }
        RAM_U8(GX9_LENS_CTX_BASE + 0xc82u) = 0u;
        return gx9_ois_apply_crop_mode(0u);
    }

    if (target_mode == 1u) {
        if (RAM_U8(GX9_LENS_CTX_BASE + 0xc82u) == 0x40u) {
            return 0x40u;
        }
        if (RAM_U32(GX9_OIS_CTRL_BASE) != 0u) {
            RAM_U32(GX9_OIS_CTRL_BASE + 0x14u) = 1u;
            RAM_U32(GX9_OIS_CTRL_BASE) = 0u;
            RAM_U16(GX9_LENS_CTX_BASE + 0xc42u) |= 1u;
            RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) |= 8u;
            gx9_ext_ois_mark_dirty_and_enqueue();
        }
        RAM_U8(GX9_LENS_CTX_BASE + 0xc82u) = 0x40u;
        return gx9_ois_apply_crop_mode(0x40u);
    }

    if (target_mode == 2u) {
        if (RAM_U8(GX9_LENS_CTX_BASE + 0xc82u) == 4u) {
            return 4u;
        }
        u32 status_ptr = RAM_U32(GX9_LENS_CTX_BASE + 0x4d0u);
        if ((RAM_U8(status_ptr + 2u) & 1u) != 0u) {
            RAM_U32(GX9_OIS_CTRL_BASE) = 1u;
            RAM_U16(GX9_LENS_CTX_BASE + 0xc42u) &= 0xfffeu;
            RAM_U8(GX9_LENS_CTX_BASE + 0xb28u) &= 0xf7u;
            gx9_ext_ois_mark_dirty_and_enqueue();
        }
        RAM_U8(GX9_LENS_CTX_BASE + 0xc82u) = 4u;
        return gx9_ois_apply_crop_mode(4u);
    }

    return target_mode;
}

/* @refactored GX9:0x04185296 */
u32 gx9_op_ois_check_trigger_and_queue(void)
{
    if (RAM_U32(GX9_OIS_CTRL_BASE + 0x20u) == 0u ||
        RAM_U8(GX9_SENSOR_CTRL_CTX_BASE + 0x1cu) == 0u ||
        RAM_U32(GX9_SCHED_STEP_STATE_ADDR) == 0xffu) {
        return GX9_OIS_CTRL_BASE;
    }

    if (RAM_U8(GX9_SCHED_MODE_FLAG_07_ADDR) == 1u) {
        RAM_U32(GX9_OIS_CTRL_BASE + 0x20u) = 0u;
        RAM_U32(GX9_OIS_CTRL_BASE + 0x1cu) = 1u;
        RAM_U32(GX9_OIS_UPDATE_REQ_FLAG_ADDR) = 1u;
        u32 op0b_state = gx9_op_queue_get_entry_state(0x0bu);
        if (op0b_state == 0u) {
            return gx9_ext_op_enqueue_simple(0x0bu);
        }
        return op0b_state;
    }

    u32 status_ptr = RAM_U32(GX9_LENS_CTX_BASE + 0x4d0u);
    if (RAM_U16(status_ptr) >= 0x2000u) {
        RAM_U32(GX9_OIS_CTRL_BASE + 0x20u) = 0u;
        return gx9_ext_op_enqueue_simple(0x37u);
    }
    return GX9_OIS_CTRL_BASE;
}

/* Reviewed original GX9 1.4 ARM/Thumb lower USB controller, task 0x6c mode
 * router, descriptor builders, and SCSI / CDB E5 raw-storage C reconstruction.
 *
 * Covers 57 complete functions in postboot5.plaintext.bin (0x053b0000):
 * - Cluster A (23 functions, 0x053f9dd0..0x053fa522):
 *     ARM LDREX/STREX hardware spinlock (0x60000 + id*64), USB PHY/clock power
 *     on/off (0x7c342618, 0x7c342c94, USB controller MMIO 0x7c015000+0x58,
 *     IRQs 0x30100003/0x30100004), bus-event bit-0 check, CPU->DMA bus-address
 *     translator, open/close/connect/disconnect/reset/setup/bulk/stall wrappers
 *     around RTOS USB driver 0x48b09f0..0x48b0a5c, and PHY mux register
 *     0x7c1502f0 8-nibble writer.
 * - Cluster B (10 functions, 0x05401140..0x05401306):
 *     Task 0x6c mailbox-0x76 ring poster (10x20B at 0x08aa8544), init, mode
 *     get/set (0x089b8768+8), 10-way mode dispatcher (TBB) + 7-way idle-config
 *     dispatcher (TBB), 7-way bus-event/disconnect dispatcher (TBB), event-flag
 *     0x76 wrapper, reject reply, and 18B Device / 9B Config descriptor builders.
 * - Cluster C (24 functions, 0x053fcfc8..0x053fdae0):
 *     Complete GX9 SCSI CBW parser ("USBC"), 11-CDB dispatcher (00/03/08/0a/
 *     28/2a/a8/aa/e2/e4/e5), CSW builder/finisher (TBB), sense code table,
 *     READ/WRITE 6/10/12, REQUEST SENSE, TEST UNIT READY, CDB E2/E4 CPU-memory
 *     read setup, CDB E5 dispatcher + all 6 vendor selectors (3d bank write,
 *     3e bank/NAND read, a3 raw storage info, a4 raw storage read, a5 raw
 *     storage write, a6 raw storage erase), and E5 completion CSW wrappers.
 *
 * Static Capstone disassembly and C11 syntax compilation only; not rebuildable
 * firmware and not a claim of runtime or hardware execution equivalence.
 */
#include <stdint.h>

typedef uint8_t  u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef int32_t  s32;

/* External RTOS / USB-driver / storage / postboot5 callees */
extern u32  gx9_rtos_irq_disable(u32 irq_id);                            /* 0x048b0920 */
extern u32  gx9_rtos_sleep_ms(u32 ms);                                   /* 0x048b096c */
extern void gx9_rtos_memcpy_tag(void *dst, const char *src);             /* 0x048b0994 */
extern u32  gx9_rtos_sys_query(u32 id, void *out);                       /* 0x048b09b0 */
extern u32  gx9_rtos_pmic_ctl(const u32 *pair);                          /* 0x048b09b4 */
extern u32  gx9_rtos_snd_mbx(u32 mbx_id, void *msg);                     /* 0x048b08c4 */
extern u32  gx9_rtos_clr_flg(u32 flg_id, u32 pat);                       /* 0x048b06a0 */
extern u32  gx9_rtos_wai_flg(u32 flg_id, u32 pat, u32 *out);             /* 0x048b06a4 */
extern u32  gx9_rtos_nand_read_bank(u32 nand_addr, u32 dst, u32 len);    /* 0x048b08b8 */
extern u32  gx9_rtos_raw_storage_erase(u32 part, u32 start, u32 count);  /* 0x048b0514 */
extern u32  gx9_rtos_raw_storage_read(u32 part, u32 start, u32 count,
                                      void *buf);                        /* 0x048b0518 */
extern u32  gx9_rtos_raw_storage_info(void *info_24b);                   /* 0x048b051c */
extern u32  gx9_rtos_usb_open_mbx(u32 mbx_id, u32 mode);                 /* 0x048b09f0 */
extern u32  gx9_rtos_usb_ep_stall(u8 ep);                                /* 0x048b09f8 */
extern u32  gx9_rtos_usb_reset(void);                                    /* 0x048b0a10 */
extern u32  gx9_rtos_usb_disconnect(void);                               /* 0x048b0a14 */
extern u32  gx9_rtos_usb_connect(void *work, void *cfg);                 /* 0x048b0a24 */
extern u32  gx9_rtos_usb_bulk_out(void *req_addr, void *req_len);        /* 0x048b0a28 */
extern u32  gx9_rtos_usb_bulk_in(void *req_addr, void *req_len);         /* 0x048b0a2c */
extern u32  gx9_rtos_usb_get_speed(void);                                /* 0x048b0a30 */
extern u32  gx9_rtos_usb_get_setup(void *pkt_ptr);                       /* 0x048b0a34 */
extern u32  gx9_rtos_usb_stop(void);                                     /* 0x048b0a38 */
extern u32  gx9_rtos_usb_start(void);                                    /* 0x048b0a3c */
extern void gx9_rtos_usb_preinit(void);                                  /* 0x048b0a44 */
extern u32  gx9_rtos_usb_close(void);                                    /* 0x048b0a48 */
extern u32  gx9_rtos_usb_init(void *work, void *cfg);                    /* 0x048b0a4c */
extern u32  gx9_rtos_usb_ep_ctl_c(void);                                 /* 0x048b0a54 */
extern u32  gx9_rtos_usb_ep_ctl_b(void);                                 /* 0x048b0a58 */
extern u32  gx9_rtos_usb_ep_ctl_a(void);                                 /* 0x048b0a5c */
extern void gx9_pb5_memzero(void *dst, u32 len);                         /* 0x053ea844 */
extern void gx9_pb5_memcpy(void *dst, const void *src, u32 len);         /* 0x053ea84c */
extern u32  gx9_pb5_storage_rw(u32 op, u32 lba, u32 blocks, void *buf);  /* 0x053f91a8 */
extern u32  gx9_pb5_bank_size(u32 area, u32 zero);                       /* 0x053fb98e */
extern void gx9_pb5_mode4_dispatch(void *msg);                           /* 0x05401d0a */
extern void gx9_pb5_mode5_dispatch(void *msg);                           /* 0x05400ebc */
extern void gx9_pb5_mode06_dispatch(void *msg);                          /* 0x054025ce */
extern void gx9_pb5_mode1_dispatch(void *msg);                           /* 0x054033a4 */
extern void gx9_pb5_idle_cfg_4(void *arg);                               /* 0x05401832 */
extern void gx9_pb5_idle_cfg_06(void *arg);                              /* 0x0540223e */
extern void gx9_pb5_idle_cfg_12(void *arg);                              /* 0x05402bde */
extern void gx9_pb5_idle_cfg_5(void *arg);                               /* 0x05400bb0 */
extern void gx9_pb5_bus_evt_mode4(void *evt);                            /* 0x05401998 */
extern void gx9_pb5_bus_evt_mode5(void *evt);                            /* 0x05400c72 */
extern void gx9_pb5_bus_evt_mode06(void *evt);                           /* 0x054023be */
extern void gx9_pb5_bus_evt_mode1(void *evt);                            /* 0x05402dae */
extern void gx9_pb5_usb6c_hw_setup(void);                                /* 0x05401560 */

/* Shared state structures */
typedef struct {
    u16 last_err;       /* +0x00 */
    u16 pad02;          /* +0x02 */
    u32 xfer_buf;       /* +0x04 */
    u32 xfer_len;       /* +0x08 */
    u32 state0c;        /* +0x0c */
    u32 state10;        /* +0x10 */
    u32 bus_evt_word;   /* +0x14 */
    u32 bus_evt_ptr;    /* +0x18 */
    u32 raw_msg_word;   /* +0x1c */
} gx9_usb_hw_state_t;   /* 0x089b86b0 */

typedef struct {
    u8  raw_part;       /* +0x00 */
    u8  pad01;          /* +0x01 */
    u16 sense_key;      /* +0x02 */
    u16 sense_asc;      /* +0x04 */
    u16 sense_ascq;     /* +0x06 */
    u16 scsi_phase;     /* +0x08 */
    u16 cbw_bad;        /* +0x0a */
    u16 csw_pending;    /* +0x0c */
    u16 pad0e;          /* +0x0e */
    u32 pad10;          /* +0x10 */
    u32 raw_start;      /* +0x14 */
    u32 raw_count;      /* +0x18 */
} gx9_scsi_state_t;     /* 0x089b8720 */

typedef struct {
    u8  dir_flags;      /* +0x00 (0x80=IN, 0x00=OUT) */
    u8  pad01[3];
    u32 alt_mode;       /* +0x04 */
    u32 cur_ptr;        /* +0x08 */
    u32 cur_len;        /* +0x0c */
    u32 rem_len;        /* +0x10 */
    u32 done_len;       /* +0x14 */
    u32 orig_ptr;       /* +0x18 */
    u32 orig_len;       /* +0x1c */
    u32 zero20;         /* +0x20 */
    u32 zero24;         /* +0x24 */
} gx9_scsi_xfer_t;      /* 0x08aa8308 */

typedef struct {
    u8  sig[4];         /* +0x00 "USBC" */
    u32 pad04;          /* +0x04 */
    u32 tag;            /* +0x08 */
    u32 data_len;       /* +0x0c */
    u8  flags;          /* +0x10 */
    u8  lun;            /* +0x11 */
    u8  cb_len;         /* +0x12 */
    u8  pad13;          /* +0x13 */
    u8  cdb[16];        /* +0x14 */
    u8  pad24[0x54];
    u8  csw_sig[4];     /* +0x78 "USBS" (at 0x08aa82d8 = 0x08aa8308 - 0x30) */
    u32 csw_pad7c;
    u32 csw_tag;        /* +0x80 */
    u32 csw_residue;    /* +0x84 */
    u8  csw_status;     /* +0x88 */
} gx9_cbw_csw_t;        /* 0x08aa8260 = 0x08aa8308 - 0xa8 */

extern gx9_usb_hw_state_t g_usb_hw;                 /* 0x089b86b0 */
extern u8                 g_usb_hw_aux[0x40];       /* 0x08aa7b40 */
extern u32                g_usb_hw_cfg[4];          /* 0x089b877c */
extern u8                 g_usb_hw_work[256];       /* 0x08aa9780 */
extern u32                g_usb_dma_fn_ptr;         /* 0x05ec1ae8 */
extern u32                g_mbx77_id;               /* 0x0458ffec */
extern u32                g_sender_6c_id;           /* 0x0458fb04 */
extern u16                g_usb6c_ring_idx;         /* 0x089b8768 */
extern u32                g_usb6c_init_arg;         /* 0x089b876c */
extern u32                g_usb6c_mode;             /* 0x089b8770 */
extern u32                g_usb6c_ring[10][5];      /* 0x08aa8544 */
extern u8                 g_usb6c_reject_buf[16];   /* 0x08aa8620 */
extern u16                g_usb_desc_flag;          /* 0x03eb5c26 */
extern u16                g_eep_bank_ver;           /* 0x03eb5c28 */
extern u8                 g_sys_mode_block[0x20];   /* 0x06126b28 */
extern u32                g_scsi_e5_total;          /* 0x089b8704 */
extern u32                g_scsi_e5_done;           /* 0x089b86f4 */
extern gx9_scsi_state_t   g_scsi_state;             /* 0x089b8720 */
extern gx9_scsi_xfer_t    g_scsi_xfer;              /* 0x08aa8308 */
extern gx9_cbw_csw_t      g_scsi_cbw;               /* 0x08aa8260 */
extern u8                 g_scsi_sense_buf[64];     /* 0x08aa7c08 */
extern u16                g_scsi_flag_buf[4];       /* 0x08aa7b68 */
extern u8                 g_scsi_rw_state[0x40];    /* 0x08aa7b7c */
extern u8                 g_scsi_stage_bank[0x20000]; /* 0x193d6800 */
extern u8                 g_scsi_stage_raw[0x20000];  /* 0x1942d400 */

/* MMIO register pointers */
extern volatile u32       g_spinlock_bank[16][16];  /* 0x00060000 */
extern volatile u32       g_usb_clk_reg;            /* 0x7c342618 */
extern volatile u32       g_usb_rst_reg;            /* 0x7c342c94 */
extern volatile u32       g_usb_ctrl_mmio[0x40];    /* 0x7c015000 (+0x58 = [22]) */
extern volatile u32       g_usb_phy_mux[2];         /* 0x7c1502f0 */

/* Forward declarations within this compilation unit */
void gx9_usb_hw_delay_loop(u32 count);
void gx9_usb_hw_spinunlock(u32 lock_id, const u32 *saved_cpsr);
u32  gx9_usb6c_post_mbx76(u32 kind, void *arg);
void gx9_usb6c_reject_reply(void);
void gx9_scsi_csw_write(u32 tag, u32 residue, u8 status);
void gx9_scsi_csw_finish(u32 mode);
void gx9_scsi_set_sense(u32 code);

/* =========================================================================
 * Cluster A: GX9 Hardware USB Controller, Spinlock & EP Driver (053f9dd0..053fa522)
 * ========================================================================= */

/* 053f9dd0..053f9e0a */
void gx9_usb_hw_spinlock(u32 lock_id, u32 *saved_cpsr_out) {
    volatile u32 *slot = &g_spinlock_bank[lock_id][0];
    u32 saved = 0; /* MRS APSR; CPSID I */
    while (*slot & 1u) {
        /* LDREX/STREX spin until bit 0 acquired */
    }
    *slot |= 1u;
    gx9_usb_hw_delay_loop(0u);
    *saved_cpsr_out = saved;
}

/* 053f9e0a..053f9e72 */
void gx9_usb_hw_phy_power_on(void) {
    u32 pmic[2];
    u32 cpsr = 0;
    g_usb_clk_reg |= 0x0fu;
    pmic[0] = 0x202u; pmic[1] = 0u;
    gx9_rtos_pmic_ctl(pmic);
    g_usb_rst_reg |= 0x11000u;
    gx9_usb_hw_spinlock(2u, &cpsr);
    g_usb_ctrl_mmio[0x58u / 4u] |= 0x4000u;
    gx9_usb_hw_spinunlock(2u, &cpsr);
    gx9_usb_hw_spinlock(2u, &cpsr);
    g_usb_ctrl_mmio[0x58u / 4u] |= 0x2000u;
    gx9_usb_hw_spinunlock(2u, &cpsr);
    pmic[0] = 0x30au; pmic[1] = 0u;
    gx9_rtos_pmic_ctl(pmic);
}

/* 053f9e72..053f9e8c */
void gx9_usb_hw_driver_init(void) {
    gx9_rtos_usb_preinit();
    g_usb_hw.state0c = 0u;
    g_usb_hw_aux[0x26] = 0u; g_usb_hw_aux[0x27] = 0u;
    g_usb_hw_aux[0x24] = 0u; g_usb_hw_aux[0x25] = 0u;
    g_usb_hw.state10 = 0u;
    gx9_usb_hw_phy_power_on();
}

/* 053f9e8c..053f9eae */
u32 gx9_usb_hw_check_bus_evt(u32 msg_word) {
    g_usb_hw.raw_msg_word = msg_word;
    if ((msg_word & 1u) == 0u) return 0u;
    g_usb_hw.bus_evt_ptr = (u32)(uintptr_t)&g_usb_hw.bus_evt_word;
    gx9_pb5_memcpy(&g_usb_hw.bus_evt_word, &msg_word, 4u);
    return 1u;
}

/* 053f9eae..053f9eb4 */
u32 *gx9_usb_hw_get_evt_buf(void) {
    return &g_usb_hw.bus_evt_word;
}

/* 053f9eb4..053f9ed4 */
u32 gx9_usb_hw_dma_addr_xlate(u32 cpu_addr) {
    if (cpu_addr - 0x20000000u < 0x10000000u) return cpu_addr;
    u32 low28 = cpu_addr & 0x0fffffffu;
    if (cpu_addr < 0x50000000u) return low28 + 0x10000000u;
    return low28 - 0x30000000u;
}

/* 053f9ed4..053f9f74 */
void gx9_usb_hw_phy_power_off(void) {
    u32 pmic[2], q = 0, cpsr = 0;
    gx9_rtos_sys_query(0x0eu, &q);
    gx9_rtos_irq_disable(0x30100003u);
    gx9_rtos_irq_disable(0x30100004u);
    pmic[0] = 0x30au; pmic[1] = 0u;
    gx9_rtos_pmic_ctl(pmic);
    gx9_rtos_sleep_ms(1u);
    pmic[0] = 0x30au; pmic[1] = 1u;
    gx9_rtos_pmic_ctl(pmic);
    gx9_usb_hw_spinlock(2u, &cpsr);
    g_usb_ctrl_mmio[0x58u / 4u] &= ~0x4000u;
    gx9_usb_hw_spinunlock(2u, &cpsr);
    gx9_usb_hw_spinlock(2u, &cpsr);
    g_usb_ctrl_mmio[0x58u / 4u] &= ~0x2000u;
    gx9_usb_hw_spinunlock(2u, &cpsr);
    g_usb_rst_reg &= ~0x11000u;
    pmic[0] = 0x202u; pmic[1] = 0u;
    gx9_rtos_pmic_ctl(pmic);
    gx9_rtos_sleep_ms(1u);
    pmic[0] = 0x202u; pmic[1] = 1u;
    gx9_rtos_pmic_ctl(pmic);
    g_usb_clk_reg &= ~0x0fu;
}

/* 053f9f74..053f9fac */
u32 gx9_usb_hw_open(void) {
    gx9_usb_hw_phy_power_off();
    g_usb_dma_fn_ptr = 0x053f9eb5u; /* Thumb entry of usb_hw_dma_addr_xlate */
    u32 r = gx9_rtos_usb_init(g_usb_hw_work, g_usb_hw_cfg);
    g_usb_hw.last_err = (u16)r;
    if (r != 0u) return 3u;
    r = gx9_rtos_usb_open_mbx(g_mbx77_id, 1u);
    g_usb_hw.last_err = (u16)r;
    if (r != 0u) return 3u;
    r = gx9_rtos_usb_start();
    g_usb_hw.last_err = (u16)r;
    return (r == 0u) ? 0u : 3u;
}

/* 053f9fac..053f9fd0 */
u32 gx9_usb_hw_close(void) {
    gx9_rtos_usb_disconnect();
    u32 r = gx9_rtos_usb_stop();
    g_usb_hw.last_err = (u16)r;
    if (r != 0u) return 3u;
    r = gx9_rtos_usb_close();
    g_usb_hw.last_err = (u16)r;
    if (r != 0u) return 3u;
    gx9_usb_hw_phy_power_on();
    return 0u;
}

/* 053f9fd0..053f9fe6 */
u32 gx9_usb_hw_connect(void) {
    u32 r = gx9_rtos_usb_connect(g_usb_hw_work, g_usb_hw_cfg);
    g_usb_hw.last_err = (u16)r;
    return (r == 0u) ? 0u : 3u;
}

/* 053f9fe6..053f9ff8 */
u32 gx9_usb_hw_disconnect(void) {
    u32 r = gx9_rtos_usb_disconnect();
    g_usb_hw.last_err = (u16)r;
    return (r == 0u) ? 0u : 3u;
}

/* 053f9ff8..053fa00a */
u32 gx9_usb_hw_reset(void) {
    u32 r = gx9_rtos_usb_reset();
    g_usb_hw.last_err = (u16)r;
    return (r == 0u) ? 0u : 3u;
}

/* 053fa00a..053fa07e */
u32 gx9_usb_hw_get_setup(u16 *out_setup) {
    u8 raw[8] = {0};
    u8 *ptr = raw;
    u32 r = gx9_rtos_usb_get_setup(&ptr);
    out_setup[0] = raw[0];
    out_setup[1] = raw[1];
    out_setup[2] = (u16)(raw[2] | ((u16)raw[3] << 8));
    out_setup[3] = (u16)(raw[4] | ((u16)raw[5] << 8));
    out_setup[4] = (u16)(raw[6] | ((u16)raw[7] << 8));
    if (r == 0u) {
        out_setup[0x13] = 0u;
        u32 spd = gx9_rtos_usb_get_speed();
        if (spd == 0u || spd == 1u) out_setup[0x12] = (u16)spd;
        else if (spd == 0xfffdu) out_setup[0x12] = 0u;
        return 0u;
    }
    if (r == 1u || r == 2u) {
        out_setup[0x13] = (u16)r;
        return 0u;
    }
    return 3u;
}

/* 053fa07e..053fa08e */
u32 gx9_usb_hw_ep_ctl_a(void) {
    return (gx9_rtos_usb_ep_ctl_a() == 0u) ? 0u : 3u;
}

/* 053fa08e..053fa09e */
u32 gx9_usb_hw_ep_ctl_b(void) {
    return (gx9_rtos_usb_ep_ctl_b() == 0u) ? 0u : 3u;
}

/* 053fa09e..053fa0a2 */
u32 gx9_usb_hw_ep_nop(void) {
    return 0u;
}

/* 053fa0a2..053fa0b2 */
u32 gx9_usb_hw_ep_ctl_c(void) {
    return (gx9_rtos_usb_ep_ctl_c() == 0u) ? 0u : 3u;
}

/* 053fa0b2..053fa0d8 */
u32 gx9_usb_hw_bulk_in_req(u32 buf, u32 len) {
    if ((len & 0x1ffu) != 0u || len == 0u || buf == 0u) return 2u;
    g_usb_hw.xfer_buf = buf;
    g_usb_hw.xfer_len = len;
    return (gx9_rtos_usb_bulk_in(&g_usb_hw.xfer_buf, &g_usb_hw.xfer_len) == 0u) ? 0u : 3u;
}

/* 053fa0d8..053fa0f8 */
u32 gx9_usb_hw_bulk_out_req(u32 buf, u32 len) {
    if (buf == 0u) return 2u;
    g_usb_hw.xfer_buf = buf;
    g_usb_hw.xfer_len = len;
    return (gx9_rtos_usb_bulk_out(&g_usb_hw.xfer_buf, &g_usb_hw.xfer_len) == 0u) ? 0u : 3u;
}

/* 053fa0f8..053fa108 */
u32 gx9_usb_hw_ep_stall(u32 ep) {
    return (gx9_rtos_usb_ep_stall((u8)ep) == 0u) ? 0u : 3u;
}

/* 053fa108..053fa1e6 (TBB 8-entry nibble selector at 0x053fa130) */
u32 gx9_usb_hw_phy_reg_set(u32 nibble_idx, u32 val) {
    u32 cpsr = 0u;
    gx9_usb_hw_spinlock(1u, &cpsr);
    u32 cur = g_usb_phy_mux[0];
    cur = g_usb_phy_mux[0]; cur = g_usb_phy_mux[0]; cur = g_usb_phy_mux[0];
    if (nibble_idx < 8u) {
        u32 shift = nibble_idx * 4u;
        cur = (cur & ~(0x0fu << shift)) | (val << shift);
    } else {
        cur = 0u;
    }
    /* Synchronized 6-write register flush to 0x7c1502f0 and 0x7c1502f4 */
    for (u32 i = 0; i < 6u; ++i) g_usb_phy_mux[0] = cur;
    for (u32 i = 0; i < 6u; ++i) g_usb_phy_mux[1] = cur;
    gx9_usb_hw_spinunlock(1u, &cpsr);
    gx9_rtos_irq_disable(0x30100003u);
    gx9_rtos_irq_disable(0x30100004u);
    return 1u;
}

/* 053fa4c8..053fa4ee */
void gx9_usb_hw_delay_loop(u32 count) {
    s32 iters = (s32)count / 10;
    for (s32 i = 0; i < iters; ++i) {
        /* 10 NOPs per loop iteration */
    }
}

/* 053fa4ee..053fa522 */
void gx9_usb_hw_spinunlock(u32 lock_id, const u32 *saved_cpsr) {
    volatile u32 *slot = &g_spinlock_bank[lock_id][0];
    u32 cpsr = *saved_cpsr;
    gx9_usb_hw_delay_loop(0x1860u);
    (void)*(volatile u32 *)(uintptr_t)0x10000000u; /* bus drain read */
    *slot &= ~1u; /* LDREX/STREX clear bit 0 */
    (void)cpsr;   /* MSR CPSR_c, saved */
}

/* =========================================================================
 * Cluster B: Task 0x6c Mode Router, Mailbox 0x76 Poster & Descriptors
 * ========================================================================= */

/* 05401140..05401182 */
u32 gx9_usb6c_post_mbx76(u32 kind, void *arg) {
    u32 idx = g_usb6c_ring_idx;
    u32 *slot = g_usb6c_ring[idx];
    slot[0] = 0u;
    slot[1] = g_sender_6c_id;
    slot[2] = kind;
    slot[3] = (u32)(uintptr_t)arg;
    slot[4] = 0u;
    u32 err = gx9_rtos_snd_mbx(0x76u, slot);
    u16 next = (u16)(g_usb6c_ring_idx + 1u);
    g_usb6c_ring_idx = (next < 10u) ? next : 0u;
    return (err == 0u) ? 1u : 0u;
}

/* 05401182..054011a6 */
u32 gx9_usb6c_init(void) {
    g_usb6c_ring_idx = 0u;
    g_usb6c_mode = 9u;
    gx9_usb_hw_driver_init();
    gx9_pb5_usb6c_hw_setup();
    g_usb6c_init_arg = 0u;
    return gx9_usb6c_post_mbx76(0u, &g_usb6c_init_arg);
}

/* 054011a6..054011ac */
u32 gx9_usb6c_get_mode(void) {
    return g_usb6c_mode;
}

/* 054011ac..0540120a (10-way mode TBB @ 054011ba, 7-way idle-cfg TBB @ 054011ec) */
void gx9_usb6c_mode_dispatch(u8 *msg) {
    u16 mode = (u16)g_usb6c_mode;
    switch (mode) {
    case 0u: case 6u: gx9_pb5_mode06_dispatch(msg); return;
    case 1u:          gx9_pb5_mode1_dispatch(msg);  return;
    case 4u:          gx9_pb5_mode4_dispatch(msg);  return;
    case 5u:          gx9_pb5_mode5_dispatch(msg);  return;
    case 9u: {
        if (!msg || msg[2] != 1u) return;
        u16 *cfg = (u16 *)(uintptr_t)*(u32 *)(msg + 4);
        if (!cfg) { gx9_usb6c_reject_reply(); return; }
        switch (cfg[0]) {
        case 0u: case 6u: gx9_pb5_idle_cfg_06(cfg); return;
        case 1u: case 2u: gx9_pb5_idle_cfg_12(cfg); return;
        case 4u:          gx9_pb5_idle_cfg_4(cfg);  return;
        case 5u:          gx9_pb5_idle_cfg_5(cfg);  return;
        default:          gx9_usb6c_reject_reply(); return;
        }
    }
    default: return;
    }
}

/* 0540120a..05401232 (7-way bus-event TBB @ 05401218) */
void gx9_usb6c_bus_evt_dispatch(void *evt) {
    u16 mode = (u16)g_usb6c_mode;
    switch (mode) {
    case 0u: case 6u: gx9_pb5_bus_evt_mode06(evt); return;
    case 1u:          gx9_pb5_bus_evt_mode1(evt);  return;
    case 4u:          gx9_pb5_bus_evt_mode4(evt);  return;
    case 5u:          gx9_pb5_bus_evt_mode5(evt);  return;
    default: return;
    }
}

/* 05401232..05401238 */
void gx9_usb6c_set_mode(u32 mode) {
    g_usb6c_mode = mode;
}

/* 05401238..05401252 */
void gx9_usb6c_flag76_ctl(u32 op, u32 *out) {
    if (op == 0u) gx9_rtos_clr_flg(0x76u, 2u);
    else if (op == 1u) gx9_rtos_wai_flg(0x76u, 2u, out);
}

/* 05401252..05401266 */
void gx9_usb6c_reject_reply(void) {
    *(u16 *)(g_usb6c_reject_buf + 0) = 0u;
    *(u16 *)(g_usb6c_reject_buf + 4) = 0u;
    *(u32 *)(g_usb6c_reject_buf + 12) = 2u;
    gx9_usb6c_post_mbx76(3u, g_usb6c_reject_buf);
}

/* 05401274..054012ca */
u32 gx9_usb6c_build_dev_desc(u8 *dst, u8 dev_cls, u8 dev_sub, u8 dev_proto,
                             u16 vid, u16 pid, u8 num_cfg) {
    dst[0] = 0x12u; dst[1] = 0x01u; dst[2] = 0x00u; dst[3] = 0x02u;
    dst[4] = dev_cls; dst[5] = dev_sub; dst[6] = dev_proto; dst[7] = 0x40u;
    dst[8] = (u8)(vid & 0xffu); dst[9] = (u8)(vid >> 8);
    dst[10] = (u8)(pid & 0xffu); dst[11] = (u8)(pid >> 8);
    dst[12] = 0x00u; dst[13] = 0x01u; dst[14] = 0x01u; dst[15] = 0x02u;
    dst[16] = (g_usb_desc_flag == 1u) ? 3u : 0u;
    dst[17] = num_cfg;
    return 0x12u;
}

/* 054012ca..05401306 */
u32 gx9_usb6c_build_cfg_desc(u8 *dst, u8 num_if, u8 cfg_val, u32 power_mode) {
    dst[0] = 0x09u; dst[1] = 0x02u; dst[2] = 0x27u; dst[3] = 0x00u;
    dst[4] = num_if; dst[5] = cfg_val; dst[6] = 0x00u;
    if (power_mode == 1u)      { dst[7] = 0x80u; dst[8] = 0xfau; }
    else if (power_mode == 2u) { dst[7] = 0x80u; dst[8] = 0x70u; }
    else                       { dst[7] = 0xc0u; dst[8] = 0x01u; }
    return 0x09u;
}

/* =========================================================================
 * Cluster C: GX9 SCSI CBW, Sense, READ/WRITE, E2/E4 & CDB E5 (3d/3e/a3..a6)
 * ========================================================================= */

/* 053fcfc8..053fcfe6 */
void gx9_scsi_csw_write(u32 tag, u32 residue, u8 status) {
    gx9_rtos_memcpy_tag(g_scsi_cbw.csw_sig, "USBS");
    g_scsi_cbw.csw_tag = tag;
    g_scsi_cbw.csw_residue = residue;
    g_scsi_cbw.csw_status = status;
}

/* 053fcfe6..053fd018 (6-way TBB @ 053fd002) */
void gx9_scsi_csw_finish(u32 mode) {
    g_scsi_state.csw_pending = 0u;
    u32 tag = g_scsi_cbw.csw_tag;
    u32 res = g_scsi_cbw.csw_residue;
    u8  st  = g_scsi_cbw.csw_status;
    if (mode >= 6u) return;
    gx9_scsi_csw_write(tag, res, st);
    if (mode == 5u) g_scsi_flag_buf[2] = 0u;
}

/* 053fd018..053fd08e */
void gx9_scsi_set_sense(u32 code) {
    if (code == 0u)       { g_scsi_state.sense_key = 0u; g_scsi_state.sense_asc = 0x00u; g_scsi_state.sense_ascq = 0u; }
    else if (code == 1u)  { g_scsi_state.sense_key = 5u; g_scsi_state.sense_asc = 0x20u; g_scsi_state.sense_ascq = 0u; }
    else if (code == 2u)  { g_scsi_state.sense_key = 5u; g_scsi_state.sense_asc = 0x26u; g_scsi_state.sense_ascq = 2u; }
    else if (code == 3u)  { g_scsi_state.sense_key = 5u; g_scsi_state.sense_asc = 0x24u; g_scsi_state.sense_ascq = 0u; }
    else if (code == 0x101u) { g_scsi_state.sense_key = 3u; g_scsi_state.sense_asc = 0x30u; g_scsi_state.sense_ascq = 1u; }
    else if (code == 0x102u) { g_scsi_state.sense_key = 2u; g_scsi_state.sense_asc = 0x3au; g_scsi_state.sense_ascq = 0u; }
    else if (code == 0x103u) { g_scsi_state.sense_key = 6u; g_scsi_state.sense_asc = 0x29u; g_scsi_state.sense_ascq = 0u; }
    else if (code == 0x104u) { g_scsi_state.sense_key = 6u; g_scsi_state.sense_asc = 0x28u; g_scsi_state.sense_ascq = 0u; }
}

/* 053fd08e..053fd138 */
u32 gx9_scsi_parse_cbw(const u8 *src) {
    g_scsi_flag_buf[2] = 0u;
    for (u16 i = 0; i < 4u; ++i) g_scsi_cbw.sig[i] = *src++;
    if (g_scsi_cbw.sig[0] != 'U' || g_scsi_cbw.sig[1] != 'S' ||
        g_scsi_cbw.sig[2] != 'B' || g_scsi_cbw.sig[3] != 'C') {
        g_scsi_state.cbw_bad = 1u;
        gx9_scsi_set_sense(2u);
        gx9_scsi_csw_finish(6u);
        return 0u;
    }
    u8 *p_tag = (u8 *)&g_scsi_cbw.tag;
    for (u16 i = 0; i < 4u; ++i) p_tag[i] = *src++;
    u8 *p_len = (u8 *)&g_scsi_cbw.data_len;
    for (u16 i = 0; i < 4u; ++i) p_len[i] = *src++;
    g_scsi_cbw.flags  = src[0];
    g_scsi_cbw.lun    = src[1];
    g_scsi_cbw.cb_len = src[2];
    src += 3;
    for (u16 i = 0; i < 16u; ++i) g_scsi_cbw.cdb[i] = *src++;
    return 1u;
}

/* 053fd138..053fd16e */
u32 gx9_scsi_unsupported(void) {
    g_scsi_cbw.csw_tag = g_scsi_cbw.tag;
    g_scsi_cbw.csw_residue = g_scsi_cbw.data_len;
    g_scsi_cbw.csw_status = 1u;
    gx9_scsi_set_sense(1u);
    gx9_scsi_csw_finish((g_scsi_cbw.flags & 0x80u) ? 2u : 4u);
    g_scsi_state.scsi_phase = 0x0bu;
    return 0u;
}

/* 053fd16e..053fd274 (CDB 0x0a/0x2a/0xaa WRITE 6/10/12) */
u32 gx9_scsi_write_cmd(void) {
    u8 op = g_scsi_cbw.cdb[0];
    u32 lba = 0u, blks = 0u;
    if (op == 0x0au) {
        lba = ((u32)(g_scsi_cbw.cdb[1] & 0x1fu) << 16) |
              ((u32)g_scsi_cbw.cdb[2] << 8) | g_scsi_cbw.cdb[3];
        blks = g_scsi_cbw.cdb[4] ? g_scsi_cbw.cdb[4] : 256u;
    } else if (op == 0x2au) {
        lba = ((u32)g_scsi_cbw.cdb[2] << 24) | ((u32)g_scsi_cbw.cdb[3] << 16) |
              ((u32)g_scsi_cbw.cdb[4] << 8) | g_scsi_cbw.cdb[5];
        blks = ((u32)g_scsi_cbw.cdb[7] << 8) | g_scsi_cbw.cdb[8];
    } else {
        lba = ((u32)g_scsi_cbw.cdb[2] << 24) | ((u32)g_scsi_cbw.cdb[3] << 16) |
              ((u32)g_scsi_cbw.cdb[4] << 8) | g_scsi_cbw.cdb[5];
        blks = ((u32)g_scsi_cbw.cdb[6] << 24) | ((u32)g_scsi_cbw.cdb[7] << 16) |
               ((u32)g_scsi_cbw.cdb[8] << 8) | g_scsi_cbw.cdb[9];
    }
    if (blks == 0u) { gx9_scsi_set_sense(0u); return 1u; }
    gx9_pb5_storage_rw(1u, lba, blks, g_scsi_stage_bank);
    g_scsi_state.scsi_phase = 9u;
    return 1u;
}

/* 053fd2d2..053fd45e (CDB 0x08/0x28/0xa8 READ 6/10/12) */
u32 gx9_scsi_read_cmd(void) {
    u8 op = g_scsi_cbw.cdb[0];
    u32 lba = 0u, blks = 0u;
    if (op == 0x08u) {
        lba = ((u32)(g_scsi_cbw.cdb[1] & 0x1fu) << 16) |
              ((u32)g_scsi_cbw.cdb[2] << 8) | g_scsi_cbw.cdb[3];
        blks = g_scsi_cbw.cdb[4] ? g_scsi_cbw.cdb[4] : 256u;
    } else if (op == 0x28u) {
        lba = ((u32)g_scsi_cbw.cdb[2] << 24) | ((u32)g_scsi_cbw.cdb[3] << 16) |
              ((u32)g_scsi_cbw.cdb[4] << 8) | g_scsi_cbw.cdb[5];
        blks = ((u32)g_scsi_cbw.cdb[7] << 8) | g_scsi_cbw.cdb[8];
    } else {
        lba = ((u32)g_scsi_cbw.cdb[2] << 24) | ((u32)g_scsi_cbw.cdb[3] << 16) |
              ((u32)g_scsi_cbw.cdb[4] << 8) | g_scsi_cbw.cdb[5];
        blks = ((u32)g_scsi_cbw.cdb[6] << 24) | ((u32)g_scsi_cbw.cdb[7] << 16) |
               ((u32)g_scsi_cbw.cdb[8] << 8) | g_scsi_cbw.cdb[9];
    }
    if (blks == 0u) { gx9_scsi_set_sense(0u); return 1u; }
    gx9_pb5_storage_rw(0u, lba, blks, g_scsi_stage_bank);
    g_scsi_e5_total = blks << 9;
    g_scsi_e5_done = 0u;
    g_scsi_xfer.dir_flags = 0x80u;
    g_scsi_xfer.cur_ptr = (u32)(uintptr_t)g_scsi_stage_bank;
    g_scsi_xfer.cur_len = blks << 9;
    g_scsi_state.scsi_phase = 8u;
    return 1u;
}

/* 053fd45e..053fd50a (CDB 0x03 REQUEST SENSE) */
u32 gx9_scsi_request_sense(void) {
    u8 buf[64];
    g_scsi_cbw.csw_tag = g_scsi_cbw.tag;
    g_scsi_cbw.csw_residue = g_scsi_cbw.data_len;
    g_scsi_cbw.csw_status = 0u;
    gx9_pb5_memzero(buf, 64u);
    buf[0]  = 0x70u;
    buf[2]  = (u8)g_scsi_state.sense_key;
    buf[7]  = 0x0au;
    buf[12] = (u8)g_scsi_state.sense_asc;
    buf[13] = (u8)g_scsi_state.sense_ascq;
    for (u16 i = 0; i < 18u; ++i) g_scsi_sense_buf[i] = buf[i];
    u32 n = (u16)g_scsi_cbw.data_len;
    if (n > 18u) n = 18u;
    s32 rem = (s32)g_scsi_cbw.data_len - (s32)n;
    g_scsi_cbw.csw_status = (u8)((rem < 0) ? -rem : rem);
    gx9_scsi_set_sense(0u);
    g_scsi_xfer.dir_flags = 0x80u;
    g_scsi_xfer.cur_ptr = (u32)(uintptr_t)(g_scsi_sense_buf + 18);
    g_scsi_xfer.cur_len = n;
    g_scsi_xfer.rem_len = n;
    g_scsi_xfer.done_len = 0u;
    g_scsi_xfer.orig_ptr = g_scsi_xfer.cur_ptr;
    g_scsi_xfer.orig_len = n;
    g_scsi_xfer.zero20 = 0u;
    g_scsi_xfer.zero24 = 0u;
    g_scsi_xfer.alt_mode = 0u;
    g_scsi_state.scsi_phase = 8u;
    return 1u;
}

/* 053fd50a..053fd532 (CDB 0x00 TEST UNIT READY) */
u32 gx9_scsi_test_unit_ready(void) {
    g_scsi_cbw.csw_tag = g_scsi_cbw.tag;
    g_scsi_cbw.csw_residue = g_scsi_cbw.data_len;
    g_scsi_cbw.csw_status = 0u;
    gx9_scsi_csw_write(g_scsi_cbw.tag, g_scsi_cbw.data_len, 0u);
    g_scsi_state.csw_pending = 0u;
    g_scsi_state.scsi_phase = 0x0bu;
    return 1u;
}

/* 053fd532..053fd596 (CDB E5 selector 0xa6: raw storage erase) */
u32 gx9_scsi_e5_a6_raw_erase(void) {
    g_scsi_e5_total = 0u;
    g_scsi_e5_done = 0u;
    u32 part = g_scsi_cbw.cdb[3];
    u32 start = ((u32)g_scsi_cbw.cdb[4]) | ((u32)g_scsi_cbw.cdb[5] << 8) |
                ((u32)g_scsi_cbw.cdb[6] << 16) | ((u32)g_scsi_cbw.cdb[7] << 24);
    u32 count = ((u32)g_scsi_cbw.cdb[8]) | ((u32)g_scsi_cbw.cdb[9] << 8) |
                ((u32)g_scsi_cbw.cdb[10] << 16) | ((u32)g_scsi_cbw.cdb[11] << 24);
    gx9_rtos_raw_storage_erase(part, start, count);
    gx9_scsi_csw_write(g_scsi_cbw.tag, g_scsi_cbw.data_len, 0u);
    g_scsi_state.csw_pending = 0u;
    g_scsi_state.scsi_phase = 0x0bu;
    return 1u;
}

/* 053fd596..053fd610 (CDB E5 selector 0xa5: raw storage write setup) */
u32 gx9_scsi_e5_a5_raw_write(void) {
    u32 info[6] = {0};
    g_scsi_e5_total = 0u;
    g_scsi_e5_done = 0u;
    gx9_rtos_raw_storage_info(info);
    u8 part = g_scsi_cbw.cdb[3];
    g_scsi_state.raw_part = part;
    g_scsi_state.raw_start = ((u32)g_scsi_cbw.cdb[4]) | ((u32)g_scsi_cbw.cdb[5] << 8) |
                             ((u32)g_scsi_cbw.cdb[6] << 16) | ((u32)g_scsi_cbw.cdb[7] << 24);
    g_scsi_state.raw_count = ((u32)g_scsi_cbw.cdb[8]) | ((u32)g_scsi_cbw.cdb[9] << 8) |
                             ((u32)g_scsi_cbw.cdb[10] << 16) | ((u32)g_scsi_cbw.cdb[11] << 24);
    u32 blk_sz = (part == 0u) ? info[4] : info[1];
    g_scsi_e5_total = g_scsi_state.raw_count * blk_sz;
    g_scsi_xfer.dir_flags = 0u;
    g_scsi_xfer.cur_ptr = (u32)(uintptr_t)g_scsi_stage_raw;
    g_scsi_xfer.cur_len = 6u;
    g_scsi_xfer.rem_len = 6u << 9;
    g_scsi_xfer.done_len = 0u;
    g_scsi_xfer.orig_ptr = (u32)(uintptr_t)g_scsi_stage_raw;
    g_scsi_xfer.orig_len = 6u << 9;
    g_scsi_xfer.zero20 = 0u;
    g_scsi_xfer.zero24 = 0u;
    g_scsi_xfer.alt_mode = 0u;
    g_scsi_state.scsi_phase = 9u;
    return 1u;
}

/* 053fd610..053fd6ca (CDB E5 selector 0xa4: raw storage read) */
u32 gx9_scsi_e5_a4_raw_read(void) {
    u32 info[6] = {0};
    g_scsi_e5_total = 0u;
    g_scsi_e5_done = 0u;
    gx9_rtos_raw_storage_info(info);
    u32 part = g_scsi_cbw.cdb[3];
    u32 start = ((u32)g_scsi_cbw.cdb[4]) | ((u32)g_scsi_cbw.cdb[5] << 8) |
                ((u32)g_scsi_cbw.cdb[6] << 16) | ((u32)g_scsi_cbw.cdb[7] << 24);
    u32 count = ((u32)g_scsi_cbw.cdb[8]) | ((u32)g_scsi_cbw.cdb[9] << 8) |
                ((u32)g_scsi_cbw.cdb[10] << 16) | ((u32)g_scsi_cbw.cdb[11] << 24);
    if (gx9_rtos_raw_storage_read(part, start, count, g_scsi_stage_raw) != 0u) return 0u;
    u32 blk_sz = (part == 0u) ? info[4] : info[1];
    u32 total = count * blk_sz;
    g_scsi_e5_total = total;
    g_scsi_xfer.dir_flags = 0x80u;
    g_scsi_xfer.cur_ptr = (u32)(uintptr_t)g_scsi_stage_raw;
    g_scsi_xfer.cur_len = total;
    g_scsi_xfer.rem_len = total;
    g_scsi_xfer.done_len = 0u;
    g_scsi_xfer.orig_ptr = (u32)(uintptr_t)g_scsi_stage_raw;
    g_scsi_xfer.orig_len = total;
    g_scsi_xfer.zero20 = 0u;
    g_scsi_xfer.zero24 = 0u;
    g_scsi_xfer.alt_mode = 0u;
    g_scsi_state.scsi_phase = 8u;
    return 1u;
}

/* 053fd6ca..053fd730 (CDB E5 selector 0xa3: raw storage geometry 24B) */
u32 gx9_scsi_e5_a3_raw_info(void) {
    u32 info[6];
    gx9_pb5_memzero(info, 24u);
    gx9_rtos_raw_storage_info(info);
    u32 *dst = (u32 *)g_scsi_stage_raw;
    for (u32 i = 0; i < 6u; ++i) dst[i] = info[i];
    g_scsi_e5_total = 24u;
    g_scsi_e5_done = 0u;
    g_scsi_xfer.dir_flags = 0x80u;
    g_scsi_xfer.cur_ptr = (u32)(uintptr_t)g_scsi_stage_raw;
    g_scsi_xfer.cur_len = 24u;
    g_scsi_xfer.rem_len = 24u;
    g_scsi_xfer.done_len = 0u;
    g_scsi_xfer.orig_ptr = (u32)(uintptr_t)g_scsi_stage_raw;
    g_scsi_xfer.orig_len = 24u;
    g_scsi_xfer.zero20 = 0u;
    g_scsi_xfer.zero24 = 0u;
    g_scsi_xfer.alt_mode = 0u;
    g_scsi_state.scsi_phase = 8u;
    return 1u;
}

/* 053fd730..053fd7d0 (CDB E5 selector 0x3d: EEPROM/settings bank write setup) */
u32 gx9_scsi_e5_3d_bank_write(void) {
    *(u16 *)(g_sys_mode_block + 6) = g_eep_bank_ver;
    gx9_pb5_memcpy(g_scsi_cbw.cdb + 0xbc, (const void *)(uintptr_t)0x03ee0000u, 14u);
    g_scsi_e5_done = 0u;
    u32 base;
    switch (g_scsi_cbw.cdb[3]) {
    case 0x10u: case 0x11u: base = 0x03ea0000u; break;
    case 0x21u:             base = 0x03ee0000u; break;
    case 0x22u:             base = 0x03f00000u; break;
    case 0x30u:             base = 0x06126b28u; break;
    default: return 0u;
    }
    u16 woff = (u16)(g_scsi_cbw.cdb[4] | ((u16)g_scsi_cbw.cdb[5] << 8));
    u32 len  = (u32)(g_scsi_cbw.cdb[6] | ((u32)g_scsi_cbw.cdb[7] << 8));
    u32 addr = base + ((u32)woff << 1);
    u32 aligned = ((len >> 9) + (((len & 0x1ffu) != 0u) ? 1u : 0u)) << 9;
    g_scsi_xfer.dir_flags = 0u;
    g_scsi_xfer.cur_ptr = addr;
    g_scsi_xfer.cur_len = len;
    g_scsi_xfer.rem_len = len;
    g_scsi_xfer.done_len = 0u;
    g_scsi_xfer.orig_ptr = addr;
    g_scsi_xfer.orig_len = aligned;
    g_scsi_xfer.zero20 = 0u;
    g_scsi_xfer.zero24 = 0u;
    g_scsi_xfer.alt_mode = 0u;
    g_scsi_state.scsi_phase = 9u;
    return 1u;
}

/* 053fd7d0..053fd8a2 (CDB E5 selector 0x3e: EEPROM/settings bank or NAND read) */
u32 gx9_scsi_e5_3e_bank_read(void) {
    g_scsi_e5_done = 0u;
    u32 base = (u32)(uintptr_t)g_scsi_stage_bank;
    u8 area = g_scsi_cbw.cdb[3];
    u8 view = g_scsi_cbw.cdb[8];
    switch (area) {
    case 0x10u:
        if (view == 2u) base = 0x03ea0000u;
        else gx9_rtos_nand_read_bank(0x40da0000u, base, gx9_pb5_bank_size(area, 0u));
        break;
    case 0x11u:
        if (view == 2u) base = 0x03ea0000u;
        else gx9_rtos_nand_read_bank(0x40dc0000u, base, gx9_pb5_bank_size(area, 0u));
        break;
    case 0x21u:
        if (view == 2u) base = 0x03ee0000u;
        else gx9_rtos_nand_read_bank(0x40de0000u, base, gx9_pb5_bank_size(area, 0u));
        break;
    case 0x22u:
        if (view == 2u) base = 0x03f00000u;
        else gx9_rtos_nand_read_bank(0x40e00000u, base, gx9_pb5_bank_size(area, 0u));
        break;
    case 0x30u:
        base = 0x06126b28u;
        break;
    default: return 0u;
    }
    u16 woff = (u16)(g_scsi_cbw.cdb[4] | ((u16)g_scsi_cbw.cdb[5] << 8));
    u32 len  = (u32)(g_scsi_cbw.cdb[6] | ((u32)g_scsi_cbw.cdb[7] << 8));
    u32 addr = base + ((u32)woff << 1);
    g_scsi_xfer.dir_flags = 0x80u;
    g_scsi_xfer.cur_ptr = addr;
    g_scsi_xfer.cur_len = len;
    g_scsi_xfer.rem_len = len;
    g_scsi_xfer.done_len = 0u;
    g_scsi_xfer.orig_ptr = addr;
    g_scsi_xfer.orig_len = len;
    g_scsi_xfer.zero20 = 0u;
    g_scsi_xfer.zero24 = 0u;
    g_scsi_xfer.alt_mode = 0u;
    g_scsi_state.scsi_phase = 8u;
    return 1u;
}

/* 053fd8a2..053fd906 (CDB E5 dispatcher) */
u32 gx9_scsi_e5_dispatch(void) {
    g_scsi_state.sense_key = 0u;
    g_scsi_state.sense_asc = 0u;
    g_scsi_state.sense_ascq = 0u;
    g_scsi_cbw.csw_tag = g_scsi_cbw.tag;
    g_scsi_cbw.csw_residue = g_scsi_cbw.data_len;
    g_scsi_cbw.csw_status = 0u;
    switch (g_scsi_cbw.cdb[2]) {
    case 0x3eu: gx9_scsi_e5_3e_bank_read();  break;
    case 0x3du: gx9_scsi_e5_3d_bank_write(); break;
    case 0xa3u: gx9_scsi_e5_a3_raw_info();   break;
    case 0xa4u: gx9_scsi_e5_a4_raw_read();   break;
    case 0xa5u: gx9_scsi_e5_a5_raw_write();  break;
    case 0xa6u: gx9_scsi_e5_a6_raw_erase();  break;
    default: break;
    }
    return 1u;
}

/* 053fd906..053fd990 (CDB E2 / E4 CPU-addressed memory read setup) */
u32 gx9_scsi_e2_e4_mem_read(void) {
    g_scsi_state.sense_key = 0u;
    g_scsi_state.sense_asc = 0u;
    g_scsi_state.sense_ascq = 0u;
    g_scsi_cbw.csw_tag = g_scsi_cbw.tag;
    g_scsi_cbw.csw_residue = g_scsi_cbw.data_len;
    g_scsi_cbw.csw_status = 0u;
    u32 addr = ((u32)g_scsi_cbw.cdb[2] << 24) | ((u32)g_scsi_cbw.cdb[3] << 16) |
               ((u32)g_scsi_cbw.cdb[4] << 8)  |  (u32)g_scsi_cbw.cdb[5];
    u32 blks = ((u32)g_scsi_cbw.cdb[7] << 24) | ((u32)g_scsi_cbw.cdb[8] << 16) |
               ((u32)g_scsi_cbw.cdb[9] << 8)  |  (u32)g_scsi_cbw.cdb[10];
    u32 len = blks << 9;
    g_scsi_xfer.dir_flags = 0x80u;
    g_scsi_xfer.cur_ptr = addr;
    g_scsi_xfer.cur_len = len;
    g_scsi_xfer.rem_len = len;
    g_scsi_xfer.done_len = 0u;
    g_scsi_xfer.orig_ptr = addr;
    g_scsi_xfer.orig_len = len;
    g_scsi_xfer.zero20 = 0u;
    g_scsi_xfer.zero24 = 0u;
    u16 m = *(u16 *)(g_sys_mode_block + 0x10);
    g_scsi_xfer.alt_mode = (m == 1u || m == 2u) ? 1u : 0u;
    g_scsi_state.scsi_phase = 8u;
    return 1u;
}

/* 053fd990..053fd9de (11-CDB SCSI CBW dispatcher) */
u32 gx9_scsi_cbw_dispatch(void) {
    switch (g_scsi_cbw.cdb[0]) {
    case 0x00u: return gx9_scsi_test_unit_ready();
    case 0x03u: return gx9_scsi_request_sense();
    case 0x08u: case 0x28u: case 0xa8u: return gx9_scsi_read_cmd();
    case 0x0au: case 0x2au: case 0xaau: return gx9_scsi_write_cmd();
    case 0xe2u: case 0xe4u:             return gx9_scsi_e2_e4_mem_read();
    case 0xe5u:                         return gx9_scsi_e5_dispatch();
    default:                            return gx9_scsi_unsupported();
    }
}

/* 053fd9de..053fd9fc */
u32 gx9_scsi_csw_ok_a(void) {
    gx9_scsi_csw_write(g_scsi_cbw.tag, g_scsi_cbw.data_len, 0u);
    g_scsi_state.csw_pending = 0u;
    g_scsi_state.scsi_phase = 0x0bu;
    return 1u;
}

/* 053fd9fc..053fda1a */
u32 gx9_scsi_csw_ok_b(void) {
    gx9_scsi_csw_write(g_scsi_cbw.tag, g_scsi_cbw.data_len, 0u);
    g_scsi_state.csw_pending = 0u;
    g_scsi_state.scsi_phase = 0x0bu;
    return 1u;
}

/* 053fda1a..053fda38 */
u32 gx9_scsi_csw_ok_c(void) {
    gx9_scsi_csw_write(g_scsi_cbw.tag, g_scsi_cbw.data_len, 0u);
    g_scsi_state.csw_pending = 0u;
    g_scsi_state.scsi_phase = 0x0bu;
    return 1u;
}

/* 053fda38..053fda56 */
u32 gx9_scsi_csw_ok_d(void) {
    gx9_scsi_csw_write(g_scsi_cbw.tag, g_scsi_cbw.data_len, 0u);
    g_scsi_state.csw_pending = 0u;
    g_scsi_state.scsi_phase = 0x0bu;
    return 1u;
}

/* 053fda56..053fda74 */
u32 gx9_scsi_csw_ok_e(void) {
    gx9_scsi_csw_write(g_scsi_cbw.tag, g_scsi_cbw.data_len, 0u);
    g_scsi_state.csw_pending = 0u;
    g_scsi_state.scsi_phase = 0x0bu;
    return 1u;
}

/* 053fda74..053fdae0 (E5 read-completion CSW dispatcher) */
u32 gx9_scsi_e5_done_dispatch(void) {
    switch (g_scsi_cbw.cdb[2]) {
    case 0x3eu: gx9_scsi_csw_ok_e(); break;
    case 0xa3u: gx9_scsi_csw_ok_d(); break;
    case 0xa4u: gx9_scsi_csw_ok_c(); break;
    default: break;
    }
    return 1u;
}

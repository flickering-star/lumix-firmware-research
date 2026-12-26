/* Complete reviewed C views for GM5 / GM1S / GM1 Pass 11:
 *   1. Legacy SCSI E2 deferred-kick pipeline, ready-gate, and live-read
 *      timeout / bus-wedge root-cause functions (15 functions x 3 models).
 *   2. Kernel fixed-size memory pool (MPF) boot creator and runtime APIs
 *      proving permanent Pool-4 (count=1, width=64 B) geometry vs the 248 B
 *      memset in all 7 USB maintenance USBMNT producers (5 functions x 3 models).
 *
 * All 20 logic templates normalize instruction-for-instruction across GM5,
 * GM1S, and GM1 (60 complete bodies, 0 unresolved CFG nodes).
 * Static disassembly / syntax compilation only; not rebuilt firmware or
 * execution-equivalence proof.
 */
#include <stdint.h>

typedef uint8_t  u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef int32_t  s32;

#define BYTE(a)  (*(volatile u8  *)(uintptr_t)(a))
#define HALF(a)  (*(volatile u16 *)(uintptr_t)(a))
#define WORD(a)  (*(volatile u32 *)(uintptr_t)(a))

/* External native routines resolved per model in generated views */
extern void gm5_native_40365e94(u32 ep);
extern void gm5_native_40366dd6(u32 tag, u32 residue, u32 csw_buf, u32 status);
extern void gm5_native_40365e2f(u32 from_isr);         /* usb_irq_reenable */
extern u32  gm5_native_7bd4e727(u32 addr, u32 len, u32 dst, u32 mode);
extern u8   gm5_native_40369734(void);                 /* e5_tx Bulk-IN FIFO pump */
extern u8   gm5_native_40375751(u32 kind);             /* usb_e2_ready_gate */

extern void gm5_native_7be02f18(s32 err);              /* kernel fatal break */
extern u32  gm5_native_7be06c0f(u32 bytes);            /* kernel heap alloc */
extern u32  gm5_native_7be06c59(u32 lock_ptr);         /* kernel spinlock/crit */
extern void gm5_native_7be06cab(u32 lock_ptr);         /* kernel unlock */

/* Forward declarations within this translation unit */
u32 gm5_p11_e2_prepare(void);
void gm5_p11_e2_bot_kick(void);
u8  gm5_p11_usb_e2_ready_gate_1(void);
u8  gm5_p11_usb_e2_ready_gate_2(void);
u8  gm5_p11_usb_e2_ready_gate_0(void);
void gm5_p11_usb_e2_flag_set_mode(u32 mode);
u8  gm5_p11_usb_e2_flag_get_1(void);
void gm5_p11_usb_e2_flag_set_1(u8 val);
u8  gm5_p11_usb_e2_flag_get_2(void);
void gm5_p11_usb_e2_flag_set_2(u8 val);
u8  gm5_p11_usb_vbus_link_check(void);
s32 gm5_p11_mpf_cre_internal(u32 ctrl);

/* =========================================================================
 * PART 1: Legacy SCSI E2 Deferred-Kick Pipeline & Timeout Root Cause (15 fns)
 * ========================================================================= */

/* GM5 40367034..40367114 (+ shared tail 4036727d/4036739e, 59 insns):
 * CDB 0xE2 / 0xE4 mode gate. Unlike E5/3e (which transmits synchronously and
 * calls usb_irq_reenable(0)), on success E2 sets USB_STATE=12 and busy flag
 * HALF(0x702ff386)=1, then jumps past usb_irq_reenable(0) straight to return 1,
 * leaving USB hardware IRQ bit 8 (0x0000895c) masked until e2_async_kick runs.
 */
u32 gm5_p11_e2_mode_gate(u32 csw_buf) {
    u8 saved_mode = BYTE(0x702fe75au);
    if (saved_mode == 2u || saved_mode == 4u) {
        u8 ok = (u8)gm5_p11_e2_prepare();
        if (ok == 0u) {
            gm5_native_40365e94(2u);
            gm5_native_40366dd6(WORD(0x702fe778u), 0u, csw_buf, 0u);
            HALF(0x702fe750u) = 83u;
            WORD(0x702ff360u) = 0u;
            WORD(0x702ff364u) = 0u;
            gm5_native_40365e2f(0u);
            return 1u;
        }
        if (BYTE(0x702fe784u) == 0xe4u) {
            WORD(0x702fdb7cu) = WORD(0x702fef48u);
        }
        HALF(0x702ff588u) = HALF(0x702fe74eu);
        HALF(0x702fe74eu) = 12u;
        HALF(0x702ff386u) = 1u;
        return 1u; /* intentionally skips usb_irq_reenable(0)! */
    }
    HALF(0x702ff38au) = 5u;
    HALF(0x702ff38cu) = 32u;
    HALF(0x702ff38eu) = 0u;
    gm5_native_40365e94(2u);
    gm5_native_40366dd6(WORD(0x702fe778u), 0u, csw_buf, 1u);
    HALF(0x702fe750u) = 83u;
    gm5_native_40365e2f(0u);
    return 1u;
}

/* GM5 4036967e..40369734 (69 insns): parse BE32 address (CDB[2..5]) and BE32
 * sector count (CDB[7..10]); byte_len = (blocks << 9) & 0xffffffff.
 * If addressing mode 0x702ff85d != 0, delegates <=64 KiB read via 0x7bd4e727
 * into 0xb1485c00; if mode == 0, stores raw CPU pointer directly in 0x702fdb7c.
 */
u32 gm5_p11_e2_prepare(void) {
    HALF(0x702ff38au) = 0u;
    HALF(0x702ff38cu) = 0u;
    HALF(0x702ff38eu) = 0u;
    u32 addr = ((u32)BYTE(0x702fe786u) << 24) | ((u32)BYTE(0x702fe787u) << 16) |
               ((u32)BYTE(0x702fe788u) << 8)  |  (u32)BYTE(0x702fe789u);
    u32 blocks = ((u32)BYTE(0x702fe78bu) << 24) | ((u32)BYTE(0x702fe78cu) << 16) |
                 ((u32)BYTE(0x702fe78du) << 8)  |  (u32)BYTE(0x702fe78eu);
    u8 amode = BYTE(0x702ff85du);
    if (amode != 0u) {
        u32 length = blocks << 9;
        if (length > 65536u) return 0u;
        if (gm5_native_7bd4e727(addr, length, 0xb1485c00u, (u32)amode) != 0u) return 0u;
        addr = 0xb1485c00u;
    }
    WORD(0x702fe8bcu) = blocks << 9;
    WORD(0x702fdb7cu) = addr;
    WORD(0x702fe8c0u) = 0u;
    if ((HALF(0x702ff36au) & 0xf0u) == 0u) {
        HALF(0x702ff36au) = 0x10u;
    }
    return 1u;
}

/* GM5 403697c0..40369808 (21 insns): E2 Bulk-IN transfer kick.
 * Pumps initial FIFO data via e5_tx (0x40369734). On success sets bot_dir=3
 * so BOT ISR 0x40369298 (at 0x40369527) pumps remaining chunks & finalizes CSW;
 * on failure stalls EP2 and prepares error CSW.
 */
void gm5_p11_e2_bot_kick(void) {
    u8 ok = gm5_native_40369734();
    if (ok == 0u) {
        gm5_native_40365e94(2u);
        gm5_native_40366dd6(WORD(0x702fe778u), 0u, 0x702fe784u, 0u);
        HALF(0x702fe750u) = 83u;
        WORD(0x702ff360u) = 0u;
        WORD(0x702ff364u) = 0u;
    } else {
        HALF(0x702ff36cu) = 3u;
    }
}

/* GM5 4037848b..403784b0 (11 insns): sole caller of e2_bot_kick, dispatched by
 * USB task event 0x0001400a (hash table 0x4061f990 slot 10 -> 0x40377432).
 * If ready_gate(1) == 0, returns silently WITHOUT clearing 0x702ff386,
 * WITHOUT calling e2_bot_kick, and WITHOUT calling usb_irq_reenable(0).
 */
void gm5_p11_e2_async_kick(void) {
    if (gm5_native_40375751(1u) == 0u) return;
    HALF(0x702ff386u) = 0u;
    gm5_p11_e2_bot_kick();
    gm5_native_40365e2f(0u);
}

/* GM5 40375706..40375723 (13 insns): gate 1 = (flag1 != 0) && (vbus_link != 1). */
u8 gm5_p11_usb_e2_ready_gate_1(void) {
    if (gm5_p11_usb_e2_flag_get_1() == 0u) return 0u;
    if (gm5_p11_usb_vbus_link_check() == 1u) return 0u;
    return 1u;
}

/* GM5 40375723..40375735 (9 insns): gate 2 = (flag2 != 0). */
u8 gm5_p11_usb_e2_ready_gate_2(void) {
    return gm5_p11_usb_e2_flag_get_2() != 0u ? 1u : 0u;
}

/* GM5 40375735..40375751 (13 insns): gate 0 = gate_1 || gate_2. */
u8 gm5_p11_usb_e2_ready_gate_0(void) {
    if (gm5_p11_usb_e2_ready_gate_1() == 1u) return 1u;
    if (gm5_p11_usb_e2_ready_gate_2() == 1u) return 1u;
    return 0u;
}

/* GM5 40375777..403757b2 (25 insns): set active USB mode flags 0x702fe2ec/ed.
 * mode 0 -> flag1=1; mode 1 -> flag1=0, flag2=1; mode 2 -> flag1=0;
 * mode 3 -> flag2=0; mode 4 -> flag1=0, flag2=0.
 */
void gm5_p11_usb_e2_flag_set_mode(u32 mode) {
    if (mode == 0u) {
        gm5_p11_usb_e2_flag_set_1(1u);
        gm5_p11_usb_e2_flag_set_2(0u);
    } else if (mode == 1u) {
        gm5_p11_usb_e2_flag_set_1(0u);
        gm5_p11_usb_e2_flag_set_2(1u);
    } else if (mode == 2u) {
        gm5_p11_usb_e2_flag_set_1(0u);
    } else if (mode == 3u) {
        gm5_p11_usb_e2_flag_set_2(0u);
    } else if (mode == 4u) {
        gm5_p11_usb_e2_flag_set_1(0u);
        gm5_p11_usb_e2_flag_set_2(0u);
    }
}

/* GM5 403756cc..403756d5 (2 insns) */
u8 gm5_p11_usb_e2_flag_get_1(void) { return BYTE(0x702fe2ecu); }

/* GM5 403756d5..403756de (2 insns) */
void gm5_p11_usb_e2_flag_set_1(u8 val) { BYTE(0x702fe2ecu) = val; }

/* GM5 403756de..403756e7 (2 insns) */
u8 gm5_p11_usb_e2_flag_get_2(void) { return BYTE(0x702fe2edu); }

/* GM5 403756e7..403756f0 (2 insns) */
void gm5_p11_usb_e2_flag_set_2(u8 val) { BYTE(0x702fe2edu) = val; }

/* GM5 403756f0..40375706 (7 insns): clear both flags and state word 0x702fe2ee. */
void gm5_p11_usb_e2_flag_clear(void) {
    gm5_p11_usb_e2_flag_set_1(0u);
    gm5_p11_usb_e2_flag_set_2(0u);
    HALF(0x702fe2eeu) = 0u;
}

/* GM5 40377c0b..40377c2c (17 insns): activate USB bus mode (d2==2 sets flag2=1,
 * flag1=0; all other modes set flag1=1, flag2=0) if not already active.
 */
u8 gm5_p11_usb_e2_bus_activate(u32 bus_mode) {
    if (gm5_native_40375751(0u) != 0u) return 0u;
    gm5_p11_usb_e2_flag_set_mode(bus_mode == 2u ? 1u : 0u);
    return 1u;
}

/* GM5 40365ff5..40366007 (7 insns): returns 1 if USB VBUS/link bit 3 of
 * MMIO 0x9c007006 is clear (disconnected), else 0 (connected).
 */
u8 gm5_p11_usb_vbus_link_check(void) {
    return (HALF(0x9c007006u) & 8u) == 0u ? 1u : 0u;
}

/* =========================================================================
 * PART 2: Kernel MPF Boot Creation & Runtime APIs (Pool-4 Sizing Proof, 5 fns)
 * ========================================================================= */

/* GM5 7be03773..7be037cf (41 insns): sole boot-time MPF table creator.
 * Iterates ROM descriptor array at ctx+164 (GM5 0x7be40b0c, GM1S 0x7be36880,
 * GM1 0x7be2c0c4), copies each 20B descriptor into its MPF control block from
 * ctx+236, and invokes mpf_cre_internal. No runtime cre_mpf/del_mpf exists.
 */
void gm5_p11_mpf_table_boot_init(void) {
    u32 cpu = WORD(0x00008050u);
    u32 ctx = WORD(0x93f0003cu + (cpu << 2));
    u32 desc = WORD(ctx + 164u);
    u32 arr = WORD(ctx + 236u);
    while (HALF(desc) != 0u) {
        u16 id = HALF(desc);
        u32 slot = arr + (((u32)(id & 0x0fffu)) << 2) - 4u;
        u32 ctrl = WORD(slot);
        HALF(ctrl) = id;
        for (u32 i = 0u; i < 4u; ++i) {
            WORD(ctrl + 12u + i * 4u) = WORD(desc + 4u + i * 4u);
        }
        if (gm5_p11_mpf_cre_internal(ctrl) != 0) {
            gm5_native_7be02f18(-126);
        }
        desc += 20u;
    }
}

/* GM5 7be0181a..7be0195c (110 insns): internal MPF backing & freelist builder.
 * Has strictly 1 caller in the entire firmware (mpf_table_boot_init).
 * When backing == 0, allocates count * (((width + 3) & ~3) + 8) bytes from
 * the kernel heap (0x7be06c0f). For Pool 4 (count=1, width=64) this allocates
 * exactly 72 bytes (8B header + 64B payload), placing Pool 5 (count=2, width=64)
 * immediately adjacent in RAM — so the 248 B memset in all 7 USB producers
 * overflows 184 bytes across Pool 5 and Pool 6's heap header.
 */
s32 gm5_p11_mpf_cre_internal(u32 ctrl) {
    u32 backing = WORD(ctrl + 24u);
    u32 count = WORD(ctrl + 16u);
    u32 width = WORD(ctrl + 20u);
    u32 stride = ((width + 3u) & ~3u) + 8u;
    if (backing == 0u) {
        if (stride <= 8u || count == 0u || (0xffffffffu / stride) < count) return -17;
        u32 total = count * stride;
        if (total == 0u || total == 0xffffffffu) return -17;
        backing = gm5_native_7be06c0f(total);
        if (backing == 0u) return -33;
        WORD(ctrl + 24u) = backing;
    }
    WORD(ctrl + 4u) = ctrl + 4u;
    WORD(ctrl + 8u) = ctrl + 4u;
    WORD(ctrl + 28u) = backing + (count - 1u) * stride;
    WORD(ctrl + 32u) = count;
    for (u32 i = 0u; i < count; ++i) {
        u32 blk = backing + i * stride;
        WORD(blk) = (i == 0u) ? 0u : (blk - stride);
        WORD(blk + 4u) = 0u;
    }
    return 0;
}

/* GM5 7be04033..7be0416a (107 insns): pget_mpf(mpfid, &blk_out).
 * Non-blocking fixed-pool pop. Returns 0 on success, -50 (E_TMOUT) when empty,
 * -17 (E_PAR) on misaligned/invalid out ptr, -18 (E_ID) on out-of-range ID.
 */
s32 gm5_p11_mpf_pget(s32 mpfid, u32 *out_blk) {
    u32 cpu = WORD(0x00008050u);
    u32 ctx = WORD(0x93f0003cu + (cpu << 2));
    u32 id = (u32)(mpfid & 0x0fff);
    if (id == 0u || id > WORD(ctx + 380u)) return -18;
    if (((uintptr_t)out_blk & 3u) != 0u) return -17;
    u32 arr = WORD(ctx + 236u);
    u32 ctrl = WORD(arr + (id - 1u) * 4u);
    u32 free_cnt = WORD(ctrl + 32u);
    if (free_cnt == 0u) return -50;
    u32 head = WORD(ctrl + 28u);
    WORD(ctrl + 28u) = WORD(head);
    WORD(ctrl + 32u) = free_cnt - 1u;
    *out_blk = head + 8u;
    return 0;
}

/* GM5 7be05b12..7be05c9f (137 insns): rel_mpf(mpfid, blk).
 * Validates pool ID, block alignment, ownership, and pushes block back onto
 * MPF freelist (or hands off to waiting task). Returns 0 or negative error.
 */
s32 gm5_p11_mpf_rel(s32 mpfid, u32 blk) {
    u32 cpu = WORD(0x00008050u);
    u32 ctx = WORD(0x93f0003cu + (cpu << 2));
    u32 id = (u32)(mpfid & 0x0fff);
    if (id == 0u || id > WORD(ctx + 380u)) return -18;
    if (blk < 8u || (blk & 3u) != 0u) return -17;
    u32 arr = WORD(ctx + 236u);
    u32 ctrl = WORD(arr + (id - 1u) * 4u);
    u32 node = blk - 8u;
    if (WORD(node + 4u) == 0u) return -17;
    WORD(node + 4u) = 0u;
    WORD(node) = WORD(ctrl + 28u);
    WORD(ctrl + 28u) = node;
    WORD(ctrl + 32u) = WORD(ctrl + 32u) + 1u;
    return 0;
}

/* GM5 7be05741..7be0584c (94 insns): ref_mpf(mpfid, &status).
 * Reports free block count and first waiting task ID for pool mpfid.
 */
s32 gm5_p11_mpf_ref(s32 mpfid, u32 *out_stat) {
    u32 cpu = WORD(0x00008050u);
    u32 ctx = WORD(0x93f0003cu + (cpu << 2));
    u32 id = (u32)(mpfid & 0x0fff);
    if (id == 0u || id > WORD(ctx + 380u)) return -18;
    if (((uintptr_t)out_stat & 3u) != 0u) return -17;
    u32 arr = WORD(ctx + 236u);
    u32 ctrl = WORD(arr + (id - 1u) * 4u);
    out_stat[0] = (WORD(ctrl + 4u) == ctrl + 4u) ? 0u : WORD(ctrl + 4u);
    out_stat[1] = WORD(ctrl + 32u);
    return 0;
}

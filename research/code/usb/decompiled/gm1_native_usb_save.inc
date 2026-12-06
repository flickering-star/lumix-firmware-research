/* Original GM1-only save bodies. Its settings layout and interrupt/bank
 * controls differ from GM5/GM1S. These are three separately reviewed bodies;
 * loops/constant operand arrays below explain the original unrolled writes.
 */
extern void gm1_native_4014e6f0(u32,u32,u32);
extern void gm1_native_4020132d(void);
extern void gm1_native_40233ff2(void);

/* 4021094e..402109af. Action7 shares the1..6 case and has no delayed reply. */
u32 gm1_usb_save_action_drain(void) {
    u32 action=WORD(0x700fcde0u);
    switch (action) {
    case 1:case 2:case 3:case 4:case 5:case 6:case 7:
        gm1_usb_save_core();break;
    case 8:case 9:case 10:case 11:case 12:case 13:case 14:
        gm1_native_4014e6f0(0x0f050004u,action,0);break;
    case 15:gm1_native_4020132d();break;
    default:break;
    }
    if (WORD(0x700fcde0u)==3) gm1_native_40233ff2();
    gm1_usb_save_finish();WORD(0x700fcde0u)=0;
    return action;
}

/* Processor operations are explicit research intrinsics, not invented native
 * function addresses, opaque successful returns, or additional original bodies. */
extern u16 gm1_cpu_read_psw(void);
extern void gm1_cpu_and_psw(u16);
extern void gm1_cpu_or_psw(u16);
extern void gm1_cpu_nop(void);
extern void gm1_native_401fa3ec(u32);
extern void gm1_native_7bd1b1b0(u32);
extern u32 gm1_native_7bd1b0b0(u32,u32);
extern u32 gm1_native_7bd1b116(u32,u32,u32,u32);
extern void gm1_native_7bd41696(void);
extern u32 gm1_native_4029789b(void); /* A0 result */
extern u32 gm1_native_402978a3(void); /* D0 result */
extern void gm1_native_40292862(u32,u32);

/* 40200f38..402010a1. Mode byte1/2 chooses four8KiB erase/program calls;
 * every other byte chooses one32KiB call. Return values are discarded. */
void gm1_usb_save_adjustments(void) {
    if (!gm1_usb_save_validate((const volatile u16 *)(uintptr_t)0x7000d534u)) return;
    u16 prior=(u16)(gm1_cpu_read_psw()&0x800u);
    gm1_cpu_and_psw(0xf7ffu);gm1_cpu_nop();
    gm1_native_401fa3ec(0);gm1_native_7bd1b1b0(0);
    u8 mode=BYTE(0x700fbc85u);
    if (mode==1 || mode==2) {
        for (u32 offset=0;offset<0x8000u;offset+=0x2000u) {
            (void)gm1_native_7bd1b0b0(0x81fe0000u+offset,8730000);
            (void)gm1_native_7bd1b116(0x70011534u+offset,0x81fe0000u+offset,
                                     0x2000,440000);
        }
    } else {
        (void)gm1_native_7bd1b0b0(0x81fe0000u,8730000);
        (void)gm1_native_7bd1b116(0x70011534u,0x81fe0000u,0x8000,440000);
    }
    gm1_native_7bd1b1b0(1);gm1_native_401fa3ec(1);
    if (prior) {gm1_cpu_or_psw(0x800u);gm1_cpu_nop();gm1_cpu_nop();}
}

/* 402010a1..4020132d. Original two-copy order and all source/destination
 * operands. Erase/program/API results do not prevent later calls. */
void gm1_usb_save_settings(void) {
    BYTE(0x7090243cu)=0;gm1_native_7bd41696();
    if (!gm1_usb_save_validate((const volatile u16 *)(uintptr_t)0x7000d534u)) return;
    u16 prior=(u16)(gm1_cpu_read_psw()&0x800u);
    gm1_cpu_and_psw(0xf7ffu);gm1_cpu_nop();gm1_native_401fa3ec(0);
    if (HALF(0x7000d862u)>=2) HALF(0x7000d862u)=HALF(0x700fbc86u);
    gm1_native_7bd1b1b0(0);
    const u32 sources[6]={0x7000d534u,0x7001a534u,0x70021538u,
                          0x70028d38u,0x7001e534u,0x7001e934u};
    const u32 offsets[6]={0,0x10000,0x14000,0x1b800,0x1f800,0x1fc00};
    const u32 lengths[6]={0x4000,0x4000,0x7800,0x4000,0x400,0x400};
    for (u32 copy=0;copy<2;++copy) {
        u32 read_alias=copy==0?0x41fc0000u:0x41fa0000u;
        u32 write_alias=(read_alias&0x0fffffffu)|0x80000000u;
        (void)gm1_native_7bd1b0b0(write_alias,8730000);
        for (u32 segment=0;segment<6;++segment)
            (void)gm1_native_7bd1b116(sources[segment],write_alias+offsets[segment],
                                     lengths[segment],440000);
        u32 source=gm1_native_4029789b(),count=gm1_native_402978a3();
        (void)gm1_native_7bd1b116(source,write_alias+0x4000u,count,440000);
        gm1_native_40292862(read_alias+0x6800u,0x402018beu);
    }
    gm1_native_7bd1b1b0(1);gm1_native_401fa3ec(1);
    if (prior) {gm1_cpu_or_psw(0x800u);gm1_cpu_nop();gm1_cpu_nop();}
}

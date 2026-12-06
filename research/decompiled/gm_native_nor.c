/* Original GM NOR paths reconstructed from pinned program2/main code.
 * RESEARCH ONLY: never installed, linked to an updater, or executed on host/
 * camera. Raw MMIO writes below document the original source operation.
 * Compilation does not establish hardware behavior or execution equivalence.
 * GM1/GM5 bodies differ in register allocation and outer serialization; the
 * instruction inventory retains both original extents and GM1S bindings.
 */
#include <stdint.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef int32_t s32;
#define B(a) (*(volatile u8 *)(uintptr_t)(a))
#define H(a) (*(volatile u16 *)(uintptr_t)(a))
#define W(a) (*(volatile u32 *)(uintptr_t)(a))

/* GM1 7bd1b0b0..7bd1b111. Its94-byte operational body (before RET) is
 * identical inside the GM5/GM1S wrappers. D0=sector,D1=poll countdown.
 * A zero countdown wraps on decrement; it is not a zero-duration operation.
 */
u32 gm1_native_nor_erase(u32 sector,u32 countdown) {
    u32 result;u8 status;
    H(sector)=0xf0;
    H(0x80000aaau)=0xaa;H(0x80000554u)=0x55;
    H(0x80000aaau)=0x80;H(0x80000aaau)=0xaa;H(0x80000554u)=0x55;
    H(sector)=0x30;
    for (;;) {
        status=B(sector);
        if (status&0x80u) {result=0;break;}
        if (status&0x20u) {result=(B(sector)&0x80u)?0u:3u;break;}
        if (--countdown==0) {result=4;break;}
    }
    H(sector)=0xf0;H(sector)=0xf0;H(sector)=0xf0;H(sector)=0xf0;
    return result;
}

/* Common logical body, factored here for readability; not an additional
 * original function. Both native programs write exactly512 halfwords before
 * polling the LAST word. There is no short-final-block or count/alignment
 * validation. A nonmultiple-of1024 count underflows its unsigned remainder.
 */
static u32 nor_program_body(u32 source,u32 destination,u32 bytes,u32 countdown) {
    u16 last=0;u32 result=0;
    if (bytes) for (;;) {
        u32 start=destination;u16 status;s32 left=(s32)countdown;
        H(0x80000aaau)=0xaa;H(0x80000554u)=0x55;
        H(start)=0x25;H(start)=511;last=H(source);H(destination)=last;
        for (u32 i=0;i<511u;++i) {
            source+=2;destination+=2;last=H(source);H(destination)=last;
        }
        H(start)=0x29;
        if (left>0) for (;;) {
            status=H(destination);
            if (!((last^status)&0x80u)) goto block_done;
            if (status&0x22u) break;
            if (--left<=0) break;
        }
        if ((H(destination)^last)&0x80u) {result=1;break;}
block_done:
        source+=2;destination+=2;bytes-=1024u;
        if (!bytes) break;
    }
    H(0x80000aaau)=0xaa;H(0x80000554u)=0x55;
    H(0x80000aaau)=0xf0;H(destination)=0xf0;
    return result;
}

/* GM1 7bd1b116..7bd1b1b0. CALL frameF0/24; its normal-entry prologue
 * starts7bd1b111. D0=source,D1=destination,A0=bytes,A1=countdown.
 */
u32 gm1_native_nor_program(u32 source,u32 destination,u32 bytes,u32 countdown) {
    return nor_program_body(source,destination,bytes,countdown);
}

/* These original wrappers are left opaque; error returns from the first/last
 * calls are not inspected by the native erase/program functions either.
 */
extern void gm5_native_7be0826e(s32);
extern void gm5_native_7be0629d(s32);
extern u16 gm5_native_7bd4ea9e(void);
extern void gm5_native_7bd4eaaa(u16);
extern u32 mn103_read_psw(void);
extern void mn103_write_psw(u32);
extern void mn103_nop(void);

/* GM5 7bd1b383..7bd1b405. Preserve the unbounded register-status wait
 * and original128 reads at each fixed window. Their hardware effect is not
 * supplied by this C reconstruction. Return-register scratch is not an API.
 */
void gm5_native_nor_gate(u32 enable) {
    u32 psw;
    if (!enable) H(0x9c01202cu)=(u16)(H(0x9c01202cu)&0xff0fu);
    psw=mn103_read_psw();mn103_write_psw(psw&0xf0ffu);
    mn103_nop();mn103_nop();
    W(0x00008070u)=W(0x00008070u)&~3u;
    do {mn103_nop();} while (W(0x00008070u)&12u);
    mn103_nop();mn103_nop();mn103_nop();
    for (u32 i=0;i<128u;++i) (void)W(0x28a00000u+16u*i);
    for (u32 i=0;i<128u;++i) (void)W(0x28a80000u+16u*i);
    mn103_nop();mn103_nop();W(0x00008070u)=48;W(0x00008070u)=3;
    mn103_nop();mn103_write_psw(psw);mn103_nop();mn103_nop();
    if (enable==1) H(0x9c01202cu)=(u16)(H(0x9c01202cu)|0xf0u);
}

/* GM5 7bd1b567..7bd1b60b. Native outer calls wrap the unchanged
 * operational body. The helper poll countdown does not bound every call.
 */
u32 gm5_native_nor_erase(u32 sector,u32 countdown) {
    u16 saved;u32 result;
    gm5_native_7be0826e((int16_t)H(0x7be3e4a8u));
    saved=gm5_native_7bd4ea9e();gm5_native_nor_gate(0);
    result=gm1_native_nor_erase(sector,countdown);
    gm5_native_nor_gate(1);gm5_native_7bd4eaaa(saved);
    gm5_native_7be0629d((int16_t)H(0x7be3e4a8u));
    return result;
}

/* GM5 7bd1b610..7bd1b6f0, CALL frameF0/36; normal-entry prologue at
 *7bd1b60b. The countdown is RELOADED for each1024-byte block.
 */
u32 gm5_native_nor_program(u32 source,u32 destination,u32 bytes,u32 countdown) {
    u16 saved;u32 result;
    gm5_native_7be0826e((int16_t)H(0x7be3e4a8u));
    saved=gm5_native_7bd4ea9e();gm5_native_nor_gate(0);
    result=nor_program_body(source,destination,bytes,countdown);
    gm5_native_nor_gate(1);gm5_native_7bd4eaaa(saved);
    gm5_native_7be0629d((int16_t)H(0x7be3e4a8u));
    return result;
}

/* GM5 402763bc..4027648b. Accepted selectors ALWAYS return zero here:
 * native code ignores BOTH erase and program return values. A success at
 * this wrapper is not evidence of a completed or verified physical write.
 */
u32 gm5_native_settings_bank_save(u32 bank,u32 erase_flag) {
    u32 source,destination,bytes;
    switch (bank) {
    case 0:
        if (erase_flag==1) (void)gm5_native_nor_erase(0x81fa0000u,8730000u);
        source=0x7bfb0000u;destination=0x81fa0000u;bytes=0x4800u;break;
    case 1:
        if (erase_flag==1) (void)gm5_native_nor_erase(0x81fc0000u,8730000u);
        source=0x7bfb0000u;destination=0x81fc0000u;bytes=0x4800u;break;
    case 2:
        (void)gm5_native_nor_erase(0x81fe0000u,8730000u);
        source=0x7bfd4800u;destination=0x81fe0000u;bytes=0xc000u;break;
    case 3:source=0x7bfc0000u;destination=0x81fb0000u;bytes=0x10000u;break;
    case 4:source=0x7bfc0000u;destination=0x81fd0000u;bytes=0x10000u;break;
    default:return 0x80000008u;
    }
    (void)gm5_native_nor_program(source,destination,bytes,440000u);
    return 0;
}

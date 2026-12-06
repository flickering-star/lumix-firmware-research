/* Research C reconstruction of four complete GX9 1.5 peer functions.
 * Native logic is Xtensa/windowed ABI. The ARM32 object is only a C syntax/
 * layout control; it must NEVER be loaded as a peer implementation.
 * MEMW and EXPSTATE are explicit target primitives, not supplied successful
 * device operations. Physical field units/sensor identities remain unknown.
 * Pointer-slot correction: peer0014 is ARM secondary atworkspace+5208;
 * ARM primary atworkspace+46cc is peer0018. Use slot namepeer14 below.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef signed short s16;
typedef unsigned int u32;
typedef signed int s32;
typedef char peer_widths[(sizeof(void *)==4 && sizeof(u16)==2 && sizeof(u32)==4)?1:-1];
extern void gx9_peer_native_memw(void);
extern void gx9_peer_native_clear_expstate0(void);
extern void gx9_peer_native_set_expstate0(void);
extern void gx9_peer_native_cycle_0ffe2000(void);
#define W(a) (*(volatile u32 *)(u32)(a))
#define H(a) (*(volatile u16 *)(u32)(a))
#define MEMW() gx9_peer_native_memw()

/*0ffe18a0..0ffe18f2. Four-halfword ring,63 usable entries. Native writer
 * counter is monotonic32-bit; masking is only for full detection/indexing.
 */
u32 gx9_peer_publish_four(u32 a,u32 b,u32 c,u32 d) {
    u32 buffer=W(0x13e27ab0u);
    u32 read_index=W(0x0ffc5510u+0x1fcu);
    u32 write_index=W(buffer+0x200u);
    u32 peer14=W(0x0ffc0014u);
    if ((read_index&63u)==((write_index+1u)&63u)) {
        W(peer14+4u)=0x3a1u;return 0;
    }
    u32 slot=buffer+8u*(write_index&63u);
    H(slot)=(u16)a;H(slot+2u)=(u16)b;H(slot+4u)=(u16)c;H(slot+6u)=(u16)d;
    write_index=W(buffer+0x200u)+1u;
    W(buffer+0x200u)=write_index;
    W(0x13e27af0u+16u)=write_index;
    W(0x13e27af0u+20u)=W(0x0ffc5510u+0x1fcu);
    return 1;
}

/*0ffe1a94..0ffe1bb2. The data copies precede checksum validation exactly as
 * in the original. This C must not be described as rejecting all bad samples
 * before they enter controller storage. Error flags are latched, not cleared
 * on a subsequent successful checksum.
 */
void gx9_peer_consume_sample_mailbox(void) {
    const u32 mailbox=0x0ffc8f00u;
    u32 waits=0,peer14,group,i,sum=0,expected,status;
    gx9_peer_native_clear_expstate0();
    MEMW();
    if (!(H(mailbox+0xfeu)&255u)) {
        do {++waits;MEMW();} while (!(H(mailbox+0xfeu)&255u));
    }
    peer14=W(0x0ffc0014u);
    W(peer14+0x574u)=waits;
    MEMW();
    if (H(mailbox+0xfeu)>>8) {
        u32 a,b,c,d;
        MEMW();a=H(mailbox+0xfeu)>>8;
        MEMW();b=H(mailbox+0xf8u);
        MEMW();c=H(mailbox+0xfau);
        MEMW();d=H(mailbox+0xfcu);
        (void)gx9_peer_publish_four(a,b,c,d);
        peer14=W(0x0ffc0014u);
    }
    MEMW();W(0x13e27af0u)=H(mailbox+0xfeu)>>8;
    MEMW();W(0x13e27af4u)=H(mailbox+0xf8u);
    MEMW();W(0x13e27af8u)=H(mailbox+0xfau);
    MEMW();W(0x13e27afcu)=H(mailbox+0xfcu);
    for (i=0;i<3u;++i) {
        /* Three signed triples: mailbox words3..5,6..8,9..11. The source
         * does not name their axes or establish whether they are raw data.
         */
        MEMW();W(peer14+0x4c8u+4u*i)=(u32)(s32)(s16)H(mailbox+0xe6u+2u*i);
        MEMW();W(peer14+0x4d4u+4u*i)=(u32)(s32)(s16)H(mailbox+0xecu+2u*i);
        MEMW();W(peer14+0x4e0u+4u*i)=(u32)(s32)(s16)H(mailbox+0xf2u+2u*i);
    }
    MEMW();W(peer14+0x4ecu)=H(mailbox+0xfeu);
    MEMW();expected=H(mailbox+0xfeu)&127u;
    for (group=0;group<15u;++group) {MEMW();sum+=H(mailbox+0xe0u+2u*group);}
    status=(sum+(sum>>8))&127u;
    if (expected!=status) {
        MEMW();W(0x0ffc00e4u)=1;
        MEMW();gx9_peer_native_set_expstate0();W(0x0ffc0010u)=1;
    }
    MEMW();H(mailbox+0xfeu)=0;
}

/*0ffe2aac..0ffe2abb. Registered interrupt3 callback; hardware cause unknown.*/
u32 gx9_peer_sample_interrupt(void) {MEMW();W(0x0ffc001cu)=1;return 1;}

/*0ffe2abc..0ffe2ada. Original never-returning main wait/cycle loop.*/
__attribute__((noreturn)) void gx9_peer_wait_sample_cycles(void) {
    for (;;) {
        do {MEMW();} while (W(0x0ffc001cu)!=1u);
        MEMW();W(0x0ffc001cu)=0;
        gx9_peer_native_cycle_0ffe2000();
    }
}

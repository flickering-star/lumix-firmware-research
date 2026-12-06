/* GX9 1.5 research C: five complete function-logic reconstructions.
 * ARM request/reply ring APIs:0413b242,0413b6ea.
 * Xtensa outgoing-ring pop:0ffe1854; TX-frame builder:0ffe18f4;
 * optional-word packer:13e22930. No installed patch or execution-parity claim.
 *
 * Peer global0014 holds ARM's SECONDARY context (workspace+5208).
 * Peer global0018 holds ARM's PRIMARY context (workspace+46cc).
 * Numerical slot names below prevent the former misleading "primary" alias.
 * ARM32 compilation checks C syntax/layout only, not peer-loadable machine code.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef signed short s16;
typedef unsigned int u32;
typedef signed int s32;
typedef char exchange_widths[(sizeof(void *)==4 && sizeof(u16)==2 && sizeof(u32)==4)?1:-1];
#define B(a) (*(volatile u8 *)(u32)(a))
#define H(a) (*(volatile u16 *)(u32)(a))
#define W(a) (*(volatile u32 *)(u32)(a))
extern void gx9_peer_native_memw(void);
/* Original call remains an external native primitive; no fabricated return. */
extern void gx9_peer_native_copy_13e273ac(void *destination,u32 source,u32 bytes);
#define MEMW() gx9_peer_native_memw()

/*0413b242..0413b2c2, with shared return0413b260. Normal native callers
 * supply an8-bit tag, but the original outstanding-table index is full R0.
 * Zero is a successful no-op AFTER reading the two counters. No hidden mask.
 */
u32 gx9_arm_queue_peer_request(u32 tag,u32 a,u32 b,u32 c) {
    u32 read_counter=W(W(0x05ec4c6cu)+0x5204u);
    u32 write_counter=W(W(0x05ec4c70u)+0x200u);
    u32 index;
    if (!tag) return 1;
    if (((write_counter+1u)&63u)==(read_counter&63u)) return 0;
    index=write_counter&63u;
    H(W(0x05ec4c70u)+8u*index)=(u16)tag;
    H(W(0x05ec4c70u)+8u*index+2u)=(u16)a;
    H(W(0x05ec4c70u)+8u*index+4u)=(u16)b;
    H(W(0x05ec4c70u)+8u*index+6u)=(u16)c;
    /* Native code reads these two pointer slots before reloading the counter. */
    u32 counter_source=W(0x05ec4c70u),counter_destination=W(0x05ec4c70u);
    W(counter_destination+0x200u)=W(counter_source+0x200u)+1u;
    u32 count=B(0x0656a864u+tag);
    B(0x0656a864u+tag)=(u8)(count+1u);
    return 1;
}

/*0413b6ea..0413b77c. Empty leaves all caller outputs unchanged. The first
 * returned field is truncated to8bits, then its pending count decrements with
 * native byte wrap. No transport success or underflow check is supplied.
 */
u32 gx9_arm_pop_peer_reply(volatile u8 *tag,volatile u16 *a,
        volatile u16 *b,volatile u16 *c) {
    u32 index=W(W(0x05ec4c6cu)+0x4ffcu)&63u;
    u32 writer=W(W(0x05ec4c74u)+0x200u)&63u;
    if (writer==index) return 0;
    *tag=(u8)H(W(0x05ec4c74u)+8u*index);
    *a=H(W(0x05ec4c74u)+8u*index+2u);
    *b=H(W(0x05ec4c74u)+8u*index+4u);
    *c=H(W(0x05ec4c74u)+8u*index+6u);
    u32 counter=W(W(0x05ec4c6cu)+0x4ffcu);
    u32 workspace=W(0x05ec4c6cu);
    W(workspace+0x4ffcu)=counter+1u;
    u32 table_index=*tag;
    u32 count=B(0x0656a864u+table_index);
    u32 destination_index=*tag;
    B(0x0656a864u+destination_index)=(u8)(count-1u);
    return 1;
}

/*0ffe1854..0ffe189e. This is the ARM->peer REQUEST ring, not the
 * peer->ARM reply ring at the other pointer slot13e27ab0.
 */
u32 gx9_peer_pop_outgoing_four(volatile u16 *tag,volatile u16 *a,
        volatile u16 *b,volatile u16 *c) {
    u32 ring=W(0x13e27ab4u),read_counter=W(0x0ffc5914u);
    u32 writer=W(ring+0x200u),index=read_counter&63u;
    u32 slot=ring+8u*index;
    if (index==(writer&63u)) return 0;
    *tag=H(slot);*a=H(slot+2u);*b=H(slot+4u);*c=H(slot+6u);
    W(0x0ffc5914u)=read_counter+1u;
    W(0x13e27b20u)=W(ring+0x200u);
    W(0x13e27b24u)=read_counter+1u;
    return 1;
}

/* Xtensa SSR uses six low bits. SRA sign-extends before a0..63-bit right
 * shift. Express it without C undefined shifts or signed-right-shift reliance.
 */
static u32 shift_signed32(u32 value,u32 count) {
    count&=63u;
    if (!count) return value;
    if (count>=32u) return value&0x80000000u?0xffffffffu:0u;
    return (value>>count)|((value&0x80000000u)?(0xffffffffu<<(32u-count)):0u);
}

/*13e22930..13e22986. Mode2 packs four32-bit values HIGH HALFWORD FIRST;
 * other modes pack eight arithmetic-shifted16-bit values. Each stored
 * halfword itself is little-endian. Metadata supplies all selector bounds.
 */
void gx9_peer_pack_optional_words(void) {
    u32 peer18=W(0x0ffc0018u);
    u32 count=H(peer18+0x18u)==2u?4u:8u;
    u32 descriptor=peer18+0xf8u,destination=0x0ffc06e0u,i;
    for (i=0;i<count;++i) {
        u32 selector=H(descriptor),base=W(0x0ffc68e0u+4u*(selector>>8));
        u32 value=W(base+4u*((selector>>6)&3u));
        descriptor+=2u;
        if (count==8u) H(destination+2u*i)=(u16)shift_signed32(value,selector&63u);
        else {
            /* Preserve native low-half-at+2 then high-half-at+0 store order. */
            H(destination+4u*i+2u)=(u16)value;
            H(destination+4u*i)=(u16)(value>>16);
        }
    }
}

/*0ffe18f4..0ffe1a92. Build the outgoing32-byte peripheral mailbox. Original
 * copy and MEMW calls stay explicit. The last word is a16-bit additive sum,
 * unlike the incoming mailbox's7-bit folded status/checksum.
 */
void gx9_peer_build_transmit_mailbox(void) {
    u16 values[3],tag=0; s16 selected[3];u32 i;
    gx9_peer_native_copy_13e273ac(values,0x13e20998u,6u);
    MEMW();u32 error=W(0x0ffc00e4u);
    u32 cached_tag=H(0x0ffc06f0u);
    if (error && cached_tag) {
        tag=(u16)cached_tag;
        /* Native read order is last, middle, first; stores are first..last. */
        u16 last=H(0x0ffc06f6u),middle=H(0x0ffc06f4u),first=H(0x0ffc06f2u);
        values[0]=first;values[1]=middle;values[2]=last;
    } else if (!gx9_peer_pop_outgoing_four(&tag,&values[0],&values[1],&values[2])) {
        tag=0;values[0]=0;values[1]=0;values[2]=0;
    }
    u32 history=W(0x0ffc6ce0u);
    if (tag==0xb1u) {
        u32 first_index=H(0x0ffc38ecu),second_index=H(0x0ffc38eeu);
        u16 second=values[second_index],first=values[first_index];
        W(0x0ffc38d0u)=first;W(0x0ffc38d4u)=second;
    }
    u32 peer18=W(0x0ffc0018u),flags=H(peer18+0x20u)&0x80u;
    u32 mode=W(peer18+0x1cu);
    for (i=0;i<3u;++i) {
        u32 value;
        if (mode==2u || mode==3u || flags) {
            u32 upper=W(0x0ffc0754u+4u*i),source=W(history+0x0cu+4u*i);
            value=upper;
            if ((s32)upper>=(s32)source) {
                u32 lower=W(0x0ffc0748u+4u*i);
                value=(s32)lower<(s32)source?source:lower;
            }
        } else value=(u32)(s32)(s16)H(peer18+(mode?0x36u:0x30u)+2u*i);
        selected[i]=(s16)(u16)value;
    }
    u32 peer14=W(0x0ffc0014u);
    for (i=0;i<3u;++i) {
        u32 value=(u32)(s32)selected[i],mask=H(0x0ffc38e0u+2u*i);
        W(peer14+0x4b0u+4u*i)=value;
        MEMW();H(0x0ffc8fc0u+2u*i)=(u16)(value^mask);
        MEMW();H(0x0ffc8fc8u+2u*i)=values[i];
        MEMW();u16 observed=H(0x0ffc8fc8u+2u*i);
        H(0x0ffc06f2u+2u*i)=observed;
        MEMW();u16 snapshot=H(0x0ffc8fc8u+2u*i);
        W(0x13e27b14u+4u*i)=snapshot;
    }
    MEMW();H(0x0ffc8fc6u)=tag;
    MEMW();H(0x0ffc06f0u)=H(0x0ffc8fc6u);
    MEMW();u32 optional=H(peer18+0x18u);
    W(0x13e27b10u)=H(0x0ffc8fc6u);
    if (optional) {
        gx9_peer_pack_optional_words();
        for (i=0;i<8u;++i) {u16 value=H(0x0ffc06e0u+2u*i);MEMW();H(0x0ffc8fceu+2u*i)=value;}
    }
    u32 sum=0;
    for (i=0;i<15u;++i) {MEMW();sum+=H(0x0ffc8fc0u+2u*i);}
    MEMW();H(0x0ffc8fdeu)=(u16)sum;
}

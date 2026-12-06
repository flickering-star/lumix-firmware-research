/* S5 2.9 original native reference, not an installable IS patch.
 * Complete functions: 06518064..06518082 (mode),
 * 06637ab6..06637b1a (routing), 06637b1a..06637b92 (gain row).
 * Physical sensor identities/axes/units and S5 peer format remain unbound.
 * The mode's numeric values must not be equated to MFT DualIS generations.
 * Static reconstruction only; native/C execution parity is unverified.
 */
typedef unsigned short u16;
typedef unsigned int u32;
typedef char s5_is_widths[(sizeof(void *)==4 && sizeof(u16)==2 && sizeof(u32)==4)?1:-1];
#define H(a) (*(volatile u16 *)(u32)(a))
#define W(a) (*(volatile u32 *)(u32)(a))

u32 s5_29_native_is_body_mode(void) {
    u16 flags=H(0x063069e4u);
    if(flags&0x0100u) return 0;
    if(flags&0x0800u) {
        u16 override=H(0x063069e6u);
        return override<2u?override:0u;
    }
    return 1u;
}

u32 s5_29_native_initialize_input_routing(void) {
    u32 workspace=W(0x08a9db90u+0x58u),component;
    for(component=0;component<3u;++component) {
        u32 nibble=(H(0x06306c40u)>>(8u-4u*component))&15u;
        H(workspace+0x320cu+2u*component)=(u16)(nibble&3u);
        H(workspace+0x3212u+2u*component)=(u16)((nibble&8u)?1u:0u);
        H(0x08a9db90u+0x7eu+2u*component)=(u16)((nibble&4u)?0xffffu:1u);
    }
    return component;
}

u32 s5_29_native_set_gain_row(u32 row,u32 mask,u32 first,u32 second,u32 third) {
    u16 flags=H(0x06306c44u);
    /* Native row arithmetic wraps in u32; the leaf supplies no bounds check. */
    u32 offset=row*12u;
    u32 destination=W(0x08a9db90u+0x4cu)+offset;
    u32 cache=0x08bee010u+offset;
    if(flags&0x0100u) {
        W(destination+0x10cu)=10000000u;
        W(destination+0x110u)=10000000u;
        W(destination+0x114u)=10000000u;
        W(cache)=10000000u;
        W(cache+4u)=10000000u;
        W(cache+8u)=10000000u;
        return cache;
    }
    /* Cache is read before its mask bit, matching each native short circuit. */
    if(W(cache)!=first && (mask&1u)) {
        W(destination+0x10cu)=first;
        W(cache)=first;
    }
    if(W(cache+4u)!=second && (mask&2u)) {
        W(destination+0x110u)=second;
        W(cache+4u)=second;
    }
    if(W(cache+8u)!=third && (mask&4u)) {
        W(destination+0x114u)=third;
        W(cache+8u)=third;
    }
    return destination;
}

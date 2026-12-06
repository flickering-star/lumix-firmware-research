/* Research C reconstruction, not camera patch code.
 *
 * Complete original functions reviewed:
 * GX9 1.5 041c4140..041c415e (body mode),041856ba..0418575e (parameter).
 * G9  2.7 0628aef2..0628af12 (body mode),063b0946..063b09ea (parameter).
 * The parameter functions have matching normalized instruction sequences;
 * model bindings differ. ROM flags, live lens metadata and ready-word writes
 * retain their native read/write order. No image samples or pixel APIs occur
 * in these functions. They negotiate a format; they are not a gyro filter or
 * a complete Dual I.S.2 implementation. No native/C execution parity claimed.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef char is_types_are_native_width[(sizeof(u16)==2 && sizeof(u32)==4)?1:-1];

static u32 word(u32 address) {return *(const volatile u32 *)address;}
static u16 half(u32 address) {return *(const volatile u16 *)address;}
static u8 byte(u32 address) {return *(const volatile u8 *)address;}

/* Both native functions can return an explicitly selected0,1 or2. Their
 * default differs only when the override flag is clear. Reading the override
 * only in its branch matters: it is not an unconditional caller input.
 */
static u32 body_mode(u32 address,u32 default_mode) {
    u16 flags=half(address);
    if (flags&0x0100u) return 0;
    if (!(flags&0x0800u)) return default_mode;
    u16 selected=half(address+2u);
    return selected<3u?selected:0u;
}
u32 gx9_15_native_is_body_mode(void) {return body_mode(0x03f069e4u,1u);}
u32 g9_27_native_is_body_mode(void) {return body_mode(0x061269e4u,2u);}

struct is_bindings {
    u32 state,capability_pointer,version_pointer,first_ready,second_ready,configuration;
    u32 (*mode)(void);
};
static const struct is_bindings gx9={0x0634fcb8u,0x4d4u,0x4d0u,0xbe4u,0xbe8u,
    0x03f0aca8u,gx9_15_native_is_body_mode};
static const struct is_bindings g9={0x08696368u,0x584u,0x580u,0xbccu,0xbd0u,
    0x0612aca8u,g9_27_native_is_body_mode};

static u32 negotiation_parameter(const struct is_bindings *b) {
    u32 result=0,ready=0;
    u8 low=byte(word(b->state+b->capability_pointer));
    if ((low&0x0cu) && (b->mode()==1u || b->mode()==2u) &&
            !(half(b->configuration)&0x6000u)) {
        result=2u;
        ready=b->mode()==2u?b->second_ready:b->first_ready;
    } else {
        u16 caps=half(word(b->state+b->capability_pointer));
        if ((caps&3u) && (caps&3u)!=3u && b->mode()) {
            result=1u;ready=b->first_ready;
        }
    }
    /* Native code writes only the selected ready word. In particular a
     * mode2/layout2 result does not also clear or set the first word.
     */
    if (ready) *(volatile u32 *)(b->state+ready)=1u;
    u32 pointer=word(b->state+b->capability_pointer);
    u16 caps=half(pointer);
    if (caps&0x0400u) result|=4u;
    if (caps&0x1000u) result|=8u;
    if (caps&0x0010u) result|=16u;
    u16 version=half(word(b->state+b->version_pointer));
    if (version>=0x2200u && (caps&0x8000u) && (byte(pointer+2u)&1u)) result|=32u;
    return result;
}
u32 gx9_15_native_is_parameter(void) {return negotiation_parameter(&gx9);}
u32 g9_27_native_is_parameter(void) {return negotiation_parameter(&g9);}

/* Complete function logic: GX9 1.5 041394ce..04139532 with shared
 * epilogue041392b0; G9 2.7 063a5dfe..063a5e62. Original configurations
 * are0106 and0c92. This publishes component indices/format flags/signs;
 * it does not identify physical sensors or prove G9 peer flag interpretation.
 * Research C, not installed firmware or verified native/C execution parity.
 */
typedef unsigned short u16;
typedef unsigned int u32;
typedef char input_routing_widths[(sizeof(void *)==4 && sizeof(u16)==2 && sizeof(u32)==4)?1:-1];
#define H(a) (*(volatile u16 *)(u32)(a))
#define W(a) (*(volatile u32 *)(u32)(a))

struct input_bindings {u32 body,workspace_offset,sign_offset,configuration;};
static const struct input_bindings gx9={0x05ec4c28u,0x44u,0x72u,0x03f06c40u};
static const struct input_bindings g9={0x081bdac0u,0x48u,0x76u,0x06126c40u};
static u32 initialize_input_routing(const struct input_bindings *b) {
    u32 workspace=W(b->body+b->workspace_offset),component;
    for(component=0;component<3u;++component) {
        /* The native function reloads the ROM halfword on every iteration. */
        u32 nibble=(H(b->configuration)>>(8u-4u*component))&15u;
        H(workspace+0x31dcu+2u*component)=(u16)(nibble&3u);
        H(workspace+0x31e2u+2u*component)=(u16)((nibble&8u)?1u:0u);
        H(b->body+b->sign_offset+2u*component)=(u16)((nibble&4u)?0xffffu:1u);
    }
    return component;
}
u32 gx9_native_initialize_input_routing(void) {return initialize_input_routing(&gx9);}
u32 g9_27_native_initialize_input_routing(void) {return initialize_input_routing(&g9);}

/* Original GX9 1.5 resource sizing, research C only. Complete return-value
 * control flow; native imports stay opaque. Not installed or executed and
 * does not model incidental caller-saved register outputs.
 */
typedef unsigned int u32;
typedef unsigned short u16;
typedef signed short s16;
extern u32 native_048d300e(u32,u32);
extern u32 native_048d3030(u32,u32);
extern u32 native_048d2ff2(u32);
extern u32 native_048d2ac8(u32,u32,u32);
extern const u16 *native_0490d44a(u32);
extern u32 native_048d1272(const u16 *,u32);
extern u32 native_0493310c(void);
extern u32 native_048d2994(u32,u32);
extern const s16 *native_048d2a94(u32,u32,u32);

/* 048d2e66..048d2eb8, end exclusive, shared return048d2d7a..2d7c.
 * Mode is a format/font selector. It is not a text-versus-image boolean.
 */
u32 gx9_native_resource_width(u32 resource,u32 mode) {
    if (mode>=19u || mode==11u || mode==12u) return 0;
    if (!mode) return native_048d300e(resource,mode);
    if (mode==1u) return native_048d3030(resource,mode);
    if (native_048d2ff2(resource)) return native_048d2ac8(resource,0,mode);
    return native_048d300e(resource,mode);
}

/* 048d2be4..048d2c34, end exclusive. Bitmap height is a signed halfword
 * doubled and narrowed to16 bits, matching LDRSH/LSL/AND without signed-shift
 * undefined behavior. Classification itself is the original native import.
 */
u32 gx9_native_resource_height(u32 resource) {
    u32 index;
    const s16 *descriptor;
    if (native_048d2ff2(resource))
        return native_048d1272(native_0490d44a(resource),4u);
    index=native_048d2994(resource,native_0493310c());
    if (index-0x20u>=0x206du) return 0;
    descriptor=native_048d2a94(resource,native_0493310c(),2u);
    return ((u32)(int)descriptor[2]<<1)&0xffffu;
}

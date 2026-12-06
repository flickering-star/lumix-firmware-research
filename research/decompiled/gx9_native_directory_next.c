/* Complete original GX9 1.5 Thumb03ff04f2..03ff05a6, with shared return
 * at03ff01ca. Research reconstruction only; not installed or executed.
 * This is the native full-name iterator WRAPPER, including native locking.
 * Filesystem walkers, validation and volume cleanup remain native imports.
 */
typedef unsigned int u32;
typedef unsigned short u16;
#define WORD(a) (*(volatile u32 *)(a))
#define HALF(a) (*(volatile u16 *)(a))
extern u32 native_04177bee(u32,u32);
extern u32 native_041b1dac(u32);
extern u32 native_041b4c74(u32);
extern u32 native_03ff01ce(u32,void *);
extern u32 native_03feff88(u32,void *);
extern u32 native_04158736(u32,u32);

u32 gx9_native_full_directory_next(u32 directory,void *entry) {
    u32 status=native_04177bee(directory,1u),fs,volume,error,type,cleanup,observed;
    if (status) return status;
    if (!entry) return 0xa401u;
    fs=WORD(directory+0x610u);
    if (native_041b1dac((u32)HALF(fs)+0xd7u)) return 0xa301u;
    volume=0x18d34540u+(u32)HALF(fs)*0x149a3u*8u;
    error=volume+0x73c24u;HALF(error)=0;
    type=HALF(fs+0xef4u);
    if (type==7u || type==16u) {
        status=type==7u?native_03ff01ce(directory,entry):native_03feff88(directory,entry);
        observed=HALF(error);if (observed) status=observed;
        if (type==16u && HALF(volume+0xa4d04u)==1u) {
            cleanup=native_04158736(fs,0u);
            if (!status) status=cleanup;
            HALF(volume+0xa4d04u)=0;
        }
    } else status=0xa101u;
    fs=WORD(directory+0x610u);
    if (native_041b4c74((u32)HALF(fs)+0xd7u)) return 0xa301u;
    return status;
}

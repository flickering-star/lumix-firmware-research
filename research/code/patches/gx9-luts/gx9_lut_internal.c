/* Native GX9 internal volume only. B: resolves to registered drive1 through
 * the SAME original CRT/SDK path as SD A:. The native filesystem and internal
 * block driver own allocation, directory updates, locks and storage I/O.
 * A previously unregistered B: is prepared with the original SDK mount API
 * only after readonly sector reads qualify its existing FAT12 headers. The
 * stock mount can initialize an invalid class2 MBR; never enter that path.
 * No raw sector/byte writer, formatter or component-padding backend is added.
 */
#include "gx9_lut_persistence.h"
#define IO ((u8 *)GX9_LUT_IO_ADDRESS)
int gx9_lut_internal_available(void) {
    u32 drive=0;
    /* Registration can survive while the native volume is no longer ready.
     * Use the same SDK readiness check as the original startup media path;
     * a nonzero retained drive pointer alone does not permit file access.
     */
    return !((u32 (*)(u32,u32 *))0x04179b29u)(1u,&drive) && drive &&
        !((u32 (*)(u32,u32))0x04177b0fu)(drive,1u);
}
static u32 le16(const u8 *p) {return (u32)p[0]|((u32)p[1]<<8);}
static u32 le32(const u8 *p) {return le16(p)|(le16(p+2)<<16);}
static int sector(u32 number) {
    u32 result;
    /* Same original class2 wrapper used by the native filesystem at
     *03fe44d6. It applies its own sector origin, native locks and flash read
     * service. No filesystem object, registration or disk is initialized.
     */
    __asm__ volatile("dsb sy" ::: "memory");
    ((void (*)(u32,u32))0x04326778u)(GX9_LUT_IO_ADDRESS,512u);
    result=((u32 (*)(u32,u32,void *,u32,u32,u32))0x04268291u)(0u,number,IO,1u,1u,0u);
    __asm__ volatile("dsb sy" ::: "memory");
    ((void (*)(u32,u32))0x04326778u)(GX9_LUT_IO_ADDRESS,512u);
    __asm__ volatile("dsb sy" ::: "memory");
    return !result && le16(IO+510u)==0xaa55u;
}
int gx9_lut_internal_prepare(void) {
    u32 drive=0,registered=0;
    if(gx9_lut_internal_available())return 1;
    /* These fields are pinned independently to the official1.5 disk. Reject
     * read errors and another/damaged layout before calling native mount.
     * Native code still parses the filesystem and owns every metadata write.
     */
    if(!sector(0u) || IO[450u]!=1u || le32(IO+454u)!=51u || le32(IO+458u)!=60749u ||
       !sector(51u) || le16(IO+11u)!=512u || IO[13u]!=32u || le16(IO+14u)!=1u ||
       IO[16u]!=2u || le16(IO+17u)!=512u || le16(IO+19u)!=60749u || le16(IO+22u)!=6u ||
       le32(IO+54u)!=0x31544146u || le32(IO+58u)!=0x20202032u)return 0;
    if(((u32 (*)(u32 *,u32,u32))0x04179d07u)(&drive,1u,0u) || !drive ||
       ((u32 (*)(u32,u32 *))0x04179b29u)(1u,&registered))return 0;
    /* Registration is native global state, not an allocated mount lease.
     * SDK release unmounts the whole drive; never release it behind another
     * original file client. Future opens recheck native registration.
     */
    return registered==drive && !((u32 (*)(u32,u32))0x04177b0fu)(registered,1u);
}

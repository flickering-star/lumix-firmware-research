#ifndef GX9_NATIVE_FILE_MODES_H
#define GX9_NATIVE_FILE_MODES_H
/* Original GX9 1.5 fopen03f9dc88 and SDK Open04178700. These namespaces differ:
 * native flags1 = existing read; SDK(mode0,policy2) -> native flags1.
 * SDK(mode2,policy3) = original "w+"; SDK(mode2,policy2) = original "r+".
 * Native flags0401 are INVALID: validators04099e66/040991d4 reject read bit1
 * together with create bit0400. Do not carry earlier unqualified flags forward.
 */
#define GX9_NATIVE_FILE_READ_EXISTING 0x1u
#define GX9_SDK_FILE_READ 0u
#define GX9_SDK_FILE_READ_WRITE 2u
#define GX9_SDK_FILE_EXISTING 2u
#define GX9_SDK_FILE_REPLACE 3u
/* Both original FAT03fef130 and exFAT03feebca return A407 when the
 * current position equals file length. SDK Read preserves this status and
 * reports zero bytes. A006 marks a successful short/final data transfer.
 */
#define GX9_NATIVE_FILE_EOF 0xa407u
#define GX9_NATIVE_FILE_FINAL_TRANSFER 0xa006u
#endif

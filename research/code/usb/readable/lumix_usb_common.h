/* Shared C11 definitions for refactored readable Panasonic Lumix USB firmware C.
 *
 * All modules under research/decompiled/usb_readable/ are human-readable C11
 * refactorings of the 1,428 automatic Ghidra pseudocode entries from
 * lumix-usb-c-index-8 that were not previously covered by the 22 reviewed static
 * inventories (Passes 1-11 + Codex inventories).
 *
 * Together with the 757 previously reviewed C views, this brings readable,
 * strict-C11 syntax-compiled coverage of the 1,767-entry automatic USB index
 * to 1,767 / 1,767 (100%) and 2,185 / 2,185 combined unique USB entries.
 *
 * Note: This is descriptive readable C for protocol analysis and documentation;
 * it is NOT rebuildable camera firmware and does not claim hardware wire parity.
 */
#ifndef LUMIX_USB_COMMON_H
#define LUMIX_USB_COMMON_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef uint8_t  u8;
typedef int8_t   s8;
typedef uint16_t u16;
typedef int16_t  s16;
typedef uint32_t u32;
typedef int32_t  s32;
typedef uint64_t u64;
typedef int64_t  s64;

/* Typed memory-mapped / global RAM accessors (replacing Ghidra bRam/sRam/iRam/_DAT_) */
#define RAM_U8(addr)   (*(volatile u8  *)(uintptr_t)(u32)(addr))
#define RAM_S8(addr)   (*(volatile s8  *)(uintptr_t)(u32)(addr))
#define RAM_U16(addr)  (*(volatile u16 *)(uintptr_t)(u32)(addr))
#define RAM_S16(addr)  (*(volatile s16 *)(uintptr_t)(u32)(addr))
#define RAM_U32(addr)  (*(volatile u32 *)(uintptr_t)(u32)(addr))
#define RAM_S32(addr)  (*(volatile s32 *)(uintptr_t)(u32)(addr))
#define PTR32(addr)    ((void *)(uintptr_t)(u32)(addr))
#define U8_PTR(addr)   ((u8 *)(uintptr_t)(u32)(addr))
#define U16_PTR(addr)  ((u16 *)(uintptr_t)(u32)(addr))
#define U32_PTR(addr)  ((u32 *)(uintptr_t)(u32)(addr))

/* Field accessors on raw message / buffer pointers */
#define FIELD_U8(base, off)   (*(u8  *)((u8 *)(base) + (off)))
#define FIELD_S8(base, off)   (*(s8  *)((u8 *)(base) + (off)))
#define FIELD_U16(base, off)  (*(u16 *)((u8 *)(base) + (off)))
#define FIELD_S16(base, off)  (*(s16 *)((u8 *)(base) + (off)))
#define FIELD_U32(base, off)  (*(u32 *)((u8 *)(base) + (off)))
#define FIELD_S32(base, off)  (*(s32 *)((u8 *)(base) + (off)))

/* Bit-manipulation helpers (replacing Ghidra CONCAT / SUB / ZEXT / SEXT) */
static inline u16 pack_u16(u8 hi, u8 lo) { return (u16)(((u16)hi << 8) | lo); }
static inline u32 pack_u32(u16 hi, u16 lo) { return ((u32)hi << 16) | lo; }
static inline u32 pack_u32_be(u8 b3, u8 b2, u8 b1, u8 b0) {
    return ((u32)b3 << 24) | ((u32)b2 << 16) | ((u32)b1 << 8) | b0;
}
static inline u16 read_le16(const u8 *p) { return (u16)(p[0] | ((u16)p[1] << 8)); }
static inline u16 read_be16(const u8 *p) { return (u16)(((u16)p[0] << 8) | p[1]); }
static inline u32 read_le32(const u8 *p) {
    return (u32)p[0] | ((u32)p[1] << 8) | ((u32)p[2] << 16) | ((u32)p[3] << 24);
}
static inline u32 read_be32(const u8 *p) {
    return ((u32)p[0] << 24) | ((u32)p[1] << 16) | ((u32)p[2] << 8) | p[3];
}
static inline void write_le16(u8 *p, u16 v) { p[0] = (u8)v; p[1] = (u8)(v >> 8); }
static inline void write_le32(u8 *p, u32 v) {
    p[0] = (u8)v; p[1] = (u8)(v >> 8); p[2] = (u8)(v >> 16); p[3] = (u8)(v >> 24);
}

/* Common Lumix USBMNT maintenance message frame (248 bytes, Pool 4 on GM / Pool 0x28 on GX9) */
typedef struct {
    char tag[7];            /* +0x00: "USBMNT\0" */
    u8   msg_class;         /* +0x07: 1=Class-1, 2=Class-2/B0, 3=Class-3 */
    u8   opcode;            /* +0x08: outer service opcode */
    u8   pad09;             /* +0x09 */
    u16  payload_len;       /* +0x0a: request/reply byte length */
    u8   req_data[110];     /* +0x0c..+0x79: request arguments */
    u8   reply_marker;      /* +0x7a (122): reply marker byte (1/3/0x84/0xb1/0xb3/0xc1/0xc3) */
    u8   reply_data[113];   /* +0x7b..+0xeb: reply status / inline payload */
    u32  aux_word0;         /* +0xec: extended reply/callback word 0 */
    u32  aux_word1;         /* +0xf0: extended reply/callback word 1 */
    u32  aux_word2;         /* +0xf4: trailing word */
} lumix_usbmnt_msg_t;

typedef struct {
    u32 key;
    u32 value;
} lumix_kv_pair_t;

typedef struct {
    u32 tag;
    u32 sender;
    u32 event_id;
    u32 payload;
    u32 flags;
} lumix_mbx_envelope_t;

/* Indirect function-pointer call typedefs */
typedef void (*lumix_void_fn_t)(void);
typedef u32  (*lumix_u32_fn0_t)(void);
typedef u32  (*lumix_u32_fn1_t)(u32);
typedef u32  (*lumix_u32_fn2_t)(u32, u32);
typedef u32  (*lumix_u32_fn3_t)(u32, u32, u32);
typedef u32  (*lumix_u32_fn4_t)(u32, u32, u32, u32);

#endif /* LUMIX_USB_COMMON_H */

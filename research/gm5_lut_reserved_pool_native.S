/* CPU0 private data-pool lookup, CALL [a2]/8 -> A0=AddRef'd native pool/0.
 * Lazy initialization accepts only an entirely erased512-byte header.
 * An existing ready header is validated and reused. Busy/foreign/corrupt
 * headers are refused, never zeroed. No SD, NOR, cache or reset operation.
 * The original constructor/locks/refcount routines remain unchanged.
 * This module is currently an offline prototype, not bound to a camera build.
 */
        .text
        .am33_2
        .global lut_reserved_pool_lookup,lut_reserved_pool_end
        .extern native_pool_constructor,native_pool_addref
        .equ HEADER,0xbbe50000
        .equ POOL,0xbbe50040
        .equ OPTIONS,0xbbe50080
        .equ REGION,0xbbe50090
        .equ MAGIC,0x3150524c

lut_reserved_pool_lookup:
        add -24,sp
        mov (0x8050),d0
        cmp 0,d0
        bne .Lbad
        mov psw,d1
        mov d1,(4,sp)
        and 63487,psw
        mov (HEADER),d0
        cmp MAGIC,d0
        beq .Lexisting
        cmp -1,d0
        bne .Llocked_bad
        mov HEADER,a0
        mov 128,d1
.Lerased:
        mov (a0),d0
        cmp -1,d0
        bne .Llocked_bad
        inc4 a0
        sub 1,d1
        bne .Lerased
        mov HEADER,a0
        mov 128,d1
        clr d0
.Lzero:
        mov d0,(a0)
        inc4 a0
        sub 1,d1
        bne .Lzero
        mov MAGIC,d0
        mov d0,(HEADER)
        mov 1,d0
        mov d0,(HEADER+4)
        mov d0,(REGION)
        mov 512,d0
        mov d0,(OPTIONS)
        mov 0x1be50200,d0
        mov d0,(REGION+4)
        mov 0x1fe00,d0
        mov d0,(REGION+8)
        mov (4,sp),d0
        mov d0,psw
        mov POOL,a0
        mov REGION,a1
        mov OPTIONS,d0
        call native_pool_constructor,[a2,a3],16
        cmp 0,d0
        bne .Linit_failed
        mov POOL,a0
        call native_pool_addref,[d2,a2],12
        cmp 1,d0
        bne .Linit_failed
        mov 2,d0
        mov d0,(HEADER+4)
        bra .Lvalidate
.Lexisting:
        mov (4,sp),d0
        mov d0,psw
        mov (HEADER+4),d0
        cmp 2,d0
        bne .Lbad
.Lvalidate:
        mov (POOL),d0
        cmp 0x7be2e240,d0
        bne .Lbad
        mov (POOL+4),d0
        cmp 1,d0
        bcs .Lbad
        mov (POOL+8),d0
        cmp 1,d0
        bne .Lbad
        mov (POOL+12),d0
        cmp 0x1be50200,d0
        bne .Lbad
        mov (POOL+16),d0
        cmp 0x1fe00,d0
        bne .Lbad
        mov (POOL+28),d0
        cmp 512,d0
        bne .Lbad
        mov (OPTIONS+4),d0
        cmp 0,d0
        bne .Lbad
        mov POOL,a0
        call native_pool_addref,[d2,a2],12
        mov POOL,a0
        ret [a2],32
.Llocked_bad:
        mov (4,sp),d0
        mov d0,psw
.Lbad:
        mov 0,a0
        ret [a2],32
.Linit_failed:
        mov 3,d0
        mov d0,(HEADER+4)
        bra .Lbad
lut_reserved_pool_end:

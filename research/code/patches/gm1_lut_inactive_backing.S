/* LUT-only131072-byte backing request, original F0/28 caller ABI.
 * Require both a free first-list gap and a previously inactive native bank1
 * region. Do not adopt an already-active region through the original API's
 * repeated-set success path. The native insertion/removal routines still own
 * IDs, accounting, region commands, list links and owner-record publication.
 * Native allocator/startup/SD instructions are not patched.
 *
 * This adds an occupancy precondition, not hardware DMA protection. The region
 * bit contract comes from the original wrappers; the actual camera's entry
 * before the damaged backing allocation was not captured.
 */
        .text
        .am33_2
        .global lut_gm1_backing_allocate,lut_gm1_backing_end
        .extern lut_ram_span,native_context,native_heap_lock,native_heap_unlock
        .extern native_region_lock,native_region_unlock,native_region_query
        .extern native_insert,native_remove,native_memset
        .equ RECORDS,0x7022e39c
        .equ COUNT,0x7022e59c
        .equ START,0x18600000
        .equ END,0x1b400000
        .equ UNIT,0x200000

lut_gm1_backing_allocate:
        /* This is deliberately not a replacement general-purpose allocator. */
        cmp 0,d0
        bne .Largs
        cmp 131072,d1
        bne .Largs
        mov a0,a3
        mov a0,d0
        and 3,d0
        bne .Largs
        mov a3,d0
        mov 16,d1
        call lut_ram_span,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        mov a3,a0
        mov 4,d1
.Lzero_owner:
        mov (a0),d0
        cmp 0,d0
        bne .Largs
        inc4 a0
        sub 1,d1
        bne .Lzero_owner
        mov (0x8050),d0
        cmp 0,d0
        bne .Largs
        mov psw,d0
        btst 0x800,d0
        beq .Largs
        call native_context,[],0
        extbu d0
        cmp 0,d0
        bne .Largs
        add -40,sp
        mov 11,d2
        mov 16,d0
        call native_heap_lock,[d2,d3,a2,a3],20
        cmp 0,d0
        blt .Lreturn
        mov (0x702d23d4),a0
        cmp 0,a0
        beq .Lunlock_heap
        mov a0,(4,sp)
        call native_region_lock,[d2,a2,a3],20
        cmp 0,d0
        blt .Lunlock_heap

        movbu (COUNT),d0
        cmp 2,d0
        bcs .Lunlock_region
        cmp 31,d0
        bhi .Lunlock_region
        mov d0,(8,sp)
        mov RECORDS,a2
        movhu (a2),d0
        cmp 1,d0
        bne .Lunlock_region
        mov (8,a2),d0
        cmp START,d0
        bne .Lunlock_region
        movbu (3,a2),d0
        cmp 0,d0
        bne .Lunlock_region
        /* Original capacity-minus-usage condition, without reclaiming any
         * native client's class1 allocation to make room for our metadata. */
        movbu (0x7022e39a),d0
        cmp 1,d0
        bcs .Lunlock_region
        cmp 23,d0
        bhi .Lunlock_region
        movbu (0x7022e398),d1
        cmp d0,d1
        bcs .Lcapacity
        movbu (0x7022e399),d1
        cmp d0,d1
        bcc .Lno_space
.Lcapacity:
        /* Validate the entire bounded list before any region or list write. */
        mov START,d2
        mov 1,d3
.Lvalidate:
        add 16,a2
        mov (8,a2),d0
        cmp d2,d0
        bcs .Linvalid
        cmp END,d0
        bhi .Linvalid
        mov d0,d1
        and 0x1fffff,d1
        bne .Linvalid
        movbu (3,a2),d1
        cmp 23,d1
        bhi .Linvalid
        asl 21,d1
        add d1,d0
        bcs .Linvalid
        cmp END,d0
        bhi .Linvalid
        mov d0,d2
        inc d3
        mov (8,sp),d0
        cmp d0,d3
        bcs .Lvalidate
        movhu (a2),d0
        cmp 255,d0
        bne .Linvalid
        mov (8,a2),d0
        cmp END,d0
        bne .Linvalid
        movbu (3,a2),d0
        cmp 0,d0
        bne .Linvalid

        mov RECORDS,a2
        mov 1,d3
.Lgap:
        mov (8,a2),d2
        movbu (3,a2),d0
        asl 21,d0
        add d0,d2
        add 16,a2
        mov (8,a2),d0
        mov d0,(28,sp)
.Lcandidate:
        mov d2,d0
        add UNIT,d0
        mov (28,sp),d1
        cmp d1,d0
        bhi .Lnext_gap
        mov 1,d0
        movbu d0,(12,sp)
        mov d2,d0
        and 0x0fffffff,d0
        lsr 21,d0
        movbu d0,(13,sp)
        mov sp,a0
        add 12,a0
        mov sp,a1
        add 16,a1
        call native_region_query,[d2,d3,a2,a3],20
        movhu (16,sp),d0
        btst 256,d0
        beq .Lreserve
        add UNIT,d2
        bra .Lcandidate
.Lnext_gap:
        inc d3
        mov (8,sp),d0
        cmp d0,d3
        bcs .Lgap
.Lno_space:
        mov 10,d2
        bra .Lunlock_region
.Linvalid:
        mov 11,d2
        bra .Lunlock_region
.Lreserve:
        mov 131072,d0
        mov d0,(4,a3)
        mov d2,(8,a3)
        mov d3,d0
        mov a3,a0
        call native_insert,[d2,d3,a2,a3],36
        mov d0,(20,sp)
        cmp 0,d0
        beq .Lreserved
        /* A failed insertion can have registered a native ID. Remove that
         * exact owner through the original locked helper before returning. */
        movhu (2,a3),d0
        cmp 0,d0
        beq .Lclear_failed
        mov a3,a0
        add 2,a0
        clr d0
        call native_remove,[],8
.Lclear_failed:
        mov a3,a0
        clr d0
        mov 16,d1
        call native_memset,[a2],4
.Lreserved:
        mov (20,sp),d2
.Lunlock_region:
        mov (4,sp),a0
        call native_region_unlock,[d2,d3,a2,a3],32
.Lunlock_heap:
        mov 16,d0
        call native_heap_unlock,[d2,d3,a2],16
.Lreturn:
        mov d2,d0
        ret [d2,d3,a2,a3],68
.Largs:
        mov 4,d0
        ret [d2,d3,a2,a3],28
lut_gm1_backing_end:

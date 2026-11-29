/* LUT-only native strength unit. A0=2188-byte destination, A1=immutable
 * validated canonical source, D0=integer0..100. Distinct aligned buffers.
 * Direct CALL F0/20; return0success/-1invalid without output writes.
 * Runtime0% must bypass the table in the selector; this unit only computes
 * the numerical identity endpoint. No file access, heap, flash or EIR code.
 */
        .text
        .am33_2
        .global lut_strength_generate
        .global lut_strength_code_end
        .extern lut_strength_banks
        .extern lut_strength_identity
        .extern lut_strength_round100

lut_strength_generate:
        cmp 0,d0
        blt .Linvalid
        cmp 100,d0
        bgt .Linvalid
        add -48,sp
        mov d0,d2
        mov a0,(24,sp)
        mov a1,(32,sp)
        mov 100,d1
        sub d0,d1
        mov d1,(28,sp)
        clr d0
        mov d0,(4,sp)
        movbu d0,(125,a0)
.Lbank:
        mov (4,sp),d0
        mov 6,d1
        mul d1,d0
        mov lut_strength_banks,a0
        add d0,a0
        movhu (a0),d3
        movhu (2,a0),d0
        mov (24,sp),a2
        add d0,a2
        mov (32,sp),d1
        add d0,d1
        mov d1,(8,sp)
        mov lut_strength_identity,a1
        add d0,a1
        mov a1,(16,sp)
        movhu (4,a0),d0
        mov (24,sp),a3
        add d0,a3
        mov (32,sp),d1
        add d0,d1
        mov d1,(12,sp)
        mov lut_strength_identity,a1
        add d0,a1
        mov a1,(20,sp)

        /* Unpack and blend EACH chroma field, never their combined word. */
        .macro blend identity,source,packed,shift
        mov (\identity,sp),a0
        .if \packed
        movhu (a0),d0
        .if \shift
        lsr 6,d0
        .else
        and 63,d0
        .endif
        .else
        movbu (a0),d0
        .endif
        mov (28,sp),d1
        mul d1,d0
        mov d0,(36,sp)
        mov (\source,sp),a0
        .if \packed
        movhu (a0),d0
        .if \shift
        lsr 6,d0
        .else
        and 63,d0
        .endif
        .else
        movbu (a0),d0
        .endif
        mul d2,d0
        mov (36,sp),d1
        add d1,d0
        mov lut_strength_round100,a0
        movbu (d0,a0),d0
        .endm
.Lnode:
        blend 16,8,0,0
        movbu d0,(a2)
        blend 20,12,1,0
        mov d0,(40,sp)
        blend 20,12,1,6
        asl 6,d0
        mov (40,sp),d1
        or d1,d0
        movhu d0,(a3)
        inc a2
        add 2,a3
        .irp offset,8,16
        mov (\offset,sp),d0
        inc d0
        mov d0,(\offset,sp)
        .endr
        .irp offset,12,20
        mov (\offset,sp),d0
        add 2,d0
        mov d0,(\offset,sp)
        .endr
        sub 1,d3
        bne .Lnode
        mov (4,sp),d0
        inc d0
        mov d0,(4,sp)
        cmp 8,d0
        blt .Lbank
        clr d0
        ret [d2,d3,a2,a3],68
.Linvalid:
        mov -1,d0
        ret [d2,d3,a2,a3],20
lut_strength_code_end:

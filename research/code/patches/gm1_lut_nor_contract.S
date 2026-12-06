/* Explicit GM1 bank-only NOR adapters, CALL F0/20.
 * Erase:D0known bank alias,D1positive timeout. Program:D0source,D1known
 * body/commit destination,A0exact body22528/commit1024 length,A1timeout.
 * Mirrors the original GM1 range writer's mask/cache/bus-control sequence;
 * low-level erase/program remain original F0/16 and F0/24. No UI/boot hook.
 * This does not establish physical cache/DMA coherence or cross-core exclusion.
 */
        .text
        .am33_2
        .global lut_gm1_nor_erase,lut_gm1_nor_program,lut_gm1_nor_contract_end
        .extern native_context,native_mask,native_restore,native_barrier
        .extern native_erase,native_program,lut_ram_span
        .equ BANK_A,0x80880000
        .equ BANK_B,0x808a0000
        .equ MARKER,0x1fc00

.Lworker:
        mov (0x8050),d0
        cmp 0,d0
        bne .Linvalid
        mov (0x93f00030),d0
        cmp 0x7be2ce04,d0
        bne .Linvalid
        call native_context,[],0
        extbu d0
        cmp 0,d0
        bne .Linvalid
        ret [d2,d3,a2,a3],20
.Linvalid:
        mov -18,d0
        ret [d2,d3,a2,a3],20

.Lenter:
        call native_mask,[],0
        mov d0,d2
        clr d0
        call native_barrier,[d2,d3],8
        movhu (0x9c012000),d3
        mov 20752,d0
        movhu d0,(0x9c012000)
        mov d2,d0
        mov d3,d1
        ret [d2,d3,a2,a3],20
.Lleave:
        mov d0,d2
        mov d1,d3
        movhu d3,(0x9c012000)
        mov 1,d0
        call native_barrier,[d2,d3],8
        mov d2,d0
        call native_restore,[],0
        ret [d2,d3,a2,a3],20

lut_gm1_nor_erase:
        add -16,sp
        mov d0,d2
        mov d1,d3
        call .Lworker,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lerase_return
        cmp BANK_A,d2
        beq .Lerase_args
        cmp BANK_B,d2
        bne .Lerase_bad
.Lerase_args:
        cmp 0,d3
        ble .Lerase_bad
        call .Lenter,[d2,d3,a2,a3],20
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov d2,d0
        mov d3,d1
        call native_erase,[d2,d3,a2,a3],16
        mov d0,(12,sp)
        mov (4,sp),d0
        mov (8,sp),d1
        call .Lleave,[d2,d3,a2,a3],20
        mov (12,sp),d0
.Lerase_return:
        ret [d2,d3,a2,a3],36
.Lerase_bad:
        mov -18,d0
        bra .Lerase_return

lut_gm1_nor_program:
        add -32,sp
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov a0,(12,sp)
        mov a1,(16,sp)
        call .Lworker,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lprogram_return
        mov (8,sp),d2
        mov (12,sp),d3
        cmp BANK_A,d2
        beq .Lbody
        cmp BANK_B,d2
        beq .Lbody
        cmp BANK_A+MARKER,d2
        beq .Lcommit
        cmp BANK_B+MARKER,d2
        bne .Lprogram_bad
.Lcommit:
        cmp 1024,d3
        bne .Lprogram_bad
        bra .Lsource
.Lbody:
        cmp 22528,d3
        bne .Lprogram_bad
.Lsource:
        mov (16,sp),d0
        cmp 0,d0
        ble .Lprogram_bad
        mov (4,sp),d0
        and 3,d0
        bne .Lprogram_bad
        mov (4,sp),d0
        mov d3,d1
        call lut_ram_span,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lprogram_bad
        call .Lenter,[d2,d3,a2,a3],20
        mov d0,(20,sp)
        mov d1,(24,sp)
        mov (4,sp),d0
        mov (8,sp),d1
        mov (12,sp),a0
        mov (16,sp),a1
        call native_program,[d2,d3,a2,a3],24
        mov d0,(28,sp)
        mov (20,sp),d0
        mov (24,sp),d1
        call .Lleave,[d2,d3,a2,a3],20
        mov (28,sp),d0
.Lprogram_return:
        ret [d2,d3,a2,a3],52
.Lprogram_bad:
        mov -18,d0
        bra .Lprogram_return
lut_gm1_nor_contract_end:

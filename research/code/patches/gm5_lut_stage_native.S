/* Explicit selected-file -> parsed grid -> converted candidate controller.
 * CALL F0/20,A0=owned64-byte job. No automatic caller or active-slot commit.
 * Job:0magic LTS1,4state(0fresh/1busy/2candidate/3failed),8error,
 * 12completed root list,16fresh initialized parser workspace,20table2284,
 * 24format(1VLT/2Cube),28selected index,32cap<=8MiB,36Standard choice0/1,
 * 40source-card generation on success,44..63reserved.
 * Cancel via workspace+40. Job/list/work/table must be pairwise disjoint
 * owned aligned RAM, including aliases. A failed/partial table is invalid;
 * state2 is written LAST, only after close/convert/card/cancel checks.
 * There is no library publication, heap allocation, persistence or UI here.
 */
        .text
        .am33_2
        .global lut_stage_job,lut_stage_code_end
        .extern lut_ram_span,lut_vlt_import,lut_cube_import
        .extern lut_convert_table,lut_root_current

lut_stage_job:
        cmp 0,a0
        beq .Linitial_args
        mov a0,d0
        and 3,d0
        bne .Linitial_args
        mov a0,a3
        mov a0,d0
        mov 64,d1
        call lut_ram_span,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Linitial_args
        mov (a3),d2
        cmp 0x3153544c,d2
        bne .Linitial_args
        mov (4,a3),d2
        cmp 0,d2
        bne .Linitial_busy
        mov (24,a3),d2
        cmp 1,d2
        bcs .Linitial_args
        cmp 2,d2
        bhi .Linitial_args
        mov (28,a3),d2
        cmp 64,d2
        bcc .Linitial_args
        mov (32,a3),d2
        cmp 1,d2
        bcs .Linitial_args
        cmp 0x800000,d2
        bhi .Linitial_args
        mov (36,a3),d2
        cmp 1,d2
        bhi .Linitial_args
        add -80,sp
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov 1,d2
.Lspan:
        mov d2,d0
        asl 2,d0
        mov a3,a0
        add 8,a0
        add d0,a0
        mov (a0),d0
        mov d0,d1
        and 3,d1
        bne .Largs
        cmp 1,d2
        beq .Lroot_span
        cmp 3,d2
        beq .Ltable_span
        mov (24,a3),d1
        cmp 1,d1
        beq .Lvlt_span
        mov 524288,d1
        bra .Lrange
.Lvlt_span:
        mov 32768,d1
        bra .Lrange
.Ltable_span:
        mov 2284,d1
        bra .Lrange
.Lroot_span:
        mov d0,(44,sp)
        mov 128,d1
        call lut_ram_span,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        mov (44,sp),a0
        mov (a0),d0
        cmp 0x3152544c,d0
        beq .Lfat_span
        cmp 0x3158454c,d0
        bne .Largs
        mov 16384,d1
        bra .Lroot_range
.Lfat_span:
        mov 8192,d1
.Lroot_range:
        mov (44,sp),d0
.Lrange:
        call lut_ram_span,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        mov d2,d3
        asl 3,d3
        mov sp,a0
        add 4,a0
        add d3,a0
        mov d0,(a0)
        mov d1,(4,a0)
        inc d2
        cmp 4,d2
        bcs .Lspan
        mov 1,d2
.Lpair_outer:
        mov d2,d0
        asl 3,d0
        mov sp,a0
        add 4,a0
        add d0,a0
        mov (a0),d0
        mov (4,a0),d1
        clr d3
.Lpair_inner:
        mov d3,a0
        add a0,a0
        add a0,a0
        add a0,a0
        mov sp,a1
        add a0,a1
        add 4,a1
        mov (a1),a2
        mov (4,a1),a0
        cmp a0,d0
        bcc .Lpair_next
        cmp a2,d1
        bhi .Largs
.Lpair_next:
        inc d3
        cmp d2,d3
        bcs .Lpair_inner
        inc d2
        cmp 4,d2
        bcs .Lpair_outer
        mov 1,d0
        mov d0,(4,a3)
        clr d0
        mov d0,(8,a3)
        mov d0,(40,a3)
        mov (12,a3),a0
        mov (16,a3),a1
        mov (28,a3),d0
        mov (32,a3),d1
        mov (24,a3),d2
        cmp 1,d2
        beq .Lvlt
        call lut_cube_import,[d2,d3,a2,a3],20
        bra .Limported
.Lvlt:
        call lut_vlt_import,[d2,d3,a2,a3],20
.Limported:
        cmp 0,d0
        bne .Lfailed
        mov (16,a3),a0
        mov (20,a3),a1
        mov (36,a3),d0
        call lut_convert_table,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
        mov (12,a3),a2
        call lut_root_current,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
        mov (16,a3),a0
        mov (40,a0),d0
        cmp 0,d0
        bne .Lcancel
        mov (32,a2),d0
        mov d0,(40,a3)
        mov 2,d0
        mov d0,(4,a3)
        clr d0
        ret [d2,d3,a2,a3],100
.Lcancel:
        mov -12,d0
.Lfailed:
        mov d0,(8,a3)
        mov 3,d1
        mov d1,(4,a3)
        ret [d2,d3,a2,a3],100
.Largs:
        mov -1,d0
        ret [d2,d3,a2,a3],100
.Linitial_args:
        mov -1,d0
        ret [d2,d3,a2,a3],20
.Linitial_busy:
        mov -2,d0
        ret [d2,d3,a2,a3],20
lut_stage_code_end:

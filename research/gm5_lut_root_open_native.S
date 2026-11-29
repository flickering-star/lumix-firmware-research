/* Open a selected completed root-list record; no UI or automatic caller.
 * A0=owned completed FAT32/exFAT list; A1=fresh32-byte read session;
 * D0=zero-based selected index; D1=cap1..8MiB. Direct CALL F0/20.
 * Reuses FAT alias adapter / ordinary exFAT read-session opener, checking
 * mounted generation before and after open and actual size against the list.
 * Neither root list nor candidate is changed; no guessed filename or SD writes.
 * Native file API locking is retained; no outer lock across those APIs.
 * Exported lut_root_current uses A2=root list, CALL F0/20, returning0/-11;
 * it is the same internal checker, with no instruction-byte change.
 */
        .text
        .am33_2
        .global lut_root_open,lut_root_open_code_end,lut_root_current
        .extern lut_fat_open,lut_sd_open,lut_sd_close,lut_sd_path_allowed

lut_root_open:
        cmp 0,a0
        beq .Lbad_initial
        cmp 0,a1
        beq .Lbad_initial
        cmp 64,d0
        bcc .Lbad_initial
        cmp 1,d1
        bcs .Lbad_initial
        cmp 0x800000,d1
        bhi .Lbad_initial
        mov a0,d2
        and 3,d2
        bne .Lbad_initial
        mov a1,d2
        and 3,d2
        bne .Lbad_initial
        mov d0,d3
        mov d1,d2
        mov a0,a2
        mov a1,a3
        mov (a3),d0
        cmp 0,d0
        bne .Lbusy_initial
        mov (16,a3),d0
        cmp 0,d0
        bne .Lbusy_initial
        mov (4,a2),d0
        cmp 2,d0
        bne .Lbad_initial
        mov (28,a2),d0
        cmp 0,d0
        bne .Lbusy_initial
        mov (8,a2),d0
        cmp 64,d0
        bhi .Lbad_initial
        cmp d0,d3
        bcc .Lbad_initial
        mov (a2),d0
        cmp 0x3152544c,d0
        beq .Lfat
        cmp 0x3158454c,d0
        bne .Lbad_initial
        mov 2,d1
        mov 9728,a1
        bra .Llayout
.Lfat:
        mov 1,d1
        mov 1024,a1
.Llayout:
        mov (16,a2),d0
        cmp d1,d0
        bne .Lbad_initial
        add -20,sp
        mov d1,(8,sp)
        mov d2,(12,sp)
        mov d3,d0
        asl 4,d0
        mov d0,d1
        asl 2,d0
        add d1,d0
        add a2,a1
        add d0,a1
        mov a1,(4,sp)
        mov (12,a1),d0
        cmp 0x31444146,d0
        bne .Lbad
        mov (a1),d0
        cmp 0,d0
        bne .Lbad
        mov (76,a1),d0
        cmp 0,d0
        bne .Lbad
        mov (56,a1),d0
        cmp 1,d0
        bcs .Lbad
        cmp d2,d0
        bhi .Lbad
        mov d0,(16,sp)
        mov a1,a0
        add 16,a0
        mov 1,d0
        call lut_sd_path_allowed,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lbad
        call .Lcurrent,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (4,sp),a0
        mov a3,a1
        mov (12,sp),d0
        mov (8,sp),d1
        cmp 1,d1
        bne .Lexfat
        call lut_fat_open,[d2,d3,a2,a3],20
        bra .Lopened
.Lexfat:
        mov a0,d3
        mov 5,d2
.Lsame_path:
        mov (16,a0),d0
        mov (36,a0),d1
        cmp d1,d0
        bne .Lbad
        inc4 a0
        sub 1,d2
        bne .Lsame_path
        mov d3,a0
        add 16,a0
        mov a3,a1
        mov (12,sp),d0
        mov 2,d1
        call lut_sd_open,[d2,d3,a2,a3],20
.Lopened:
        cmp 0,d0
        bne .Lreturn
        mov (4,a3),d0
        mov (16,sp),d1
        cmp d1,d0
        beq .Lrecheck
        mov -10,d2
        bra .Lclose
.Lrecheck:
        call .Lcurrent,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lreturn
        mov -11,d2
.Lclose:
        mov a3,a0
        call lut_sd_close,[d2,d3,a2,a3],20
        mov d2,(12,a3)
        mov d2,d0
.Lreturn:
        ret [d2,d3,a2,a3],40
.Lbad:
        mov -1,d0
        ret [d2,d3,a2,a3],40
.Lbad_initial:
        mov -1,d0
        ret [d2,d3,a2,a3],20
.Lbusy_initial:
        mov -2,d0
        ret [d2,d3,a2,a3],20

lut_root_current:
.Lcurrent:
        movbu (0x98e41f0c),d0
        cmp 5,d0
        bne .Lstale
        mov (36,a2),a0
        cmp 0,a0
        beq .Lstale
        movhu (a0),d0
        cmp 0,d0
        bne .Lstale
        movhu (4,a0),d0
        cmp 1,d0
        bne .Lstale
        movhu (6,a0),d0
        cmp 2,d0
        bne .Lstale
        movhu (0xebe,a0),d0
        mov (32,a2),d1
        cmp d1,d0
        bne .Lstale
        mov (16,a2),d1
        asl 2,d1
        movhu (0x48,a0),d0
        cmp d1,d0
        bne .Lstale
        mov (0x98e41f04),d0
        cmp d1,d0
        bne .Lstale
        clr d0
        ret [d2,d3,a2,a3],20
.Lstale:
        mov -11,d0
        ret [d2,d3,a2,a3],20
lut_root_open_code_end:

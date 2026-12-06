/* Read-only exFAT entry-set collector, owner-selected short filename policy.
 * A0=aligned8272-byte owned state; A1=immutable32-byte entry. CALL F0/20.
 * First80 bytes have the FAT candidate layout. Pending0/received entry count,
 * expected record count at4, computed checksum at8; raw entry set8192@80.
 * Up to255 secondary entries are bounded; extra benign secondaries are ignored
 * after the original firmware checksum has checked the complete set.
 * One name record suffices for 8 stem bytes + .cube/.vlt on either filesystem.
 * Return0ignored/pending,1candidate,2end,-1invalid,-2ended,-3malformed.
 * No I/O, global state, allocation, startup hook, native file open or flash.
 */
        .text
        .am33_2
        .global lut_exfat_init,lut_exfat_feed,lut_exfat_code_end
        .extern native_exfat_checksum,native_memcpy,lut_sd_path_allowed

lut_exfat_init:
        cmp 0,a0
        beq .Linit_bad
        mov a0,d0
        and 3,d0
        bne .Linit_bad
        mov 2068,d1
.Linit_loop:
        mov d0,(a0)
        inc4 a0
        sub 1,d1
        bne .Linit_loop
        ret [d2,d3,a2,a3],20
.Linit_bad:
        mov -1,d0
        ret [d2,d3,a2,a3],20

lut_exfat_feed:
        cmp 0,a0
        beq .Larg_bad
        mov a0,d0
        and 3,d0
        bne .Larg_bad
        cmp 0,a1
        beq .Larg_bad
        mov a1,d0
        and 3,d0
        bne .Larg_bad
        mov (76,a0),d0
        cmp 0,d0
        bne .Lended
        add -20,sp
        mov a0,a2
        mov a1,a3
        clr d0
        .irp offset,12,56,60,64,68
        mov d0,(\offset,a2)
        .endr
        mov (72,a2),d0
        inc d0
        mov d0,(72,a2)
        mov (a2),d2
        movbu (a3),d0
        cmp 0,d0
        bne .Lnonzero
        cmp 0,d2
        bne .Lmalformed
        mov 1,d0
        mov d0,(76,a2)
        mov 2,d0
        ret [d2,d3,a2,a3],40
.Lnonzero:
        cmp 0,d2
        bne .Lsecondary
        cmp 0x85,d0
        bne .Lignored
        movbu (1,a3),d0
        cmp 2,d0
        bcs .Lmalformed
        inc d0
        mov d0,(4,a2)
        bra .Lcopy_entry
.Lsecondary:
        mov d0,d1
        and 0xc0,d1
        cmp 0xc0,d1
        bne .Lmalformed
.Lcopy_entry:
        mov d2,d0
        asl 5,d0
        mov a2,a0
        add 80,a0
        add d0,a0
        mov a3,a1
        mov 32,d0
        call native_memcpy,[a2,a3],8
        mov (a2),d2
        inc d2
        mov d2,(a2)
        mov (4,a2),d0
        cmp d0,d2
        bcs .Lignored
        clr d0
        mov d0,(a2)
        mov a2,a0
        add 80,a0
        mov a2,a1
        add 8,a1
        mov (4,a2),d0
        sub 1,d0
        clr d1
        call native_exfat_checksum,[d2,d3,a2,a3],28
        movhu (8,a2),d0
        movhu (82,a2),d1
        cmp d1,d0
        bne .Lmalformed
        movbu (112,a2),d0
        cmp 0xc0,d0
        bne .Lmalformed
        movbu (113,a2),d0
        cmp 1,d0
        beq .Lflags_ok
        cmp 3,d0
        bne .Lmalformed
.Lflags_ok:
        movbu (115,a2),d2
        cmp 1,d2
        bcs .Lmalformed
        cmp 13,d2
        bhi .Lignored
        movbu (144,a2),d0
        cmp 0xc1,d0
        bne .Lmalformed
        movbu (145,a2),d0
        cmp 0,d0
        bne .Lmalformed
        mov (4,a2),d3
        sub 3,d3
        mov a2,a0
        add 176,a0
.Lbenign:
        cmp 0,d3
        beq .Lattributes
        movbu (a0),d0
        and 0xe0,d0
        cmp 0xe0,d0
        bne .Lmalformed
        add 32,a0
        sub 1,d3
        bra .Lbenign
.Lattributes:
        movhu (84,a2),d0
        and 0x1e,d0
        bne .Lignored
        mov (140,a2),d0
        cmp 0,d0
        bne .Lignored
        mov (136,a2),d0
        cmp 1,d0
        bcs .Lignored
        cmp 0x800000,d0
        bhi .Lignored
        mov (124,a2),d1
        cmp 0,d1
        bne .Lmalformed
        mov (120,a2),d1
        cmp d0,d1
        bhi .Lmalformed
        mov (132,a2),d0
        cmp 2,d0
        bcs .Lignored
        cmp 0xfffffff6,d0
        bhi .Lignored
        mov a2,a0
        add 16,a0
        clr d0
        mov 10,d1
.Lclear_paths:
        mov d0,(a0)
        inc4 a0
        sub 1,d1
        bne .Lclear_paths
        mov 0x5c3a41,d0
        mov d0,(16,a2)
        mov a2,a3
        add 146,a3
        mov a2,a1
        add 19,a1
        mov d2,d3
        clr d1
.Lname:
        movhu (a3),d0
        cmp 1,d0
        bcs .Lignored
        cmp 127,d0
        bhi .Lignored
        movbu d0,(a1)
        inc a1
        add 2,a3
        cmp 97,d0
        bcs .Lhash
        cmp 122,d0
        bhi .Lhash
        sub 32,d0
.Lhash:
        mov d1,(4,sp)
        and 1,d1
        asl 15,d1
        mov (4,sp),d2
        lsr 1,d2
        add d2,d1
        add d0,d1
        exthu d1
        mov d1,d2
        and 1,d2
        asl 15,d2
        lsr 1,d1
        add d2,d1
        exthu d1
        sub 1,d3
        bne .Lname
        movhu (116,a2),d0
        cmp d0,d1
        bne .Lmalformed
        movbu (115,a2),d0
        mov 15,d3
        sub d0,d3
.Lpadding:
        cmp 0,d3
        beq .Lpath_policy
        movhu (a3),d0
        cmp 0,d0
        bne .Lmalformed
        add 2,a3
        sub 1,d3
        bra .Lpadding
.Lpath_policy:
        mov a2,a0
        add 16,a0
        mov 1,d0
        call lut_sd_path_allowed,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lignored
        mov a2,a0
        add 36,a0
        mov a2,a1
        add 16,a1
        mov 20,d0
        call native_memcpy,[a2,a3],8
        mov (136,a2),d0
        mov d0,(56,a2)
        mov (132,a2),d0
        mov d0,(60,a2)
        movhu (84,a2),d0
        mov d0,(64,a2)
        mov 1,d0
        mov d0,(68,a2)
        mov 0x31444146,d0
        mov d0,(12,a2)
        mov 1,d0
        ret [d2,d3,a2,a3],40
.Lmalformed:
        clr d0
        mov d0,(a2)
        mov -3,d0
        ret [d2,d3,a2,a3],40
.Lignored:
        clr d0
        ret [d2,d3,a2,a3],40
.Larg_bad:
        mov -1,d0
        ret [d2,d3,a2,a3],20
.Lended:
        mov -2,d0
        ret [d2,d3,a2,a3],20
lut_exfat_code_end:

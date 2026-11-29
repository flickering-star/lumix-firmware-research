/* Mounted filesystem profile from the ORIGINAL ready-drive information cache.
 * Explicit Load action only. A0=192-byte aligned caller-owned context:
 * profile,native_status,drive,native_format,176 original drive-info bytes.
 * Direct CALL [d2,d3,a2,a3],20. Return1=FAT32,2=exFAT,-7=unsupported,
 * -8=drive not ready/API error,-1=invalid context. Publish profile last.
 * Original BPB code supplies format4=FAT32,8=exFAT; do not infer from capacity.
 * Does not mount, scan, write SD/NOR or depend on any boot hook.
 */
        .text
        .am33_2
        .global lut_sd_filesystem,lut_fs_code_end
        .extern native_drive_get,native_cached_drive_info

lut_sd_filesystem:
        cmp 0,a0
        beq .Linvalid
        mov a0,d0
        and 3,d0
        bne .Linvalid
        mov a0,a2
        clr d0
        mov d0,(a2)
        mov d0,(4,a2)
        mov d0,(8,a2)
        mov d0,(12,a2)
        add 8,a0
        call native_drive_get,[],4
        mov d0,(4,a2)
        cmp 0,d0
        bne .Lnot_ready
        mov (8,a2),a0
        mov a2,a1
        add 16,a1
        call native_cached_drive_info,[a2],12
        mov d0,(4,a2)
        cmp 0,d0
        bne .Lnot_ready
        mov (188,a2),d0
        mov d0,(12,a2)
        cmp 4,d0
        beq .Lfat32
        cmp 8,d0
        bne .Lunsupported
        mov 2,d0
        bra .Lpublish
.Lfat32:
        mov 1,d0
.Lpublish:
        mov d0,(a2)
        ret [d2,d3,a2,a3],20
.Lunsupported:
        mov -7,d0
        ret [d2,d3,a2,a3],20
.Lnot_ready:
        mov -8,d0
        ret [d2,d3,a2,a3],20
.Linvalid:
        mov -1,d0
        ret [d2,d3,a2,a3],20
lut_fs_code_end:

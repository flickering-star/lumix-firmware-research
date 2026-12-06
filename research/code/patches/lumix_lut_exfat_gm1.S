/* Explicit GM1 filesystem helpers; CALL F0/20. No boot/insertion hook.
 * The app profile returns only the actual native-published format. The root
 * helper additionally captures the original drive getter and its error.
 * It never supplies mount readiness, a directory result or a file handle.
 */
        .text
        .am33_2
        .global lut_gm1_exfat_profile,lut_gm1_exfat_filesystem
        .global lut_gm1_exfat_path,lut_gm1_exfat_fs_end
        .extern native_drive_get,fat_path,pure_path
lut_gm1_exfat_profile:
        movbu (0x98c2edc0),d0
        cmp 5,d0
        bne .Lunsupported
        mov (0x98c2edb8),d0
        cmp 4,d0
        beq .Lfat
        cmp 8,d0
        bne .Lunsupported
        mov 2,d0
        ret [d2,d3,a2,a3],20
.Lfat:
        mov 1,d0
        ret [d2,d3,a2,a3],20
.Lunsupported:
        mov -7,d0
        ret [d2,d3,a2,a3],20

lut_gm1_exfat_filesystem:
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
        call lut_gm1_exfat_profile,[d2,d3,a2,a3],20
        cmp 1,d0
        bcs .Lreturn
        cmp 2,d0
        bhi .Lreturn
        mov d0,(a2)
        asl 2,d0
        mov d0,(12,a2)
        mov (a2),d0
.Lreturn:
        ret [d2,d3,a2,a3],20
.Lnot_ready:
        mov -8,d0
        ret [d2,d3,a2,a3],20
.Linvalid:
        mov -1,d0
        ret [d2,d3,a2,a3],20

lut_gm1_exfat_path:
        cmp 1,d0
        beq .Lfat_path
        cmp 2,d0
        bne .Linvalid
        jmp pure_path
.Lfat_path:
        jmp fat_path
lut_gm1_exfat_fs_end:

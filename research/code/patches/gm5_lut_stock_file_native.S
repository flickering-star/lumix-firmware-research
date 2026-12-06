/* Exact short-alias opener for the new explicit directory list.
 * CALL F0/20. A0=validated80B display record,A1=fresh32B session,D0=cap.
 * Returns D0=status,D1=format1VLT/2Cube on success (zero on failure).
 * Opens the ACTUAL recorded A:\8.3 path through the existing bounded reader.
 * Does not fabricate a .CUBE filename, parse, commit, scan or hook any caller.
 * Root ownership/media generation are checked by the calling dialog layer.
 */
        .text
        .am33_2
        .global lut_stock_alias_open,lut_stock_alias_format,lut_stock_alias_end
        .extern lut_ram_span,lut_sd_open_path_checked,lut_sd_close
lut_stock_alias_open:
        mov d0,d2
        mov a0,a3
        mov a1,a2
        cmp 1,d2
        bcs .Lbad_initial
        cmp 0x800000,d2
        bhi .Lbad_initial
        mov a3,d0
        and 3,d0
        bne .Lbad_initial
        mov a2,d0
        and 3,d0
        bne .Lbad_initial
        mov a3,d0
        mov 80,d1
        call lut_ram_span,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lbad_initial
        mov d0,d3
        mov a2,d0
        mov 32,d1
        call lut_ram_span,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lbad_initial
        mov d3,a0
        add 80,a0
        cmp a0,d0
        bcc .Ldisjoint
        cmp d3,d1
        bhi .Lbad_initial
.Ldisjoint:
        mov (a2),d0
        cmp 0,d0
        bne .Lbusy_initial
        mov (16,a2),d0
        cmp 0,d0
        bne .Lbusy_initial
        mov (12,a3),d0
        cmp 0x31444146,d0
        bne .Lbad_initial
        mov (a3),d0
        cmp 0,d0
        bne .Lbad_initial
        mov (76,a3),d0
        cmp 0,d0
        bne .Lbad_initial
        mov (56,a3),d3
        cmp 1,d3
        bcs .Lbad_initial
        cmp d2,d3
        bhi .Lbad_initial
        mov (60,a3),d0
        and 0x18,d0
        bne .Lbad_initial
        add -16,sp
        mov d2,(4,sp)
        mov d3,(8,sp)
        mov a3,a0
        add 16,a0
        call lut_stock_alias_format,[d2,d3,a2,a3],20
        cmp 1,d0
        bcs .Lbad
        cmp 2,d0
        bhi .Lbad
        mov d0,(12,sp)
        add 16,a3
        mov (4,sp),d2
        call lut_sd_open_path_checked,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
        mov (4,a2),d0
        mov (8,sp),d1
        cmp d1,d0
        bne .Lchanged
        mov (12,sp),d1
        clr d0
        ret [d2,d3,a2,a3],36
.Lchanged:
        mov a2,a0
        call lut_sd_close,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
        mov -10,d0
        mov d0,(12,a2)
        bra .Lfailed
.Lbad:
        mov -1,d0
.Lfailed:
        clr d1
        ret [d2,d3,a2,a3],36
.Lbusy_initial:
        mov -2,d0
        clr d1
        ret [d2,d3,a2,a3],20
.Lbad_initial:
        mov -1,d0
        clr d1
        ret [d2,d3,a2,a3],20

/* A0=bounded ordinary RAM path with room for16bytes. Exact A:\ root alias;
 * stem1..8 alnum/_/~, extension exactly .CUB or .VLT (case-insensitive).
 * No drive prefix is removed for FILE APIs: they require this full path.
 */
lut_stock_alias_format:
        mov a0,a3
        mov a0,d0
        mov 16,d1
        call lut_ram_span,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lpath_bad
        movbu (a3),d0
        cmp 65,d0
        bne .Lpath_bad
        movbu (1,a3),d0
        cmp 58,d0
        bne .Lpath_bad
        movbu (2,a3),d0
        cmp 92,d0
        bne .Lpath_bad
        add 3,a3
        clr d2
.Lstem:
        movbu (a3),d0
        cmp 46,d0
        beq .Lextension
        cmp 8,d2
        bcc .Lpath_bad
        cmp 95,d0
        beq .Lsafe
        cmp 126,d0
        beq .Lsafe
        cmp 48,d0
        bcs .Lpath_bad
        cmp 57,d0
        bls .Lsafe
        or 32,d0
        cmp 97,d0
        bcs .Lpath_bad
        cmp 122,d0
        bhi .Lpath_bad
.Lsafe:
        inc d2
        inc a3
        bra .Lstem
.Lextension:
        cmp 0,d2
        beq .Lpath_bad
        movbu (4,a3),d0
        cmp 0,d0
        bne .Lpath_bad
        movbu (1,a3),d0
        or 32,d0
        cmp 99,d0
        beq .Lcube
        cmp 118,d0
        bne .Lpath_bad
        movbu (2,a3),d0
        or 32,d0
        cmp 108,d0
        bne .Lpath_bad
        movbu (3,a3),d0
        or 32,d0
        cmp 116,d0
        bne .Lpath_bad
        mov 1,d0
        ret [d2,d3,a2,a3],20
.Lcube:
        movbu (2,a3),d0
        or 32,d0
        cmp 117,d0
        bne .Lpath_bad
        movbu (3,a3),d0
        or 32,d0
        cmp 98,d0
        bne .Lpath_bad
        mov 2,d0
        ret [d2,d3,a2,a3],20
.Lpath_bad:
        mov -1,d0
        ret [d2,d3,a2,a3],20
lut_stock_alias_end:

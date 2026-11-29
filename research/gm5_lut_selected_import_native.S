/* Explicit import adapters over the camera-tested stock root-list path.
 * CALL F0/20. No boot hook, shared FS edit or persistent storage.
 * Reuses original cached mounted-state/generation checks and existing parser,
 * allocated-stage, registry and original file-read API implementations.
 */
        .text
        .am33_2
        .global lut_stock_import_scan,lut_stock_import_file
        .global lut_stock_import_select_file,lut_stock_import_path_allowed
        .global lut_stock_import_end
        .extern lut_ram_span,native_drive_get,lut_root_current
        .extern tested_list_scan,tested_list_file,lut_stock_alias_format

lut_stock_import_scan:
        cmp 16384,d0
        bcs .Largs
        mov a0,a3
        mov a0,d0
        and 3,d0
        bne .Largs
        mov a0,d0
        mov 16384,d1
        call lut_ram_span,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        mov (a3),d0
        cmp 0x3152544c,d0
        bne .Lunsupported
        mov (68,a3),d0
        cmp 0,d0
        bne .Lcancel
        mov a3,a0
        add 80,a0
        clr d0
        call native_drive_get,[],4
        cmp 0,d0
        bne .Ldrive
        mov (80,a3),d3
        mov d3,d0
        mov 0xec0,d1
        call lut_ram_span,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lstale
        mov d3,a0
        movhu (0xebe,a0),d2
        mov d2,(32,a3)
        mov d3,(36,a3)
        mov 1,d0
        mov d0,(16,a3)
        mov a3,a2
        call lut_root_current,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov a3,a0
        mov 16384,d0
        call tested_list_scan,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        /* The tested converter still has the query's opaque drive at32.
         * Refuse a changed handle before normalizing the legacy root header. */
        mov (32,a3),d0
        cmp d3,d0
        bne .Lafter_stale
        mov d2,(32,a3)
        mov d3,(36,a3)
        mov a3,a2
        call lut_root_current,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lafter_stale
        ret [d2,d3,a2,a3],20
.Lafter_stale:
        clr d0
        mov d0,(8,a3)
        mov 3,d0
        mov d0,(4,a3)
        mov -11,d0
        mov d0,(76,a3)
        ret [d2,d3,a2,a3],20
.Lunsupported:
        mov -7,d0
        ret [d2,d3,a2,a3],20
.Lcancel:
        mov -12,d0
        ret [d2,d3,a2,a3],20
.Ldrive:
        mov -8,d0
        ret [d2,d3,a2,a3],20
.Lstale:
        mov -11,d0
        ret [d2,d3,a2,a3],20
.Largs:
        mov -1,d0
.Lreturn:
        ret [d2,d3,a2,a3],20

/* Same public LDS1 file ABI as the tested ownership/record helper. */
lut_stock_import_file:
        mov a0,a3
        call tested_list_file,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lfile_return
        mov d0,d3
        mov (16,a3),a2
        call lut_root_current,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfile_failed
        mov d3,d0
        clr d1
.Lfile_return:
        ret [d2,d3,a2,a3],20
.Lfile_failed:
        mov d0,d1
        clr d0
        ret [d2,d3,a2,a3],20

/* Original selector's private helper convention is A3=LDS1,D3=index. */
lut_stock_import_select_file:
        mov a3,a0
        mov d3,d0
        jmp lut_stock_import_file

/* Existing private LUT validators expect0/-1, not the format result.
 * This explicit FAT32 importer consumes the actual returned8.3 aliases. */
lut_stock_import_path_allowed:
        cmp 1,d0
        bne .Largs
        call lut_stock_alias_format,[d2,d3,a2,a3],20
        cmp 1,d0
        beq .Lpath_ok
        cmp 2,d0
        bne .Largs
.Lpath_ok:
        clr d0
        ret [d2,d3,a2,a3],20
lut_stock_import_end:

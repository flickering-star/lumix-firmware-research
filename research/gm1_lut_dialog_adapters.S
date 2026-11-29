/* Explicit GM1 SD-dialog adapters, CALL F0/20. No menu or boot entry.
 * Cached application metadata is only a format/readiness precheck: the
 * selected-scan and per-read guards still verify the actual drive/generation.
 * Original directory workers, file IPC, native setting APIs and locks remain.
 */
        .text
        .am33_2
        .global lut_gm1_sd_profile,lut_gm1_dialog_root_init
        .global lut_gm1_dialog_root_release,lut_gm1_dialog_unsupported
        .global lut_gm1_import_standard,lut_gm1_dialog_adapters_end
        .extern lut_stock_directory_init,lut_stock_directory_close
        .extern native_context,native_ui_style

/* The current native directory client is FAT32-only. Unknown, unmounted and
 * other formats are refused before a directory or file request is issued. */
lut_gm1_sd_profile:
        movbu (0x98c2edc0),d0
        cmp 5,d0
        bne .Lunsupported
        mov (0x98c2edb8),d0
        cmp 4,d0
        bne .Lunsupported
        mov 1,d0
        ret [d2,d3,a2,a3],20
lut_gm1_dialog_unsupported:
.Lunsupported:
        mov -7,d0
        ret [d2,d3,a2,a3],20

/* Fresh list ownership is established by LDS1's regular-region lease. The
 * native scan replaces this control tag with its own query/results in turn. */
lut_gm1_dialog_root_init:
        mov a0,a3
        call lut_stock_directory_init,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov 0x3152544c,d0
        mov d0,(a3)
        clr d0
.Lreturn:
        ret [d2,d3,a2,a3],20

/* Converted records have no open cursor. An interrupted native LSQ1 query
 * retains its original close operation before LDS1 may release the lease. */
lut_gm1_dialog_root_release:
        mov (a0),d0
        cmp 0x3151534c,d0
        bne .Lreleased
        call lut_stock_directory_close,[d2,d3,a2,a3],20
        ret [d2,d3,a2,a3],20
.Lreleased:
        clr d0
        ret [d2,d3,a2,a3],20

/* Normal CPU0 worker only. Use the same original setter as the cell-mutation
 * adapter, before SD access or parser work, so an active LUT is not reused
 * while an import changes owned storage. Stock selections remain unchanged. */
lut_gm1_import_standard:
        mov (0x8050),d0
        cmp 0,d0
        bne .Lwrong_context
        mov (0x93f00030),d0
        cmp 0x7be2ce04,d0
        bne .Lwrong_context
        call native_context,[],0
        extbu d0
        cmp 0,d0
        bne .Lwrong_context
        movbu (0x70101252),d0
        cmp 7,d0
        bcs .Lstandard_done
        cmp 16,d0
        bhi .Lstandard_done
        clr d0
        call native_ui_style,[d2,d3],12
        movbu (0x70101252),d0
        cmp 0,d0
        bne .Lwrong_context
.Lstandard_done:
        clr d0
        ret [d2,d3,a2,a3],20
.Lwrong_context:
        mov -18,d0
        ret [d2,d3,a2,a3],20
lut_gm1_dialog_adapters_end:

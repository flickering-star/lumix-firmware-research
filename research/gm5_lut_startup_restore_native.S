/* Re-enable internal restoration after the stock UI initializer.  The
 * explicit-menu helper initializes the dormant LMS1 header before allocation;
 * it is shared with the already working Quick Menu restoration path.
 * No file parser, SD scan or flash writer runs from this entry.
 */
        .text
        .am33_2
        .global lut_startup_restore_shim,lut_startup_restore,lut_startup_restore_end
        .extern native_ui_startup,native_ui_continue,menu_restore_ensure
lut_startup_restore_shim:
        call native_ui_startup,[d2],8
        call lut_startup_restore,[d2,d3,a2,a3],20
        jmp native_ui_continue
lut_startup_restore:
        jmp menu_restore_ensure
lut_startup_restore_end:

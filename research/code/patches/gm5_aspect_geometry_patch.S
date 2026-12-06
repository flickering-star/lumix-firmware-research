/* Offline 65:24 geometry prototype. New aspect0500/IDs0502,050b,0510.
 * Existing paths replay complete displaced instructions, then resume stock.
 * New paths reuse the original row copier and capture decoder's padding/return.
 * Source-region helpers are connected, but no UI binding, preview/EVF output
 * or JPEG/sensor hardware is implemented or physically validated here.
 */
        .text
        .am33_2
        .global aspect_65_table
        .global aspect_65_copy_rows
        .global aspect_65_largest_width
        .global aspect_65_picture_id
        .global aspect_65_capture_dimensions
        .global aspect_65_picture_index
        .global aspect_65_source_full
        .global aspect_65_source_small
        .global aspect_65_source_rectangle
        .global aspect_65_processing_ratio
        .global aspect_65_size_getter
        .global aspect_65_size_setter
        .global aspect_65_to_menu_index
        .global aspect_65_from_menu_index
        .global aspect_65_code_end
        .global aspect_65_size_table
        .global aspect_65_data_end
        .global aspect_65_source_rectangles
        .global aspect_65_source_rectangles_end
        .global aspect_65_menu_map
        .extern stock_table_resume
        .extern stock_copy_call
        .extern stock_copy_resume
        .extern stock_width_resume
        .extern stock_id_resume
        .extern stock_capture_resume
        .extern stock_capture_finish
        .extern stock_index_resume
        .extern stock_source_full_next
        .extern stock_source_full_write
        .extern stock_source_small_next
        .extern stock_source_small_write
        .extern stock_source_height_write
        .extern stock_rectangle_resume
        .extern stock_rectangle_copy
        .extern stock_ratio_resume
        .extern stock_size_getter
        .extern stock_size_getter_resume
        .extern stock_size_setter_resume
        .extern stock_aspect_forward_search
        .extern stock_aspect_inverse_search
        .extern stock_aspect_forward_return
        .extern stock_aspect_inverse_return

aspect_65_table:
        exthu d0
        cmp 0x0500,d0
        bne .Lstock_table
        mov aspect_65_size_table,a0
        retf [],0
.Lstock_table:
        mov 0x403a04d0,a0
        jmp stock_table_resume

aspect_65_copy_rows:
        movhu (0x701adcc4),d0
        cmp 0x0500,d0
        bne .Lstock_copy
        mov a0,a1
        mov aspect_65_size_table,a0
        jmp stock_copy_call
.Lstock_copy:
        jmp stock_copy_resume

aspect_65_largest_width:
        movhu (0x701adcc4),d1
        cmp 0x0500,d1
        bne .Lstock_width
        mov 4160,d0
        ret [],4
.Lstock_width:
        clr d0
        jmp stock_width_resume

aspect_65_picture_id:
        mov d0,d2
        exthu d2
        cmp 0x0500,d2
        bne .Lstock_id
        mov (0x701adb30),d2
        mov 0x0510,d0
        btst 0x00100000,d2
        bne .Lid_return
        exthu d1
        cmp 3120,d1
        beq .Lmedium_id
        cmp 2080,d1
        beq .Lsmall_id
        bra .Lid_return
.Lmedium_id:
        mov 0x050b,d0
        bra .Lid_return
.Lsmall_id:
        mov 0x0502,d0
.Lid_return:
        retf [d2,d3,a2],12
.Lstock_id:
        mov (0x701adb30),d2
        jmp stock_id_resume

aspect_65_capture_dimensions:
        mov d0,d1
        and 0xf0000000,d1
        bne .Lstock_capture
        mov d0,d1
        and 0x3fff,d1
        cmp 0x0510,d1
        beq .Llarge_capture
        cmp 0x050b,d1
        beq .Lmedium_capture
        cmp 0x0502,d1
        beq .Lsmall_capture
.Lstock_capture:
        mov d0,d2
        mov 65535,d0
        jmp stock_capture_resume
.Llarge_capture:
        mov 4160,d0
        mov d0,(sp)
        mov 1536,d0
        bra .Lfinish_capture
.Lmedium_capture:
        mov 3120,d0
        mov d0,(sp)
        mov 1152,d0
        bra .Lfinish_capture
.Lsmall_capture:
        mov 2080,d0
        mov d0,(sp)
        mov 768,d0
.Lfinish_capture:
        mov d0,(4,sp)
        jmp stock_capture_finish

/* The index has three callers: the two fit/crop paths reach the guarded
 * full/small source branches below; the table reader uses the rectangle hook.
 * Video/full-source overrides execute before these new source branches. */
aspect_65_picture_index:
        and 0x0f00,d0
        cmp 0x0500,d0
        bne .Lstock_picture_index
        mov 4,d0
        retf [],0
.Lstock_picture_index:
        cmp 0x0300,d0
        jmp stock_index_resume

aspect_65_source_full:
        cmp 4,d3
        bne .Lstock_full
        mov 4160,d0
        mov d0,(a2)
        mov 1536,d0
        jmp stock_source_height_write
.Lstock_full:
        cmp 1,d3
        beq .Lstock_full_aspect_two
        jmp stock_source_full_next
.Lstock_full_aspect_two:
        mov 4592,d0
        jmp stock_source_full_write

aspect_65_source_small:
        cmp 4,d3
        bne .Lstock_small
        mov 1690,d0
        mov d0,(a2)
        mov 624,d0
        jmp stock_source_height_write
.Lstock_small:
        cmp 1,d3
        beq .Lstock_small_aspect_two
        jmp stock_source_small_next
.Lstock_small_aspect_two:
        mov 1824,d0
        jmp stock_source_small_write

aspect_65_source_rectangle:
        cmp 4,d2
        bne .Lstock_rectangle
        asl 4,d1
        mov d1,a1
        add aspect_65_source_rectangles,a1
        jmp stock_rectangle_copy
.Lstock_rectangle:
        asl 6,d1
        mov d1,a1
        jmp stock_rectangle_resume

/* 7bd7f204 supplies aspect NUMERATOR/DENOMINATOR halfwords, rather than
 * pixel dimensions. Reuse the original stack-pointer result ABI. */
aspect_65_processing_ratio:
        mov d0,d1
        and 0x0f00,d1
        cmp 0x0500,d1
        bne .Lstock_ratio
        mov (40,sp),a0
        mov 65,d0
        movhu d0,(a0)
        mov 24,d0
        movhu d0,(2,a0)
        ret [],36
.Lstock_ratio:
        jmp stock_ratio_resume

/* The stock setter already stores a common S/M/L level in all four aspect
 * slots. Keep that native settings representation: map a fifth JPEG size to
 * its4:3 counterpart on write, and reuse the ORIGINAL getter with aspect0100
 * on read. Preserve its mode restrictions and8000 flag. RAW/unknown IDs keep
 * their existing native result; no untraced RAW ID or persistent field. */
aspect_65_size_getter:
        mov d1,d2
        exthu d2
        cmp 0x0500,d2
        bne .Lstock_size_getter
        mov 0x0100,d1
        call stock_size_getter,[d2,d3],16
        mov d0,d3
        mov d0,d2
        and 0x8000,d2
        and 0x7fff,d0
        cmp 0x010a,d0
        beq .Lget_size_small
        cmp 0x0114,d0
        beq .Lget_size_medium
        cmp 0x011b,d0
        beq .Lget_size_large
        mov d3,d0
        bra .Lget_size_return
.Lget_size_small:
        mov 0x0502,d0
        bra .Lget_size_flag
.Lget_size_medium:
        mov 0x050b,d0
        bra .Lget_size_flag
.Lget_size_large:
        mov 0x0510,d0
.Lget_size_flag:
        or d2,d0
.Lget_size_return:
        ret [d2,d3],16
.Lstock_size_getter:
        mov a0,d2
        mov d1,d3
        movbu d0,(4,sp)
        jmp stock_size_getter_resume

aspect_65_size_setter:
        mov d1,d2
        exthu d2
        and 0x7fff,d2
        cmp 0x0502,d2
        beq .Lset_size_small
        cmp 0x050b,d2
        beq .Lset_size_medium
        cmp 0x0510,d2
        beq .Lset_size_large
        bra .Lstock_size_setter
.Lset_size_small:
        mov 0x010a,d3
        bra .Lset_size_flag
.Lset_size_medium:
        mov 0x0114,d3
        bra .Lset_size_flag
.Lset_size_large:
        mov 0x011b,d3
.Lset_size_flag:
        and 0x8000,d1
        or d3,d1
.Lstock_size_setter:
        mov d1,d2
        exthu d2
        mov d2,d1
        and 0x8000,d1
        jmp stock_size_setter_resume

/* Only group0's jump-table entries target these five-entry branches.
 * Group37 shares the ORIGINAL aspect branch; it and the shared count
 * labels remain untouched for every other native property group. */
aspect_65_to_menu_index:
        exthu d2
        mov aspect_65_menu_map,a0
        mov 5,d1
        mov d2,d0
        call stock_aspect_forward_search,[d2,d3,a2],12
        jmp stock_aspect_forward_return

aspect_65_from_menu_index:
        mov aspect_65_menu_map,a0
        mov 5,d1
        mov d2,d0
        call stock_aspect_inverse_search,[d2,d3,a2,a3],16
        jmp stock_aspect_inverse_return
aspect_65_code_end:
        .balign 4,0xff
aspect_65_size_table:
        .hword 2080,768,0x0502
        .hword 3120,1152,0x050b
        .hword 4160,1536,0x0510
        .zero 30
aspect_65_source_rectangles:
        /* Preserve all original per-mode overrides; only groups0 and2
         * use the new aspect. The native reader clears x/y after copying. */
        .long 0,0,4160,1536
        .long 0,0,4592,3448
        .long 0,0,1690,624
        .long 0,0,4096,2160
        .long 0,0,3840,2160
aspect_65_source_rectangles_end:
aspect_65_menu_map:
        .hword 0x0100,0
        .long 0
        .hword 0x0200,0
        .long 1
        .hword 0x0300,0
        .long 2
        .hword 0x0400,0
        .long 3
        .hword 0x0500,0
        .long 4
aspect_65_data_end:

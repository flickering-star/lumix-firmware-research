/* Extend the EXISTING authored capture-dimensions adapter, without adding a
 * native hook or changing either native HD-source converter.
 *
 * Original7bd7faee/7bd7fba7 reduce their caller's ratio to one of four stock
 * classes. Unknown ratios become0100 before their pixel-dimensions CALL.
 * At that existing adapter boundary, MDR identifies these TWO calls only:
 * 7bd7fb79 CALL[C0,16] ->7bd7fb80, or7bd7fc32 ->7bd7fc39.
 * The original packed ratio remains at entrySP+68 (16+48+4).
 *
 * For an exact, positive65:24 ratio, return the1920x708 HD source canvas.
 * Every other call replays the seven displaced bytes of OUR adapter. No
 * selected shooting setting is consulted, so stock playback is not changed
 * merely because65:24 was selected for recording. No new stack allocation,
 * CALL, MDR change, buffer access, allocator or native-function rewrite.
 */
        .text
        .am33_2
        .global xpan_hd_source_dimensions,xpan_hd_source_dimensions_end
        .extern capture_adapter_continue,native_capture_finish
xpan_hd_source_dimensions:
        mov mdr,d1
        cmp 0x7bd7fb80,d1
        beq .Lcaller
        cmp 0x7bd7fc39,d1
        bne .Loriginal
.Lcaller:
        cmp 0x80000100,d0
        beq .Lratio
        cmp 0x40000100,d0
        bne .Loriginal
.Lratio:
        movhu (68,sp),d1
        cmp 0,d1
        beq .Loriginal
        mov d1,d2
        asl 4,d2
        asl 3,d1
        add d1,d2
        movhu (70,sp),d1
        cmp 0,d1
        beq .Loriginal
        mov d1,d3
        asl 6,d3
        add d1,d3
        cmp d2,d3
        bne .Loriginal
        mov 1920,d0
        mov d0,(sp)
        mov 708,d0
        mov d0,(4,sp)
        jmp native_capture_finish
.Loriginal:
        mov d0,d1
        and 0xf0000000,d1
        jmp capture_adapter_continue
xpan_hd_source_dimensions_end:

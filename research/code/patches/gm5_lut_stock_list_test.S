/* Explicit SD-list diagnostic adapter. Reuses existing owned16KiB root lease.
 * scan/release CALL F0/20, A0=root; file/select match existing LDS1 APIs.
 * No LUT selection/parsing/commit is admitted by this diagnostic.
 * Only FAT32 is admitted until stock exFAT query error semantics are resolved.
 */
        .text
        .am33_2
        .global lut_stock_list_scan,lut_stock_list_release,lut_stock_list_file
        .global lut_stock_list_select,lut_stock_list_convert,lut_stock_list_code_end
        .extern stock_init,stock_scan,stock_close,native_memcpy
        .extern lut_ram_span,lut_image_view
lut_stock_list_scan:
        cmp 16384,d0
        bcs .Largs
        mov a0,a3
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
        bne .Lcancelled
        mov a3,a0
        mov 16384,d0
        call stock_init,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov a3,a0
        call stock_scan,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov a3,a0
        call lut_stock_list_convert,[d2,d3,a2,a3],20
        ret [d2,d3,a2,a3],20
/* Separate native dataflow entry: only complete, cursor-free LSQ1 results. */
lut_stock_list_convert:
        mov a0,a3
        mov a0,d0
        mov 16384,d1
        call lut_ram_span,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        mov (a3),d0
        cmp 0x3151534c,d0
        bne .Largs
        mov (4,a3),d0
        cmp 2,d0
        bne .Largs
        mov (12,a3),d0
        cmp 0,d0
        bne .Largs
        mov (36,a3),d1
        cmp 64,d1
        bhi .Largs
        mov (16,a3),d3
        cmp d1,d3
        bhi .Largs
        clr d2
.Lcheck_index:
        cmp d3,d2
        bcc .Lindices_checked
        mov d2,d0
        asl 1,d0
        mov a3,a0
        add 16000,a0
        movhu (d0,a0),d0
        cmp d1,d0
        bcc .Largs
        inc d2
        bra .Lcheck_index
.Lindices_checked:
        /* Move raw records into disjoint upper storage before building
         * lower80-byte display records. Indices16000 remain untouched. */
        mov (36,a3),d0
        mov 124,d1
        mul d1,d0
        mov a3,a1
        add 128,a1
        mov a3,a0
        add 8064,a0
        call native_memcpy,[a2,a3],8
        mov (16,a3),d3
        clr d2
.Lrecord:
        cmp d3,d2
        bcc .Lready
        mov d2,d0
        asl 1,d0
        mov a3,a0
        add 16000,a0
        movhu (d0,a0),d0
        mov 124,d1
        mul d1,d0
        mov a3,a1
        add 8064,a1
        add d0,a1
        mov 80,d0
        mul d2,d0
        mov a3,a2
        add 1024,a2
        add d0,a2
        mov a2,a0
        mov 20,d1
        clr d0
1:      mov d0,(a0)
        inc4 a0
        sub 1,d1
        bne 1b
        mov 0x31444146,d0
        mov d0,(12,a2)
        mov (80,a1),d0
        mov d0,(56,a2)
        mov (88,a1),d0
        mov d0,(60,a2)
        mov 65,d0
        movbu d0,(16,a2)
        mov 58,d0
        movbu d0,(17,a2)
        mov 92,d0
        movbu d0,(18,a2)
        mov a2,a0
        add 19,a0
2:      movbu (a1),d0
        movbu d0,(a0)
        cmp 0,d0
        beq 3f
        inc a1
        inc a0
        bra 2b
3:      inc d2
        bra .Lrecord
.Lready:
        /* Original cleanup sees no held CPU1 locks. Native query already
         * closed its cursor; the owned lease remains under LDS1 ownership. */
        clr d0
        mov d0,(28,a3)
        mov d0,(76,a3)
        mov d3,(8,a3)
        mov 1,d0
        mov d0,(16,a3)
        mov 2,d0
        mov d0,(4,a3)
        mov 0x3152544c,d0
        mov d0,(a3)
        clr d0
        ret [d2,d3,a2,a3],20
.Lunsupported:
        mov -7,d0
        ret [d2,d3,a2,a3],20
.Lcancelled:
        mov -12,d0
        ret [d2,d3,a2,a3],20
lut_stock_list_release:
        mov (a0),d0
        cmp 0x3151534c,d0
        bne .Lreleased
        call stock_close,[d2,d3,a2,a3],20
        ret [d2,d3,a2,a3],20
.Lreleased:
        clr d0
        ret [d2,d3,a2,a3],20
lut_stock_list_file:
        mov d0,d2
        mov a0,a3
        mov a0,d0
        mov 320,d1
        call lut_ram_span,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lbad_file
        mov (a3),d0
        cmp 0x3153444c,d0
        bne .Lbad_file
        mov (4,a3),d0
        cmp 2,d0
        bne .Lbad_file
        mov (28,a3),d0
        cmp 0,d0
        bne .Lbad_file
        mov (20,a3),d0
        cmp 64,d0
        bhi .Lbad_file
        cmp d0,d2
        bcc .Lbad_file
        mov a3,a0
        add 32,a0
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lbad_file
        cmp 16448,d1
        bcs .Lbad_file
        add 32,d0
        mov (16,a3),a2
        cmp a2,d0
        bne .Lbad_file
        mov (a2),d0
        cmp 0x3152544c,d0
        bne .Lbad_file
        mov (8,a2),d1
        mov (20,a3),d0
        cmp d1,d0
        bne .Lbad_file
        mov (28,a2),d0
        cmp 0,d0
        bne .Lbad_file
        mov 80,d0
        mul d2,d0
        add a2,d0
        add 1024,d0
        mov d0,a0
        mov (12,a0),d1
        cmp 0x31444146,d1
        bne .Lbad_file
        clr d1
        ret [d2,d3,a2,a3],20
.Lbad_file:
        mov -1,d1
        clr d0
        ret [d2,d3,a2,a3],20
lut_stock_list_select:
        mov -18,d0
        ret [d2,d3,a2,a3],20
.Largs:
        mov -1,d0
.Lreturn:
        ret [d2,d3,a2,a3],20
lut_stock_list_code_end:

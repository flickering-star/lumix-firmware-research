/* Read-only FAT directory-entry decoder, NOT a sector reader or browser.
 * A0=80-byte aligned owned state, A1=aligned immutable32-byte FAT entry.
 * init/feed both direct CALL [d2,d3,a2,a3],20. Feed allocates20locals.
 * Feed:0ignored/pending,1candidate,2end,-1invalid,-2already ended.
 * State: pending0/1/2,checksum,LFNlen,matchMagic; displayRootPath[20],
 * aliasRootPath[20],size,cluster,attrs,verifiedLFN,entryCount,ended.
 * One LFN record suffices for Panasonic's FAT32 maximum8+.cube=13chars.
 * Invalid/multi-record/checksum-mismatched names never fall back to aliases.
 * Aliases come from the actual adjacent SFN, never guessed/renamed.
 */
        .text
        .am33_2
        .global lut_fat_init,lut_fat_feed,lut_fat_code_end,lut_fat_lfn_offsets
        .extern lut_sd_path_allowed
        .equ FAT_MATCH,0x31444146

lut_fat_init:
        cmp 0,a0
        beq .Linvalid_init
        mov a0,d0
        and 3,d0
        bne .Linvalid_init
        mov 20,d1
.Linit_loop:
        mov d0,(a0)
        inc4 a0
        sub 1,d1
        bne .Linit_loop
        ret [d2,d3,a2,a3],20
.Linvalid_init:
        mov -1,d0
        ret [d2,d3,a2,a3],20

lut_fat_feed:
        cmp 0,a0
        beq .Linvalid_feed
        mov a0,d0
        and 3,d0
        bne .Linvalid_feed
        cmp 0,a1
        beq .Linvalid_feed
        mov a1,d0
        and 3,d0
        bne .Linvalid_feed
        mov (76,a0),d0
        cmp 0,d0
        bne .Lalready_ended
        add -20,sp
        mov a0,a2
        mov a1,a3
        clr d0
        mov d0,(12,a2)
        .irp offset,56,60,64,68
        mov d0,(\offset,a2)
        .endr
        mov (72,a2),d0
        inc d0
        mov d0,(72,a2)
        movbu (a3),d0
        cmp 0,d0
        beq .Ldirectory_end
        cmp 229,d0
        beq .Ldeleted
        movbu (11,a3),d0
        cmp 15,d0
        beq .Llfn
        mov (a2),d0
        mov d0,(4,sp)
        clr d0
        mov d0,(a2)
        mov (4,sp),d0
        cmp 2,d0
        beq .Lignore
        movbu (11,a3),d0
        and 30,d0
        bne .Lignore
        mov (4,sp),d0
        cmp 0,d0
        beq .Lalias
        clr d2
        clr d3
.Lchecksum:
        mov d2,d0
        and 1,d0
        asl 7,d0
        lsr 1,d2
        or d0,d2
        movbu (d3,a3),d0
        add d0,d2
        and 255,d2
        inc d3
        cmp 11,d3
        blt .Lchecksum
        mov (4,a2),d0
        cmp d0,d2
        bne .Lignore

.Lalias:
        clr d0
        .irp offset,36,40,44,48,52
        mov d0,(\offset,a2)
        .endr
        mov 0x005c3a41,d0
        mov d0,(36,a2)
        mov a2,a0
        add 39,a0
        clr d2
        clr d3
        .macro safe_alias
        cmp 48,d0
        blt .Lignore
        cmp 57,d0
        ble .Lsafe\@
        cmp 65,d0
        blt .Lignore
        cmp 90,d0
        ble .Lsafe\@
        cmp 95,d0
        beq .Lsafe\@
        cmp 97,d0
        blt .Lignore
        cmp 122,d0
        ble .Lsafe\@
        cmp 126,d0
        bne .Lignore
.Lsafe\@:
        .endm
.Lstem:
        movbu (d2,a3),d0
        cmp 32,d0
        beq .Lstem_padding
        safe_alias
        movbu d0,(a0)
        inc a0
        inc d3
        inc d2
        cmp 8,d2
        blt .Lstem
        bra .Lextension
.Lstem_padding:
        inc d2
        cmp 8,d2
        bge .Lextension
        movbu (d2,a3),d0
        cmp 32,d0
        bne .Lignore
        bra .Lstem_padding
.Lextension:
        cmp 0,d3
        beq .Lignore
        mov 46,d0
        movbu d0,(a0)
        inc a0
        clr d3
.Lext_loop:
        movbu (d2,a3),d0
        cmp 32,d0
        beq .Lext_padding
        safe_alias
        movbu d0,(a0)
        inc a0
        inc d3
        inc d2
        cmp 11,d2
        blt .Lext_loop
        bra .Lalias_done
.Lext_padding:
        inc d2
        cmp 11,d2
        bge .Lalias_done
        movbu (d2,a3),d0
        cmp 32,d0
        bne .Lignore
        bra .Lext_padding
.Lalias_done:
        cmp 0,d3
        beq .Lignore
        mov (4,sp),d0
        cmp 0,d0
        bne .Lvalidate_logical
        .irp offset,0,4,8,12,16
        mov (36+\offset,a2),d0
        mov d0,(16+\offset,a2)
        .endr
        mov a2,a0
        add 19,a0
        movbu (12,a3),d2
        clr d3
.Lnt_case:
        movbu (a0),d0
        cmp 0,d0
        beq .Lvalidate_logical
        cmp 46,d0
        bne .Lnt_letter
        mov 1,d3
        bra .Lnt_next
.Lnt_letter:
        mov d2,d1
        cmp 0,d3
        beq .Lnt_stem
        and 16,d1
        bra .Lnt_has_flag
.Lnt_stem:
        and 8,d1
.Lnt_has_flag:
        cmp 0,d1
        beq .Lnt_next
        cmp 65,d0
        blt .Lnt_next
        cmp 90,d0
        bgt .Lnt_next
        or 32,d0
        movbu d0,(a0)
.Lnt_next:
        inc a0
        bra .Lnt_case
.Lvalidate_logical:
        mov a2,a0
        add 16,a0
        mov 1,d0
        call lut_sd_path_allowed,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lignore
        mov (28,a3),d2
        cmp 1,d2
        blt .Lignore
        cmp 0x800000,d2
        bgt .Lignore
        movhu (20,a3),d0
        asl 16,d0
        movhu (26,a3),d1
        or d1,d0
        and 0x0fffffff,d0
        cmp 2,d0
        blt .Lignore
        cmp 0x0ffffff6,d0
        bgt .Lignore
        mov d2,(56,a2)
        mov d0,(60,a2)
        movbu (11,a3),d0
        mov d0,(64,a2)
        mov (4,sp),d0
        mov d0,(68,a2)
        mov FAT_MATCH,d0
        mov d0,(12,a2)
        mov 1,d0
        ret [d2,d3,a2,a3],40

.Llfn:
        mov 2,d0
        mov d0,(a2)
        clr d0
        mov d0,(8,a2)
        movbu (a3),d0
        cmp 65,d0
        bne .Lignore
        movbu (12,a3),d0
        cmp 0,d0
        bne .Lignore
        movhu (26,a3),d0
        cmp 0,d0
        bne .Lignore
        clr d0
        .irp offset,16,20,24,28,32
        mov d0,(\offset,a2)
        .endr
        mov 0x005c3a41,d0
        mov d0,(16,a2)
        mov a2,a0
        add 19,a0
        clr d2
        clr d3
.Llfn_character:
        mov lut_fat_lfn_offsets,a1
        movbu (d2,a1),d0
        mov a3,a1
        add d0,a1
        movbu (a1),d0
        movbu (1,a1),d1
        asl 8,d1
        or d1,d0
        cmp 0,d3
        beq .Llfn_before_null
        cmp 65535,d0
        bne .Lignore
        bra .Llfn_next
.Llfn_before_null:
        cmp 0,d0
        bne .Llfn_ascii
        mov 1,d3
        bra .Llfn_next
.Llfn_ascii:
        cmp 127,d0
        bgt .Lignore
        movbu d0,(a0)
        inc a0
        mov (8,a2),d0
        inc d0
        mov d0,(8,a2)
.Llfn_next:
        inc d2
        cmp 13,d2
        blt .Llfn_character
        clr d0
        movbu d0,(a0)
        mov a2,a0
        add 16,a0
        mov 1,d0
        call lut_sd_path_allowed,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lignore
        movbu (13,a3),d0
        mov d0,(4,a2)
        mov 1,d0
        mov d0,(a2)
        bra .Lignore
.Ldirectory_end:
        mov 1,d0
        mov d0,(76,a2)
        clr d0
        mov d0,(a2)
        mov 2,d0
        ret [d2,d3,a2,a3],40
.Ldeleted:
        clr d0
        mov d0,(a2)
.Lignore:
        clr d0
        ret [d2,d3,a2,a3],40
.Lalready_ended:
        mov -2,d0
        ret [d2,d3,a2,a3],20
.Linvalid_feed:
        mov -1,d0
        ret [d2,d3,a2,a3],20
lut_fat_code_end:
        .balign 4
lut_fat_lfn_offsets:
        .byte 1,3,5,7,9,14,16,18,20,22,24,28,30

/* Private emulator edges only: three known filesystem semaphores and bounded
 * SD-sector reads. Original directory open/close/cluster code stays unchanged.
 * Never linked into a production camera image. State70030000, see driver.
 */
        .text
        .am33_2
        .global sector_fixture_wait,sector_fixture_signal,sector_fixture_read,sector_fixture_end
        .extern native_memcpy
        .extern virtual_sector_source

        .macro lock_slot bad
        mov 0x70030020,a2
        cmp 0x1007,d2
        beq .Lslot\@
        add 4,a2
        cmp 0x100b,d2
        beq .Lslot\@
        add 4,a2
        cmp 0x100d,d2
        bne .Lunknown\@
        bra .Lslot\@
.Lunknown\@:
        mov (0x7003002c),d0
        inc d0
        mov d0,(0x7003002c)
        mov -18,d0
        bra \bad
.Lslot\@:
        .endm

sector_fixture_wait:
        mov d0,d2
        mov (0x70030010),d1
        inc d1
        mov d1,(0x70030010)
        mov (0x70030000),d0
        cmp d2,d0
        bne .Lwait_normal
        mov (0x70030004),d0
        cmp d1,d0
        bne .Lwait_normal
        mov -18,d0
        ret [d2,d3,a2,a3],20
.Lwait_normal:
        lock_slot .Lwait_bad
        mov (a2),d0
        cmp 0,d0
        bne .Lwait_busy
        mov 1,d0
        mov d0,(a2)
        clr d0
        ret [d2,d3,a2,a3],20
.Lwait_busy:
        mov (0x7003002c),d0
        inc d0
        mov d0,(0x7003002c)
        mov -28,d0
.Lwait_bad:
        ret [d2,d3,a2,a3],20

sector_fixture_signal:
        mov d0,d2
        mov (0x70030014),d1
        inc d1
        mov d1,(0x70030014)
        mov (0x70030008),d0
        cmp d2,d0
        bne .Lsignal_normal
        mov (0x7003000c),d0
        cmp d1,d0
        bne .Lsignal_normal
        mov -43,d0
        ret [d2,d3,a2],16
.Lsignal_normal:
        lock_slot .Lsignal_bad
        mov (a2),d0
        cmp 1,d0
        bne .Lsignal_unowned
        clr d0
        mov d0,(a2)
        ret [d2,d3,a2],16
.Lsignal_unowned:
        mov (0x7003002c),d0
        inc d0
        mov d0,(0x7003002c)
        mov -43,d0
.Lsignal_bad:
        ret [d2,d3,a2],16

sector_fixture_read:
        mov a1,(4,sp)
        mov d1,d3
        mov d0,d2
        mov (0x70030018),d0
        inc d0
        mov d0,(0x70030018)
        mov (44,sp),d1
        mov d1,(0x70030040)
        mov a0,(0x70030044)
        mov d3,(0x70030054)
        mov (0x70030068),d0
        cmp 1024,d0
        bge .Lread_bad
        asl 2,d0
        mov 0x70031000,a1
        add d0,a1
        mov d1,(a1)
        mov (0x70030068),d0
        inc d0
        mov d0,(0x70030068)
        cmp 0,d2
        bne .Lread_bad
        mov (0x70030024),d0
        cmp 1,d0
        bne .Lread_lock_bad
        cmp 1,d3
        blt .Lread_bad
        cmp 64,d3
        bgt .Lread_bad
        movhu (48,sp),d0
        cmp 1,d0
        bne .Lread_bad
        movhu (56,sp),d0
        cmp 0,d0
        bne .Lread_bad
        mov (0x70030030),d0
        cmp d1,d0
        beq .Lread_error
        mov (0x70030060),d0
        cmp 0,d0
        beq .Lread_bounds
        mov (0x70030018),d2
        cmp d2,d0
        beq .Lread_error
.Lread_bounds:
        mov (0x70030038),d0
        cmp d0,d1
        bcs .Lread_error
        sub d0,d1
        mov (0x7003003c),d0
        cmp d0,d1
        bcc .Lread_error
        sub d1,d0
        cmp d0,d3
        bgt .Lread_error
        asl 9,d1
        mov virtual_sector_source,a1
        add d1,a1
        mov d3,d0
        asl 9,d0
        mov d0,(8,sp)
        call native_memcpy,[a2,a3],8
        mov (8,sp),d0
        mov (0x70030034),d1
        add d0,d1
        mov d1,(0x70030034)
        mov (0x70030018),d0
        mov (0x7003004c),d1
        cmp d1,d0
        bne .Lgeneration
        mov (0x70030050),a0
        cmp 0,a0
        beq .Lgeneration
        mov 1,d1
        mov d1,(a0)
.Lgeneration:
        mov (0x70030058),d1
        cmp d1,d0
        bne .Lread_ok
        mov (0x7003005c),a0
        cmp 0,a0
        beq .Lread_ok
        movhu (a0),d1
        inc d1
        movhu d1,(a0)
.Lread_ok:
        clr d0
        bra .Lread_status
.Lread_lock_bad:
        mov (0x7003002c),d0
        inc d0
        mov d0,(0x7003002c)
.Lread_bad:
        mov (0x7003001c),d0
        inc d0
        mov d0,(0x7003001c)
        mov 0xa301,d0
        bra .Lread_status
.Lread_error:
        mov 0xa40d,d0
.Lread_status:
        mov d0,(0x70030048)
        mov (4,sp),a1
        cmp 0,a1
        bne .Lresponse
        mov 0xb0f4df64,a1
.Lresponse:
        mov 0x1000,d1
        movhu d1,(a1)
        movhu d0,(2,a1)
        clr d1
        cmp 0,d0
        bne .Lresponse_count
        mov (8,sp),d1
.Lresponse_count:
        mov d1,(4,a1)
        mov (0x70030064),d1
        and 1,d1
        beq .Lresponse_type_done
        mov (0x7003006c),d1
        movhu d1,(a1)
.Lresponse_type_done:
        mov (0x70030064),d1
        and 2,d1
        beq .Lresponse_status_done
        mov (0x70030070),d1
        movhu d1,(2,a1)
.Lresponse_status_done:
        mov (0x70030064),d1
        and 4,d1
        beq .Lresponse_all_done
        mov (0x70030074),d1
        mov d1,(4,a1)
.Lresponse_all_done:
        ret [d2,d3,a2,a3],40
sector_fixture_end:

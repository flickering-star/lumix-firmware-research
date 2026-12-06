/* Emulator-only single-file SD boundary. Never linked into a camera image.
 * State at70030000: present,size,available,position,opens,reads,closes,
 * read_limit,override_count,close_status,size_calls,reserved,path,mode,
 * requested_count,closed_handle,size_handle,read_handle,reserved,reserved.
 */
        .text
        .am33_2
        .global fixture_open,fixture_size,fixture_read,fixture_close,fixture_end
        .extern native_memcpy
fixture_open:
        mov a0,(0x70030030)
        mov a1,(0x70030034)
        mov (0x70030010),d0
        inc d0
        mov d0,(0x70030010)
        mov (0x70030000),d0
        mov 0,a0
        cmp 0,d0
        beq .Lopen_return
        mov 0x70030100,a0
.Lopen_return:
        ret [d2,d3],32
fixture_size:
        mov a0,(0x70030040)
        mov (0x70030028),d0
        inc d0
        mov d0,(0x70030028)
        mov (0x70030004),d0
        ret [],8
fixture_read:
        mov d0,(0x70030038)
        mov a1,(0x70030044)
        mov (0x70030014),d1
        inc d1
        mov d1,(0x70030014)
        mov (0x70030020),d1
        cmp 0,d1
        beq .Lordinary_read
        mov d1,d0
        ret [a2],20
.Lordinary_read:
        mov (0x7003000c),a2
        mov (0x70030008),d1
        sub a2,d1
        cmp d0,d1
        bge .Lavailable
        mov d1,d0
.Lavailable:
        mov (0x7003001c),d1
        cmp 0,d1
        beq .Lcopy
        cmp d1,d0
        ble .Lcopy
        mov d1,d0
.Lcopy:
        mov d0,(4,sp)
        mov 0x72000000,a1
        add a2,a1
        call native_memcpy,[a2,a3],8
        mov (4,sp),d0
        add d0,a2
        mov a2,(0x7003000c)
        ret [a2],20
fixture_close:
        mov a0,(0x7003003c)
        mov (0x70030018),d0
        inc d0
        mov d0,(0x70030018)
        mov (0x70030024),d0
        ret [d2],8
fixture_end:

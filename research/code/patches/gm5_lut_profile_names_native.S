/* Original leaf text resolver ABI: []/0, A0=UTF16 pointer.
 * Custom7900..7909 captions use names owned by the permanent-in-session core,
 * never the temporary directory. A1 is caller scratch; D0 is preserved, as
 * are D2/D3/A2/A3/SP. Busy jobs and empty/unpublished cells keep generic names.
 * Strings are bounded mutable32-byte cell captions; full rendering/physical
 * font publication and preview/capture/persistence are separate work.
 */
        .text
        .am33_2
        .global lut_profile_text,lut_profile_text_end
        .extern previous_library_text
lut_profile_text:
        mov d0,d1
        exthu d1
        sub 7900,d1
        cmp 10,d1
        bcc .Lprevious
        mov d0,a1
        movhu (0x70a0dec0),d0
        lsr d1,d0
        btst 1,d0
        beq .Lfallback
        mov (0x70a0e9c0),a0
        cmp 0,a0
        beq .Lfallback
        mov a0,d0
        btst 3,d0
        bne .Lfallback
        cmp 0xb3400000,d0
        bcs .Lfallback
        cmp 0xb85ff640,d0
        bhi .Lfallback
        mov (a0),d0
        cmp 0x324c434c,d0
        bne .Lfallback
        mov (1796,a0),d0
        cmp 0,d0
        beq .Lname
        cmp 3,d0
        bne .Lfallback
.Lname:
        mov d1,d0
        asl 5,d0
        add 1440,d0
        add d0,a0
        movhu (a0),d0
        cmp 0,d0
        beq .Lfallback
        mov a1,d0
        asl2 d1
        retf [],0
.Lfallback:
        mov a1,d0
.Lprevious:
        jmp previous_library_text
lut_profile_text_end:

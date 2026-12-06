/* Cube byte validator. A2=owned Cube context,D3=current byte, CALL F0/20.
 * Return0append/handle ASCII,1skip UTF8 BOM,-3invalid byte sequence.
 * Header108=continuations,112=BOMphase,116/120=next continuation min/max.
 * UTF8 may occur in comments/title only; numeric/directive handlers remain ASCII.
 * First three BOM bytes may cross arbitrary feed calls; total byte count@8
 * already includes current byte. No I/O or global state.
 */
        .text
        .am33_2
        .global cube_utf8_byte,cube_utf8_code_end

cube_utf8_byte:
        mov (8,a2),d0
        cmp 1,d0
        bne .Lbom_phase
        cmp 0xef,d3
        bne .Lutf8
        mov 1,d0
        mov d0,(112,a2)
        ret [d2,d3,a2,a3],20
.Lbom_phase:
        mov (112,a2),d0
        cmp 0,d0
        beq .Lutf8
        cmp 1,d0
        bne .Lbom_last
        cmp 0xbb,d3
        bne .Lbad
        mov 2,d0
        mov d0,(112,a2)
        mov 1,d0
        ret [d2,d3,a2,a3],20
.Lbom_last:
        cmp 0xbf,d3
        bne .Lbad
        clr d0
        mov d0,(112,a2)
        mov 1,d0
        ret [d2,d3,a2,a3],20
.Lutf8:
        mov (108,a2),d0
        cmp 0,d0
        beq .Lstart
        mov (116,a2),d1
        cmp d1,d3
        bcs .Lbad
        mov (120,a2),d1
        cmp d1,d3
        bhi .Lbad
        sub 1,d0
        mov d0,(108,a2)
        mov 0x80,d0
        mov d0,(116,a2)
        mov 0xbf,d0
        mov d0,(120,a2)
        bra .Lok
.Lstart:
        cmp 0x80,d3
        bcs .Lok
        cmp 0xc2,d3
        bcs .Lbad
        cmp 0xf4,d3
        bhi .Lbad
        mov 0x80,d0
        mov d0,(116,a2)
        mov 0xbf,d0
        mov d0,(120,a2)
        mov 1,d0
        cmp 0xdf,d3
        bls .Lpending
        mov 2,d0
        cmp 0xef,d3
        bls .Lthree
        mov 3,d0
        cmp 0xf0,d3
        bne .Llast
        mov 0x90,d1
        mov d1,(116,a2)
        bra .Lpending
.Llast:
        cmp 0xf4,d3
        bne .Lpending
        mov 0x8f,d1
        mov d1,(120,a2)
        bra .Lpending
.Lthree:
        cmp 0xe0,d3
        bne .Lsurrogate
        mov 0xa0,d1
        mov d1,(116,a2)
        bra .Lpending
.Lsurrogate:
        cmp 0xed,d3
        bne .Lpending
        mov 0x9f,d1
        mov d1,(120,a2)
.Lpending:
        mov d0,(108,a2)
.Lok:
        clr d0
        ret [d2,d3,a2,a3],20
.Lbad:
        mov -3,d0
        ret [d2,d3,a2,a3],20
cube_utf8_code_end:

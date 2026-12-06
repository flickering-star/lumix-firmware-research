/* The original image renderer guesses100/300 from target width alone.
 * A cropped65:24 input needs its actual ratio. The downstream ratio API
 * already accepts full picture IDs and the existing0510 decoder returns
 * 4160/1536. Carry that valid ID through both native ratio consumers,
 * preserving their existing object construction and horizontal-zoom code.
 * Every other source replays the original prefix and retains its mode.
 */
        .text
        .am33_2
        .global xpan_live_source_aspect,xpan_live_source_aspect_end
        .extern classify,source_aspect_resume
xpan_live_source_aspect:
        add -32,sp
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov a0,(12,sp)
        mov a1,(16,sp)
        mov psw,d0
        mov d0,(20,sp)
        mov mdr,d0
        mov d0,(24,sp)
        mov (68,sp),a0
        mov (24,a0),d0
        mov (28,a0),d1
        call classify,[d2,d3,a2,a3],24
        cmp 0x0500,d0
        bne .Lrestore
        mov 0x0510,d3
.Lrestore:
        mov (20,sp),d0
        mov d0,psw
        mov (24,sp),d0
        mov d0,mdr
        mov (4,sp),d0
        mov (8,sp),d1
        mov (12,sp),a0
        mov (16,sp),a1
        add 32,sp
        mov (36,sp),a0
        mov sp,a1
        add 24,a0
        jmp source_aspect_resume
xpan_live_source_aspect_end:

/* GM1's original renderer keeps its aspect guess in D2, not GM5's D3.
 * The source is the native GM1 camera record: capture ID at +100, with no
 * GM5 logical-ratio pair at +100/+104. Keep every pixel/buffer field intact. */
.text
.am33_2
.global gm1_xpan_renderer,gm1_xpan_renderer_end
.extern classify,source_aspect_resume

gm1_xpan_renderer:
add -32,sp
mov d0,(4,sp)
mov d1,(8,sp)
mov a0,(12,sp)
mov a1,(16,sp)
mov psw,d0
mov d0,(20,sp)
mov mdr,d0
mov d0,(24,sp)
mov (0x700fcec8),d0
cmp 2,d0
beq .Lrestore
movbu (0x70102b28),d0
cmp 1,d0
beq .Lrestore
movbu (0x70102bb0),d0
cmp 2,d0
beq .Lrestore
movbu (0x7010128d),d0
cmp 0,d0
bne .Lrestore
mov (68,sp),a0
mov (24,a0),d0
mov (28,a0),d1
call classify,[d2,d3,a2,a3],24
cmp 0x0500,d0
beq .Lwide
mov (68,sp),a0
movhu (100,a0),d0
and 0x0f00,d0
cmp 0x0500,d0
beq .Lwide
cmp 0x0100,d0
bne .Lrestore
movhu (0x7010122e),d0
cmp 0x0500,d0
bne .Lrestore
/* Only upgrade legacy 4:3 frames (3*w == 4*h); never squeeze 16:9 video. */
mov (24,a0),d0
cmp 0,d0
beq .Lrestore
mov (28,a0),d1
cmp 0,d1
beq .Lrestore
mov d0,a1
add d0,d0
add a1,d0
asl2 d1
cmp d0,d1
bne .Lrestore
.Lwide:
mov 0x0510,d2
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
gm1_xpan_renderer_end:

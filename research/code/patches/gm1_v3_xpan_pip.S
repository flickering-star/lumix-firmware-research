/* GM1 classifier ABI: A1 points to notification+12; A0 is scratch.
 * Camera event 1f006 carries its immutable frame at notification+8.
 * Only kind2 inset frames with a 65:24 capture ID use the owned chain.
 * Existing still Grain routes remain the fallback for both DATA entries. */
.text
.am33_2
.global gm1_pip_classify,gm1_pip_dispatch,gm1_pip_ratio_index
.extern native_frame_classify,native_event_unhandled,owned_frame_accept
.extern native_ratio_index

.macro restore_classify
mov (16,sp),d1
mov d1,psw
mov (4,sp),d1
mov (8,sp),a0
mov (12,sp),a1
add 20,sp
.endm

.macro qualify_frame bad
cmp 0,a0
beq \bad
movbu (0x70102b28),d0
cmp 1,d0
beq \bad
movbu (0x70102bb0),d0
cmp 2,d0
beq \bad
movbu (0x7010128d),d0
cmp 0,d0
bne \bad
mov (128,a0),d0
cmp 2,d0
bne \bad
movhu (100,a0),d0
and 0x0f00,d0
cmp 0x0500,d0
bne \bad
.endm

gm1_pip_classify:
add -20,sp
mov d1,(4,sp)
mov a0,(8,sp)
mov a1,(12,sp)
mov psw,d1
mov d1,(16,sp)
mov (-4,a1),a0
qualify_frame .Lclassify_native
restore_classify
mov 0x020d,d0
retf [d2],4
.Lclassify_native:
restore_classify
jmp native_frame_classify

gm1_pip_dispatch:
mov (4,a3),d0
cmp 0x1f006,d0
bne .Ldispatch_native
mov (8,a3),a0
qualify_frame .Ldispatch_native
mov a3,a0
call owned_frame_accept,[d2,d3,a2,a3],24
mov 1,d0
ret [d2,a2,a3],20
.Ldispatch_native:
jmp native_event_unhandled

/* The GM1 native mapper consumes a table index, rather than the pair of
 * dimensions used by GM5. Preserve its original arithmetic and table rows;
 * only the exact fifth ratio gains index4 in the private copy. */
gm1_pip_ratio_index:
mov (a0),d0
cmp 1,d0
bcs .Lratio_native
cmp 65535,d0
bhi .Lratio_native
mov (4,a0),d1
cmp 1,d1
bcs .Lratio_native
cmp 65535,d1
bhi .Lratio_native
udfu01 24,d0
udfu01 65,d1
cmp d0,d1
bne .Lratio_native
mov 4,d0
ret [d2,d3],8
.Lratio_native:
jmp native_ratio_index

/* Experimental EIR connection to the original dynamic YCbCr table path.
 * Decode/encode curves are explicit build inputs. Their agreement with the
 * physical GM5 transfer function is NOT established by synthetic fixtures.
 * No firmware package may be called color-validated on that basis.
 */
        .text
        .am33_2
        .global eir_lut_generate
        .global eir_lut_select
        .global eir_lut_load
        .global eir_lut_code_end
        .extern eir_lut_decode
        .extern eir_lut_encode
        .extern eir_lut_grid
        .extern eir_lut_banks
        .extern eir_pixel
        .extern eir_calibration_validate
        .extern gm5_ycbcr_to_rgb
        .extern gm5_table_select_continue
        .extern gm5_table_load_continue

/* A0=2188-byte payload, A1=tagged calibration12, D0=decode256H,
 * D1=encode4096B. CALL [d2,d3,a2,a3],20. D0=0/-1.
 * A single stack copy of the calibration drives every generated node.
 * The only unmodified payload byte is bank0's alignment byte at+125.
 */
eir_lut_generate:
        add -80,sp
        mov a0,(4,sp)
        mov d0,(8,sp)
        mov d1,(12,sp)
        mov (a1),d0
        mov d0,(32,sp)
        mov (4,a1),d0
        mov d0,(36,sp)
        mov (8,a1),d0
        mov d0,(40,sp)
        mov sp,a0
        add 32,a0
        call eir_calibration_validate,[],4
        cmp 0,d0
        bne .Lgenerate_invalid
        mov eir_lut_grid,d0
        mov d0,(16,sp)
        clr d3
.Lbank:
        mov d3,d0
        mov 6,d1
        mul d1,d0
        mov eir_lut_banks,a0
        add d0,a0
        movhu (a0),d2
        mov (4,sp),a2
        mov a2,a3
        movhu (2,a0),d0
        add d0,a2
        movhu (4,a0),d0
        add d0,a3
.Lnode:
        mov (16,sp),a0
        mov sp,a1
        add 60,a1
        call gm5_ycbcr_to_rgb,[d2,d3,a2],12
        mov (8,sp),a0
        movbu (60,sp),d0
        add d0,d0
        movhu (d0,a0),d0
        movhu d0,(44,sp)
        movbu (61,sp),d0
        add d0,d0
        movhu (d0,a0),d0
        movhu d0,(46,sp)
        movbu (62,sp),d0
        add d0,d0
        movhu (d0,a0),d0
        movhu d0,(48,sp)
        mov sp,d0
        add 32,d0
        mov sp,a0
        add 44,a0
        mov sp,a1
        add 52,a1
        call eir_pixel,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lgenerate_invalid
        mov (12,sp),a0
        movhu (52,sp),d0
        movbu (d0,a0),d0
        movbu d0,(64,sp)
        movhu (54,sp),d0
        movbu (d0,a0),d0
        movbu d0,(65,sp)
        movhu (56,sp),d0
        movbu (d0,a0),d0
        movbu d0,(66,sp)
        mov sp,a0
        add 64,a0
        mov sp,a1
        add 68,a1
        call eir_lut_rgb_to_ycbcr,[d2,d3,a2,a3],20
        movbu (68,sp),d0
        lsr 2,d0
        movbu d0,(a2)
        movbu (69,sp),d0
        lsr 2,d0
        movbu (70,sp),d1
        lsr 2,d1
        asl 6,d1
        or d1,d0
        movhu d0,(a3)
        inc a2
        add 2,a3
        mov (16,sp),d0
        add 3,d0
        mov d0,(16,sp)
        sub 1,d2
        bne .Lnode
        inc d3
        cmp 8,d3
        blt .Lbank
        clr d0
        ret [d2,d3,a2,a3],100
.Lgenerate_invalid:
        mov -1,d0
        ret [d2,d3,a2,a3],100

/* Chosen Q10 full-range forward conversion. This is added code, not a
 * recovered Panasonic RGB->YCbCr routine. Round, then clip each output.
 * A0=RGB8, A1=YCbCr8 (biased128). CALL F0/20.
 */
eir_lut_rgb_to_ycbcr:
        movbu (a0),d2
        movbu (1,a0),d3
        movbu (2,a0),a2
        mov d2,d0
        mov 306,d1
        mul d1,d0
        mov d0,a0
        mov d3,d0
        mov 601,d1
        mul d1,d0
        add d0,a0
        mov a2,d0
        mov 117,d1
        mul d1,d0
        add a0,d0
        add 512,d0
        asr 10,d0
        movbu d0,(a1)
        mov d2,d0
        mov -173,d1
        mul d1,d0
        mov d0,a0
        mov d3,d0
        mov -339,d1
        mul d1,d0
        add d0,a0
        mov a2,d0
        asl 9,d0
        add a0,d0
        add 131584,d0
        asr 10,d0
        cmp 255,d0
        ble .Lcb_store
        mov 255,d0
.Lcb_store:
        movbu d0,(1,a1)
        mov d2,d0
        asl 9,d0
        mov d0,a0
        mov d3,d0
        mov -429,d1
        mul d1,d0
        add d0,a0
        mov a2,d0
        mov -83,d1
        mul d1,d0
        add a0,d0
        add 131584,d0
        asr 10,d0
        cmp 255,d0
        ble .Lcr_store
        mov 255,d0
.Lcr_store:
        movbu d0,(2,a1)
        ret [d2,d3,a2,a3],20

/* Replaces6whole bytes at the shared table selector entry. Ordinary and
 * invalid-tag styles replay those instructions and retain their native path.
 * Valid EIR builds a dynamic payload, chooses slot from native packed type,
 * and marks its payload for unconditional reload at the original loader.
 */
eir_lut_select:
        movbu (12,a0),d0
        cmp 7,d0
        bne .Lselect_replay
        add -8,sp
        mov a0,(4,sp)
        mov 0x7bfb263c,a0
        call eir_calibration_validate,[],4
        cmp 0,d0
        bne .Lselect_invalid
        mov (4,sp),a2
        add 8,sp
        mov (a2),a3
        mov a3,a0
        add 0x958,a0
        mov 0x7bfb263c,a1
        mov eir_lut_decode,d0
        mov eir_lut_encode,d1
        call eir_lut_generate,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lselect_restore_source
        movbu (4,a2),d0
        cmp 0,d0
        beq .Lselect_slot
        mov 1,d0
.Lselect_slot:
        mov d0,(0x94c,a3)
        clr d1
        mov 5,d0
        movbu d0,(0x950,a3)
        movhu d1,(0x952,a3)
        mov 7,d0
        mov d0,(0x954,a3)
        mov 0x00524945,d0
        mov d0,(0x11e4,a3)
        mov 0xe1c10000,d0
        mov d0,(0x11e8,a3)
        ret [d2,d3,a2,a3],20
.Lselect_restore_source:
        mov a2,a0
        bra .Lselect_replay
.Lselect_invalid:
        mov (4,sp),a0
        add 8,sp
.Lselect_replay:
        movbu (4,a0),d0
        mov a0,d2
        mov (a0),d1
        jmp gm5_table_select_continue

/* Loading may be deferred after construction. Invalidate here, immediately
 * before the original loader's cache check, so separately queued EIR records
 * with different calibration payloads cannot reuse one another's cache hit.
 * The original constructor and ordinary/dynamic non-EIR records retain their
 * existing cache policy. Entry convention is the original F0/164 frame.
 */
eir_lut_load:
        mov (12,a0),d0
        cmp 7,d0
        bne .Lload_replay
        mov (0x89c,a0),d0
        cmp 0x00524945,d0
        bne .Lload_replay
        mov (0x8a0,a0),d0
        cmp 0xe1c10000,d0
        bne .Lload_replay
        mov (4,a0),d0
        cmp 1,d0
        beq .Lload_slot
        clr d0
.Lload_slot:
        asl2 d0
        mov d0,a1
        add 0x70a93fcc,a1
        clr d0
        mov d0,(a1)
.Lload_replay:
        mov a0,(8,sp)
        mov (8,sp),a1
        mov a0,a2
        jmp gm5_table_load_continue
eir_lut_code_end:

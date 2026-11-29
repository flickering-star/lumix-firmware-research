/* GM1 native-owned controller and13 request slots. All APIs CALL F0/20.
 * UI336+332 owns a persistent128B kernel-heap controller. It owns a3072B
 * native session lease at+32. No fixed RAM hole, boot or card hook.
 * CTRL0GMC1,4self,8size128,12phase0idle/1open/2ready/4close,
 * 16rawSession,20inflight,24tokenCounter,28producerBanks,
 * 32..63sessionLIL1,64initializedJobs,68activeSlot,72cellGeneration,
 * 76sourceGate,80..127reserved. Counter24/72 survive Close/reopen.
 * Session0..31guard,32header,96..1759thirteen128B slots,1760guard,
 * 1792..2431reserved ten64B cells; native3072-lease touch at2560 is reserved.
 * Slot0..95ownedjob,96state0free/1claimed/2queued/3active/4finishing,
 * 100token,104mode,108index,112capturedStyle,116tick,120error,124reserved.
 * Open/Close serialized normal-worker APIs. Claim/Publish/Finish allocate0.
 * Claim reads selected style/per-cell tick atomically; caller must capture
 * the actual source before Publish for a LUT. No producer hooks yet.
 */
        .text
        .am33_2
        .global lut_gm1_control_owner,lut_gm1_control_get,lut_gm1_control_ensure
        .global lut_gm1_control_open,lut_gm1_control_close
        .global lut_gm1_request_claim,lut_gm1_request_publish,lut_gm1_request_finish
        .global lut_gm1_request_pool_end
        .extern lut_gm1_ui_rows,native_context,native_cpu_lock,native_cpu_unlock,native_heap_allocate
        .extern lut_image_lease_open,lut_image_lease_close,lut_image_view
        .extern lut_gm1_job_open,lut_gm1_job_close,lut_gm1_job_retire,native_ui_style
        .equ UI_WORD,0x708f47a4
        .equ HEAP_START,0x7078947c
        .equ HEAP_END,0x708e187c
        .equ CTRL_MAGIC,0x31434d47
        .equ POOL_MAGIC,0x31504647
        .equ GUARD,0x31504747

/* Nonallocating provider used by the retained-memory getter. */
lut_gm1_control_owner:
        call lut_gm1_control_get,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lowner_return
        add 32,d0
.Lowner_return:
        ret [d2,d3,a2,a3],20

/* ->D0valid controller/0,D1valid UI owner/0. No lock/call/allocation. */
lut_gm1_control_get:
        mov (0x8050),d0
        cmp 0,d0
        bne .Lget_bad_ui
        mov (UI_WORD),a3
        mov a3,d0
        and 3,d0
        bne .Lget_bad_ui
        mov a3,d0
        cmp HEAP_START+20,d0
        bcs .Lget_bad_ui
        cmp HEAP_END-336,d0
        bhi .Lget_bad_ui
        mov (-4,a3),d0
        cmp 356,d0
        bne .Lget_bad_ui
        mov (-12,a3),d0
        mov (-8,a3),d1
        or d1,d0
        bne .Lget_bad_ui
        mov (a3),d0
        cmp 0x3149544c,d0
        bne .Lget_bad_ui
        mov (4,a3),d0
        cmp a3,d0
        bne .Lget_bad_ui
        mov (8,a3),d0
        cmp 336,d0
        bne .Lget_bad_ui
        mov (12,a3),d0
        cmp 288,d0
        bne .Lget_bad_ui
        mov (332,a3),a2
        mov a2,d0
        and 3,d0
        bne .Lget_bad_ctrl
        mov a2,d0
        cmp HEAP_START+20,d0
        bcs .Lget_bad_ctrl
        cmp HEAP_END-128,d0
        bhi .Lget_bad_ctrl
        mov (-4,a2),d0
        cmp 148,d0
        bne .Lget_bad_ctrl
        mov (-12,a2),d0
        mov (-8,a2),d1
        or d1,d0
        bne .Lget_bad_ctrl
        mov (a2),d0
        cmp CTRL_MAGIC,d0
        bne .Lget_bad_ctrl
        mov (4,a2),d0
        cmp a2,d0
        bne .Lget_bad_ctrl
        mov (8,a2),d0
        cmp 128,d0
        bne .Lget_bad_ctrl
        mov a3,d1
        mov a2,d0
        ret [d2,d3,a2,a3],20
.Lget_bad_ctrl:
        mov a3,d1
        clr d0
        ret [d2,d3,a2,a3],20
.Lget_bad_ui:
        clr d0
        clr d1
        ret [d2,d3,a2,a3],20

/* Explicit UI work may create the small metadata owner once. */
lut_gm1_control_ensure:
        mov (0x8050),d0
        cmp 0,d0
        bne .Lensure_zero
        mov (0x708e91b0),d0
        cmp HEAP_START,d0
        bne .Lensure_zero
        mov (0x93f00030),d0
        cmp 0x7be2ce04,d0
        bne .Lensure_zero
        call native_context,[],0
        extbu d0
        cmp 0,d0
        bne .Lensure_zero
        mov 0x708f4768,a0
        call lut_gm1_ui_rows,[d2,d3,a2,a3],20
        call lut_gm1_control_get,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lensure_return
        cmp 0,d1
        beq .Lensure_zero
        mov d1,a3
        mov (332,a3),d0
        cmp 0,d0
        bne .Lensure_zero
        add -12,sp
        mov sp,a0
        inc4 a0
        call native_cpu_lock,[],0
        mov (332,a3),d0
        cmp 0,d0
        bne .Lensure_unlock
        mov 128,d0
        call native_heap_allocate,[d2,d3,a2,a3],16
        cmp 0,a0
        beq .Lensure_unlock
        mov a0,a2
        mov 32,d1
        clr d0
.Lcontrol_zero:
        mov d0,(a0)
        inc4 a0
        sub 1,d1
        bne .Lcontrol_zero
        mov a2,(4,a2)
        mov 128,d0
        mov d0,(8,a2)
        mov CTRL_MAGIC,d0
        mov d0,(a2)
        mov a2,(332,a3)
.Lensure_unlock:
        mov (4,sp),d0
        call native_cpu_unlock,[],0
        add 12,sp
        call lut_gm1_control_get,[d2,d3,a2,a3],20
.Lensure_return:
        ret [d2,d3,a2,a3],20
.Lensure_zero:
        clr d0
        clr d1
        ret [d2,d3,a2,a3],20

/* Validate that caller A0 is the currently published native owner. */
.Lcheck:
        mov a0,a3
        call lut_gm1_control_get,[d2,d3,a2,a3],20
        mov a3,d1
        cmp d1,d0
        bne .Lbad_leaf
        cmp 0,d0
        beq .Lbad_leaf
        clr d0
        ret [d2,d3,a2,a3],20
.Lbad_leaf:
        mov -18,d0
        ret [d2,d3,a2,a3],20
.Lworker:
        mov (0x8050),d0
        cmp 0,d0
        bne .Lbad_leaf
        mov (0x93f00030),d0
        cmp 0x7be2ce04,d0
        bne .Lbad_leaf
        call native_context,[],0
        extbu d0
        cmp 0,d0
        bne .Lbad_leaf
        ret [d2,d3,a2,a3],20

lut_gm1_control_open:
        add -8,sp
        call lut_gm1_control_ensure,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lopen_missing
        mov d0,a3
        mov (12,a3),d0
        cmp 2,d0
        beq .Lopen_ok
        cmp 0,d0
        bne .Lopen_busy
        mov 1,d0
        mov d0,(12,a3)
        mov a3,a0
        add 32,a0
        mov 3072,d0
        call lut_image_lease_open,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lopen_cleanup
        mov a3,a0
        add 32,a0
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lopen_invalid
        cmp 3072,d1
        bne .Lopen_invalid
        mov d0,a2
        mov d0,(16,a3)
        mov a2,a0
        mov 768,d1
        clr d0
.Lpool_zero:
        mov d0,(a0)
        inc4 a0
        sub 1,d1
        bne .Lpool_zero
        .irp offset,0,4,8,12,16,20,24,28,1760,1764,1768,1772,1776,1780,1784,1788
        mov GUARD,d0
        mov d0,(\offset,a2)
        .endr
        mov POOL_MAGIC,d0
        mov d0,(32,a2)
        mov a3,(36,a2)
        mov 3072,d0
        mov d0,(40,a2)
        mov 13,d0
        mov d0,(44,a2)
        clr d2
.Lopen_job:
        mov d2,d0
        asl 7,d0
        mov a2,a0
        add 96,a0
        add d0,a0
        mov d2,d1
        clr d0
        cmp 3,d2
        bcs .Lslot_identity
        sub 3,d1
        mov 1,d0
.Lslot_identity:
        mov d0,(104,a0)
        mov d1,(108,a0)
        call lut_gm1_job_open,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lopen_cleanup
        inc d2
        mov d2,(64,a3)
        cmp 13,d2
        bcs .Lopen_job
        mov 2,d0
        mov d0,(12,a3)
.Lopen_ok:
        mov a3,d1
        clr d0
        ret [d2,d3,a2,a3],28
.Lopen_invalid:
        mov -18,d0
.Lopen_cleanup:
        mov d0,(4,sp)
        mov a3,a0
        call lut_gm1_control_close,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lopen_return
        mov (4,sp),d0
.Lopen_return:
        clr d1
        ret [d2,d3,a2,a3],28
.Lopen_busy:
        mov -2,d0
        bra .Lopen_return
.Lopen_missing:
        mov -3,d0
        bra .Lopen_return

lut_gm1_control_close:
        mov a0,a3
        call .Lworker,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lclose_return
        mov a3,a0
        call .Lcheck,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lclose_return
        mov psw,d3
        and 63487,psw
        mov (20,a3),d0
        mov (28,a3),d1
        or d1,d0
        mov (68,a3),d1
        or d1,d0
        mov (76,a3),d1
        or d1,d0
        cmp 0,d0
        bne .Lclose_busy_masked
        mov (12,a3),d0
        cmp 0,d0
        beq .Lclose_idle_masked
        cmp 4,d0
        bhi .Lclose_invalid_masked
        mov 4,d0
        mov d0,(12,a3)
        mov d3,psw
        mov (64,a3),d0
        cmp 13,d0
        bhi .Lclose_invalid
        cmp 0,d0
        beq .Lclose_session
        mov a3,a0
        add 32,a0
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lclose_invalid
        mov d0,a2
        mov (16,a3),d1
        cmp d1,d0
        bne .Lclose_invalid
.Lclose_job:
        mov (64,a3),d0
        sub 1,d0
        mov d0,d2
        asl 7,d0
        mov a2,a0
        add 96,a0
        add d0,a0
        call lut_gm1_job_close,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lclose_return
        mov d2,(64,a3)
        cmp 0,d2
        bne .Lclose_job
.Lclose_session:
        mov (16,a3),d0
        cmp 0,d0
        beq .Lclose_owner
        mov d0,a2
        clr d2
.Lclose_cell:
        mov d2,d0
        asl 6,d0
        mov a2,a0
        add 1792,a0
        add d0,a0
        mov (a0),d0
        cmp 0,d0
        beq .Lnext_cell
        call lut_image_lease_close,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lclose_return
.Lnext_cell:
        inc d2
        cmp 10,d2
        bcs .Lclose_cell
.Lclose_owner:
        mov (32,a3),d0
        cmp 0,d0
        beq .Lclose_reset
        mov a3,a0
        add 32,a0
        call lut_image_lease_close,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lclose_return
.Lclose_reset:
        mov (24,a3),d2
        mov (72,a3),d3
        mov a3,a0
        add 12,a0
        mov 29,d1
        clr d0
.Lclose_zero:
        mov d0,(a0)
        inc4 a0
        sub 1,d1
        bne .Lclose_zero
        mov d2,(24,a3)
        mov d3,(72,a3)
        mov (UI_WORD),a0
        movhu d0,(304,a0)
        movbu (0x70101252),d0
        cmp 7,d0
        bcs .Lclose_ok
        cmp 16,d0
        bhi .Lclose_ok
        clr d0
        call native_ui_style,[d2,d3],12
.Lclose_ok:
        clr d0
.Lclose_return:
        ret [d2,d3,a2,a3],20
.Lclose_idle_masked:
        mov d3,psw
        clr d0
        ret [d2,d3,a2,a3],20
.Lclose_busy_masked:
        mov d3,psw
        mov -2,d0
        ret [d2,d3,a2,a3],20
.Lclose_invalid_masked:
        mov d3,psw
.Lclose_invalid:
        mov -18,d0
        ret [d2,d3,a2,a3],20

/* A0controller ->D0raw session/0. Pure ownership/header validation. */
.Lready:
        mov a0,a3
        call .Lcheck,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lready_bad
        mov (12,a3),d0
        cmp 2,d0
        bne .Lready_bad
        mov (64,a3),d0
        cmp 13,d0
        bne .Lready_bad
        mov (56,a3),d0
        cmp 3072,d0
        bne .Lready_bad
        mov a3,a0
        add 32,a0
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lready_bad
        mov (16,a3),d1
        cmp d1,d0
        bne .Lready_bad
        mov d0,a0
        mov (32,a0),d0
        cmp POOL_MAGIC,d0
        bne .Lready_bad
        mov (36,a0),d0
        cmp a3,d0
        bne .Lready_bad
        mov a0,d0
        ret [d2,d3,a2,a3],20
.Lready_bad:
        clr d0
        ret [d2,d3,a2,a3],20

/* A0CTRL,D0mode,D1index ->0/slot or error/0. */
lut_gm1_request_claim:
        add -16,sp
        mov a0,a3
        mov d0,(4,sp)
        mov d1,(8,sp)
        cmp 1,d0
        bhi .Lclaim_args
        cmp 0,d0
        bne .Lclaim_capture
        cmp 3,d1
        bcc .Lclaim_args
        bra .Lclaim_index
.Lclaim_capture:
        cmp 10,d1
        bcc .Lclaim_args
        add 3,d1
.Lclaim_index:
        mov d1,d2
        call .Lready,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lclaim_invalid
        mov d0,a2
        mov d2,d0
        asl 7,d0
        mov a2,a0
        add 96,a0
        add d0,a0
        mov a0,(12,sp)
        mov psw,d3
        and 63487,psw
        mov (12,a3),d0
        cmp 2,d0
        bne .Lclaim_busy_masked
        mov (16,a3),d0
        cmp a2,d0
        bne .Lclaim_busy_masked
        mov (20,a3),d0
        cmp 13,d0
        bcc .Lclaim_busy_masked
        mov (96,a0),d0
        cmp 0,d0
        bne .Lclaim_busy_masked
        mov (68,a0),d0
        cmp 1,d0
        bne .Lclaim_busy_masked
        mov (24,a3),d0
        cmp -1,d0
        beq .Lclaim_token_masked
        inc d0
        mov d0,(24,a3)
        mov d0,(100,a0)
        mov 1,d0
        mov d0,(96,a0)
        mov (20,a3),d0
        inc d0
        mov d0,(20,a3)
        movbu (0x70101252),d0
        cmp 16,d0
        bls .Lclaim_style
        clr d0
.Lclaim_style:
        mov d0,(112,a0)
        clr d1
        mov d1,(116,a0)
        cmp 7,d0
        bcs .Lclaim_success
        sub 7,d0
        mov (UI_WORD),a1
        movhu (304,a1),d1
        lsr d0,d1
        and 1,d1
        beq .Lclaim_stock
        add d0,a1
        movbu (308,a1),d0
        cmp 10,d0
        bhi .Lclaim_stock
        mov d0,(116,a0)
        bra .Lclaim_success
.Lclaim_stock:
        clr d0
        mov d0,(112,a0)
.Lclaim_success:
        mov (12,sp),d1
        mov d3,psw
        clr d0
        ret [d2,d3,a2,a3],36
.Lclaim_token_masked:
        mov d3,psw
        mov -17,d0
        bra .Lclaim_return
.Lclaim_busy_masked:
        mov d3,psw
        mov -2,d0
        bra .Lclaim_return
.Lclaim_invalid:
        mov -18,d0
        bra .Lclaim_return
.Lclaim_args:
        mov -1,d0
.Lclaim_return:
        clr d1
        ret [d2,d3,a2,a3],36

/* A3CTRL,A1slot ->D0raw session/0; validates exact slot membership. */
.Lmember:
        mov a1,d2
        mov a3,a0
        call .Lready,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lmember_bad
        mov d2,d1
        sub d0,d1
        sub 96,d1
        bcs .Lmember_bad
        cmp 1664,d1
        bcc .Lmember_bad
        and 127,d1
        bne .Lmember_bad
        ret [d2,d3,a2,a3],20
.Lmember_bad:
        clr d0
        ret [d2,d3,a2,a3],20

/* A0CTRL,A1slot,D0token: publish only a complete captured LUT or stock job. */
lut_gm1_request_publish:
        add -12,sp
        mov a0,a3
        mov a1,(4,sp)
        mov d0,(8,sp)
        call .Lmember,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lpublish_bad
        mov d0,d2
        mov (4,sp),a2
        mov psw,d3
        and 63487,psw
        mov (12,a3),d0
        cmp 2,d0
        bne .Lpublish_invalid_masked
        mov (16,a3),d0
        cmp d2,d0
        bne .Lpublish_invalid_masked
        mov (96,a2),d0
        cmp 1,d0
        bne .Lpublish_stale
        mov (8,sp),d0
        cmp 0,d0
        beq .Lpublish_stale
        mov (100,a2),d1
        cmp d1,d0
        bne .Lpublish_stale
        mov (112,a2),d0
        cmp 7,d0
        bcs .Lpublish_stock
        cmp 16,d0
        bhi .Lpublish_invalid_masked
        mov (68,a2),d1
        cmp 2,d1
        bne .Lpublish_invalid_masked
        sub 7,d0
        mov (72,a2),d1
        cmp d1,d0
        bne .Lpublish_invalid_masked
        mov (76,a2),d0
        mov (116,a2),d1
        cmp d1,d0
        bne .Lpublish_invalid_masked
        mov (92,a2),d0
        mov (100,a2),d1
        cmp d1,d0
        bne .Lpublish_invalid_masked
        bra .Lpublish_ready
.Lpublish_stock:
        mov (68,a2),d0
        cmp 1,d0
        bne .Lpublish_invalid_masked
.Lpublish_ready:
        mov 2,d0
        mov d0,(96,a2)
        mov d3,psw
        clr d0
        ret [d2,d3,a2,a3],32
.Lpublish_stale:
        mov d3,psw
        mov -11,d0
        ret [d2,d3,a2,a3],32
.Lpublish_invalid_masked:
        mov d3,psw
.Lpublish_bad:
        mov -18,d0
        ret [d2,d3,a2,a3],32

/* A0CTRL,A1slot,D0token. Actual handler last-use/cancel must own retirement. */
lut_gm1_request_finish:
        add -16,sp
        mov a0,a3
        mov a1,(4,sp)
        mov d0,(8,sp)
        call .Lmember,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lfinish_bad
        mov d0,d2
        mov (4,sp),a2
        mov psw,d3
        and 63487,psw
        mov (12,a3),d0
        cmp 2,d0
        bne .Lfinish_invalid_masked
        mov (16,a3),d0
        cmp d2,d0
        bne .Lfinish_invalid_masked
        mov (96,a2),d0
        cmp 1,d0
        bcs .Lfinish_stale
        cmp 3,d0
        bhi .Lfinish_stale
        mov d0,(12,sp)
        mov (8,sp),d0
        cmp 0,d0
        beq .Lfinish_stale
        mov (100,a2),d1
        cmp d1,d0
        bne .Lfinish_stale
        mov (20,a3),d0
        cmp 1,d0
        bcs .Lfinish_invalid_masked
        cmp 13,d0
        bhi .Lfinish_invalid_masked
        mov 4,d0
        mov d0,(96,a2)
        mov d3,psw
        mov (68,a2),d0
        cmp 1,d0
        beq .Lfinish_release
        cmp 2,d0
        bne .Lfinish_restore_invalid
        mov a2,a0
        mov (8,sp),d0
        call lut_gm1_job_retire,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfinish_restore
.Lfinish_release:
        mov psw,d3
        and 63487,psw
        mov (68,a3),d0
        cmp a2,d0
        bne .Lfinish_not_active
        clr d0
        mov d0,(68,a3)
.Lfinish_not_active:
        mov (20,a3),d0
        sub 1,d0
        mov d0,(20,a3)
        clr d0
        mov d0,(96,a2)
        mov d0,(100,a2)
        mov d0,(112,a2)
        mov d0,(116,a2)
        mov d0,(120,a2)
        mov d3,psw
        ret [d2,d3,a2,a3],36
.Lfinish_restore_invalid:
        mov -18,d0
.Lfinish_restore:
        mov (12,sp),d1
        mov d1,(96,a2)
        ret [d2,d3,a2,a3],36
.Lfinish_stale:
        mov d3,psw
        mov -11,d0
        ret [d2,d3,a2,a3],36
.Lfinish_invalid_masked:
        mov d3,psw
.Lfinish_bad:
        mov -18,d0
        ret [d2,d3,a2,a3],36
lut_gm1_request_pool_end:

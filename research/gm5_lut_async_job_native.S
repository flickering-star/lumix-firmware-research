/* CPU0 Library adapter. Direct APIs CALL F0/20; worker callback CALLS.
 * Owner requests1984B (1920B+guards), native capacity2048B.
 * LCL2 controller0..1791; job128B at controller+1792 in the same lease.
 * Job:0LAJ1,4state0idle/1submitted/2running/3done/4ownership-error;
 * 8controller,12ownerLIL1,16heldChild,20poolHandle,24op,28index,32STDchoice,
 * 36generation,40result,44mask,48controllerPhase,52replyToken,56replyQueue,
 * 60cancel,64poolRecord,68..127reserved. Init needs128zero bytes.
 * Submit(A0job,D0op,D1index,A1choice0/1)->D0status,D1generation.
 * Ops1Open,2Load,3Clear,4Dismiss,5ReleaseList,6Close. UI serializes requests.
 * Poll/Ack/Cancel(A0job,D0generation). Poll->D0result,D1mask or busy/stale.
 * Drop actual child AddRef BEFORE state3 and notification. After publication
 * and post NEVER access request/controller again: the awakened caller may Ack
 * and reuse it while this worker is suspended inside the native queue API.
 * No UI binding, global visibility, persistent storage or automatic SD hook.
 */
        .text
        .am33_2
        .global lut_async_job_init,lut_async_job_submit,lut_async_job_poll
        .global lut_async_job_ack,lut_async_job_cancel,lut_async_job_worker
        .global lut_async_job_end
        .extern lut_ram_span,lut_image_view,native_async_submit,native_queue_post
        .extern lut_controller_open,lut_controller_load,lut_controller_clear
        .extern lut_controller_dismiss,lut_controller_list_release,lut_controller_close
        .extern lut_controller_cancel,lut_controller_mask
        .equ MAGIC,0x314a414c
        .equ POOL,0x7013c61c

lut_async_job_init:
        mov a0,a3
        mov a1,a2
        call .Ljob_span,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov a3,a0
        mov 32,d1
.Lfresh:
        mov (a0),d0
        cmp 0,d0
        bne .Lbusy
        inc4 a0
        sub 1,d1
        bne .Lfresh
        mov a2,a0
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lowner_error
        mov (24,a2),d1
        cmp 1984,d1
        bcs .Lowner_error
        add 32,d0
        mov d0,d3
        add 1792,d0
        mov a3,d1
        cmp d1,d0
        bne .Largs
        mov d3,a0
        mov (a0),d0
        cmp 0x324c434c,d0
        bne .Largs
        mov (4,a0),d0
        cmp 1,d0
        bne .Lbusy
        mov a2,d0
        mov 32,d1
        call .Lrange,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        mov d1,d2
        mov d3,d0
        mov 1920,d1
        call .Lrange,[d2,d3,a2,a3],20
        sub 32,d2
        cmp d1,d2
        bcc .Linit_disjoint
        add 32,d2
        cmp d0,d2
        bhi .Largs
.Linit_disjoint:
        mov MAGIC,d0
        mov d0,(a3)
        mov d3,(8,a3)
        mov a2,(12,a3)
        clr d0
        ret [d2,d3,a2,a3],20

lut_async_job_submit:
        mov a0,a3
        mov d0,d3
        mov d1,d2
        mov a1,a2
        call .Lvalidate,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (4,a3),d0
        cmp 0,d0
        bne .Lbusy
        cmp 1,d3
        bcs .Largs
        cmp 6,d3
        bhi .Largs
        mov a2,d0
        cmp 1,d0
        bhi .Largs
        cmp 2,d3
        beq .Lload_index
        cmp 0,d0
        bne .Largs
        cmp 1,d3
        beq .Lcell_index
        cmp 3,d3
        beq .Lcell_index
        cmp 0,d2
        bne .Largs
        bra .Lsubmit_owner
.Lload_index:
        cmp 64,d2
        bcc .Largs
        bra .Lsubmit_owner
.Lcell_index:
        cmp 10,d2
        bcc .Largs
.Lsubmit_owner:
        mov (36,a3),d0
        cmp -1,d0
        beq .Lgeneration_error
        mov (16,a3),d0
        cmp 0,d0
        bne .Lowner_error
        mov (12,a3),a0
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lowner_error
        add 32,d0
        mov (8,a3),d1
        cmp d1,d0
        bne .Lowner_error
        mov (12,a3),a0
        mov (24,a0),d0
        cmp 1984,d0
        bcs .Lowner_error
        mov (8,a0),a0
        mov a0,(16,a3)
        call .Ladd_ref,[d2,d3,a2,a3],20
        mov d3,(24,a3)
        mov d2,(28,a3)
        mov a2,(32,a3)
        mov (36,a3),d0
        inc d0
        mov d0,(36,a3)
        mov -2,d0
        mov d0,(40,a3)
        clr d0
        .irp offset,20,44,48,52,56,60,64
        mov d0,(\offset,a3)
        .endr
        mov 1,d0
        mov d0,(4,a3)
        mov 20,d0
        mov 0x10000000,d1
        mov lut_async_job_worker,a0
        mov a3,a1
        call native_async_submit,[d2,d3,a2,a3],52
        cmp 1,d0
        bcs .Lno_worker
        cmp 9,d0
        bhi .Lsubmit_bad_handle
        /* Callback may already have completed before this returns. */
        mov d0,(20,a3)
        clr d0
        mov (36,a3),d1
        ret [d2,d3,a2,a3],20
.Lno_worker:
        call .Ldrop_ref,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lsubmit_owner_failed
        clr d0
        mov d0,(4,a3)
        mov -16,d0
        mov d0,(40,a3)
        mov (36,a3),d1
        ret [d2,d3,a2,a3],20
.Lsubmit_bad_handle:
        mov 4,d0
        mov d0,(4,a3)
        mov -18,d0
        mov d0,(40,a3)
        clr d1
        ret [d2,d3,a2,a3],20
.Lsubmit_owner_failed:
        mov d0,(40,a3)
        mov 4,d1
        mov d1,(4,a3)
        clr d1
        ret [d2,d3,a2,a3],20

lut_async_job_poll:
        mov a0,a3
        mov d0,d3
        call .Ltoken,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lpoll_error
        mov (4,a3),d0
        cmp 3,d0
        bne .Lpoll_pending
        mov (40,a3),d0
        mov (44,a3),d1
        ret [d2,d3,a2,a3],20
.Lpoll_pending:
        cmp 0,d0
        beq .Lpoll_idle
        cmp 4,d0
        beq .Lpoll_owner
        mov -2,d0
        bra .Lpoll_error
.Lpoll_idle:
        mov -3,d0
        bra .Lpoll_error
.Lpoll_owner:
        mov -18,d0
.Lpoll_error:
        clr d1
        ret [d2,d3,a2,a3],20

lut_async_job_ack:
        mov a0,a3
        mov d0,d3
        call .Ltoken,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (4,a3),d0
        cmp 3,d0
        bne .Lbusy
        mov (16,a3),d0
        cmp 0,d0
        bne .Lowner_error
        clr d0
        mov d0,(4,a3)
        mov d0,(20,a3)
        ret [d2,d3,a2,a3],20

lut_async_job_cancel:
        mov a0,a3
        mov d0,d3
        call .Ltoken,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (4,a3),d0
        cmp 1,d0
        beq .Lcancel_mark
        cmp 2,d0
        bne .Lbusy
.Lcancel_mark:
        mov d0,d2
        mov 1,d0
        mov d0,(60,a3)
        cmp 2,d2
        bne .Lok
        mov (8,a3),a0
        call lut_controller_cancel,[d2,d3,a2,a3],20
        ret [d2,d3,a2,a3],20

/* Original worker CALLS: D0=job pointer,A0=the two native queues. */
lut_async_job_worker:
        movm [d2,d3,a2,a3],(sp)
        add -4,sp
        mov a0,a2
        mov d0,a3
        call .Lvalidate,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lworker_return
        mov (4,a3),d0
        cmp 1,d0
        bne .Lworker_return
        mov POOL+4,a0
        mov 1,d2
.Lworker_record:
        cmp a2,a0
        beq .Lworker_record_found
        add 20,a0
        inc d2
        cmp 10,d2
        bcs .Lworker_record
        bra .Lworker_return
.Lworker_record_found:
        mov a0,a1
        add -4,a1
        mov (a1),d0
        cmp 2,d0
        bne .Lworker_return
        mov (12,a1),d0
        cmp lut_async_job_worker,d0
        bne .Lworker_return
        mov (16,a1),d0
        mov a3,d1
        cmp d1,d0
        bne .Lworker_return
        mov a1,(64,a3)
        mov d2,(20,a3)
        movhu (a2),d0
        mov d0,(56,a3)
        mov 2,d0
        mov d0,(4,a3)
        mov (60,a3),d0
        cmp 0,d0
        bne .Lworker_cancelled
        mov (8,a3),a0
        mov (28,a3),d0
        mov (32,a3),d1
        mov (24,a3),d2
        cmp 1,d2
        beq .Lopen
        cmp 2,d2
        beq .Lload
        cmp 3,d2
        beq .Lclear
        cmp 4,d2
        beq .Ldismiss
        cmp 5,d2
        beq .Lrelease_list
        cmp 6,d2
        beq .Lclose
        mov -1,d0
        bra .Lfinished
.Lopen:
        call lut_controller_open,[d2,d3,a2,a3],20
        bra .Lfinished
.Lload:
        call lut_controller_load,[d2,d3,a2,a3],20
        bra .Lfinished
.Lclear:
        call lut_controller_clear,[d2,d3,a2,a3],20
        bra .Lfinished
.Ldismiss:
        call lut_controller_dismiss,[d2,d3,a2,a3],20
        bra .Lfinished
.Lrelease_list:
        call lut_controller_list_release,[d2,d3,a2,a3],20
        bra .Lfinished
.Lclose:
        call lut_controller_close,[d2,d3,a2,a3],20
        bra .Lfinished
.Lworker_cancelled:
        mov -12,d0
.Lfinished:
        mov d0,(40,a3)
        mov (8,a3),a0
        mov (4,a0),d0
        mov d0,(48,a3)
        call lut_controller_mask,[d2,d3,a2,a3],20
        cmp 0,d1
        beq .Lmask_valid
        clr d0
.Lmask_valid:
        mov d0,(44,a3)
        mov (36,a3),d3
        mov d3,(52,a3)
        mov (56,a3),d2
        call .Ldrop_ref,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lworker_owner_failed
        mov 3,d0
        mov d0,(4,a3)
        /* Last request store. Never access A3 after posting. */
        mov d2,d0
        mov d3,d1
        mov 0,a0
        call native_queue_post,[d2,d3,a2,a3],32
.Lworker_return:
        ret [d2,d3,a2,a3],20
.Lworker_owner_failed:
        mov d0,(40,a3)
        mov 4,d0
        mov d0,(4,a3)
        bra .Lworker_return

.Ltoken:
        call .Lvalidate,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        cmp 0,d3
        beq .Lstale
        mov (36,a3),d0
        cmp d3,d0
        bne .Lstale
        clr d0
        ret [d2,d3,a2,a3],20
.Lstale:
        mov -11,d0
        ret [d2,d3,a2,a3],20
.Lvalidate:
        call .Ljob_span,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (a3),d0
        cmp MAGIC,d0
        bne .Largs
        mov (8,a3),d0
        mov 1920,d1
        call .Lrange,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        mov (8,a3),d0
        add 1792,d0
        mov a3,d1
        cmp d1,d0
        bne .Largs
        mov (12,a3),d0
        mov 32,d1
        call .Lrange,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        mov (4,a3),d0
        cmp 4,d0
        bhi .Largs
        clr d0
        ret [d2,d3,a2,a3],20
.Ljob_span:
        mov (0x8050),d0
        cmp 0,d0
        bne .Largs
        mov a3,d0
        mov 128,d1
        call .Lrange,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        clr d0
.Lreturn:
        ret [d2,d3,a2,a3],20
.Lrange:
        btst 3,d0
        bne .Lbad_range
        call lut_ram_span,[d2,d3,a2,a3],20
        ret [d2,d3,a2,a3],20
.Lbad_range:
        clr d0
        clr d1
        ret [d2,d3,a2,a3],20
.Ladd_ref:
        mov (a0),a1
        mov (a1),a1
        calls (a1)
        ret [d2,d3,a2,a3],20
.Ldrop_ref:
        mov (16,a3),d0
        cmp 0,d0
        beq .Lowner_error
        mov d0,a2
        mov 28,d1
        call .Lrange,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lowner_error
        mov (a2),d0
        cmp 0x7be2e290,d0
        bne .Lowner_error
        mov (4,a2),d0
        cmp 2,d0
        bcs .Lowner_error
        mov (12,a3),a0
        mov (a0),d0
        cmp 0x314c494c,d0
        bne .Lowner_error
        mov (4,a0),d0
        cmp 1,d0
        bne .Lowner_error
        mov (8,a0),d0
        mov a2,d1
        cmp d1,d0
        bne .Lowner_error
        mov a2,a0
        mov (a0),a1
        mov (4,a1),a1
        calls (a1)
        clr d0
        mov d0,(16,a3)
        ret [d2,d3,a2,a3],20
.Lowner_error:
        mov -18,d0
        ret [d2,d3,a2,a3],20
.Lgeneration_error:
        mov -17,d0
        ret [d2,d3,a2,a3],20
.Largs:
        mov -1,d0
        ret [d2,d3,a2,a3],20
.Lbusy:
        mov -2,d0
        ret [d2,d3,a2,a3],20
.Lok:
        clr d0
        ret [d2,d3,a2,a3],20
lut_async_job_end:

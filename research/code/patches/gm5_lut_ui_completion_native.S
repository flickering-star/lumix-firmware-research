/* CPU0 completion adapter for the original UI timer dispatcher.
 * Direct APIs CALL F0/20. Tick is CALLS D0=timer ID=job pointer.
 * Uses previously reserved job+68..127, no additional allocation/task/queue.
 * Bind from the UI owner; all calls and timer dispatch must use that same TCB.
 * Init(A0job,A1ROM CALLS callback,D0context); Start mirrors async Submit.
 * Completion CALLS: D0result,D1mask,A0context,A1job, after native Ack, timer
 * removal and bridge reference release. No job access after that callback.
 * Worker still posts its original pool reply. Original pool Submit drains
 * both queues before reusing a free record; no UI queue envelope is invented.
 * 68UCT1;72phase0idle/1arming/2pending/3fault;76token;80callback;84context;
 * 88ownerTCB;92result;96mask;100op;104timerRecord;108heldChild;112..127zero.
 * Init/Detach are idle-only. Start reserves a timer before submitting work;
 * failure removes only that timer. Actual child AddRef protects the complete
 * session until UI delivery, including the worker's publication/post interval.
 * No import action, global visibility, pixels or persistent writer binding.
 */
        .text
        .am33_2
        .global lut_ui_completion_init,lut_ui_completion_start
        .global lut_ui_completion_cancel,lut_ui_completion_detach
        .global lut_ui_completion_tick,lut_ui_completion_end
        .extern lut_ram_span,lut_image_view,lut_async_job_submit
        .extern lut_async_job_poll,lut_async_job_ack,lut_async_job_cancel
        .extern native_timer_lookup,native_timer_start,native_timer_stop
        .equ MAGIC,0x31544355
        .equ CURRENT,0x70a01d48

lut_ui_completion_init:
        mov a0,a3
        mov a1,a2
        mov d0,d2
        call .Lbasic,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (4,a3),d0
        cmp 0,d0
        bne .Lbusy
        mov a3,a0
        add 68,a0
        mov 15,d1
.Lfresh:
        mov (a0),d0
        cmp 0,d0
        bne .Lbusy
        inc4 a0
        sub 1,d1
        bne .Lfresh
        mov a2,d0
        call .Lcode_pointer,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        mov (12,a3),a0
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lowner_error
        add 1824,d0
        mov a3,d1
        cmp d1,d0
        bne .Lowner_error
        mov (12,a3),a0
        mov (24,a0),d0
        cmp 1984,d0
        bcs .Lowner_error
        mov (CURRENT),d0
        cmp 0,d0
        beq .Lowner_error
        mov d0,(88,a3)
        mov a2,(80,a3)
        mov d2,(84,a3)
        mov MAGIC,d0
        mov d0,(68,a3)
        clr d0
        ret [d2,d3,a2,a3],20

lut_ui_completion_start:
        mov a0,a3
        mov d0,d3
        mov d1,d2
        mov a1,a2
        call .Lconfigured,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (72,a3),d0
        cmp 0,d0
        bne .Lbusy
        mov (4,a3),d0
        cmp 0,d0
        bne .Lbusy
        mov (108,a3),d0
        cmp 0,d0
        bne .Lowner_error
        mov a3,d0
        call native_timer_lookup,[d2],4
        cmp 0,a0
        bne .Ltimer_collision
        mov a3,d0
        mov 50,d1
        mov lut_ui_completion_tick,a0
        mov 1,a1
        call native_timer_start,[d2,d3,a2,a3],40
        cmp 0,d0
        bne .Lno_timer
        mov a3,d0
        call native_timer_lookup,[d2],4
        mov a0,(104,a3)
        mov 1,d0
        mov d0,(72,a3)
        mov a3,a0
        mov d3,d0
        mov d2,d1
        mov a2,a1
        call lut_async_job_submit,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lsubmit_failed
        mov d1,(76,a3)
        mov (24,a3),d0
        mov d0,(100,a3)
        /* Submit checks the exclusive owner before its own AddRef. Pin only
         * after it returns, while still on the sole UI owner thread. */
        mov (12,a3),a0
        mov (8,a0),a0
        mov a0,(108,a3)
        mov (a0),a1
        mov (a1),a1
        calls (a1)
        clr d0
        mov d0,(92,a3)
        mov d0,(96,a3)
        mov 2,d0
        mov d0,(72,a3)
        clr d0
        mov (76,a3),d1
        ret [d2,d3,a2,a3],20
.Lsubmit_failed:
        mov d0,d3
        mov a3,d0
        call native_timer_stop,[],4
        clr d0
        mov d0,(72,a3)
        mov d0,(104,a3)
        mov d3,(92,a3)
        mov d3,d0
        clr d1
        ret [d2,d3,a2,a3],20

lut_ui_completion_cancel:
        mov a0,a3
        call .Lconfigured,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (72,a3),d0
        cmp 2,d0
        bne .Lbusy
        mov a3,a0
        mov (76,a3),d0
        call lut_async_job_cancel,[d2,d3,a2,a3],20
        ret [d2,d3,a2,a3],20

lut_ui_completion_detach:
        mov a0,a3
        call .Lconfigured,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (72,a3),d0
        cmp 0,d0
        bne .Lbusy
        mov (4,a3),d0
        cmp 0,d0
        bne .Lbusy
        mov (108,a3),d0
        cmp 0,d0
        bne .Lowner_error
        mov a3,d0
        call native_timer_lookup,[d2],4
        cmp 0,a0
        bne .Ltimer_collision
        mov a3,a0
        add 68,a0
        clr d0
        mov 15,d1
.Ldetach_word:
        mov d0,(a0)
        inc4 a0
        sub 1,d1
        bne .Ldetach_word
        ret [d2,d3,a2,a3],20

lut_ui_completion_tick:
        movm [d2,d3,a2,a3],(sp)
        add -24,sp
        mov d0,a3
        call .Lconfigured,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Ltick_return
        mov (72,a3),d0
        cmp 2,d0
        bne .Ltick_return
        call .Lowned_timer,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfault
        mov (4,a3),d0
        cmp 1,d0
        beq .Ltick_return
        cmp 2,d0
        beq .Ltick_return
        cmp 3,d0
        bne .Lfault
        mov (76,a3),d0
        cmp 0,d0
        beq .Lfault
        mov (52,a3),d1
        cmp d1,d0
        bne .Lfault
        mov (16,a3),d1
        cmp 0,d1
        bne .Lfault
        mov a3,a0
        call lut_async_job_poll,[d2,d3,a2,a3],20
        mov d0,(16,sp)
        mov d1,(20,sp)
        mov (80,a3),d0
        mov d0,(4,sp)
        mov (84,a3),d0
        mov d0,(8,sp)
        mov a3,(12,sp)
        mov a3,a0
        mov (76,a3),d0
        call lut_async_job_ack,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfault
        mov a3,d0
        call native_timer_stop,[],4
        clr d0
        mov d0,(104,a3)
        mov (16,sp),d0
        mov d0,(92,a3)
        mov (20,sp),d0
        mov d0,(96,a3)
        call .Ldrop_ref,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfault
        clr d0
        mov d0,(72,a3)
        /* Callback may submit the next request or detach/free the session. */
        mov (4,sp),a2
        mov (8,sp),a0
        mov (12,sp),a1
        mov (16,sp),d0
        mov (20,sp),d1
        calls (a2)
.Ltick_return:
        ret [d2,d3,a2,a3],40
.Lfault:
        /* Retain ownership on a broken contract. Never force-free a child. */
        mov -18,d0
        mov d0,(92,a3)
        mov 3,d0
        mov d0,(72,a3)
        call .Lowned_timer,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Ltick_return
        mov a3,d0
        call native_timer_stop,[],4
        clr d0
        mov d0,(104,a3)
        bra .Ltick_return

.Lbasic:
        mov (0x8050),d0
        cmp 0,d0
        bne .Largs
        mov a3,d0
        btst 3,d0
        bne .Largs
        mov 128,d1
        call lut_ram_span,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        mov (a3),d0
        cmp 0x314a414c,d0
        bne .Largs
        mov (8,a3),d0
        add 1792,d0
        mov a3,d1
        cmp d1,d0
        bne .Largs
        mov (12,a3),d0
        mov 32,d1
        call lut_ram_span,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        clr d0
.Lreturn:
        ret [d2,d3,a2,a3],20
.Lconfigured:
        call .Lbasic,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (68,a3),d0
        cmp MAGIC,d0
        bne .Largs
        mov (CURRENT),d0
        mov (88,a3),d1
        cmp d1,d0
        bne .Lwrong_thread
        mov (80,a3),d0
        call .Lcode_pointer,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        clr d0
        ret [d2,d3,a2,a3],20
.Lcode_pointer:
        cmp 0x40000000,d0
        bcs .Lbad_code
        cmp 0x40800000,d0
        bcs .Lgood_code
        cmp 0x7bc00000,d0
        bcs .Lbad_code
        cmp 0x7bf60000,d0
        bcc .Lbad_code
.Lgood_code:
        mov 1,d0
        ret [d2,d3,a2,a3],20
.Lbad_code:
        clr d0
        ret [d2,d3,a2,a3],20
.Lowned_timer:
        mov a3,d0
        call native_timer_lookup,[d2],4
        cmp 0,a0
        beq .Lowner_error
        mov (104,a3),d0
        mov a0,d1
        cmp d1,d0
        bne .Lowner_error
        mov (a0),d0
        btst 1,d0
        beq .Lowner_error
        mov (24,a0),d0
        cmp lut_ui_completion_tick,d0
        bne .Lowner_error
        clr d0
        ret [d2,d3,a2,a3],20
.Ldrop_ref:
        mov (108,a3),d0
        cmp 0,d0
        beq .Lowner_error
        mov d0,a2
        mov 28,d1
        call lut_ram_span,[d2,d3,a2,a3],20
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
        mov d0,(108,a3)
        ret [d2,d3,a2,a3],20
.Largs:
        mov -1,d0
        clr d1
        ret [d2,d3,a2,a3],20
.Lbusy:
        mov -2,d0
        clr d1
        ret [d2,d3,a2,a3],20
.Lowner_error:
        mov -18,d0
        clr d1
        ret [d2,d3,a2,a3],20
.Ltimer_collision:
        mov -19,d0
        clr d1
        ret [d2,d3,a2,a3],20
.Lno_timer:
        mov -20,d0
        clr d1
        ret [d2,d3,a2,a3],20
.Lwrong_thread:
        mov -21,d0
        clr d1
        ret [d2,d3,a2,a3],20
lut_ui_completion_end:

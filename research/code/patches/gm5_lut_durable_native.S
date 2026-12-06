/* Durable published-manager Load/No LUT component. Direct APIs F0/20.
 * commit(A0registry,A1LDS,D0index) replaces the controller's guarded commit;
 * clear(A0CORE,D0index), resolve/close(A0CORE). Foreign callers delegate.
 * CORE registry reserved256B at CORE+832 holds DTL1 state: phase0none,
 * 1prepared/2writing/3durable-awaiting-publication/4published-cleanup/
 * 5failed-cleanup; op/index/primary/cleanup/generation at8/12/16/20/24;
 * workspaceLIL1 at32,newLRP1handoff64,retired old cell64 at128.
 * CORE gate/pin serializes mutations. NO registry gate is held during parsing,
 * table preparation, CRC or NOR. Old immutable cells remain available to jobs.
 * Short pure publication is IRQ-masked and acquires the existing registry gate.
 * A busy gate after commit retains phase3 for explicit resolve, never discards
 * the durable prepared table. Worker/Ready continuations reuse native UI jobs.
 */
        .text
        .am33_2
        .global lut_durable_commit,lut_durable_clear,lut_durable_resolve,lut_durable_close
        .global lut_durable_export_owned,lut_durable_seal,lut_durable_code_end,lut_durable_end
        .global lut_durable_capture_style
        .global lut_durable_snapshot_ready
        .global lut_durable_worker_load,lut_durable_worker_clear,lut_durable_manager_ready
        .global lut_durable_backoff_tick
        .extern original_commit,original_clear,original_close,native_memcpy
        .extern lut_store_core_enter,lut_store_core_leave,lut_store_write_owned,lut_store_crc32
        .extern lut_image_lease_open,lut_image_lease_close,lut_image_view
        .extern lut_runtime_prepare,lut_runtime_prepared_release,lut_runtime_check_table
        .extern runtime_read_cell,lut_registry_enter,lut_registry_leave
        .extern native_claim_style_continue
        .extern original_snapshot_ready
        .extern native_snapshot_ready_continue
        .extern original_worker_load,original_controller_dismiss
        .extern original_manager_ready_continue,original_manager_submit
        .extern native_timer_lookup,native_timer_start,native_timer_stop,lut_session_view_shared
        .equ CORE_GLOBAL,0x70a0e9c0
        .equ STATE,832
        .equ MAGIC,0x314c5444
        .equ JOB,1792
        .equ RETRY,0x31525444

lut_durable_commit:
        mov a0,a3
        add -64,a3
        mov (CORE_GLOBAL),d1
        mov a3,d3
        cmp d3,d1
        bne .Llegacy_commit
        mov a3,d1
        add 1088,d1
        mov a1,d3
        cmp d3,d1
        bne .Lbad_direct
        mov 1,d3
        bra .Lbegin
.Llegacy_commit:
        jmp original_commit
lut_durable_clear:
        mov a0,a3
        mov (CORE_GLOBAL),d1
        mov a3,d3
        cmp d3,d1
        bne .Llegacy_clear
        mov 2,d3
        bra .Lbegin
.Llegacy_clear:
        jmp original_clear
lut_durable_resolve:
        mov a0,a3
        mov 3,d3
        clr d0
        bra .Lbegin
lut_durable_close:
        mov a0,a3
        mov (CORE_GLOBAL),d1
        mov a3,d3
        cmp d3,d1
        bne .Llegacy_close
        mov 4,d3
        clr d0
        bra .Lbegin
.Llegacy_close:
        jmp original_close
.Lbad_direct:
        mov -1,d0
        ret [d2,d3,a2,a3],20
.Lbegin:
        mov d0,d2
        add -40,sp
        mov d3,(8,sp)
        cmp 10,d2
        bcc .Largs_return
        mov a3,a0
        call lut_store_core_enter,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov a0,(4,sp)
        mov a3,a2
        add STATE,a2
        call .Lresolve,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfinish
        mov (8,sp),d3
        cmp 3,d3
        beq .Lok
        cmp 4,d3
        beq .Lclose
        cmp 2,d3
        bne .Lcheck_generation
        mov (4,a3),d0
        cmp 1,d0
        bne .Lnot_idle
.Lcheck_generation:
        mov (76,a3),d0
        cmp 0,d0
        beq .Linvalid
        cmp 0xfffffffe,d0
        bcc .Lgeneration
        cmp 2,d3
        bne .Lfresh
        mov (72,a3),d0
        lsr d2,d0
        btst 1,d0
        beq .Lok
.Lfresh:
        mov a2,a0
        mov 256,d0
        call .Lzero,[d2,d3,a2,a3],20
        mov MAGIC,d0
        mov d0,(a2)
        mov 1,d0
        mov d0,(4,a2)
        mov d3,(8,a2)
        mov d2,(12,a2)
        mov (76,a3),d0
        inc d0
        mov d0,(24,a2)
        /* Only the creating native mutation job can start a UI continuation.
         * A later unrelated request must not report the older saved file as
         * the result of its own newly requested import. */
        mov (JOB,a3),d0
        cmp 0x314a414c,d0
        bne .Lcreator_done
        mov (JOB+4,a3),d0
        cmp 2,d0
        bne .Lcreator_done
        mov d3,d0
        inc d0
        mov (JOB+24,a3),d1
        cmp d1,d0
        bne .Lcreator_done
        mov (JOB+36,a3),d0
        mov d0,(28,a2)
.Lcreator_done:
        cmp 1,d3
        bne .Lworkspace
        mov a3,a0
        add 1088,a0
        mov a2,a1
        add 64,a1
        call lut_runtime_prepare,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
.Lworkspace:
        mov a2,a0
        add 32,a0
        mov 28672,d0
        call lut_image_lease_open,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
        mov a2,a0
        add 32,a0
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lview_bad
        add 32,d0
        mov d0,(16,sp)
        mov a3,a0
        mov d0,a1
        call lut_durable_export_owned,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
        mov (16,sp),a0
        mov (24,a2),d0
        mov d0,(16,a0)
        mov d2,d0
        /* Use the register form present in stock GM5 instructions. The
         * immediate form assembled as fda9ccac0800 is unproved on hardware;
         * the owner's import NMI record points beside this calculation. */
        mov 2220,d1
        mul d1,d0
        nop
        add 64,d0
        add a0,d0
        mov d0,(20,sp)
        mov d0,a0
        mov 2220,d0
        call .Lzero,[d2,d3,a2,a3],20
        mov (16,sp),a0
        mov (20,a0),d1
        mov 1,d0
        asl d2,d0
        cmp 2,d3
        bne .Lreplace
        not d0
        and d0,d1
        mov d1,(20,a0)
        bra .Lseal
.Lreplace:
        or d0,d1
        mov d1,(20,a0)
        mov (20,sp),a0
        mov 1,d0
        mov d0,(a0)
        mov (100,a2),d0
        mov d0,(4,a0)
        mov (24,a2),d0
        mov d0,(8,a0)
        add 16,a0
        mov a2,a1
        add 104,a1
        mov 16,d0
        call .Lcopy,[d2,d3,a2,a3],20
        mov (20,sp),a0
        add 32,a0
        mov (96,a2),a1
        add 96,a1
        mov 2188,d0
        call .Lcopy,[d2,d3,a2,a3],20
.Lseal:
        mov (16,sp),a0
        call lut_durable_seal,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
        mov (12,a3),d0
        cmp 0,d0
        bne .Lcancel
        mov 2,d0
        mov d0,(4,a2)
        mov a3,a0
        mov (16,sp),a1
        call lut_store_write_owned,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
        mov 3,d0
        mov d0,(4,a2)
        call .Lpublish,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfinish
        /* Durable publication succeeded. Later retired-buffer cleanup failures
         * are retained separately; do not report the successful import failed. */
        call .Lcleanup,[d2,d3,a2,a3],20
        clr d0
        bra .Lfinish
.Lview_bad:
        mov -18,d0
        bra .Lfailed
.Lcancel:
        mov -12,d0
.Lfailed:
        mov d0,(28,sp)
        mov d0,(16,a2)
        mov 5,d0
        mov d0,(4,a2)
        call .Lcleanup,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfinish
        /* Cleanup zeroes state; preserve primary in its own caller slot. */
        mov (28,sp),d0
        bra .Lfinish
.Lclose:
        mov a3,a0
        call original_close,[d2,d3,a2,a3],20
        bra .Lfinish
.Linvalid:
        mov -18,d0
        bra .Lfinish
.Lnot_idle:
        mov -2,d0
        bra .Lfinish
.Lgeneration:
        mov -17,d0
        bra .Lfinish
.Lok:
        clr d0
.Lfinish:
        mov d0,d2
        mov d0,(60,a3)
        mov a3,a0
        mov (4,sp),a1
        call lut_store_core_leave,[d2,d3,a2,a3],20
        mov d2,d0
        clr d1
.Lreturn:
        ret [d2,d3,a2,a3],60
.Largs_return:
        mov -1,d0
        bra .Lreturn

.Lresolve:
        mov (a2),d0
        cmp 0,d0
        beq .Lresolve_empty
        cmp MAGIC,d0
        bne .Lresolve_bad
        mov (4,a2),d0
        cmp 3,d0
        beq .Lresolve_publish
        cmp 4,d0
        beq .Lcleanup
        cmp 5,d0
        beq .Lcleanup
        mov -2,d0
        ret [d2,d3,a2,a3],20
.Lresolve_empty:
        mov a2,a0
        mov 256,d0
        call .Lzeroed,[d2,d3,a2,a3],20
        cmp 1,d0
        bne .Lresolve_bad
        clr d0
        ret [d2,d3,a2,a3],20
.Lresolve_publish:
        call .Lpublish,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lresolve_return
        call .Lcleanup,[d2,d3,a2,a3],20
.Lresolve_return:
        ret [d2,d3,a2,a3],20
.Lresolve_bad:
        mov -18,d0
        ret [d2,d3,a2,a3],20

.Lpublish:
        add -24,sp
        mov a2,a0
        add 32,a0
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lpublish_bad
        add 32+23552,d0
        mov d0,(4,sp)
        mov d0,a0
        mov 96,d0
        call .Lzero,[d2,d3,a2,a3],20
        mov (8,a2),d0
        cmp 2,d0
        beq .Lpublish_mask
        mov (4,sp),a0
        mov a2,a1
        add 64,a1
        mov 64,d0
        call .Lcopy,[d2,d3,a2,a3],20
        mov (4,sp),a0
        mov (24,a2),d0
        mov d0,(36,a0)
        mov (100,a2),d0
        mov d0,(56,a0)
        mov 1,d0
        mov d0,(60,a0)
        mov a0,a1
        add 40,a1
        add 64,a0
        mov 16,d1
.Lcaption:
        movbu (a1),d0
        movhu d0,(a0)
        inc a1
        add 2,a0
        sub 1,d1
        bne .Lcaption
.Lpublish_mask:
        mov psw,d3
        mov d3,(8,sp)
        and 63487,psw
        mov a3,a0
        add 64,a0
        call lut_registry_enter,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lpublish_busy
        mov (12,a2),d0
        asl 6,d0
        add 128,d0
        add a3,d0
        mov d0,(12,sp)
        mov a2,a0
        add 128,a0
        mov d0,a1
        mov 64,d0
        call .Lcopy,[d2,d3,a2,a3],20
        mov (12,sp),a0
        mov (4,sp),a1
        mov 64,d0
        call .Lcopy,[d2,d3,a2,a3],20
        mov (12,a2),d0
        asl 5,d0
        add 1440,d0
        add a3,d0
        mov d0,a0
        mov (4,sp),a1
        add 64,a1
        mov 32,d0
        call .Lcopy,[d2,d3,a2,a3],20
        mov a2,a0
        add 64,a0
        mov 64,d0
        call .Lzero,[d2,d3,a2,a3],20
        mov (24,a2),d0
        mov d0,(76,a3)
        mov (12,a2),d0
        mov 1,d1
        asl d0,d1
        mov (72,a3),d0
        mov (8,a2),d2
        cmp 2,d2
        bne .Lpublish_set
        not d1
        and d1,d0
        bra .Lpublish_ready
.Lpublish_set:
        or d1,d0
.Lpublish_ready:
        mov d0,(72,a3)
        movhu d0,(0x70a0dec0)
        mov 4,d0
        mov d0,(4,a2)
        mov a3,a0
        add 64,a0
        call lut_registry_leave,[d2,d3,a2,a3],20
        mov (8,sp),d3
        mov d3,psw
        clr d0
        ret [d2,d3,a2,a3],44
.Lpublish_busy:
        mov (8,sp),d3
        mov d3,psw
        mov -15,d0
        ret [d2,d3,a2,a3],44
.Lpublish_bad:
        mov -18,d0
        ret [d2,d3,a2,a3],44

.Lcleanup:
        add -8,sp
        mov (16,a2),d0
        mov d0,(4,sp)
        mov (4,a2),d0
        cmp 5,d0
        bne .Lcleanup_old
        mov a2,a0
        add 64,a0
        call lut_runtime_prepared_release,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lcleanup_failed
.Lcleanup_old:
        mov (128,a2),d0
        cmp 0,d0
        beq .Lcleanup_workspace
        mov a2,a0
        add 128,a0
        call lut_image_lease_close,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lcleanup_failed
        mov a2,a0
        add 128,a0
        mov 64,d0
        call .Lzero,[d2,d3,a2,a3],20
.Lcleanup_workspace:
        mov (32,a2),d0
        cmp 0,d0
        beq .Lcleanup_done
        mov a2,a0
        add 32,a0
        call lut_image_lease_close,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lcleanup_failed
.Lcleanup_done:
        mov a2,a0
        mov 256,d0
        call .Lzero,[d2,d3,a2,a3],20
        clr d0
        ret [d2,d3,a2,a3],28
.Lcleanup_failed:
        mov d0,(20,a2)
        mov -15,d0
        ret [d2,d3,a2,a3],28

/* Read-only snapshot while the caller owns the CORE mutation gate. Cell
 * pointers/names cannot change; preview readers may continue concurrently.
 * The original pure cell/view/table validators are reused. No runtime busy
 * word or registry gate is written during this export/CRC work.
 */
lut_durable_export_owned:
        mov a0,a3
        mov a1,a2
        add -16,sp
        mov (48,a3),d0
        cmp 1,d0
        bne .Lexport_bad
        mov (64,a3),d0
        cmp 0x314c524c,d0
        bne .Lexport_bad
        mov (68,a3),d0
        cmp 1,d0
        bhi .Lexport_bad
        mov (72,a3),d0
        cmp 1023,d0
        bhi .Lexport_bad
        mov (76,a3),d0
        cmp 0,d0
        beq .Lexport_bad
        cmp -1,d0
        beq .Lexport_bad
        mov a2,a0
        mov 23552,d0
        mov 255,d1
        call .Lfill,[d2,d3,a2,a3],20
        mov a2,a0
        mov 22264,d0
        call .Lzero,[d2,d3,a2,a3],20
        mov 0x4c354d47,d0
        mov d0,(a2)
        mov 0x00325455,d0
        mov d0,(4,a2)
        mov 2,d0
        mov d0,(8,a2)
        mov 10,d0
        mov d0,(12,a2)
        mov (76,a3),d0
        mov d0,(16,a2)
        mov (72,a3),d0
        mov d0,(20,a2)
        mov 22200,d0
        mov d0,(24,a2)
        clr d2
        mov a2,d3
        add 64,d3
.Lexport_cell:
        mov a3,a0
        add 64,a0
        mov d2,d0
        call .Lread_cell,[d2,d3,a2,a3],20
        cmp 0,d1
        blt .Lexport_error
        beq .Lexport_next
        mov a0,(4,sp)
        mov d0,(8,sp)
        mov d0,a0
        call lut_runtime_check_table,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lexport_return
        mov d3,a0
        mov 1,d0
        mov d0,(a0)
        mov (4,sp),a1
        mov (56,a1),d0
        mov d0,(4,a0)
        mov (36,a1),d0
        mov d0,(8,a0)
        add 16,a0
        add 40,a1
        mov 16,d0
        call .Lcopy,[d2,d3,a2,a3],20
        mov d3,a0
        add 32,a0
        mov (8,sp),a1
        add 96,a1
        mov 2188,d0
        call .Lcopy,[d2,d3,a2,a3],20
.Lexport_next:
        inc d2
        add 2220,d3
        cmp 10,d2
        bcs .Lexport_cell
        clr d0
.Lexport_return:
        ret [d2,d3,a2,a3],36
.Lexport_error:
        mov d1,d0
        bra .Lexport_return
.Lexport_bad:
        mov -18,d0
        bra .Lexport_return
.Lread_cell:
        mov a0,a3
        mov d0,d2
        call runtime_read_cell,[d2,d3,a2,a3],20
        ret [d2,d3,a2,a3],20

lut_durable_seal:
        mov a0,a3
        clr d2
        mov a3,a2
        add 64,a2
.Lseal_cell:
        mov (20,a3),d0
        lsr d2,d0
        btst 1,d0
        beq .Lseal_next
        mov a2,a0
        add 32,a0
        mov 2188,d0
        call lut_store_crc32,[d2,d3,a2,a3],20
        mov d0,(12,a2)
.Lseal_next:
        add 2220,a2
        inc d2
        cmp 10,d2
        bcs .Lseal_cell
        mov a3,a0
        add 64,a0
        mov 22200,d0
        call lut_store_crc32,[d2,d3,a2,a3],20
        mov d0,(28,a3)
        mov a3,a0
        mov 32,d0
        call lut_store_crc32,[d2,d3,a2,a3],20
        mov d0,(32,a3)
        mov 0x434c3547,d0
        mov d0,(22528,a3)
        mov 0x0032544d,d0
        mov d0,(22532,a3)
        mov (16,a3),d0
        mov d0,(22536,a3)
        mov (32,a3),d0
        mov d0,(22540,a3)
        clr d0
        ret [d2,d3,a2,a3],20
.Lcopy:
        call native_memcpy,[a2,a3],8
        ret [d2,d3,a2,a3],20
.Lzero:
        clr d1
.Lfill:
        mov d0,d2
.Lfill_byte:
        movbu d1,(a0)
        inc a0
        sub 1,d2
        bne .Lfill_byte
        ret [d2,d3,a2,a3],20
.Lzeroed:
        mov d0,d2
.Lzeroed_byte:
        movbu (a0),d0
        cmp 0,d0
        bne .Lnonzero
        inc a0
        sub 1,d2
        bne .Lzeroed_byte
        mov 1,d0
        ret [d2,d3,a2,a3],20
.Lnonzero:
        clr d0
        ret [d2,d3,a2,a3],20

/* JMP from the existing IRQ-masked frame Claim style latch. A0 is the owned
 * slot. D1 is dead here (the original continuation assigns100 immediately).
 * An unloaded selected slot has neutral Standard metadata already; capture
 * it as stock until the UI owner completes its normal selection fallback.
 * A queued older LUT snapshot keeps its own style/table and is not changed.
 */
lut_durable_capture_style:
        movbu (0x701ad636),d0
        cmp 7,d0
        bcs .Lcapture_store
        cmp 16,d0
        bhi .Lcapture_store
        sub 7,d0
        movhu (0x70a0dec0),d1
        lsr d0,d1
        btst 1,d1
        beq .Lcapture_stock
        add 7,d0
        bra .Lcapture_store
.Lcapture_stock:
        clr d0
.Lcapture_store:
        mov d0,(52,a0)
        jmp native_claim_style_continue

/* A3=controller, as in its original internal Ready helper. Import phase3
 * does not invalidate the old published cells. The original validator runs
 * first; only its busy result for this exact published controller/phase3 is
 * relaxed. The subsequent original snapshot still takes the registry gate,
 * validates/copies its source and owns an independent destination. Foreign
 * controllers and closed/invalid controllers keep the original result.
 */
lut_durable_snapshot_ready:
        call .Lreadable,[d2,d3,a2,a3],20
        jmp native_snapshot_ready_continue
.Lreadable:
        call original_snapshot_ready,[d2,d3,a2,a3],20
        cmp -2,d0
        bne .Lreadable_return
        mov (CORE_GLOBAL),d1
        mov a3,d0
        cmp d1,d0
        bne .Lreadable_busy
        mov (4,a3),d0
        cmp 3,d0
        bne .Lreadable_busy
        clr d0
.Lreadable_return:
        ret [d2,d3,a2,a3],20
.Lreadable_busy:
        mov -2,d0
        bra .Lreadable_return

/* Worker API wrappers, F0/20. UCT1 owns job68..111; only112..127 remain
 * unused by both native async and timer adapters. DTR1 stores magic, UIop,
 * durable generation and expected native job token. Normal requests retain
 * their original paths. A tagged retry only resolves its committed generation.
 */
lut_durable_worker_load:
        mov 2,d3
        bra .Lworker
lut_durable_worker_clear:
        mov 3,d3
.Lworker:
        add -16,sp
        mov a0,(4,sp)
        mov d0,(8,sp)
        mov d1,(12,sp)
        mov a0,a3
        mov (CORE_GLOBAL),d0
        mov a3,d1
        cmp d1,d0
        bne .Lworker_original
        mov a3,a2
        add JOB,a2
        mov (112,a2),d0
        cmp 0,d0
        beq .Lworker_original
        cmp RETRY,d0
        bne .Lworker_invalid
        mov (124,a2),d0
        mov (36,a2),d1
        cmp d1,d0
        bne .Lworker_stale
        mov (116,a2),d0
        cmp d3,d0
        bne .Lworker_invalid
        mov (STATE,a3),d0
        cmp MAGIC,d0
        bne .Lworker_invalid
        mov (120,a2),d0
        mov (STATE+24,a3),d1
        cmp d1,d0
        bne .Lworker_invalid
        mov (STATE+4,a3),d0
        cmp 3,d0
        beq .Lworker_resolve
        cmp 4,d0
        bne .Lworker_invalid
.Lworker_resolve:
        mov a3,a0
        call lut_durable_resolve,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lworker_resolved
        cmp -15,d0
        bne .Lworker_return
        mov (STATE+4,a3),d1
        cmp 4,d1
        bne .Lworker_return
        /* Publication succeeded; shared retired ownership stays retryable. */
.Lworker_resolved:
        call .Lretry_clear,[d2,d3,a2,a3],20
        cmp 2,d3
        bne .Lworker_success
        /* Pending Load used its ordinary failure cleanup. Reuse Dismiss to
         * restore the normal success/retired-list state after publication. */
        mov a3,a0
        call original_controller_dismiss,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lworker_return
.Lworker_success:
        clr d0
        mov d0,(8,a3)
        mov d0,(12,a3)
        bra .Lworker_return
.Lworker_stale:
        /* Submission failure can leave a tag. Another native token denotes
         * a new request, which must execute its own original operation. */
        call .Lretry_clear,[d2,d3,a2,a3],20
.Lworker_original:
        mov (4,sp),a0
        mov (8,sp),d0
        mov (12,sp),d1
        cmp 2,d3
        bne .Lworker_original_clear
        call original_worker_load,[d2,d3,a2,a3],20
        bra .Lworker_return
.Lworker_original_clear:
        call lut_durable_clear,[d2,d3,a2,a3],20
.Lworker_return:
        ret [d2,d3,a2,a3],36
.Lworker_invalid:
        mov -18,d0
        bra .Lworker_return
.Lretry_clear:
        clr d0
        mov d0,(112,a2)
        mov d0,(116,a2)
        mov d0,(120,a2)
        mov d0,(124,a2)
        ret [d2,d3,a2,a3],20

/* JMP replaces the original Ready's five-byte CALLS prologue. Reproduce it,
 * save volatile callback inputs, then resume its original body or resubmit
 * through its original UI/worker/timer helper. Pending saves remain busy.
 */
lut_durable_manager_ready:
        movm [d2,d3,a2,a3],(sp)
        add -4,sp
        add -20,sp
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov a0,(12,sp)
        mov a1,(16,sp)
        mov (CORE_GLOBAL),a3
        cmp 0,a3
        beq .Lready_original
        mov a3,d0
        add JOB,d0
        mov a1,d1
        cmp d1,d0
        bne .Lready_original
        mov a1,a2
        mov (68,a2),d0
        cmp 0x31544355,d0
        bne .Lready_original
        mov (4,a2),d0
        cmp 0,d0
        bne .Lready_original
        mov (72,a2),d0
        cmp 0,d0
        bne .Lready_original
        mov (0x70a0e9cc),d2
        cmp 2,d2
        beq .Lready_mutation
        cmp 3,d2
        bne .Lready_original
.Lready_mutation:
        mov (24,a2),d0
        cmp d2,d0
        bne .Lready_original
        mov (STATE,a3),d0
        cmp MAGIC,d0
        bne .Lready_original
        mov (STATE+4,a3),d0
        cmp 3,d0
        bne .Lready_original
        mov (STATE+8,a3),d0
        inc d0
        cmp d2,d0
        bne .Lready_original
        mov (36,a2),d3
        cmp 0,d3
        beq .Lready_original
        cmp -1,d3
        beq .Lready_original
        mov (112,a2),d0
        cmp 0,d0
        beq .Lready_first_pending
        cmp RETRY,d0
        bne .Lready_original
        mov (116,a2),d0
        cmp d2,d0
        bne .Lready_original
        mov (124,a2),d0
        cmp d3,d0
        bne .Lready_original
        mov (120,a2),d0
        mov (STATE+24,a3),d1
        cmp d1,d0
        bne .Lready_original
        mov (4,sp),d0
        cmp -12,d0
        beq .Lready_retry
        cmp -15,d0
        beq .Lready_retry
        bra .Lready_original
.Lready_first_pending:
        mov (4,sp),d0
        cmp -15,d0
        bne .Lready_original
        mov (STATE+28,a3),d0
        cmp d3,d0
        bne .Lready_original
        mov (116,a2),d0
        mov (120,a2),d1
        or d1,d0
        mov (124,a2),d1
        or d1,d0
        cmp 0,d0
        bne .Lready_original
.Lready_retry:
        mov RETRY,d0
        mov d0,(112,a2)
        mov d2,(116,a2)
        mov (STATE+24,a3),d0
        mov d0,(120,a2)
        inc d3
        mov d3,(124,a2)
        mov d2,d0
        mov (28,a2),d1
        mov (32,a2),a1
        call original_manager_submit,[d2,d3,a2,a3],20
        call .Lbackoff_arm,[d2,d3,a2,a3],20
        ret [d2,d3,a2,a3],40
.Lready_original:
        mov (4,sp),d0
        mov (8,sp),d1
        mov (12,sp),a0
        mov (16,sp),a1
        add 20,sp
        jmp original_manager_ready_continue

/* No-worker submission failure consumes a native token but leaves no running
 * job/timer/bridge pin. Use a real UI timer (bridge phase4) to retry later.
 * Hold an actual CORE descriptor reference until that timer is removed.
 * A2=job,A3=CORE; private helpers are F0/20. No busy spin or fake completion.
 */
.Lbackoff_arm:
        mov (0x70a0e9c4),d0
        cmp 6,d0
        bne .Lbackoff_noop
        mov (0x70a0e9d0),d0
        cmp -16,d0
        bne .Lbackoff_noop
        mov (4,a2),d0
        cmp 0,d0
        bne .Lbackoff_noop
        mov (72,a2),d0
        cmp 0,d0
        bne .Lbackoff_noop
        mov (104,a2),d0
        cmp 0,d0
        bne .Lbackoff_noop
        mov (108,a2),d0
        cmp 0,d0
        bne .Lbackoff_noop
        mov (112,a2),d0
        cmp RETRY,d0
        bne .Lbackoff_noop
        mov (STATE,a3),d0
        cmp MAGIC,d0
        bne .Lbackoff_noop
        mov (STATE+4,a3),d0
        cmp 3,d0
        bne .Lbackoff_noop
        mov (120,a2),d0
        mov (STATE+24,a3),d1
        cmp d1,d0
        bne .Lbackoff_noop
        mov (0x70a01d48),d0
        mov (88,a2),d1
        cmp d1,d0
        bne .Lbackoff_noop
        mov a2,d0
        call native_timer_lookup,[d2],4
        cmp 0,a0
        bne .Lbackoff_noop
        mov (12,a2),a0
        call lut_session_view_shared,[d2,d3,a2,a3],20
        cmp 2560,d1
        bne .Lbackoff_noop
        mov a3,d1
        add -32,d1
        cmp d1,d0
        bne .Lbackoff_noop
        mov (12,a2),a0
        mov (8,a0),a0
        mov a0,(108,a2)
        mov (a0),a1
        mov (a1),a1
        calls (a1)
        mov a2,d0
        mov 50,d1
        mov lut_durable_backoff_tick,a0
        mov 1,a1
        call native_timer_start,[d2,d3,a2,a3],40
        cmp 0,d0
        bne .Lbackoff_arm_failed
        mov a2,d0
        call native_timer_lookup,[d2],4
        mov a0,(104,a2)
        mov 4,d0
        mov d0,(72,a2)
        mov d0,(0x70a0e9c4)
        clr d0
        mov d0,(0x70a0e9d0)
.Lbackoff_noop:
        ret [d2,d3,a2,a3],20
.Lbackoff_arm_failed:
        call .Lbackoff_drop,[d2,d3,a2,a3],20
        ret [d2,d3,a2,a3],20

lut_durable_backoff_tick:
        movm [d2,d3,a2,a3],(sp)
        add -4,sp
        mov d0,a2
        mov (CORE_GLOBAL),a3
        cmp 0,a3
        beq .Lbackoff_tick_return
        mov a3,d1
        add JOB,d1
        cmp d1,d0
        bne .Lbackoff_tick_return
        mov (72,a2),d0
        cmp 4,d0
        bne .Lbackoff_tick_return
        mov (0x70a01d48),d0
        mov (88,a2),d1
        cmp d1,d0
        bne .Lbackoff_tick_return
        mov a2,d0
        call native_timer_lookup,[d2],4
        cmp 0,a0
        beq .Lbackoff_tick_return
        mov a0,d0
        mov (104,a2),d1
        cmp d1,d0
        bne .Lbackoff_tick_return
        mov (24,a0),d0
        cmp lut_durable_backoff_tick,d0
        bne .Lbackoff_tick_return
        mov a2,d0
        call native_timer_stop,[],4
        clr d0
        mov d0,(104,a2)
        mov d0,(72,a2)
        call .Lbackoff_drop,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lbackoff_fault
        mov (112,a2),d0
        cmp RETRY,d0
        bne .Lbackoff_fault
        mov (STATE,a3),d0
        cmp MAGIC,d0
        bne .Lbackoff_fault
        mov (STATE+4,a3),d0
        cmp 3,d0
        bne .Lbackoff_fault
        mov (120,a2),d0
        mov (STATE+24,a3),d1
        cmp d1,d0
        bne .Lbackoff_fault
        mov (STATE+8,a3),d0
        inc d0
        mov (116,a2),d1
        cmp d1,d0
        bne .Lbackoff_fault
        mov (36,a2),d0
        cmp -1,d0
        beq .Lbackoff_fault
        inc d0
        mov d0,(124,a2)
        mov (116,a2),d0
        mov (28,a2),d1
        mov (32,a2),a1
        call original_manager_submit,[d2,d3,a2,a3],20
        call .Lbackoff_arm,[d2,d3,a2,a3],20
.Lbackoff_tick_return:
        ret [d2,d3,a2,a3],20
.Lbackoff_fault:
        mov -18,d0
        mov d0,(0x70a0e9d0)
        mov d0,(92,a2)
        mov 6,d0
        mov d0,(0x70a0e9c4)
        ret [d2,d3,a2,a3],20

/* Release only the real bridge reference associated with this owned session. */
.Lbackoff_drop:
        mov (108,a2),d0
        cmp 0,d0
        beq .Lbackoff_drop_bad
        mov d0,a0
        mov (a0),d1
        cmp 0x7be2e290,d1
        bne .Lbackoff_drop_bad
        mov (4,a0),d1
        cmp 2,d1
        bcs .Lbackoff_drop_bad
        mov (12,a2),a1
        mov (a1),d1
        cmp 0x314c494c,d1
        bne .Lbackoff_drop_bad
        mov (4,a1),d1
        cmp 1,d1
        bne .Lbackoff_drop_bad
        mov (8,a1),d1
        cmp d1,d0
        bne .Lbackoff_drop_bad
        mov (a0),a1
        mov (4,a1),a1
        calls (a1)
        clr d0
        mov d0,(108,a2)
        ret [d2,d3,a2,a3],20
.Lbackoff_drop_bad:
        mov -18,d0
        ret [d2,d3,a2,a3],20
lut_durable_code_end:
lut_durable_end:

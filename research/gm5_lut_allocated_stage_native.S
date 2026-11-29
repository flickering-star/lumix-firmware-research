/* Explicit lease-backed import. CALL F0/20,A0=owned192-byte LAS1 control.
 * 0magic,4state0fresh/1busy/2candidate/3failed/4released/5cleanup-needed,
 * 8primary error,12root,16format1VLT2Cube,20index,24filecap,28STDchoice;
 * 32..95stage job,96..127work lease,128..159table lease,160/164CPU views,
 * 168/172cleanup statuses,176cancel,180..191reserved.
 * First run requires zero32..175,180..191. Cancel word may be0/1.
 * Candidate retains both leases until explicit release after commit/copy.
 * No global allocation, active-cell publication, SD auto-caller or flash I/O.
 */
        .text
        .am33_2
        .global lut_allocated_stage_run,lut_allocated_stage_release
        .global lut_allocated_stage_cancel,lut_allocated_stage_end
        .extern lut_ram_span,lut_image_lease_open,lut_image_lease_close
        .extern lut_image_view,lut_cube_init,lut_vlt_init,lut_stage_job
        .equ MAGIC,0x3153414c

lut_allocated_stage_run:
        mov a0,a3
        call .Lvalidate,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (4,a3),d0
        cmp 0,d0
        bne .Lbusy
        mov (16,a3),d0
        cmp 1,d0
        bcs .Largs
        cmp 2,d0
        bhi .Largs
        mov (20,a3),d0
        cmp 64,d0
        bcc .Largs
        mov (24,a3),d0
        cmp 1,d0
        bcs .Largs
        cmp 0x800000,d0
        bhi .Largs
        mov (28,a3),d0
        cmp 1,d0
        bhi .Largs
        mov (176,a3),d0
        cmp 1,d0
        bhi .Largs
        mov a3,a0
        add 32,a0
        mov 36,d1
.Lfresh:
        mov (a0),d0
        cmp 0,d0
        bne .Lbusy
        inc4 a0
        sub 1,d1
        bne .Lfresh
        .irp offset,180,184,188
        mov (\offset,a3),d0
        cmp 0,d0
        bne .Lbusy
        .endr
        mov (12,a3),d0
        mov d0,d1
        and 3,d1
        bne .Largs
        mov 128,d1
        call lut_ram_span,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        mov (12,a3),a2
        mov (a2),d0
        cmp 0x3152544c,d0
        beq .Lfat_root
        cmp 0x3158454c,d0
        bne .Largs
        mov 16384,d1
        bra .Lroot_range
.Lfat_root:
        mov 8192,d1
.Lroot_range:
        mov a2,d0
        call lut_ram_span,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        mov d0,d2
        mov d1,d3
        mov a3,d0
        mov 192,d1
        call lut_ram_span,[d2,d3,a2,a3],20
        cmp d3,d0
        bcc .Ldisjoint
        cmp d2,d1
        bhi .Largs
.Ldisjoint:
        mov 1,d0
        mov d0,(4,a3)
        mov (176,a3),d0
        cmp 0,d0
        bne .Lcancel_failed
        mov 32768,d2
        mov (16,a3),d0
        cmp 1,d0
        beq .Lworkspace_size
        mov 524288,d2
.Lworkspace_size:
        mov a3,a0
        add 96,a0
        mov d2,d0
        add 64,d0
        call lut_image_lease_open,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
        mov a3,a0
        add 96,a0
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lview_failed
        add 32,d0
        mov d0,(160,a3)
        mov a3,a0
        add 128,a0
        mov 2348,d0
        call lut_image_lease_open,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
        mov a3,a0
        add 128,a0
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lview_failed
        add 32,d0
        mov d0,(164,a3)
        mov (160,a3),a0
        mov d2,d0
        mov (16,a3),d1
        cmp 1,d1
        beq .Lvlt_init
        call lut_cube_init,[d2,d3,a2,a3],20
        bra .Linitialized
.Lvlt_init:
        call lut_vlt_init,[d2,d3,a2,a3],20
.Linitialized:
        cmp 0,d0
        bne .Lfailed
        mov (176,a3),d0
        mov (160,a3),a0
        mov d0,(40,a0)
        mov 0x3153544c,d0
        mov d0,(32,a3)
        mov (12,a3),d0
        mov d0,(44,a3)
        mov (160,a3),d0
        mov d0,(48,a3)
        mov (164,a3),d0
        mov d0,(52,a3)
        mov (16,a3),d0
        mov d0,(56,a3)
        mov (20,a3),d0
        mov d0,(60,a3)
        mov (24,a3),d0
        mov d0,(64,a3)
        mov (28,a3),d0
        mov d0,(68,a3)
        mov a3,a0
        add 32,a0
        call lut_stage_job,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
        mov (176,a3),d0
        cmp 0,d0
        bne .Lcancel_failed
        mov 2,d0
        mov d0,(4,a3)
        clr d0
        ret [d2,d3,a2,a3],20
.Lview_failed:
        mov -14,d0
        bra .Lfailed
.Lcancel_failed:
        mov -12,d0
.Lfailed:
        mov d0,(8,a3)
        call .Lcleanup,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lcleanup_needed
        mov 3,d0
        mov d0,(4,a3)
        mov (8,a3),d0
        ret [d2,d3,a2,a3],20
.Lcleanup_needed:
        mov 5,d0
        mov d0,(4,a3)
        mov -15,d0
        ret [d2,d3,a2,a3],20
.Largs:
        mov -1,d0
.Lreturn:
        ret [d2,d3,a2,a3],20
.Lbusy:
        mov -2,d0
        ret [d2,d3,a2,a3],20

lut_allocated_stage_release:
        mov a0,a3
        call .Lvalidate,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (4,a3),d0
        cmp 4,d0
        beq .Lreleased
        cmp 2,d0
        beq .Lrelease
        cmp 3,d0
        beq .Lrelease
        cmp 5,d0
        bne .Lbusy
.Lrelease:
        call .Lcleanup,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lcleanup_needed
        mov 4,d0
        mov d0,(4,a3)
.Lreleased:
        clr d0
        ret [d2,d3,a2,a3],20

lut_allocated_stage_cancel:
        mov a0,a3
        call .Lvalidate,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (4,a3),d0
        cmp 1,d0
        bhi .Lbusy
        mov 1,d0
        mov d0,(176,a3)
        mov (4,a3),d0
        cmp 1,d0
        bne .Lreleased
        mov a3,a0
        add 96,a0
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lreleased
        add 72,d0
        mov d0,a0
        mov 1,d0
        mov d0,(a0)
        bra .Lreleased

.Lvalidate:
        mov a3,d0
        and 3,d0
        bne .Largs
        mov a3,d0
        mov 192,d1
        call lut_ram_span,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        mov (a3),d0
        cmp MAGIC,d0
        bne .Largs
        clr d0
        ret [d2,d3,a2,a3],20
.Lcleanup:
        clr d2
        mov a3,a0
        add 128,a0
        mov (a0),d0
        cmp 0,d0
        beq .Ltable_closed
        call lut_image_lease_close,[d2,d3,a2,a3],20
.Ltable_closed:
        mov d0,(172,a3)
        or d0,d2
        cmp 0,d0
        bne .Lwork_close
        mov d0,(164,a3)
.Lwork_close:
        mov a3,a0
        add 96,a0
        mov (a0),d0
        cmp 0,d0
        beq .Lwork_closed
        call lut_image_lease_close,[d2,d3,a2,a3],20
.Lwork_closed:
        mov d0,(168,a3)
        or d0,d2
        cmp 0,d0
        bne .Lcleanup_result
        mov d0,(160,a3)
.Lcleanup_result:
        mov d2,d0
        ret [d2,d3,a2,a3],20
lut_allocated_stage_end:

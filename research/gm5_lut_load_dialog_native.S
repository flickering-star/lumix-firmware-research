/* Explicit Load-from-SD worker, not a boot/insertion or automatic-style hook.
 * CALL F0/20, A0=owned320B LDS1 record. init requires zero320bytes.
 * 0magic,4state0idle/1busy/2list/3candidate/4error/5closed/6cleanup-needed,
 * 8primary error,12profile,16root view,20count,24selected,28cancel,
 * 32..63root lease,64root-release/68stage-release/72lease-release status,
 * 76file cap,80..95reserved,96..287allocated-stage controller,288..319reserved.
 * file(A0,D0index)->D0=80B record or0,D1=status, no body read.
 * select(A0,D0index,D1explicit-STDchoice)->D0status; candidate at embedded LAS1.
 * No registered cell, active style, global context, storage or menu hook.
 */
        .text
        .am33_2
        .global lut_load_dialog_init,lut_load_dialog_open,lut_load_dialog_file
        .global lut_load_dialog_select,lut_load_dialog_cancel
        .global lut_load_dialog_close,lut_load_dialog_end
        .extern lut_ram_span,lut_image_lease_open,lut_image_lease_close,lut_image_view
        .extern lut_sd_filesystem,lut_sd_path_allowed,lut_root_current
        .extern lut_root_init,lut_root_scan,lut_root_release
        .extern lut_exfat_root_init,lut_exfat_root_scan,lut_exfat_root_release
        .extern lut_allocated_stage_run,lut_allocated_stage_cancel,lut_allocated_stage_release
        .equ MAGIC,0x3153444c

lut_load_dialog_init:
        mov a0,a3
        call .Lspan,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov a3,a0
        mov 80,d1
.Lzero:
        mov (a0),d0
        cmp 0,d0
        bne .Lbusy
        inc4 a0
        sub 1,d1
        bne .Lzero
        mov MAGIC,d0
        mov d0,(a3)
        mov -1,d0
        mov d0,(24,a3)
        mov 0x800000,d0
        mov d0,(76,a3)
        clr d0
        ret [d2,d3,a2,a3],20

lut_load_dialog_open:
        mov a0,a3
        call .Lvalidate,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (4,a3),d0
        cmp 0,d0
        bne .Lbusy
        mov (28,a3),d0
        cmp 1,d0
        bhi .Largs
        mov (76,a3),d0
        cmp 1,d0
        bcs .Largs
        cmp 0x800000,d0
        bhi .Largs
        .irp offset,12,16,20
        mov (\offset,a3),d0
        cmp 0,d0
        bne .Lbusy
        .endr
        mov a3,a0
        add 32,a0
        mov 11,d1
.Lroot_fresh:
        mov (a0),d0
        cmp 0,d0
        bne .Lbusy
        inc4 a0
        sub 1,d1
        bne .Lroot_fresh
        mov a3,a0
        add 80,a0
        mov 60,d1
.Lstage_fresh:
        mov (a0),d0
        cmp 0,d0
        bne .Lbusy
        inc4 a0
        sub 1,d1
        bne .Lstage_fresh
        mov 1,d0
        mov d0,(4,a3)
        mov (28,a3),d0
        cmp 0,d0
        bne .Lcancel_failed
        mov a3,a0
        add 32,a0
        mov 16448,d0
        call lut_image_lease_open,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
        mov a3,a0
        add 32,a0
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lview_failed
        add 32,d0
        mov d0,(16,a3)
        mov d0,a0
        add 128,a0
        call lut_sd_filesystem,[d2,d3,a2,a3],20
        cmp 1,d0
        beq .Lprofile
        cmp 2,d0
        bne .Lfailed
.Lprofile:
        mov d0,(12,a3)
        mov (16,a3),a0
        mov 16384,d0
        mov (12,a3),d1
        cmp 1,d1
        bne .Lexfat_init
        call lut_root_init,[d2,d3,a2,a3],20
        bra .Lroot_initialized
.Lexfat_init:
        call lut_exfat_root_init,[d2,d3,a2,a3],20
.Lroot_initialized:
        cmp 0,d0
        bne .Lfailed
        mov (28,a3),d0
        mov (16,a3),a0
        mov d0,(68,a0)
        mov 16384,d0
        mov (12,a3),d1
        cmp 1,d1
        bne .Lexfat_scan
        call lut_root_scan,[d2,d3,a2,a3],20
        bra .Lscanned
.Lexfat_scan:
        call lut_exfat_root_scan,[d2,d3,a2,a3],20
.Lscanned:
        cmp 0,d0
        bne .Lfailed
        mov (28,a3),d0
        cmp 0,d0
        bne .Lcancel_failed
        mov (16,a3),a0
        mov (8,a0),d0
        mov d0,(20,a3)
        mov 2,d0
        mov d0,(4,a3)
        clr d0
        ret [d2,d3,a2,a3],20

lut_load_dialog_file:
        mov a0,a3
        mov d0,d3
        call .Lfile,[d2,d3,a2,a3],20
        ret [d2,d3,a2,a3],20
.Lfile:
        call .Lvalidate,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfile_error
        mov (4,a3),d0
        cmp 2,d0
        bne .Lfile_busy
        mov (28,a3),d0
        cmp 0,d0
        bne .Lfile_cancel
        mov (20,a3),d0
        cmp 64,d0
        bhi .Lfile_bad
        cmp d0,d3
        bcc .Lfile_bad
        mov a3,a0
        add 32,a0
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lfile_bad
        add 32,d0
        mov (16,a3),d1
        cmp d1,d0
        bne .Lfile_bad
        mov d0,a2
        mov (4,a2),d0
        cmp 2,d0
        bne .Lfile_bad
        mov (28,a2),d0
        cmp 0,d0
        bne .Lfile_busy
        mov (8,a2),d0
        mov (20,a3),d1
        cmp d1,d0
        bne .Lfile_bad
        mov (12,a3),d0
        cmp 1,d0
        beq .Lfile_fat
        cmp 2,d0
        bne .Lfile_bad
        mov (a2),d0
        cmp 0x3158454c,d0
        bne .Lfile_bad
        mov 9728,d2
        bra .Lfile_current
.Lfile_fat:
        mov (a2),d0
        cmp 0x3152544c,d0
        bne .Lfile_bad
        mov 1024,d2
.Lfile_current:
        call lut_root_current,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfile_error
        mov 80,d1
        mul d3,d1
        add d1,d2
        add d2,a2
        mov (a2),d0
        cmp 0,d0
        bne .Lfile_bad
        mov (12,a2),d0
        cmp 0x31444146,d0
        bne .Lfile_bad
        mov (76,a2),d0
        cmp 0,d0
        bne .Lfile_bad
        mov a2,a0
        add 16,a0
        mov 1,d0
        call lut_sd_path_allowed,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfile_error
        mov a2,d0
        clr d1
        ret [d2,d3,a2,a3],20
.Lfile_busy:
        mov -2,d0
        bra .Lfile_error
.Lfile_cancel:
        mov -12,d0
        bra .Lfile_error
.Lfile_bad:
        mov -1,d0
.Lfile_error:
        mov d0,d1
        clr d0
        ret [d2,d3,a2,a3],20

lut_load_dialog_select:
        cmp 1,d1
        bhi .Largs
        mov a0,a3
        mov d0,d3
        mov d1,d2
        call .Lfile,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lselected
        mov d1,d0
        ret [d2,d3,a2,a3],20
.Lselected:
        mov d0,a2
        mov d3,(24,a3)
        mov 1,d0
        mov d0,(4,a3)
        mov 0x3153414c,d0
        mov d0,(96,a3)
        mov (16,a3),d0
        mov d0,(108,a3)
        mov d3,(116,a3)
        mov (76,a3),d0
        mov d0,(120,a3)
        mov d2,(124,a3)
        add 19,a2
        mov 9,d1
.Lextension:
        movbu (a2),d0
        cmp 46,d0
        beq .Lextension_found
        inc a2
        sub 1,d1
        bne .Lextension
        mov -1,d0
        bra .Lfailed
.Lextension_found:
        movbu (1,a2),d0
        or 32,d0
        cmp 99,d0
        beq .Lcube
        mov 1,d0
        bra .Lformat
.Lcube:
        mov 2,d0
.Lformat:
        mov d0,(112,a3)
        mov (28,a3),d0
        mov d0,(272,a3)
        mov a3,a0
        add 96,a0
        call lut_allocated_stage_run,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lfailed
        mov (28,a3),d0
        cmp 0,d0
        bne .Lcancel_failed
        mov 3,d0
        mov d0,(4,a3)
        clr d0
        ret [d2,d3,a2,a3],20

lut_load_dialog_cancel:
        mov a0,a3
        call .Lvalidate,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (4,a3),d0
        cmp 2,d0
        bhi .Lbusy
        mov 1,d0
        mov d0,(28,a3)
        mov (4,a3),d0
        cmp 1,d0
        bne .Ldone
        mov (16,a3),a0
        cmp 0,a0
        beq .Lcancel_stage
        mov (a0),d0
        cmp 0x3152544c,d0
        beq .Lcancel_root
        cmp 0x3158454c,d0
        bne .Lcancel_stage
.Lcancel_root:
        mov 1,d0
        mov d0,(68,a0)
.Lcancel_stage:
        mov (96,a3),d0
        cmp 0x3153414c,d0
        bne .Ldone
        mov a3,a0
        add 96,a0
        call lut_allocated_stage_cancel,[d2,d3,a2,a3],20
        bra .Ldone

lut_load_dialog_close:
        mov a0,a3
        call .Lvalidate,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (4,a3),d0
        cmp 5,d0
        beq .Ldone
        cmp 6,d0
        bhi .Largs
        cmp 1,d0
        beq .Lbusy
        call .Lcleanup,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lcleanup_needed
        mov 5,d0
        mov d0,(4,a3)
.Ldone:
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
        mov 4,d0
        mov d0,(4,a3)
        mov (8,a3),d0
        ret [d2,d3,a2,a3],20
.Lcleanup_needed:
        mov 6,d0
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

.Lspan:
        mov a3,d0
        and 3,d0
        bne .Largs
        mov a3,d0
        mov 320,d1
        call lut_ram_span,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        clr d0
        ret [d2,d3,a2,a3],20
.Lvalidate:
        call .Lspan,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lreturn
        mov (a3),d0
        cmp MAGIC,d0
        bne .Largs
        clr d0
        ret [d2,d3,a2,a3],20
.Lcleanup:
        clr d3
        mov (96,a3),d0
        cmp 0,d0
        beq .Lstage_cleaned
        mov a3,a0
        add 96,a0
        call lut_allocated_stage_release,[d2,d3,a2,a3],20
.Lstage_cleaned:
        mov d0,(68,a3)
        or d0,d3
        mov (16,a3),a0
        cmp 0,a0
        beq .Lclose_root_lease
        mov (a0),d0
        cmp 0x3152544c,d0
        beq .Lrelease_fat
        cmp 0x3158454c,d0
        bne .Lclose_root_lease
        call lut_exfat_root_release,[d2,d3,a2,a3],20
        bra .Lroot_released
.Lrelease_fat:
        call lut_root_release,[d2,d3,a2,a3],20
.Lroot_released:
        mov d0,(64,a3)
        or d0,d3
        cmp 0,d0
        bne .Lcleanup_result
.Lclose_root_lease:
        mov (32,a3),d0
        cmp 0,d0
        beq .Llease_closed
        mov a3,a0
        add 32,a0
        call lut_image_lease_close,[d2,d3,a2,a3],20
.Llease_closed:
        mov d0,(72,a3)
        or d0,d3
        cmp 0,d0
        bne .Lcleanup_result
        mov d0,(16,a3)
        mov d0,(20,a3)
.Lcleanup_result:
        mov d3,d0
        ret [d2,d3,a2,a3],20
lut_load_dialog_end:

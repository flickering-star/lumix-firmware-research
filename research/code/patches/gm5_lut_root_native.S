/* Explicit FAT32/exFAT root-only LUT scan. No startup/insertion/UI hook.
 * init(A0=aligned owned8192bytes,D0=capacity), scan(same), release(A0).
 * All direct CALL [d2,d3,a2,a3],20. Scan adds20 stack locals.
 * Header: magic,status(0idle/1busy/2complete/3error),count,entries,
 * profile,nativeError,reserved,held(1query/2drive),generation,volume,
 * cluster,baseSector,sectorOffset,entryOffset,lastLBA,cacheValid,
 * visitedCount,cancelFlag,readCount,result. FS192@128,decoder80@320,
 * response8@400,sector512@512,candidates64*80@1024,visited256*4@6144.
 * Count is published only with status2; errors clear count. Failed semaphore
 * releases preserve ownership bits: explicit release must succeed before reuse.
 * Native semaphore, sector read, FAT next and cluster conversion code reused.
 * Never obtains/closes a shared directory handle or writes a card/flash.
 * EXFAT_ROOT selects a separate16384-byte context: decoder8272@320,
 * response@8640,sector@9216,candidates@9728,visited@14848. The FAT build
 * remains byte-identical. See the independent exFAT builder/verification.
 */
        .text
        .am33_2
        .global lut_root_init,lut_root_scan,lut_root_release,lut_root_code_end
        .extern lut_sd_filesystem,root_decoder_init,root_decoder_feed
        .extern native_sem_wait,native_sem_signal,native_sector_read
        .extern native_fat_next,native_cluster_sector,native_memcpy
        .ifdef EXFAT_ROOT
        .global lut_exfat_root_init,lut_exfat_root_scan,lut_exfat_root_release,lut_exfat_root_code_end
        .set lut_exfat_root_init,lut_root_init
        .set lut_exfat_root_scan,lut_root_scan
        .set lut_exfat_root_release,lut_root_release
        .set lut_exfat_root_code_end,lut_root_code_end
        .equ ROOT_MAGIC,0x3158454c
        .equ ROOT_BYTES,16384
        .equ ROOT_WORDS,4096
        .equ ROOT_PROFILE,2
        .equ ROOT_FORMAT,8
        .equ ROOT_CLUSTER_FIELD,0x98
        .equ ROOT_EOF,0xffffffff
        .equ ROOT_RESPONSE,8640
        .equ ROOT_SECTOR,9216
        .equ ROOT_FILES,9728
        .equ ROOT_VISITED,14848
        .else
        .equ ROOT_MAGIC,0x3152544c
        .equ ROOT_BYTES,8192
        .equ ROOT_WORDS,2048
        .equ ROOT_PROFILE,1
        .equ ROOT_FORMAT,4
        .equ ROOT_CLUSTER_FIELD,0x64
        .equ ROOT_EOF,0x0fffffff
        .equ ROOT_RESPONSE,400
        .equ ROOT_SECTOR,512
        .equ ROOT_FILES,1024
        .equ ROOT_VISITED,6144
        .endif

lut_root_init:
        cmp ROOT_BYTES,d0
        bcs .Lbad_init
        cmp 0,a0
        beq .Lbad_init
        mov a0,d0
        and 3,d0
        bne .Lbad_init
        mov (a0),d1
        cmp ROOT_MAGIC,d1
        bne .Lfresh_init
        mov (28,a0),d1
        cmp 0,d1
        bne .Lbusy_init
        mov (4,a0),d1
        cmp 1,d1
        beq .Lbusy_init
.Lfresh_init:
        mov a0,a2
        mov ROOT_WORDS,d1
.Linit:
        mov d0,(a0)
        inc4 a0
        sub 1,d1
        bne .Linit
        mov ROOT_MAGIC,d1
        mov d1,(a2)
        ret [d2,d3,a2,a3],20
.Lbad_init:
        mov -1,d0
        ret [d2,d3,a2,a3],20
.Lbusy_init:
        mov -2,d0
        ret [d2,d3,a2,a3],20

lut_root_scan:
        cmp ROOT_BYTES,d0
        bcs .Lbad_scan
        cmp 0,a0
        beq .Lbad_scan
        mov a0,d0
        and 3,d0
        bne .Lbad_scan
        mov (a0),d0
        cmp ROOT_MAGIC,d0
        bne .Lbad_scan
        mov (28,a0),d0
        cmp 0,d0
        bne .Lbusy_scan
        mov (4,a0),d0
        cmp 1,d0
        beq .Lbusy_scan
        mov a0,a2
        add -20,sp
        clr d0
        .irp offset,8,12,16,20,24,32,36,40,44,48,52,56,60,64,72,76
        mov d0,(\offset,a2)
        .endr
        mov 1,d0
        mov d0,(4,a2)
        mov (68,a2),d0
        cmp 0,d0
        bne .Lcancel
        mov 0x1007,d0
        call native_sem_wait,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lwait_failed
        mov 1,d0
        mov d0,(28,a2)
        mov a2,a0
        add 128,a0
        call lut_sd_filesystem,[d2,d3,a2,a3],20
        mov d0,(16,a2)
        cmp ROOT_PROFILE,d0
        beq .Lfs_ready
        mov (132,a2),d0
        mov d0,(20,a2)
        mov -3,d2
        jmp .Labort
.Lfs_ready:
        mov (136,a2),a3
        mov a3,(36,a2)
        mov 0x100b,d0
        call native_sem_wait,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lwait_failed
        mov 3,d0
        mov d0,(28,a2)
        movhu (0xebe,a3),d0
        mov d0,(32,a2)
        call .Lcard_check,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lcard_failed
        mov (ROOT_CLUSTER_FIELD,a3),d0
        mov d0,(40,a2)
        mov d0,(ROOT_VISITED,a2)
        mov 1,d0
        mov d0,(64,a2)
        mov (40,a2),d0
        mov a3,a0
        call native_cluster_sector,[d2,d3],8
        cmp -1,d0
        beq .Lchain_error
        mov d0,(44,a2)
        mov a2,a0
        add 320,a0
        call root_decoder_init,[d2,d3,a2,a3],20
        jmp .Lread_sector
.Lnext_sector:
        mov (68,a2),d0
        cmp 0,d0
        bne .Lcancel
        mov 0x100b,d0
        call native_sem_wait,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lwait_failed
        mov 3,d0
        mov d0,(28,a2)
.Lread_sector:
        call .Lcard_check,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lcard_failed
        mov (44,a2),d0
        mov (48,a2),d1
        add d1,d0
        mov (0xc0,a3),d1
        cmp d1,d0
        bcs .Lchain_error
        mov (0xc4,a3),d1
        cmp d1,d0
        bcc .Lchain_error
        mov d0,(4,sp)
        mov d0,(56,a2)
        mov 1,d0
        movhu d0,(8,sp)
        clr d0
        movhu d0,(12,sp)
        movhu d0,(16,sp)
        mov a2,a0
        add ROOT_SECTOR,a0
        mov a2,a1
        add ROOT_RESPONSE,a1
        mov 1,d1
        call native_sector_read,[d2,d3,a2,a3],40
        exthu d0
        cmp 0,d0
        bne .Lread_failed
        movhu (ROOT_RESPONSE,a2),d0
        cmp 0x1000,d0
        bne .Lread_failed
        movhu (ROOT_RESPONSE+2,a2),d0
        cmp 0,d0
        bne .Lread_failed
        mov (ROOT_RESPONSE+4,a2),d0
        cmp 512,d0
        bne .Lread_failed
        mov (72,a2),d0
        inc d0
        mov d0,(72,a2)
        mov 1,d0
        mov d0,(60,a2)
        clr d0
        mov d0,(52,a2)
        call .Lcard_check,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lcard_failed
.Lentry:
        mov (68,a2),d0
        cmp 0,d0
        bne .Lcancel
        mov (12,a2),d0
        cmp 4096,d0
        bcc .Llimit
        inc d0
        mov d0,(12,a2)
        mov a2,a0
        add 320,a0
        mov a2,a1
        add ROOT_SECTOR,a1
        mov (52,a2),d0
        add d0,a1
        call root_decoder_feed,[d2,d3,a2,a3],20
        cmp 2,d0
        beq .Lsuccess
        cmp 1,d0
        beq .Lcandidate
        cmp 0,d0
        bne .Lchain_error
        bra .Ladvance
.Lcandidate:
        mov a3,(24,a2)
        mov (8,a2),d3
        cmp 64,d3
        bcc .Llimit
        mov a2,a3
        add ROOT_FILES,a3
.Lduplicate_loop:
        cmp 0,d3
        beq .Lappend
        mov a2,a0
        add 336,a0
        mov a3,a1
        add 16,a1
        call .Lname_equal,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lduplicate
        add 80,a3
        sub 1,d3
        bra .Lduplicate_loop
.Lappend:
        mov a3,a0
        mov a2,a1
        add 320,a1
        mov 80,d0
        call native_memcpy,[a2,a3],8
        mov (8,a2),d0
        inc d0
        mov d0,(8,a2)
        mov (24,a2),a3
        clr d0
        mov d0,(24,a2)
.Ladvance:
        mov (52,a2),d0
        add 32,d0
        mov d0,(52,a2)
        cmp 512,d0
        bcs .Lentry
        mov (48,a2),d0
        inc d0
        mov d0,(48,a2)
        mov (32,a3),d1
        cmp d1,d0
        bcs .Lunlock_sector
        mov a3,a0
        mov (40,a2),d0
        call native_fat_next,[d2,d3,a2,a3],36
        cmp ROOT_EOF,d0
        beq .Lsuccess
        mov d0,(20,a2)
        cmp 2,d0
        bcs .Lchain_error
        mov (0xaa0,a3),d1
        cmp d1,d0
        bcc .Lchain_error
        mov d0,d3
        mov (64,a2),d1
        cmp 256,d1
        bcc .Llimit
        mov a2,a0
        add ROOT_VISITED,a0
.Lvisited:
        cmp 0,d1
        beq .Lnew_cluster
        mov (a0),d0
        cmp d3,d0
        beq .Lchain_error
        inc4 a0
        sub 1,d1
        bra .Lvisited
.Lnew_cluster:
        mov d3,(a0)
        mov d3,(40,a2)
        mov (64,a2),d0
        inc d0
        mov d0,(64,a2)
        mov (36,a2),a3
        mov a3,a0
        mov d3,d0
        call native_cluster_sector,[d2,d3],8
        cmp -1,d0
        beq .Lchain_error
        mov d0,(44,a2)
        clr d0
        mov d0,(48,a2)
        mov d0,(20,a2)
.Lunlock_sector:
        mov 0x100b,d0
        call native_sem_signal,[d2,d3,a2],16
        cmp 0,d0
        bne .Lunlock_failed
        mov 1,d0
        mov d0,(28,a2)
        jmp .Lnext_sector
.Lsuccess:
        .ifdef EXFAT_ROOT
        mov (320,a2),d0
        cmp 0,d0
        bne .Lchain_error
        .endif
        clr d2
        bra .Labort
.Lwait_failed:
        mov d0,(20,a2)
        mov -5,d2
        bra .Labort
.Lunlock_failed:
        mov d0,(20,a2)
        mov -5,d2
        bra .Lfinal
.Lread_failed:
        mov d0,(20,a2)
        mov -6,d2
        bra .Labort
.Lcard_failed:
        mov -4,d2
        bra .Labort
.Lchain_error:
        mov -7,d2
        bra .Labort
.Llimit:
        mov -8,d2
        bra .Labort
.Lcancel:
        mov -9,d2
        bra .Labort
.Lduplicate:
        mov -10,d2
.Labort:
        mov a2,a0
        call lut_root_release,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lfinal
        mov -5,d2
.Lfinal:
        mov d2,(76,a2)
        cmp 0,d2
        beq .Lpublish
        clr d0
        mov d0,(8,a2)
        mov 3,d0
        bra .Lstatus
.Lpublish:
        mov 2,d0
.Lstatus:
        mov d0,(4,a2)
        mov d2,d0
        ret [d2,d3,a2,a3],40
.Lbad_scan:
        mov -1,d0
        ret [d2,d3,a2,a3],20
.Lbusy_scan:
        mov -2,d0
        ret [d2,d3,a2,a3],20

/* A2=context,A3=mounted volume. No small loads into address registers. */
.Lcard_check:
        movbu (0x98e41f0c),d0
        cmp 5,d0
        bne .Lcard_bad
        movhu (a3),d0
        cmp 0,d0
        bne .Lcard_bad
        movhu (4,a3),d0
        cmp 1,d0
        bne .Lcard_bad
        movhu (6,a3),d0
        cmp 2,d0
        bne .Lcard_bad
        movhu (0x48,a3),d0
        cmp ROOT_FORMAT,d0
        bne .Lcard_bad
        movhu (0x1c,a3),d0
        cmp 512,d0
        bne .Lcard_bad
        movhu (0xebe,a3),d0
        mov (32,a2),d1
        cmp d1,d0
        bne .Lcard_bad
        mov (32,a3),d0
        cmp 1,d0
        bcs .Lcard_bad
        cmp 128,d0
        bhi .Lcard_bad
        mov d0,d1
        sub 1,d1
        and d1,d0
        bne .Lcard_bad
        ret [d2,d3,a2,a3],20
.Lcard_bad:
        mov -4,d0
        ret [d2,d3,a2,a3],20

.Lname_equal:
        mov 20,d2
.Lname_loop:
        movbu (a0),d0
        movbu (a1),d1
        cmp 65,d0
        bcs .Lname_right
        cmp 90,d0
        bhi .Lname_right
        or 32,d0
.Lname_right:
        cmp 65,d1
        bcs .Lname_compare
        cmp 90,d1
        bhi .Lname_compare
        or 32,d1
.Lname_compare:
        cmp d1,d0
        bne .Lname_different
        cmp 0,d0
        beq .Lname_same
        inc a0
        inc a1
        sub 1,d2
        bne .Lname_loop
.Lname_different:
        clr d0
        ret [d2,d3,a2,a3],20
.Lname_same:
        mov 1,d0
        ret [d2,d3,a2,a3],20

lut_root_release:
        cmp 0,a0
        beq .Lrelease_bad
        mov a0,d0
        and 3,d0
        bne .Lrelease_bad
        mov (a0),d0
        cmp ROOT_MAGIC,d0
        bne .Lrelease_bad
        mov a0,a2
        mov (28,a2),d0
        and 2,d0
        beq .Lrelease_query
        mov 0x100b,d0
        call native_sem_signal,[d2,d3,a2],16
        cmp 0,d0
        bne .Lrelease_failed
        mov (28,a2),d0
        and -3,d0
        mov d0,(28,a2)
.Lrelease_query:
        mov (28,a2),d0
        and 1,d0
        beq .Lrelease_ok
        mov 0x1007,d0
        call native_sem_signal,[d2,d3,a2],16
        cmp 0,d0
        bne .Lrelease_failed
        clr d0
        mov d0,(28,a2)
.Lrelease_ok:
        clr d0
        ret [d2,d3,a2,a3],20
.Lrelease_failed:
        mov d0,(20,a2)
        mov -5,d0
        ret [d2,d3,a2,a3],20
.Lrelease_bad:
        mov -1,d0
        ret [d2,d3,a2,a3],20
lut_root_code_end:

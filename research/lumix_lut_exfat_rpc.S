/* Explicit exFAT Load/Cleanup RPC over the original directory-query transport.
 * Client: CALL F0/20, A0=owned aligned16384-byte LEX1 root,D0=capacity.
 * Only one original dispatcher table entry changes. Ordinary command26
 * requests jump to their complete original case; no worker prefix is edited.
 * The new selector enters the original argument-unpacking ABI and calls this
 * server in the original CPU1 filesystem worker. No boot/card-insertion hook.
 * Root reserved80..127: magic,phase,op,capacity,20Bquery,three outputs.
 */
        .text
        .am33_2
        .global lut_exfat_rpc_scan,lut_exfat_rpc_release
        .global lut_exfat_rpc_case26,lut_exfat_rpc_server,lut_exfat_rpc_unused_callback
        .global lut_exfat_rpc_end
        .extern native_drive_get,native_directory_query,original_query_case,original_query_done
        .extern root_scan,root_release
        .equ ROOT_MAGIC,0x3158454c
        .equ RPC_MAGIC,0x3250524c
        .equ REQUEST,0x3251524c

lut_exfat_rpc_scan:
        cmp 16384,d0
        bcs .Largs
        mov 1,d2
        bra .Lclient
lut_exfat_rpc_release:
        mov 2,d2
.Lclient:
        mov a0,a3
        call .Lspan,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Largs
        mov (0x8050),d0
        cmp 0,d0
        bne .Largs
        mov (a3),d0
        cmp ROOT_MAGIC,d0
        bne .Largs
        cmp 2,d2
        bne .Lprepare
        mov (28,a3),d0
        cmp 0,d0
        beq .Lok
.Lprepare:
        mov RPC_MAGIC,d0
        mov d0,(80,a3)
        mov d2,(88,a3)
        mov 16384,d0
        mov d0,(92,a3)
        mov -30,d0
        mov d0,(76,a3)
        mov .Lroot_path,d0
        mov d0,(96,a3)
        mov 0x00010003,d0
        mov d0,(100,a3)
        clr d0
        mov d0,(104,a3)
        mov d0,(116,a3)
        mov d0,(120,a3)
        mov d0,(124,a3)
        mov lut_exfat_rpc_unused_callback,d0
        mov d0,(108,a3)
        mov a3,(112,a3)
        mov 1,d0
        mov d0,(84,a3)
        add -24,sp
        mov sp,a0
        add 20,a0
        clr d0
        call native_drive_get,[],4
        cmp 0,d0
        bne .Ltransport
        clr d0
        mov d0,(4,sp)
        mov a3,d0
        add 120,d0
        mov d0,(8,sp)
        add 4,d0
        mov d0,(12,sp)
        mov (20,sp),a0
        mov a3,a1
        add 96,a1
        mov a3,d1
        add 116,d1
        mov REQUEST,d0
        call native_directory_query,[d2,a2],80
.Ltransport:
        cmp 0,d0
        bne .Ltransport_failed
        mov (80,a3),d0
        cmp RPC_MAGIC,d0
        bne .Ltransport_failed
        mov (84,a3),d0
        cmp 3,d0
        bne .Ltransport_failed
        mov (116,a3),d0
        cmp 1,d0
        bne .Ltransport_failed
        mov 4,d0
        mov d0,(84,a3)
        mov (76,a3),d0
        ret [d2,d3,a2,a3],44
.Ltransport_failed:
        mov -30,d0
        ret [d2,d3,a2,a3],44
.Lok:
        clr d0
        ret [d2,d3,a2,a3],20
.Largs:
        mov -1,d0
        ret [d2,d3,a2,a3],20

/* Original dispatcher CALL F0/40 is already active. The original case
 * overwrites scratchD0 before using it; fallback keeps its entire code.
 * Private requests use the exact original case's argument unpacking. */
lut_exfat_rpc_case26:
        mov (48,a0),d0
        cmp REQUEST,d0
        beq .Lown_case
        jmp original_query_case
.Lown_case:
        mov 28,a3
        add a0,a3
        mov (a3),d3
        mov (8,a3),a2
        mov (4,a3),a1
        mov a2,(4,sp)
        mov (12,a3),a2
        mov a2,(8,sp)
        mov (16,a3),a2
        mov a2,(12,sp)
        mov (24,a3),a2
        mov (20,a3),d0
        mov a2,(16,sp)
        movhu (12,a0),d2
        movhu (4,a0),d1
        exth d2
        mov d2,(20,sp)
        mov d3,a0
        call lut_exfat_rpc_server,[d2,d3,a2,a3],96
        jmp original_query_done

lut_exfat_rpc_server:
        cmp REQUEST,d0
        bne .Lserver_bad
        cmp 0,a1
        beq .Lserver_bad
        mov (16,a1),a3
        mov a3,a0
        call .Lspan,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lserver_bad
        mov (0x8050),d0
        cmp 1,d0
        bne .Lserver_bad
        mov (a3),d0
        cmp ROOT_MAGIC,d0
        bne .Lserver_bad
        mov (80,a3),d0
        cmp RPC_MAGIC,d0
        bne .Lserver_bad
        mov (84,a3),d0
        cmp 1,d0
        bne .Lserver_bad
        mov (92,a3),d0
        cmp 16384,d0
        bne .Lserver_bad
        mov (88,a3),d2
        cmp 1,d2
        beq .Lserver_valid
        cmp 2,d2
        bne .Lserver_bad
.Lserver_valid:
        mov 2,d0
        mov d0,(84,a3)
        mov a3,a0
        mov 16384,d0
        cmp 2,d2
        beq .Lrelease
        call root_scan,[d2,d3,a2,a3],20
        bra .Lserver_result
.Lrelease:
        call root_release,[d2,d3,a2,a3],20
.Lserver_result:
        mov d0,(76,a3)
        mov (0x8050),d0
        mov (100,sp),a0
        mov d0,(a0)
        mov 3,d0
        mov d0,(84,a3)
        clr d0
        ret [d2,d3,a2,a3],96
.Lserver_bad:
        mov 0xa401,d0
        ret [d2,d3,a2,a3],96

.Lspan:
        mov a0,d0
        mov d0,d1
        and 3,d1
        bne .Lspan_bad
        cmp 0xb3400000,d0
        bcs .Lspan_bad
        add 16384,d0
        bcs .Lspan_bad
        cmp 0xb8600000,d0
        bhi .Lspan_bad
        mov 1,d0
        ret [d2,d3,a2,a3],20
.Lspan_bad:
        clr d0
        ret [d2,d3,a2,a3],20
lut_exfat_rpc_unused_callback:
        clr d0
        retf [],0
        .balign 4
.Lroot_path:
        .asciz "\\"
lut_exfat_rpc_end:

/* Original mutable picture-UI table remains the default before the lazy
 * menu allocation. Once published, all original readers/writers resolve the
 * complete copied table plus the appended65:24 JPEG records. A restored0500
 * aspect requests the SAME guarded lazy allocation at its first UI lookup;
 * no startup entry, SD read or alternate heap is added. Failure stays on the
 * stock table; the two lookup-entry adapters then normalize only new IDs.
 * CALL []/0 ->A0base. D0/D1/A1 are scratch; the instruction-site
 * adapters preserve native registers and the displaced operation's PSW.
 */
        .text
        .am33_2
        .global aspect_65_picture_records
        .global aspect_65_picture_records_code_end
        .extern aspect_65_menu_list
aspect_65_picture_records:
        mov (0x70a0c6ac),a0
        cmp 0,a0
        bne .Lvalidate
        movhu (0x701ad60e),d0
        cmp 0x500,d0
        bne .Lfallback
        /* The normal list helper refuses uninitialized/foreign descriptors,
         * CPU1 and exhausted heaps. Preserve this caller's fast return link. */
        movm [other],(sp)
        mov 0x70a0c688,a0
        call aspect_65_menu_list,[d2,d3,a2,a3],20
        movm (sp),[other]
        mov (0x70a0c6ac),a0
.Lvalidate:
        mov a0,d0
        and 3,d0
        bne .Lfallback
        mov a0,d0
        cmp 0x7089fad0,d0
        bcs .Lfallback
        cmp 0x709f7c3c,d0
        bhi .Lfallback
        mov (a0),d0
        cmp 0x35365341,d0
        bne .Lfallback
        mov (4,a0),d0
        mov a0,d1
        cmp d1,d0
        bne .Lfallback
        mov (8,a0),d0
        cmp 640,d0
        bne .Lfallback
        mov (12,a0),d0
        cmp 48,d0
        bne .Lfallback
        mov (64,a0),d0
        cmp 0xcac9acbe,d0
        bne .Lfallback
        add 80,a0
        retf [],0
.Lfallback:
        mov 0x70a7d094,a0
        retf [],0

/* A failed lazy allocation must not turn an otherwise recognized new ID
 * into indexffff and an out-of-bounds stock-table access. On that refusal
 * alone, UI labels/dimensions temporarily use corresponding4:3 records.
 * Capture geometry and the saved0500 aspect are not changed. */
        .global aspect_65_record_lookup
        .global aspect_65_record_dimensions
        .extern record_lookup_resume,record_dimensions_resume
aspect_65_record_lookup:
        add -28,sp
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov a0,(12,sp)
        mov a1,(16,sp)
        mov psw,d0
        mov d0,(20,sp)
        mov mdr,d0
        mov d0,(24,sp)
        call aspect_65_picture_records,[],0
        mov a0,d0
        cmp 0x70a7d094,d0
        bne .Llookup_restore
        movhu (0x701ad60e),d0
        cmp 0x0500,d0
        bne .Llookup_restore
        mov (4,sp),d0
        mov d0,d1
        and 0x7fff,d1
        cmp 0x0510,d1
        beq .Llarge
        cmp 0x050b,d1
        beq .Lmedium
        cmp 0x0502,d1
        bne .Llookup_restore
        mov 0x010a,d1
        bra .Lmap
.Llarge:
        mov 0x011b,d1
        bra .Lmap
.Lmedium:
        mov 0x0114,d1
.Lmap:
        and 0x8000,d0
        or d1,d0
        mov d0,(4,sp)
.Llookup_restore:
        mov (20,sp),d0
        mov d0,psw
        mov (24,sp),d0
        mov d0,mdr
        mov (4,sp),d0
        mov (8,sp),d1
        mov (12,sp),a0
        mov (16,sp),a1
        add 28,sp
        mov d0,d2
        mov 65535,d3
        jmp record_lookup_resume
aspect_65_record_dimensions:
        add -28,sp
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov a0,(12,sp)
        mov a1,(16,sp)
        mov psw,d0
        mov d0,(20,sp)
        mov mdr,d0
        mov d0,(24,sp)
        call aspect_65_picture_records,[],0
        mov a0,d0
        cmp 0x70a7d094,d0
        bne .Ldimensions_restore
        movhu (0x701ad60e),d0
        cmp 0x0500,d0
        bne .Ldimensions_restore
        mov (4,sp),d0
        exthu d0
        cmp 0x0500,d0
        bne .Ldimensions_restore
        mov 0x0100,d0
        mov d0,(4,sp)
.Ldimensions_restore:
        mov (20,sp),d0
        mov d0,psw
        mov (24,sp),d0
        mov d0,mdr
        mov (4,sp),d0
        mov (8,sp),d1
        mov (12,sp),a0
        mov (16,sp),a1
        add 28,sp
        clr d2
        movbu d2,(sp)
        clr d3
        exthu d0
        jmp record_dimensions_resume
aspect_65_picture_records_code_end:

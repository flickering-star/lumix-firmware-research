"""Checked GM1 adapters to GM5's single4568-byte owned frame layout.

Original sources remain immutable evidence. Capture/Apply/Retire state machines
are reused; only owned views/Open/Close and frame-child enumeration change.
"""
from pathlib import Path

from gm1_lut_worker_sources import replace

JOB=Path('research/gm1_lut_job_snapshot.S')
CELLS=Path('research/gm1_lut_cell_requests.S')
SHARED=Path('research/gm5_lut_processing_snapshot_native.S')


def job_source():
    text=JOB.read_text()
    text=replace(text,'table LIL1[0..31], scratch LIL1[32..63]',
        'single frame LIL1[0..31], reserved zero[32..63]')
    text=replace(text,''' * Native retained children use2348B table/4568B scratch requests; these
 * select the existing adjacent pool. Source may close after Capture.''',
        ''' * One4568B child uses the same32prefix/4504body/32suffix as GM5.
 * Body table+32/2284B, scratch+2316/2188B. Source may close after Capture.''')
    text=replace(text,'''        mov (24,a3),d0
        cmp 2348,d0
        bne .Lview_bad
        mov (56,a3),d0
        cmp 4568,d0
        bne .Lview_bad
        mov a3,a0
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lview_bad
        mov d0,(4,sp)
        mov a3,a0
        add 32,a0
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lview_bad
        mov d0,(8,sp)''', '''        mov a3,a0
        add 32,a0
        mov 8,d1
.Lreserved_zero:
        mov (a0),d0
        cmp 0,d0
        bne .Lview_bad
        inc4 a0
        sub 1,d1
        bne .Lreserved_zero
        mov a3,a0
        call lut_gm1_packed_frame_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lview_bad
        add 32,d0
        mov d0,(4,sp)
        add 2284,d0
        mov d0,(8,sp)''')
    text=replace(text,'''        mov a3,a0
        mov 2348,d0
        call lut_image_lease_open,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lopen_cleanup
        mov a3,a0
        add 32,a0
        mov 4568,d0
        call lut_image_lease_open,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lopen_cleanup''', '''        mov a3,a0
        mov 4568,d0
        call lut_image_lease_open,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lopen_cleanup
        mov a3,a0
        call lut_gm1_packed_child_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lopen_view_bad
        mov d0,a0
        add -32,a0
        mov 8,d1
        mov 0x4c465047,d0
.Lopen_prefix:
        mov d0,(a0)
        inc4 a0
        sub 1,d1
        bne .Lopen_prefix
        mov 1126,d1
        clr d0
.Lopen_body:
        mov d0,(a0)
        inc4 a0
        sub 1,d1
        bne .Lopen_body
        mov 8,d1
        mov 0x4c465047,d0
.Lopen_suffix:
        mov d0,(a0)
        inc4 a0
        sub 1,d1
        bne .Lopen_suffix''')
    text=replace(text,'.Lopen_cleanup:\n',
        '.Lopen_view_bad:\n        mov -18,d0\n.Lopen_cleanup:\n')
    text=replace(text,'''        beq .Lclose_scratch
        mov a3,a0
        call lut_image_lease_close,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lclose_return
.Lclose_scratch:
        mov (32,a3),d0
        cmp 0,d0
        beq .Lclose_zero
        mov a3,a0
        add 32,a0
        call lut_image_lease_close,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lclose_return
.Lclose_zero:''', '''        beq .Lclose_zero
        mov a3,a0
        call lut_image_lease_close,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lclose_return
.Lclose_zero:''')
    # Namespace the relocated implementation; public old entry addresses are
    # the small stable trampolines, not a second dormant copy of this body.
    text=text.replace('lut_gm1_job_','lut_gm1_packed_job_')
    # Reuse the exact GM5 child-view routine with only private-label renaming.
    shared=SHARED.read_text()
    lo=shared.index('lut_job_view:');hi=shared.index('lut_job_capture:',lo)
    shared=shared[lo:hi].replace('lut_job_view','lut_gm1_packed_child_view').replace(
        '.Lview_bad','.Lpacked_child_bad')
    extra='''
        .global lut_gm1_packed_child_view,lut_gm1_packed_frame_view
        .global lut_gm1_packed_table_view,lut_gm1_packed_module_end
'''+shared+'''
/* Validate the same LFPG prefix/suffix used by GM5's frame pool. */
lut_gm1_packed_frame_view:
        call lut_gm1_packed_child_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lpacked_child_bad
        mov d0,a2
        mov d0,a0
        add -32,a0
        call .Lpacked_guard,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lpacked_child_bad
        mov a2,a0
        add 4504,a0
        call .Lpacked_guard,[d2,d3,a2,a3],20
        cmp 0,d0
        bne .Lpacked_child_bad
        mov a2,d0
        mov 4504,d1
        ret [d2,d3,a2,a3],20
.Lpacked_guard:
        mov 8,d1
.Lpacked_guard_word:
        mov (a0),d0
        cmp 0x4c465047,d0
        bne .Lpacked_guard_bad
        inc4 a0
        sub 1,d1
        bne .Lpacked_guard_word
        clr d0
        ret [d2,d3,a2,a3],20
.Lpacked_guard_bad:
        mov -18,d0
        ret [d2,d3,a2,a3],20

/* Record upload still accepts ordinary2348B cell leases. A packed frame
 * supplies its table subrange from the same retained4568B owner as GM5. */
lut_gm1_packed_table_view:
        mov a0,a3
        call lut_image_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lpacked_child_bad
        mov (24,a3),d2
        cmp 4568,d2
        bne .Lpacked_plain_table
        mov a3,a0
        call lut_gm1_packed_frame_view,[d2,d3,a2,a3],20
        cmp 0,d0
        beq .Lpacked_child_bad
        add 32,d0
        mov 2284,d1
        ret [d2,d3,a2,a3],20
.Lpacked_plain_table:
        ret [d2,d3,a2,a3],20
lut_gm1_packed_module_end:
'''
    return text+'\n'+extra


def cells_source():
    text=CELLS.read_text()
    text=replace(text,'''        mov d3,d0
        asl 5,d0
        mov d3,d1
        lsr 1,d1
        asl 6,d1
        add d1,d0
        mov (4,sp),a0''', '''        mov d3,d0
        asl 7,d0
        mov (4,sp),a0''')
    text=replace(text,'        cmp 26,d3','        cmp 13,d3')
    for old,new in (('lut_gm1_cell_adopt','lut_gm1_packed_cell_adopt'),
                    ('lut_gm1_cell_clear','lut_gm1_packed_cell_clear'),
                    ('lut_gm1_request_begin','lut_gm1_packed_request_begin'),
                    ('lut_gm1_cell_requests_end','lut_gm1_packed_cell_requests_end')):
        text=text.replace(old,new)
    return text

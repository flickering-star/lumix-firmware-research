"""Checked interface-only adaptations of the shared GM5 worker sources.

The original GM5 files stay immutable. Every replacement has an exact count;
builders retain the linked source and this edit inventory for model comparison.
"""
from pathlib import Path


def replace(text, old, new, count=1):
    if text.count(old) != count:
        raise ValueError('Shared worker source boundary changed: '+repr(old))
    return text.replace(old,new)


def job_source():
    text=Path('research/gm5_lut_async_job_native.S').read_text()
    for old,new,count in (
            ('.equ POOL,0x7013c61c','.equ POOL,0x700a1528',1),
            ('cmp 1984,','cmp 3072,',2),
            ('add 1792,d0','add 2400,d0',2),
            ('mov 1920,d1','mov 2528,d1',2),
            ('cmp 0x7be2e290,d0','cmp 0x7be201ac,d0',1)):
        text=replace(text,old,new,count)
    text=replace(text,'''        cmp 0x324c434c,d0
        bne .Largs
        mov (4,a0),d0
        cmp 1,d0
        bne .Lbusy''','''        cmp 0x31504647,d0
        bne .Largs
        mov (4,a0),d0
        mov a2,d1
        sub 32,d1
        cmp d1,d0
        bne .Largs''')
    text=replace(text,'''        mov (8,a3),a0
        mov (4,a0),d0
        mov d0,(48,a3)''','''        mov (8,a3),a0
        mov (4,a0),a0
        mov (12,a0),d0
        mov d0,(48,a3)''')
    text=replace(text,''' * Owner requests1984B (1920B+guards), native capacity2048B.
 * LCL2 controller0..1791; job128B at controller+1792 in the same lease.''',
        ''' * GM1 owner requests3072B; GFP1 header is raw+32 and its CTRL is
 * separately owned. Job128B is core+2400/raw+2432 in that same lease.''')
    text=replace(text,'56replyQueue,\n * 60cancel,64poolRecord,68..127reserved.',
        '56replyQueue,\n * 60cancel,64poolRecord,68..111UCT1,112..127DTR1 continuation.')
    return text


def completion_source():
    text=Path('research/gm5_lut_ui_completion_native.S').read_text()
    for old,new,count in (
            ('.equ CURRENT,0x70a01d48','.equ CURRENT,0x708e90fc',1),
            ('add 1824,d0','add 2432,d0',1),
            ('add 1792,d0','add 2400,d0',1),
            ('cmp 1984,d0','cmp 3072,d0',1),
            ('cmp 0x7be2e290,d0','cmp 0x7be201ac,d0',1),
            ('call native_timer_start,[d2,d3,a2,a3],40',
             'call native_timer_start,[d2,d3,a2,a3],28',1),
            ('mov (24,a0),d0\n        cmp lut_ui_completion_tick,d0',
             'mov (16,a0),d0\n        cmp lut_ui_completion_tick,d0',1)):
        text=replace(text,old,new,count)
    return text


def shared_view_source():
    text=Path('research/gm5_lut_shared_session_native.S').read_text()
    text=replace(text,'cmp 2560,d0','cmp 3072,d0',2)
    text=replace(text,'cmp 2560,d1','cmp 3072,d1',1)
    text=replace(text,'cmp 0x7be2e290,d0','cmp 0x7be201ac,d0')
    return '.equ LUT_ADJACENT_POOL,1\n'+text


def exclusive_view_source():
    from gm1_lut_memory_core import PROFILE
    prefix=''.join('.equ %s,%#x\n'%(name,value) for name,value in PROFILE.items())
    return prefix+'.equ LUT_ADJACENT_POOL,1\n'+Path('research/gm5_lut_image_view_native.S').read_text()

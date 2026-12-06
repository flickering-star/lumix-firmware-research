"""Qualify the original GX9 1.5 Custom Quick page/redraw APIs, statically."""
from gx9_sd_boot_inventory import BASE,sha

SPANS=(
 ('partial',0x0492775a,0x04927776,'c74b04acae17558527d1349e1d31f10e18f9b1a5cfa8608090bf00e8e39091ce'),
 ('invalidate',0x04927748,0x0492775a,'6e29dcc8602d930da3e4b29bab04f30490b3830696bde6a316e8c23854902b40'),
 ('ordinal',0x04934304,0x04934340,'0e8511e7b8086762851316eab29ae861205aa9a2cf31f22da5dcfc66fac2b38c'),
 ('count',0x04934340,0x0493437a,'555e5eb594cfd07cac68948120d603329a8b870be6e0fde479f60955463cd3e6'),
 ('layout',0x04924e34,0x04924e92,'ad36ee59581a732560285cade2d2b6ce9950c57d6a44ba08ec208039ae04da6f'),
 ('entry',0x04924d72,0x04924df0,'7bfdc33a0f8096563f008b75602d10b39eeb0f49885a66d669cca7fcc132a1ec'))


def qualify(raw):
    spans=[]
    for name,lo,hi,digest in SPANS:
        if sha(raw[lo-BASE:hi-BASE])!=digest:
            raise ValueError('Original GX9 1.5 Custom Quick API differs: '+name)
        spans.append(dict(name=name,start=lo,end=hi,sha256=digest))
    for at,value in ((0x04925174,0x07fd710c),(0x04925178,0x07e602e4),
                     (0x049278f0,0x07e60320)):
        if int.from_bytes(raw[at-BASE:at-BASE+4],'little')!=value:
            raise ValueError('Native Custom Quick state literal differs')
    return dict(version='1.5',spans=spans,parent_list=0x07fd710c,
        selected_value=0x07fd7104,selection_mode=0x07fd7108,
        previous_value_lcd=0x07e602e4,previous_value_evf=0x07e602e6,
        native_output=0x048cfed6,paged_capacity=4,max_unpaged_rows=3,
        existing_grid_adapter_reused=True,new_native_binding=False,
        physical_highlight_repair_confirmed=False,native_execution=False)

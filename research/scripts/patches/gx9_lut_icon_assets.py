"""Create native GX9 LUT vector assets using the working GM5 LUT mark.

No raster font, custom renderer or GUI table clone. The original GX9 painter
consumes the native type11/type7 path records. SVG files are review previews.
"""
import json
from pathlib import Path
from gm5_lut_icon_assets import GUI,GUI_SHA,make_icons
from gm5_gui_vector_icons import Icon,encode,svg
from gx9_lut_layout import LAYOUT
from gx9_sd_boot_inventory import sha


def generate(out):
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    # Native popup cells are92px wide and draw vector dimensions doubled.
    # Both44x20 and40x18 marks fit without a new scaling/drawing operation.
    reference=make_icons(GUI.read_bytes())['small']
    # Coordinate scalars alternate only for two-coordinate segments. Scale
    # H/V and curve operands according to their native segment, not parity.
    from gm5_gui_vector_icons import ARITY
    values=[];at=0
    for command in reference.commands:
        n=ARITY[command];part=reference.coordinates[at:at+n];at+=n
        values.extend(v*(20/18 if command==8 or (command!=6 and i%2) else 44/40)
            for i,v in enumerate(part))
    large=Icon(44,20,reference.commands,tuple(values)).validate()
    base=LAYOUT['ASSETS_ADDRESS'];parts=[];receipt={};address=base
    for name,icon in [('large',large),('small',reference)]:
        data=encode(icon,address);symbol='gx9_lut_icon_'+name
        parts += ['.balign 4','.global '+symbol,'.type '+symbol+',%object',symbol+':']
        parts += ['.byte '+','.join(map(str,data[i:i+24])) for i in range(0,len(data),24)]
        parts += ['.size '+symbol+',.-'+symbol]
        svg(icon,out/(name+'.svg'))
        receipt[name]=dict(address=address,width=icon.width,height=icon.height,
            bytes=len(data),sha256=sha(data),native_type=11,child_type=7)
        address=(address+len(data)+3)&~3
    source=out/'gx9-lut-vector-assets.S'
    source.write_text('.syntax unified\n.section .gx9_lut_vectors,"a",%progbits\n'+
        '\n'.join(parts)+'\n.section .note.GNU-stack,"",%progbits\n')
    report=dict(assets=receipt,source=str(source),source_sha256=sha(source.read_bytes()),
        builder_sha256=sha(Path(__file__).read_bytes()),GM5_GUI_reference_sha256=GUI_SHA,
        GM5_native_mark_reused=True,native_vector_bytes=address-base,
        existing_code_and_state_ranges_enlarged=False,physical_appearance_verified=False)
    (out/'assets.json').write_text(json.dumps(report,indent=2)+'\n')
    return source,report

"""Recover complete original viewer callbacks rather than mid-body C fragments.

Static instruction/ABI export only. No firmware/C execution or camera access.
"""
import argparse,json
from pathlib import Path
from gm5_emulator import sha
from gm5_display_routes import stack_arguments
from lumix_usb_source_atlas import Decoder,cfg

ROOTS={0x4033edf5:('viewer_a',0),0x4034043c:('viewer_b',0),
 0x4033e568:('request_constructor_a',24),0x4033fe03:('request_constructor_b',24),
 0x7bd7fa32:('primary_wrapper',12),0x7bd7fa55:('secondary_wrapper',12),
 0x7bd86ee8:('native_fit',84),0x7bd87031:('native_zoom_fit',52),
 0x7bd818a5:('publish_view',32),0x7bd81957:('publish_source',80),
 0x7bd7f292:('picture_ratio_and_pixels',40)}
IMAGES=((Path('work/gm5-region-package-2/expected-region-main.bin'),0x40000000,
 '5364cde77a78a40fce270bf1c24642a9fbd2e6d7d3501bb38d8b806548a48d67'),
 (Path('work/gm5-emulator-installed-initializers-final/private-inputs/installed-program2.bin'),0x7bc00000,
 'd3953f29553723e7375c537f2cf8e673ade4924e6c0de161243cf106575a74e7'))


def collect(out):
    images=[]
    for path,base,pin in IMAGES:
        raw=path.read_bytes()
        if sha(raw)!=pin:raise ValueError('Original viewer source differs')
        images.append(dict(path=path,base=base,raw=raw))
    d=Decoder(images);functions=[];claimed=set()
    for at,(role,frame) in ROOTS.items():
        f=cfg(d,at,set(ROOTS)-{at},max_nodes=6500)
        if f['tail_entries'] or any(r['reason']!='indirect_call' for r in f['unresolved']):
            raise ValueError('Original viewer graph has an unresolved non-virtual boundary')
        owned={r['at']+i for r in f['instructions'] for i in range(r['size'])}
        if owned&claimed:raise ValueError('Viewer source functions overlap')
        claimed|=owned
        f.update(roles=[role],frame=frame,
            frame_evidence='original MOVM/ADD/RET callback body and native queued binding' if frame==0
            else 'original native CALL/RET frame',automatic_pseudocode_only=True)
        f['stack_analysis']=stack_arguments(f,frame)
        if not f['stack_analysis']['ambiguous_SP_read_sites']:
            f['stack_argument_offsets']=f['stack_analysis']['offsets']
        functions.append(f)
    out.mkdir(mode=0o700,parents=True,exist_ok=False);(out/'listings').mkdir()
    for f in functions:
        name=f"{f['entry']:08x}"
        (out/'listings'/f'{name}.json').write_text(json.dumps(f,indent=2)+'\n')
        (out/'listings'/f'{name}.asm').write_text(''.join(
            f"{r['at']:08x} {r['text']} ; {r['hex']}\n" for r in f['instructions']))
    manifest=dict(schema=1,model='GM5_VIEWER',architecture='MN10300',
        images=[dict(path=str(i['path'].resolve()),address=i['base'],size=len(i['raw']),sha256=sha(i['raw'])) for i in images],
        functions=functions,automatic_pseudocode_only=True,camera_contacted=False)
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    (out/'source.py').write_bytes(Path(__file__).read_bytes())
    report=dict(schema=1,original_functions=len(functions),instruction_rows=sum(len(f['instructions']) for f in functions),
        viewer_a=dict(entry='0x4033edf5',first_local_bytes=1152),
        viewer_b=dict(entry='0x4034043c',first_local_bytes=1604),
        old_mid_body_entries=['0x4033f4ad','0x403405c6','0x403409b9','0x40340a1a'],
        old_mid_body_entries_not_exported_as_functions=True,
        request_halfwords=dict(logical=[36,38],pixels=[40,42]),
        declaration_and_graph_only=True,tests_run=False,native_execution=False,
        semantic_equivalence_proved=False,camera_contacted=False,
        source_sha256=sha(Path(__file__).read_bytes()))
    (out/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    collect(p.parse_args().out)

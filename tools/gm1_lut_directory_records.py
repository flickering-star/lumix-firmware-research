#!/usr/bin/env python3
"""Link the existing native directory-record converter into the GM1 prototype.

Only the complete LSQ1-to-LRT1 converter is reused. No list selector, menu,
filesystem, startup or persistence entry is patched by this component.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from gh2_debug_verify import checked_disassembly
from gm1_lut_sd_clients import verify as verify_parent
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

SOURCE = Path('research/gm5_lut_stock_list_test.S')
ADDRESS, ENVELOPE = 0x407B8000, 4096
ENTRY, END = 'lut_gm1_directory_convert', 'lut_gm1_directory_records_end'


def source_text():
    text = SOURCE.read_text()
    begin, end = 'lut_stock_list_convert:\n', '.Lunsupported:\n'
    if text.count(begin) != 1 or text.count(end) != 1:
        raise ValueError('Shared complete converter boundaries changed')
    body = text.split(begin, 1)[1].split(end, 1)[0]
    return ('.text\n.am33_2\n.global '+ENTRY+','+END+'\n'
        '.extern lut_ram_span,native_memcpy\n'+ENTRY+':\n'+body+
        '.Largs:\n mov -1,d0\n ret [d2,d3,a2,a3],20\n'+END+':\n')


def verify(path):
    b = json.loads(path.read_text())
    parent_path = Path(b['sd_client_parent'])
    p = verify_parent(parent_path)
    if b['sd_client_parent_sha256'] != sha(parent_path.read_bytes()):
        raise ValueError('GM1 directory converter parent changed')
    original = Path(p['main_path']).read_bytes()
    code = Path(b['binary_path']).read_bytes()
    start = ADDRESS-0x40000000
    if (b['address'] != ADDRESS or b['envelope'] != ENVELOPE
            or original[start:start+ENVELOPE] != b'\xFF'*ENVELOPE
            or not 0 < len(code) <= ENVELOPE or sha(code) != b['binary_sha256']
            or sha(SOURCE.read_bytes()) != b['shared_source_sha256']
            or sha(source_text().encode()) != b['linked_source_sha256']):
        raise ValueError('GM1 directory converter source/preimage/binary differs')
    expected = original[:start]+code+original[start+len(code):]
    if (Path(b['main_path']).read_bytes() != expected or sha(expected) != b['main_sha256']
            or any(b[k] != p[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Directory converter changes undeclared instructions or resources')
    return b


def build(output, parent_path):
    p = verify_parent(parent_path)
    original = Path(p['main_path']).read_bytes()
    start = ADDRESS-0x40000000
    if original[start:start+ENVELOPE] != b'\xFF'*ENVELOPE:
        raise ValueError('GM1 directory converter envelope occupied')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    definitions = dict(p['symbols'], native_memcpy=0x7BC781B2)
    text = source_text()
    binary, linked = assemble(output/'module', text, ADDRESS, ENTRY, definitions)
    code = binary.read_bytes()
    if len(code) > ENVELOPE:
        raise ValueError('GM1 directory converter exceeds checked envelope')
    listing, count = checked_disassembly(binary, code, Path('work/toolchain/mn10300/mn103-dis'),
        ADDRESS, ADDRESS, linked[END])
    (output/'module/code.asm').write_text(listing)
    patched = original[:start]+code+original[start+len(code):]
    image = output/'main.bin'
    image.write_bytes(patched)
    image.chmod(0o400)
    result = dict(p, schema=1, time_utc=datetime.now(timezone.utc).isoformat(),
        stage='unbound-native-directory-records-prototype', sd_client_parent=str(parent_path),
        sd_client_parent_sha256=sha(parent_path.read_bytes()), main_path=str(image),main_sha256=sha(patched),
        symbols=dict(p['symbols'], **{ENTRY:linked[ENTRY], END:linked[END]}),
        address=ADDRESS,envelope=ENVELOPE,binary_path=str(binary),binary_sha256=sha(code),
        binary_bytes=len(code),instructions=count,shared_source_path=str(SOURCE),
        shared_source_sha256=sha(SOURCE.read_bytes()),linked_source_sha256=sha(text.encode()),
        menu_import_or_persistence_hook_connected=False,camera_contacted=False,
        builder_sha256=sha(Path(__file__).read_bytes()))
    (output/'build.json').write_text(json.dumps(result,indent=2)+'\n')
    verify(output/'build.json')
    print(json.dumps(dict(main_sha256=result['main_sha256'],bytes=len(code),instructions=count)),flush=True)
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--parent',type=Path,required=True)
    a=p.parse_args()
    build(a.out,a.parent)

#!/usr/bin/env python3
"""Replace GM1 preview/capture producer frames without changing their APIs."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from gm1_lut_stock_tracking_parity import source, CODE, SIZE
from gm5_emulator import sha
from gm5_lut_sd_native import assemble

STACK_SOURCE = Path('research/gm1_lut_producer_stack.S')
STACK_STAGE = 'gm1-lut-producer-stack-repair'
PRODUCER_EXPORTS = ('lut_gm1_producer_bank_lock', 'lut_gm1_producer_bank_unlock',
    'lut_gm1_producer_preview', 'lut_gm1_producer_capture',
    'lut_gm1_producer_replay_preview', 'lut_gm1_producer_replay_capture',
    'lut_gm1_producer_hooks_end')


def stack_source(parent):
    previous = source(parent)
    start = previous.index('/* Save original volatile/loop state')
    end = previous.index('/* Exact displaced seven-byte prefixes')
    return previous[:start] + STACK_SOURCE.read_text() + '\n' + previous[end:]


def repaired_program(parent, module, symbols):
    original = Path(parent['main_path']).read_bytes()
    if (parent['stage'] != 'gm1-lut-dispatch-stack-repair'
            or not 0 < len(module) <= SIZE
            or any(symbols[name] != parent['symbols'][name] for name in PRODUCER_EXPORTS)):
        raise ValueError('Producer replacement must preserve its existing public addresses')
    start = CODE - 0x40000000
    return original[:start] + module.ljust(SIZE, b'\xff') + original[start+SIZE:]


def verify_stack(path):
    from gm1_lut_candidate_verify import verify as verify_component
    b = json.loads(Path(path).read_text())
    pp = Path(b['producer_stack_parent'])
    parent = verify_component(pp)
    module = Path(b['producer_stack_module']).read_bytes()
    program = repaired_program(parent, module, b['symbols'])
    expected_symbols = dict(parent['symbols'], **{k: b['symbols'][k] for k in PRODUCER_EXPORTS})
    if (b['stage'] != STACK_STAGE or sha(pp.read_bytes()) != b['producer_stack_parent_sha256']
            or sha(module) != b['producer_stack_module_sha256']
            or sha(stack_source(parent).encode()) != b['producer_stack_linked_source_sha256']
            or sha(program) != b['main_sha256'] or Path(b['main_path']).read_bytes() != program
            or b['symbols'] != expected_symbols
            or any(b[k] != parent[k] for k in ('secondary_path','secondary_sha256','gui_path','gui_sha256'))):
        raise ValueError('Undeclared producer stack repair difference')
    return b


def repair_stack(output, parent_path):
    from gm1_lut_candidate_verify import verify as verify_component
    parent = verify_component(parent_path)
    text = stack_source(parent)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    definitions = {k:v for k,v in parent['symbols'].items() if k not in PRODUCER_EXPORTS}
    definitions.update(native_preview_continue=0x7BCFC5CB, native_capture_continue=0x7BCFC62C)
    binary, linked = assemble(output/'producer', text, CODE, 'lut_gm1_producer_preview', definitions)
    symbols = dict(parent['symbols'], **{k:linked[k] for k in PRODUCER_EXPORTS})
    module = binary.read_bytes()
    program = repaired_program(parent, module, symbols)
    main = output/'main.bin'
    main.write_bytes(program)
    main.chmod(0o400)
    b = dict(parent, stage=STACK_STAGE, time_utc=datetime.now(timezone.utc).isoformat(),
        symbols=symbols, main_path=str(main), main_sha256=sha(program),
        producer_stack_parent=str(parent_path), producer_stack_parent_sha256=sha(parent_path.read_bytes()),
        producer_stack_module=str(binary), producer_stack_module_sha256=sha(module),
        producer_stack_linked_source_sha256=sha(text.encode()))
    (output/'builder-source.py').write_bytes(Path(__file__).read_bytes())
    (output/'build.json').write_text(json.dumps(b,indent=2)+'\n')
    return b


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--parent', type=Path, required=True)
    args = parser.parse_args()
    result = repair_stack(args.out, args.parent)
    print(json.dumps(dict(stage=result['stage'], main_sha256=result['main_sha256'])))

#!/usr/bin/env python3
"""Compare original peer bytes with five isolated unmodified ISA configurations.

This is a decoding inventory only. It does not execute the new packed-register
operations, identify the physical processor, resume an old CPU, supply any
completion, or establish Dual I.S. 2. Exact whole-instruction/all-slot encoding
roundtrips are mandatory. Firmware bytes and complete records stay private.
"""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path('work/toolchain')
CONFIGS = {
    'GNU-default': ('xtensa-gnu-bundle-decoder-1', 'cbf942fbfe87eb816e8aa50798ec11733aec2d373e9381c0fb67da3b8ec12389'),
    'QEMU-controller': ('xtensa-controller-bundle-decoder-1', '8f39dcab0305b717d02d1c8bc5068d063fdd96d84053cd87d6fc177db3ac030d'),
    'QEMU-dsp3400': ('xtensa-dsp3400-bundle-decoder-2', 'fad37cbb30ef75fa081532ee115078103ddb6b812d549f7787d2e1abdd152ed4'),
    'Zephyr-Intel-HiFi3': ('xtensa-hifi3-bundle-decoder-1', 'c3867db7e59598d47bd72c9ebe7193d45dba43f0b8e8afa5860ad21b8c4406cf'),
    'QEMU-HiFi2': ('xtensa-hifi2-bundle-decoder-1', '3bbe4bb5feccf5b5a9cb8e6b82667243b97b1b424a80ac263a4d67cbab57cd87'),
}
COMPONENTS = {
    'apu_boot': (0x13E20400, '7e483ed6772e5c27f1c814af33c35f4d912a1f56851cdf9b593b33ea57082263'),
    'apu_inst': (0x0FFE0000, '1621dc473b3f4f86f565d22281d349df9eb5e702074e99f7fe976effecae5076'),
}
SUFFIX = (0x13E27226, 0x13E2722E, 0x13E27231, 0x13E27234, 0x13E27237, 0x13E27204, 0x13E27206)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def need(ok, message):
    if not ok:
        raise ValueError(message)


def validate(manifest, digest):
    row = json.loads(manifest.read_text())
    binary = Path(row['binary'])
    need(sha(binary.read_bytes()) == row['binary_sha256'] == digest, 'Decoder binary differs')
    need(row['exact_whole_instruction_and_all_slot_roundtrip_required'], 'Decoder is not exact')
    for pin in row['dependencies'] + row['source_pins']:
        need(sha(Path(pin['path']).read_bytes()) == pin['sha256'], 'Build input differs: ' + pin['path'])
    parent = Path(row['parent_manifest'])
    need(sha(parent.read_bytes()) == row['parent_manifest_sha256'], 'Parent manifest differs')
    return binary, row


def decode(binary, requests):
    query = ''.join(f'{pc:x} {raw.hex()}\n' for pc, raw in requests)
    result = subprocess.run([str(binary)], input=query, text=True, capture_output=True, check=True)
    need(not result.stderr, 'Unexpected decoder stderr')
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    need(len(rows) == len(requests) and all(x['address'] == pc for x, (pc, _) in zip(rows, requests)), 'Decoder response order differs')
    return rows


def normalized(row):
    if row.get('decode_error'):
        return None
    return (row['length'], tuple((s['opcode'], tuple((v['value'], v['register'], v['PC_relative'], v['inout']) for v in s['operands'])) for s in row['slots']))


def inventory(survey, out):
    need(not out.exists(), 'Preserve earlier inventories')
    observations = survey / 'observations.json.gz'
    previous = json.loads(gzip.decompress(observations.read_bytes()))
    trace = previous['peer']['trace']
    fault = previous['peer']['fault']
    need(fault['kind'] == 'unsupported_encoding' and fault['pc'] == SUFFIX[0], 'Prior stopping boundary differs')
    need(previous['physical_operations'] == 0 and not previous['old_core_and_firmware_changed'], 'Wrong prior survey scope')
    images = {}
    versions = {}
    for name, (base, digest) in COMPONENTS.items():
        for version in ('1.4', '1.5'):
            path = Path(f'work/gx9-components-v{version.replace(".", "")}-decoded/{name}.plaintext.bin')
            raw = path.read_bytes()
            need(sha(raw) == digest, 'Original peer component differs: ' + str(path))
            versions[f'{version}-{name}'] = dict(sha256=digest, bytes=len(raw))
            images[base] = raw

    def original(pc, size=16):
        for base, raw in images.items():
            if base <= pc and pc+size <= base+len(raw):
                return raw[pc-base:pc-base+size]
        raise ValueError('Instruction outside original component')

    pcs = sorted(set(trace) | set(SUFFIX))
    requests = [(pc, original(pc)) for pc in pcs]
    records, pins, controls = {}, {}, {}
    for name, (folder, digest) in CONFIGS.items():
        manifest = ROOT / folder / 'build.json'
        binary, build = validate(manifest, digest)
        records[name] = dict(zip(pcs, decode(binary, requests)))
        forbidden = subprocess.run([str(binary)], input='', text=True, capture_output=True,
                                   env=dict(os.environ, XTENSA_GNU_CONFIG='untrusted'))
        need(forbidden.returncode == 2, 'External configuration was accepted')
        pins[name] = dict(binary_sha256=digest, manifest_sha256=sha(manifest.read_bytes()),
                          manifest=str(manifest), module=build.get('module'),
                          exact_whole_instruction_and_all_slot_roundtrip_required=True)
        controls[name] = dict(external_configuration_rejected=True)
    extension = ROOT / CONFIGS['QEMU-HiFi2'][0] / 'hifi2-extension.json'
    provenance = json.loads(extension.read_text())
    for prefix in ('entry_point', 'reused_builder'):
        need(sha(Path(provenance[prefix]).read_bytes()) == provenance[prefix+'_sha256'], 'HiFi2 builder provenance differs')
    need(provenance['build_manifest_sha256'] == pins['QEMU-HiFi2']['manifest_sha256'], 'HiFi2 extension manifest differs')
    hifi = records['QEMU-HiFi2']
    first = hifi[SUFFIX[0]]
    need(first['length'] == 8 and first['slot_count'] == 2 and [x['opcode'] for x in first['slots']] == ['addi', 'ae_zerop48'], 'HiFi2 bundle differs')
    need([v['value'] for v in first['slots'][0]['operands']] == [2, 7, 0xFFFFFFF8], 'Original address-adjustment operands differ')
    need(first['slots'][1]['operands'][0]['register_file'] == 'AE_PR', 'Not a packed-register output')
    store = hifi[SUFFIX[2]]
    need(store['length'] == 3 and store['slot_count'] == 1 and store['slots'][0]['opcode'] == 'ae_sp24x2s.iu', 'HiFi2 store differs')
    need([v['value'] for v in store['slots'][0]['operands']] == [0, 2, 8], 'Store operands differ')
    for name in ('GNU-default', 'QEMU-controller', 'QEMU-dsp3400'):
        need(records[name][SUFFIX[0]].get('decode_error'), 'Previously incompatible table accepted bundle')
    binary = ROOT / CONFIGS['QEMU-HiFi2'][0] / 'xtensa-bundle-decode'
    incomplete = decode(binary, [(SUFFIX[0], original(SUFFIX[0], 7))])[0]
    need(incomplete.get('decode_error') and incomplete['reported_length'] == 8, 'Incomplete bundle accepted')
    controls['QEMU-HiFi2']['missing_eighth_byte_rejected'] = True
    comparisons = {}
    base = records['GNU-default']
    for name, table in records.items():
        common = [pc for pc in sorted(set(trace)) if normalized(base[pc]) is not None]
        matched = [pc for pc in common if normalized(base[pc]) == normalized(table[pc])]
        disagreements = [pc for pc in common if normalized(base[pc]) != normalized(table[pc])]
        comparisons[name] = dict(prior_trace_distinct_pcs=len(set(trace)),
                                 primary_exact_decodes=len(common), identical_to_primary=len(matched),
                                 rejected_prior_pcs=[pc for pc in sorted(set(trace)) if table[pc].get('decode_error')],
                                 differs_from_primary=disagreements)
    out.mkdir(parents=True, mode=0o700)
    private = dict(schema=1, source_survey=str(survey), observations_sha256=sha(observations.read_bytes()),
                   original_requests=[dict(pc=pc, original_bytes=raw.hex()) for pc, raw in requests],
                   decodes=records, build_pins=pins, comparisons=comparisons, controls=controls)
    (out / 'private-records.json').write_text(json.dumps(private, indent=2) + '\n')
    for path in (Path(__file__), Path('research/gx9_xtensa_bundle_decode.c')):
        target = out / 'sources' / path.resolve().relative_to(Path.cwd())
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
    summary = dict(schema=1, scope=__doc__, original_components=versions,
                   source_survey_sha256=sha(observations.read_bytes()), original_executed_peer_instructions=len(trace),
                   prior_distinct_peer_pcs=len(set(trace)), private_request_count=len(requests), configurations=pins,
                   comparison=comparisons, controls=controls, stopping_instruction_decode=first,
                   subsequent_static_store_decode=store, privately_retained_decodes_sha256=sha((out / 'private-records.json').read_bytes()),
                   supplemental_extension_sha256=sha(extension.read_bytes()),
                   source_pins=[dict(path=str(Path(__file__)), sha256=sha(Path(__file__).read_bytes()))],
                   packed_operations_executed=False, packed_store_semantics_independently_verified=False,
                   physical_core_configuration_identified=False, earlier_coupled_surveys_independently_audited=False,
                   original_CPU_models_changed=False, original_firmware_changed=False, physical_operations=0)
    (out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(dict(out=str(out), comparisons=comparisons, packed_operations_executed=False)), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--survey', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    inventory(args.survey, args.out)

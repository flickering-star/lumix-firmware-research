#!/usr/bin/env python3
"""Independently check the retained HiFi2 decoding inventory and its limits.

Replays original bytes through five frozen strict decoders, checks table Git
blobs and unchanged legacy rejection, and inspects implicit CPENABLE inputs.
This does not audit the earlier complete coupled CPU model, verify the new
packed operations' execution semantics, or identify physical GX9 hardware.
"""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def check(ok, message):
    if not ok:
        raise ValueError(message)


def run(binary, requests):
    text = ''.join(format(pc, 'x') + ' ' + raw.hex() + '\n' for pc, raw in requests)
    process = subprocess.run([str(binary)], input=text, text=True, capture_output=True, check=True)
    check(not process.stderr, 'Unexpected decoder stderr')
    result = [json.loads(line) for line in process.stdout.splitlines()]
    check(len(result) == len(requests), 'Decoder result count differs')
    check([row['address'] for row in result] == [pc for pc, _ in requests], 'Decoder address order differs')
    return result


def audit(inventory, survey, out):
    check(not out.exists(), 'Preserve previous audits')
    summary = json.loads((inventory / 'summary.json').read_text())
    records_file = inventory / 'private-records.json'
    check(sha(records_file.read_bytes()) == summary['privately_retained_decodes_sha256'], 'Retained inventory differs')
    records = json.loads(records_file.read_text())
    for pin in summary['source_pins']:
        check(sha(Path(pin['path']).read_bytes()) == pin['sha256'], 'Inventory source differs')
    observed = survey / 'observations.json.gz'
    check(sha(observed.read_bytes()) == records['observations_sha256'] == summary['source_survey_sha256'], 'Earlier survey differs')
    old = json.loads(gzip.decompress(observed.read_bytes()))
    check(old['peer']['fault']['kind'] == 'unsupported_encoding' and old['peer']['fault']['pc'] == 0x13E27226, 'Old real stopping point differs')
    check(old['physical_operations'] == 0 and not old['old_core_and_firmware_changed'], 'Wrong old model scope')
    images = [(0x13E20400, Path('work/gx9-components-v15-decoded/apu_boot.plaintext.bin').read_bytes()),
              (0x0FFE0000, Path('work/gx9-components-v15-decoded/apu_inst.plaintext.bin').read_bytes())]
    expected = ['7e483ed6772e5c27f1c814af33c35f4d912a1f56851cdf9b593b33ea57082263',
                '1621dc473b3f4f86f565d22281d349df9eb5e702074e99f7fe976effecae5076']
    check([sha(raw) for _, raw in images] == expected, 'Original full peer images differ')
    requests = []
    for item in records['original_requests']:
        pc = item['pc']
        matches = [raw[pc-base:pc-base+16] for base, raw in images if base <= pc and pc+16 <= base+len(raw)]
        check(len(matches) == 1 and matches[0].hex() == item['original_bytes'], 'Input is not original firmware')
        requests.append((pc, matches[0]))
    check(set(old['peer']['trace']).issubset({pc for pc, _ in requests}), 'Missing prior executed PC')
    rechecked, binaries, missing_tail = 0, {}, None
    for name, pin in summary['configurations'].items():
        manifest = Path(pin['manifest'])
        check(sha(manifest.read_bytes()) == pin['manifest_sha256'], 'Build manifest differs')
        build = json.loads(manifest.read_text())
        binary = Path(build['binary'])
        check(sha(binary.read_bytes()) == pin['binary_sha256'] == build['binary_sha256'], 'Decoder binary differs')
        check(build['exact_whole_instruction_and_all_slot_roundtrip_required'], 'Not an exact decoder')
        for source in build['dependencies'] + build['source_pins']:
            check(sha(Path(source['path']).read_bytes()) == source['sha256'], 'Build input differs')
        actual = run(binary, requests)
        check(actual == [records['decodes'][name][str(pc)] for pc, _ in requests], 'Decoder replay differs')
        rechecked += len(actual)
        binaries[name] = pin['binary_sha256']
        if name == 'QEMU-HiFi2':
            missing_tail = run(binary, [(0x13E27226, next(raw for pc, raw in requests if pc == 0x13E27226)[:7])])[0]
            check(missing_tail.get('decode_error') and missing_tail.get('reported_length') == 8, 'Missing bundle byte accepted')
        external = subprocess.run([str(binary)], input='', text=True, capture_output=True,
                                  env=dict(os.environ, XTENSA_GNU_CONFIG='untrusted'))
        check(external.returncode == 2, 'External configuration accepted')
    table = Path('work/toolchain/xtensa-additional-isa-20261124/hifi2-modules.c')
    raw = table.read_bytes()
    check(sha(raw) == '17838dc3616fa272c187135b17b86b16e37cc11e70d80cd369955b9554039b19', 'HiFi2 table differs')
    check(hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest() == '28561147fce70e0cab22e5293b0a01325e52d381', 'QEMU original table Git blob differs')
    text = raw.decode()
    implicit = {}
    for name in ('zerop48', 'sp24x2s_iu'):
        match = re.search(r'static xtensa_arg_internal Iclass_ae_iclass_' + name + r'_stateArgs\[\] = \{(.*?)\n\};', text, re.S)
        check(match is not None, 'Missing original implicit-state class')
        values = re.findall(r'\{ \{ (STATE_\w+) \}, \'([iom])\' \}', match.group(1))
        check(values == [('STATE_CPENABLE', 'i')], 'Implicit input differs')
        implicit[name] = dict(CPENABLE='input', original_block_sha256=sha(match.group().encode()))
    writes = [event for event in old['peer']['register_events'] if 'cpenable' in str(event.get('register', '')).lower()]
    check(not writes and 'cpenable' not in old['peer']['special'], 'Prior CPENABLE state is different; review it explicitly')
    linux = json.loads(Path('work/toolchain/xtensa-additional-isa-20261124/linux-hifi2-sources.json').read_text())
    for item in linux:
        contents = Path(item['path']).read_bytes()
        check(sha(contents) == item['sha256'], 'Original Linux reference differs')
        check(hashlib.sha1(b'blob ' + str(len(contents)).encode() + b'\0' + contents).hexdigest() == item['git_blob_sha1'], 'Linux Git blob differs')
    tie = Path(linux[1]['path']).read_text()
    registers = re.findall(r'XCHAL_SA_REG\(s,0,0,2,0,\s+aep([0-7]), 8, 8, 8,0x006[0-7], aep,[0-7]\s*, 48,0,0,0\)', tie)
    check(registers == list('01234567'), 'Original 8 x 48-bit / 8-byte save slots differ')
    legacy = Path('work/toolchain/xtensa-gnu-decoder-3/xtensa-decode')
    check(sha(legacy.read_bytes()) == '68e122ebd4f4eff200ae78ec4eb323e2299381c44aab81ca0daf6c0be7081cce', 'Legacy decoder changed')
    legacy_rows = run(legacy, [(pc, raw) for pc, raw in requests if pc in (0x13E27226, 0x13E27231)])
    check(len(legacy_rows) == 2 and all(x.get('decode_error') for x in legacy_rows), 'Legacy stopping guards were bypassed')
    # Confirm all HiFi2 differences in the already traversed common-ISA subset.
    differences = summary['comparison']['QEMU-HiFi2']['differs_from_primary']
    opcodes = [records['decodes']['GNU-default'][str(pc)]['slots'][0]['opcode'] for pc in differences]
    check(opcodes == ['iiu']*4 + ['diu']*4, 'New common-ISA disagreement requires review')
    out.mkdir(parents=True, mode=0o700)
    source = Path(__file__)
    archive = out / 'sources' / source.resolve().relative_to(Path.cwd())
    archive.parent.mkdir(parents=True, exist_ok=True)
    archive.write_bytes(source.read_bytes())
    result = dict(schema=1, status='pass', scope=__doc__, strict_decode_requests_replayed=rechecked,
                  distinct_original_pcs=len(requests), prior_distinct_executed_peer_pcs=len(set(old['peer']['trace'])),
                  decoder_binary_sha256=binaries, full_original_peer_sha256=expected,
                  candidate_table=dict(sha256=sha(table.read_bytes()),
                                       git_blob_sha1='28561147fce70e0cab22e5293b0a01325e52d381',
                                       url='https://github.com/qemu/qemu/blob/ae35f033b874c627d81d51070187fbf55f0bf1a7/target/xtensa/core-test_mmuhifi_c3/xtensa-modules.c.inc'),
                  candidate_implicit_state=implicit, CPENABLE_initialized_or_written_in_prior_model=False,
                  CPENABLE_physical_value_established=False, missing_bundle_byte_rejected=True,
                  legacy_guards_unchanged=True, original_common_isa_differences=opcodes,
                  linux_register_references=[dict(url=x['url'], sha256=x['sha256'], git_blob_sha1=x['git_blob_sha1']) for x in linux],
                  candidate_packed_registers=8, candidate_packed_register_bits=48, candidate_save_slot_bytes=8,
                  inventory_summary_sha256=sha((inventory/'summary.json').read_bytes()),
                  private_records_sha256=sha(records_file.read_bytes()),
                  source_pins=[dict(path=str(source), sha256=sha(source.read_bytes()))],
                  packed_operations_executed=False, packed_store_semantics_independently_verified=False,
                  physical_core_identified=False, previous_coupled_model_independently_audited=False,
                  original_CPU_or_firmware_changed=False, physical_operations=0)
    (out / 'summary.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(dict(status='pass', replayed=rechecked, distinct_original_pcs=len(requests),
                          packed_operations_executed=False, CPENABLE_physical_value_established=False)), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inventory', type=Path, required=True)
    parser.add_argument('--survey', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    audit(args.inventory, args.survey, args.out)

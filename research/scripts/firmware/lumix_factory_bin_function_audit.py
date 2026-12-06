#!/usr/bin/env python3
"""Check the TZ6 repository's claimed BIN functions and GM startup counterparts.

Static analysis only. Cached upstream code is read as data, never executed.
No USB, SD-card operation, emulator test or update image is created.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

from gh2_debug_verify import checked_disassembly

ROOT = Path(__file__).resolve().parents[1]
COMMIT = '176e28a7d949d8fef0fff122948ae46301572f97'
PATTERN = re.compile(rb'[AB]:\\(?:FIRMWARE\.BIN|ROMDATA\.BIN|SETUP\.ADJ)\0')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pinned(path, expected):
    raw = path.read_bytes()
    if sha(raw) != expected:
        raise ValueError('Pinned input differs: ' + str(path))
    return raw


def scan_strings(raw, base, reference_images):
    result = []
    for m in PATTERN.finditer(raw):
        address = base + m.start()
        refs = []
        for delta in range(len(m.group())):
            needle = struct.pack('<I', address + delta)
            for label, image in reference_images:
                refs.extend(dict(image=label, file_offset=hex(hit.start()), string_delta=delta)
                    for hit in re.finditer(re.escape(needle), image))
        result.append(dict(path=m.group()[:-1].decode(), address=hex(address), references=refs))
    return result


def call_target(raw, base, at):
    off = at - base
    op = raw[off]
    width = {0xcd: 2, 0xdd: 4}.get(op)
    if width is None:
        raise ValueError('Expected native relative CALL at ' + hex(at))
    return (at + int.from_bytes(raw[off+1:off+1+width], 'little', signed=True)) & 0xffffffff


def audit(cache, extra, out):
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    tree = json.loads((extra / 'tree.json').read_text())
    if json.loads((extra / 'head.json').read_text())['sha'] != COMMIT or tree['truncated']:
        raise ValueError('Unexpected upstream commit or incomplete file tree')
    upstream = {}
    for entry in tree['tree']:
        if entry['type'] != 'blob':
            continue
        name = entry['path']
        if not name.endswith(('.md', '.c', '.java', '.txt', '.mjs', '.json')):
            continue
        if name == 'tz6_mt19937_state.json':
            continue
        path = extra / name if (extra / name).is_file() else cache / name
        raw = path.read_bytes()
        blob = hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
        if blob != entry['sha']:
            raise ValueError('Upstream Git blob differs: ' + name)
        text = raw.decode('utf-8')
        upstream[name] = dict(sha256=sha(raw), git_blob_sha1=blob, bytes=len(raw),
            filename_mentions={term: len(re.findall(re.escape(term), text, re.I))
                for term in ('FIRMWARE.BIN', 'ROMDATA.BIN', 'SETUP.ADJ')})

    c = (cache / 'decompiled/tz6_program_all.c').read_text()
    entries = set(int(m[1], 16) for m in re.finditer(
        r'^// === .* @ 0x(?:\.text::)?([0-9a-f]+) \(size=\d+\) ===', c, re.M))
    index = (extra / 'decompiled/functions_index.txt').read_text()
    indexed = set(int(m[1], 16) for m in re.finditer(
        r'^0x(?:\.text::)?([0-9a-f]+)\s+\d+\s+', index, re.M))
    known_tz6 = [dict(role=role, entry=hex(at), entry_in_C_export=at in entries,
                     entry_in_function_index=at in indexed) for role, at in (
        ('AHX startup job', 0x77948ec9), ('UPD startup wrapper', 0x77949177),
        ('ordinary update job', 0x77a717e7))]

    tz6_path = cache / 'decrypted_partitions/01_program.bin'
    tz6 = pinned(tz6_path, 'fea0b971eace25dc4d59a9c763dae0dcdb183703e23cd3a85fea9d2459417c21')
    full = pinned(cache / 'TZ6__130_DECRYPTED.bin',
        'a9f2e39b0e41808371c29289dd5042d96423c960fca9e2ab0e2294141c243265')
    boot = pinned(extra / 'decrypted_partitions/00_boot.bin',
        '0ae8a954a7a156162a5477a88a736b60a5febb806567514a4d5d6f34dd7a1898')
    models = [dict(model='TZ6 1.30', filenames=scan_strings(tz6, 0x77900000,
        [('entire decrypted update container, including boot', full), ('boot', boot)]))]
    gm1_path = ROOT / 'work/gm1-v11-decoded-verified/00_program.decoded.bin'
    gm1 = pinned(gm1_path, 'a96fb6da618b33207db0d357ac5e2513583aaa71dd01df44bed498e63992fabe')
    gm1s2 = pinned(ROOT / 'work/gm1-v11-decoded-verified/02_program2.decoded.bin',
        '7e8c7d96a95a505d5500fafbd076a56e95f27267708c1f02deb2606fcd304968')
    models.append(dict(model='GM1 0110', filenames=scan_strings(gm1, 0x40000000,
        [('program', gm1), ('program2', gm1s2)])))
    s = pinned(ROOT / 'work/goal-20261124/gm1s-nor-read-20261124-resume-1/nor-window.bin',
        '31a976014477704164844ccb9618bf5e920f50a0cc250ecf824ca9189d5f3230')
    models.append(dict(model='GM1S 0106', filenames=scan_strings(s, 0x40000000, [('entire NOR', s)])))
    g5 = pinned(ROOT / 'captures/gm5-flash-backup-9z320rtf/result/flash32m.bin',
        'c51dca467a8bd24c0be75915acb54692f9213a7d7b9896c5e50a010d830a35ca')
    models.append(dict(model='GM5 0111', filenames=scan_strings(g5, 0x40000000, [('entire NOR', g5)])))

    g5main_path = ROOT / 'work/gm5-region-package-2/expected-region-main.bin'
    g5main = pinned(g5main_path, '5364cde77a78a40fce270bf1c24642a9fbd2e6d7d3501bb38d8b806548a48d67')
    g5sec_path = ROOT / 'work/gm5-emulator-installed-initializers-final/private-inputs/installed-program2.bin'
    g5sec = pinned(g5sec_path, 'd3953f29553723e7375c537f2cf8e673ade4924e6c0de161243cf106575a74e7')
    s_main_path, s_sec_path = out / 'gm1s-main.data', out / 'gm1s-secondary.data'
    s_main_path.write_bytes(s[:0x800000]);s_sec_path.write_bytes(s[0x1400000:0x1760000])
    regions = []
    native = {}
    for label, path, raw, base, start, end in (
        ('TZ6 startup calls', tz6_path, tz6, 0x77900000, 0x779111c7, 0x77911216),
        ('TZ6 AHX job', tz6_path, tz6, 0x77900000, 0x77948ec9, 0x7794913d),
        ('TZ6 UPD wrapper', tz6_path, tz6, 0x77900000, 0x77949177, 0x7794933e),
        ('GM1 startup calls', gm1_path, gm1, 0x40000000, 0x4004ffe1, 0x4005002d),
        ('GM1S startup calls', s_main_path, s[:0x800000], 0x40000000, 0x4001d6c4, 0x4001d706),
        ('GM1S UPD wrapper', s_sec_path, s[0x1400000:0x1760000], 0x7bc00000, 0x7bd9daa5, 0x7bd9dc93),
        ('GM5 startup calls', g5main_path, g5main, 0x40000000, 0x4001d6c4, 0x4001d71d),
        ('GM5 UPD wrapper', g5sec_path, g5sec, 0x7bc00000, 0x7bda76c8, 0x7bda78b6)):
        text, count = checked_disassembly(path, raw, ROOT / 'work/toolchain/mn10300/mn103-dis',
            base, start, end)
        (out / (label.replace(' ', '-') + '.asm')).write_text(text)
        native[label] = text
        regions.append(dict(label=label, start=hex(start), end_exclusive=hex(end), instructions=count,
            native_sha256=sha(raw[start-base:end-base]), source_bytes_verified=True))

    links = []
    for model, raw, base, ahx_call, ahx, upd_call, upd in (
        ('TZ6', tz6, 0x77900000, 0x779111da, 0x77948ec9, 0x779111ed, 0x77949177),
        ('GM1', gm1, 0x40000000, 0x4005000a, 0x40158fe8, 0x40050011, 0x7bd97b79),
        ('GM1S', s, 0x40000000, 0x4001d6e3, 0x40132f79, 0x4001d6ea, 0x7bd9daa5),
        ('GM5 retained', g5main, 0x40000000, 0x4001d6fa, 0x40133485, 0x4001d701, 0x7bda76c8)):
        if call_target(raw, base, ahx_call) != ahx or call_target(raw, base, upd_call) != upd:
            raise ValueError('Startup CALL targets differ: ' + model)
        links.append(dict(model=model, AHX_call=hex(ahx_call), AHX_job=hex(ahx),
            UPD_call=hex(upd_call), UPD_wrapper=hex(upd)))
    if call_target(tz6, 0x77900000, 0x779492b6) != 0x77a717e7:
        raise ValueError('TZ6 UPD does not reach expected ordinary update job')
    if call_target(s[0x1400000:0x1760000], 0x7bc00000, 0x7bd9dbef) != 0x7bd4e76b:
        raise ValueError('GM1S UPD does not reach expected ordinary update job')
    if any(row['references'] for model in models for row in model['filenames']):
        raise ValueError('New filename reference requires review')
    result = dict(schema=1, source_repository='https://github.com/iampaulc/lumix-tz6-firmware-tools',
        source_commit=COMMIT, upstream_text_files=upstream, C_functions=len(entries),
        indexed_functions=len(indexed), known_TZ6_functions=known_tz6, models=models,
        native_regions=regions, verified_startup_counterparts=links,
        GM1S_UPD_job='0x7bd4e76b', GM1S_UPD_call='0x7bd9dbef',
        identified_FIRMWARE_BIN_import_function=None, identified_FIRMWARE_BIN_export_function=None,
        identified_ROMDATA_BIN_import_function=None, identified_ROMDATA_BIN_export_function=None,
        findings=[
            'The blueprint supplies filename positions and descriptive roles, not a BIN reader/writer function or code cross-reference.',
            'No BIN import/export function is identified in the C export, function index, Ghidra target list or repository evidence records.',
            'The C export/index omit known native AHX and UPD startup function entries; advertised decompilation success is not full firmware coverage.',
            'Verified native counterparts are AHX and ordinary UPD inputs, not a FIRMWARE.BIN export.',
            'The GM1S wrapper builds model-based UPD names and reaches its ordinary decoder job, independently of GM1/GM5 addresses.'],
        limits=[
            'No literal address-span references does not exclude computed, copied, aliased or externally supplied filenames.',
            'Semantic startup counterparts are not byte-identical implementations or proof of identical activation predicates.',
            'The GM5 startup control uses the explicitly identified retained main with a region change and retained secondary, not an entirely stock image.',
            'No FIRMWARE.BIN direction, accepted format, trigger, or active/dead-code conclusion is established.'],
        source_sha256=sha(Path(__file__).read_bytes()), downloaded_code_executed=False,
        native_execution_tests_run=False, camera_contacted=False, firmware_or_card_written=False)
    (out / 'audit.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(dict(C_functions=len(entries), indexed_functions=len(indexed),
        models=len(models), native_instruction_rows=sum(r['instructions'] for r in regions),
        startup_counterparts=len(links), BIN_import=None, BIN_export=None)), flush=True)
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache', type=Path, required=True)
    p.add_argument('--extra', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args();audit(a.cache, a.extra, a.out)

#!/usr/bin/env python3
"""Check original FZ30 restore record placement, conversion and EOF handling.

The form and string/file/exception paths are static primary-code evidence. Only
the separately audited original x86 numeric leaf was executed. This mapper does
not run Windows, a full file parser, USB, a driver or a camera.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

EXE = Path('work/service-software/fz30-files/fz30.exe')
METHODS = Path('work/service-software/fz30-method-table.json')
PIN = '5a5852ebb7f9455f61566634baf1861cec65d4b235032117c3612a93da63da70'
RESTORE = Path('evidence/fz30-restore-workflow.json')
RESTORE_SHA = '7319e88dc6053002d7226d0fed9f915755842cb9e42e0853d26ddc2336b927f2'
BACKUP = Path('evidence/fz30-backup-workflow.json')
BACKUP_SHA = '45a6cb1b011ad32300ea13bfe6caa8d4e094e17c4ae11deee5db73399fe5ea7f'
NUMERIC_SHA = '83b6c4ad9deeafe76e7679098be42e88952b74c3e3d29f329e0f12cb79cebae6'
AUDIT_SHA = '682a5f585e6f7c0b4c3f6c8f039fe1cb5697fbd7e6d2fc68d8f978f83cb823fc'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, why):
    if not ok:
        raise ValueError(why)


def build(numeric_root, audit_root, out, portable):
    raw = EXE.read_bytes()
    require(sha(raw) == PIN, 'Pinned executable changed')
    restore_raw, backup_raw = RESTORE.read_bytes(), BACKUP.read_bytes()
    require(sha(restore_raw) == RESTORE_SHA and sha(backup_raw) == BACKUP_SHA,
            'Checked parent workflow changed')
    restore, backup = json.loads(restore_raw), json.loads(backup_raw)
    numeric_raw = (numeric_root / 'report.json').read_bytes()
    audit_raw = (audit_root / 'summary.json').read_bytes()
    numeric, audit = json.loads(numeric_raw), json.loads(audit_raw)
    require(sha(numeric_raw) == NUMERIC_SHA and sha(audit_raw) == AUDIT_SHA
            and audit['passed'] and audit['model_summary_sha256'] == NUMERIC_SHA
            and numeric['executable_sha256'] == audit['executable_sha256'] == PIN
            and numeric['cases'] == audit['cases'] == 65793
            and numeric['observations'] == audit['original_instruction_observations'] == 3026139,
            'Counted numeric run/audit differs')
    for current, retained, expected in [
            (Path('tools/fz30_restore_numeric_probe.py'), numeric_root / 'probe-source.py', numeric['source_sha256']),
            (Path('tools/fz30_restore_numeric_audit.py'), audit_root / 'auditor-source.py', audit['auditor_sha256'])]:
        require(sha(current.read_bytes()) == sha(retained.read_bytes()) == expected,
                'Current/retained numeric source differs')
    require(sha((numeric_root / 'cases.jsonl').read_bytes()) == numeric['journal_sha256']
            == audit['journal_sha256'], 'Counted numeric journal changed')
    require(sha(Path(numeric['engine_path']).read_bytes()) == numeric['engine_sha256']
            == audit['engine_sha256'], 'Frozen numeric engine changed')

    pe = struct.unpack_from('<I', raw, 0x3c)[0]
    count = struct.unpack_from('<H', raw, pe + 6)[0]
    optsize = struct.unpack_from('<H', raw, pe + 20)[0]
    optional = pe + 24
    require(raw[pe:pe + 4] == b'PE\0\0'
            and struct.unpack_from('<H', raw, optional)[0] == 0x10b
            and struct.unpack_from('<I', raw, optional + 28)[0] == 0x400000,
            'Original PE32 identity differs')
    sections = []
    for i in range(count):
        _, rva, size, offset = struct.unpack_from('<4I', raw, optional + optsize + 40 * i + 8)
        sections.append((0x400000 + rva, size, offset))

    def original(at, n):
        rows = [s for s in sections if s[0] <= at < at + n <= s[0] + s[1]]
        require(len(rows) == 1, 'Original PE extent differs at ' + hex(at))
        base, _, offset = rows[0]
        return raw[offset + at - base:offset + at - base + n]

    def string(at):
        result = bytearray()
        for i in range(256):
            value = original(at + i, 1)[0]
            if value == 0:
                return result.decode('ascii')
            result.append(value)
        raise ValueError('Unbounded original string')

    sites, calls, branches, listings = [], [], [], []

    def expect(at, code):
        value = bytes.fromhex(code) if isinstance(code, str) else code
        require(original(at, len(value)) == value, 'Original instruction differs at ' + hex(at))
        sites.append(dict(address=at, bytes=len(value), sha256=sha(value)))

    def relative(at, opcode, target, inventory):
        prefix = bytes.fromhex(opcode)
        n = len(prefix) + (4 if len(prefix) > 1 or prefix in (b'\xe8', b'\xe9') else 1)
        require(original(at, len(prefix)) == prefix, 'Original branch opcode differs at ' + hex(at))
        displacement = int.from_bytes(original(at + len(prefix), n - len(prefix)), 'little', signed=True)
        require(at + n + displacement == target, 'Original branch target differs at ' + hex(at))
        inventory.append(dict(site=at, target=target, bytes=n))

    def call(at, target):
        relative(at, 'e8', target, calls)

    # Keep embedded jump-table bytes outside the instruction inventory.
    def listing(label, start, end):
        text = subprocess.run(['/usr/bin/objdump', '-d', '-z', '--start-address=' + hex(start),
                               '--stop-address=' + hex(end), str(EXE)],
                              check=True, capture_output=True, text=True).stdout
        cursor = start
        rows = []
        for line in text.splitlines():
            hit = re.fullmatch(r'\s+([0-9a-f]+):\s+((?:[0-9a-f]{2}\s*)+)', line.split('\t', 1)[0])
            if not hit:
                continue
            at, code = int(hit[1], 16), bytes.fromhex(hit[2])
            require(at == cursor and code == original(at, len(code)), 'Listing continuity/preimage differs')
            rows.append((at, code))
            cursor += len(code)
        require(cursor == end and rows, 'Complete listing differs: ' + label)
        listings.append((dict(name=label, start=start, end_exclusive=end, instructions=len(rows),
                              sha256=sha(text.encode())), text))
        return rows

    form = listing('form-prefix', 0x40fc5c, 0x40ff43)
    cell_rows = listing('form-cells-and-write-workflow', 0x40ff57, 0x41094c)
    form += cell_rows
    method, = [r for r in json.loads(METHODS.read_text())
               if r['method_name'] == 'FormActivate' and r['code_address'] == 0x40fc5c]
    offset = method['record_file_offset']
    length = raw[offset + 6]
    require(struct.unpack_from('<H', raw, offset)[0] == length + 7
            and struct.unpack_from('<I', raw, offset + 2)[0] == 0x40fc5c
            and raw[offset + 7:offset + 7 + length] == b'FormActivate', 'Original compiler binding differs')
    expect(0x40fc78, '33d233c9899558ffffff898d54ffffff')
    expect(0x40fd2c, '6834934b00')
    expect(0x40fd88, '6837934b00')
    require(string(0x4b9334) == string(0x4b9337) == 'r', 'Input text modes differ')
    call(0x40fd68, 0x4a83f4)
    call(0x40fdc4, 0x4a83f4)
    relative(0x40fde9, '0f85', 0x410417, branches)
    expect(0x40fe9e, 'b901000000ba01000000')
    call(0x40fea8, 0x4b1c5c)
    expect(0x40feb1, 'ba4a934b00')
    require(string(0x4b934a) == 'H', 'Original marker differs')
    call(0x40fec5, 0x4b1a7c)
    relative(0x40feee, '0f84', 0x4103f4, branches)
    expect(0x40fef7, 'b905000000ba01000000')
    call(0x40ff01, 0x4b1b04)
    expect(0x40ff10, 'bf01000000')
    expect(0x40ff1b, '8d9894dc4c00')
    expect(0x40ff27, '8db094bc4c00')
    expect(0x40ff2d, '8b8554ffffff83f804')
    relative(0x40ff36, '0f87', 0x4103e8, branches)
    expect(0x40ff3c, 'ff248543ff4000')
    starts = list(struct.unpack('<5I', original(0x40ff43, 20)))
    require(starts == [0x40ff57, 0x41003d, 0x410123, 0x410211, 0x4102ff], 'Original bank table differs')
    boundaries = starts + [0x4103e8]
    banks = []
    for bank, (start, end) in enumerate(zip(boundaries, boundaries[1:])):
        rows = [(at, code) for at, code in cell_rows if start <= at < end]
        direct = [(at, at + 5 + int.from_bytes(code[1:], 'little', signed=True))
                  for at, code in rows if len(code) == 5 and code[0] == 0xe8]
        substrings = [at for at, target in direct if target == 0x4b1c5c]
        conversions = [at for at, target in direct if target == 0x4242b8]
        joins = [at for at, target in direct if target == 0x4b1d40]
        require(len(substrings) == len(conversions) == len(joins) == 2, 'Two half-cell paths differ')
        for half, (substring, conversion, join) in enumerate(zip(substrings, conversions, joins)):
            call(substring, 0x4b1c5c)
            call(conversion, 0x4242b8)
            call(join, 0x4b1d40)
            before = [code for at, code in rows if at < substring][-3:]
            wanted = [bytes.fromhex('b902000000'), bytes.fromhex('8d45fc'),
                      bytes.fromhex('8d5702' if half == 0 else '8bd7')]
            require(len(before) == 3 and set(before) == set(wanted), 'Half-cell substring fields differ')
            prefix = 0x4b934c + bank * 4 + half * 2
            expect(join - 5, b'\xb8' + struct.pack('<I', prefix))
            require(string(prefix) == 'x', 'Original numeric prefix differs')
            store = bytes.fromhex('8806') if bank == 0 else bytes.fromhex('8803') if bank == 1 else b'\x88\x83' + struct.pack('<I', (bank - 1) * 8192)
            expect(conversion + 5, store)
            # Each byte store advances the shared byte index, even though the
            # two halves of a word are consumed in reverse text order.
            increment = conversion + 5 + len(store) + 1
            expect(increment, 'ff8558ffffff')
        banks.append(dict(bank=bank, code_start=start, code_end_exclusive=end,
                          host_buffer=0x4cbc94 if bank == 0 else 0x4cdc94 + (bank - 1) * 8192,
                          bytes=8192, numeric_calls=conversions,
                          text_half_order=['positions cell+2..cell+3 -> low byte',
                                           'positions cell..cell+1 -> high byte']))
    expect(0x4103e8, '83c70583ff50')
    relative(0x4103ee, '0f8e', 0x40ff2d, branches)
    expect(0x4103f4, '81bd58ffffff00200000')
    relative(0x4103fe, '7c', 0x410417, branches)
    expect(0x410400, '33c9898d58ffffffff8554ffffff83bd54ffffff04')
    relative(0x410415, '7f', 0x41043a, branches)
    expect(0x410417, '8b855cffffff8d9554feffff5068ff00000052')
    call(0x41042a, 0x4a807c)
    relative(0x410434, '0f85', 0x40fe51, branches)
    call(0x410441, 0x4a7f4c)
    expect(0x410447, 'ba60934b00')
    require(string(0x4b9360) == '**', 'Original constructor-pattern comparison differs')
    call(0x410466, 0x4b1a7c)
    relative(0x41047f, '0f84', 0x4107fd, branches)
    # The entire EOF-to-full-upload selector has no bank/count validator. Its
    # calls are close, string construction, equality and string release only.
    after_eof = [(at, code) for at, code in cell_rows if 0x41043a <= at < 0x410485]
    targets = [at + 5 + int.from_bytes(code[1:], 'little', signed=True)
               for at, code in after_eof if len(code) == 5 and code[0] == 0xe8]
    require(targets == [0x4a7f4c, 0x4b1834, 0x4b1a7c, 0x4b1998]
            and not any(b'\x58\xff\xff\xff' in code or b'\x54\xff\xff\xff' in code
                        for _, code in after_eof), 'EOF path gained a parsed-count check')
    require(len(restore['full_transfers']) == 5 and backup['total_settings_bytes'] == 40960,
            'Parent full-transfer geometry differs')

    listing('string-equality-wrapper', 0x4b1a7c, 0x4b1a92)
    listing('string-byte-comparison', 0x43496c, 0x434a0e)
    call(0x4b1a84, 0x43496c)
    expect(0x4b1a89, '0f94c083e001')
    expect(0x434983, '8b46fc8b57fc29d0')
    expect(0x4349c1, '8b0e8b1f38d9')
    listing('string-delete-wrapper', 0x4b1b04, 0x4b1b2a)
    listing('string-delete-body', 0x434ac0, 0x434b08)
    call(0x4b1b1d, 0x434ac0)
    expect(0x434ad4, '8b4afc4e')
    expect(0x434ae2, '29f139cf7e0289cf')
    call(0x434af1, 0x432d58)
    listing('string-substring', 0x4b1c5c, 0x4b1d40)
    call(0x4b1c78, 0x4b1818)
    expect(0x4b1c7d, '3bc37c06837dd0017d48')
    expect(0x4b1ccf, '83fb017d05bb01000000')
    expect(0x4b1cd9, '8bf02bf3463b75d07e038b75d0')
    expect(0x4b1cec, '8b1703d34a8d45f88bce')
    call(0x4b1cf6, 0x4b18a8)
    listing('file-line-reader', 0x4a807c, 0x4a81b7)
    expect(0x4a809c, 'ff4d0c')
    expect(0x4a80c4, '6a0a')
    expect(0x4a8146, '83ff0a')
    expect(0x4a8197, 'c60600f6431210')
    listing('numeric-wrapper', 0x4242b8, 0x4242f1)
    call(0x4242c3, 0x433300)
    expect(0x4242ca, '833c2400')
    relative(0x4242ce, '74', 0x4242e9, branches)
    call(0x4242e4, 0x423d04)
    listing('conversion-exception-constructor', 0x423d04, 0x423d26)
    call(0x423d18, 0x426664)
    call(0x423d1d, 0x4341d0)
    listing('exception-raiser-prefix', 0x4341d0, 0x4341f8)
    expect(0x4341eb, '68defaed0e')
    expect(0x4341f1, 'ff25e8604d00')
    # The raiser jumps through a runtime slot, rather than directly through the
    # PE import table. Check the actual initializer and its imported thunk.
    listing('exception-slot-assignment', 0x436890, 0x43689a)
    expect(0x436890, 'c705e8604d00b6204b00')
    listing('exception-import-thunk', 0x4b20b6, 0x4b20bc)
    expect(0x4b20b6, 'ff25a0d34d00')
    imports = {}
    descriptor = 0x400000 + struct.unpack_from('<I', raw, optional + 104)[0]
    while True:
        ilt, _, _, name, iat = struct.unpack('<5I', original(descriptor, 20))
        if not any((ilt, name, iat)):
            break
        dll = string(0x400000 + name)
        ilt = ilt or iat
        i = 0
        while True:
            value = struct.unpack('<I', original(0x400000 + ilt + 4 * i, 4))[0]
            if not value:
                break
            if not value & 0x80000000:
                imports[0x400000 + iat + 4 * i] = (dll, string(0x400000 + value + 2))
            i += 1
        descriptor += 20
    require(imports[0x4dd3a0][1] == 'RaiseException', 'Conversion exception import differs')

    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    (out / 'mapper-source.py').write_bytes(Path(__file__).read_bytes())
    for meta, text in listings:
        (out / (meta['name'] + '.txt')).write_text(text)
    result = dict(
        schema=1, passed=True, model='DMC-FZ30', kind='Original restore record/error/EOF map plus audited numeric leaf',
        executable_sha256=PIN, source_sha256=sha(Path(__file__).read_bytes()),
        method_inventory_sha256=sha(METHODS.read_bytes()),
        method_binding=dict(name='FormActivate', address=0x40fc5c, record_offset=offset),
        parent_restore_map_sha256=RESTORE_SHA, parent_backup_map_sha256=BACKUP_SHA,
        checked_instruction_sites=sites, checked_CALL_links=calls, checked_branches=branches,
        embedded_data=dict(address=0x40ff43, bytes=20, bank_targets=starts,
                           sha256=sha(original(0x40ff43, 20)), counted_as_instructions=False),
        private_listings=[m for m, _ in listings],
        numeric_execution=dict(summary_sha256=NUMERIC_SHA, audit_sha256=AUDIT_SHA,
                               cases=audit['cases'], original_instruction_observations=audit['original_instruction_observations'],
                               numeric_successes=audit['numeric_successes'], checked_RAM_bytes=audit['checked_RAM_bytes'],
                               scope='Only original x86 leaf433300 with x prefix and every zero/one/two-byte raw half-cell; no file/string/exception/USB execution',
                               counted_in_camera_USB_catalog=False),
        file_reader=dict(entry=0x4a807c, open_mode='r', buffer_limit=255, max_bytes_before_terminator=254,
                         stops_on='LF, capacity, EOF or stream error; LF is retained when present',
                         long_lines='Each returned fragment is checked separately; no continuation reconstruction in the form',
                         physical_Windows_text_translation_executed=False),
        record=dict(marker='H', marker_case_sensitive=True, required_first_position=1,
                    prefix_characters_deleted=5, row_label_parsed_for_address=False,
                    headings_used_to_select_banks=False, non_H_records_skipped=True,
                    cells_per_record=16, first_cell_1_based=1, cell_stride=5,
                    half_substring_count=2, numeric_prefix='x',
                    separators_validated=False, trailing_characters_beyond_cells_ignored=True,
                    word_order='Text high half first; low half is parsed/stored first. Text1234 -> RAM3412.',
                    short_substrings='Clamped to available characters; empty reaches conversion error, one hex digit can be accepted',
                    numeric_digit_alphabet='0123456789ABCDEFabcdef',
                    numeric_NUL='C-string terminates at the first NUL; original line-to-string and substring behavior are static, not executed'),
        placement=dict(banks=banks, bytes_per_accepted_record=32, records_per_bank=256,
                       total_records=1280, total_settings_bytes=40960,
                       algorithm='Accepted H record order chooses bank/offset; reset byte offset and advance bank each8192 bytes',
                       stops_reading_after_five_full_banks=True),
        EOF_handling=dict(close_site=0x410441, full_pattern='**', full_write_entry=0x410485,
                          validates_all_banks_parsed=False,
                          behavior='NULL read, including EOF/error, proceeds to constructor-pattern selection without a complete-data check; full mode then attempts the five parent transfers',
                          unfilled_bytes='Retain existing global-buffer contents; this form has no explicit clearing of those buffers',
                          empty_or_whole_record_truncated_file='Statically reaches full write workflow after successful open; physical writes not executed'),
        conversion_error=dict(wrapper=0x4242b8, numeric_leaf=0x433300, constructor=0x423d04,
                              raiser=0x4341d0, runtime_slot=0x4d60e8, slot_assignment_site=0x436890,
                              slot_target_thunk=0x4b20b6, IAT=0x4dd3a0, DLL=imports[0x4dd3a0][0], API='RaiseException',
                              exception_code=0x0eedfade, numeric_status_zero_means_success=True,
                              earlier_host_buffer_byte_stores_rolled_back_in_form=False,
                              malformed_numeric_cell='Branches to conversion exception instead of normal five-write path; no full Windows exception/UI execution claim'),
        validation_scope=dict(form_string_file_exception_paths='Static original-code checks',
                              numeric_leaf='Original x86 instructions executed and independently audited',
                              checksum_or_model_or_version_or_printed_address_check_in_form=False,
                              full_file_parser_executed=False, Windows_OS_or_application_started=False,
                              driver_or_camera_contacted=False, newer_model_restore_compatibility_proven=False,
                              physical_USB_or_storage_result_proven=False))
    encoded = json.dumps(result, indent=2) + '\n'
    (out / 'report.json').write_text(encoded)
    portable.parent.mkdir(parents=True, exist_ok=True)
    portable.write_text(encoded)
    print(json.dumps(dict(passed=True, checked_sites=len(sites), CALL_links=len(calls), branches=len(branches),
                          original_listing_rows=sum(m['instructions'] for m, _ in listings),
                          numeric_cases=audit['cases'], sha256=sha(encoded.encode()))))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--numeric', type=Path, required=True)
    parser.add_argument('--numeric-audit', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--portable', type=Path, required=True)
    args = parser.parse_args()
    build(args.numeric, args.numeric_audit, args.out, args.portable)

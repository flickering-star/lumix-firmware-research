#!/usr/bin/env python3
"""Map the retained FZ30 memory editor's read, write and ROM Write actions.

Static original-PE/compiler-record evidence. Does not start Windows, emulate
the editor, send USB, or identify a physical ROM/EEPROM chip from a UI name.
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
MENU = Path('work/service-software/fz30-files/submenu.txt')
PIN = '5a5852ebb7f9455f61566634baf1861cec65d4b235032117c3612a93da63da70'
MENU_SHA = 'c5ef12a04767d04c7295359ba73ad2650b82975444e584342efcfd711810d0d6'
PARENT = Path('evidence/fz30-service-operations.json')
PARENT_SHA = 'e5edf737eaae683a358980d748463e0539fbab51b1e1920fbe5f34ad2cae7c2a'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, why):
    if not ok:
        raise ValueError(why)


def build(out, portable):
    raw = EXE.read_bytes()
    require(sha(raw) == PIN and sha(MENU.read_bytes()) == MENU_SHA
            and sha(PARENT.read_bytes()) == PARENT_SHA, 'Original inputs/parent changed')
    require(b'Editing the memory' in MENU.read_bytes(), 'Original editor menu differs')
    pe = struct.unpack_from('<I', raw, 0x3c)[0]
    count, opt = struct.unpack_from('<H', raw, pe + 6)[0], struct.unpack_from('<H', raw, pe + 20)[0]
    require(raw[pe:pe + 4] == b'PE\0\0'
            and struct.unpack_from('<I', raw, pe + 52)[0] == 0x400000, 'Original PE32 differs')
    sections = []
    for i in range(count):
        _, rva, size, offset = struct.unpack_from('<4I', raw, pe + 24 + opt + 40 * i + 8)
        sections.append((0x400000 + rva, size, offset))

    def original(at, n):
        rows = [s for s in sections if s[0] <= at < at + n <= s[0] + s[1]]
        require(len(rows) == 1, 'Original PE extent differs')
        base, _, offset = rows[0]
        return raw[offset + at - base:offset + at - base + n]

    sites, calls, bindings, listings = [], [], [], []

    def expect(at, code):
        value = bytes.fromhex(code)
        require(original(at, len(value)) == value, 'Original instruction differs at ' + hex(at))
        sites.append(dict(address=at, bytes=len(value), sha256=sha(value)))

    def call(at, target):
        value = original(at, 5)
        require(value[0] == 0xe8 and at + 5 + int.from_bytes(value[1:], 'little', signed=True) == target,
                'Original CALL differs at ' + hex(at))
        calls.append(dict(site=at, target=target))

    methods = json.loads(METHODS.read_text())
    for name, at in [('Edit01Click', 0x405ff4), ('FormActivate', 0x402838),
                     ('RomRadioButtonClick', 0x402908), ('BufferRadioButtonClick', 0x402978),
                     ('Win1ReadButtonClick', 0x403050), ('Win2ReadButtonClick', 0x40402c),
                     ('Win1WriteButtonClick', 0x403498), ('Win2WriteButtonClick', 0x404474),
                     ('RomWriteButtonClick', 0x404e00), ('UpdateRadioButtonClick', 0x404f24),
                     ('AdjustRadioButtonClick', 0x404f2c), ('SpyUpdateButtonClick', 0x404f34),
                     ('SpyAdjustButtonClick', 0x404f3c)]:
        row, = [r for r in methods if r['method_name'] == name and r['code_address'] == at]
        offset = row['record_file_offset']
        n = raw[offset + 6]
        require(struct.unpack_from('<H', raw, offset)[0] == n + 7
                and struct.unpack_from('<I', raw, offset + 2)[0] == at
                and raw[offset + 7:offset + 7 + n].decode('ascii') == name, 'Original compiler binding differs')
        bindings.append(dict(name=name, address=at, record_offset=offset))
    decoded = {}
    for label, start, end in [
            ('editor-menu', 0x405ff4, 0x40605c), ('activation', 0x402838, 0x402908),
            ('ROM-buffer-selection', 0x402908, 0x4029e8), ('read-routing', 0x402a90, 0x402ae8),
            ('win1-read', 0x403050, 0x40321c), ('win2-read', 0x40402c, 0x4041f8),
            ('win1-write', 0x403498, 0x403ac4), ('win2-write', 0x404474, 0x404aa0),
            ('ROM-write', 0x404e00, 0x404f24), ('area-selection', 0x404f24, 0x404f44),
            ('word-readers', 0x40d030, 0x40d1e8), ('word-writer', 0x40d1e8, 0x40d2d4),
            ('commit', 0x40d2d4, 0x40d390), ('LE16-result', 0x40d390, 0x40d3a8)]:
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
            require(at == cursor and code == original(at, len(code)), 'Original listing continuity/preimage differs')
            rows.append((at, code))
            cursor += len(code)
        require(cursor == end and rows, 'Complete original listing differs: ' + label)
        decoded[label] = rows
        listings.append((dict(name=label, start=start, end_exclusive=end, instructions=len(rows),
                              sha256=sha(text.encode())), text))
    call(0x406011, 0x4027b0)
    # Both editor windows use this one area/mode routing function.
    call(0x40317c, 0x402a90)
    call(0x404158, 0x402a90)
    expect(0x40290b, '33c08883a4030000')
    expect(0x40297b, 'b0018883a4030000')
    expect(0x4028f8, 'c683a603000010c683a703000010')
    expect(0x404f24, 'c680a603000010c3')
    expect(0x404f2c, 'c680a603000020c3')
    expect(0x404f34, 'c680a703000010c3')
    expect(0x404f3c, 'c680a703000020c3')
    expect(0x402a90, '80b8a603000010')
    expect(0x402a99, '81faff0f00007e0e33c0c3')
    expect(0x402aa4, '81faff3f00007e0333c0c3')
    expect(0x402aaf, '80b8a4030000017517')
    expect(0x402ac0, '8a80a60300009187d1')
    expect(0x402ad7, '8a80a60300009187d1')
    call(0x402ac9, 0x40d030)
    call(0x402ae0, 0x40d10c)
    # Payload in both readers is LE16 word index followed by the area byte.
    for base, opcode in [(0x40d030, 0x35), (0x40d10c, 0x38)]:
        expect(base + 0x73, '24ffc1e908880424884c2401885424026a03')
        expect(base + 0x8a, 'b208b1' + bytes([opcode]).hex())
        call(base + 0x90, 0x40cdbc)
        expect(base + 0xbe, '8b15301c4c008bc383c204')
        call(base + 0xc9, 0x40d390)
    expect(0x40d398, '8a0a428808408a128810')
    # Full-width index/value become LOW16 fields, not single byte editing.
    expect(0x40d263, '80e3ffc1e908885df8884df98bce80e1ff884dfa8bcec1e908884dfb8855fc')
    expect(0x40d282, '6a008d55f86a0552b208b134')
    call(0x40d28e, 0x40cec8)
    windows = []
    for window, start, write_call, update_limit, fixed_limit, spy_calls in [
            (1, 0x403498, 0x4036c6, 0x403684, 0x40369a, [0x403869, 0x403a60]),
            (2, 0x404474, 0x4046a2, 0x404660, 0x404676, [0x404845, 0x404a3c])]:
        expect(update_limit, '81ffff0f0000')
        expect(fixed_limit, '81ffff3f0000')
        expect(write_call - 8, '8bcf8a93a6030000')
        call(write_call, 0x40d1e8)
        # EAX (write result) is overwritten by a control getter; no result test.
        expect(write_call + 5, '8b833c0300008b10ff92c40000003c01')
        for at in spy_calls:
            expect(at - 8, '8bcf8a93a7030000')
            call(at, 0x40d030)
        rows = decoded['win' + str(window) + '-write']
        transport = [at + 5 + int.from_bytes(code[1:], 'little', signed=True)
                     for at, code in rows if len(code) == 5 and code[0] == 0xe8
                     and 0x40c000 <= at + 5 + int.from_bytes(code[1:], 'little', signed=True) < 0x40f000]
        require(transport == [0x40d1e8, 0x40d030, 0x40d030], 'Editor write gained another transport helper')
        windows.append(dict(window=window, handler=start, write_call=write_call, opcode=0x34,
                            direct_camera_helper_sequence=['34 word write', 'conditional35 spy read', 'conditional35 spy read'],
                            writer_result_checked_by_handler=False, commit_requested_by_this_handler=False))
    # ROM Write checks only that either window's address string is nonempty,
    # then invokes the shared commit helper with no address or data argument.
    expect(0x404e45, '8b8304030000')
    expect(0x404e7c, '8b835c030000')
    call(0x404e68, 0x4b1a94)
    call(0x404e9f, 0x4b1a94)
    require(original(0x4b3798, 2) == b'\0\0', 'Original empty comparison strings differ')
    expect(0x404efd, '84c9740c')
    call(0x404f08, 0x40d2d4)
    expect(0x404f0d, 'c683a503000000')
    expect(0x40d342, '6a006a048d54240852b137b208')
    call(0x40d34f, 0x40cec8)
    # The helpers themselves guard demo/service-ready/busy state. These are
    # host globals, not extra camera packet fields or observed camera gates.
    expect(0x40d036, '803de0774b0001')
    expect(0x40d046, '833de4774b0001')
    expect(0x40d06f, '833de8774b0000')
    expect(0x40d1ee, '803de0774b0001')
    expect(0x40d206, '833de4774b0001')
    expect(0x40d22f, '833de8774b0000')
    expect(0x40d2d7, '803de0774b0001')
    expect(0x40d2e8, '833de4774b0001')
    expect(0x40d30f, '833de8774b0000')

    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    (out / 'mapper-source.py').write_bytes(Path(__file__).read_bytes())
    for meta, text in listings:
        (out / (meta['name'] + '.txt')).write_text(text)
    result = dict(
        schema=1, passed=True, model='DMC-FZ30', kind='Static named memory-editor actions and packet fields',
        executable_sha256=PIN, menu_sha256=MENU_SHA, parent_operations_sha256=PARENT_SHA,
        source_sha256=sha(Path(__file__).read_bytes()), method_inventory_sha256=sha(METHODS.read_bytes()),
        method_bindings=bindings, checked_instruction_sites=sites, checked_CALL_links=calls,
        private_listings=[meta for meta, _ in listings],
        editor_state=dict(read_view_offset=932, ROM_value=0, buffer_value=1, busy_offset=933,
                          edit_area_offset=934, spy_area_offset=935, update_area=0x10, adjustment_area=0x20,
                          initial_areas=0x10, initial_read_view='Copied from existing radio state; not assumed'),
        reads=dict(handlers=[0x403050, 0x40402c], routing=0x402a90,
                   buffer=dict(opcode=0x35, helper=0x40d030), ROM=dict(opcode=0x38, helper=0x40d10c),
                   payload_bytes=3, fields=['LE16 word index', 'area byte'], reply='LE16 from host response buffer+4',
                   value_width_bits=16, update_upper_index=0xfff, adjustment_upper_index=0x3fff,
                   bounds_comparison='Signed upper-bound comparisons; no complete input-sanitization claim',
                   too_large_index='Routing helper returns zero locally before any transport helper call',
                   arbitrary_program_address_reader=False),
        writes=dict(windows=windows, helper=0x40d1e8, opcode=0x34, payload_bytes=5,
                    fields=['LE16 word index', 'LE16 value', 'area byte'], value_width_bits=16,
                    uses_edit_area_regardless_of_read_view=True, spy_reads_use_separate_area=True,
                    high_index_and_value_bits='Packet construction retains only low16 of each host integer',
                    persistent_completion_established=False),
        ROM_Write=dict(handler=0x404e00, helper=0x40d2d4, opcode=0x37,
                       host_UI_guard='Either editor window address text is nonempty, plus shared host busy/ready gates',
                       address_or_data_passed_to_commit_helper=False, payload_bytes=4,
                       payload_contents='Uninitialized helper-local stack bytes; not a canonical four-zero payload',
                       helper_result_checked_by_handler=False, meaning='Separate settings-save request',
                       arbitrary_firmware_programmer_established=False, separate_physical_ROM_chip_established=False),
        host_helper_gates=dict(demo_byte=0x4b77e0, required_ready_dword=0x4b77e4, busy_dword=0x4b77e8,
                               required_ready_value=1, required_busy_value=0,
                               scope='Historical PC helper guards, not physical USB or camera entry conditions'),
        limitations=dict(static_primary_code_only=True, Windows_application_or_driver_started=False,
                         editor_or_helpers_emulated=False, camera_contacted=False,
                         full_UI_error_state_or_physical_save_verified=False,
                         menu_claims_per_one_byte_but_packets_are_16_bit_words=True,
                         newer_camera_or_physical_chip_compatibility_proven=False))
    encoded = json.dumps(result, indent=2) + '\n'
    (out / 'report.json').write_text(encoded)
    portable.parent.mkdir(parents=True, exist_ok=True)
    portable.write_text(encoded)
    print(json.dumps(dict(passed=True, method_bindings=len(bindings), checked_sites=len(sites), CALL_links=len(calls),
                          listing_rows=sum(meta['instructions'] for meta, _ in listings), sha256=sha(encoded.encode()))))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--portable', type=Path, required=True)
    args = parser.parse_args()
    build(args.out, args.portable)

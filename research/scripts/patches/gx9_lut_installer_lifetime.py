"""Inspect the compiled GX9 LUT installer handoff without executing code.

The temporary prefix must restore its entire frame and tail-branch to shared
initialization. Its stable API object and return continuation belong to the
unchanged resident loader. This closes that software lifetime dependency, not
physical RAM/cache/other-core ownership or a camera boot.
"""
import json
from pathlib import Path

from gx9_lut_layout import LAYOUT
from gx9_plugin_resident_build import CTX, PLATFORM, STAGE, CAPACITY
from gx9_sd_boot_inventory import sha
from lumix_usb_source_atlas import Decoder, cfg

SOURCE = Path('research/gx9_lut_install_sd.c')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sequence(graph, address, expected):
    instructions = {i['at']: i for i in graph['instructions']}
    result = []
    for text in expected:
        row = instructions.get(address)
        require(row is not None and row['text'] == text,
            'Compiled installer/resident handoff differs at ' + hex(address))
        result.append(row)
        address += row['size']
    return result


def qualify(code, file, resident):
    api = CTX + 12
    require(LAYOUT['LIBRARY_WORKSPACE_ADDRESS'] == STAGE and
        LAYOUT['LIBRARY_WORKSPACE_CAPACITY'] == CAPACITY and
        CTX + 2176 <= STAGE and len(code) <= 4096,
        'Installer/API/workspace lifetime bounds differ')
    require(file.read_bytes() == code, 'Compiled installer listing input differs')
    require('__attribute__((musttail)) return' in SOURCE.read_text(),
        'Installer source does not require compiler-enforced tail dispatch')
    decoder = Decoder([dict(path=file, base=STAGE, raw=code)], arm=True)
    graph = cfg(decoder, STAGE, set())
    require(not graph['tail_entries'] and all(row['reason'] in
        ('indirect_call', 'indirect_branch') for row in graph['unresolved']),
        'Installer control-flow decoding is incomplete')
    branches = [row for row in graph['unresolved'] if row['reason'] == 'indirect_branch']
    require(len(branches) == 1 and branches[0]['at'] == STAGE + len(code) - 2 and
        branches[0]['text'] == 'bx\tr1', 'Installer has an unreviewed terminal branch')
    # The slice header and per-chunk CRC array grow when readonly vectors
    # become a separate slice. Decode the actual bounded local frame, then
    # require its EXACT inverse in the success tail. Register saves and API
    # register construction retain their independently checked instructions.
    locals_row=next((row for row in graph['instructions'] if row['at']==STAGE+8),None)
    require(locals_row is not None and locals_row['text'].startswith('sub\tsp, #'),
        'Installer has no reviewed local-frame allocation')
    frame=int(locals_row['text'].split('#',1)[1],0)
    require(256<=frame<=512 and frame%4==0, 'Installer local-frame bounds differ')
    prologue = sequence(graph, STAGE, [
        'push\t{r4, r5, r6, r7, lr}', 'add\tr7, sp, #0xc',
        'push.w\t{r8, sb, sl, fp}', 'sub\tsp, #'+hex(frame)])
    argument = sequence(graph, STAGE + 12, [
        f'movw\tr4, #{hex(api & 0xffff)}', f'movt\tr4, #{hex(api >> 16)}', 'cmp\tr0, r4'])
    # The compiler's successful tail is deliberately qualified in full. SP
    # has the same caller value and LR is restored before BX, not set by BLX.
    tail = sequence(graph, branches[0]['at'] - 44, [
        f'mov.w\tr0, #{hex(LAYOUT["IMAGE_BYTES"])}',
        f'movw\tr1, #{hex((LAYOUT["IMAGE_ADDRESS"] | 1) & 0xffff)}',
        'str\tr0, [r4, #0x14]',
        f'movw\tr0, #{hex(LAYOUT["IMAGE_ADDRESS"] & 0xffff)}',
        f'movt\tr0, #{hex(LAYOUT["IMAGE_ADDRESS"] >> 16)}',
        f'movt\tr1, #{hex(LAYOUT["IMAGE_ADDRESS"] >> 16)}',
        'str\tr0, [r4, #0x10]',
        'ldr\tr0, [r4, #0xc]', 'orr\tr0, r0, #4', 'str\tr0, [r4, #0xc]',
        'mov\tr0, r4', 'add\tsp, #'+hex(frame),
        'pop.w\t{r8, sb, sl, fp}', 'pop.w\t{r4, r5, r6, r7, lr}', 'bx\tr1'])
    require(tail[-1]['at'] + tail[-1]['size'] == STAGE + len(code),
        'Bytes remain after installer tail dispatch')
    # No intervening R4 definition may substitute a different API object.
    allowed = {argument[0]['at'], argument[1]['at'], tail[-2]['at']}
    for row in graph['instructions']:
        native = next(decoder.cs.disasm(bytes.fromhex(row['hex']), row['at'], count=1))
        written = {decoder.cs.reg_name(reg) for reg in native.regs_access()[1]}
        if 'r4' in written and not ('pc' in written or row['at'] in allowed):
            raise ValueError('Resident API register is reassigned before tail dispatch')
    manifest_bytes = (resident/'manifest.json').read_bytes()
    manifest = json.loads(manifest_bytes)
    require(manifest['passed'] and manifest['target_firmware'] == '1.5' and
        manifest['plugin_staging_address'] == STAGE and manifest['plugin_staging_bytes'] == CAPACITY,
        'Named native loader manifest differs')
    entry = next(row for row in manifest['slices'] if row['name'] == 'fixed_entry')
    resident_file = resident/entry['file']
    resident_code = resident_file.read_bytes()
    require(sha(resident_code) == entry['sha256'] and entry['address'] == PLATFORM and
        len(resident_code) == entry['bytes'], 'Resident entry digest differs')
    rd = Decoder([dict(path=resident_file, base=PLATFORM, raw=resident_code)], arm=True)
    rg = cfg(rd, PLATFORM, set())
    # Actual fixed-loader register construction: R5=0475b018; SB is advanced
    # by34 to0475b04c. These pinned native compiled bytes establish the API
    # pointer passed by BLX, independently of the installer's runtime check.
    binding = sequence(rg, 0x0475a04e, ['movw\tr5, #0xb018'])
    binding += sequence(rg, 0x0475a064, ['movt\tr5, #0x475'])
    binding += sequence(rg, 0x0475a210, ['mov\tsb, r5'])
    binding += sequence(rg, 0x0475a218, ['str\tr0, [sb, #0x34]!'])
    invoke = sequence(rg, 0x0475a27e, [
        'ldr.w\tr1, [sb, #0x38]', 'mov\tr0, sb', 'blx\tr1',
        'movs\tr6, #2', 'str.w\tr0, [sb, #0x3c]'])
    return_pc = invoke[3]['at']
    require(not STAGE <= return_pc < STAGE+CAPACITY,
        'Loader return continuation lies in temporary installer memory')
    post = cfg(rd, return_pc, set())
    require(not post['tail_entries'] and post['returns'] and
        all(row['reason'] == 'indirect_call' for row in post['unresolved']),
        'Resident post-plugin continuation has unresolved branches')
    # The continuation records status and releases its own media preparation;
    # the API image words16/20 are not read after a returning plugin.
    uses = [row for row in post['instructions'] if '[sb' in row['text']]
    require(uses == [invoke[4]], 'Resident continuation consumes API image fields')
    return dict(schema=1, date='2026-12-02', target_firmware='1.5',
        source_sha256=sha(SOURCE.read_bytes()), qualifier_sha256=sha(Path(__file__).read_bytes()),
        installer_sha256=sha(code), installer_bytes=len(code),
        decoded_instruction_rows=len(graph['instructions']),
        resident_manifest_sha256=sha(manifest_bytes), resident_entry_sha256=sha(resident_code),
        api_address=hex(api), api_bytes=48, api_outside_temporary_load_area=True,
        API_image_descriptor_updated_only_after_install_file_closed=True,
        shared_initializer_SD_only_settings_flag_set_after_install_close=True,
        installer_prologue=prologue, resident_API_binding=binding, checked_API_argument=argument,
        successful_tail=tail, resident_invocation=invoke,
        resident_post_plugin_instructions=post['instructions'],
        caller_frame_bytes=36+frame, entire_caller_frame_restored_before_shared_initializer=True,
        callee_saved_registers_and_original_LR_restored_before_tail=True,
        initializer_return_PC=hex(return_pc), initializer_returns_directly_to_resident_loader=True,
        no_successful_return_or_callback_into_temporary_installer_required=True,
        loader_does_not_consume_replaced_API_image_words_after_return=True,
        resident_code_matches_named_loader_manifest=True,
        shared_initializer_destination=hex(LAYOUT['IMAGE_ADDRESS'] | 1),
        staging_bounds_changed=False, workspace_reuse_after_tail_dispatch=True,
        actual_cache_DMA_other_core_and_camera_lifetimes_proved=False,
        tests_run=False, native_execution=False, C_execution=False, camera_contacted=False)

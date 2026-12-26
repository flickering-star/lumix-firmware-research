"""Pinned native startup and shared SD ranges: firmware edits are forbidden.

Hashes come from the reviewed original GM1 and GM5 0110/0111 components.
They are independent of patch catalogs. They cover known bootstrap, kernel,
filesystem-worker, file-API and dispatcher ranges, not a complete boot model.
The original range hashes remain fixed. Reviewed v3 DATA tables are checked
as complete, exact tuples before restoring their original words for hashing.
This permits no change to the instructions covered by the original pins.
"""
import hashlib

from .models import model_spec


RANGES = {
    'DMC-GM1': {
        'program': (
            ('native reset and early startup', 0, 0x20000),
            ('native main startup', 0x4F000, 0x52000),
            ('native file API', 0x246E00, 0x247000)),
        'program2': (
            ('native filesystem and kernel startup', 0x1AD000, 0x1F5000),
            ('native SD dispatcher tables', 0x223000, 0x224000))},
    'DMC-GM5': {
        'program': (
            ('native reset and early startup', 0, 0x20000),
            ('native main startup', 0x4F000, 0x52000),
            ('native file API', 0x236200, 0x236400)),
        'program2': (
            ('native filesystem workers', 0x1BC000, 0x1F4000),
            ('native kernel startup', 0x200000, 0x205000),
            ('native SD dispatcher tables', 0x237000, 0x238000))},
    'DMC-GM1S': {
        'program': (
            ('native reset and early startup',0,0x20000),
            ('native main startup',0x1d000,0x1f000),
            ('native file API',0x233c00,0x233e00)),
        'program2': (
            ('native filesystem workers',0x1b5000,0x1f4000),
            ('native kernel startup',0x1f7400,0x203000),
            ('native pool and SD descriptors',0x224000,0x225000))}}

HASHES = {
    'gm1s-factory-0100': {
        'program': (
            '8bb6866ac651d221ed37a90140a22f3c996698166fa75ae217dc4f5f22502676',
            '14e6a15e369a75b7f6d4142c628101926427c678e65022f7f34ea1cc743f55dc',
            'ae23b332b83429995d2c46267b8f8ce45fe5fedae58a599f3635ca9a9548223b'),
        'program2': (
            '9ec370d7a3791302bdfc933d28d057854953e80f8f21b098f4924c39dd305993',
            'a3061797e1093e41d3318d3c6d08605843b99f6fe5f67d30a8dfc668875c0605',
            '5645fc3c3452c45a71a9a5041f5750d5c086ce556f8e3db7311047934a4f2fc7')},
    'gm1s-factory-0106': {
        'program': (
            '70c3ff36c77c25d8486263fc7b5df8df9807eb06dcec3d2a97e5d7912e97be7a',
            'c1e070f89be4db7ec7f6d899be69a51da837c9a3d30dd1134790a9f6a89df7a0',
            'a49d6d1525860c804e3308fc81ebebdd156fdcdd60d5154a5e02f78827e6835f'),
        'program2': (
            'b9bbd0f52cb06d5f0d94513d3559f1305c2e04ff0ecf6123cdb7be08760d3157',
            '8d1e05a76163d640476070d8447d378285dc1a89557b3d62e6c3237455a7b406',
            'b50c772348044c6fb7e7115b848db824eb74a35b9e6dc4c4c4276226b09a298f')},
    'gm1-factory-0111': {
        'program': (
            'b07bf2f02fac39335dad471a2c809f795a67e6a6819517d9c6043b5c99eb6a48',
            'fec3ff4b75f97ba8b75fc2465b68ec734d1951d9dc07be21957e3ece5770953f',
            'b58750a458c5895aab07b48ce1a285d5a3c65b92349dfe418256ffbea15c4d41'),
        'program2': (
            '9f9deac8e73a4556f291be575cc9a488d01077ae129e36ccfe2acbe29cad2ce9',
            '3e242dea76fd5b280641add371034a37aeca5d7ae1cbe7363f1a64a7a5bdc30f')},
    'gm1-official-0110': {
        'program': (
            'f253bea2874b152adf372b19e178dce076ac767b59ab1bfb739a7d420f3c92b7',
            '5678cb1af7b2519d4346179d2f446e9e39d3fa2916bde4762c97e15768a3bf50',
            'f9041e36539ae966a1eef4e689c5b14fa03c21340b14ef4a9817a517b6b42407'),
        'program2': (
            'f1915d24b5718bce47507f4de13f4e87d11dc646a83c6946d3127e7349f11de2',
            '7b99f17c755cc83ecb7dc903403e8893c6d5d6342f67b9459ac511a2be277d69')},
    'gm5-official-0110': {
        'program': (
            'd6856df0b5365b8702f16f85836136039bd0c17fc32a06349dc7b03719c7b2e8',
            '454a664f28fe8abc2d7665d38c8b262051b60b63d67b5459286756d6aca38694',
            'cc6ef3e992ce7b297acd22a000d7198326ab7b8d450384e990a7e802b8a32b35'),
        'program2': (
            '2877d47d04b8b634af2cc8577371b71308093d90653f483f831b39d9d8866d8b',
            '37a83706e9f5f583925deeee72eab02a28985f68bfb7179481fe382c9785d4ed',
            '4b4e18bbff5c80e4a074fdcb04d30e96c5e7517843b9d10448604112e6f1bb89')},
    'gm5-factory-0111': {
        'program': (
            '22c256803572ab4e2cf0035f2ce5b14f3f7167350291a6fef99f420728d21a5b',
            '454a664f28fe8abc2d7665d38c8b262051b60b63d67b5459286756d6aca38694',
            'd39a5d8ede99b95a4aa57ca86ae847cb412cd12df5f4caf72385721e3fb4e7e0'),
        'program2': (
            'a26de77e750624ba9c8f1ac86812306024226fa4c46c60f46de50a865f12c851',
            '870a7e23d8bf7dd3eba58e4ae66475d32147de5b36e0476641111bda48eb62bd',
            'a9e5d21379ff338d3ba0ca102886f6716d38394ecc72d07614e1f0c7e5bcb58f')}}


# Exact existing v3 bindings, not a general native-code exception. GM1/GM5
# select the reviewed private directory-command copies; GM1S binds the
# existing still Grain/Mist completion adapters. All addresses are offsets
# in Program2. Mixed/partial tables and every other byte remain forbidden.
V3_DATA_TABLES = {
    'gm1-official-0110': ((
        (0x2230F8, 'c51adb7b', '941adb7b'),
        (0x223218, 'f71cdb7b', '961cdb7b'),
        (0x223338, '2e25db7b', '0040e47b')),),
    'gm5-factory-0111': ((
        (0x23737C, 'f204dc7b', 'fd03dc7b'),
        (0x237484, 'cf06dc7b', '9106dc7b'),
        (0x2375A4, 'e408dc7b', 'b308dc7b'),
        (0x2376C4, '160bdc7b', 'b50adc7b'),
        (0x2377E4, '4d13dc7b', '0070e57b')),),
    'gm1s-factory-0106': (
        ((0x224380, 'e7bbd77b', '632b7540'),
         (0x2243A4, '1ebcd77b', '1d2b7540')),
        # The 65:24 build chains the same still callback through its PiP adapter.
        ((0x224380, 'e7bbd77b', '632b7540'),
         (0x2243A4, '1ebcd77b', '4f806f40')))}


def check_preserved(plain, component, model, revision):
    spec = model_spec(model)
    if component == 'guires':
        return []
    if component not in ('program', 'program2') or revision not in spec['profiles']:
        raise ValueError('Unknown native-preservation profile')
    regions = RANGES[model][component]
    expected = HASHES[spec['profiles'][revision]][component]
    if len(regions) != len(expected) or len(plain) != spec['sizes'][component]:
        raise ValueError('Native-preservation geometry differs')
    checked = plain
    tables = V3_DATA_TABLES.get(spec['profiles'][revision], ()) if component == 'program2' else ()
    table = next((t for t in tables if all(plain[at:at+4] == bytes.fromhex(after)
                                         for at, _, after in t)), ())
    reviewed = bool(table)
    if reviewed:
        checked = bytearray(plain)
        for at, before, _ in table:
            checked[at:at+4] = bytes.fromhex(before)
    result = []
    for (name, start, end), digest in zip(regions, expected):
        actual = hashlib.sha256(checked[start:end]).hexdigest()
        if actual != digest:
            raise ValueError('Firmware changes '+name+' outside the exact reviewed DATA table. Native startup and shared SD instructions must be preserved.')
        record = dict(name=name, offset=start, bytes=end-start,
                      sha256=hashlib.sha256(plain[start:end]).hexdigest())
        words = [at for at, _, _ in table if start <= at < end] if reviewed else []
        if words:
            record.update(original_sha256=digest, reviewed_v3_data_word_offsets=words)
        result.append(record)
    return result

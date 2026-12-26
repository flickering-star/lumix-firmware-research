"""Reviewed GM1/GM5 profiles and their sole model-specific RAM change."""
from __future__ import annotations

from dataclasses import dataclass,field
import hashlib
import struct

from .protocol import Service
from .usb import Transport
from .models import MODELS,model_spec,GX9_MODELS

MODEL='DMC-GM5'
POLICY_ROM,POLICY_RAM,MODE=0x406B1800,0x70A68400,0x702FF800
KEY_PAGE,KEY_OFFSET=0x4064B400,0xCC
KEY_SHA='8c5c9a63324a7b65ec589672f479961f11523f393d846fab05d8fc66b61b94e5'
GUARDS={
    0x40000400:'49d5fb0f3e4a832b0989c0fd8c619a00fd71bc6d498e024690fe8db210d2d0b0',
    KEY_PAGE:'5d96a700c6dd48cfbd341567df5a1e9e1de8a52ae507fe19cba191e5dd1a31e1',
    0x4061E400:'789c1dd614af1b74b8e68c4eb9262bdc44f193556804f5af6164eb2f6af5a6de',
    0x4036CC00:'7c580db12c5c5fc37afcacb9a0c75929d4164b49c6a03f54f307135e882348d9',
    0x4036E000:'247bdd53e25eb02ccaea710e1b1129b08f3cc71ae388ac08910345bf8ea7a698',
    POLICY_ROM:'6d76a45b6286ec0bb42bef6f24d41fc771d5b463511a327b98846ad1c33d49fc'}
OFFICIAL_GUARDS={
    0x40000400:'ce95bd16a7a64aed41cfce2e297769b6a25e2a8856e4a379ce56b6be73a203df',
    KEY_PAGE:'a254a319ca5095f9eeddee30a0d01ad0e4d5ed21ca4f030bd2ca9981c2a0a863',
    0x4061E400:GUARDS[0x4061E400],
    0x4036CC00:'e4ccd5a94d6a60dd94e9705cb44d7d2524494567ea75cb09f46eb7646c742e07',
    0x4036E000:'a7f326f94f95da08cc7f96f15579bffd07f0587f827c941793ad81e4d594ba55',
    POLICY_ROM:GUARDS[POLICY_ROM]}
PROFILE_GUARDS={0x0110:OFFICIAL_GUARDS,0x0111:GUARDS}
PROFILE_NAMES={0x0110:'gm5-official-0110',0x0111:'gm5-factory-0111'}
PAGES=frozenset(GUARDS)|{POLICY_RAM,MODE}
GM1_GUARDS={
    0x40000400:'a03443c440d607fa2f36fe706688f0a896273ee449c6f6bd197615f96e065423',
    0x405AB400:'ff1483b11bb21194465236afbc19308b7fc6cef72c6019ca1ec9b8c056a1e366',
    0x4057B800:'3ee288991ff95d27dc29566abf25ff65664e716047d4d28b8168c2212870837c',
    0x4036A000:'e8951cfe66681a18fc749a71826237539e264e5972523b42aca12313f322b1e8',
    0x4036B000:'6fd3d81781b08a0ce039e871a4b84287575510f1cc63e95ab68799ea923de86c',
    0x405C5800:'01c5765071c40cb898dca585b99c172520cda42a253a37b404ac545270996b37'}
GM1_FACTORY_GUARDS={
    0x40000400:'9b346d941aae256b0d283499ecbf57dd9e77dde48afa7fd7819349c4e9cfe04b',
    0x405AB400:'c2c81534a7d5c9f0e5f0e1276958b363298b67b20b8a592367bdaf9c8c0bedf5',
    0x4057B800:'5e1138076349b73db97a972c808a749f1c331e7b90bc9ee81ee8e250bbe4cf46',
    0x4036A000:'71989f3e9d92694e801c4a4089ea0e4d3f06dde09341e1386dc1b00e335d412b',
    0x4036B000:'09387a12478688ae176074abb418bc70c62c48a7b64759a4d6c9293eeddc6b03',
    0x405C5800:'3d4da31df7621421f3da0e70ca598dc89ed59feecd3809898e103bd713194745'}
GM1S_GUARDS={
    0x40000400:'7f6ac2bbc594e31d1bc03393b355296bcb0d979977e1fe274ad5a9f14c21c157',
    0x40631400:'e69e0d5b2e09fc437e51efa7bdb38ec5576ecf9cf0f6bd9895e9fdd8c7b1cde2',
    0x40604800:'78241f719c35318cf7d4c18ab6f0ea0b01594e8b86661e62af92c7051e9f0b36',
    0x4035EC00:'7b2db2c8376bb642d4cadd5e2990ecafa93ff89e657fa4db7fda316cd6fccb84',
    0x40360000:'618e55722a8c4ee2b6bb877623ddbee5765549439f16f1d1ef115c4927695e5a',
    0x40692400:'a800f6513e364e8946360932924c62f3329c0cd38008fafc87c58b3f513d0637',
    0x4154E400:'29545cae3155e817ce44a3b95dee58f276f9703f4d1f2892e17cd01adea2c41d'}
GM1S_0100_GUARDS={
    0x40000400:'5584eaca6408327567302de0a15b7cf70b9793fa2f11d5a8baa0e57c9e7f3839',
    0x40631400:'229d2d09fd3837622b0bf4f48a82cae79cbe722bddcf290a9be02d1dad591716',
    0x40604800:'fcc8ed5805210256f98b58a1e9d50de9c8ad95dceee61ae6e8e2ccf8ac165795',
    0x4035EC00:'d666b29e270ab0898293f6271bcc48632e361b51903a38adae1f58b565ce0028',
    0x40360000:'08d2bb16ce30a71444b485a10a207c597a20402c3b6b52f804900b56fe410f92',
    0x40692000:'34ea665dfd435bab0c1355dd2813c8905415f3b48b825f2ad0cffb998033ea85',
    0x4154E400:'59d1a4dcf9b6001c7ed67feabfabb721c7f732307034a39842c99429d09cbc8a'}


def profile_guards(model):
    model_spec(model)
    return {'DMC-GM5':PROFILE_GUARDS,'DMC-GM1':{0x0110:GM1_GUARDS,0x0111:GM1_FACTORY_GUARDS},
            'DMC-GM1S':{0x0100:GM1S_0100_GUARDS,0x0106:GM1S_GUARDS}}[model]


def profile_pages(model):
    if model in GX9_MODELS:
        from .gx9 import READ_PAGES
        return READ_PAGES
    spec=model_spec(model)
    rom_pages=frozenset().union(*profile_guards(model).values())
    extra={spec['policy_ram'],spec['mode']}
    for rev in spec['profiles']:
        rev_spec=model_spec(model,rev)
        extra|={rev_spec['policy_ram'],rev_spec['mode']}
    return rom_pages|extra


def selected_service(transport):
    model=transport.identity.get('model')
    if model not in MODELS:raise CameraError('Only the reviewed GM1, GM1S and GM5 profiles are supported')
    return Service(transport,profile_pages(model),model=model)


def updater_transport():
    # USB product identity chooses one of two exact allowlisted profiles.
    # The raw Transport default stays GM5 for existing model-specific tools.
    return Transport(expected_model=None)


class CameraError(ValueError):
    pass


class UnreviewedFirmwareError(CameraError):
    """The installed build has no matching reviewed patch profile."""


class UnsupportedRevisionError(UnreviewedFirmwareError):
    """The revision number is unreviewed. Read-only backup remains available."""


@dataclass(frozen=True)
class Inspection:
    model:str
    serial:str=field(repr=False)
    usb_release:int
    version:int
    rom_policy:int
    ram_policy:int
    key:bytes=field(repr=False)
    version_fields:tuple[int,int]|None=None

    @property
    def modified_updates_enabled(self):return self.rom_policy==(1 if self.model in GX9_MODELS else 0)

    @property
    def revision_words(self):return self.version_fields or (self.version,self.version)

    @property
    def profile(self):return model_spec(self.model)['profiles'][self.version]

    def report(self):
        return dict(model=self.model,firmware=model_spec(self.model).get('firmware_display','1.1'),profile=self.profile,
            internal_revision=f'{self.version:04x}',
            reviewed_internal_revision=f'{self.version:04x}',
            internal_revision_fields=[f'{value:04x}' for value in self.revision_words],
            rom_policy=self.rom_policy,ram_policy=self.ram_policy,
            modified_updates_enabled=self.modified_updates_enabled,
            encryption_key_recovered=True,profile_guards_verified=True,
            layout_compatibility_verified=True,
            firmware_verification='exact-reviewed-build')


def inspect_service(service,identity,progress=lambda *_:None):
    model=identity.get('model')
    if model in GX9_MODELS:
        from .gx9 import inspect_service as inspect_gx9
        return inspect_gx9(service,identity,progress)
    if model not in MODELS:raise CameraError('Only the reviewed GM1, GM1S and GM5 profiles are supported')
    spec=model_spec(model)
    versions=profile_guards(model);allowed=profile_pages(model)
    pages={};guards=None;version=None
    for i,address in enumerate(sorted(allowed)):
        if guards is not None and address not in guards and address not in (spec['policy_ram'],spec['mode']):
            continue
        progress('Checking camera firmware',i,len(allowed))
        raw=service.read(address)
        if len(raw)!=1024:raise CameraError('Camera memory reply is incomplete')
        pages[address]=raw
        if address==0x40000400:
            version=struct.unpack_from('<2H',raw,0x2A0)
            if version[0]!=version[1] or version[0] not in versions:
                detected=f'0x{version[0]:04x}'
                if version[0]!=version[1]:
                    detected+=f' / 0x{version[1]:04x} (header fields differ)'
                supported=', '.join(f'0x{value:04x}' for value in sorted(versions))
                raise UnsupportedRevisionError('Unsupported '+spec['token']+' firmware revision '+detected+
                    '. Supported internal revisions: '+supported+'. No camera change was made. '
                    'Use Data backup to save a complete recovery backup of this camera.')
            guards=versions[version[0]]
            spec=model_spec(model,version[0])
        if guards is not None and address in guards:
            checked=bytearray(raw)
            if address==spec['policy_rom']:
                offset=spec['policy_rom_offset']
                value=struct.unpack_from('<H',checked,offset)[0]
                if value not in (0,1):raise CameraError('The update policy is not in a reviewed state')
                checked[offset:offset+2]=b'\x01\0'
            if model=='DMC-GM1S' and version[0]==0x0106 and address==0x4154E400 and checked[0x239:0x23B]==b'\xca\x21':
                checked[0x239]=0xc9
            if hashlib.sha256(checked).hexdigest()!=guards[address]:
                raise UnreviewedFirmwareError('The firmware build differs from the reviewed '+spec['token']+
                    f' profile (detected internal revision 0x{version[0]:04x}). No camera change was made. '
                    'Use Data backup to save a complete recovery backup of this camera.')
    return finish_inspection(pages,identity,version)


def finish_inspection(pages,identity,version):
    model=identity['model'];spec=model_spec(model,version[0])
    key=pages[spec['key_page']][spec['key_offset']:spec['key_offset']+16]
    if hashlib.sha256(key).hexdigest()!=spec['key_sha']:raise CameraError('The firmware encryption-key record differs')
    rom=struct.unpack_from('<H',pages[spec['policy_rom']],spec['policy_rom_offset'])[0]
    if rom not in (0,1):raise CameraError('The update policy is not in a supported state')
    ram=struct.unpack_from('<H',pages[spec['policy_ram']],spec['policy_ram_offset'])[0]
    if ram not in (0,1):raise CameraError('The temporary update policy is not in a reviewed state')
    if rom==0 and ram!=0:
        raise CameraError('The current update state differs from the installed patch. '
            'Switch the camera off normally, reconnect in service mode and read it again.')
    if pages[spec['mode']][spec['mode_offset']]!=0:raise CameraError('Reconnect the camera in the standard service USB state')
    return Inspection(model,identity.get('serial',''),identity.get('usb_release',0),version[0],rom,ram,key,
        version_fields=version)


def inspect_camera(transport_factory=None,progress=lambda *_:None):
    with (transport_factory or updater_transport)() as transport:
        return inspect_service(selected_service(transport),transport.identity,progress)


def enable_update(previous,transport_factory=None,progress=lambda *_:None):
    """Repeat the exact reviewed-build check before the one fixed RAM write."""
    if previous.model in GX9_MODELS:
        from .gx9 import enable_update as enable_gx9
        return enable_gx9(previous,transport_factory or updater_transport,progress)
    with (transport_factory or updater_transport)() as transport:
        if transport.identity.get('model')!=previous.model:
            raise CameraError('The connected camera model changed after preparation. Read it again.')
        service=selected_service(transport);spec=model_spec(previous.model,previous.version)
        current=inspect_service(service,transport.identity,progress)
        if (previous.serial and current.serial!=previous.serial or current.key!=previous.key
                or current.revision_words!=previous.revision_words or current.usb_release!=previous.usb_release
                or current.rom_policy!=previous.rom_policy):
            raise CameraError('The camera changed after preparation. Read it again before continuing.')
        if current.rom_policy==0 or current.ram_policy==0:
            return dict(wrote_ram=False,already_enabled=True,rom_policy=current.rom_policy)
        # Recheck the addressing mode immediately before the single store.
        if service.read(spec['mode'])[spec['mode_offset']]!=0:raise CameraError('Camera service state changed; no write sent')
        page=service.read(spec['policy_ram']);offset=spec['policy_ram_offset']
        if struct.unpack_from('<H',page,offset)[0]!=1:raise CameraError('Camera policy changed; read the camera again')
        service.set_policy(0,current.version)
        wanted=bytearray(page);wanted[offset:offset+2]=bytes(2)
        if service.read(spec['policy_ram'])!=wanted:
            raise CameraError('The temporary flag write could not be verified. Reconnect and read the camera before proceeding.')
        page_for_rom(current,service)
        return dict(wrote_ram=True,already_enabled=False,rom_policy=1,ram_policy=0,
            complete_ram_page_readback_verified=True)


def page_for_rom(current,service):
    # Independent post-write ROM validation; the host never sends NOR writes.
    spec=model_spec(current.model,current.version);offset=spec['policy_rom_offset']
    raw=service.read(spec['policy_rom']);checked=bytearray(raw)
    if struct.unpack_from('<H',raw,offset)[0]!=current.rom_policy:
        raise CameraError('The ROM update policy changed unexpectedly')
    checked[offset:offset+2]=b'\x01\0'
    if hashlib.sha256(checked).hexdigest()!=profile_guards(current.model)[current.version][spec['policy_rom']]:
        raise CameraError('The ROM policy initializer differs')
    return raw

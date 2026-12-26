"""GX9/GX7MK3 1.5: fixed native policy client and reviewed baked LUT deltas.

Reuse the app transport, codec and delta format. No flash writer, filesystem
command or plugin installer is exposed. Other official components stay intact.
"""
import hashlib
import struct
import zlib

from .models import GX9_MODELS,model_spec
from .protocol import Service,check_frame,checksum
from .download import checked_firmware,sha
from .selection import resolve_selection

READ_PAGES=frozenset((0x84027800,0x84200400,0x83f18000,0x84750000))
GUARDS={0x84027800:'a9ec9274ad4a579011d2f9d4fcd70376e9deb7e5ad29adfedb49fab824c4ffc3',
        0x84200400:'c4daaab0d378e730c0bc796056405e535f9f9bd81be34875fbfe645cedf659e2'}


def word(service,*,shadow=False):
    frame=bytearray(16)
    if shadow:frame[:8]=bytes.fromhex('0800ff350dc02200')
    else:
        frame[:4]=b'\x08\0\xff\x9b';struct.pack_into('<I',frame,4,0x83f1801a)
    frame[-2]=checksum(frame)
    reply=service.transport.exchange(bytes(frame),8,16)
    check_frame(reply,b'\x08\0\xff\x36',16)
    if any(reply[6:14]):raise ValueError('GX9 policy reply contains unexpected data')
    return struct.unpack_from('<H',reply,4)[0]


def inspect_service(service,identity,progress=lambda *_:None):
    from .camera import Inspection,UnreviewedFirmwareError
    model=identity['model'];spec=model_spec(model);pages={}
    for i,address in enumerate((*GUARDS,0x83f18000,0x84750000)):
        progress('Checking GX9 / GX7MK3 firmware 1.5',i,4)
        pages[address]=service.read(address)
        if address in GUARDS and sha(pages[address])!=GUARDS[address]:
            raise UnreviewedFirmwareError('This GX9/GX7MK3 firmware does not match the reviewed 1.5 profile. No change was made.')
    policy=struct.unpack_from('<H',pages[0x83f18000],0x1a)[0]
    if policy not in (0,1) or word(service)!=policy or word(service,shadow=True)!=policy:
        raise ValueError('GX9 absolute, fixed-bank and block policy readings disagree')
    key=pages[spec['key_page']][spec['key_offset']:spec['key_offset']+16]
    if sha(key)!=spec['key_sha']:raise ValueError('GX9 1.5 firmware key record differs')
    return Inspection(model,identity.get('serial',''),identity.get('usb_release',0),0x0151,policy,policy,key)


def enable_update(previous,transport_factory,progress):
    from .camera import selected_service
    with transport_factory() as transport:
        if transport.identity.get('model')!=previous.model:
            raise ValueError('The connected camera model changed. Read it again.')
        service=selected_service(transport);current=inspect_service(service,transport.identity,progress)
        if (current.serial,current.usb_release,current.key,current.version)!=(
                previous.serial,previous.usb_release,previous.key,previous.version):
            raise ValueError('The connected GX9 changed after preparation. Read it again.')
        before=service.read(0x83f18000);value=struct.unpack_from('<H',before,0x1a)[0]
        if value!=current.ram_policy or word(service)!=value or word(service,shadow=True)!=value:
            raise ValueError('GX9 policy changed during preflight; no write sent')
        if value==1:return dict(wrote_ram=False,already_enabled=True,ram_policy=1,policy_is_RAM_state=True)
        expected=before[:0x1a]+b'\x01\0'+before[0x1c:]
        attempted=False
        try:
            attempted=True;service.set_policy(1)
            if service.read(0x83f18000)!=expected or word(service)!=1 or word(service,shadow=True)!=1:
                raise ValueError('GX9 policy change failed complete-block readback')
            for address,pin in GUARDS.items():
                if sha(service.read(address))!=pin:raise ValueError('GX9 code repeat differs')
        except Exception:
            if attempted:
                service.set_policy(value)
                if service.read(0x83f18000)!=before or word(service)!=value or word(service,shadow=True)!=value:
                    raise ValueError('GX9 policy could not be restored; its state is uncertain') from None
            raise
        return dict(wrote_ram=True,already_enabled=False,ram_policy=1,policy_is_RAM_state=True,
            complete_ram_page_readback_verified=True,persistence_across_power_cycle_established=False)


def components(raw):
    if raw[:4]!=b'UPD\0' or raw[12:24].rstrip(b'\0')!=b'MC282' or len(raw)!=102538240:
        raise ValueError('Not the reviewed MC282 1.5 container')
    if struct.unpack_from('<I',raw,0x40)[0]!=zlib.crc32(raw[512:]):
        raise ValueError('GX9 update checksum differs')
    if struct.unpack_from('<I',raw,0x2e8)[0]!=36:raise ValueError('GX9 component inventory differs')
    result={}
    for i in range(36):
        at=0x2ec+i*92
        name,relative,size,dest,flags,digest,iv,_=struct.unpack_from('<12s4I32s16s16s',raw,at)
        name=name.rstrip(b'\0').decode('ascii')
        if name in result or relative+512+size>len(raw):raise ValueError('Invalid GX9 component geometry')
        result[name]=dict(entry=at,offset=relative+512,size=size,destination=dest,flags=flags,
            digest=digest.hex(),iv=iv)
    return result


def build(raw,key,codec,choice,*,assets,progress,camera_profile,model,delivery='baked'):
    from .firmware import catalog,apply_delta
    if model not in GX9_MODELS or camera_profile!='gx9-v15':raise ValueError('Reviewed GX9 1.5 profile required')
    raw=checked_firmware(raw,model);directory=components(raw);root,manifest=catalog(assets,model=model)
    selection=resolve_selection(choice,manifest);choice=selection.choice
    if delivery not in ('baked','plugin'):raise ValueError('Choose baked firmware or SD plugin')
    plan=manifest['choices'][choice]
    if 'luts' in selection.included and delivery=='plugin' and 'plugin' in plan.get('deliveries',{}):
        plan=plan['deliveries']['plugin']
    else:delivery='baked'
    image=bytearray(raw);changed=[]
    if set(plan['components'])!={'program','eep_fix'}:raise ValueError('Unexpected GX9 patch component set')
    for i,(name,patch) in enumerate(plan['components'].items()):
        entry=directory[name];progress('Preparing GX9 '+name,i,2)
        if entry['flags']!=3 or entry['size']!=patch['write_bytes']:
            raise ValueError('GX9 reviewed component size differs')
        start=entry['offset'];end=start+entry['size']
        plain=codec.transform(raw[start:end],key,entry['iv'])
        if sha(plain)!=entry['digest'] or sha(plain)!=patch['source_sha256']:
            raise ValueError('The connected GX9 key does not decode the official 1.5 firmware')
        if patch['file']:
            target=apply_delta(plain,(root/patch['file']).read_bytes(),patch)
        else:
            target=plain
            if sha(target)!=patch['target_sha256']:raise ValueError('GX9 stock component differs')
        if name=='eep_fix':
            wanted=bytearray(plain);wanted[0x1801a]=0 if choice=='restore' else 1
            if target!=wanted:raise ValueError('GX9 fixed-bank delta changes more than the policy byte')
        if target!=plain:
            encoded=codec.transform(target,key,entry['iv'],encrypt=True)
            if codec.transform(encoded,key,entry['iv'])!=target:raise ValueError('GX9 component codec round trip differs')
            image[start:end]=encoded
            image[entry['entry']+28:entry['entry']+60]=hashlib.sha256(target).digest()
            changed.append(name)
    if choice!='restore':
        struct.pack_into('<H',image,0x1c,0x152);image[0x2a0:0x2e0]=image[:64]
        struct.pack_into('<I',image,0x40,zlib.crc32(image[512:]))
    final=components(image)
    for name,entry in directory.items():
        if name in changed:continue
        start=entry['offset'];end=start+entry['size']
        if image[start:end]!=raw[start:end] or final[name]!=entry:
            raise ValueError('An unrelated GX9 component changed')
    return bytes(image),dict(model=model,choice=choice,patch_selection=selection.report(),bytes=len(image),sha256=sha(image),
        camera_profile=camera_profile,source_internal_revision='0151',target_internal_revision='0151',
        advertised_version='1.5 (update header 0152)' if choice!='restore' else '1.5 official',
        modified_components=changed,official_other_components_unchanged=True,
        native_type4_identity_preservation_retained=True,recording_limits_preserved=True,
        delivery=delivery,extra_files=list(plan.get('extra_files',[])),
        settings_and_body_calibration_excluded=False,limitations=list(plan['limitations']))

"""Construct reviewed component patches from verified same-body backup bytes.

No GM1S official download is used. Existing GM1/GM5 delta targets stay intact.
Recognized installed targets/stock profiles can be inverted to the catalog's
canonical source. Unknown application bytes are refused, never patched by a
version skip. AHX retains all excluded body bytes; BIN/UPD omit those ranges.
"""
import hashlib,struct,zlib
from .download import sha
from .firmware import apply_delta,catalog,entries,STOCK_RESTORE_RESET
from .models import model_spec
from .preservation import check_preserved
from .languages import apply_languages
from .backup_languages import SOURCES as LANGUAGE_SOURCES
from .selection import resolve_selection


def component_source(blob,name,manifest,root,spec):
    """Recognize exact known components, with only declared bank/policy normalization."""
    alternatives=[blob]
    if name=='program':
        normalized=bytearray(blob);tail=spec['lut_program_bytes']
        normalized[tail:]=b'\xff'*(len(blob)-tail);alternatives.append(bytes(normalized))
        revision=struct.unpack_from('<H',blob,0x6a0)[0]
        profile=model_spec(manifest['model'],revision)
        offset=profile['policy_rom']-0x40000000+profile['policy_rom_offset']
        if normalized[offset:offset+2] not in (b'\0\0',b'\1\0'):
            raise ValueError('Backup update policy has an unreviewed value')
        for value in (0,1):
            variant=bytearray(normalized);variant[offset:offset+2]=value.to_bytes(2,'little')
            alternatives.append(bytes(variant))
    plans=[c['components'] for c in manifest['choices'].values()]
    plans+=list(manifest.get('restore_components_by_profile',{}).values())
    plans+=manifest.get('recognized_installed_components',[])
    source_hashes={plan[name]['source_sha256'] for plan in plans}
    if len(source_hashes)!=1:raise ValueError('Model catalog has conflicting canonical backup sources')
    source_hash=next(iter(source_hashes))
    if name=='program':
        for data in list(alternatives):
            for recognized in LANGUAGE_SOURCES.get(manifest['model'],[]):
                if sha(data)!=recognized['sha256']:continue
                reverted=bytearray(data)
                for at,before,after in recognized['reverse_edits']:
                    before,after=bytes.fromhex(before),bytes.fromhex(after)
                    if reverted[at:at+len(before)]!=before:raise ValueError('Recognized language preimage differs')
                    reverted[at:at+len(after)]=after
                if sha(reverted)!=recognized['target_sha256']:raise ValueError('Recognized language image hash differs')
                alternatives.append(bytes(reverted))
    for data in alternatives:
        digest=sha(data)
        if digest==source_hash:return data
        for plan in plans:
            patch=plan[name]
            if digest==patch['target_sha256'] and patch['file']:
                metadata=dict(patch,source_sha256=patch['target_sha256'],target_sha256=source_hash)
                return apply_delta(data,(root/patch['file']).read_bytes(),metadata)
    raise ValueError('Backup '+name+' is not a reviewed stock or patch component. Its contents were not modified.')


def build(backup,key,codec,choice,*,model,camera_profile,assets=None,progress=lambda *_:None):
    spec=model_spec(model);root,manifest=catalog(assets,model=model)
    selection=resolve_selection(choice,manifest);choice=selection.choice
    if len(backup)!=0x2000000:
        raise ValueError('A completed32MiB backup and supported patch choice are required')
    if camera_profile not in manifest['supported_camera_profiles'] or sha(key)!=spec['key_sha']:
        raise ValueError('Connected camera profile/key does not match this backup patch model')
    backup_revision,mirror=struct.unpack_from('<2H',backup,0x6a0)
    if backup_revision!=mirror:raise ValueError('Backup revision fields disagree')
    backup_profile=model_spec(model,backup_revision)['profiles'][backup_revision]
    canonical={}
    for name,at in spec['destinations'].items():
        canonical[name]=component_source(backup[at:at+spec['sizes'][name]],name,manifest,root,spec)
    plan=manifest['choices'][choice]
    components=plan['components']
    if choice=='restore':components=manifest.get('restore_components_by_profile',{}).get(backup_profile,components)
    if list(components)!=['program','guires','program2']:
        raise ValueError('The selected patch must contain exactly the three reviewed program components')
    parts=[];image=bytearray(backup);preserved={};target_revision=None
    for name,metadata in components.items():
        source=canonical[name]
        plain=apply_delta(source,(root/metadata['file']).read_bytes(),metadata) if metadata['file'] else source
        if sha(plain)!=metadata['target_sha256']:raise ValueError('Reconstructed backup component differs: '+name)
        if name=='program' and choice!='restore' and spec.get('supports_language_unlock',True):
            plain,_=apply_languages(plain,model)
        if name=='program':
            target_revision=struct.unpack_from('<H',plain,0x6a0)[0]
            if struct.unpack_from('<2H',plain,0x6a0)!=(target_revision,target_revision):
                raise ValueError('Reconstructed program revision fields disagree')
            target_spec=model_spec(model,target_revision)
            policy=target_spec['policy_rom']-0x40000000+target_spec['policy_rom_offset']
            if plain[policy:policy+2]!=(1 if choice=='restore' else 0).to_bytes(2,'little'):
                raise ValueError('Reconstructed update policy differs from the selected patch')
            if choice=='restore' and target_revision!=backup_revision:
                raise ValueError('Stock restore does not reproduce the backup’s original firmware profile')
            if 'luts' in selection.included and (metadata['write_bytes']!=spec['lut_program_bytes'] or
                    plain[metadata['write_bytes']:]!=b'\xff'*(len(plain)-metadata['write_bytes'])):
                raise ValueError('LUT update range differs from the reviewed bank boundary')
        if choice!='restore' and name in ('program','program2') and model!='DMC-GM1S':
            offset=spec['duration_offset'] if name=='program' else spec['format_duration_offset']
            expected=bytes.fromhex(spec['duration_before'] if name=='program' else spec['format_duration_before'])
            if plain[offset:offset+len(expected)]!=expected:
                raise ValueError('Firmware must preserve native recording limits')
        preserved[name]=check_preserved(plain,name,model,target_revision or backup_revision)
        length=metadata['write_bytes'];at=spec['destinations'][name]
        if not 0<length<=len(plain) or at%0x20000 or length%0x20000:
            raise ValueError('Output component range is not erase-aligned')
        image[at:at+length]=plain[:length];parts.append((name,at,plain[:length]))
    if image[0x1fa0000:]!=backup[0x1fa0000:]:raise ValueError('Patch changed same-body calibration/settings bytes')
    output=bytearray(0x600);output[:4]=b'UPD\0';struct.pack_into('<II',output,4,512,512)
    output[12:24]=spec['token'].encode()+bytes(12-len(spec['token']))
    advertised=max(spec['advertised'],max(spec['profiles'])+1)
    struct.pack_into('<HH',output,28,advertised,advertised)
    for offset,value in ((32,4),(44,3),(52,3),(56,512),(0x2e8,len(parts))):
        struct.pack_into('<I',output,offset,value)
    output[0x200:0x20c]=b'\0anasonic\0\0\0'
    for i,(name,at,plain) in enumerate(parts):
        progress('Encoding backup-derived '+name,i,len(parts))
        iv=hashlib.sha256((model+' '+choice+' '+name+' '+sha(plain)).encode()).digest()[:16]
        encoded=codec.transform(plain,key,iv,encrypt=True)
        if codec.transform(encoded,key,iv)!=plain:raise ValueError('Backup component encoding roundtrip failed')
        struct.pack_into('<12s4I32s16s16s',output,0x2ec+i*92,name.encode(),len(output)-512,
            len(plain),at,3,hashlib.sha256(plain).digest(),iv,bytes(16))
        output.extend(encoded)
    struct.pack_into('<I',output,60,len(output)-512);output[0x2a0:0x2e0]=output[:64]
    struct.pack_into('<I',output,64,zlib.crc32(output[512:]))
    directory=entries(output,unsigned=True,model=model)
    for e,(name,at,plain) in zip(directory,parts):
        if (e['name'],e['destination'],e['size'],e['digest'])!=(name,at,len(plain),sha(plain)):
            raise ValueError('Backup-derived UPD directory differs from intended components')
    limitations=list(plan['limitations'])
    if choice=='restore':limitations.insert(0,STOCK_RESTORE_RESET)
    report=dict(model=model,choice=choice,patch_selection=selection.report(),bytes=len(output),sha256=sha(output),camera_profile=camera_profile,
        source='verified same-body full backup',backup_internal_revision=f'{backup_revision:04x}',
        source_internal_revision=f'{backup_revision:04x}',target_internal_revision=f'{target_revision:04x}',
        advertised_header_revision=f'{advertised:04x}',native_preservation=preserved,
        components=[dict(name=n,destination=at,bytes=len(p),sha256=sha(p)) for n,at,p in parts],
        full_image_sha256=sha(image),body_calibration_bytes_preserved=True,
        unsigned_UPD_excludes_settings_and_calibration=True,language_unlock_applied=model!='DMC-GM1S' and choice!='restore',
        limitations=limitations)
    return bytes(image),bytes(output),report

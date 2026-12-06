"""Camera-specific SD output formats and their installation routes."""
import hashlib,struct
from pathlib import Path
from .models import model_spec

FORMATS={
    'ahx':('AHX - full same-body backup image',
        'Startup recovery route; no unsigned-update policy change required. Rewrites the whole 32 MiB, including this body’s calibration.'),
    'bin':('BIN - normal Playback update',
        'Normal camera update interface. Unsigned custom firmware requires policy 0; writes only the declared program components.'),
    'upd':('UPD - startup update',
        'Startup update before the normal UI. The filename, update policy and entry procedure depend on the detected model.')}
TRAILER=b'S70500000000FA\r\n'


def filename(model,format):
    spec=model_spec(model)
    if format=='ahx':return spec['token']+'.AHX'
    if format=='upd':return spec['token']+'.upd'
    if format=='bin':return spec.get('playback_filename',spec['filename'])
    raise ValueError('Choose AHX, BIN or UPD')


def write_ahx(path,image,progress=lambda *_:None):
    """Write then independently decode every record and compare all32MiB."""
    if len(image)!=0x2000000:raise ValueError('AHX requires a verified complete32MiB same-body image')
    path=Path(path)
    with path.open('xb',buffering=1024*1024) as stream:
        for at in range(0,len(image),16):
            record=b'\x15'+struct.pack('>I',at)+image[at:at+16]
            stream.write(b'S3'+(record+bytes([~sum(record)&255])).hex().upper().encode('ascii')+b'\r\n')
            if at%0x40000==0:progress('Encoding same-body AHX',at,len(image))
        stream.write(TRAILER)
    encoded=hashlib.sha256();decoded=hashlib.sha256()
    with path.open('rb',buffering=1024*1024) as stream:
        for at in range(0,len(image),16):
            line=stream.read(48);encoded.update(line)
            if len(line)!=48 or line[:4]!=b'S315' or line[-2:]!=b'\r\n':
                raise ValueError('Saved AHX has an invalid fixed record')
            record=bytes.fromhex(line[2:-2].decode('ascii'))
            if (len(record)!=22 or record[0]!=21 or sum(record)&255!=255 or
                int.from_bytes(record[1:5],'big')!=at or record[5:-1]!=image[at:at+16]):
                raise ValueError('Saved AHX address, checksum or data differs')
            decoded.update(record[5:-1])
        trailer=stream.read(len(TRAILER));encoded.update(trailer)
        if trailer!=TRAILER or stream.read(1):raise ValueError('Saved AHX trailer differs')
    if decoded.digest()!=hashlib.sha256(image).digest():raise ValueError('Saved AHX full image hash differs')
    return dict(bytes=path.stat().st_size,sha256=encoded.hexdigest(),decoded_bytes=len(image),
        decoded_sha256=decoded.hexdigest(),every_record_verified=True,full_same_body_image=True)


def route_instructions(model,format,policy_change_needed):
    name=filename(model,format);token=model_spec(model)['token']
    text='Copy only the intended '+name+' to the SD card root. Use stable power.\n'
    if model_spec(model).get('family')=='gx9':
        if format=='ahx':raise ValueError('GX9 AHX output is not supported')
        if format=='bin':
            return text+('Insert the card with the camera off, reconnect in service mode and use Enable this update '
                'if the app reports policy0. Unplug USB without powering off or letting the camera sleep, then '
                'use the normal Playback firmware-update confirmation. GX9 uses policy1 for modified updates.\n')
        startup=('Hold Playback + AF/AE LOCK + UP while switching on; this is the service-mode '
            'combination with UP instead of RIGHT. This startup route is owner-confirmed on Japanese GX7MK3. '
            if model=='DC-GX7MK3' else 'The global GX9 startup combination is not independently confirmed. '
            'For normal Playback installation, prepare BIN instead. ')
        return text+('Remove unintended MC282e.upd files; they take precedence. GX9 uses the internal MC282 tag '
            'on both GX9 and Japanese GX7MK3 bodies. Startup UPD requires established policy1. '
            'A temporary USB change is not proof that the policy will survive switching off. '
            +startup+'For the normal Playback route the app chooses the '
            'correct GX9__V15.bin or Japanese GX7M3V15.bin filename.\n')
    if format=='ahx':
        return text+('Switch the camera off. Hold Playback + AF/AE LOCK + UP while switching on. '
            'The full-image updater may show lamps for several minutes, then restart.\n'
            'AHX rewrites the whole32MiB, including unchanged boot and same-body calibration bytes. '
            'Use only the backup verified against this body. No USB policy change is required.\n')
    text+=('Remove '+token+'.AHX and '+token+'E.AHX from the card first: AHX runs before the UPD route.\n')
    if policy_change_needed and format=='bin':
        text+=('Enable this update through service USB for the temporary policy0 change, then unplug USB '
               'without powering off or letting the camera sleep. A power cycle may reload policy1.\n')
    elif not policy_change_needed:text+='The stored update policy is0 (unsigned custom updates allowed).\n'
    if format=='bin':text+='Use the normal Playback firmware-update confirmation on the camera.\n'
    else:
        text+=('With stored policy0, switch off and hold Playback + AF/AE LOCK + UP while switching on. '
            'If only the temporary RAM policy is0, powering off can clear it; establish stored policy0 '
            'with BIN or AHX before relying on the startup UPD route.\n'
            'UPD uses the ordinary firmware decoder before the normal UI. It needs working native '
            'startup/card/decoder code. It is physically confirmed on GM1; GM1S/GM5 remain test routes.\n')
    return text+'Keep power stable until installation finishes.\n'

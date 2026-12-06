"""Read the fixed 32 MiB flash window with verified, durable resume checkpoints."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys

from .camera import updater_transport
from .models import MODELS as ALL_MODELS
MODELS={m:s for m,s in ALL_MODELS.items() if m.startswith('DMC-GM')}
from .protocol import Service
from .protocol import read_reply

BASE, SIZE, BLOCK = 0x40000000, 32*1024*1024, 1024
PAGES = range(BASE, BASE+SIZE, BLOCK)
SLEEP_INSTRUCTIONS = (
    'Before starting, use normal camera mode: MENU/SET → Setup (wrench) → '
    'Economy → Sleep Mode → OFF. Then return to service mode and reconnect USB. '
    'Use a fully charged battery or the correct external power adapter, and keep '
    'the computer awake. A full 32 MiB copy can take an hour or longer. '
    'If it stops, wake/reconnect the same camera, choose Data backup again, and '
    'select the SAME backup folder to resume. The app never changes sleep settings.')


class BackupError(ValueError):
    pass


def load_complete(destination,progress=lambda *_:None):
    """Read and verify a completed backup without editing its data or journals.

    Accept app journals and the earlier GM1S read-only capture format. Bare
    binaries without a completed receipt/identity are not silently adopted.
    """
    root=Path(destination).expanduser().absolute()
    native=(root/'flash32m.bin').is_file()
    if native:
        image=root/'flash32m.bin';receipt=root/'backup.json';identity=root/'camera.json'
        if not receipt.is_file() or not identity.is_file():raise BackupError('Completed backup receipts are missing')
        report=json.loads(receipt.read_text());metadata=json.loads(identity.read_text())
        camera=metadata.get('camera',{});expected=report.get('sha256')
        if (not report.get('complete') or report.get('bytes')!=SIZE or
            metadata.get('base')!=BASE or metadata.get('bytes')!=SIZE or metadata.get('block_bytes')!=BLOCK or
            report.get('camera')!=camera):raise BackupError('The backup has not completed verification')
        journal=root/'blocks.jsonl'
    else:
        image=root/'nor-window.bin';receipt=root/'report.json';identity=root/'private-identity.json'
        if not all(p.is_file() for p in (image,receipt,identity,root/'manifest.json',root/'frames.jsonl')):
            raise BackupError('Choose a completed Data backup folder, or the same folder to resume a copy')
        report=json.loads(receipt.read_text());metadata=json.loads((root/'manifest.json').read_text())
        camera=json.loads(identity.read_text());expected=report.get('nor_window_sha256')
        if (not report.get('complete') or report.get('verified_bytes')!=SIZE or
            metadata.get('model')!=camera.get('model') or metadata.get('base')!=BASE or
            metadata.get('target_bytes')!=SIZE or metadata.get('block_bytes')!=BLOCK):
            raise BackupError('The saved GM1S capture is not a completed32MiB backup')
        journal=root/'frames.jsonl'
    if camera.get('model') not in MODELS or image.stat().st_size!=SIZE or not isinstance(expected,str):
        raise BackupError('Backup size, model or final hash receipt differs')
    raw=image.read_bytes();full=hashlib.sha256()
    with journal.open('rb') as source:
        for index in range(SIZE//BLOCK):
            line=source.readline()
            if not line.endswith(b'\n'):raise BackupError('The completed backup journal is truncated')
            record=json.loads(line);block=raw[index*BLOCK:(index+1)*BLOCK]
            if native:
                valid=(record.get('index')==index and record.get('sha256')==digest(block))
            else:
                valid=(record.get('address')==BASE+index*BLOCK and
                    read_reply(bytes.fromhex(record.get('response_hex','')))==block)
            if not valid:raise BackupError(f'Backup block {index} failed saved-data verification')
            full.update(block)
            if index%256==0:progress('Verifying completed backup',index*BLOCK,SIZE)
        if source.read(1):raise BackupError('Unexpected trailing backup checkpoints')
    if full.hexdigest()!=expected:raise BackupError('The completed backup hash differs from its receipt')
    return raw,dict(schema=1,folder=str(root),image=image.name,camera=camera,bytes=SIZE,
        sha256=expected,complete=True,all_local_checkpoints_verified=True,backup_format='app' if native else 'GM1S-capture')


def verify_for_camera(destination,transport_factory=None,progress=lambda *_:None):
    """Verify local completion and the connected body's entire fixed area.

    USB serial descriptors can be empty on GM1S. Compare all48KiB fixed
    calibration bytes as well as the available USB identity. Mutable user
    settings/counters are excluded, allowing reuse after normal camera use.
    No backup receipt is overwritten on a different-body or USB failure.
    """
    raw,report=load_complete(destination,progress)
    start,end=0x1fe0000,0x1fec000
    fixed=raw[start:end]
    if fixed in (bytes(len(fixed)),b'\xff'*len(fixed)):
        raise BackupError('Backup has no usable fixed calibration fingerprint; same-body reuse cannot be verified')
    pages=tuple(range(BASE+start,BASE+end,BLOCK))
    with (transport_factory or updater_transport)() as transport:
        current=dict(transport.identity);saved=report['camera']
        if current.get('model')!=saved.get('model') or current.get('usb_release')!=saved.get('usb_release'):
            raise BackupError('The connected camera identity differs from the completed backup')
        if (saved.get('serial') or current.get('serial')) and saved.get('serial')!=current.get('serial'):
            raise BackupError('The connected camera serial differs from the completed backup')
        service=Service(transport,pages,model=current['model'])
        for i,address in enumerate(pages):
            progress('Verifying backup against connected camera',i,len(pages)+2)
            if service.read(address)!=raw[address-BASE:address-BASE+BLOCK]:
                raise BackupError('Connected fixed calibration differs from this backup. No files were prepared or camera changes made.')
        for address in (pages[0],pages[-1]):
            if service.read(address)!=raw[address-BASE:address-BASE+BLOCK]:
                raise BackupError('Camera changed during same-body backup verification')
    report.update(connected_camera_verified=True,calibration_fingerprint_bytes=len(fixed),
        calibration_fingerprint_sha256=digest(fixed),USB_serial_nonempty=bool(current.get('serial')),
        existing_completed_backup_reused=True,camera_writes=False,
        body_match_scope='USB identity plus exact48KiB fixed calibration; does not identify a body whose calibration was cloned.')
    return raw,report


def digest(raw): return hashlib.sha256(raw).hexdigest()
def now(): return datetime.now(timezone.utc).isoformat()


def save_json(path, data):
    pending = path.with_name(path.name+'.tmp')
    with pending.open('w', encoding='utf-8') as stream:
        json.dump(data, stream, indent=2); stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
    os.replace(pending, path)


@contextmanager
def exclusive(root):
    """OS-owned lock: an interrupted process never leaves an unresumable lock."""
    with (root/'backup.lock').open('a+b') as lock:
        lock.seek(0); lock.write(b'0'); lock.flush(); lock.seek(0)
        try:
            if sys.platform == 'win32':
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise BackupError('This backup folder is already open in another operation') from error
        try: yield
        finally:
            if sys.platform == 'win32':
                lock.seek(0); msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else: fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def verify_prefix(root):
    """Trust only complete journal records whose saved blocks still hash exactly.

    The data is fsynced before its journal record. A crash can therefore leave
    extra data or a partial final record; these uncommitted tails are discarded
    after the committed prefix is fully checked.
    """
    partial, final = root/'flash32m.bin.part', root/'flash32m.bin'
    if partial.exists() and final.exists(): raise BackupError('Backup contains both partial and final images; keep the folder for inspection')
    data_path = final if final.exists() else partial
    journal_path = root/'blocks.jsonl'
    if not data_path.exists():
        if journal_path.exists() and journal_path.stat().st_size:
            raise BackupError('The saved backup data is missing')
        data_path.touch(exist_ok=False)
    records = []; full = hashlib.sha256(); committed_journal = 0
    with journal_path.open('a+b') as journal, data_path.open('rb') as stream:
        journal.seek(0)
        while line := journal.readline():
            if not line.endswith(b'\n'):
                break
            try: record = json.loads(line)
            except (ValueError, UnicodeDecodeError) as error:
                raise BackupError('A saved backup checkpoint is corrupt') from error
            index = len(records)
            if (index >= SIZE//BLOCK or set(record) != {'index', 'sha256'} or type(record['index']) is not int
                    or record['index'] != index):
                raise BackupError('The saved backup checkpoint order is invalid')
            raw = stream.read(BLOCK)
            if len(raw) != BLOCK or digest(raw) != record['sha256']:
                raise BackupError(f'Saved backup block {index} failed verification. Keep this folder and start a new backup in another folder.')
            records.append(record); full.update(raw); committed_journal = journal.tell()
        if final.exists() and (len(records)*BLOCK != SIZE or stream.read(1)):
            raise BackupError('The final backup image is incomplete or has extra data')
        # Preserve every verified committed block, and remove only interrupted
        # bytes that never acquired a complete durable checkpoint record.
        journal.truncate(committed_journal); journal.flush(); os.fsync(journal.fileno())
    if not final.exists():
        with partial.open('r+b') as stream:
            stream.truncate(len(records)*BLOCK); stream.flush(); os.fsync(stream.fileno())
    return data_path, records, full


def copy_flash(destination, transport_factory=None, progress=lambda *_: None, cancel=None):
    """Backup works without a patch inspection or a supported firmware revision."""
    root = Path(destination).expanduser().absolute(); root.mkdir(parents=True, exist_ok=True)
    with exclusive(root):
        metadata_path = root/'camera.json'
        if not metadata_path.exists():
            unexpected = [p for p in root.iterdir() if p.name != 'backup.lock']
            if unexpected: raise BackupError('Choose an empty folder, or an existing Data backup folder')
        metadata = json.loads(metadata_path.read_text(encoding='utf-8')) if metadata_path.exists() else None
        if metadata is not None and (metadata.get('schema') != 1 or metadata.get('base') != BASE
                or metadata.get('bytes') != SIZE or metadata.get('block_bytes') != BLOCK
                or metadata.get('camera', {}).get('model') not in MODELS):
            raise BackupError('This folder has a different backup format or camera model')
        # A new folder has no data/checkpoints until identity is known.
        records, full, data_path = [], hashlib.sha256(), root/'flash32m.bin.part'
        if metadata is not None:
            progress('Verifying saved backup blocks', 0, SIZE)
            data_path, records, full = verify_prefix(root)
        try:
            if len(records)*BLOCK < SIZE:
                with (transport_factory or updater_transport)() as transport:
                    identity = dict(transport.identity)
                    if identity.get('model') not in MODELS: raise BackupError('Data backup supports GM1, GM1S and GM5 service cameras')
                    if metadata is not None and identity != metadata['camera']:
                        raise BackupError('The connected camera identity differs from this backup. Reconnect the original camera or choose a new folder.')
                    if metadata is None:
                        metadata = dict(schema=1, created_utc=now(), camera=identity, base=BASE,
                                        bytes=SIZE, block_bytes=BLOCK, camera_writes=False)
                        save_json(metadata_path, metadata)
                        data_path, records, full = verify_prefix(root)
                    service = Service(transport, PAGES, model=identity['model'])
                    # Reconnect validation uses beginning/middle/end of the
                    # committed prefix. It never substitutes a different body.
                    if records:
                        with data_path.open('rb') as stream:
                            for index in sorted({0, len(records)//2, len(records)-1}):
                                stream.seek(index*BLOCK); expected = stream.read(BLOCK)
                                if service.read(BASE+index*BLOCK) != expected:
                                    raise BackupError('Camera data changed at a resume checkpoint. Keep this backup and start a new one in another folder.')
                    with data_path.open('ab') as stream, (root/'blocks.jsonl').open('ab') as journal:
                        for index in range(len(records), SIZE//BLOCK):
                            if cancel is not None and cancel.is_set():
                                raise BackupError('Backup paused. Select this same folder to resume.')
                            raw = service.read(BASE+index*BLOCK)
                            if len(raw) != BLOCK: raise BackupError('Incomplete camera backup block')
                            record = dict(index=index, sha256=digest(raw))
                            stream.write(raw); stream.flush(); os.fsync(stream.fileno())
                            journal.write((json.dumps(record, separators=(',', ':'))+'\n').encode('ascii'))
                            journal.flush(); os.fsync(journal.fileno())
                            records.append(record); full.update(raw)
                            done = (index+1)*BLOCK
                            progress(f'Backing up {done/1048576:.2f} / 32 MiB ({done*100//SIZE}%)', done, SIZE)
            progress('Verifying the saved 32 MiB image', SIZE, SIZE)
            data_path, checked, saved_hash = verify_prefix(root)
            if len(checked)*BLOCK != SIZE or saved_hash.hexdigest() != full.hexdigest():
                raise BackupError('The saved full backup failed final verification')
            if data_path.name.endswith('.part'):
                os.replace(data_path, root/'flash32m.bin')
            result = dict(schema=1, complete=True, completed_utc=now(), camera=metadata['camera'],
                          base=BASE, bytes=SIZE, verified_blocks=len(records), sha256=full.hexdigest(),
                          image='flash32m.bin', camera_writes=False, patch_compatibility_verified=False,
                          note='Complete recovery backup: sequential read of the entire mapped 32 MiB flash window. Not an atomic snapshot; no automatic restore or patch compatibility is implied.')
            save_json(root/'backup.json', result)
            (root/'SHA256SUMS').write_text(result['sha256']+'  flash32m.bin\n', encoding='ascii')
            progress('Data backup complete — 32 MiB verified', SIZE, SIZE)
            return dict(result, folder=str(root))
        except Exception as error:
            if metadata is not None:
                save_json(root/'backup.json', dict(schema=1, complete=False, stopped_utc=now(),
                    camera=metadata['camera'], verified_bytes=len(records)*BLOCK, total_bytes=SIZE,
                    error=str(error), camera_writes=False))
            raise BackupError(str(error)+'\n\nVerified blocks are saved. Wake/reconnect the camera, choose Data backup, '
                              'and select the same folder to resume.\n'+str(root)) from error

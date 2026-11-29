"""Keep complete private native RAM snapshots as verified sparse files."""
import ctypes
import hashlib
import os
from pathlib import Path
import stat
import tempfile

VIEW_SIZES = {'image.data': 0xA0000, 'settings.data': 0x40000,
              'rtos-window.data': 0x2D0F0, 'service-notification.data': 0xE10,
              'rtos-shared.data': 0x44, 'rtos-lock.data': 4}


def clone_view_against(path, reference):
    """Preserve a complete named native view using independent APFS extents.

    Logical bytes, mode and nanosecond mtime must match before replacement.
    Restrict this host-storage operation to the reviewed private snapshot views.
    """
    path, reference = Path(path), Path(reference)
    work = (Path.cwd() / 'work').resolve()
    if (path.name not in VIEW_SIZES or reference.name != path.name
            or path.is_symlink() or reference.is_symlink()
            or not path.resolve().is_relative_to(work) or not reference.resolve().is_relative_to(work)
            or path.resolve() == reference.resolve()):
        raise ValueError('Only distinct reviewed private native views may be cloned')
    info, raw, base = path.stat(), path.read_bytes(), reference.read_bytes()
    if len(raw) != VIEW_SIZES[path.name] or len(base) != len(raw):
        raise ValueError('Native view has an unexpected complete extent')
    libc = ctypes.CDLL(None, use_errno=True)
    if not hasattr(libc, 'clonefile'):
        raise ValueError('Native view preservation requires APFS clonefile support')
    class Timespec(ctypes.Structure):
        _fields_ = [('sec', ctypes.c_long), ('nsec', ctypes.c_long)]
    libc.clonefile.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int]
    libc.clonefile.restype = ctypes.c_int
    libc.futimens.argtypes = [ctypes.c_int, ctypes.POINTER(Timespec)]
    libc.futimens.restype = ctypes.c_int
    changed = 0
    with tempfile.TemporaryDirectory(prefix='.native-view-clone-', dir=path.parent) as directory:
        temporary = Path(directory) / path.name
        if libc.clonefile(os.fsencode(reference), os.fsencode(temporary), 0):
            raise OSError(ctypes.get_errno(), 'clonefile')
        temporary.chmod(0o600)
        with temporary.open('r+b') as stream:
            for offset in range(0, len(raw), 4096):
                if raw[offset:offset + 4096] != base[offset:offset + 4096]:
                    stream.seek(offset); stream.write(raw[offset:offset + 4096]); changed += 1
            stream.flush(); os.fsync(stream.fileno()); os.fchmod(stream.fileno(), stat.S_IMODE(info.st_mode))
            times = (Timespec * 2)(Timespec(*divmod(info.st_atime_ns, 10**9)), Timespec(*divmod(info.st_mtime_ns, 10**9)))
            if libc.futimens(stream.fileno(), times):
                raise OSError(ctypes.get_errno(), 'futimens')
        after = temporary.stat()
        if (temporary.read_bytes() != raw or after.st_mode != info.st_mode
                or after.st_mtime_ns != info.st_mtime_ns or after.st_ino == reference.stat().st_ino):
            raise ValueError('Cloned native view differs in data, metadata or independent ownership')
        os.replace(temporary, path)
    return dict(path=str(path), logical_bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                clone_base=str(reference), reference_sha256=hashlib.sha256(base).hexdigest(),
                different_4k_blocks=changed, independent_inode=True, mode_and_mtime_ns_preserved=True)


def compact(path):
    path = Path(path)
    if path.name != "ram.data" or path.is_symlink() or not path.resolve().is_relative_to((Path.cwd() / "work").resolve()):
        raise ValueError("Only this workspace's private native ram.data outputs may be compacted")
    info, raw = path.stat(), path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    class Timespec(ctypes.Structure):
        _fields_ = [("sec", ctypes.c_long), ("nsec", ctypes.c_long)]
    libc = ctypes.CDLL(None, use_errno=True)
    libc.futimens.argtypes = [ctypes.c_int, ctypes.POINTER(Timespec)]
    libc.futimens.restype = ctypes.c_int
    fd, temporary = tempfile.mkstemp(prefix=".native-sparse-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            zero = bytes(131072)
            for offset in range(0, len(raw), len(zero)):
                block = raw[offset:offset + len(zero)]
                if block == zero:
                    stream.seek(len(block), 1)
                else:
                    stream.write(block)
            stream.truncate(len(raw))
            stream.flush()
            os.fsync(stream.fileno())
            os.fchmod(stream.fileno(), stat.S_IMODE(info.st_mode))
            times = (Timespec * 2)(Timespec(*divmod(info.st_atime_ns, 10**9)), Timespec(*divmod(info.st_mtime_ns, 10**9)))
            if libc.futimens(stream.fileno(), times):
                raise OSError(ctypes.get_errno(), "futimens")
        temp = Path(temporary)
        after = temp.stat()
        if (after.st_size != len(raw) or after.st_mode != info.st_mode or after.st_mtime_ns != info.st_mtime_ns
                or hashlib.sha256(temp.read_bytes()).hexdigest() != digest):
            raise ValueError("Sparse snapshot differs in bytes or required metadata")
        os.replace(temp, path)
    finally:
        if Path(temporary).exists():
            Path(temporary).unlink()
    return dict(path=str(path), logical_bytes=len(raw), sha256=digest,
                allocated_before=info.st_blocks * 512, allocated_after=path.stat().st_blocks * 512,
                mode_and_mtime_ns_preserved=True)


def clone_against(path, reference):
    """Retain a complete generated RAM snapshot using a verified APFS clone.

    Patches changed4KiB blocks only. Original data stays in place until the
    replacement's full bytes, mode and nanosecond timestamp agree. This is a
    storage optimization, not an omitted-memory or emulator-model shortcut.
    """
    path, reference = Path(path), Path(reference)
    work = (Path.cwd() / 'work').resolve()
    if (path.name != 'ram.data' or path.is_symlink() or reference.is_symlink()
            or not path.resolve().is_relative_to(work) or not reference.resolve().is_relative_to(work)
            or path.resolve() == reference.resolve()):
        raise ValueError('Only separate complete private RAM snapshots may use clone preservation')
    info, raw, base = path.stat(), path.read_bytes(), reference.read_bytes()
    if len(raw) != len(base):
        raise ValueError('RAM clone reference has a different size')
    libc = ctypes.CDLL(None, use_errno=True)
    if not hasattr(libc, 'clonefile'):
        return compact(path)
    class Timespec(ctypes.Structure):
        _fields_ = [('sec', ctypes.c_long), ('nsec', ctypes.c_long)]
    libc.clonefile.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int]
    libc.clonefile.restype = ctypes.c_int
    libc.futimens.argtypes = [ctypes.c_int, ctypes.POINTER(Timespec)]
    libc.futimens.restype = ctypes.c_int
    changed = 0
    with tempfile.TemporaryDirectory(prefix='.native-clone-', dir=path.parent) as directory:
        temporary = Path(directory) / 'ram.data'
        if libc.clonefile(os.fsencode(reference), os.fsencode(temporary), 0):
            raise OSError(ctypes.get_errno(), 'clonefile')
        temporary.chmod(0o600)
        with temporary.open('r+b') as stream:
            for offset in range(0, len(raw), 4096):
                block = raw[offset:offset + 4096]
                if block != base[offset:offset + 4096]:
                    stream.seek(offset)
                    stream.write(block)
                    changed += 1
            stream.flush()
            os.fsync(stream.fileno())
            os.fchmod(stream.fileno(), stat.S_IMODE(info.st_mode))
            times = (Timespec * 2)(Timespec(*divmod(info.st_atime_ns, 10**9)), Timespec(*divmod(info.st_mtime_ns, 10**9)))
            if libc.futimens(stream.fileno(), times):
                raise OSError(ctypes.get_errno(), 'futimens')
        after = temporary.stat()
        if temporary.read_bytes() != raw or after.st_mode != info.st_mode or after.st_mtime_ns != info.st_mtime_ns:
            raise ValueError('Cloned RAM snapshot differs in bytes or required metadata')
        os.replace(temporary, path)
    return dict(path=str(path), logical_bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                clone_base=str(reference), reference_sha256=hashlib.sha256(base).hexdigest(),
                different_4k_blocks=changed, mode_and_mtime_ns_preserved=True)


def clone_nor_against(path, reference):
    """Preserve complete private32MiB NOR snapshots with verified APFS clones.

    No output is truncated, removed or replaced until its full bytes, mode and
    nanosecond mtime match. The original reference remains a separate inode.
    On non-APFS platforms this optional optimization explicitly refuses.
    """
    path, reference = Path(path), Path(reference)
    work = (Path.cwd() / 'work').resolve()
    if (path.suffix != '.bin' or reference.suffix != '.bin' or path.is_symlink()
            or reference.is_symlink() or not path.resolve().is_relative_to(work)
            or not reference.resolve().is_relative_to(work)
            or path.resolve() == reference.resolve()):
        raise ValueError('Only distinct complete private NOR .bin files may be cloned')
    info, raw, base = path.stat(), path.read_bytes(), reference.read_bytes()
    if len(raw) != 0x2000000 or len(base) != len(raw):
        raise ValueError('NOR clone requires two complete32MiB images')
    libc = ctypes.CDLL(None, use_errno=True)
    if not hasattr(libc, 'clonefile'):
        raise ValueError('NOR clone preservation requires native clonefile support')
    class Timespec(ctypes.Structure):
        _fields_ = [('sec', ctypes.c_long), ('nsec', ctypes.c_long)]
    libc.clonefile.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int]
    libc.clonefile.restype = ctypes.c_int
    libc.futimens.argtypes = [ctypes.c_int, ctypes.POINTER(Timespec)]
    libc.futimens.restype = ctypes.c_int
    changed = 0
    with tempfile.TemporaryDirectory(prefix='.native-nor-clone-', dir=path.parent) as directory:
        temporary = Path(directory) / 'nor.bin'
        if libc.clonefile(os.fsencode(reference), os.fsencode(temporary), 0):
            raise OSError(ctypes.get_errno(), 'clonefile')
        temporary.chmod(0o600)
        with temporary.open('r+b') as stream:
            for offset in range(0, len(raw), 4096):
                if raw[offset:offset + 4096] != base[offset:offset + 4096]:
                    stream.seek(offset)
                    stream.write(raw[offset:offset + 4096])
                    changed += 1
            stream.flush()
            os.fsync(stream.fileno())
            os.fchmod(stream.fileno(), stat.S_IMODE(info.st_mode))
            times = (Timespec * 2)(Timespec(*divmod(info.st_atime_ns, 10**9)), Timespec(*divmod(info.st_mtime_ns, 10**9)))
            if libc.futimens(stream.fileno(), times):
                raise OSError(ctypes.get_errno(), 'futimens')
        after = temporary.stat()
        if (temporary.read_bytes() != raw or after.st_mode != info.st_mode
                or after.st_mtime_ns != info.st_mtime_ns or after.st_ino == reference.stat().st_ino):
            raise ValueError('Cloned NOR differs in bytes, metadata or independent ownership')
        os.replace(temporary, path)
    return dict(path=str(path), logical_bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                clone_base=str(reference), reference_sha256=hashlib.sha256(base).hexdigest(),
                different_4k_blocks=changed, independent_inode=True, mode_and_mtime_ns_preserved=True)

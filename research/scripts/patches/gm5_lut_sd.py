#!/usr/bin/env python3
"""Root-only LUT selection contract, not an implemented camera file-list UI.

Directory entries come from a caller's explicit Load action. No file content
is read while creating the list. The selected file still needs full validation
and conversion before a library slot can be replaced. Filesystem is an input,
not inferred from capacity, a filename or a PC's short-name alias.
"""
from dataclasses import dataclass
from enum import IntEnum
import re


class FileSystem(IntEnum):
    FAT32 = 1
    EXFAT = 2


MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_FILES = 64
MAX_ROOT_ENTRIES = 4096
FAT_HIDDEN_SYSTEM_VOLUME_DIRECTORY = 0x02 | 0x04 | 0x08 | 0x10


def filename_compatible(name, filesystem):
    """Panasonic S9's alphanumeric/length profile, including .cube on FAT32.

    FAT32:1..8 stem characters, excluding extension (not a three-character
    extension restriction). exFAT:up to255 total including dot/extension.
    This is a LUT import policy; FAT32 itself supports longer filenames.
    """
    if isinstance(filesystem, bool):
        raise ValueError("Mounted filesystem profile is required")
    try:
        filesystem = FileSystem(filesystem)
    except (TypeError, ValueError):
        raise ValueError("Mounted filesystem must be FAT32 or exFAT") from None
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9]+\.(?:cube|vlt)", name, re.IGNORECASE | re.ASCII):
        return False
    return len(name.rsplit(".", 1)[0]) <= 8 if filesystem == FileSystem.FAT32 else len(name) <= 255


def root_path(name, filesystem):
    if not filename_compatible(name, filesystem):
        raise ValueError("Not an eligible root LUT filename")
    return ("A:\\" + name).encode("ascii") + b"\0"


def importer_filename(name, filesystem):
    """Owner-selected short-name policy on both supported filesystems.

    Keep the manufacturer profile separate: its exFAT255-character limit is
    documented, but this importer needs only eight alphanumeric stem bytes.
    """
    return filename_compatible(name, filesystem) and len(name.rsplit(".", 1)[0]) <= 8


@dataclass(frozen=True)
class RootEntry:
    name: str
    size: int
    attributes: int = 0x20


def candidates(entries, filesystem):
    """Bounded flat list; errors publish no partial list and open no LUT files.

    Read-only regular files are eligible. Exclude folders, hidden/system/volume
    entries, macOS metadata, unknown extensions and out-of-profile lengths.
    Case-ambiguous entries are rejected rather than selected under an alias.
    Native directory enumeration/mounted-filesystem detection remain separate.
    """
    filename_compatible("CHECK.cube", filesystem)  # Reject unknown FS even for an empty card.
    found, seen = [], set()
    for number, entry in enumerate(entries):
        if number >= MAX_ROOT_ENTRIES:
            raise ValueError("Too many root entries for this bounded importer")
        if (entry.attributes & FAT_HIDDEN_SYSTEM_VOLUME_DIRECTORY
                or type(entry.size) is not int or not 1 <= entry.size <= MAX_FILE_BYTES
                or not importer_filename(entry.name, filesystem)):
            continue
        folded = entry.name.lower()
        if folded in seen:
            raise ValueError("Ambiguous duplicate LUT filename")
        seen.add(folded)
        found.append(entry)
        if len(found) > MAX_FILES:
            raise ValueError("Too many LUT files for this bounded importer")
    return tuple(sorted(found, key=lambda item: item.name.lower()))

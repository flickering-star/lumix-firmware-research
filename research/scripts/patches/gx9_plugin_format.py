"""Model/version-bound container for the fixed GX9 1.5 plugin loader.

GX9V15.PLG is an8.3 filename. Plugin-only header words24/28 identify firmware
profile0105 and modelGX9; these replace the unused Linux metadata fields for
kind2. Payload CRC and all bounds remain independently checked by the loader.
"""
import struct
from gx9_sd_boot_image import build

MODEL='GX9'
PROFILE=0x105
MODEL_TAG=int.from_bytes(b'GX9\0','little')
FILENAME='GX9V15.PLG'


def build_plugin(executable,*,entry=0,thumb=False,load_address=0,capacity=0x5000):
    content,report=build(2,executable,entry=entry,thumb=thumb,load_address=load_address,capacity=capacity)
    content=bytearray(content);struct.pack_into('<II',content,24,PROFILE,MODEL_TAG)
    from hashlib import sha256
    report.update(filename=FILENAME,model=MODEL,firmware='1.5',firmware_profile=hex(PROFILE),
        model_tag=hex(MODEL_TAG),model_version_header_required=True,
        sha256=sha256(content).hexdigest())
    return bytes(content),report

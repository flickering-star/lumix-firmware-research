#!/usr/bin/env python3
"""Reject LUT candidates that alter known startup or shared filesystem code.

This is a byte-preservation guard, not a complete boot reachability proof or
camera-readiness approval. It reads pinned local images and writes only a
private audit report; no firmware, card or camera bytes are changed.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from gm5_emulator import sha

REFERENCE = Path('work/gm5-eir-five-coefficient-build-1/build.json')
REFERENCE_HASHES = {
    'main': '9997d114788f83e55a164c834c88a7c7bee162bb75311b873a3280ef4e6c9dfb',
    'secondary': 'd3aa0cd8cec9c20cb377a4fd5e484d3aa000ce11b90639883f6db2759231edb9',
}
REGIONS = (
    ('main', 0x40000000, 0, 0x20000, 'accepted main first erase sector'),
    ('secondary', 0x7BC00000, 0, 0x20000, 'accepted secondary first erase sector'),
    ('main', 0x40000000, 0x235596, 0x235775, 'original Task8 initializer and call site'),
    ('secondary', 0x7BC00000, 0x1BAF10, 0x20125F,
     'stock shared filesystem, iterators and transport implementation'),
)


def audit(build):
    build = Path(build)
    reference = json.loads(REFERENCE.read_text())
    candidate = json.loads(build.read_text())
    originals, images = {}, {}
    for key, size in (('main', 0x800000), ('secondary', 0x360000)):
        originals[key] = Path(reference[key+'_path']).read_bytes()
        images[key] = Path(candidate[key+'_path']).read_bytes()
        if (len(originals[key]) != size or sha(originals[key]) != REFERENCE_HASHES[key]
                or reference[key+'_sha256'] != REFERENCE_HASHES[key]):
            raise ValueError('Exact accepted EIR preservation reference required')
        if len(images[key]) != size or sha(images[key]) != candidate[key+'_sha256']:
            raise ValueError('Candidate component bytes do not match its receipt')
    checks = []
    for key, base, start, end, label in REGIONS:
        before, after = originals[key][start:end], images[key][start:end]
        changed = [n for n, (a, b) in enumerate(zip(before, after)) if a != b]
        checks.append(dict(component=key, label=label, address=hex(base+start),
            size=end-start, unchanged=not changed, changed_bytes=len(changed),
            first_change=hex(base+start+changed[0]) if changed else None,
            reference_sha256=sha(before), candidate_sha256=sha(after)))
    return dict(time_utc=datetime.now(timezone.utc).isoformat(),
        build=str(build), build_sha256=sha(build.read_bytes()),
        reference=str(REFERENCE), reference_sha256=sha(REFERENCE.read_bytes()),
        candidate_component_sha256={k:sha(v) for k,v in images.items()},
        checks=checks, passed=all(c['unchanged'] for c in checks),
        complete_boot_reachability_or_camera_readiness_proved=False,
        camera_contacted=False, firmware_card_or_camera_bytes_written=False,
        source_sha256=sha(Path(__file__).read_bytes()))


def require(build):
    result = audit(build)
    changed = [c['label'] for c in result['checks'] if not c['unchanged']]
    if changed:
        raise ValueError('LUT isolation guard refuses changes to '+', '.join(changed))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.build)
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    (args.out/'summary.json').write_text(json.dumps(result, indent=2)+'\n')
    (args.out/'driver-source.py').write_bytes(Path(__file__).read_bytes())
    print(json.dumps(dict(passed=result['passed'], changed=[c['label'] for c in result['checks'] if not c['unchanged']])))
    raise SystemExit(0 if result['passed'] else 1)

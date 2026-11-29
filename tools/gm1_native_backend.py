"""Select the pinned original CPU runner or an audited snapshot-only relink."""
from functools import lru_cache
import json
from pathlib import Path

from gm1_cpu0_nor_query_startup import BACKEND, BACKEND_SHA
from gm5_emulator import sha


@lru_cache(maxsize=4)
def resolve(profile=None):
    if profile is None:
        return BACKEND,BACKEND_SHA
    record=json.loads(profile.read_text())
    build_path,validation_path=(Path(record[k]) for k in ('build','validation'))
    if (sha(build_path.read_bytes())!=record['build_sha256']
            or sha(validation_path.read_bytes())!=record['validation_sha256']):
        raise ValueError('Native snapshot backend profile receipt changed')
    build=json.loads(build_path.read_text())
    validation=json.loads(validation_path.read_text())
    if (build['parent_executable_sha256']!=BACKEND_SHA
            or build['cpu_semantics_or_firmware_changed'] or build['device_models_changed']
            or validation['passed'] is not True
            or validation['backend_build_sha256']!=record['build_sha256']
            or validation['backend_sha256']!=build['executable']['sha256']
            or validation['reference_backend_sha256']!=BACKEND_SHA
            or not validation['complete_snapshot_events_and_32_registers_equal']
            or not validation['cpu_semantics_and_device_objects_unchanged']
            or len(validation['cases'])<4
            or not all(c['passed'] and c['complete_cpu_device_memory_event_trace_outputs_equal']
                for c in validation['cases'])
            or not any(c['terminal_stop']=='target_exception' for c in validation['cases'])):
        raise ValueError('Native backend lacks complete snapshot/CPU/device differential controls')
    for item in build['unchanged_cpu_device_objects_and_libraries']:
        if sha(Path(item['path']).read_bytes())!=item['sha256']:
            raise ValueError('Immutable CPU/device object or library changed')
    backend=Path(build['executable']['path'])
    digest=build['executable']['sha256']
    if sha(backend.read_bytes())!=digest:
        raise ValueError('Native snapshot backend executable changed')
    return backend,digest
